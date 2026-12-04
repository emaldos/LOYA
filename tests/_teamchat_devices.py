import os,socket,sys,time,types,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver
from Cores.Services import security_service
from Cores.Services.teamchat import netpolicy,service,store
PIN="4821937650"
HOST="127.0.0.1"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
LOOPBACK={"name":"lo","description":"Loopback for tests","address":HOST,"prefix":8,"family":"ipv4","scope":"","vpn":False,"cgnat":False,"allowed":True,"profile":"","assumed_prefix":False}
def loopback_netif():return types.SimpleNamespace(interfaces=lambda include_profile=True:[dict(LOOPBACK)])
def free_port_pair():
    for _attempt in range(200):
        with socket.socket() as probe:
            probe.bind((HOST,0))
            port=probe.getsockname()[1]
        if port>=65534:continue
        try:
            with socket.socket() as first,socket.socket() as second:
                first.bind((HOST,port));second.bind((HOST,port+1))
            return port
        except OSError:continue
    raise RuntimeError("no free port pair")
def wait_for(condition,timeout=15.0,step=0.05):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            value=condition()
            if value:return value
        except Exception:pass
        time.sleep(step)
    return condition()
class MarkerFile:
    def __init__(self):self.value=""
    def read(self):return self.value
    def write(self,value):self.value=value
def new_chat(path=None):
    marker=MarkerFile()
    chat=service.TeamChat(path,core={"netif":loopback_netif()},install_marker_reader=marker.read,install_marker_writer=marker.write)
    chat.marker=marker
    return chat
def second_database(folder,name):
    path=os.path.join(folder,name)
    con=db_driver.connect(path,key=common_db.session_key())
    try:
        common_db.ensure_schema(con)
        con.commit()
    finally:con.close()
    return path
class TeamChatCase(unittest.TestCase):
    encrypted=True
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
        self.kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
        self.loopback=netpolicy._LOOPBACK_FOR_TESTS
        netpolicy._LOOPBACK_FOR_TESTS=True
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        if self.encrypted:
            ok,message=security_service.set_encryption(True,new_pin=PIN)
            if not ok:raise AssertionError(message)
        self.chats=[]
        self.used_ports=set()
    def chat(self,second=False):
        chat=new_chat(second_database(self.dir,f"peer_{len(self.chats)}.db") if second else None)
        self.chats.append(chat)
        return chat
    def configure(self,chat,label):
        port=free_port_pair()
        while {port,port+1}&self.used_ports:port=free_port_pair()
        self.used_ports|={port,port+1}
        chat.settings_set({"bind_address":HOST,"port":port,"label":label})
        return port
    def tearDown(self):
        for chat in self.chats:
            try:chat.stop("exit",audit=False)
            except Exception:pass
        netpolicy._LOOPBACK_FOR_TESTS=self.loopback
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self.kdf
        self.isolated.stop()
def audit_text():
    rows=security_service.list_audit_events(1000)
    return "\n".join(str(row) for row in rows)
def store_ready():return store.encryption_ready()
