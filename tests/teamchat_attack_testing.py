import asyncio,contextlib,datetime,logging,os,shutil,socket,ssl,subprocess,sys,time
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import teamchat_testing as testing
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.x509.oid import NameOID
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import audit,frames,handshake,identity as identity_module,limits,netpolicy,store,tls
HOST=testing.HOST
OPENSSL=shutil.which("openssl")
MARKER="t4-planted-message-7f3a9c"
class Trap(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records=[]
        self.audits=[]
    def emit(self,record):
        try:text=record.getMessage()
        except Exception:text=str(record.msg)
        if record.exc_info:text+="\n"+logging.Formatter().formatException(record.exc_info)
        self.records.append(text)
    def audit(self,event,detail,success):self.audits.append((event,detail,success))
    def events(self):return [event for event,_detail,_success in self.audits]
    def texts(self):return self.records+[f"{event} {detail}" for event,detail,_success in self.audits]
@contextlib.contextmanager
def trapped_logs():
    trap=Trap()
    root=logging.getLogger()
    level=root.level
    root.addHandler(trap)
    root.setLevel(logging.DEBUG)
    audit._refusals.clear()
    try:
        with mock.patch.object(audit,"_sink",trap.audit):yield trap
    finally:
        root.removeHandler(trap)
        root.setLevel(level)
        audit._refusals.clear()
def new_device():
    identity,secrets_store,_settings=testing.new_identity_with_store()
    return identity,secrets_store
def identity_secrets(identity,secrets_store):
    private=secrets_store[identity_module.SECRET_DEVICE_KEY]
    beacon=secrets_store[identity_module.SECRET_BEACON_KEY]
    return [private,beacon,sync_crypto.unb64(private).hex(),sync_crypto.unb64(beacon).hex()]
def session_secrets(session):
    keys=[bytes(item) for item in session.key_material()]
    return [key.hex() for key in keys if any(key)]+[sync_crypto.b64(key) for key in keys if any(key)]
def assert_clean(case,trap,secrets):
    blob="\n".join(trap.texts())
    for secret in secrets:
        if secret:case.assertNotIn(secret,blob)
    case.assertNotIn(MARKER,blob)
def wiped(session):return all(bytes(item)==bytes(len(item)) for item in session.key_material())
def forge_certificate(common_name,signer=None,issuer_name=None,public_key=None,ca=True):
    private=Ed25519PrivateKey.generate()
    subject=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,common_name)])
    issuer=issuer_name or subject
    now=datetime.datetime.now(datetime.timezone.utc)
    key=public_key or private.public_key()
    builder=x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key).serial_number(x509.random_serial_number())
    builder=builder.not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=30))
    builder=builder.add_extension(x509.BasicConstraints(ca=ca,path_length=0 if ca else None),critical=True)
    builder=builder.add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=ca,crl_sign=False,encipher_only=False,decipher_only=False),critical=True)
    builder=builder.add_extension(x509.SubjectKeyIdentifier.from_public_key(key),critical=False)
    signing_key=signer or private
    builder=builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signing_key.public_key()),critical=False)
    certificate=builder.sign(signing_key,None)
    return private,certificate
