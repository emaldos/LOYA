import base64,http.server,json,os,shlex,socket,tempfile,threading,time,unittest,urllib.request
from _mcp_client import McpHarness,NetworkGuard,result_text
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import ai_service
from Cores.Services import flow_nodes
from Cores.Services import terminal_service
WINDOWS=os.name=="nt"
TINY_PNG=base64.b64encode(bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8ffff3f0005fe02fea7d6a5d50000000049454e44ae426082")).decode("ascii")
class RecordingHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*arguments):pass
    def do_GET(self):
        self.server.hits.append({"path":self.path,"headers":{name.lower():value for name,value in self.headers.items()}})
        route=self.server.routes.get(self.path.split("?",1)[0])
        if route is None:
            body=b"forbidden-service-body"
            self.send_response(200)
        elif route[0]=="redirect":
            body=b""
            self.send_response(302)
            self.send_header("Location",route[1])
        else:
            body=route[1].encode("utf-8")
            self.send_response(200)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
def start_service(routes=None):
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),RecordingHandler)
    server.hits=[]
    server.routes=dict(routes or {})
    server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server
def stop_service(server):
    server.shutdown()
    server.server_close()
class IsolatedCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.data_dir=self.isolated.start()
        self.outside=tempfile.mkdtemp(prefix="loya_outside_")
    def tearDown(self):
        self.isolated.stop()
        import shutil
        shutil.rmtree(self.outside,ignore_errors=True)
class ProgramArgumentTest(IsolatedCase):
    def test_terminal_shell_values_never_reach_the_argv(self):
        shells={shell["id"] for shell in terminal_service.list_shells()}
        for hostile in ("--evil","cmd; calc","pwsh -c calc","bash\n--login"):self.assertNotIn(hostile,shells)
        command="echo one; echo two && echo three\n--help `id` $(id)"
        for shell_id in shells:
            with self.subTest(shell=shell_id):
                argv=terminal_service._one_shot_command(shell_id,command)
                self.assertEqual(command,argv[-1])
                self.assertEqual(1,argv.count(command))
                self.assertFalse(any(command in part for part in argv[:-1]))
    def test_flow_values_are_one_quoted_word_for_every_shell(self):
        from Cores.Services import flow_engine,flow_rules
        hostile="a; echo pwned-marker && rm -rf test\n--help $(id) `id` 'quote' \"double\""
        quoter=flow_rules.shell_quoter("bash",windows=False)
        resolved,missing,warnings=flow_engine.resolve_command("echo ${value}",None,{"vars":{"value":hostile}},quoter)
        words=shlex.split(resolved)
        self.assertEqual(2,len(words),resolved)
        self.assertEqual("echo",words[0])
        self.assertNotIn("\n",resolved)
        self.assertTrue(words[1].startswith("a; echo pwned-marker"))
        for shell_kind in ("powershell","cmd"):
            with self.subTest(shell=shell_kind):
                shell_id="pwsh" if shell_kind=="powershell" else "cmd"
                try:resolved,_missing,_warnings=flow_engine.resolve_command("echo ${value}",None,{"vars":{"value":"a; echo pwned-marker & calc | more"}},flow_rules.shell_quoter(shell_id,windows=True))
                except flow_rules.RuleError:continue
                self.assertNotEqual("echo a; echo pwned-marker & calc | more",resolved)
                self.assertTrue(resolved.startswith("echo \"") or resolved.startswith("echo '"),resolved)
    def test_script_nodes_get_their_code_from_a_file_never_from_the_argv(self):
        from Cores.Services import flow_scripts
        path=os.path.join(self.outside,"script.py")
        for language in flow_scripts.LANGUAGES:
            with self.subTest(language=language):
                argv=flow_scripts.script_argv(language,path,which=lambda name:"/usr/bin/"+name)
                if argv is None:continue
                self.assertEqual(path,argv[-1])
                self.assertFalse(any(part.startswith("-c") and len(part)>2 for part in argv))
    def test_external_agent_prompts_go_through_stdin_and_options_are_fixed(self):
        from Cores.Services import ext_agents_service
        argv=ext_agents_service.codex_argv({"model":"gpt-test","effort":"medium","sandbox":"read-only"},self.outside,"http://127.0.0.1:1/mcp","")
        self.assertEqual("-",argv[-1])
        self.assertIn("approval_policy=\"never\"",argv)
        self.assertEqual(argv[argv.index("-s")+1],"read-only")
    def test_sa_188_agent_model_names_cannot_start_like_an_option(self):
        from Cores.Services import ext_agents_service
        for hostile in ("--dangerously-bypass-approvals-and-sandbox","-c","-m"):
            with self.subTest(model=hostile):
                with self.assertRaises(ext_agents_service.ExtAgentError):ext_agents_service.set_config("codex",{"model":hostile})
        ext_agents_service.set_config("codex",{"model":"gpt-5-test"})
        for hostile in ("gpt; calc","gpt test","gpt\n--x","gpt$(id)"):
            with self.subTest(model=hostile):
                with self.assertRaises(ext_agents_service.ExtAgentError):ext_agents_service.set_config("codex",{"model":hostile})
    def test_cli_launch_lines_keep_the_cli_path_as_one_word(self):
        from Cores.Services import ext_cli_launch
        self.assertEqual({"claude_code":[],"codex_cli":[],"hermes_agent":[]},ext_cli_launch.LAUNCH_ARGS)
        cli=os.path.join(self.outside,"tools & more; x","claude")
        self.assertEqual([cli],shlex.split(ext_cli_launch.launch_line(cli,"bash")))
        self.assertEqual("\""+cli+"\"",ext_cli_launch.launch_line(cli,"cmd"))
        self.assertEqual("& '"+cli+"'",ext_cli_launch.launch_line(cli,"pwsh"))
        quoted=os.path.join(self.outside,"it's","claude")
        self.assertEqual("& '"+quoted.replace("'","''")+"'",ext_cli_launch.launch_line(quoted,"powershell"))
    def test_connections_installer_runs_only_its_fixed_lines_once_per_confirmation(self):
        from Cores.Services import ext_connections_service
        for tool,platforms in ext_connections_service.INSTALL_METHODS.items():
            for platform_name,methods in platforms.items():
                for method in methods:
                    with self.subTest(tool=tool,platform=platform_name,method=method["id"]):
                        self.assertTrue(method["source"].startswith("https://"),method["source"])
                        for line in method["lines"].values():self.assertNotIn("{",line)
        with self.assertRaises(ext_connections_service.ConnectionError_):ext_connections_service._method("claude_code","native; calc")
        with self.assertRaises(ext_connections_service.ConnectionError_):ext_connections_service._take_confirm("claude_code","native","forged-test-token")
        ext_connections_service._confirm["test-token-once"]={"tool":"claude_code","method":"native","exp":time.time()+60}
        ext_connections_service._take_confirm("claude_code","native","test-token-once")
        with self.assertRaises(ext_connections_service.ConnectionError_):ext_connections_service._take_confirm("claude_code","native","test-token-once")
class McpProgramTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness=McpHarness().start()
        from Cores.Bridge import api
        cls.targets_api=api.TargetsAPI()
        cls.commands_api=api.CommandsAPI()
        cls.target_id=cls.harness.profiles["A"]["target_id"]
        cls.targets_api.set_live_target(cls.target_id)
        cls.command_id=cls.commands_api.create("V09 quick run","Test","Test","echo {IP}","test","test harness")["id"]
    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()
    def setUp(self):
        self.saved_mode=ai_service.terminal_approval_mode()
        terminal_service.clear_ai_requests()
    def tearDown(self):
        ai_service.set_terminal_approval_mode(self.saved_mode)
        self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":"10.0.0.11","Password":"FakePass-test-A"})
        for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
        terminal_service.clear_ai_requests()
        self.harness.set_levels(ai_service._default_levels())
    def test_sa_184_quick_run_with_an_unsafe_target_value_waits_for_the_operator_in_allow_mode(self):
        self.harness.set_levels({"quickrun_read":"allow","quickrun_run":"allow"})
        ai_service.set_terminal_approval_mode("allow")
        for hostile in ("10.0.0.11; echo injected-marker","10.0.0.11\necho injected-marker","--script=injected-marker","$(echo injected-marker)","10.0.0.11 | echo injected-marker"):
            with self.subTest(value=hostile):
                terminal_service.clear_ai_requests()
                self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":hostile,"Password":"FakePass-test-A"})
                client=self.harness.client("v09-quickrun")
                result=client.call_tool("quickrun_run",{"command_id":self.command_id,"reason":"test"})
                self.assertFalse(result.get("isError"),result_text(result))
                queued=terminal_service.list_ai_requests(True)
                self.assertEqual(1,len(queued),"an unsafe target value ran without the operator")
                self.assertEqual("echo "+hostile.strip(),queued[0]["command"])
        self.assertEqual([],[job for job in terminal_service.list_jobs(None,50) if "injected-marker" in str(job.get("command"))])
    def test_sa_184_a_linear_chain_with_an_unsafe_target_value_asks_and_shows_the_exact_steps(self):
        from Cores.Services import playbooks_service
        self.harness.set_levels({"chains_read":"allow","chains_run":"allow"})
        playbook_id=playbooks_service.create_playbook("V09 linear chain")
        try:
            playbooks_service.add_step(playbook_id,self.command_id,"CommandsNotes")
            self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":"10.0.0.11 && echo injected-marker","Password":"FakePass-test-A"})
            client=self.harness.client("v09-linear-chain")
            seen=[]
            def operator():
                deadline=time.time()+15
                while time.time()<deadline and not seen:
                    for approval in ai_service.pending_approvals():
                        seen.append(approval)
                        ai_service.resolve_approval(approval["id"],"deny")
                    time.sleep(0.02)
            thread=threading.Thread(target=operator)
            thread.start()
            result=client.call_tool("chains_run",{"chain_id":playbook_id})
            thread.join(20)
            self.assertTrue(result.get("isError"))
            self.assertEqual(1,len(seen))
            self.assertEqual(["echo 10.0.0.11 && echo injected-marker"],seen[0]["commands"])
            self.assertIn("unsafe_target_values",seen[0]["summary"])
        finally:
            playbooks_service.delete_playbook(playbook_id)
    def test_attachment_names_never_leave_the_attachment_folder(self):
        self.harness.set_levels({"notes_read":"allow","notes_edit":"allow"})
        client=self.harness.client("v09-attachments")
        note_id=self.harness.profiles["A"]["note_id"]
        outside=tempfile.mkdtemp(prefix="loya_outside_")
        hostile=["../../escape-marker.txt","..\\..\\escape-marker.txt",os.path.join(outside,"escape-marker.txt"),"\\\\server.test\\share\\escape-marker.txt","C:escape-marker.txt","CON","NUL","escape-marker.txt:stream","escape-marker.txt."]
        for name in hostile:
            with self.subTest(name=name):
                result=client.call_tool("notes_attachment_add",{"note_id":note_id,"filename":name,"data_base64":"dGVzdA=="})
                self.assertFalse(result.get("isError"),result_text(result))
                stored=json.loads(result_text(result))
                for separator in ("/","\\",":"):self.assertNotIn(separator,stored["filename"])
        self.assertEqual([],os.listdir(outside))
        os.rmdir(outside)
        parent=self.harness.data_dir
        for _level in range(4):
            parent=os.path.dirname(parent)
            self.assertFalse(os.path.exists(os.path.join(parent,"escape-marker.txt")),parent)
    def test_evidence_image_names_are_only_labels(self):
        self.harness.set_levels({"reports_read":"allow","reports_add":"allow"})
        client=self.harness.client("v09-evidence")
        result=client.call_tool("report_evidence_add_image",{"name":"..\\..\\..\\evidence-escape.png","data_base64":TINY_PNG,"title":"test"})
        self.assertFalse(result.get("isError"),result_text(result))
        parent=self.harness.data_dir
        for _level in range(4):
            parent=os.path.dirname(parent)
            self.assertFalse(os.path.exists(os.path.join(parent,"evidence-escape.png")),parent)
    def test_report_export_writes_no_file(self):
        self.harness.set_levels({"reports_read":"allow"})
        client=self.harness.client("v09-export")
        def tree():return sorted(os.path.relpath(os.path.join(folder,name),self.harness.data_dir) for folder,_folders,names in os.walk(self.harness.data_dir) for name in names if not name.endswith(("-wal","-shm","-journal")))
        before=tree()
        for fmt in ("markdown","html","json","csv","sarif","pdf","docx"):
            client.call_tool("report_export",{"report_id":self.harness.profiles["A"]["report_id"],"fmt":fmt})
        self.assertEqual(before,tree())
