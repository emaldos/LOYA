import atexit,glob,os,secrets,shutil,socket,subprocess,tempfile,time,unittest
from Cores import db_dialect,hidden_process
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_VARIABLE="LOYA_TEST_ENGINE"
DSN_VARIABLE="LOYA_TEST_PG_DSN"
BINARIES_VARIABLE="LOYA_TEST_PG_BIN"
SUPERUSER="loya_test"
START_SECONDS=60
_STATE={"checked":False,"conninfo":None,"reason":"","server":None,"templates":{}}
def test_engine():
    return db_dialect.normalize_engine(os.environ.get(ENGINE_VARIABLE) or db_dialect.SQLITE)
def executable(folder,name):
    path=os.path.join(folder,"bin",name+(".exe" if os.name=="nt" else ""))
    return path if os.path.isfile(path) else None
def binaries_folder():
    configured=os.environ.get(BINARIES_VARIABLE,"").strip()
    candidates=[configured] if configured else sorted(glob.glob(os.path.join(ROOT,"Runtime","pg","*")),reverse=True)
    for folder in candidates:
        if folder and executable(folder,"initdb") and executable(folder,"postgres"):return folder
    return None
def free_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1",0))
        return probe.getsockname()[1]
def make_conninfo(base="",**keywords):
    return db_dialect.psycopg_module().conninfo.make_conninfo(base,**keywords)
def run_admin(conninfo,sql):
    psycopg=db_dialect.psycopg_module()
    with psycopg.connect(conninfo,autocommit=True,connect_timeout=10) as connection:connection.execute(sql)
