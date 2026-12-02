import asyncio,hashlib,hmac,secrets,time,unicodedata
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from Cores import crypto_store
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,identity as identity_module,limits,tls
PROTO="loya-pair"
VERSIONS=(1,)
COMMIT_LABEL=b"loya-pair/1 commit"
SAS_INFO=b"loya-pair/1 sas"
PROOF_LABEL=b"LOYA-PAIR/1"
NONCE_LENGTH=32
START="PAIR_START"
REPLY="PAIR_REPLY"
REVEAL="PAIR_REVEAL"
PROOF="PAIR_PROOF"
CONFIRM="PAIR_CONFIRM"
ABORT="PAIR_ABORT"
class PairingFailed(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
def clean_label(label):
    text=unicodedata.normalize("NFC",str(label or ""))
    text="".join(character for character in text if unicodedata.category(character)[0]!="C")
    return " ".join(text.split())[:limits.LABEL_MAX]
def commitment(n_b):return hashlib.sha256(COMMIT_LABEL+bytes(n_b)).digest()
def sas_value(n_a,n_b,spki_a,spki_b,device_a,device_b):
    salt=hashlib.sha256(bytes.fromhex(spki_a)+bytes.fromhex(spki_b)+str(device_a).encode("ascii")+str(device_b).encode("ascii")).digest()
    material=HKDF(algorithm=hashes.SHA256(),length=8,salt=salt,info=SAS_INFO).derive(bytes(n_a)+bytes(n_b))
    return int.from_bytes(material,"big")%10**8
def sas_text(value):
    digits=f"{int(value):08d}"
    return digits[:4]+" "+digits[4:]
def proof_data(role,messages):return PROOF_LABEL+b" "+role+hashlib.sha256(b"".join(sync_crypto.canonical(message) for message in messages)).digest()
class PairingWindow:
    def __init__(self,clock=time.monotonic,seconds=limits.PAIRING_WINDOW_SECONDS,attempts=limits.PAIRING_ATTEMPTS,wall_clock=time.time):
        self.clock=clock
        self.wall_clock=wall_clock
        self.seconds=seconds
        self.attempts=attempts
        self.opened=None
        self.attempts_left=0
        self.busy=False
        self.pair_id=""
        self.expires_at=0.0
    def open(self):
        self.opened=self.clock()
        self.attempts_left=self.attempts
        self.busy=False
        self.pair_id="pr_"+secrets.token_hex(8)
        self.expires_at=self.wall_clock()+self.seconds
        return self.pair_id
    def remaining(self):
        if self.opened is None:return 0.0
        return max(0.0,self.seconds-(self.clock()-self.opened))
    def is_open(self):return self.opened is not None and self.remaining()>0 and (self.attempts_left>0 or self.busy)
    def admit(self):
        if self.opened is None or self.remaining()<=0 or self.busy or self.attempts_left<=0:return False
        self.attempts_left-=1
        self.busy=True
        return True
    def finish(self):self.busy=False
    def close(self):
        self.opened=None
        self.attempts_left=0
        self.busy=False
class _Pairing:
    role=b""
    def __init__(self,identity,label,port,timeout=limits.PAIRING_WINDOW_SECONDS):
        self.identity=identity
        self.label=clean_label(label)
        self.port=int(port or 0)
        self.timeout=timeout
        self.state="waiting"
        self.failure=""
        self.sas=""
        self.peer_label=""
        self.peer_device=""
        self.peer_fingerprint=""
        self.peer_short_fingerprint=""
        self.own_fingerprint=identity.fingerprint
        self.own_short_fingerprint=identity.short_fingerprint
        self.peer_address=""
        self._match=None
        self._reason=""
        self._decided=None
        self._record=None
        self._nonces=[]
        self._peer=None
        self._peer_port=0
        self._peer_beacon=None
    def confirm(self,match,reason=""):
        if self._match is not None:return
        self._match=bool(match)
        self._reason=reason or ("" if match else "codes_differ")
        if self._decided is not None:self._decided.set()
    def cancel(self):self.confirm(False,"cancelled")
    def result(self):return dict(self._record) if self._record else None
    def snapshot(self):return {"state":self.state,"sas":self.sas if self.state in ("compare","confirmed") else "","peer_label":self.peer_label,"peer_device":self.peer_device,"peer_fingerprint":self.peer_fingerprint,"peer_short_fingerprint":self.peer_short_fingerprint,"own_fingerprint":self.own_fingerprint,"failure":self.failure}
    def _nonce(self):
        value=bytearray(secrets.token_bytes(NONCE_LENGTH))
        self._nonces.append(value)
        return value
    def wipe(self):
        for value in self._nonces:crypto_store.wipe(value)
        self._nonces=[]
    async def _receive(self,reader,expected,bounded=True):
        try:message=await asyncio.wait_for(frames.receive_json(reader,limits.FRAME_LIMIT_PAIRING),limits.HANDSHAKE_SECONDS if bounded else None)
        except TimeoutError:raise PairingFailed("timeout") from None
        except frames.FrameClosed:raise PairingFailed("closed") from None
        except frames.FrameError:raise PairingFailed("malformed") from None
        kind=message.get("type")
        if kind==ABORT:raise PairingFailed("peer_aborted")
        if kind not in expected:raise PairingFailed("malformed")
        return message
    async def _send(self,writer,message):
        try:await asyncio.wait_for(frames.send_json(writer,message,limits.FRAME_LIMIT_PAIRING),limits.HANDSHAKE_SECONDS)
        except TimeoutError:raise PairingFailed("timeout") from None
        except frames.FrameClosed:raise PairingFailed("closed") from None
    def _negotiated(self,writer):
        ssl_object=writer.get_extra_info("ssl_object")
        try:tls.check_negotiated(ssl_object,tls.ALPN_PAIR)
        except tls.TlsRefused as error:raise PairingFailed(error.reason) from None
        try:peer=writer.get_extra_info("peername")
        except Exception:peer=None
        self.peer_address=str(peer[0]) if peer else ""
        return ssl_object
    def _peer_certificate(self,message):
        device=message.get("device")
        if not identity_module.valid_device_id(device):raise PairingFailed("malformed")
        try:
            der=sync_crypto.unb64(message.get("cert"))
            if len(der)>8192:raise PairingFailed("malformed")
            info=identity_module.check_peer_certificate(der,device)
        except (sync_crypto.SyncCryptoError,identity_module.IdentityError):raise PairingFailed("certificate") from None
        if device==self.identity.device_id or info["spki_sha256"]==self.identity.spki_sha256:raise PairingFailed("self")
        port=message.get("port")
        if not isinstance(port,int) or isinstance(port,bool) or not 0<=port<=65535:raise PairingFailed("malformed")
        self.peer_device=device
        self.peer_label=clean_label(message.get("label"))
        self.peer_fingerprint=identity_module.fingerprint_text(info["spki_sha256"])
        self.peer_short_fingerprint=identity_module.short_fingerprint(info["spki_sha256"])
        self._peer=info
        self._peer_port=port
        return der,info
    def _check_proof(self,message,role,messages):
        try:signature=sync_crypto.unb64(message.get("sig"),sync_crypto.SIGNATURE_LENGTH)
        except sync_crypto.SyncCryptoError:raise PairingFailed("proof") from None
        try:sync_crypto.verify(self._peer["public_key"],proof_data(role,messages),signature)
        except sync_crypto.SyncCryptoError:raise PairingFailed("proof") from None
    async def _confirm_phase(self,reader,writer):
        self.state="compare"
        if self._decided is None:self._decided=asyncio.Event()
        if self._match is not None:self._decided.set()
        read_task=asyncio.ensure_future(self._receive(reader,(CONFIRM,),False))
        decision_task=asyncio.ensure_future(self._decided.wait())
        try:
            async with asyncio.timeout(self.timeout):await self._compare(writer,read_task,decision_task)
        finally:
            for task in (read_task,decision_task):
                if not task.done():task.cancel()
        self._record=self._finished_record()
        self.state="confirmed"
        return self.result()
    async def _compare(self,writer,read_task,decision_task):
        self._peer_beacon=None
        local_confirmed=False
        pending={read_task,decision_task}
        while not (local_confirmed and self._peer_beacon is not None):
            done,pending=await asyncio.wait(pending,return_when=asyncio.FIRST_COMPLETED)
            if decision_task in done:
                if not self._match:raise PairingFailed(self._reason or "codes_differ")
                await self._send(writer,{"type":CONFIRM,"beacon_key":sync_crypto.b64(self.identity.beacon_key())})
                local_confirmed=True
            if read_task in done:
                message=read_task.result()
                try:self._peer_beacon=sync_crypto.unb64(message.get("beacon_key"),identity_module.BEACON_KEY_LENGTH)
                except sync_crypto.SyncCryptoError:raise PairingFailed("malformed") from None
    def _finished_record(self):return {"device_id":self.peer_device,"label":self.peer_label,"public_key":self._peer["public_key"],"spki_sha256":self._peer["spki_sha256"],"cert_pem":self._peer["cert_pem"],"beacon_key":sync_crypto.b64(self._peer_beacon),"address":self.peer_address,"port":self._peer_port,"paired_method":"sas","state":"active"}
    async def run(self,reader,writer):
        self._decided=asyncio.Event()
        if self._match is not None:self._decided.set()
        try:return await self._exchange(reader,writer)
        except TimeoutError:
            self.failure="timeout"
            await self._abort(writer,"timeout")
            raise PairingFailed("timeout") from None
        except PairingFailed as error:
            self.failure=error.reason
            if error.reason!="peer_aborted":await self._abort(writer,error.reason)
            raise
        finally:
            if self.state!="confirmed":
                self.state="failed"
                self._record=None
            self.wipe()
            try:writer.close()
            except Exception:pass
    async def _abort(self,writer,reason):
        try:
            async with asyncio.timeout(1):await frames.send_json(writer,{"type":ABORT,"reason":str(reason)[:32]},limits.FRAME_LIMIT_PAIRING)
        except Exception:pass
class Initiator(_Pairing):
    role=b"initiator"
    async def _exchange(self,reader,writer):
        ssl_object=self._negotiated(writer)
        try:server_der=tls.peer_cert_der(ssl_object)
        except tls.TlsRefused:raise PairingFailed("certificate") from None
        n_b=self._nonce()
        start={"type":START,"proto":PROTO,"versions":list(VERSIONS),"device":self.identity.device_id,"label":self.label,"cert":sync_crypto.b64(self.identity.cert_der()),"port":self.port,"commit":sync_crypto.b64(commitment(n_b))}
        await self._send(writer,start)
        reply=await self._receive(reader,(REPLY,))
        der,info=self._peer_certificate(reply)
        if not hmac.compare_digest(der,server_der):raise PairingFailed("certificate")
        try:n_a=sync_crypto.unb64(reply.get("n_A"),NONCE_LENGTH)
        except sync_crypto.SyncCryptoError:raise PairingFailed("malformed") from None
        reveal={"type":REVEAL,"n_B":sync_crypto.b64(n_b)}
        await self._send(writer,reveal)
        self.sas=sas_text(sas_value(n_a,n_b,info["spki_sha256"],self.identity.spki_sha256,self.peer_device,self.identity.device_id))
        messages=[start,reply,reveal]
        await self._send(writer,{"type":PROOF,"sig":sync_crypto.b64(self.identity.sign(proof_data(Initiator.role,messages)))})
        self._check_proof(await self._receive(reader,(PROOF,)),Responder.role,messages)
        return await self._confirm_phase(reader,writer)
class Responder(_Pairing):
    role=b"responder"
    async def _exchange(self,reader,writer):
        self._negotiated(writer)
        start=await self._receive(reader,(START,))
        if start.get("proto")!=PROTO or not isinstance(start.get("versions"),list) or 1 not in start.get("versions"):raise PairingFailed("version")
        try:commit=sync_crypto.unb64(start.get("commit"),32)
        except sync_crypto.SyncCryptoError:raise PairingFailed("malformed") from None
        der,info=self._peer_certificate(start)
        n_a=self._nonce()
        reply={"type":REPLY,"device":self.identity.device_id,"label":self.label,"cert":sync_crypto.b64(self.identity.cert_der()),"port":self.port,"n_A":sync_crypto.b64(n_a)}
        await self._send(writer,reply)
        reveal=await self._receive(reader,(REVEAL,))
        try:n_b=bytearray(sync_crypto.unb64(reveal.get("n_B"),NONCE_LENGTH))
        except sync_crypto.SyncCryptoError:raise PairingFailed("malformed") from None
        self._nonces.append(n_b)
        if not hmac.compare_digest(commitment(n_b),commit):raise PairingFailed("commitment")
        self.sas=sas_text(sas_value(n_a,n_b,self.identity.spki_sha256,info["spki_sha256"],self.identity.device_id,self.peer_device))
        messages=[start,reply,reveal]
        await self._send(writer,{"type":PROOF,"sig":sync_crypto.b64(self.identity.sign(proof_data(Responder.role,messages)))})
        self._check_proof(await self._receive(reader,(PROOF,)),Initiator.role,messages)
        return await self._confirm_phase(reader,writer)