def write_pem(folder,name,private,certificate,chain=()):
    cert_path=os.path.join(folder,name+".crt")
    key_path=os.path.join(folder,name+".key")
    with open(cert_path,"wb") as handle:handle.write(b"".join(item.public_bytes(serialization.Encoding.PEM) for item in (certificate,)+tuple(chain)))
    with open(key_path,"wb") as handle:handle.write(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    return cert_path,key_path
def raw_client_context(cert_path=None,key_path=None,alpn=(tls.ALPN_CHAT,),trust_pem=None,maximum=ssl.TLSVersion.TLSv1_3,minimum=ssl.TLSVersion.TLSv1_2):
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname=False
    context.minimum_version=minimum
    context.maximum_version=maximum
    if trust_pem:
        context.verify_mode=ssl.CERT_REQUIRED
        context.verify_flags|=ssl.VERIFY_X509_PARTIAL_CHAIN|tls.NO_CHECK_TIME
        context.load_verify_locations(cadata=trust_pem)
    else:context.verify_mode=ssl.CERT_NONE
    if cert_path:context.load_cert_chain(cert_path,key_path)
    if alpn:context.set_alpn_protocols(list(alpn))
    return context
class ChatServer:
    def __init__(self,identity,peers,tls_timeout=limits.HANDSHAKE_SECONDS,hello_timeout=limits.HANDSHAKE_SECONDS,read=True,context=None):
        self.identity=identity
        self.peers={peer.device_id:testing.peer_record(peer) for peer in peers}
        self.context=context or tls.server_context(identity,[peer.cert_pem for peer in peers])
        self.tls_timeout=tls_timeout
        self.hello_timeout=hello_timeout
        self.read=read
        self.outcomes=[]
        self.sessions=[]
        self.received=[]
        self.reused=[]
        self.tls_done=0
    async def start(self):
        self.server,self.port=await testing.start_server(self.handle)
        return self
    async def handle(self,reader,writer):
        session=None
        try:
            ssl_object=await tls.accept_tls(reader,writer,self.context,timeout=self.tls_timeout)
            self.tls_done+=1
            self.reused.append(ssl_object.session_reused)
            session=await handshake.server(reader,writer,self.identity,self.peers.get,timeout=self.hello_timeout)
            self.sessions.append(session)
            self.outcomes.append(("session",session.peer_device))
        except (tls.TlsRefused,handshake.HandshakeRefused) as error:self.outcomes.append(("refused",error.reason))
        except Exception as error:self.outcomes.append(("error",type(error).__name__))
        if session is None:
            try:writer.transport.abort()
            except Exception:pass
            return
        while self.read and not session.closed:
            try:self.received.append(("frame",)+tuple(await session.recv()))
            except Exception as error:
                self.received.append(("closed",getattr(error,"reason",type(error).__name__)))
                break
    async def wait(self,count=1,timeout=8.0,source="outcomes"):
        end=time.monotonic()+timeout
        while len(getattr(self,source))<count and time.monotonic()<end:await asyncio.sleep(0.02)
        return list(getattr(self,source))
    def close(self):
        for session in self.sessions:session.abort("test")
        self.server.close()
async def dial(client_identity,server_identity,port,peer=None):
    reader,writer=await tls.connect_tls(HOST,port,tls.client_context(client_identity,server_identity.cert_pem))
    return await handshake.client(reader,writer,client_identity,peer or testing.peer_record(server_identity),timeout=5)
async def raw_tls(port,context,local_address=None):
    return await asyncio.wait_for(asyncio.open_connection(HOST,port,ssl=context,server_hostname="",local_addr=(local_address,0) if local_address else None),10)
async def closed_soon(reader,timeout=3.0):
    try:
        data=await asyncio.wait_for(reader.read(65536),timeout)
        while data:data=await asyncio.wait_for(reader.read(65536),timeout)
        return True
    except TimeoutError:return False
    except (ConnectionError,OSError,ssl.SSLError):return True
def openssl(port,*options,cert=None,stdin=b"",alpn=tls.ALPN_CHAT,timeout=20):
    command=[OPENSSL,"s_client","-connect",f"{HOST}:{port}",*options]
    if alpn:command+=["-alpn",alpn]
    if cert:command+=["-cert",cert[0],"-key",cert[1]]
    try:result=subprocess.run(command,input=stdin,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:return ""
    return result.stdout.decode("utf-8","replace")+result.stderr.decode("utf-8","replace")
class FakeDatabase:
    def __init__(self,peers):self.peers=peers
    def run(self,function,*arguments):
        if function is store.peers:return [dict(peer) for peer in self.peers]
        return []
def runtime_peer(identity,secrets_store=None,address="",port=0):
    record=testing.peer_record(identity)
    record.update(address=address,port=port,beacon_key=(secrets_store or {}).get(identity_module.SECRET_BEACON_KEY,""))
    return record
def free_port_pair():
    for _attempt in range(200):
        port=testing.free_port()
        if port>=65534:continue
        try:
            with socket.socket() as first,socket.socket() as second:
                first.bind((HOST,port));second.bind((HOST,port+1))
            return port
        except OSError:continue
    raise RuntimeError("no free port pair")
class RuntimeHarness:
    def __init__(self,identity,peers,prefix=8,address=HOST,discovery="off"):
        from Cores.Services.teamchat import server,service
        self.chat=service.TeamChat()
        self.chat.database=FakeDatabase(peers)
        self.chat.identity=identity
        self.chat.interfaces=lambda:[{"name":"lo","description":"loopback for tests","address":address,"prefix":prefix,"family":"ipv4","vpn":False,"profile":""}]
        self.port=free_port_pair()
        self.address=address
        self.discovery=discovery
        self.runtime=server.Runtime(self.chat)
        self.entered=[]
        inner=self.runtime._authenticate_inbound
        async def counted(reader,writer,peer_address):
            self.entered.append(peer_address)
            return await inner(reader,writer,peer_address)
        self.runtime._authenticate_inbound=counted
    def start(self):
        self.runtime.start({"bind_address":self.address,"port":str(self.port),"discovery":self.discovery,"same_subnet":"1","label":"Alpha"})
        self.chat.runtime=self.runtime
        return self
    def call(self,coroutine,timeout=5):return self.runtime._threadsafe(coroutine,timeout)
    def stop(self):
        try:self.chat.stop("exit",audit=False)
        except Exception:pass
def port_open(port,address=HOST):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((address,port))==0
def port_bindable(port,address=HOST):
    with socket.socket() as probe:
        if os.name!="nt":probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:probe.bind((address,port))
        except OSError:return False
        return True
class CleanLogs:
    def setUp(self):
        self.stack=contextlib.ExitStack()
        self.trap=self.stack.enter_context(trapped_logs())
        self.secrets=list(getattr(self,"class_secrets",[]))
    def tearDown(self):
        self.stack.close()
        assert_clean(self,self.trap,self.secrets)
def hello_frame(device_id):return {"type":"HELLO","proto":handshake.PROTO,"versions":[1],"device":device_id,"eph":sync_crypto.b64(os.urandom(32)),"nonce":sync_crypto.b64(os.urandom(32)),"features":[]}
class Impostor:
    def __init__(self,claimed,real):
        self.device_id=claimed.device_id
        self.spki_sha256=real.spki_sha256
        self.real=real
    def sign(self,data):return self.real.sign(data)
