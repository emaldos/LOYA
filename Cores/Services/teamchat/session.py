import asyncio,secrets,time
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from Cores import crypto_store
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,limits,netpolicy
DIRECTION_CLIENT_TO_SERVER=b"\x00\x00\x00\x01"
DIRECTION_SERVER_TO_CLIENT=b"\x00\x00\x00\x02"
INFO_SESSION=b"loya-chat/1 session"
INFO_REKEY=b"loya-chat/1 rekey"
REKEY_LABEL=b"LOYA-CHAT/1 rekey"
KEY_LENGTH=32
SESSION_ID_LENGTH=16
CHAIN_LENGTH=16
SEQUENCE_MAX=(1<<64)-1
class SessionError(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
class SessionClosed(SessionError):pass
def derive_session_keys(ikm,salt):
    output=bytearray(HKDF(algorithm=hashes.SHA256(),length=2*KEY_LENGTH+SESSION_ID_LENGTH+CHAIN_LENGTH,salt=bytes(salt),info=INFO_SESSION).derive(bytes(ikm)))
    try:return {"client_to_server":bytearray(output[:32]),"server_to_client":bytearray(output[32:64]),"session_id":bytes(output[64:80]),"chain":bytearray(output[80:96])}
    finally:crypto_store.wipe(output)
def derive_rekey(ikm,chain,counter):
    output=bytearray(HKDF(algorithm=hashes.SHA256(),length=2*KEY_LENGTH+CHAIN_LENGTH,salt=bytes(chain),info=INFO_REKEY+int(counter).to_bytes(8,"big")).derive(bytes(ikm)))
    try:return {"client_to_server":bytearray(output[:32]),"server_to_client":bytearray(output[32:64]),"chain":bytearray(output[64:80])}
    finally:crypto_store.wipe(output)
def rekey_message(session_id,counter,role,eph_b64):return REKEY_LABEL+bytes(session_id)+int(counter).to_bytes(8,"big")+role.encode("ascii")+sync_crypto.unb64(eph_b64,32)
def x25519_public_b64(private):return sync_crypto.b64(private.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
def x25519_shared(private,peer_b64):
    try:return private.exchange(X25519PublicKey.from_public_bytes(sync_crypto.unb64(peer_b64,32)))
    except (ValueError,sync_crypto.SyncCryptoError):raise SessionError("key_exchange") from None
class Direction:
    __slots__=("key","aead","label","sequence","frames","bytes")
    def __init__(self,key,label,sequence=0):
        self.key=key
        self.aead=AESGCM(bytes(key))
        self.label=label
        self.sequence=sequence
        self.frames=0
        self.bytes=0
    def nonce(self,sequence):return self.label+int(sequence).to_bytes(8,"big")
    def wipe(self):
        crypto_store.wipe(self.key)
        self.aead=None
class Session:
    def __init__(self,reader,writer,role,keys,peer_device,peer_public_key,identity,version=1,features=(),clock=time.monotonic,wall_clock=time.time):
        if role not in ("client","server"):raise ValueError("role")
        self.reader=reader
        self.writer=writer
        self.role=role
        self.identity=identity
        self.version=version
        self.features=tuple(features)
        self.clock=clock
        self.wall_clock=wall_clock
        self._peer_device=peer_device
        self._peer_public_key=peer_public_key
        self._session_id=bytes(keys["session_id"])
        self._chain=keys["chain"]
        outgoing,incoming=(keys["client_to_server"],keys["server_to_client"]) if role=="client" else (keys["server_to_client"],keys["client_to_server"])
        out_label,in_label=(DIRECTION_CLIENT_TO_SERVER,DIRECTION_SERVER_TO_CLIENT) if role=="client" else (DIRECTION_SERVER_TO_CLIENT,DIRECTION_CLIENT_TO_SERVER)
        self._out=Direction(outgoing,out_label)
        self._in=Direction(incoming,in_label)
        self._write_lock=asyncio.Lock()
        self._bucket=netpolicy.TokenBucket(limits.FRAMES_PER_SECOND,limits.FRAMES_BURST,clock)
        self._strikes=netpolicy.StrikeCounter(limits.DROPPED_FRAMES_PER_MINUTE,60,clock)
        self._rekey_counter=0
        self._rekey_private=None
        self._rekey_started=0.0
        self._rekey_buffer=[]
        self._rekey_flushed=asyncio.Event()
        self._rekey_flushed.set()
        now=clock()
        self._opened_monotonic=now
        self._keys_since=now
        self.last_sent=now
        self.last_received=now
        self.opened_at=wall_clock()
        self.closed=False
        self.close_reason=""
        self.ignored=0
        self.dropped=0
        self.rekeys=0
    @property
    def peer_device(self):return self._peer_device
    @property
    def session_id(self):return self._session_id.hex()
    @property
    def peer_address(self):
        try:peer=self.writer.get_extra_info("peername")
        except Exception:return ""
        return str(peer[0]) if peer else ""
    @property
    def rekey_pending(self):return self._rekey_private is not None
    def _encode(self,frame_type,body):
        if frame_type in frames.BINARY_TYPES:
            data=bytes(body or b"")
            if len(data)>frames.body_limit(frame_type):raise SessionError("oversize")
            return data
        if isinstance(body,(bytes,bytearray)):data=bytes(body)
        else:
            try:data=frames.encode_json(body if body is not None else {},frames.body_limit(frame_type))
            except frames.FrameError as error:raise SessionError(error.reason) from None
        if len(data)>frames.body_limit(frame_type):raise SessionError("oversize")
        return data
    def _seal(self,frame_type,data,flags):
        direction=self._out
        direction.sequence+=1
        if direction.sequence>SEQUENCE_MAX:
            self.abort("sequence")
            raise SessionError("sequence")
        header=frames.pack_header(frame_type,direction.sequence,flags)
        length=frames.HEADER_SIZE+len(data)+frames.TAG_SIZE
        prefix=frames.length_prefix(length)
        sealed=direction.aead.encrypt(direction.nonce(direction.sequence),data,prefix+header+self._session_id)
        direction.frames+=1
        direction.bytes+=len(data)
        return prefix+header+sealed
    async def _write_sealed(self,frame_type,data,flags):
        if self.closed:raise SessionClosed(self.close_reason or "closed")
        wire=self._seal(frame_type,data,flags)
        self.writer.write(wire)
        self.last_sent=self.clock()
        try:await self.writer.drain()
        except (ConnectionError,OSError):
            self.abort("closed")
            raise SessionClosed("closed") from None
    async def send(self,frame_type,body=None,critical=False):
        if self.closed:raise SessionClosed(self.close_reason or "closed")
        if frame_type in (frames.REKEY,frames.REKEY_ACK):raise SessionError("reserved")
        data=self._encode(frame_type,body)
        flags=frames.FLAG_CRITICAL if critical else 0
        while self.role=="client" and len(self._rekey_buffer)>=limits.REKEY_BUFFER_FRAMES and not self.closed:await self._rekey_flushed.wait()
        async with self._write_lock:
            if self.role=="client" and self._rekey_private is not None:
                if self.closed:raise SessionClosed(self.close_reason or "closed")
                self._rekey_flushed.clear()
                self._rekey_buffer.append((frame_type,data,flags))
                return
            await self._write_sealed(frame_type,data,flags)
    def rekey_due(self):
        if self.clock()-self._keys_since>=limits.REKEY_SECONDS:return True
        return any(direction.frames>=limits.REKEY_FRAMES or direction.bytes>=limits.REKEY_BYTES for direction in (self._out,self._in))
    async def maybe_rekey(self,force=False):
        if self.closed or self.role!="client" or self._rekey_private is not None:return False
        if not force and not self.rekey_due():return False
        async with self._write_lock:
            counter=self._rekey_counter+1
            private=X25519PrivateKey.generate()
            eph=x25519_public_b64(private)
            signature=self.identity.sign(rekey_message(self._session_id,counter,"client",eph))
            await self._write_sealed(frames.REKEY,frames.encode_json({"eph":eph,"counter":counter,"sig":sync_crypto.b64(signature)}),frames.FLAG_CRITICAL)
            self._rekey_private=private
            self._rekey_started=self.clock()
        return True
    def _verify_rekey(self,body,role):
        try:
            counter=int(body.get("counter"))
            eph=str(body.get("eph"))
            signature=sync_crypto.unb64(body.get("sig"),sync_crypto.SIGNATURE_LENGTH)
        except (TypeError,ValueError,sync_crypto.SyncCryptoError):raise SessionError("rekey") from None
        if counter!=self._rekey_counter+1:raise SessionError("rekey")
        try:sync_crypto.verify(self._peer_public_key,rekey_message(self._session_id,counter,role,eph),signature)
        except (sync_crypto.SyncCryptoError,ValueError):raise SessionError("rekey") from None
        return counter,eph
    def _switch(self,keys,counter):
        outgoing,incoming=(keys["client_to_server"],keys["server_to_client"]) if self.role=="client" else (keys["server_to_client"],keys["client_to_server"])
        old_out,old_in,old_chain=self._out,self._in,self._chain
        self._out=Direction(outgoing,old_out.label,old_out.sequence)
        self._in=Direction(incoming,old_in.label,old_in.sequence)
        self._chain=keys["chain"]
        old_out.wipe()
        old_in.wipe()
        crypto_store.wipe(old_chain)
        self._rekey_counter=counter
        self._keys_since=self.clock()
        self.rekeys+=1
    async def _on_rekey(self,body):
        counter,eph=self._verify_rekey(body,"client")
        private=X25519PrivateKey.generate()
        own=x25519_public_b64(private)
        shared=bytearray(x25519_shared(private,eph))
        del private
        try:keys=derive_rekey(shared,self._chain,counter)
        finally:crypto_store.wipe(shared)
        signature=self.identity.sign(rekey_message(self._session_id,counter,"server",own))
        async with self._write_lock:
            await self._write_sealed(frames.REKEY_ACK,frames.encode_json({"eph":own,"counter":counter,"sig":sync_crypto.b64(signature)}),frames.FLAG_CRITICAL)
            self._switch(keys,counter)
    async def _on_rekey_ack(self,body):
        if self._rekey_private is None:raise SessionError("rekey")
        counter,eph=self._verify_rekey(body,"server")
        shared=bytearray(x25519_shared(self._rekey_private,eph))
        self._rekey_private=None
        try:keys=derive_rekey(shared,self._chain,counter)
        finally:crypto_store.wipe(shared)
        async with self._write_lock:
            self._switch(keys,counter)
            buffered,self._rekey_buffer=self._rekey_buffer,[]
            for frame_type,data,flags in buffered:await self._write_sealed(frame_type,data,flags)
        self._rekey_flushed.set()
    def drop(self,reason="invalid"):
        self.dropped+=1
        if self._strikes.hit():self._fatal("strikes")
    def _fatal(self,reason):
        self.abort(reason)
        raise SessionError(reason)
    async def _read_raw(self):
        while True:
            wait=self._bucket.take()
            if wait<=0:break
            await asyncio.sleep(wait)
        try:return await asyncio.wait_for(frames.read_frame(self.reader,limits.FRAME_LIMIT_SESSION,frames.HEADER_SIZE+frames.TAG_SIZE),limits.IDLE_CLOSE_SECONDS)
        except asyncio.TimeoutError:self._fatal("idle")
        except frames.FrameClosed:
            self.abort("closed")
            raise SessionClosed("closed") from None
        except frames.FrameError as error:self._fatal(error.reason)
    def _open(self,raw):
        try:frame_type,flags,sequence=frames.unpack_header(raw)
        except frames.FrameError as error:self._fatal(error.reason)
        direction=self._in
        if sequence!=direction.sequence+1:self._fatal("sequence")
        header=raw[:frames.HEADER_SIZE]
        try:plain=direction.aead.decrypt(direction.nonce(sequence),bytes(raw[frames.HEADER_SIZE:]),frames.length_prefix(len(raw))+header+self._session_id)
        except InvalidTag:self._fatal("tag")
        direction.sequence=sequence
        direction.frames+=1
        direction.bytes+=len(plain)
        self.last_received=self.clock()
        return frame_type,flags,plain
    async def recv(self):
        while True:
            if self.closed:raise SessionClosed(self.close_reason or "closed")
            raw=await self._read_raw()
            frame_type,flags,plain=self._open(raw)
            if frame_type not in frames.KNOWN:
                if flags&frames.FLAG_CRITICAL:self._fatal("unknown_critical")
                self.ignored+=1
                continue
            if frame_type in frames.BINARY_TYPES:
                try:return frame_type,frames.unpack_chunk(plain)
                except frames.FrameError:
                    self.drop("chunk")
                    continue
            try:body=frames.decode_json(plain,frames.body_limit(frame_type))
            except frames.FrameError:
                self.drop("json")
                continue
            if frame_type==frames.PING:
                await self.send(frames.PONG,{"t":body.get("t") if isinstance(body.get("t"),int) else 0})
                continue
            if frame_type==frames.PONG:continue
            if frame_type==frames.REKEY:
                if self.role!="server":self._fatal("rekey")
                try:await self._on_rekey(body)
                except SessionError as error:self._fatal(error.reason)
                continue
            if frame_type==frames.REKEY_ACK:
                if self.role!="client":self._fatal("rekey")
                try:await self._on_rekey_ack(body)
                except SessionError as error:self._fatal(error.reason)
                continue
            if frame_type==frames.CLOSE:
                reason=str(body.get("reason") or "")[:64]
                self.abort("peer_closed")
                raise SessionClosed("peer_closed:"+reason)
            return frame_type,body
    async def tick(self):
        if self.closed:return False
        now=self.clock()
        if now-self._opened_monotonic>=limits.SESSION_MAX_SECONDS:
            await self.close("max_age")
            return False
        if now-self.last_received>=limits.IDLE_CLOSE_SECONDS:
            self.abort("idle")
            return False
        if self._rekey_private is not None and now-self._rekey_started>=limits.REKEY_ACK_SECONDS:
            self.abort("rekey_timeout")
            return False
        try:
            await self.maybe_rekey()
            if now-self.last_sent>=limits.PING_IDLE_SECONDS:await self.send(frames.PING,{"t":int(self.wall_clock())})
        except SessionError:return False
        return not self.closed
    async def close(self,reason="closed"):
        if self.closed:return
        try:
            async with asyncio.timeout(limits.CLOSE_SECONDS):
                async with self._write_lock:await self._write_sealed(frames.CLOSE,frames.encode_json({"reason":str(reason)[:64]}),0)
        except (SessionError,TimeoutError,ConnectionError,OSError):pass
        self.closed=True
        self.close_reason=str(reason)
        try:self.writer.close()
        except Exception:pass
        self.wipe()
    def abort(self,reason="aborted"):
        if not self.closed:
            self.closed=True
            self.close_reason=str(reason)
        try:self.writer.transport.abort()
        except Exception:
            try:self.writer.close()
            except Exception:pass
        self.wipe()
    def wipe(self):
        for direction in (self._out,self._in):direction.wipe()
        crypto_store.wipe(self._chain)
        self._rekey_private=None
        self._rekey_buffer=[]
        self._rekey_flushed.set()
    def key_material(self):return (self._out.key,self._in.key,self._chain)
    def __repr__(self):return f"<Session {self.role} {self._peer_device} {'closed' if self.closed else 'open'}>"
