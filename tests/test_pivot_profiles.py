import base64,http.client,http.server,json,os,select,socket,socketserver,stat,struct,sys,threading,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Bridge import pivot_api
from Cores.Services import ext_agents_service as agents
from Cores.Services import flow_nodes as nodes
from Cores.Services import pivot_http
from Cores.Services import pivot_profiles as pivot
from Cores.Services import security_service as security
from Cores.Services import terminal_service as terminal
from Cores.Services.projects import store as projects
from Cores.Services.scope import gate,store as scope_store
PASSWORD="Pv_T0p-Secret.42"
BINARY="/usr/bin/proxychains4"
REAL_PROXYCHAINS_PATH=pivot.proxychains_path
def entry(value):return {"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}
ROWS=[{"id":"t-web","name":"web01","status":"live","schema":2,"kind":"host","values":{},"profile":{"fields":{"scope.included_ranges":[entry("192.0.2.0/24")]},"records":{}}}]
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
class Origin(http.server.BaseHTTPRequestHandler):
    seen=[]
    def log_message(self,*arguments):pass
    def do_GET(self):
        Origin.seen.append({"path":self.path,"headers":{name.lower():value for name,value in self.headers.items()}})
        if self.path=="/moved":
            self.send_response(302);self.send_header("Location","http://169.254.169.254/latest");self.send_header("Content-Length","0");self.end_headers()
            return
        data=json.dumps({"path":self.path}).encode("utf-8")
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers()
        self.wfile.write(data)
def relay(first,second):
    try:
        while True:
            ready=select.select([first,second],[],[],5)[0]
            if not ready:return
            for source in ready:
                chunk=source.recv(65536)
                if not chunk:return
                (second if source is first else first).sendall(chunk)
    except OSError:return
class Proxy(http.server.BaseHTTPRequestHandler):
    seen=[]
    def log_message(self,*arguments):pass
    def do_GET(self):
        Proxy.seen.append({"method":"GET","target":self.path,"authorization":self.headers.get("Proxy-Authorization") or ""})
        parts=http.client.urlsplit(self.path)
        connection=http.client.HTTPConnection(parts.hostname,parts.port or 80,timeout=10)
        connection.request("GET",parts.path or "/",headers={name:value for name,value in self.headers.items() if not name.lower().startswith("proxy-")})
        answer=connection.getresponse();data=answer.read();connection.close()
        self.send_response(answer.status)
        for name,value in answer.getheaders():
            if name.lower() not in ("transfer-encoding","connection"):self.send_header(name,value)
        self.end_headers()
        self.wfile.write(data)
    def do_CONNECT(self):
        Proxy.seen.append({"method":"CONNECT","target":self.path,"authorization":self.headers.get("Proxy-Authorization") or ""})
        host,_mark,port=self.path.rpartition(":")
        try:upstream=socket.create_connection((host.strip("[]"),int(port)),5)
        except OSError:
            self.send_error(502)
            return
        self.send_response(200,"Connection established");self.end_headers()
        relay(self.connection,upstream)
        upstream.close()
class Socks(socketserver.BaseRequestHandler):
    seen=[]
    login=None
    def take(self,size):
        data=b""
        while len(data)<size:
            chunk=self.request.recv(size-len(data))
            if not chunk:raise OSError("closed")
            data+=chunk
        return data
    def handle(self):
        try:self.serve()
        except OSError:pass
    def serve(self):
        version,count=self.take(2)
        methods=self.take(count)
        if version!=5:return
        if Socks.login:
            if 2 not in methods:
                self.request.sendall(b"\x05\xff")
                return
            self.request.sendall(b"\x05\x02")
            self.take(1)
            name=self.take(self.take(1)[0]);secret=self.take(self.take(1)[0])
            ok=(name.decode(),secret.decode())==Socks.login
            self.request.sendall(b"\x01\x00" if ok else b"\x01\x01")
            if not ok:return
        else:self.request.sendall(b"\x05\x00")
        _version,_command,_reserved,kind=self.take(4)
        if kind==1:host=socket.inet_ntoa(self.take(4))
        elif kind==3:host=self.take(self.take(1)[0]).decode()
        else:host=socket.inet_ntop(socket.AF_INET6,self.take(16))
        port=struct.unpack(">H",self.take(2))[0]
        Socks.seen.append({"kind":kind,"host":host,"port":port})
        try:upstream=socket.create_connection((host,port),5)
        except OSError:
            self.request.sendall(b"\x05\x05\x00\x01"+bytes(6))
            return
        self.request.sendall(b"\x05\x00\x00\x01"+bytes(6))
        relay(self.request,upstream)
        upstream.close()
class Socks4(socketserver.BaseRequestHandler):
    seen=[]
    def handle(self):
        try:
            head=self.request.recv(8)
            rest=b""
            while not rest.endswith(b"\x00"):rest+=self.request.recv(1)
            port=struct.unpack(">H",head[2:4])[0];host=socket.inet_ntoa(head[4:8])
            Socks4.seen.append({"host":host,"port":port,"user":rest[:-1].decode()})
            upstream=socket.create_connection((host,port),5)
            self.request.sendall(b"\x00\x5a"+bytes(6))
            relay(self.request,upstream)
            upstream.close()
        except OSError:pass
class ThreadedServer(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
class FakeRun:
    def __init__(self,project_uid,mode="run"):
        self.scope_context={"project_uid":project_uid};self.mode=mode;self.events=[]
    def _event(self,node_id,level,text,kind=None,data=None,quiet=False):self.events.append((node_id,level,text,kind,data))
class PivotCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.origin=http.server.ThreadingHTTPServer(("127.0.0.1",0),Origin)
        cls.proxy=http.server.ThreadingHTTPServer(("127.0.0.1",0),Proxy)
        cls.socks=ThreadedServer(("127.0.0.1",0),Socks)
        cls.socks4=ThreadedServer(("127.0.0.1",0),Socks4)
        cls.servers=[cls.origin,cls.proxy,cls.socks,cls.socks4]
        for server in cls.servers:
            server.daemon_threads=True
            threading.Thread(target=server.serve_forever,daemon=True).start()
        cls.base="http://127.0.0.1:%d"%cls.origin.server_address[1]
    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown();server.server_close()
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        self.addCleanup(self.isolated.stop)
        gate.reset()
        with open(target_profiles.profile_targets_json_path(target_profiles.active_profile_id()),"w",encoding="utf-8") as handle:json.dump(ROWS,handle)
        self.project=projects.create({"name":"Acme","target_ids":["t-web"]})
        self.uid=self.project["uid"]
        self.keyring=FakeKeyring()
        self.audit=[]
        for patch in (mock.patch.object(agents,"_keyring",lambda:self.keyring),mock.patch.object(security,"log_audit_event",lambda event,detail="",success=True:self.audit.append((event,detail,success)))):
            patch.start();self.addCleanup(patch.stop)
        self.addCleanup(pivot.release_all)
        del Origin.seen[:];del Proxy.seen[:];del Socks.seen[:];del Socks4.seen[:]
        Socks.login=None
        pivot._session_passwords.clear()
        absent=mock.patch.object(pivot,"proxychains_path",lambda:"")
        absent.start();self.addCleanup(absent.stop)
    def socks5(self,**changes):
        payload={"type":"socks5","host":"127.0.0.1","port":1080,"uses":list(pivot.USES)}
        payload.update(changes)
        return pivot.save(self.uid,payload)
    def with_proxychains(self):
        patch=mock.patch.object(pivot,"proxychains_path",lambda:BINARY)
        patch.start();self.addCleanup(patch.stop)
    def settings_text(self):
        with open(os.path.join(self.dir,"settings.json"),"r",encoding="utf-8") as handle:return handle.read()
class ValidationTests(PivotCase):
    def test_loopback_and_private_hosts_are_allowed(self):
        for host in ("127.0.0.1","10.10.14.3","192.168.56.1","172.16.0.9","::1","[::1]","localhost","jump.lab.example"):
            self.assertTrue(pivot.check_host(host),host)
        self.assertEqual("::1",pivot.check_host("[::1]"))
        self.assertEqual("jump.lab",pivot.check_host("Jump.Lab."))
    def test_metadata_and_unusable_hosts_are_refused(self):
        for host in ("169.254.169.254","169.254.170.2","100.100.100.200","fd00:ec2::254","::ffff:169.254.169.254","metadata.google.internal","metadata","0.0.0.0","::","224.0.0.1","fe80::1","169.254.10.10","240.0.0.1","2852039166","0x7f.1","127.1","a b","user@host","host/path","back\\slash","","-bad.example","bad\nhost"):
            with self.assertRaises(pivot.PivotError,msg=host):pivot.check_host(host)
    def test_port_range(self):
        self.assertEqual(1080,pivot.check_port("1080"))
        self.assertEqual(65535,pivot.check_port(65535))
        for port in (0,-1,65536,"","abc","10 80",None):
            with self.assertRaises(pivot.PivotError,msg=port):pivot.check_port(port)
    def test_save_needs_a_known_project_and_a_known_type(self):
        with self.assertRaises(pivot.PivotError):pivot.save("pj_0000000000000000",{"type":"socks5","host":"127.0.0.1","port":1080})
        with self.assertRaises(pivot.PivotError):pivot.save("not-a-uid",{"type":"socks5","host":"127.0.0.1","port":1080})
        with self.assertRaises(pivot.PivotError):pivot.save(self.uid,{"type":"vpn","host":"127.0.0.1","port":1080})
        with self.assertRaises(pivot.PivotError):pivot.save(self.uid,{"type":"socks5","host":"169.254.169.254","port":80})
        self.assertEqual("none",pivot.get(self.uid)["type"])
    def test_credentials_cannot_break_out_of_a_config_line(self):
        for name in ("two words","line\nbreak","tab\tname","x"*256):
            with self.assertRaises(pivot.PivotError,msg=name):self.socks5(username=name)
        for secret in ("has space","new\nsocks5 10.0.0.1 1 a b","x"*256):
            with self.assertRaises(pivot.PivotError,msg=secret):self.socks5(username="op",password=secret)
        with self.assertRaises(pivot.PivotError):self.socks5(password=PASSWORD)
        with self.assertRaises(pivot.PivotError):pivot.save(self.uid,{"type":"socks4","host":"127.0.0.1","port":1080,"username":"op","password":PASSWORD})
        with self.assertRaises(pivot.PivotError):pivot.save(self.uid,{"type":"http","host":"127.0.0.1","port":8080,"username":"a:b"})
    def test_proxychains_type_needs_an_absolute_path_and_drops_http_nodes(self):
        for path in ("","relative.conf","C:\\proxychains.conf","/etc/bad\nname"):
            with self.assertRaises(pivot.PivotError,msg=path):pivot.save(self.uid,{"type":"proxychains","conf_path":path})
        view=pivot.save(self.uid,{"type":"proxychains","conf_path":"/etc/proxychains4.conf","uses":list(pivot.USES)})
        self.assertEqual(["terminal","chain_commands","tools"],view["uses"])
        self.assertEqual("via proxychains proxychains4.conf",view["label"])
    def test_stored_rows_are_cleaned_on_read(self):
        self.socks5()
        with open(os.path.join(self.dir,"settings.json"),"r",encoding="utf-8") as handle:data=json.load(handle)
        data[pivot.SETTINGS_KEY][self.uid]["host"]="169.254.169.254"
        data[pivot.SETTINGS_KEY]["bad uid"]={"type":"socks5","host":"127.0.0.1","port":1}
        with open(os.path.join(self.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump(data,handle)
        self.assertEqual({},pivot.statuses())
        self.assertEqual("none",pivot.get(self.uid)["type"])
class SecretTests(PivotCase):
    def test_password_goes_to_the_keyring_and_never_to_settings(self):
        view=self.socks5(username="op",password=PASSWORD)
        self.assertEqual((True,"keyring"),(view["password_stored"],view["password_store"]))
        self.assertNotIn("password",{key for key in view if key not in ("password_stored","password_store")})
        self.assertNotIn(PASSWORD,self.settings_text())
        self.assertNotIn(PASSWORD,json.dumps(pivot.get(self.uid)))
        self.assertEqual([PASSWORD],list(self.keyring.items.values()))
        self.assertEqual(PASSWORD,pivot.http_proxy(self.uid)["password"])
    def test_password_is_kept_on_an_edit_and_dropped_when_cleared_or_the_login_changes(self):
        self.socks5(username="op",password=PASSWORD)
        self.assertTrue(self.socks5(username="op",port=1081)["password_stored"])
        self.assertEqual(PASSWORD,pivot.http_proxy(self.uid)["password"])
        self.assertFalse(self.socks5(username="other")["password_stored"])
        self.assertEqual({},self.keyring.items)
        self.socks5(username="op",password=PASSWORD)
        self.assertFalse(self.socks5(username="op",clear_password=True)["password_stored"])
        self.assertEqual({},self.keyring.items)
    def test_encrypted_store_then_session_fallback(self):
        held={}
        class Secrets:
            def put(self,name,value,hint=""):
                held[name]=value
                return True
            def get(self,name):return held.get(name)
            def delete(self,name):return held.pop(name,None) is not None
        with mock.patch.object(agents,"_keyring",lambda:None),mock.patch.object(agents,"_secrets",lambda:Secrets()):
            self.assertEqual("encrypted",self.socks5(username="op",password=PASSWORD)["password_store"])
            self.assertEqual({pivot.SETTINGS_KEY+":"+self.uid:PASSWORD},held)
            self.assertEqual(PASSWORD,pivot.http_proxy(self.uid)["password"])
            pivot.remove(self.uid)
            self.assertEqual({},held)
        with mock.patch.object(agents,"_keyring",lambda:None),mock.patch.object(agents,"_secrets",lambda:None):
            view=self.socks5(username="op",password=PASSWORD)
            self.assertEqual("session",view["password_store"])
            self.assertNotIn(PASSWORD,self.settings_text())
            self.assertEqual(PASSWORD,pivot.http_proxy(self.uid)["password"])
            pivot._session_passwords.clear()
            self.assertIn(pivot.PASSWORD_GONE,pivot.get(self.uid)["warnings"])
            with self.assertRaises(pivot.PivotError):pivot.http_proxy(self.uid)
    def test_removing_the_pivot_or_the_project_forgets_the_password(self):
        self.socks5(username="op",password=PASSWORD)
        pivot.remove(self.uid)
        self.assertEqual({},self.keyring.items)
        self.assertEqual("none",pivot.get(self.uid)["type"])
        self.socks5(username="op",password=PASSWORD)
        kept=projects.external_export(self.uid)["pivot"]
        self.assertEqual(("socks5","127.0.0.1",1080,"op",""),(kept["type"],kept["host"],kept["port"],kept["username"],kept["password_store"]))
        projects.external_delete(self.uid)
        self.assertNotIn("pivot",projects.external_export(self.uid))
        self.assertEqual({},self.keyring.items)
        self.assertEqual({},pivot.statuses())
        projects.external_restore(self.uid,{"pivot":kept})
        self.assertEqual(("socks5",False),(pivot.get(self.uid)["type"],pivot.get(self.uid)["password_stored"]))
class AuditTests(PivotCase):
    def test_set_change_remove_and_test_are_audited_without_the_password(self):
        self.socks5(username="op",password=PASSWORD)
        self.socks5(username="op",password=PASSWORD+"x",port=1081)
        self.socks5(username="op",port=1081)
        pivot.test(self.uid)
        pivot.remove(self.uid)
        pivot.remove(self.uid)
        self.assertEqual(["pivot_set","pivot_changed","pivot_test","pivot_removed"],[event for event,_detail,_ok in self.audit])
        text=json.dumps(self.audit)
        self.assertNotIn(PASSWORD,text)
        self.assertIn("SOCKS5 127.0.0.1:1080",self.audit[0][1])
        self.assertIn("login yes",self.audit[0][1])
        self.assertIn("port, password",self.audit[1][1])
        self.assertIn("127.0.0.1:1081",self.audit[3][1])
        self.assertFalse(self.audit[2][2])
    def test_views_and_plans_never_carry_the_password(self):
        self.with_proxychains()
        self.socks5(username="op",password=PASSWORD)
        api=pivot_api.PivotAPI()
        shown=json.dumps([api.get(self.uid),api.statuses(),api.describe(),pivot.command_plan(self.uid,"bash","session:a","terminal"),pivot.wrap_command(self.uid,"nmap 192.0.2.9","bash","session:a")])
        self.assertNotIn(PASSWORD,shown)
class CommandTests(PivotCase):
    def test_no_pivot_or_an_unused_path_leaves_the_command_alone(self):
        self.assertEqual({"command":"nmap 192.0.2.9","wrapped":False,"mode":"","label":"","endpoint":"","notice":""},pivot.wrap_command(self.uid,"nmap 192.0.2.9","bash"))
        self.socks5(uses=["chain_http"])
        self.assertFalse(pivot.wrap_command(self.uid,"nmap 192.0.2.9","bash")["wrapped"])
        self.assertFalse(pivot.get(self.uid)["active"]==False)
        self.assertFalse(self.socks5(uses=[])["active"])
    def test_environment_mode_per_shell(self):
        self.socks5()
        posix=pivot.wrap_command(self.uid,"curl http://192.0.2.9/","bash")
        self.assertEqual("export ALL_PROXY=socks5h://127.0.0.1:1080 HTTPS_PROXY=socks5h://127.0.0.1:1080 HTTP_PROXY=socks5h://127.0.0.1:1080 all_proxy=socks5h://127.0.0.1:1080 https_proxy=socks5h://127.0.0.1:1080 http_proxy=socks5h://127.0.0.1:1080; curl http://192.0.2.9/",posix["command"])
        self.assertEqual(("env","via pivot 127.0.0.1:1080",True),(posix["mode"],posix["label"],posix["wrapped"]))
        self.assertEqual("$env:ALL_PROXY='socks5h://127.0.0.1:1080';$env:HTTPS_PROXY='socks5h://127.0.0.1:1080';$env:HTTP_PROXY='socks5h://127.0.0.1:1080'; curl.exe http://192.0.2.9/",pivot.wrap_command(self.uid,"curl.exe http://192.0.2.9/","powershell")["command"])
        self.assertEqual('set "ALL_PROXY=socks5h://127.0.0.1:1080"&set "HTTPS_PROXY=socks5h://127.0.0.1:1080"&set "HTTP_PROXY=socks5h://127.0.0.1:1080"&curl http://192.0.2.9/',pivot.wrap_command(self.uid,"curl http://192.0.2.9/","cmd")["command"])
        self.assertTrue(pivot.wrap_command(self.uid,"curl http://192.0.2.9/","wsl:kali-linux")["command"].startswith("export ALL_PROXY="))
        again=pivot.wrap_command(self.uid,posix["command"],"bash")
        self.assertEqual((posix["command"],False),(again["command"],again["wrapped"]))
    def test_environment_addresses_follow_the_type_and_the_dns_choice(self):
        self.socks5(proxy_dns=False)
        self.assertIn("ALL_PROXY=socks5://127.0.0.1:1080 ",pivot.env_prefix(pivot._stored_all()[self.uid],"posix"))
        pivot.save(self.uid,{"type":"socks4","host":"10.10.14.3","port":9050,"uses":["terminal"]})
        self.assertIn("ALL_PROXY=socks4a://10.10.14.3:9050 ",pivot.wrap_command(self.uid,"curl x","bash")["command"])
        pivot.save(self.uid,{"type":"http","host":"::1","port":8080,"uses":["terminal"]})
        self.assertIn("ALL_PROXY=http://[::1]:8080 ",pivot.wrap_command(self.uid,"curl x","bash")["command"])
    def test_a_login_is_never_written_into_a_command(self):
        self.socks5(username="op",password=PASSWORD)
        plan=pivot.command_plan(self.uid,"bash","session:a")
        self.assertEqual((True,"",pivot.LOGIN_NEEDS_PROXYCHAINS),(plan["active"],plan["prefix"],plan["error"]))
        with self.assertRaises(pivot.PivotError) as caught:pivot.wrap_command(self.uid,"curl http://192.0.2.9/","bash")
        self.assertNotIn(PASSWORD,str(caught.exception))
        self.assertIn(pivot.LOGIN_NEEDS_PROXYCHAINS,pivot.get(self.uid)["warnings"])
    def test_proxychains_prefix_is_shown_and_quoted(self):
        self.with_proxychains()
        self.socks5()
        spaced=os.path.join(self.dir,"run folder with 'quote")
        with mock.patch.object(pivot,"conf_dir",lambda:(os.makedirs(spaced,exist_ok=True),spaced)[1]):
            wrapped=pivot.wrap_command(self.uid,"nmap -sT 192.0.2.9","bash","session:a")
            path=pivot.conf_files()["session:a"]
        import shlex
        self.assertEqual("proxychains4 -q -f "+shlex.quote(path)+" nmap -sT 192.0.2.9",wrapped["command"])
        self.assertEqual(["proxychains4","-q","-f",path,"nmap","-sT","192.0.2.9"],shlex.split(wrapped["command"]))
        self.assertEqual(("proxychains",True),(wrapped["mode"],wrapped["wrapped"]))
        pivot.release("session:a")
    def test_proxychains_goes_after_sudo_and_is_not_doubled(self):
        self.with_proxychains()
        self.socks5()
        path=pivot.command_plan(self.uid,"bash","session:a")["prefix"]
        self.assertEqual("sudo "+path+"nmap -sS 192.0.2.9",pivot.wrap_command(self.uid,"sudo nmap -sS 192.0.2.9","bash","session:a")["command"])
        self.assertEqual(path+"sudo -u kali nmap 192.0.2.9",pivot.wrap_command(self.uid,"sudo -u kali nmap 192.0.2.9","bash","session:a")["command"])
        for own in ("proxychains4 nmap 192.0.2.9","sudo proxychains -q nmap 192.0.2.9","  proxychains4 -f /tmp/x.conf curl x"):
            self.assertEqual((own,False),(pivot.wrap_command(self.uid,own,"bash","session:a")["command"],pivot.wrap_command(self.uid,own,"bash","session:a")["wrapped"]))
        self.assertEqual("",pivot.wrap_command(self.uid,"","bash","session:a")["command"])
    def test_powershell_and_wsl_shells_do_not_use_the_local_proxychains(self):
        self.with_proxychains()
        self.socks5()
        self.assertEqual("env",pivot.wrap_command(self.uid,"curl x","pwsh")["mode"])
        self.assertEqual("env",pivot.wrap_command(self.uid,"curl x","wsl:kali-linux")["mode"])
        self.assertEqual({},pivot.conf_files())
    def test_proxychains_is_looked_up_on_linux_only(self):
        for name,which,expected in (("posix",BINARY,BINARY),("posix",None,""),("nt",BINARY,"")):
            with self.subTest(name=name,which=which):
                with mock.patch.object(pivot.shutil,"which",lambda program,found=which:found if program=="proxychains4" else None),mock.patch.object(pivot.os,"name",name):
                    self.assertEqual(expected,REAL_PROXYCHAINS_PATH())
    def test_environment_mode_names_tools_that_ignore_the_variables(self):
        self.socks5()
        for line,tool in (("nmap -sS 192.0.2.9","nmap"),("sudo /usr/bin/nmap -sV 192.0.2.9","nmap"),("cd /tmp && masscan -p80 192.0.2.0/24","masscan"),("echo go; ping -c1 192.0.2.9","ping")):
            with self.subTest(line=line):
                result=pivot.wrap_command(self.uid,line,"bash")
                self.assertTrue(result["wrapped"])
                self.assertIn(tool,result["notice"])
                self.assertIn("proxychains",result["notice"])
        for line in ("curl http://192.0.2.9/","echo nmap","wget -O- http://192.0.2.9/nmap"):
            with self.subTest(line=line):self.assertEqual("",pivot.wrap_command(self.uid,line,"bash")["notice"])
        self.with_proxychains()
        self.assertEqual("",pivot.wrap_command(self.uid,"nmap -sT 192.0.2.9","bash","session:a")["notice"])
        pivot.release("session:a")
    def test_with_proxychains_installed_commands_use_the_config_file(self):
        self.with_proxychains()
        self.socks5(username="op",password=PASSWORD)
        plan=pivot.command_plan(self.uid,"bash","session:a")
        self.assertEqual(("proxychains",""),(plan["mode"],plan["error"]))
        self.assertTrue(pivot.wrap_command(self.uid,"curl http://192.0.2.9/","bash","session:a")["command"].startswith("proxychains4 -q -f "))
        self.assertNotIn(pivot.LOGIN_NEEDS_PROXYCHAINS,pivot.get(self.uid)["warnings"])
        self.assertNotIn(PASSWORD,json.dumps(pivot.wrap_command(self.uid,"curl x","bash","session:a")))
    def test_proxychains_config_type(self):
        conf=os.path.join(self.dir,"chain.conf")
        with open(conf,"w",encoding="utf-8") as handle:handle.write("strict_chain\n[ProxyList]\n# comment\nsocks5 127.0.0.1 %d\n"%self.socks.server_address[1])
        with mock.patch.object(pivot,"check_conf_path",lambda raw:str(raw)):
            pivot.save(self.uid,{"type":"proxychains","conf_path":conf,"uses":list(pivot.USES)})
            self.assertEqual("proxychains4 -q -f '/opt/my chain.conf' nmap x",pivot.apply_prefix({"active":True,"mode":"proxychains","prefix":"proxychains4 -q -f '/opt/my chain.conf' "},"nmap x"))
            self.assertTrue(pivot.wrap_command(self.uid,"nmap x","wsl:kali-linux")["command"].startswith("proxychains4 -q -f "))
            with self.assertRaises(pivot.PivotError):pivot.wrap_command(self.uid,"nmap x","powershell")
            self.assertIsNone(pivot.http_proxy(self.uid))
            self.assertEqual(("127.0.0.1",self.socks.server_address[1]),pivot._conf_endpoint(conf))
            with mock.patch.object(pivot.os,"name","posix"):
                with self.assertRaises(pivot.PivotError):pivot.wrap_command(self.uid,"nmap x","bash")
                self.with_proxychains()
                self.assertEqual("proxychains",pivot.wrap_command(self.uid,"nmap x","bash")["mode"])
                self.assertTrue(pivot.test(self.uid)["ok"])
                os.unlink(conf)
                with self.assertRaises(pivot.PivotError):pivot.wrap_command(self.uid,"nmap x","bash")
class ConfTests(PivotCase):
    def test_conf_text(self):
        self.with_proxychains()
        self.socks5(username="op",password=PASSWORD,chain="dynamic")
        pivot.command_plan(self.uid,"bash","session:a")
        path=pivot.conf_files()["session:a"]
        with open(path,"rb") as handle:raw=handle.read()
        self.assertEqual(b"dynamic_chain\nproxy_dns\nremote_dns_subnet 224\ntcp_read_time_out 15000\ntcp_connect_time_out 8000\n[ProxyList]\nsocks5 127.0.0.1 1080 op "+PASSWORD.encode()+b"\n",raw)
        self.assertEqual(os.path.join(self.dir,"run","pivot"),os.path.dirname(path))
        self.assertTrue(pivot.CONF_NAME_PATTERN.match(os.path.basename(path)))
        self.assertNotIn(PASSWORD,path)
        self.socks5(proxy_dns=False,chain="strict")
        self.assertEqual({},pivot.conf_files())
        self.assertFalse(os.path.exists(path))
        profile=pivot._stored_all()[self.uid]
        self.assertEqual("strict_chain\ntcp_read_time_out 15000\ntcp_connect_time_out 8000\n[ProxyList]\nsocks5 127.0.0.1 1080\n",pivot.conf_text(profile,"","127.0.0.1"))
        self.assertEqual("http 10.0.0.5 8080 op pw\n",pivot.conf_text(dict(profile,type="http",port=8080,username="op"),"pw","10.0.0.5").splitlines(True)[-1])
        self.assertEqual("socks4 10.0.0.5 1080 op\n",pivot.conf_text(dict(profile,type="socks4",username="op"),"pw","10.0.0.5").splitlines(True)[-1])
        with self.assertRaises(pivot.PivotError):pivot.conf_text(dict(profile,username="op"),"pw\nsocks5 1.2.3.4 1","127.0.0.1")
    @unittest.skipIf(os.name=="nt","POSIX file modes")
    def test_conf_is_private(self):
        self.with_proxychains()
        self.socks5(username="op",password=PASSWORD)
        pivot.command_plan(self.uid,"bash","session:a")
        path=pivot.conf_files()["session:a"]
        self.assertEqual(0o600,stat.S_IMODE(os.stat(path).st_mode))
        self.assertEqual(0o700,stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode))
    def test_conf_is_removed_with_its_owner(self):
        self.with_proxychains()
        self.socks5()
        for owner in ("session:a","session:b","project:"+self.uid):pivot.command_plan(self.uid,"bash",owner)
        paths=pivot.conf_files()
        self.assertEqual(3,len(set(paths.values())))
        self.assertTrue(all(os.path.isfile(path) for path in paths.values()))
        self.assertTrue(pivot.release_session("a"))
        self.assertFalse(os.path.exists(paths["session:a"]))
        self.assertFalse(pivot.release_session("a"))
        pivot.remove(self.uid)
        self.assertEqual([],os.listdir(pivot.conf_dir()))
        self.socks5()
        pivot.command_plan(self.uid,"bash","session:c")
        pivot.release_all()
        self.assertEqual([],os.listdir(pivot.conf_dir()))
    def test_closing_or_unbinding_a_terminal_session_removes_its_conf(self):
        self.with_proxychains()
        self.socks5()
        class Session:
            id="s1";shell_id="bash";project_uid=self.uid;project_target_id="";project_target_name="";project_name="Acme";project_color="blue"
            def close(self):pass
        with mock.patch.dict(terminal._sessions,{"s1":Session(),"s2":Session()},clear=True),mock.patch.object(terminal,"reap_running_jobs",lambda *arguments:None):
            terminal._sessions["s2"].id="s2"
            self.assertEqual("proxychains",pivot.session_plan("s1")["mode"])
            wrapped=pivot_api.PivotAPI().wrap_session_command("s2","nmap 192.0.2.9")
            self.assertTrue(wrapped["command"].startswith("proxychains4 -q -f "))
            paths=pivot.conf_files()
            self.assertEqual({"session:s1","session:s2"},set(paths))
            terminal.close_session("s1")
            self.assertFalse(os.path.exists(paths["session:s1"]))
            terminal.unbind_session("s2")
            self.assertFalse(os.path.exists(paths["session:s2"]))
            self.assertFalse(pivot.session_plan("s2")["active"])
            self.assertEqual("nmap 192.0.2.9",pivot.wrap_session_command("s2","nmap 192.0.2.9")["command"])
        self.assertFalse(pivot.session_plan("missing")["active"])
    def test_stale_files_of_dead_processes_are_swept(self):
        folder=pivot.conf_dir()
        dead=os.path.join(folder,"pivot_999999_0123456789abcdef.conf");mine=os.path.join(folder,"pivot_%d_0123456789abcdef.conf"%os.getpid());other=os.path.join(folder,"notes.txt")
        for path in (dead,mine,other):
            with open(path,"w",encoding="utf-8") as handle:handle.write("x")
        with mock.patch.object(pivot,"_process_alive",lambda pid:False):self.assertEqual(1,pivot.sweep_stale())
        self.assertEqual((False,True,True),(os.path.exists(dead),os.path.exists(mine),os.path.exists(other)))
    def test_unresolvable_or_refused_proxy_host_gives_no_conf(self):
        self.with_proxychains()
        self.socks5(host="jump.lab.example")
        with mock.patch.object(pivot.socket,"getaddrinfo",side_effect=OSError("no such host")):
            self.assertIn("could not be resolved",pivot.command_plan(self.uid,"bash","session:a")["error"])
        with mock.patch.object(pivot.socket,"getaddrinfo",lambda *arguments,**keywords:[(2,1,6,"",("169.254.169.254",1080))]):
            self.assertIn("cloud metadata",pivot.command_plan(self.uid,"bash","session:a")["error"])
            self.assertFalse(pivot.test(self.uid)["ok"])
        self.assertEqual({},pivot.conf_files())
class RunPathTests(PivotCase):
    def setUp(self):
        super().setUp()
        self.shell=terminal.list_shells()[0]["id"]
        self.inserted=[]
        for patch in (mock.patch.object(terminal,"_run_batch_item",lambda *arguments:None),mock.patch.object(terminal,"_run_chain",lambda *arguments,**keywords:None),mock.patch.object(terminal,"audit_command",lambda *arguments,**keywords:True)):
            patch.start();self.addCleanup(patch.stop)
        self.prefix=pivot.env_prefix({"type":"socks5","host":"127.0.0.1","port":1080,"proxy_dns":True},pivot.shell_family(self.shell))
    def commands_of(self,job_keys):return [terminal.get_job(key)["command"] for key in job_keys]
    def test_batch_and_chain_commands_carry_the_prefix(self):
        self.socks5()
        started=terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"},{"command":"nmap 192.0.2.10","stored_command":"nmap {IPv4}"}],project_uid=self.uid)
        self.assertEqual([self.prefix+"nmap 192.0.2.9",self.prefix+"nmap {IPv4}"],self.commands_of(started["job_keys"]))
        chain=terminal.start_chain(self.shell,[{"command":"nmap 192.0.2.9"},{"command":"nmap 192.0.2.10","skip_reason":"stopped"}],"stop","playbook","Recon",project_uid=self.uid)
        self.assertEqual([self.prefix+"nmap 192.0.2.9","nmap 192.0.2.10"],self.commands_of(chain["job_keys"]))
        plain=terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"}])
        self.assertEqual(["nmap 192.0.2.9"],self.commands_of(plain["job_keys"]))
    def test_paths_the_pivot_does_not_cover_are_untouched(self):
        self.socks5(uses=["terminal","chain_http"])
        started=terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"}],project_uid=self.uid)
        self.assertEqual(["nmap 192.0.2.9"],self.commands_of(started["job_keys"]))
    def test_with_proxychains_batch_chain_and_flow_lines_carry_its_prefix(self):
        self.with_proxychains()
        self.socks5(username="op",password=PASSWORD)
        lines=[{"text":"nmap 192.0.2.9"}]
        pivot.flow_lines(FakeRun(self.uid),lines,"bash",{})
        self.assertTrue(lines[0]["text"].startswith("proxychains4 -q -f "))
        self.assertNotIn(PASSWORD,lines[0]["text"])
        if pivot.shell_family(self.shell)!="posix" or pivot.is_wsl_shell(self.shell):self.skipTest("the first shell of this computer is not a local POSIX shell")
        started=terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"}],project_uid=self.uid)
        self.assertTrue(self.commands_of(started["job_keys"])[0].startswith("proxychains4 -q -f "))
        self.assertNotIn(PASSWORD,json.dumps(self.commands_of(started["job_keys"])))
    def test_a_pivot_that_cannot_apply_stops_the_run(self):
        self.socks5(username="op",password=PASSWORD)
        with self.assertRaises(pivot.PivotError):terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"}],project_uid=self.uid)
        self.assertEqual([],terminal.list_jobs())
    def test_scope_is_checked_on_the_typed_command_exactly_as_before(self):
        before=gate.evaluate(["nmap 203.0.113.9"],{"project_uid":self.uid,"path":"batch"})
        inside=gate.evaluate(["nmap 192.0.2.9"],{"project_uid":self.uid,"path":"batch"})
        pivot.save(self.uid,{"type":"socks5","host":"10.10.14.3","port":1080,"uses":list(pivot.USES)})
        after=gate.evaluate(["nmap 203.0.113.9"],{"project_uid":self.uid,"path":"batch"})
        self.assertEqual((before["status"],before["fingerprint"],before["items"]),(after["status"],after["fingerprint"],after["items"]))
        self.assertEqual(inside["status"],gate.evaluate(["nmap 192.0.2.9"],{"project_uid":self.uid,"path":"batch"})["status"])
        seen=[]
        real=terminal.scope_require
        with mock.patch.object(terminal,"scope_require",lambda commands,context,token=None:(seen.append(list(commands)),real(commands,context,token))[1]):
            with self.assertRaises(gate.ScopeCheckRequired):terminal.start_batch(self.shell,[{"command":"nmap 203.0.113.9"}],project_uid=self.uid)
            with self.assertRaises(gate.ScopeCheckRequired):terminal.start_chain(self.shell,[{"command":"nmap 203.0.113.9"}],"stop",project_uid=self.uid)
            terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9"}],project_uid=self.uid)
        self.assertEqual([["nmap 203.0.113.9"],["nmap 203.0.113.9"],["nmap 192.0.2.9"]],seen)
        scope_store.save("project",self.uid,{"settings":{"enforcement":"block"}})
        with self.assertRaises(gate.ScopeCheckRequired) as caught:terminal.start_batch(self.shell,[{"command":"nmap 203.0.113.9"}],project_uid=self.uid)
        self.assertEqual("blocked",caught.exception.evaluation["status"])
    def test_flow_command_lines(self):
        self.socks5()
        lines=[{"text":"nmap 192.0.2.9","label":"a"},{"text":"curl http://192.0.2.9/","label":"b"}]
        output={"resolved":["nmap 192.0.2.9","curl http://192.0.2.9/"]}
        pivot.flow_lines(FakeRun(self.uid),lines,"bash",output)
        self.assertTrue(all(line["text"].startswith("export ALL_PROXY=socks5h://127.0.0.1:1080 ") for line in lines))
        self.assertEqual([line["text"] for line in lines],output["resolved"])
        for run in (FakeRun(self.uid,"test"),FakeRun(""),FakeRun("pj_0000000000000000")):
            untouched=[{"text":"nmap 192.0.2.9"}]
            pivot.flow_lines(run,untouched,"bash",{})
            self.assertEqual("nmap 192.0.2.9",untouched[0]["text"])
        self.socks5(username="op",password=PASSWORD)
        with self.assertRaises(pivot.PivotError):pivot.flow_lines(FakeRun(self.uid),[{"text":"nmap 192.0.2.9"}],"bash",{})
class HttpNodeTests(PivotCase):
    def http_pivot(self,**changes):
        payload={"type":"http","host":"127.0.0.1","port":self.proxy.server_address[1],"uses":["chain_http"]}
        payload.update(changes)
        pivot.save(self.uid,payload)
        return pivot.http_proxy(self.uid)
    def test_request_goes_through_the_http_proxy(self):
        result=nodes.http_request("GET",self.base+"/via",pivot=self.http_pivot())
        self.assertEqual((200,{"path":"/via"}),(result["status"],result["json"]))
        self.assertEqual([{"method":"GET","target":self.base+"/via","authorization":""}],Proxy.seen)
        self.assertEqual(["/via"],[seen["path"] for seen in Origin.seen])
        self.assertNotIn("proxy-authorization",Origin.seen[0]["headers"])
        del Proxy.seen[:]
        nodes.http_request("GET",self.base+"/direct")
        self.assertEqual([],Proxy.seen)
    def test_http_proxy_login_is_sent_to_the_proxy_only(self):
        proxy=self.http_pivot(username="op",password=PASSWORD)
        nodes.http_request("GET",self.base+"/login",pivot=proxy)
        self.assertEqual("Basic "+base64.b64encode(("op:"+PASSWORD).encode()).decode(),Proxy.seen[0]["authorization"])
        self.assertNotIn("proxy-authorization",Origin.seen[0]["headers"])
        self.assertNotIn("authorization",Origin.seen[0]["headers"])
    def test_https_uses_connect(self):
        with self.assertRaises(ValueError):nodes.http_request("GET","https://127.0.0.1:%d/tls"%self.origin.server_address[1],timeout=5,pivot=self.http_pivot(username="op",password=PASSWORD))
        self.assertEqual("CONNECT",Proxy.seen[0]["method"])
        self.assertEqual("127.0.0.1:%d"%self.origin.server_address[1],Proxy.seen[0]["target"])
        self.assertTrue(Proxy.seen[0]["authorization"].startswith("Basic "))
    def test_destination_checks_still_apply_through_the_http_proxy(self):
        proxy=self.http_pivot()
        for url in ("http://169.254.169.254/latest/meta-data/",self.base+"/x"):
            with self.assertRaises(ValueError) as caught:nodes.http_request("GET",url,timeout=5,named=False,pivot=proxy)
            self.assertIn("refused",str(caught.exception))
        self.assertEqual([],Proxy.seen)
        with self.assertRaises(ValueError) as caught:nodes.http_request("GET",self.base+"/moved",timeout=5,pivot=proxy)
        self.assertIn("refused",str(caught.exception))
        self.assertEqual([self.base+"/moved"],[seen["target"] for seen in Proxy.seen])
        for bad in ("file:///etc/passwd","ftp://127.0.0.1/x"):
            with self.assertRaises(ValueError):nodes.http_request("GET",bad,pivot=proxy)
    def test_environment_proxy_bypass_lists_do_not_skip_the_pivot(self):
        with mock.patch.dict(os.environ,{"no_proxy":"127.0.0.1,localhost","NO_PROXY":"127.0.0.1,localhost"}):
            nodes.http_request("GET",self.base+"/bypass",pivot=self.http_pivot())
        self.assertEqual([self.base+"/bypass"],[seen["target"] for seen in Proxy.seen])
    def test_socks5_route(self):
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"uses":["chain_http"]})
        result=nodes.http_request("GET",self.base+"/socks",pivot=pivot.http_proxy(self.uid))
        self.assertEqual((200,{"path":"/socks"}),(result["status"],result["json"]))
        self.assertEqual([{"kind":1,"host":"127.0.0.1","port":self.origin.server_address[1]}],Socks.seen)
        self.assertEqual([],Proxy.seen)
    def test_socks5_login_and_refusal(self):
        Socks.login=("op",PASSWORD)
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"username":"op","password":PASSWORD,"uses":["chain_http"]})
        self.assertEqual(200,nodes.http_request("GET",self.base+"/auth",pivot=pivot.http_proxy(self.uid))["status"])
        wrong=dict(pivot.http_proxy(self.uid),password="wrong")
        with self.assertRaises(ValueError) as caught:nodes.http_request("GET",self.base+"/auth",timeout=5,pivot=wrong)
        self.assertIn("refused the login",str(caught.exception))
        self.assertNotIn("wrong",str(caught.exception))
        with self.assertRaises(ValueError) as caught:nodes.http_request("GET",self.base+"/auth",timeout=5,pivot=dict(wrong,username=""))
        self.assertIn("sign-in",str(caught.exception))
    def test_socks_destination_checks_run_before_the_proxy_is_asked(self):
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"uses":["chain_http"]})
        proxy=pivot.http_proxy(self.uid)
        for url,named in (("http://169.254.169.254/latest/",False),(self.base+"/x",False),(self.base+"/moved",True)):
            with self.assertRaises(ValueError) as caught:nodes.http_request("GET",url,timeout=5,named=named,pivot=proxy)
            self.assertIn("refused",str(caught.exception))
        self.assertEqual([self.origin.server_address[1]],[seen["port"] for seen in Socks.seen])
        with mock.patch.object(pivot_http.socket,"getaddrinfo",side_effect=OSError("unknown host")):
            with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://dc01.corp.example/",timeout=5,named=False,pivot=proxy)
        self.assertIn("could not be resolved",str(caught.exception))
    def lookups(self):
        real=socket.getaddrinfo;seen=[]
        def spy(host,*arguments,**keywords):
            if threading.current_thread().name=="flow-http":seen.append(str(host))
            return real(host,*arguments,**keywords)
        patch=mock.patch.object(socket,"getaddrinfo",spy)
        patch.start();self.addCleanup(patch.stop)
        return seen
    def test_a_typed_host_name_is_resolved_by_the_pivot_only(self):
        port=self.origin.server_address[1]
        for kind,server in (("socks5",self.socks),("socks4",self.socks4)):
            with self.subTest(kind=kind):
                pivot.save(self.uid,{"type":kind,"host":"127.0.0.1","port":server.server_address[1],"uses":["chain_http"]})
                seen=self.lookups()
                with mock.patch.object(pivot_http,"socks_connect",lambda proxy,host,target_port,timeout=None:(_ for _ in ()).throw(pivot_http.PivotProxyError("sent "+host))):
                    with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://dc01.corp.example:%d/"%port,timeout=5,pivot=pivot.http_proxy(self.uid))
                self.assertIn("sent dc01.corp.example",str(caught.exception))
                self.assertNotIn("dc01.corp.example",seen)
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"uses":["chain_http"]})
        seen=self.lookups()
        result=nodes.http_request("GET","http://localhost:%d/remote"%port,timeout=5,pivot=pivot.http_proxy(self.uid))
        self.assertEqual(200,result["status"])
        self.assertEqual({"kind":3,"host":"localhost","port":port},Socks.seen[-1])
        self.assertNotIn("localhost",seen)
    def test_remote_names_keep_the_name_checks_and_the_local_checks_elsewhere(self):
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"uses":["chain_http"]})
        proxy=pivot.http_proxy(self.uid)
        for name in ("metadata.google.internal","instance-data","METADATA.GOOGLE.INTERNAL."):
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://%s/computeMetadata/"%name,timeout=5,pivot=proxy)
                self.assertIn("refused",str(caught.exception))
        with mock.patch.object(pivot_http.socket,"getaddrinfo",side_effect=OSError("unknown host")):
            with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://dc01.corp.example/",timeout=5,named=False,pivot=proxy)
            self.assertIn("could not be resolved",str(caught.exception))
            pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"proxy_dns":False,"uses":["chain_http"]})
            with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://dc01.corp.example/",timeout=5,pivot=pivot.http_proxy(self.uid))
            self.assertIn("could not be resolved",str(caught.exception))
        self.assertEqual([],Socks.seen)
    def test_a_typed_host_name_through_the_http_proxy_skips_the_local_lookup(self):
        port=self.origin.server_address[1]
        proxy=self.http_pivot()
        seen=self.lookups()
        result=nodes.http_request("GET","http://localhost:%d/named"%port,timeout=5,pivot=proxy)
        self.assertEqual(200,result["status"])
        self.assertEqual(["http://localhost:%d/named"%port],[item["target"] for item in Proxy.seen])
        self.assertNotIn("localhost",seen)
        with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://localhost:%d/x"%port,timeout=5,named=False,pivot=proxy)
        self.assertIn("refused",str(caught.exception))
        with self.assertRaises(ValueError) as caught:nodes.http_request("GET","http://metadata.google.internal/x",timeout=5,pivot=proxy)
        self.assertIn("refused",str(caught.exception))
    def test_socks_names_go_to_the_proxy_only_with_proxy_dns(self):
        port=self.origin.server_address[1]
        answer=[(socket.AF_INET,socket.SOCK_STREAM,6,"",("192.0.2.44",port))]
        sent=[]
        fake=lambda proxy,host,target_port,timeout=None:(sent.append((host,target_port)),(_ for _ in ()).throw(pivot_http.PivotProxyError("stop")))[1]
        with mock.patch.object(pivot_http.socket,"getaddrinfo",lambda *arguments,**keywords:answer),mock.patch.object(pivot_http,"socks_connect",fake):
            for proxy_dns in (True,False):
                pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":self.socks.server_address[1],"proxy_dns":proxy_dns,"uses":["chain_http"]})
                with self.assertRaises(ValueError):nodes.http_request("GET","http://web01.corp.example:%d/"%port,timeout=5,pivot=pivot.http_proxy(self.uid))
        self.assertEqual([("web01.corp.example",port),("192.0.2.44",port)],sent)
    def test_socks4_route(self):
        pivot.save(self.uid,{"type":"socks4","host":"127.0.0.1","port":self.socks4.server_address[1],"username":"op","uses":["chain_http"]})
        self.assertEqual(200,nodes.http_request("GET",self.base+"/four",pivot=pivot.http_proxy(self.uid))["status"])
        self.assertEqual([{"host":"127.0.0.1","port":self.origin.server_address[1],"user":"op"}],Socks4.seen)
    def test_unreachable_proxy_fails_closed(self):
        closed=socket.socket();closed.bind(("127.0.0.1",0));port=closed.getsockname()[1];closed.close()
        for kind in ("socks5","http"):
            pivot.save(self.uid,{"type":kind,"host":"127.0.0.1","port":port,"uses":["chain_http"]})
            with self.assertRaises(ValueError):nodes.http_request("GET",self.base+"/down",timeout=5,pivot=pivot.http_proxy(self.uid))
        self.assertEqual([],Origin.seen)
    def test_flow_route_only_for_runs_of_a_project_that_covers_http_nodes(self):
        self.http_pivot()
        run=FakeRun(self.uid)
        proxy=pivot.flow_http_route(run,{"id":"n1"})
        self.assertEqual(("http","127.0.0.1:%d"%self.proxy.server_address[1]),(proxy["type"],proxy["endpoint"]))
        self.assertEqual([("n1","info","Request goes via pivot 127.0.0.1:%d (HTTP proxy)"%self.proxy.server_address[1],"http")],[event[:4] for event in run.events])
        self.assertNotIn("password",run.events[0][4])
        self.assertIsNone(pivot.flow_http_route(FakeRun(self.uid,"test"),{"id":"n1"}))
        self.assertIsNone(pivot.flow_http_route(FakeRun(""),{"id":"n1"}))
        self.socks5(uses=["terminal"])
        self.assertIsNone(pivot.flow_http_route(FakeRun(self.uid),{"id":"n1"}))
