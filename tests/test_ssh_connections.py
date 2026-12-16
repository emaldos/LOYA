import json,os,sys,threading,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,doc_store,target_profiles
from Cores.Bridge import ssh_api
from Cores.Services import ext_agents_service as agents
from Cores.Services import pivot_profiles as pivot
from Cores.Services import security_service as security
from Cores.Services import ssh_connections as ssh
from Cores.Services import terminal_service as terminal
from Cores.Services.projects import store as projects
from Cores.Services.scope import gate,store as scope_store
PASSWORD="Sh_T0p-Secret.42"
PASSPHRASE="Key phrase 9!"
FAKE_SSH=os.path.join(os.sep,"usr","bin","ssh")
def read_bytes(path):
    with open(path,"rb") as handle:return handle.read()
def entry(value):return {"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}
ROWS=[{"id":"t-web","name":"web01","status":"live","schema":2,"kind":"host","values":{},"profile":{"fields":{"scope.included_ranges":[entry("192.0.2.0/24")]},"records":{}}}]
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
class FakeSession:
    made=[]
    script=[]
    def __init__(self,shell_id,command=None,cwd="",env=None,size=None,prefer_conpty=False,raw=False):
        self.id="fake%08d"%len(FakeSession.made)
        self.shell_id=shell_id;self.command=list(command);self.env=env;self.size=size;self.prefer_conpty=prefer_conpty;self.raw=raw
        self.elevated=False;self.label="";self.label_auto=True;self.backend="pipe";self._pty=None
        self.project_uid="";self.project_target_id="";self.project_target_name="";self.project_name="";self.project_color=""
        self.written=[];self.output="";self.living=True
        self.steps=list(FakeSession.script)
        FakeSession.made.append(self)
    def alive(self):return self.living
    def read_since(self,cursor):
        if self.steps and cursor>=len(self.output):self.output+=self.steps.pop(0)
        return {"text":self.output[cursor:],"cursor":len(self.output),"reset":False}
    def write(self,data):
        self.written.append(data)
        return True
    def close(self):self.living=False
class SshCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        self.addCleanup(self.isolated.stop)
        gate.reset()
        with open(target_profiles.profile_targets_json_path(target_profiles.active_profile_id()),"w",encoding="utf-8") as handle:json.dump(ROWS,handle)
        self.project=projects.create({"name":"Acme","target_ids":["t-web"]})
        self.uid=self.project["uid"]
        self.keyring=FakeKeyring()
        self.events=[]
        self.patch(security,"log_audit_event",lambda event,detail="",success=True:self.events.append((event,detail,success)))
        self.patch(agents,"_keyring",lambda:self.keyring)
        self.patch(ssh,"ssh_binary",lambda:FAKE_SSH)
        self.patch(ssh,"AUTOFILL_POLL_SECONDS",0.01)
        FakeSession.made=[];FakeSession.script=[]
        self.patch(terminal,"TerminalSession",FakeSession)
        self.key=os.path.join(self.dir,"id_test")
        with open(self.key,"w",encoding="utf-8") as handle:handle.write("not a real key")
        os.chmod(self.key,0o600)
        self.addCleanup(self.end_sessions)
    def patch(self,owner,name,value):
        patcher=mock.patch.object(owner,name,value)
        patcher.start()
        self.addCleanup(patcher.stop)
    def end_sessions(self):
        for session in FakeSession.made:
            session.living=False
            terminal._sessions.pop(session.id,None)
    def audit(self,event):return [{"event":name,"detail":detail,"success":success} for name,detail,success in self.events if name==event]
    def saved(self,**fields):
        payload={"name":"web","host":"192.0.2.10","user":"root"}
        payload.update(fields)
        return ssh.save(payload)
    def wait_for(self,check,seconds=3):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if check():return True
            time.sleep(0.01)
        return False
class StoreTests(SshCase):
    def test_save_list_edit_delete_with_audit(self):
        made=self.saved(port="2222",key_path=self.key,jump="ops@bastion.example.com:2200",options=["compression","keepalive","nope"],project_uid=self.uid,target_id="t-web")
        self.assertRegex(made["id"],r"^ssh_[0-9a-f]{12}$")
        self.assertEqual((made["port"],made["user"],made["jump"],made["options"]),(2222,"root","ops@bastion.example.com:2200",["keepalive","compression"]))
        self.assertEqual(made["project_name"],"Acme")
        self.assertEqual([item["id"] for item in ssh.list_connections()],[made["id"]])
        self.assertEqual(len(self.audit("ssh_connection_added")),1)
        changed=ssh.save({"id":made["id"],"name":"web","host":"192.0.2.11","user":"root"})
        self.assertEqual(changed["host"],"192.0.2.11")
        self.assertEqual(changed["created"],made["created"])
        detail=self.audit("ssh_connection_changed")[0]["detail"]
        self.assertIn("host",detail);self.assertIn("key_path",detail)
        ssh.save({"id":made["id"],"name":"web","host":"192.0.2.11","user":"root"})
        self.assertEqual(len(self.audit("ssh_connection_changed")),1)
        self.assertEqual(ssh.delete(made["id"])["deleted"],True)
        self.assertEqual(ssh.list_connections(),[])
        self.assertEqual(len(self.audit("ssh_connection_deleted")),1)
        with self.assertRaises(ssh.SshError):ssh.get(made["id"])
    def test_stored_in_the_terminal_sessions_document(self):
        made=self.saved()
        self.assertIn("terminal_sessions.json",doc_store.DOC_PATTERNS)
        stored=terminal._read_sessions_store()
        self.assertEqual([row["id"] for row in stored[ssh.STORE_KEY]],[made["id"]])
        terminal.save_saved_session({"name":"kept","shell_id":"shell"})
        terminal.set_workspace({"layout":"single"})
        self.assertEqual([item["id"] for item in ssh.list_connections()],[made["id"]])
        self.assertEqual(len(terminal.sessions_state()["saved"]),1)
    def test_secrets_go_to_the_keyring_only(self):
        made=self.saved(key_path=self.key,password=PASSWORD,passphrase=PASSPHRASE)
        self.assertTrue(made["password_saved"] and made["passphrase_saved"])
        self.assertEqual(sorted(self.keyring.items.values()),sorted([PASSWORD,PASSPHRASE]))
        self.assertTrue(all(service==ssh.KEYRING_SERVICE for service,_user in self.keyring.items))
        raw=json.dumps(terminal._read_sessions_store())+json.dumps(made)+json.dumps(ssh.list_connections())+json.dumps(self.events)
        self.assertNotIn(PASSWORD,raw);self.assertNotIn(PASSPHRASE,raw)
        for root,_folders,names in os.walk(self.dir):
            for name in names:
                with open(os.path.join(root,name),"rb") as handle:data=handle.read()
                self.assertNotIn(PASSWORD.encode(),data,name);self.assertNotIn(PASSPHRASE.encode(),data,name)
        kept=ssh.save({"id":made["id"],"name":"web","host":"192.0.2.10","user":"root","key_path":self.key})
        self.assertTrue(kept["password_saved"] and kept["passphrase_saved"])
        cleared=ssh.save({"id":made["id"],"name":"web","host":"192.0.2.10","user":"root","clear_password":True})
        self.assertFalse(cleared["password_saved"] or cleared["passphrase_saved"])
        self.assertEqual(self.keyring.items,{})
    def test_delete_forgets_the_keyring_entries(self):
        made=self.saved(key_path=self.key,password=PASSWORD,passphrase=PASSPHRASE)
        ssh.delete(made["id"])
        self.assertEqual(self.keyring.items,{})
    def test_without_a_keyring_nothing_is_stored(self):
        self.patch(agents,"_keyring",lambda:None)
        self.patch(agents,"_secrets",lambda:self.fail("the encrypted store must not be used for SSH secrets"))
        made=self.saved(password=PASSWORD)
        self.assertFalse(made["password_saved"])
        self.assertEqual(made["notices"],[ssh.NO_KEYRING_NOTICE])
        self.assertFalse(ssh.describe()["keyring"])
        self.assertNotIn(PASSWORD,json.dumps(terminal._read_sessions_store()))
        result=ssh.connect(made["id"])
        self.assertEqual(result["autofill"],[])
    def test_validation(self):
        for bad in ({"host":""},{"host":"-oProxyCommand=calc"},{"host":"a b"},{"host":"x;id"},{"host":"10.0.0.1","port":"0"},{"host":"10.0.0.1","port":"70000"},{"host":"10.0.0.1","user":"-l"},{"host":"10.0.0.1","user":"a b"},{"host":"10.0.0.1","jump":"a@b,c@d"},{"host":"10.0.0.1","jump":"-oX@h"},{"host":"10.0.0.1","key_path":os.path.join(self.dir,"missing")},{"host":"10.0.0.1","key_path":"-oProxyCommand=x"},{"host":"10.0.0.1","options":["ipv4","ipv6"]},{"host":"10.0.0.1","passphrase":"x"},{"host":"10.0.0.1","password":"a\nb"},{"host":"10.0.0.1","project_uid":"pj_0000000000000000"}):
            with self.assertRaises(ssh.SshError,msg=str(bad)):ssh.save(dict({"name":"x"},**bad))
        self.assertEqual(ssh.list_connections(),[])
        public=os.path.join(self.dir,"id_test.pub")
        with open(public,"w",encoding="utf-8") as handle:handle.write("ssh-ed25519 AAAA")
        with self.assertRaises(ssh.SshError):self.saved(key_path=public)
        self.assertEqual(ssh.check_host("[2001:DB8::1]"),"2001:db8::1")
        self.assertEqual(ssh.check_host("Web01.Example.com."),"web01.example.com")
        self.assertEqual(ssh.jump_text(ssh.parse_jump("[2001:db8::2]:2200")),"[2001:db8::2]:2200")
        self.assertEqual(ssh.jump_text(ssh.parse_jump("ops@10.0.0.2:22")),"ops@10.0.0.2")
    def test_key_file_is_referenced_never_copied(self):
        made=self.saved(key_path=self.key)
        self.assertEqual(made["key_path"],self.key)
        copies=[name for root,_folders,names in os.walk(self.dir) for name in names if name!="id_test" and read_bytes(os.path.join(root,name))==b"not a real key"]
        self.assertEqual(copies,[])
        os.remove(self.key)
        self.assertIn("not found",ssh.get(made["id"])["key_warning"])
        with self.assertRaises(ssh.SshError):ssh.connect(made["id"])
        self.assertFalse(self.audit("ssh_connect")[0]["success"])
    def test_locked_refuses(self):
        made=self.saved()
        self.patch(common_db,"is_locked",lambda:True)
        for call in (ssh.list_connections,lambda:ssh.get(made["id"]),lambda:ssh.save({"host":"10.0.0.1"}),lambda:ssh.delete(made["id"]),lambda:ssh.connect(made["id"]),lambda:ssh.test(made["id"])):
            with self.assertRaises(ssh.SshError):call()
    def test_limit(self):
        self.patch(ssh,"CONNECTIONS_MAX",2)
        self.saved(name="a");self.saved(name="b")
        with self.assertRaises(ssh.SshError):self.saved(name="c",password=PASSWORD)
        self.assertEqual(self.keyring.items,{})
class ConnectTests(SshCase):
    def test_arguments_and_no_secret_on_the_command_line(self):
        made=self.saved(port=2222,key_path=self.key,jump="ops@192.0.2.1",options=["compression","legacy_algorithms"],password=PASSWORD,passphrase=PASSPHRASE)
        result=ssh.connect(made["id"],100,30,True)
        session=FakeSession.made[0]
        self.assertEqual(session.command[0],FAKE_SSH)
        self.assertEqual(session.command[-1],"192.0.2.10")
        self.assertEqual(session.command[1:3],["-C","-o"])
        for flag,value in (("-p","2222"),("-i",ssh.expand_key_path(self.key)),("-J","ops@192.0.2.1"),("-l","root")):self.assertEqual(session.command[session.command.index(flag)+1],value)
        self.assertNotIn(PASSWORD," ".join(session.command));self.assertNotIn(PASSPHRASE," ".join(session.command))
        self.assertIsNone(session.env)
        self.assertTrue(session.prefer_conpty and session.raw)
        self.assertEqual(session.size,(100,30))
        self.assertEqual(result["label"],"SSH web")
        self.assertIs(terminal._sessions[result["session_id"]],session)
        self.assertEqual(ssh.connect(made["id"])["label"],"SSH web 2")
        detail=self.audit("ssh_connect")[0]["detail"]
        self.assertIn("root@192.0.2.10 port 2222",detail);self.assertNotIn(PASSWORD,detail)
        self.assertTrue(ssh.get(made["id"])["last_connected"])
        self.assertNotIn(PASSWORD,ssh.get(made["id"])["command"])
    def test_project_link_binds_the_session(self):
        made=self.saved(project_uid=self.uid,target_id="t-web")
        result=ssh.connect(made["id"])
        self.assertEqual((result["project_uid"],result["target_id"]),(self.uid,"t-web"))
        binding=terminal.session_binding(result["session_id"])
        self.assertEqual((binding["project_uid"],binding["project_name"]),(self.uid,"Acme"))
        plain=ssh.connect(self.saved(name="free")["id"])
        self.assertIsNone(terminal.session_binding(plain["session_id"]))
    def test_scope_is_checked_before_ssh_starts(self):
        inside=self.saved(project_uid=self.uid,target_id="t-web")
        outside=self.saved(name="out",host="203.0.113.9",project_uid=self.uid,target_id="t-web")
        jumping=self.saved(name="jump",jump="203.0.113.77",project_uid=self.uid,target_id="t-web")
        ssh.connect(inside["id"])
        self.assertEqual(len(FakeSession.made),1)
        for made in (outside,jumping):
            with self.assertRaises(gate.ScopeCheckRequired) as caught:ssh.connect(made["id"])
            self.assertIn("203.0.113.",json.dumps(caught.exception.evaluation["items"]))
        self.assertEqual(len(FakeSession.made),1)
        self.assertEqual(len([row for row in self.audit("ssh_connect") if not row["success"]]),2)
        with self.assertRaises(gate.ScopeCheckRequired):ssh.test(outside["id"])
        evaluation=gate.evaluate(ssh.scope_texts(outside),ssh.scope_context(outside))
        gate.override(evaluation["fingerprint"],"terminal","agreed with the client")
        ssh.connect(outside["id"])
        self.assertEqual(len(FakeSession.made),2)
        with self.assertRaises(gate.ScopeCheckRequired):ssh.connect(outside["id"])
        scope_store.save("project",self.uid,{"settings":{"enforcement":"block"}})
        with self.assertRaises(gate.ScopeCheckRequired) as caught:ssh.connect(outside["id"])
        self.assertEqual(caught.exception.evaluation["status"],"blocked")
        self.assertEqual(len(FakeSession.made),2)
    def test_bridge_carries_the_scope_marker(self):
        outside=self.saved(name="out",host="203.0.113.9",project_uid=self.uid,target_id="t-web")
        with self.assertRaises(ValueError) as caught:ssh_api.SshAPI().connect(outside["id"],"80","24",True)
        self.assertIn("[scope_check:",str(caught.exception))
    def test_saved_password_is_typed_once_at_the_exact_prompt(self):
        made=self.saved(key_path=self.key,password=PASSWORD,passphrase=PASSPHRASE)
        FakeSession.script=["banner says root@192.0.2.10's password: is next\r\n","Enter passphrase for key '/somewhere/else': \r\n","ops@192.0.2.1's password: \r\n","Enter passphrase for key '"+ssh.expand_key_path(self.key)+"': ","\r\nroot@192.0.2.10's password: ","\r\nPermission denied, please try again.\r\nroot@192.0.2.10's password: "]
        result=ssh.connect(made["id"])
        self.assertEqual(result["autofill"],["password","passphrase"])
        session=FakeSession.made[0]
        self.assertTrue(self.wait_for(lambda:len(session.written)==2))
        time.sleep(0.1)
        self.assertEqual(session.written,[PASSPHRASE+"\r",PASSWORD+"\r"])
    def test_prompt_patterns_are_strict(self):
        patterns=ssh.prompt_patterns({"key_path":"","user":"","host":"192.0.2.10"})
        self.assertNotIn("passphrase",patterns)
        self.assertTrue(patterns["password"].search("kali@192.0.2.10's password: "))
        for text in ("kali@192.0.2.100's password: ","kali@192.0.2.10's password: x","[sudo] password for kali: ","Password: ","kali@evil's password: "):self.assertFalse(patterns["password"].search(text),text)
        self.assertEqual(ssh.autofill_step("root@h's password: ",ssh.prompt_patterns({"key_path":"","user":"root","host":"h"}),{"password":"x"},{"password"}),"")
    def test_pivot_through_proxychains_or_a_proxy_command(self):
        made=self.saved(project_uid=self.uid,target_id="t-web",use_pivot=True)
        with self.assertRaises(ssh.SshError) as caught:ssh.connect(made["id"])
        self.assertIn("no pivot",str(caught.exception))
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":1080,"uses":["chain_commands"]})
        with self.assertRaises(ssh.SshError) as caught:ssh.connect(made["id"])
        self.assertIn("not switched on for terminal sessions",str(caught.exception))
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":1080,"uses":["terminal"]})
        self.patch(pivot,"proxychains_path",lambda:"")
        self.patch(ssh,"proxy_tool",lambda:"")
        with self.assertRaises(ssh.SshError) as caught:ssh.connect(made["id"])
        self.assertIn("ncat",str(caught.exception))
        self.assertEqual(FakeSession.made,[])
        self.patch(ssh,"proxy_tool",lambda:"ncat")
        result=ssh.connect(made["id"])
        command=FakeSession.made[0].command
        self.assertEqual(command[0],FAKE_SSH)
        self.assertIn("ProxyCommand=ncat --proxy 127.0.0.1:1080 --proxy-type socks5 %h %p",command)
        self.assertIn("127.0.0.1:1080",result["pivot"])
        self.assertEqual(ssh.proxy_command("http","10.0.0.9",3128,"nc"),"nc -X connect -x 10.0.0.9:3128 %h %p")
        with self.assertRaises(ssh.SshError):ssh.connect(self.saved(name="jump",jump="192.0.2.1",project_uid=self.uid,target_id="t-web",use_pivot=True)["id"])
        pivot.save(self.uid,{"type":"socks5","host":"127.0.0.1","port":1080,"username":"u","password":"Px_secret.1","uses":["terminal"]})
        with self.assertRaises(ssh.SshError) as caught:ssh.connect(made["id"])
        self.assertIn("never written into a command line",str(caught.exception))
        plan={"active":True,"mode":"proxychains","prefix":"proxychains4 -q -f /tmp/p.conf ","error":"","label":"via pivot 127.0.0.1:1080","endpoint":"127.0.0.1:1080"}
        self.patch(pivot,"command_plan",lambda *arguments,**keywords:plan)
        ssh.connect(made["id"])
        self.assertEqual(FakeSession.made[-1].command[:5],["proxychains4","-q","-f","/tmp/p.conf",FAKE_SSH])
        self.assertNotIn("Px_secret.1"," ".join(FakeSession.made[-1].command))
    def test_pivot_is_off_without_a_project(self):
        made=self.saved(use_pivot=True)
        self.assertFalse(made["use_pivot"])
    def test_missing_ssh_client(self):
        made=self.saved()
        self.patch(ssh,"ssh_binary",lambda:"")
        with self.assertRaises(ssh.SshError) as caught:ssh.connect(made["id"])
        self.assertIn("OpenSSH",str(caught.exception))
        self.assertTrue(ssh.describe()["ssh_missing"])
class TestTests(SshCase):
    def run_test(self,code,output,**fields):
        seen={}
        def fake(argv):
            seen["argv"]=argv
            return code,output
        self.patch(ssh,"_run_test",fake)
        result=ssh.test("",dict({"host":"192.0.2.10","user":"root"},**fields))
        return result,seen["argv"]
    def test_batch_mode_arguments(self):
        result,argv=self.run_test(0,"",port=2200,password=PASSWORD)
        self.assertEqual(argv[0],FAKE_SSH)
        self.assertEqual(argv[1:5],["-o","BatchMode=yes","-o","ConnectTimeout=5"])
        self.assertEqual(argv[-2:],["192.0.2.10","exit"])
        self.assertNotIn(PASSWORD," ".join(argv))
        self.assertEqual((result["ok"],result["state"],result["destination"]),(True,"connected","root@192.0.2.10"))
        self.assertEqual(len(self.audit("ssh_test")),1)
        self.assertEqual(ssh.list_connections(),[])
    def test_results_are_explained(self):
        cases=((255,"root@192.0.2.10: Permission denied (publickey,password).","needs_login",True),(255,"Host key verification failed.","host_key_unknown",True),(255,"@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @\nHost key verification failed.","host_key_changed",False),(255,"ssh: connect to host 192.0.2.10 port 22: Connection refused","refused",False),(255,"ssh: connect to host 192.0.2.10 port 22: Connection timed out","timeout",False),(255,"ssh: Could not resolve hostname nope: Name or service not known","unresolved",False),(None,"timed out","timeout",False),(1,"something odd","failed",False))
        for code,output,state,ok in cases:
            result,_argv=self.run_test(code,output)
            self.assertEqual((result["state"],result["ok"]),(state,ok),output)
    def test_saved_connection_can_be_tested(self):
        made=self.saved(key_path=self.key)
        self.patch(ssh,"_run_test",lambda argv:(0,""))
        self.assertTrue(ssh.test(made["id"])["ok"])
class PrefillTests(SshCase):
    def test_prefill_from_a_profile_host(self):
        made=self.saved(host="192.0.2.44")
        found=ssh.prefill("t-web","192.0.2.44",self.uid)
        self.assertEqual((found["host"],found["target_id"],found["project_uid"],found["port"]),("192.0.2.44","t-web",self.uid,22))
        self.assertEqual([item["id"] for item in found["existing"]],[made["id"]])
        self.assertEqual(ssh.prefill("t-web","not a host; rm")["host"],"")
    def test_bridge_methods(self):
        api=ssh_api.SshAPI()
        made=api.save({"name":"api","host":"192.0.2.20"})
        self.assertEqual(api.get(made["id"])["name"],"api")
        self.assertEqual(len(api.list()),1)
        self.assertIn("options",api.describe())
        self.assertTrue(api.delete(made["id"])["deleted"])
if __name__=="__main__":unittest.main()