class ScratchServer:
    def __init__(self,folder):
        self.folder=folder
        self.base=tempfile.mkdtemp(prefix="loya_test_pg_")
        self.data=os.path.join(self.base,"data")
        self.log_path=os.path.join(self.base,"server.log")
        self.password="test-"+secrets.token_hex(16)
        self.port=None
        self.process=None
        self.log=None
    def conninfo(self,dbname="postgres"):
        return make_conninfo(host="127.0.0.1",port=self.port,user=SUPERUSER,password=self.password,dbname=dbname)
    def log_tail(self):
        try:
            with open(self.log_path,"r",encoding="utf-8",errors="replace") as handle:return handle.read()[-1500:].strip()
        except OSError:
            return ""
    def initialize(self):
        password_file=os.path.join(self.base,"password.txt")
        with open(password_file,"w",encoding="utf-8") as handle:handle.write(self.password)
        try:
            with open(self.log_path,"ab") as log:
                result=subprocess.run([executable(self.folder,"initdb"),"-D",self.data,"-U",SUPERUSER,"-E","UTF8","--locale=C","--auth=scram-sha-256","--pwfile",password_file,"--no-sync"],stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,creationflags=hidden_process.hidden_process_flags(),timeout=300)
        finally:
            os.remove(password_file)
        if result.returncode!=0:raise RuntimeError("initdb failed: "+self.log_tail())
    def launch(self):
        self.port=free_port()
        socket_folder="" if os.name=="nt" else self.base
        arguments=[executable(self.folder,"postgres"),"-D",self.data,"-p",str(self.port),"-c","listen_addresses=127.0.0.1","-c","unix_socket_directories="+socket_folder,"-c","fsync=off","-c","synchronous_commit=off","-c","full_page_writes=off","-c","max_connections=50"]
        self.log=open(self.log_path,"ab")
        self.process=subprocess.Popen(arguments,stdout=self.log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,creationflags=hidden_process.hidden_process_flags(new_group=True))
    def wait_ready(self):
        psycopg=db_dialect.psycopg_module()
        deadline=time.monotonic()+START_SECONDS
        while time.monotonic()<deadline:
            if self.process.poll() is not None:return False
            try:
                psycopg.connect(self.conninfo(),connect_timeout=2).close()
                return True
            except psycopg.Error:
                time.sleep(0.2)
        return False
    def start(self):
        self.initialize()
        for _ in range(3):
            self.launch()
            if self.wait_ready():return self
            self.stop_process()
        raise RuntimeError("the server did not accept connections: "+self.log_tail())
    def stop_process(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=15)
            self.process=None
        if self.log is not None:
            self.log.close()
            self.log=None
    def stop(self):
        db_dialect.close_pool()
        pg_ctl=executable(self.folder,"pg_ctl")
        if self.process is not None and self.process.poll() is None and pg_ctl:
            try:
                subprocess.run([pg_ctl,"stop","-D",self.data,"-m","fast","-w","-t","20"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,creationflags=hidden_process.hidden_process_flags(),timeout=40)
            except (OSError,subprocess.SubprocessError):
                pass
        self.stop_process()
        shutil.rmtree(self.base,ignore_errors=True)
def discover():
    if not db_dialect.psycopg_available():return None,"PostgreSQL tests need psycopg 3 (the optional postgres group in Requirements.json)"
    configured=os.environ.get(DSN_VARIABLE,"").strip()
    if configured:return configured,""
    folder=binaries_folder()
    if folder is None:return None,"no PostgreSQL server for tests: set %s to a server that may create databases, or %s to a folder holding bin/initdb and bin/postgres"%(DSN_VARIABLE,BINARIES_VARIABLE)
    server=ScratchServer(folder)
    try:
        server.start()
    except Exception as error:
        server.stop()
        return None,"the scratch PostgreSQL server from %s did not start: %s"%(folder,error)
    _STATE["server"]=server
    atexit.register(server.stop)
    return server.conninfo(),""
def server_conninfo():
    if not _STATE["checked"]:
        _STATE["checked"]=True
        _STATE["conninfo"],_STATE["reason"]=discover()
    return _STATE["conninfo"],_STATE["reason"]
def stop_server():
    server=_STATE["server"]
    if server is not None:
        server.stop()
        _STATE["server"]=None
        _STATE["checked"]=False
    _STATE["templates"]={}
def create_database(admin_conninfo,name,template="template0"):
    run_admin(admin_conninfo,"CREATE DATABASE %s TEMPLATE %s ENCODING 'UTF8' LC_COLLATE 'C' LC_CTYPE 'C'"%(name,template))
def drop_database(admin_conninfo,name):
    db_dialect.close_pool(make_conninfo(admin_conninfo,dbname=name))
    try:
        run_admin(admin_conninfo,"DROP DATABASE IF EXISTS %s WITH (FORCE)"%name)
    except Exception:
        pass
def schema_template(admin_conninfo):
    name=_STATE["templates"].get(admin_conninfo)
    if name:return name
    from Cores import pg_schema
    name="loya_template_%d_%s"%(os.getpid(),secrets.token_hex(4))
    create_database(admin_conninfo,name)
    connection=db_dialect.connect_postgres(make_conninfo(admin_conninfo,dbname=name),pooled=False)
    try:
        pg_schema.migrate(connection)
    finally:
        connection.close()
    _STATE["templates"][admin_conninfo]=name
    atexit.register(drop_database,admin_conninfo,name)
    return name
class TestDatabase:
    def __init__(self,admin_conninfo,name):
        self.admin_conninfo=admin_conninfo
        self.name=name
        self.conninfo=make_conninfo(admin_conninfo,dbname=name)
    @classmethod
    def create(cls,schema=False):
        admin_conninfo,reason=server_conninfo()
        if not admin_conninfo:raise unittest.SkipTest(reason)
        name="loya_test_%d_%s"%(os.getpid(),secrets.token_hex(4))
        try:
            create_database(admin_conninfo,name,schema_template(admin_conninfo) if schema else "template0")
        except Exception as error:
            raise unittest.SkipTest("cannot create a database on the PostgreSQL test server: %s"%error)
        return cls(admin_conninfo,name)
    def drop(self):
        drop_database(self.admin_conninfo,self.name)