class TestButtonTests(PivotCase):
    def test_tcp_connect_only(self):
        port=self.socks.server_address[1]
        result=pivot.test("",{"type":"socks5","host":"127.0.0.1","port":port})
        self.assertEqual((True,"127.0.0.1:%d"%port),(result["ok"],result["endpoint"]))
        self.assertEqual([],Socks.seen)
        self.assertEqual("none",pivot.get(self.uid)["type"])
        closed=socket.socket();closed.bind(("127.0.0.1",0));down=closed.getsockname()[1];closed.close()
        self.assertFalse(pivot.test("",{"type":"http","host":"127.0.0.1","port":down})["ok"])
        with self.assertRaises(pivot.PivotError):pivot.test(self.uid)
        with self.assertRaises(pivot.PivotError):pivot.test("",{"type":"socks5","host":"169.254.169.254","port":80})
        self.socks5(port=port)
        self.assertTrue(pivot_api.PivotAPI().test(self.uid)["ok"])
    def test_locked_app_refuses_changes(self):
        with mock.patch.object(common_db,"is_locked",lambda:True):
            for call in (lambda:self.socks5(),lambda:pivot.remove(self.uid),lambda:pivot.test(self.uid)):
                with self.assertRaises(pivot.PivotError):call()
if __name__=="__main__":unittest.main()
