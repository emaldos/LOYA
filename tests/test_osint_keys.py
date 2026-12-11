import json,os,shlex,stat,time,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.tools import launch,osint_keys,registry,store
SHODAN="ShodanFakeKey0123456789AB"
CENSYS_ID="censys-fake-id-0001"
CENSYS_SECRET="CensysFakeSecret0099887766"
HIBP="HibpFakeKey00112233445566"
LINUX={"platform":"linux","kali":{"available":True,"reason":"","shell_id":"shell","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":False}}
WINDOWS={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":None,"gui_reason":""},"windows":{"available":True},"distros":["kali-linux"]}
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
class KeysCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.patches=[mock.patch.object(osint_keys,"_keyring",lambda:None),mock.patch.object(osint_keys,"_secrets",lambda:None),mock.patch.object(osint_keys,"FILE_SECONDS",3600)]
        for patch in self.patches:patch.start()
        osint_keys._session.clear()
        osint_keys._state["swept"]=False
        osint_keys._state["wsl_root"].clear()
        self.audits=[]
        self.audit=mock.patch.object(osint_keys,"_audit",lambda event,detail,success=True:self.audits.append((event,detail)))
        self.audit.start()
    def tearDown(self):
        osint_keys.release_all()
        self.audit.stop()
        for patch in reversed(self.patches):patch.stop()
        osint_keys._session.clear()
        self.iso.stop()
    def settings_text(self):
        path=os.path.join(common_db.data_dir(),"settings.json")
        if not os.path.isfile(path):return ""
        with open(path,encoding="utf-8") as handle:return handle.read()
    def everything_logged(self):return json.dumps(self.audits)
class StorageTests(KeysCase):
    def test_session_fallback_keeps_the_key_out_of_settings(self):
        state=osint_keys.set_key("shodan",{"key":SHODAN})
        self.assertEqual((True,"session"),(state["set"],state["store"]))
        self.assertTrue(state["masked"].endswith(SHODAN[-4:]))
        self.assertNotIn(SHODAN,self.settings_text())
        self.assertIn('"store": "session"',self.settings_text().replace('":"','": "'))
        self.assertEqual({"key":SHODAN},osint_keys.values_of("shodan"))
        self.assertNotIn(SHODAN,self.everything_logged())
    def test_keyring_comes_first(self):
        ring=FakeKeyring()
        with mock.patch.object(osint_keys,"_keyring",lambda:ring):
            state=osint_keys.set_key("censys",{"id":CENSYS_ID,"secret":CENSYS_SECRET})
            self.assertEqual("keyring",state["store"])
            osint_keys._session.clear()
            self.assertEqual({"id":CENSYS_ID,"secret":CENSYS_SECRET},osint_keys.values_of("censys"))
            osint_keys.clear_key("censys")
            self.assertEqual({},ring.items)
        self.assertNotIn(CENSYS_SECRET,self.settings_text())
        self.assertFalse(osint_keys.key_state("censys")["set"])
    def test_encrypted_store_is_the_second_choice(self):
        saved={}
        class FakeSecrets:
            def put(self,name,value,hint=""):saved[name]=value;return True
            def get(self,name):return saved.get(name)
            def delete(self,name):saved.pop(name,None);return True
        with mock.patch.object(osint_keys,"_secrets",lambda:FakeSecrets()):
            self.assertEqual("encrypted",osint_keys.set_key("hibp",HIBP)["store"])
            self.assertEqual({"osint:hibp":HIBP},saved)
            osint_keys._session.clear()
            self.assertEqual({"key":HIBP},osint_keys.values_of("hibp"))
    def test_bad_values_are_refused(self):
        for value in ("short","has space here 123","line\nbreak12345","percent%value1234","x"*401,"quote'value1234"):
            with self.subTest(value=value[:20]):
                with self.assertRaises(ValueError):osint_keys.set_key("shodan",{"key":value})
        with self.assertRaises(ValueError):osint_keys.set_key("censys",{"id":CENSYS_ID})
        with self.assertRaises(ValueError):osint_keys.set_key("nope",{"key":SHODAN})
    def test_locked_app_refuses_changes(self):
        with mock.patch.object(common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError):osint_keys.set_key("shodan",{"key":SHODAN})
    def test_provider_list_never_holds_a_key(self):
        osint_keys.set_key("shodan",{"key":SHODAN})
        listed=osint_keys.providers()
        self.assertNotIn(SHODAN,json.dumps(listed))
        self.assertEqual(["amass","subfinder"],next(item for item in listed if item["id"]=="shodan")["tools"])
        self.assertEqual(["hibp","hunterio","emailrep","leaklookup","intelx","snusbase"],[item["id"] for item in osint_keys.providers("h8mail")])
class InjectionTests(KeysCase):
    def plan(self,line="amass enum -passive -d example.com",shell="shell"):return {"tool_id":"b_amass","shell_id":shell,"line":line,"cwd":"","name":"Amass","terminal_mode":"line","unresolved":[]}
    def test_no_key_leaves_the_plan_alone(self):
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            plan=self.plan()
            self.assertEqual(plan,osint_keys.inject("amass",{"binary":"amass"},plan))
    def test_local_file_is_private_and_removed(self):
        osint_keys.set_key("shodan",{"key":SHODAN})
        osint_keys.set_key("censys",{"id":CENSYS_ID,"secret":CENSYS_SECRET})
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            plan=osint_keys.inject("amass",{"binary":"amass"},self.plan())
        line=plan["line"]
        for secret in (SHODAN,CENSYS_ID,CENSYS_SECRET):self.assertNotIn(secret,line)
        token=plan["osint_keys"]["token"]
        entry=next(item for item in osint_keys._read_ledger() if item["token"]==token)
        config,datasources=entry["paths"]
        self.assertTrue(line.startswith("amass enum -config "),line)
        self.assertIn(config,line)
        self.assertTrue(line.endswith("; rm -- "+shlex.quote(config)+" "+shlex.quote(datasources)),line)
        self.assertNotRegex(line,r"\brm\s+-\w*[rf]")
        with open(config,encoding="utf-8") as handle:self.assertEqual(datasources,json.load(handle)["options"]["datasources"])
        with open(datasources,encoding="utf-8") as handle:data=json.load(handle)
        self.assertEqual({"Shodan":{"apikey":SHODAN},"Censys":{"apikey":CENSYS_ID,"secret":CENSYS_SECRET}},{item["name"]:item["creds"]["account"] for item in data["datasources"]})
        if os.name!="nt":
            for path in (config,datasources):self.assertEqual(0o600,stat.S_IMODE(os.stat(path).st_mode))
            self.assertEqual(0o700,stat.S_IMODE(os.stat(osint_keys.run_dir()).st_mode))
        with open(osint_keys._ledger_path(),encoding="utf-8") as handle:ledger=handle.read()
        for secret in (SHODAN,CENSYS_SECRET):
            self.assertNotIn(secret,ledger)
            self.assertNotIn(secret,self.everything_logged())
            self.assertNotIn(secret,self.settings_text())
        self.assertTrue(osint_keys.release(token))
        self.assertFalse(os.path.exists(config) or os.path.exists(datasources))
        self.assertEqual([],osint_keys._read_ledger())
        self.assertFalse(osint_keys.release(token))
    def test_wsl_file_gets_the_key_on_stdin_only(self):
        osint_keys.set_key("hibp",HIBP)
        calls=[]
        def fake_run(argv,stdin_text=None):
            calls.append((list(argv),stdin_text))
            if argv[-1].startswith("umask 077; d=") or "printf" in argv[-1]:return 0,"/home/kali/.cache/loya_osint_keys"
            return 0,""
        with mock.patch.object(launch,"environment",lambda refresh=False:WINDOWS),mock.patch.object(osint_keys,"_run_wsl",fake_run):
            plan=osint_keys.inject("h8mail",{"binary":"h8mail"},self.plan("h8mail -t jane@example.com -o out.csv","wsl:kali-linux"))
            token=plan["osint_keys"]["token"]
            path=next(item for item in osint_keys._read_ledger() if item["token"]==token)["paths"][0]
            self.assertTrue(path.startswith("/home/kali/.cache/loya_osint_keys/"))
            self.assertEqual("h8mail -c "+path+" -t jane@example.com -o out.csv; rm -- "+path,plan["line"])
            for argv,_stdin in calls:self.assertNotIn(HIBP," ".join(argv))
            written=[stdin for argv,stdin in calls if stdin]
            self.assertEqual(["[h8mail]\nhibp = %s\n"%HIBP],written)
            self.assertTrue(all(argv[:4]==["wsl.exe","-d","kali-linux","--exec"] for argv,_stdin in calls))
            osint_keys.release(token)
        self.assertEqual(["wsl.exe","-d","kali-linux","--exec","rm","-f","--",path],calls[-1][0])
    def test_shells_and_user_flags_that_get_no_file(self):
        osint_keys.set_key("shodan",{"key":SHODAN})
        with mock.patch.object(launch,"environment",lambda refresh=False:WINDOWS):
            for plan in (self.plan(shell="powershell"),self.plan(shell="cmd"),self.plan("amass enum -d example.com -config /home/kali/mine.yaml","wsl:kali-linux")):
                with self.subTest(line=plan["line"],shell=plan["shell_id"]):
                    out=osint_keys.inject("amass",{"binary":"amass"},plan)
                    self.assertEqual(plan["line"],out["line"])
                    self.assertNotIn("token",out.get("osint_keys") or {})
        self.assertEqual([],osint_keys._read_ledger())
    def test_subfinder_provider_config(self):
        osint_keys.set_key("censys",{"id":CENSYS_ID,"secret":CENSYS_SECRET})
        osint_keys.set_key("github",{"token":"ghp_FakeToken0123456789"})
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            plan=osint_keys.inject("subfinder",{"binary":"subfinder"},self.plan("subfinder -d example.com -silent | tee subs.txt"))
        path=osint_keys._read_ledger()[0]["paths"][0]
        self.assertEqual("subfinder -pc "+shlex.quote(path)+" -d example.com -silent | tee subs.txt; rm -- "+shlex.quote(path),plan["line"])
        with open(path,encoding="utf-8") as handle:data=json.load(handle)
        self.assertEqual({"censys":[CENSYS_ID+":"+CENSYS_SECRET],"github":["ghp_FakeToken0123456789"]},data)
    def test_insert_flag_and_suffix_rules(self):
        self.assertEqual("cd -- amass && amass enum -config /k/c.yaml -d x",osint_keys.insert_flag("cd -- amass && amass enum -d x","amass","-config","/k/c.yaml",("enum",)))
        self.assertEqual("sudo h8mail -c /k/h.ini -t a@example.com",osint_keys.insert_flag("sudo h8mail -t a@example.com","h8mail","-c","/k/h.ini"))
        self.assertIsNone(osint_keys.insert_flag("echo nothing","amass","-config","/k/c.yaml"))
        for line in ("amass enum -d x &","amass enum -d x # note","amass enum -d x |"):
            with self.subTest(line=line):self.assertEqual("",osint_keys.cleanup_suffix(line,["/k/c.yaml"]))
        self.assertEqual("; rm -- /k/c.yaml",osint_keys.cleanup_suffix("amass enum -d x","/k/c.yaml".split(",")))
    def test_stale_files_are_swept_on_start(self):
        folder=osint_keys.run_dir()
        old=os.path.join(folder,"999999_0123456789abcdef_config.yaml")
        orphan=os.path.join(folder,"999998_fedcba9876543210_h8mail.ini")
        for path in (old,orphan):
            with open(path,"w",encoding="utf-8") as handle:handle.write("x")
        osint_keys._write_ledger([{"token":"0123456789abcdef","tool":"amass","pid":999999,"created":time.time()-10,"where":"local","paths":[old]},{"token":"aaaaaaaaaaaaaaaa","tool":"amass","pid":os.getpid(),"created":time.time()-99999,"where":"local","paths":[os.path.join(folder,"outside.yaml")]}])
        with mock.patch.object(osint_keys,"_pid_alive",lambda pid:False):result=osint_keys.cleanup_stale()
        self.assertEqual({"released":2,"orphans":1},result)
        self.assertFalse(os.path.exists(old) or os.path.exists(orphan))
        self.assertEqual([],osint_keys._read_ledger())
    def test_a_failed_write_leaves_nothing_behind(self):
        osint_keys.set_key("hibp",HIBP)
        def failing(argv,stdin_text=None):
            if stdin_text:return 1,""
            return 0,"/home/kali/.cache/loya_osint_keys"
        with mock.patch.object(launch,"environment",lambda refresh=False:WINDOWS),mock.patch.object(osint_keys,"_run_wsl",failing):
            with self.assertRaises(ValueError):osint_keys.inject("h8mail",{"binary":"h8mail"},self.plan("h8mail -t a@example.com","wsl:kali-linux"))
        self.assertEqual([],osint_keys._read_ledger())
        self.assertEqual([],osint_keys.active_tokens())
class JobLifetimeTests(KeysCase):
    def plan(self,line="subfinder -d example.com -silent",shell="shell"):return {"tool_id":"b_subfinder","shell_id":shell,"line":line,"cwd":"","name":"subfinder","terminal_mode":"line","unresolved":[]}
    def injected(self,line="subfinder -d example.com -silent"):
        osint_keys.set_key("shodan",{"key":SHODAN})
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):plan=osint_keys.inject("subfinder",{"binary":"subfinder"},self.plan(line))
        token=plan["osint_keys"]["token"]
        return plan,token,next(item for item in osint_keys._read_ledger() if item["token"]==token)["paths"]
    def test_a_cancelled_job_removes_its_key_file_at_once(self):
        from Cores.Services import terminal_service
        plan,token,paths=self.injected()
        terminal_service.start_job("job-cancel","tab-1",plan["line"])
        self.assertTrue(all(os.path.exists(path) for path in paths))
        terminal_service.finish_job("job-cancel",130)
        self.assertFalse(any(os.path.exists(path) for path in paths))
        self.assertNotIn(token,osint_keys.active_tokens())
        self.assertEqual([],osint_keys._read_ledger())
    def test_a_killed_or_closed_session_removes_the_key_files_of_its_jobs(self):
        from Cores.Services import terminal_service
        plan,_token,paths=self.injected("subfinder -d example.com | tee subs.txt")
        terminal_service.start_job("job-killed","tab-2",plan["line"])
        terminal_service.reap_running_jobs("tab-2")
        self.assertFalse(any(os.path.exists(path) for path in paths))
        plan,_token,paths=self.injected()
        terminal_service.start_job("job-marked","tab-3",plan["line"])
        terminal_service.mark_job("job-marked","killed")
        self.assertFalse(any(os.path.exists(path) for path in paths))
    def test_a_started_job_keeps_its_file_only_briefly(self):
        from Cores.Services import terminal_service
        plan,token,paths=self.injected("subfinder -d example.com &")
        entry=osint_keys._read_ledger()[0]
        self.assertLessEqual(entry["expires"]-entry["created"],osint_keys.FILE_SECONDS)
        terminal_service.start_job("job-background","tab-4",plan["line"])
        started=osint_keys._read_ledger()[0]
        self.assertLessEqual(started["expires"],time.time()+osint_keys.START_SECONDS+1)
        terminal_service.finish_job("job-background",0)
        self.assertTrue(all(os.path.exists(path) for path in paths))
        osint_keys.cleanup_stale(started["expires"]+1)
        self.assertFalse(any(os.path.exists(path) for path in paths))
        self.assertNotIn(token,osint_keys.active_tokens())
    def test_the_unused_file_lifetime_is_short(self):
        self.patches[2].stop()
        try:self.assertLessEqual(osint_keys.FILE_SECONDS,600)
        finally:self.patches[2].start()
        self.assertLessEqual(osint_keys.SWEEP_SECONDS,120)
    def test_a_job_line_that_names_an_unknown_token_changes_nothing(self):
        from Cores.Services import terminal_service
        _plan,_token,paths=self.injected()
        terminal_service.start_job("job-other","tab-5","cat /tmp/1_0123456789abcdef_provider_config.yaml")
        terminal_service.finish_job("job-other",0)
        self.assertTrue(all(os.path.exists(path) for path in paths))
    def test_the_sweeper_runs_after_a_key_file_is_made(self):
        self.injected()
        sweeper=osint_keys._state.get("sweeper")
        self.assertIsNotNone(sweeper)
        self.assertTrue(sweeper.daemon)
    def test_the_startup_sweep_removes_files_of_a_closed_app(self):
        folder=osint_keys.run_dir()
        left=os.path.join(folder,"999997_00112233445566aa_provider_config.yaml")
        with open(left,"w",encoding="utf-8") as handle:handle.write("x")
        osint_keys._write_ledger([{"token":"00112233445566aa","tool":"subfinder","pid":999997,"created":time.time(),"where":"local","paths":[left]}])
        with mock.patch.object(osint_keys,"_pid_alive",lambda pid:False):self.assertEqual(1,osint_keys.startup_sweep()["released"])
        self.assertFalse(os.path.exists(left))
        self.assertEqual([],osint_keys._read_ledger())
    def test_a_full_binary_path_gets_the_key(self):
        plan,_token,paths=self.injected("/usr/bin/subfinder -d example.com")
        self.assertTrue(plan["line"].startswith("/usr/bin/subfinder -pc "+shlex.quote(paths[0])+" -d example.com"),plan["line"])
        self.assertIsNone(osint_keys.insert_flag("/usr/bin/notsubfinder -d x","subfinder","-pc","/k/p.yaml"))
        self.assertIsNone(osint_keys.insert_flag("echo subfinder.sh","subfinder","-pc","/k/p.yaml"))
    def test_a_key_that_cannot_be_passed_says_so(self):
        osint_keys.set_key("shodan",{"key":SHODAN})
        with mock.patch.object(launch,"environment",lambda refresh=False:WINDOWS):
            for shell in ("powershell","cmd"):
                with self.subTest(shell=shell):
                    out=osint_keys.inject("subfinder",{"binary":"subfinder"},self.plan(shell=shell))
                    self.assertIn("not passed",out["osint_keys"]["skipped"])
                    self.assertNotIn("token",out["osint_keys"])
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            out=osint_keys.inject("subfinder",{"binary":"subfinder"},self.plan("echo nothing to run"))
        self.assertIn("not passed",out["osint_keys"]["skipped"])
        self.assertEqual([],osint_keys._read_ledger())
class LaunchPlanTests(KeysCase):
    def test_cli_plan_of_the_builtin_tool_carries_the_config_file(self):
        osint_keys.set_key("shodan",{"key":SHODAN})
        registry.load_shipped(refresh=True)
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            plan=launch.cli_plan("b_amass")
        self.assertIn(" -config ",plan["line"])
        self.assertTrue(plan["line"].startswith("amass enum -config "))
        self.assertIn("-passive -d {Domain}",plan["line"])
        self.assertNotIn(SHODAN,json.dumps(plan))
        self.assertEqual(["Shodan"],plan["osint_keys"]["providers"])
        from Cores.Services import terminal_service
        self.assertNotIn(SHODAN,terminal_service.stored_job_command(plan["line"]))
        self.assertTrue(osint_keys.release(plan["osint_keys"]["token"]))
    def test_view_of_a_tool_without_keys_is_unchanged(self):
        registry.load_shipped(refresh=True)
        with mock.patch.object(launch,"environment",lambda refresh=False:LINUX):
            plan=launch.cli_plan("b_sherlock")
        self.assertEqual("sherlock {Username} --print-found",plan["line"])
        self.assertNotIn("osint_keys",plan)
if __name__=="__main__":unittest.main()