class WindowsPathRuleTest(unittest.TestCase):
    def test_sa_181_unc_device_stream_trailing_and_reserved_names_are_refused(self):
        for path in ("\\\\server.test\\share\\x.txt","//server.test/share/x.txt","\\\\?\\C:\\Data\\x.txt","\\\\.\\C:\\Data\\x.txt","\\\\?\\UNC\\localhost\\C$\\x","C:\\Data \\x.txt","C:\\Data.\\x.txt","C:\\Data\\x.txt.","C:\\Data\\x.txt::$DATA","C:\\Data\\file:stream","C:\\temp\\CON","C:\\temp\\nul.txt","C:\\temp\\COM1.log","C:\\temp\\lpt9","C:\\temp\\conin$","C:\\temp\\COM\u00b9"):
            with self.subTest(path=path):self.assertTrue(flow_nodes.windows_path_refusal(path,windows=True))
        for path in ("C:\\temp\\x.txt","C:\\Users\\test.user\\scan results\\out.xml","D:\\loot\\console.txt","C:\\temp\\com10.txt","C:\\temp\\.hidden"):
            with self.subTest(path=path):self.assertEqual("",flow_nodes.windows_path_refusal(path,windows=True))
        self.assertEqual("",flow_nodes.windows_path_refusal("//server.test/share/x.txt",windows=False))
