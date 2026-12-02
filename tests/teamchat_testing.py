import asyncio,contextlib,os,shutil,socket,sys,tempfile,threading
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
from Cores.Services.teamchat import handshake,identity as identity_module,netpolicy,pairing,tls
HOST="127.0.0.1"
class FakeClock:
    def __init__(self,start=1000.0):self.now=float(start)
    def __call__(self):return self.now
    def advance(self,seconds):self.now+=float(seconds)
def new_identity():
    secrets_store={}
    settings={}
    return identity_module.load_or_create(secrets_store.get,secrets_store.__setitem__,settings)
def new_identity_with_store():
    secrets_store={}
    settings={}
    return identity_module.load_or_create(secrets_store.get,secrets_store.__setitem__,settings),secrets_store,settings
def peer_record(identity,state="active"):return {"device_id":identity.device_id,"label":"peer","public_key":identity.public_key_b64,"spki_sha256":identity.spki_sha256,"cert_pem":identity.cert_pem,"state":state}
@contextlib.contextmanager
def loopback_allowed():
    previous=netpolicy._LOOPBACK_FOR_TESTS
    netpolicy._LOOPBACK_FOR_TESTS=True
    try:yield
    finally:netpolicy._LOOPBACK_FOR_TESTS=previous
def run(coroutine,timeout=60):
    async def bounded():return await asyncio.wait_for(coroutine,timeout)
    return asyncio.run(bounded())
def temp_folder():return tempfile.mkdtemp(prefix="loya_tc_test_")
async def start_server(handler):
    server=await asyncio.start_server(handler,HOST,0)
    return server,server.sockets[0].getsockname()[1]
async def tls_listener(context,on_tls,outcomes=None):
    outcomes=outcomes if outcomes is not None else []
    async def handle(reader,writer):
        try:
            await tls.accept_tls(reader,writer,context)
            outcomes.append(("tls",None))
            if on_tls is not None:await on_tls(reader,writer)
        except Exception as error:outcomes.append(("error",getattr(error,"reason",type(error).__name__)))
        finally:
            try:writer.close()
            except Exception:pass
    server,port=await start_server(handle)
    return server,port,outcomes
async def session_pair(server_identity,client_identity,lookup=None,client_peer=None,clock=None):
    loop=asyncio.get_running_loop()
    future=loop.create_future()
    future.add_done_callback(lambda done:None if done.cancelled() else done.exception())
    server_context=tls.server_context(server_identity,[client_identity.cert_pem])
    client_context=tls.client_context(client_identity,server_identity.cert_pem)
    lookup=lookup or (lambda device:peer_record(client_identity) if device==client_identity.device_id else None)
    async def handle(reader,writer):
        try:
            await tls.accept_tls(reader,writer,server_context)
            session=await handshake.server(reader,writer,server_identity,lookup,clock=clock)
            if not future.done():future.set_result(session)
        except Exception as error:
            if not future.done():future.set_exception(error)
            writer.close()
    server,port=await start_server(handle)
    reader,writer=await tls.connect_tls(HOST,port,client_context)
    client=await handshake.client(reader,writer,client_identity,client_peer or peer_record(server_identity),clock=clock)
    accepted=await future
    return client,accepted,server
async def pairing_pair(responder_identity,initiator_identity,responder_label="Alpha",initiator_label="Bravo"):
    loop=asyncio.get_running_loop()
    responder=pairing.Responder(responder_identity,responder_label,47820)
    initiator=pairing.Initiator(initiator_identity,initiator_label,47830)
    server_context=tls.pairing_server_context(responder_identity)
    done=loop.create_future()
    async def handle(reader,writer):
        try:
            await tls.accept_tls(reader,writer,server_context)
            result=await responder.run(reader,writer)
            if not done.done():done.set_result(result)
        except Exception as error:
            if not done.done():done.set_exception(error)
    server,port=await start_server(handle)
    reader,writer=await tls.connect_tls(HOST,port,tls.pairing_client_context(initiator_identity))
    return responder,initiator,initiator.run(reader,writer),done,server
class LoopThread:
    def __init__(self):
        self.loop=asyncio.new_event_loop()
        self.thread=threading.Thread(target=self.loop.run_forever,daemon=True)
        self.thread.start()
    def call(self,coroutine,timeout=30):return asyncio.run_coroutine_threadsafe(coroutine,self.loop).result(timeout)
    def stop(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(5)
        self.loop.close()
def free_port():
    with socket.socket() as sock:
        sock.bind((HOST,0))
        return sock.getsockname()[1]
def write_plain_identity(identity,folder):
    from cryptography.hazmat.primitives import serialization
    cert_path=os.path.join(folder,f"{identity.device_id}.crt")
    key_path=os.path.join(folder,f"{identity.device_id}.key")
    with open(cert_path,"w",encoding="ascii") as handle:handle.write(identity.cert_pem)
    with open(key_path,"wb") as handle:handle.write(identity_module.private_key_object(identity.private_key()).private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    return cert_path,key_path
def remove_folder(folder):shutil.rmtree(folder,ignore_errors=True)
