import asyncio,hashlib,os,shutil,ssl,sys,tempfile
from Cores.Services.teamchat import identity as identity_module
from Cores.Services.teamchat import limits
ALLOWED_SUITES=("TLS_AES_256_GCM_SHA384","TLS_CHACHA20_POLY1305_SHA256","TLS_AES_128_GCM_SHA256")
PREFERRED_GROUPS=("X25519MLKEM768","X25519","secp256r1","secp384r1")
ALPN_CHAT="loya-chat/1"
ALPN_PAIR="loya-pair/1"
CIPHER_STRING="@SECLEVEL=3:ECDHE+AESGCM:ECDHE+CHACHA20"
NO_CHECK_TIME=0x200000
SECURITY_LEVEL=3
class TlsRefused(Exception):
    def __init__(self,reason):
        super().__init__(reason)
        self.reason=reason
def _tls13_names(ciphers):return [entry.get("name","") for entry in ciphers if entry.get("protocol")=="TLSv1.3"]
def _base(purpose,alpn):
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if purpose=="server" else ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version=ssl.TLSVersion.TLSv1_3
    context.maximum_version=ssl.TLSVersion.TLSv1_3
    context.options|=ssl.OP_NO_COMPRESSION|ssl.OP_NO_RENEGOTIATION|ssl.OP_NO_TICKET
    context.set_ciphers(CIPHER_STRING)
    if hasattr(context,"set_ciphersuites"):context.set_ciphersuites(":".join(ALLOWED_SUITES))
    if hasattr(context,"set_groups"):
        try:context.set_groups(":".join(PREFERRED_GROUPS))
        except (ssl.SSLError,ValueError):context.set_groups(":".join(PREFERRED_GROUPS[1:]))
    context.keylog_filename=None
    context.post_handshake_auth=False
    if purpose=="server":context.num_tickets=0
    context.check_hostname=False
    context.verify_flags|=ssl.VERIFY_X509_STRICT|ssl.VERIFY_X509_PARTIAL_CHAIN|NO_CHECK_TIME
    context.set_alpn_protocols([alpn])
    return context
def check_platform(ciphers=None):
    result={"ok":False,"suites":[],"openssl":ssl.OPENSSL_VERSION,"python":sys.version.split()[0],"message":""}
    if not getattr(ssl,"HAS_TLSv1_3",False):
        result["message"]="The local OpenSSL has no TLS 1.3. Team chat cannot start."
        return result
    try:
        context=_base("server",ALPN_CHAT)
        names=_tls13_names(context.get_ciphers() if ciphers is None else ciphers)
    except (ssl.SSLError,ValueError) as error:
        result["message"]=f"The local OpenSSL refused the Team chat TLS settings ({type(error).__name__})."
        return result
    result["suites"]=names
    outside=[name for name in names if name not in ALLOWED_SUITES]
    if outside:
        result["message"]="The system OpenSSL settings add TLS 1.3 suites outside the Team chat allowlist ("+", ".join(outside)+"). Check the crypto policy, openssl.cnf or the OPENSSL_CONF variable."
        return result
    if not names:
        result["message"]="The local OpenSSL offers no TLS 1.3 suite from the allowlist."
        return result
    if getattr(context,"security_level",SECURITY_LEVEL)<SECURITY_LEVEL:
        result["message"]="The local OpenSSL does not accept security level 3."
        return result
    result["ok"]=True
    return result
def _load_chain(context,cert_path,key_path,password):context.load_cert_chain(cert_path,key_path,password=password)
def _load_identity(context,identity):
    password=identity_module.random_password()
    folder=tempfile.mkdtemp(prefix="loya_tc_")
    try:
        if os.name!="nt":os.chmod(folder,0o700)
        cert_path=os.path.join(folder,"cert.pem")
        key_path=os.path.join(folder,"key.pem")
        for path,data in ((cert_path,identity.cert_pem.encode("ascii")),(key_path,identity_module.encrypted_private_pem(identity.private_key(),password))):
            handle=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
            try:os.write(handle,data)
            finally:os.close(handle)
        _load_chain(context,cert_path,key_path,password)
    finally:shutil.rmtree(folder,ignore_errors=True)
def _trust(context,peer_certs):
    pems=[identity_module.cert_pem(cert) for cert in peer_certs or [] if cert]
    if pems:context.load_verify_locations(cadata="\n".join(pems))
def server_context(identity,peer_certs):
    context=_base("server",ALPN_CHAT)
    context.verify_mode=ssl.CERT_REQUIRED
    _load_identity(context,identity)
    _trust(context,peer_certs)
    return context
def client_context(identity,peer_cert):
    if not peer_cert:raise TlsRefused("unpaired")
    context=_base("client",ALPN_CHAT)
    context.verify_mode=ssl.CERT_REQUIRED
    _load_identity(context,identity)
    _trust(context,[peer_cert])
    return context
def pairing_server_context(identity):
    context=_base("server",ALPN_PAIR)
    context.verify_mode=ssl.CERT_NONE
    _load_identity(context,identity)
    return context
def pairing_client_context(identity=None):
    context=_base("client",ALPN_PAIR)
    context.verify_mode=ssl.CERT_NONE
    return context
def check_negotiated(ssl_object,alpn=None):
    if ssl_object is None:raise TlsRefused("tls_version")
    if ssl_object.version()!="TLSv1.3":raise TlsRefused("tls_version")
    cipher=ssl_object.cipher()
    if not cipher or cipher[0] not in ALLOWED_SUITES:raise TlsRefused("suite")
    if ssl_object.compression() is not None:raise TlsRefused("compression")
    if alpn is not None and ssl_object.selected_alpn_protocol()!=alpn:raise TlsRefused("alpn")
    return {"version":ssl_object.version(),"suite":cipher[0],"bits":cipher[2]}
def peer_cert_der(ssl_object):
    der=ssl_object.getpeercert(binary_form=True) if ssl_object is not None else None
    if not der:raise TlsRefused("unpaired")
    return der
def peer_spki(ssl_object):
    try:return identity_module.spki_sha256(peer_cert_der(ssl_object))
    except identity_module.IdentityError:raise TlsRefused("pin_mismatch") from None
async def accept_tls(reader,writer,context,timeout=limits.HANDSHAKE_SECONDS):
    try:await writer.start_tls(context,ssl_handshake_timeout=timeout)
    except (ssl.SSLError,OSError,asyncio.TimeoutError,ConnectionError):raise TlsRefused("handshake") from None
    return writer.get_extra_info("ssl_object")
async def connect_tls(address,port,context,local_address=None,timeout=limits.HANDSHAKE_SECONDS):
    try:reader,writer=await asyncio.wait_for(asyncio.open_connection(str(address),int(port),ssl=context,server_hostname="",local_addr=(local_address,0) if local_address else None,ssl_handshake_timeout=timeout),timeout+1)
    except (ssl.SSLError,OSError,asyncio.TimeoutError,ConnectionError):raise TlsRefused("handshake") from None
    return reader,writer
def spki_bytes(spki_hex):return bytes.fromhex(str(spki_hex))
def digest(data):return hashlib.sha256(bytes(data)).digest()