class ChainFilePathTest(IsolatedCase):
    @unittest.skipUnless(WINDOWS,"Windows path forms")
    def test_sa_181_windows_path_forms_cannot_reach_the_data_folder(self):
        root=os.path.realpath(self.data_dir)
        drive,rest=os.path.splitdrive(root)
        for path in ("\\\\?\\"+root+"\\settings.json","\\\\localhost\\"+drive[0]+"$"+rest+"\\settings.json","\\\\127.0.0.1\\"+drive[0]+"$"+rest+"\\settings.json",root+" \\settings.json",root+".\\settings.json","\\\\?\\UNC\\localhost\\"+drive[0]+"$"+rest+"\\settings.json"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):flow_nodes.safe_path(path)
    def test_sa_181_symlinks_and_junctions_into_the_data_folder_are_refused(self):
        link=os.path.join(self.outside,"looks-harmless")
        try:
            if WINDOWS:
                import _winapi
                _winapi.CreateJunction(os.path.realpath(self.data_dir),link)
            else:os.symlink(self.data_dir,link)
        except OSError as error:self.skipTest("cannot create a link here: "+str(error))
        with self.assertRaises(ValueError):flow_nodes.safe_path(os.path.join(link,"settings.json"))
        with self.assertRaises(ValueError):flow_nodes.safe_path(os.path.join(link,"new-folder","x.txt"))
    def test_relative_and_traversal_paths_are_refused_or_resolved(self):
        for path in ("relative.txt","..\\..\\x.txt","../x.txt","","\x00"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):flow_nodes.safe_path(path)
        traversal=os.path.join(self.outside,"a","..","..",os.path.basename(self.outside),"ok.txt")
        self.assertEqual(os.path.realpath(os.path.join(self.outside,"ok.txt")),flow_nodes.safe_path(traversal))
        escape=os.path.join(self.outside,"..",os.path.relpath(self.data_dir,os.path.dirname(self.outside)),"settings.json")
        with self.assertRaises(ValueError):flow_nodes.safe_path(escape)
    @unittest.skipUnless(WINDOWS,"Windows device names")
    def test_sa_181_device_names_are_refused_for_chain_files(self):
        for name in ("NUL","CON","nul.txt","COM1"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):flow_nodes.safe_path(os.path.join(self.outside,name))
class StagedUploadTest(IsolatedCase):
    def test_staged_names_stay_in_the_upload_folder_and_staged_paths_are_checked(self):
        from Cores.Bridge import api
        payload=base64.b64encode(b"test upload").decode("ascii")
        for name in ("../../upload-escape.txt","..\\..\\upload-escape.txt","C:\\Windows\\upload-escape.txt","\\\\server.test\\share\\upload-escape.txt","upload-escape.txt:stream","/etc/upload-escape.txt"):
            with self.subTest(name=name):
                path=api._stage_upload(name,payload)
                root=os.path.realpath(api._upload_state["dir"])
                self.assertEqual(root,os.path.commonpath([os.path.realpath(path),root]))
                self.assertEqual(os.path.realpath(path),api._staged_path(path))
        outside_file=os.path.join(self.outside,"outside.txt")
        with open(outside_file,"wb") as handle:handle.write(b"test")
        for path in (outside_file,api._upload_state["dir"],os.path.join(api._upload_state["dir"],"..","outside.txt"),os.path.join(api._upload_state["dir"],"missing.txt")):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):api._staged_path(path)
        link=os.path.join(api._upload_state["dir"],"link-out")
        try:
            if WINDOWS:
                import _winapi
                _winapi.CreateJunction(os.path.realpath(self.outside),link)
            else:os.symlink(self.outside,link)
        except OSError as error:self.skipTest("cannot create a link here: "+str(error))
        with self.assertRaises(ValueError):api._staged_path(os.path.join(link,"outside.txt"))
class HttpNodeRedirectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard=NetworkGuard().start()
        cls.forbidden=start_service()
        cls.forbidden_url=f"http://127.0.0.1:{cls.forbidden.server_address[1]}"
        cls.allowed=start_service()
        port=cls.allowed.server_address[1]
        cls.allowed_url=f"http://127.0.0.1:{port}"
        cls.allowed.routes.update({"/to-other-port":("redirect",cls.forbidden_url+"/secret"),"/to-localhost":("redirect",f"http://localhost:{cls.forbidden.server_address[1]}/secret"),"/to-metadata":("redirect","http://169.254.169.254/latest/meta-data/"),"/to-metadata-v6":("redirect","http://[fd00:ec2::254]/latest/meta-data/"),"/to-private":("redirect","http://10.0.0.1/admin"),"/to-mapped":("redirect","http://[::ffff:127.0.0.1]:%d/secret"%cls.forbidden.server_address[1]),"/to-rebind":("redirect","http://rebind.loya.test:%d/secret"%cls.forbidden.server_address[1]),"/to-same":("redirect","/final"),"/final":("body","same-origin-body")})
        cls.saved_getaddrinfo=socket.getaddrinfo
        guarded=socket.getaddrinfo
        def resolver(host,*arguments,**keywords):
            if host=="rebind.loya.test":return cls.saved_getaddrinfo("127.0.0.1",*arguments,**keywords)
            return guarded(host,*arguments,**keywords)
        socket.getaddrinfo=resolver
    @classmethod
    def tearDownClass(cls):
        socket.getaddrinfo=cls.saved_getaddrinfo
        stop_service(cls.forbidden)
        stop_service(cls.allowed)
        cls.guard.stop()
    def setUp(self):
        del self.forbidden.hits[:]
        del self.guard.refused[:]
    def refused(self,url,named=True):
        with self.assertRaises(ValueError) as caught:flow_nodes.http_request("GET",url,timeout=10,named=named)
        return str(caught.exception)
    def test_sa_189_a_redirect_to_another_loopback_port_is_refused(self):
        for path in ("/to-other-port","/to-localhost","/to-mapped"):
            with self.subTest(path=path):
                self.assertIn("refused",self.refused(self.allowed_url+path))
        self.assertEqual([],self.forbidden.hits)
    def test_sa_189_a_redirect_to_metadata_or_private_addresses_never_connects(self):
        for path in ("/to-metadata","/to-metadata-v6","/to-private"):
            with self.subTest(path=path):
                self.assertIn("refused",self.refused(self.allowed_url+path))
        self.assertEqual([],self.guard.refused,"LOYA tried to connect before refusing")
    def test_sa_189_a_name_that_resolves_to_loopback_is_refused(self):
        port=self.forbidden.server_address[1]
        self.assertIn("refused",self.refused(f"http://rebind.loya.test:{port}/secret"))
        self.assertIn("refused",self.refused(self.allowed_url+"/to-rebind"))
        self.assertEqual([],self.forbidden.hits)
    def test_sa_189_a_runtime_value_cannot_name_loopback(self):
        self.assertIn("refused",self.refused(self.forbidden_url+"/secret",named=False))
        self.assertEqual([],self.forbidden.hits)
        self.assertTrue(flow_nodes.url_host_is_named("http://{IPv4}:8080/${path}"))
        self.assertFalse(flow_nodes.url_host_is_named("http://${host}/x"))
        self.assertFalse(flow_nodes.url_host_is_named("${url}"))
    def test_the_named_destination_and_same_origin_redirects_still_work(self):
        result=flow_nodes.http_request("GET",self.allowed_url+"/to-same",timeout=10)
        self.assertEqual((200,"same-origin-body"),(result["status"],result["body"]))
        result=flow_nodes.http_request("GET",self.forbidden_url+"/named",timeout=10)
        self.assertEqual(200,result["status"])
    def test_sa_189_credentials_are_not_forwarded_to_another_origin(self):
        handler=flow_nodes._HttpOnlyRedirect()
        request=urllib.request.Request("http://scanme.example.test/start",headers={"Authorization":"Bearer fake-test-token","Cookie":"session=fake-test","X-Test":"kept"})
        moved=handler.redirect_request(request,None,302,"Found",{},"http://other.example.test/next")
        self.assertEqual({"X-test"},set(moved.headers))
        same=handler.redirect_request(request,None,302,"Found",{},"http://scanme.example.test/next")
        self.assertIn("Authorization",same.headers)
    def test_sa_189_destination_rules(self):
        destination=flow_nodes.HttpDestination("http://intranet.example.test/")
        self.assertEqual("",destination.refusal("intranet.example.test",80,"10.1.2.3"))
        self.assertTrue(destination.refusal("intranet.example.test",80,"127.0.0.1"))
        self.assertTrue(destination.refusal("intranet.example.test",80,"169.254.169.254"))
        self.assertTrue(destination.refusal("other.example.test",80,"10.1.2.3"))
        self.assertTrue(destination.refusal("other.example.test",80,"192.168.1.1"))
        self.assertTrue(destination.refusal("other.example.test",80,"100.100.100.200"))
        self.assertTrue(destination.refusal("other.example.test",80,"::ffff:169.254.169.254"))
        self.assertEqual("",destination.refusal("other.example.test",80,"93.184.216.34"))
        literal=flow_nodes.HttpDestination("http://127.0.0.1:8080/")
        self.assertEqual("",literal.refusal("127.0.0.1",8080,"127.0.0.1"))
        self.assertTrue(literal.refusal("127.0.0.1",8765,"127.0.0.1"))
        self.assertTrue(flow_nodes.HttpDestination("http://127.0.0.1:8080/",named=False).refusal("127.0.0.1",8080,"127.0.0.1"))
class FixedSourceRedirectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guard=NetworkGuard().start()
        cls.forbidden=start_service()
        cls.source=start_service({"/to-other-port":("redirect",f"http://127.0.0.1:{cls.forbidden.server_address[1]}/secret"),"/to-metadata":("redirect","http://169.254.169.254/latest/meta-data/"),"/to-public":("redirect","https://evil.example.test/x")})
        cls.source_host=f"127.0.0.1:{cls.source.server_address[1]}"
    @classmethod
    def tearDownClass(cls):
        stop_service(cls.forbidden)
        stop_service(cls.source)
        cls.guard.stop()
    def test_cve_sources_refuse_redirects_away_from_their_hosts(self):
        from Cores.Services import cve_service
        cve_service._TEST_HOSTS.add(self.source_host)
        try:
            for path in ("/to-other-port","/to-metadata","/to-public"):
                with self.subTest(path=path):
                    url=f"http://{self.source_host}{path}"
                    with self.assertRaises(cve_service.CveError):cve_service._opener(url).open(url,timeout=10)
        finally:
            cve_service._TEST_HOSTS.discard(self.source_host)
        self.assertEqual([],self.forbidden.hits)
        self.assertEqual([],self.guard.refused)
        for url in ("http://127.0.0.1:8765/mcp","https://169.254.169.254/","https://services.nvd.nist.gov.evil.test/","https://user@services.nvd.nist.gov/","https://services.nvd.nist.gov:8443/"):
            with self.subTest(url=url):self.assertFalse(cve_service._url_allowed(url))
    def test_update_downloads_refuse_redirects_away_from_github(self):
        from Cores.Update import update_service
        handler=update_service._GitHubOnlyRedirects()
        request=urllib.request.Request("https://github.com/emaldos/LOYA-Note/releases/download/v1/package.zip")
        for target in (f"http://127.0.0.1:{self.forbidden.server_address[1]}/x","https://169.254.169.254/latest","http://github.com/x","https://github.com.evil.test/x","https://127.0.0.1/x"):
            with self.subTest(target=target):
                with self.assertRaises(update_service.UpdateError):handler.redirect_request(request,None,302,"Found",{},target)
        self.assertIsNotNone(handler.redirect_request(request,None,302,"Found",{},"https://objects.githubusercontent.com/x"))
if __name__=="__main__":
    unittest.main()
