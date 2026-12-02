import asyncio,hashlib,hmac,inspect,secrets
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from Cores import crypto_store
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import frames,identity as identity_module,limits,session as session_module,tls
PROTO="loya-chat"
VERSIONS=(1,)
FEATURES=("outbox","receipts","resume")
SERVER_LABEL=b"LOYA-CHAT/1 server"
CLIENT_LABEL=b"LOYA-CHAT/1 client"
NONCE_LENGTH=32
class HandshakeRefused(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
def _digest(data):return hashlib.sha256(bytes(data)).digest()
def transcript(client_hello,server_hello_unsigned,client_spki,server_spki):return sync_crypto.canonical(client_hello)+sync_crypto.canonical(server_hello_unsigned)+bytes.fromhex(client_spki)+bytes.fromhex(server_spki)
def server_signed_data(transcript_bytes):return SERVER_LABEL+_digest(transcript_bytes)
def client_signed_data(transcript_bytes,server_signature):return CLIENT_LABEL+_digest(bytes(transcript_bytes)+bytes(server_signature))
def key_salt(transcript_bytes,server_signature,client_signature):return _digest(bytes(transcript_bytes)+bytes(server_signature)+bytes(client_signature))
def choose_version(own,offered):
    common=set(own)&set(offered)
    return max(common) if common else None
def _check_list(value,kind,maximum):
    if not isinstance(value,list) or len(value)>maximum or not all(isinstance(item,kind) and not isinstance(item,bool) for item in value):raise HandshakeRefused("malformed")
    return value
def _check_hello(value,server):
    if not isinstance(value,dict) or value.get("type")!="HELLO" or value.get("proto")!=PROTO:raise HandshakeRefused("malformed")
    versions=_check_list(value.get("versions"),int,16)
    if not versions or not all(0<version<256 for version in versions):raise HandshakeRefused("malformed")
    features=_check_list(value.get("features"),str,16)
    if any(len(feature)>32 for feature in features):raise HandshakeRefused("malformed")
    if not identity_module.valid_device_id(value.get("device")):raise HandshakeRefused("malformed")
    try:
        sync_crypto.unb64(value.get("eph"),32)
        sync_crypto.unb64(value.get("nonce"),NONCE_LENGTH)
        if server:sync_crypto.unb64(value.get("sig"),sync_crypto.SIGNATURE_LENGTH)
    except sync_crypto.SyncCryptoError:raise HandshakeRefused("malformed") from None
    if server and (not isinstance(value.get("chosen"),int) or isinstance(value.get("chosen"),bool)):raise HandshakeRefused("malformed")
    allowed={"type","proto","versions","device","eph","nonce","features"}|({"chosen","sig"} if server else set())
    if set(value)-allowed:raise HandshakeRefused("malformed")
    return value
async def _receive(reader):
    try:return await frames.receive_json(reader,limits.FRAME_LIMIT_HANDSHAKE)
    except frames.FrameClosed:raise HandshakeRefused("closed") from None
    except frames.FrameError:raise HandshakeRefused("malformed") from None
async def _send(writer,value):
    try:await frames.send_json(writer,value,limits.FRAME_LIMIT_HANDSHAKE)
    except frames.FrameClosed:raise HandshakeRefused("closed") from None
def _negotiated(writer):
    ssl_object=writer.get_extra_info("ssl_object")
    try:
        tls.check_negotiated(ssl_object,tls.ALPN_CHAT)
        der=tls.peer_cert_der(ssl_object)
        return ssl_object,identity_module.spki_sha256(der),identity_module.public_key_b64(der)
    except tls.TlsRefused as error:raise HandshakeRefused(error.reason) from None
    except identity_module.IdentityError:raise HandshakeRefused("pin_mismatch") from None
def _verify(public_key,data,signature):
    try:sync_crypto.verify(public_key,data,signature)
    except (sync_crypto.SyncCryptoError,ValueError):raise HandshakeRefused("signature") from None
def _derive(private,peer_eph,transcript_bytes,server_signature,client_signature):
    try:shared=bytearray(session_module.x25519_shared(private,peer_eph))
    except session_module.SessionError:raise HandshakeRefused("malformed") from None
    try:return session_module.derive_session_keys(shared,key_salt(transcript_bytes,server_signature,client_signature))
    finally:crypto_store.wipe(shared)
def _same(left,right):return hmac.compare_digest(str(left or "").lower().encode("ascii","replace"),str(right or "").lower().encode("ascii","replace"))
async def _bounded(coroutine,timeout):
    try:return await asyncio.wait_for(coroutine,timeout)
    except asyncio.TimeoutError:raise HandshakeRefused("timeout") from None
async def client(reader,writer,identity,peer,features=FEATURES,timeout=limits.HANDSHAKE_SECONDS,versions=VERSIONS,clock=None):
    return await _bounded(_client(reader,writer,identity,peer,features,versions,clock),timeout)
async def _client(reader,writer,identity,peer,features,versions,clock):
    ssl_object,server_spki,server_public=_negotiated(writer)
    if not peer or not _same(peer.get("spki_sha256"),server_spki):raise HandshakeRefused("pin_mismatch")
    if str(peer.get("state") or "active")!="active":raise HandshakeRefused("revoked")
    private=X25519PrivateKey.generate()
    hello={"type":"HELLO","proto":PROTO,"versions":list(versions),"device":identity.device_id,"eph":session_module.x25519_public_b64(private),"nonce":sync_crypto.b64(secrets.token_bytes(NONCE_LENGTH)),"features":sorted(set(features))}
    await _send(writer,hello)
    reply=_check_hello(await _receive(reader),True)
    if reply["device"]!=peer.get("device_id"):raise HandshakeRefused("pin_mismatch")
    unsigned={key:value for key,value in reply.items() if key!="sig"}
    transcript_bytes=transcript(hello,unsigned,identity.spki_sha256,server_spki)
    server_signature=sync_crypto.unb64(reply["sig"],sync_crypto.SIGNATURE_LENGTH)
    _verify(server_public,server_signed_data(transcript_bytes),server_signature)
    chosen=choose_version(versions,reply["versions"])
    if chosen is None or reply["chosen"]!=chosen:raise HandshakeRefused("version")
    client_signature=identity.sign(client_signed_data(transcript_bytes,server_signature))
    await _send(writer,{"type":"FINISH","sig":sync_crypto.b64(client_signature)})
    keys=_derive(private,reply["eph"],transcript_bytes,server_signature,client_signature)
    del private
    common=sorted(set(features)&set(reply["features"]))
    extra={"clock":clock} if clock else {}
    return session_module.Session(reader,writer,"client",keys,reply["device"],server_public,identity,chosen,common,**extra)
async def server(reader,writer,identity,lookup_peer,features=FEATURES,timeout=limits.HANDSHAKE_SECONDS,versions=VERSIONS,clock=None):
    return await _bounded(_server(reader,writer,identity,lookup_peer,features,versions,clock),timeout)
async def _server(reader,writer,identity,lookup_peer,features,versions,clock):
    ssl_object,client_spki,client_public=_negotiated(writer)
    hello=_check_hello(await _receive(reader),False)
    peer=lookup_peer(hello["device"])
    if inspect.isawaitable(peer):peer=await peer
    if not peer:raise HandshakeRefused("unpaired")
    state=str(peer.get("state") or "active")
    if state!="active":raise HandshakeRefused("revoked" if state=="revoked" else "unpaired")
    if not _same(peer.get("spki_sha256"),client_spki):raise HandshakeRefused("pin_mismatch")
    chosen=choose_version(versions,hello["versions"])
    if chosen is None:raise HandshakeRefused("version")
    private=X25519PrivateKey.generate()
    unsigned={"type":"HELLO","proto":PROTO,"versions":list(versions),"chosen":chosen,"device":identity.device_id,"eph":session_module.x25519_public_b64(private),"nonce":sync_crypto.b64(secrets.token_bytes(NONCE_LENGTH)),"features":sorted(set(features))}
    transcript_bytes=transcript(hello,unsigned,client_spki,identity.spki_sha256)
    server_signature=identity.sign(server_signed_data(transcript_bytes))
    await _send(writer,dict(unsigned,sig=sync_crypto.b64(server_signature)))
    finish=await _receive(reader)
    if not isinstance(finish,dict) or finish.get("type")!="FINISH" or set(finish)!={"type","sig"}:raise HandshakeRefused("malformed")
    try:client_signature=sync_crypto.unb64(finish["sig"],sync_crypto.SIGNATURE_LENGTH)
    except sync_crypto.SyncCryptoError:raise HandshakeRefused("malformed") from None
    _verify(client_public,client_signed_data(transcript_bytes,server_signature),client_signature)
    keys=_derive(private,hello["eph"],transcript_bytes,server_signature,client_signature)
    del private
    common=sorted(set(features)&set(hello["features"]))
    extra={"clock":clock} if clock else {}
    return session_module.Session(reader,writer,"server",keys,hello["device"],client_public,identity,chosen,common,**extra)
