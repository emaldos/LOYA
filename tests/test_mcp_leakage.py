import ast,io,json,logging,os,sys,time,unittest
from unittest import mock
from _mcp_client import McpHarness,arguments_for,is_denied,result_text
from _isolate import IsolatedData,ROOT
from Cores import common_db,crypto_store
from Cores.Services import ai_service
from Cores.Services import evidence_service
from Cores.Services import security_service
from Cores.Services import terminal_service
API_KEY="sk-ant-fake-test-apikey-0001112223334445"
JOB_PASSWORD="FakeJobPass-test-1"
CHAIN_PASSWORD="FakeChainPass-test-2"
EVIDENCE_PASSWORD="FakeEvidencePass-test-3"
QUEUED_PASSWORD="FakeQueuedPass-test-4"
TARGET_UPDATE_PASSWORD="FakeUpdatePass-test-5"
LOOT_ADDED_SECRET="fake-loot-added-secret-test-6"
ENCRYPTION_PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
def read_source(*parts):
    with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
class RecordCapture(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.DEBUG)
        self.lines=[]
    def emit(self,record):
        try:self.lines.append(record.name+" "+record.getMessage()+" "+(logging.Formatter().formatException(record.exc_info) if record.exc_info else ""))
        except Exception as error:self.lines.append("unformatted record "+repr(error))
class SecretSweepTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.capture=RecordCapture()
        cls.loggers=[logging.getLogger(name) for name in ("","mcp","uvicorn","Note","Target","CommandsNotes","SearchCore","Settings")]
        for logger in cls.loggers:logger.addHandler(cls.capture)
        cls.stderr=io.StringIO()
        cls.stderr_patch=mock.patch.object(sys,"stderr",cls.stderr)
        cls.stderr_patch.start()
        cls.harness=McpHarness().start()
        ai_service.set_provider("api",{"api_key":API_KEY,"enabled":True,"provider_kind":"anthropic"})
        terminal_service.start_job("sweep-job-1","batch:sweep","sshpass -p "+JOB_PASSWORD+" ssh test@10.0.0.11","terminal")
        terminal_service.finish_job("sweep-job-1",0,"",10)
        terminal_service._chain_insert("sweep-chain",0,{"job_key":"sweep-chain-1","command":"mysql -u root --password="+CHAIN_PASSWORD+" -e 'select 1'","label":""},"sweep","playbook","Sweep")
        evidence_service.save_job({"command":"mysql -u root -p"+EVIDENCE_PASSWORD,"output":"password="+EVIDENCE_PASSWORD+"\nok","job_key":"sweep-job-2"})
        from Cores.Bridge import api
        api.TargetsAPI().set_live_target(cls.harness.profiles["A"]["target_id"])
        cls.markers={"FakePass-test-A":"target A password","FakePass-test-B":"target B password","fake-loot-secret-test-A":"loot A","fake-loot-secret-test-B":"loot B",API_KEY:"api key",JOB_PASSWORD:"job password",CHAIN_PASSWORD:"chain password",EVIDENCE_PASSWORD:"evidence password",QUEUED_PASSWORD:"queued password",TARGET_UPDATE_PASSWORD:"target update password",LOOT_ADDED_SECRET:"added loot secret",cls.harness.main_token():"main token"}
        cls.harness.set_all_levels("allow")
        levels={key:"allow" for key in ai_service.PERMISSION_TOOL_MAP}
        levels["terminal_run"]="ask"
        cls.harness.set_levels(levels)
        cls.client=cls.harness.client("sweep")
        cls.markers[cls.client.token]="client token"
        cls.tools={tool["name"]:tool for tool in cls.client.list_tools()}
        cls.results={}
        samples=cls.harness.samples("A")
        samples.update({"loot_id":cls.harness.profiles["A"]["loot_id"],"job_key":"sweep-job-1"})
        read_names={tool for key,(entity,action) in ai_service.PERMISSION_LABELS.items() if action in ("Read","Secrets") for tool in ai_service.PERMISSION_TOOL_MAP[key]}
        for name,tool in cls.tools.items():
            if name not in read_names:continue
            cls.results[name]=json.dumps(cls.client.call_tool(name,arguments_for(tool,samples),timeout=90))
        target_id=cls.harness.profiles["A"]["target_id"]
        writes={"targets_update":{"target_id":target_id,"name":"test-host-a","values":{"IP":"10.0.0.11","Password":TARGET_UPDATE_PASSWORD}},"loot_add":{"secret":LOOT_ADDED_SECRET,"username":"test-user-a","kind":"password","target_id":target_id},"terminal_run":{"command":"sshpass -p "+QUEUED_PASSWORD+" ssh test@10.0.0.11","reason":"test sweep"}}
        for name,arguments in writes.items():
            arguments={key:value for key,value in arguments.items() if key in ((cls.tools[name].get("inputSchema") or {}).get("properties") or {})}
            cls.results["write:"+name]=json.dumps(cls.client.call_tool(name,arguments,timeout=90))
        request_id=json.loads(result_text(json.loads(cls.results["write:terminal_run"]))).get("request_id")
        cls.results["write:terminal_run_status"]=json.dumps(cls.client.call_tool("terminal_run_status",{"request_id":request_id}))
        for name in ("targets_live_get","targets_list","loot_list"):cls.results["after:"+name]=json.dumps(cls.client.call_tool(name,arguments_for(cls.tools[name],samples)))
        profile_calls={"profile_get":{"target_id":target_id,"include_provenance":True},"profile_run_candidates":{"texts":["x {Password} {IPv4}"],"target_id":target_id},"element_config_get":{"name":"Password"}}
        for name,arguments in profile_calls.items():cls.results["profile:"+name]=json.dumps(cls.client.call_tool(name,arguments))
        cls.validation_echo=cls.client.call_tool("notes_get",{"note_id":"password="+JOB_PASSWORD})
        cls.results["error:targets_update"]=json.dumps(cls.client.call_tool("targets_update",{"target_id":"missing-target","name":"x","values":{"Password":TARGET_UPDATE_PASSWORD}}))
        cls.pending=json.dumps(ai_service.pending_approvals())
        cls.audit=json.dumps(security_service.list_audit_events(1000))
    @classmethod
    def tearDownClass(cls):
        try:cls.harness.stop()
        finally:
            cls.stderr_patch.stop()
            for logger in cls.loggers:logger.removeHandler(cls.capture)
    def hits(self,text,allowed=()):
        return sorted(label for marker,label in self.markers.items() if marker in text and label not in allowed)
    def test_secrets_reach_no_tool_result_except_targets_secret_values(self):
        leaks={name:self.hits(text) for name,text in self.results.items() if name!="targets_secret_values" and self.hits(text)}
        self.assertEqual({},leaks)
        self.assertGreaterEqual(len(self.results),50)
    def test_profile_tools_show_secret_values_only_as_refs(self):
        candidates=self.results["profile:profile_run_candidates"]
        self.assertIn("loot:"+str(self.harness.profiles["A"]["loot_id"]),candidates)
        self.assertIn("test-user-a",candidates)
        self.assertIn("masked",self.results["profile:profile_get"])
        self.assertEqual([],self.hits(candidates)+self.hits(self.results["profile:profile_get"])+self.hits(self.results["profile:element_config_get"]))
    def test_targets_secret_values_is_the_only_tool_that_returns_a_target_secret(self):
        self.assertIn("FakePass-test-A",self.results["targets_secret_values"])
        self.assertEqual(["target A password"],self.hits(self.results["targets_secret_values"]))
        self.harness.set_levels({"targets_secrets":"deny"})
        try:
            result=self.client.call_tool("targets_secret_values",arguments_for(self.tools["targets_secret_values"],self.harness.samples("A")))
            self.assertTrue(is_denied(result),result_text(result)[:200])
            self.assertEqual([],self.hits(json.dumps(result)))
        finally:
            self.harness.set_levels({"targets_secrets":"allow"})
    def test_error_messages_never_echo_secret_arguments(self):
        self.assertEqual([],self.hits(self.results["error:targets_update"]))
        self.assertTrue(self.validation_echo.get("isError"))
    def test_audit_log_and_approvals_hold_no_secret(self):
        self.assertIn("terminal_run",self.audit)
        self.assertEqual([],self.hits(self.audit))
        self.assertEqual([],self.hits(self.pending))
    def test_log_records_and_stderr_hold_no_secret(self):
        self.assertEqual([],[line[:200] for line in self.capture.lines if self.hits(line)])
        self.assertEqual([],self.hits(self.stderr.getvalue()))
    def test_files_in_the_data_folder_hold_no_terminal_or_evidence_secret(self):
        terminal_markers=(JOB_PASSWORD,CHAIN_PASSWORD,EVIDENCE_PASSWORD,QUEUED_PASSWORD,self.harness.main_token(),self.client.token)
        found=[]
        for directory,_folders,files in os.walk(self.harness.data_dir):
            for name in files:
                path=os.path.join(directory,name)
                try:
                    with open(path,"rb") as handle:data=handle.read()
                except OSError:continue
                found.extend((os.path.relpath(path,self.harness.data_dir),self.markers[marker]) for marker in terminal_markers if marker.encode("utf-8") in data)
        self.assertEqual([],found)
class TerminalJobCommandTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
    def tearDown(self):
        self.isolated.stop()
    def test_sa_211_a_typed_password_is_masked_in_the_stored_job(self):
        job=terminal_service.start_job("sa211-1","s1","sshpass -p "+JOB_PASSWORD+" ssh test@10.0.0.11","terminal")
        for field in ("command","label"):self.assertNotIn(JOB_PASSWORD,job[field])
        self.assertEqual("sshpass -p [redacted] ssh test@10.0.0.11",job["command"])
        self.assertTrue(job["needs_secret"])
        self.assertNotIn(JOB_PASSWORD,json.dumps(terminal_service.list_jobs()))
    def test_sa_211_a_job_without_a_secret_is_kept_as_typed_and_can_rerun(self):
        job=terminal_service.start_job("sa211-2","s1","nmap -sV -p 80,443 10.0.0.11","terminal")
        self.assertEqual("nmap -sV -p 80,443 10.0.0.11",job["command"])
        self.assertFalse(job["needs_secret"])
    def test_sa_211_chain_and_batch_steps_are_masked_but_run_with_the_real_command(self):
        executed=[]
        def execute(shell_id,job_key,command):
            executed.append(command)
            return True,0,"ok"
        with mock.patch.object(terminal_service,"_execute_job",execute):
            started=terminal_service.start_batch("",[{"command":"curl -u admin:"+JOB_PASSWORD+" http://10.0.0.11/","label":"login with --password "+JOB_PASSWORD}],1,"batch")
            chain=terminal_service.start_chain("",[{"command":"mysql --password="+CHAIN_PASSWORD+" -e 'select 1'"}],"stop")
            deadline=time.time()+20
            while len(executed)<2 and time.time()<deadline:time.sleep(0.05)
        self.assertIn("curl -u admin:"+JOB_PASSWORD+" http://10.0.0.11/",executed)
        self.assertIn("mysql --password="+CHAIN_PASSWORD+" -e 'select 1'",executed)
        stored=json.dumps(terminal_service.list_jobs())
        self.assertNotIn(JOB_PASSWORD,stored)
        self.assertNotIn(CHAIN_PASSWORD,stored)
        self.assertTrue(terminal_service.get_job(started["job_keys"][0])["needs_secret"])
        self.assertTrue(all(step["needs_secret"] for step in terminal_service.chain_status(chain["chain_id"])["steps"]))
    def test_sa_211_the_dashboard_recent_jobs_show_the_masked_command(self):
        from Cores.Services import dashboard_service
        terminal_service.start_job("sa211-3","s1","smbclient -U admin%"+JOB_PASSWORD+" //10.0.0.11/c$","terminal")
        terminal_service.finish_job("sa211-3",0,"",1)
        self.assertNotIn(JOB_PASSWORD,json.dumps(dashboard_service._recent_jobs(10),default=str))
class ApiKeyStorageTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
        self.kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
        with common_db.connection() as connection:common_db.ensure_schema(connection)
    def tearDown(self):
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self.kdf
        self.isolated.stop()
    def settings_bytes(self):
        with open(os.path.join(self.dir,"settings.json"),"rb") as handle:return handle.read()
    def enable_encryption(self):
        ok,message=security_service.set_encryption(True,new_pin=ENCRYPTION_PIN)
        self.assertTrue(ok,message)
    def test_sa_210_the_api_key_is_kept_in_the_encrypted_database_not_settings_json(self):
        self.enable_encryption()
        masked=ai_service.set_provider("api",{"enabled":True,"provider_kind":"anthropic","api_key":API_KEY})
        self.assertTrue(masked["api_key_set"])
        self.assertNotIn(API_KEY.encode(),self.settings_bytes())
        self.assertNotIn(API_KEY[-12:].encode(),self.settings_bytes())
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
        ai_service.set_provider("api",{"model":"claude-test"})
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
        security_service.lock_now("test")
        self.assertEqual("",ai_service.get_providers()["api"]["api_key"])
        security_service.unlock(ENCRYPTION_PIN)
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
        ai_service.set_provider("api",{"api_key":""})
        self.assertEqual("",ai_service.get_providers()["api"]["api_key"])
        from Cores import secret_store
        self.assertIsNone(secret_store.get(ai_service.API_KEY_SECRET_NAME))
    def test_sa_210_a_key_saved_in_clear_before_encryption_is_moved_on_first_read(self):
        ai_service.set_provider("api",{"enabled":True,"api_key":API_KEY})
        self.assertIn(API_KEY.encode(),self.settings_bytes())
        self.enable_encryption()
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
        self.assertNotIn(API_KEY.encode(),self.settings_bytes())
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
    def test_sa_210_without_encryption_the_key_stays_where_it_was(self):
        ai_service.set_provider("api",{"enabled":True,"api_key":API_KEY})
        self.assertEqual(API_KEY,ai_service.get_providers()["api"]["api_key"])
        self.assertEqual(API_KEY,json.loads(self.settings_bytes())["extensions"]["ai_providers"]["api"]["api_key"])
class SdkLoggingTest(unittest.TestCase):
    def test_sa_213_building_the_server_leaves_the_root_logger_alone(self):
        from Cores.Bridge import mcp_server
        root=logging.getLogger()
        saved_handlers=list(root.handlers);saved_level=root.level
        try:
            for handler in list(root.handlers):root.removeHandler(handler)
            root.setLevel(logging.WARNING)
            mcp_server.build_server()
            self.assertEqual([],root.handlers)
            self.assertEqual(logging.WARNING,root.level)
            self.assertGreaterEqual(logging.getLogger("mcp.server.streamable_http").getEffectiveLevel(),logging.WARNING)
        finally:
            for handler in list(root.handlers):root.removeHandler(handler)
            for handler in saved_handlers:root.addHandler(handler)
            root.setLevel(saved_level)
    def test_sa_213_sdk_info_records_do_not_reach_stderr(self):
        from Cores.Bridge import mcp_server
        root=logging.getLogger()
        saved_handlers=list(root.handlers);saved_level=root.level
        buffer=io.StringIO()
        try:
            for handler in list(root.handlers):root.removeHandler(handler)
            root.setLevel(logging.WARNING)
            with mock.patch.object(sys,"stderr",buffer):
                mcp_server.build_server()
                logging.getLogger("mcp.server.streamable_http").info("Terminating session: test-session-id")
                logging.getLogger("mcp.server.mcpserver.server").info("Tool %r failed: %r","notes_get","password=fake-test-value")
            self.assertNotIn("test-session-id",buffer.getvalue())
            self.assertNotIn("fake-test-value",buffer.getvalue())
        finally:
            for handler in list(root.handlers):root.removeHandler(handler)
            for handler in saved_handlers:root.addHandler(handler)
            root.setLevel(saved_level)
    def test_the_standalone_token_print_is_only_in_serve_forever(self):
        source=read_source("Cores","Services","mcp_local_service.py")
        tree=ast.parse(source)
        writers=[node for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=="write" and isinstance(node.func.value,ast.Attribute) and node.func.value.attr=="stderr"]
        owners=[function.name for function in ast.walk(tree) if isinstance(function,ast.FunctionDef) for node in ast.walk(function) if node in writers]
        self.assertEqual(["serve_forever"],owners)
        self.assertNotIn("serve_forever",read_source("RunLOYA.py"))
        self.assertNotIn("serve_forever",read_source("LOYA_NG.py"))
class AiFuturesReviewTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        common_db.set_locked(False)
    def tearDown(self):
        common_db.set_locked(False)
        self.isolated.stop()
    def test_review_store_keeps_hashes_and_ids_but_never_record_content(self):
        from Cores.Services.ai_futures import models,review
        content="Login with password="+JOB_PASSWORD+" on test-host-a"
        source=models.source_info("db:Notes","1",{"content":content,"revision":1},adapter="tests.fake_adapter:FakeAdapter")
        record=models.Record(id=models.stable_id("note","db:Notes","1"),record_type="note",title="Test note "+JOB_PASSWORD,content=content,source=source).finalized()
        capture=RecordCapture()
        logging.getLogger().addHandler(capture)
        try:
            store=review.ApprovalStore()
            store.decide_record("dataset-test",record,models.REVIEW_APPROVED)
            store.lookup("dataset-test",record.id)
            store.decisions("dataset-test")
        finally:
            logging.getLogger().removeHandler(capture)
        self.assertEqual([],[line for line in capture.lines if JOB_PASSWORD in line])
        with common_db.connection() as connection:
            rows=connection.execute("SELECT * FROM "+review.TABLE).fetchall()
        self.assertTrue(rows)
        self.assertNotIn(JOB_PASSWORD,json.dumps([list(row) for row in rows],default=str))
    def test_the_ai_futures_package_does_not_log_or_print(self):
        found=[]
        package=os.path.join(ROOT,"Cores","Services","ai_futures")
        for directory,_folders,files in os.walk(package):
            for name in files:
                if not name.endswith(".py"):continue
                path=os.path.join(directory,name)
                tree=ast.parse(read_source(path))
                for node in ast.walk(tree):
                    if isinstance(node,(ast.Import,ast.ImportFrom)) and any((alias.name or "").split(".")[0]=="logging" for alias in node.names):found.append((name,"import logging"))
                    if isinstance(node,ast.ImportFrom) and (node.module or "").split(".")[0]=="logging":found.append((name,"from logging"))
                    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="print":found.append((name,"print"))
                    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr in ("log_audit_event","_audit"):found.append((name,node.func.attr))
        self.assertEqual([],found)
if __name__=="__main__":
    unittest.main()
