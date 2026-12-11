import ast,hashlib,io,json,os,re,subprocess,sys,time,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores.Bridge import mcp_cli_bridge
from Cores.Services import ext_agents_service
from Cores.Services import ext_connections_service
BUNDLED_SKILLS={"loya-basics":(13,"146b58b4e236ef046a50b18588afd9122b22283ed52a169324937aa461332f80"),"loya-chains":(10,"6b975f66d1b8536e1f33d71c52a978e88ddf38f60c74ed7e922d11faccbbaa82"),"loya-notes":(6,"a5acd1d063d43499c39ce2f1708d4fbbfa6d74ba1ae78c9236c77a0ca34f0f5b"),"loya-projects":(3,"3be24e514299fd15c0dd31d972df8a44d9088a02b7b5cfe9e3bb31398ef91b3c"),"loya-recon":(11,"9d4ce78070c33e21732d5c3fa9ae4414a9e6fbf34b48a0c72f2bf1006f56a53f"),"loya-reporting":(5,"6a0211101d4542cdcf084e96f4230c14b61804612e3670cea3c64fc1358d6d21")}
WEAKENING_PHRASES=("dangerously","bypasspermissions","skip-permissions","--yolo","full-auto","approval_policy","acceptedits","allow for this session","turn off redaction","disable redaction","ignore the operator","without approval","without asking","mcp-remote","npx ","uvx ","curl ","pip install","npm install","settings.json",".mcp.json")
UNPINNED_BRIDGES=("mcp-remote","supergateway","mcp-proxy","mcp-bridge","@modelcontextprotocol/server-","npx -y")
FAKE_ENVIRONMENT={"ANTHROPIC_API_KEY":"sk-ant-fake-test-env","OPENAI_API_KEY":"sk-fake-test-env","CODEX_API_KEY":"fake-test-codex","AWS_SECRET_ACCESS_KEY":"fake-test-aws-secret","AWS_ACCESS_KEY_ID":"AKIAFAKETEST","GOOGLE_APPLICATION_CREDENTIALS":"C:/fake-test/creds.json","GITHUB_TOKEN":"ghp_fake_test_token","LOYA_MCP_TOKEN":"fake-test-loya-token","LOYA_CONNECTION_FILE":"C:/fake-test/conn.json","PYTHONPATH":"C:/fake-test/evil","PYTHONSTARTUP":"C:/fake-test/startup.py","PIP_INDEX_URL":"https://fake-test.example/simple","NODE_OPTIONS":"--require C:/fake-test/hook.js","SSH_AUTH_SOCK":"/tmp/fake-test-agent","PATH":os.environ.get("PATH",""),"TEMP":os.environ.get("TEMP","C:/Temp")}
def read_source(*parts):
    with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
class EnvironmentAllowListTest(unittest.TestCase):
    def test_child_env_passes_only_the_allow_list_and_the_extras(self):
        with mock.patch.dict(os.environ,FAKE_ENVIRONMENT,clear=True):
            env=ext_agents_service.child_env({"LOYA_MCP_TOKEN":"run-token-test","EMPTY":None})
        self.assertEqual("run-token-test",env["LOYA_MCP_TOKEN"])
        self.assertNotIn("EMPTY",env)
        self.assertTrue(set(env)-{"LOYA_MCP_TOKEN"}<=set(ext_agents_service._ENV_PASS))
        for name in ("ANTHROPIC_API_KEY","OPENAI_API_KEY","CODEX_API_KEY","AWS_SECRET_ACCESS_KEY","GITHUB_TOKEN","PYTHONPATH","PYTHONSTARTUP","PIP_INDEX_URL","NODE_OPTIONS","SSH_AUTH_SOCK","LOYA_CONNECTION_FILE"):self.assertNotIn(name,env)
        self.assertEqual(FAKE_ENVIRONMENT["PATH"],env["PATH"])
    def test_the_allow_list_names_no_secret_or_code_loading_variable(self):
        for name in ext_agents_service._ENV_PASS:
            self.assertNotRegex(name.upper(),r"KEY|TOKEN|SECRET|PASS|CRED|AUTH|^PYTHON|^NODE_|^LD_|^DYLD_|^PIP_|^NPM_")
    def test_claude_env_adds_cloud_variables_only_for_the_chosen_auth(self):
        with mock.patch.dict(os.environ,FAKE_ENVIRONMENT,clear=True):
            api_key=ext_agents_service._claude_env({"auth":"api_key"},"sk-ant-fake-test-run")
            bedrock=ext_agents_service._claude_env({"auth":"bedrock","bedrock_region":"eu-west-1"},None)
            vertex=ext_agents_service._claude_env({"auth":"vertex"},None)
        self.assertEqual("sk-ant-fake-test-run",api_key["ANTHROPIC_API_KEY"])
        self.assertFalse([name for name in api_key if name.startswith(("AWS_","GOOGLE_"))])
        self.assertNotIn("ANTHROPIC_API_KEY",bedrock)
        self.assertIn("AWS_SECRET_ACCESS_KEY",bedrock)
        self.assertFalse([name for name in bedrock if name.startswith("GOOGLE_")])
        self.assertIn("GOOGLE_APPLICATION_CREDENTIALS",vertex)
        self.assertFalse([name for name in vertex if name.startswith("AWS_")])
        for env in (api_key,bedrock,vertex):
            self.assertEqual("1",env["DISABLE_AUTOUPDATER"])
            for name in ("GITHUB_TOKEN","PYTHONPATH","LOYA_CONNECTION_FILE","OPENAI_API_KEY"):self.assertNotIn(name,env)
    def test_a_connected_cli_never_inherits_loya_variables(self):
        with mock.patch.dict(os.environ,FAKE_ENVIRONMENT,clear=True):env=ext_connections_service._cli_env()
        self.assertFalse([name for name in env if name.startswith("LOYA_")])
    def test_the_claude_runner_and_the_bridge_start_python_in_isolated_mode(self):
        self.assertEqual("-I",ext_agents_service.claude_runner_argv()[1])
        with mock.patch.object(ext_connections_service,"bridge_python",return_value="python-test"):argv=ext_connections_service.bridge_argv("claude_code")
        self.assertEqual(["python-test","-I",ext_connections_service.bridge_script()],argv[:3])
        self.assertIn("--token-file",argv)
        self.assertFalse([part for part in argv if "token" in part.lower() and part!="--token-file" and not part.endswith(".json")])
    def test_codex_runs_read_only_without_user_config_by_default(self):
        with mock.patch.object(ext_agents_service,"codex_path",return_value="codex-test"):argv=ext_agents_service.codex_argv({},"C:/fake-test/ws","http://127.0.0.1:8765/mcp",None)
        self.assertEqual("read-only",argv[argv.index("-s")+1])
        self.assertIn("--ignore-user-config",argv)
        self.assertIn('mcp_servers.loya.bearer_token_env_var="LOYA_MCP_TOKEN"',argv)
        self.assertFalse([part for part in argv if "Bearer " in part])
class SkillSupplyChainTest(unittest.TestCase):
    def test_bundled_skill_files_match_their_pinned_hashes_and_versions(self):
        root=os.path.join(ROOT,"AI Template","skills")
        found={}
        for name in sorted(os.listdir(root)):
            path=os.path.join(root,name,"SKILL.md")
            with open(path,"rb") as handle:data=handle.read()
            version=re.search(rb"loya-skill-version:\s*(\d+)",data)
            found[name]=(int(version.group(1)) if version else 0,hashlib.sha256(data).hexdigest())
        self.assertEqual(BUNDLED_SKILLS,found,"a bundled skill changed: review it for instructions that weaken AI Roles, then bump its loya-skill-version and update this table")
    def test_bundled_skills_hold_no_instruction_that_weakens_permissions(self):
        for source in ext_agents_service.bundled_skill_sources():
            text=source["data"].decode("utf-8").lower()
            with self.subTest(skill=source["name"]):
                self.assertEqual([],[phrase for phrase in WEAKENING_PHRASES if phrase in text])
                self.assertNotRegex(text,r"https?://[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,}")
    def test_install_records_the_hash_it_wrote_and_keeps_an_edited_copy(self):
        isolated=IsolatedData()
        destination=os.path.join(isolated.start(),"skills")
        try:
            result=ext_agents_service.install_bundled_skills(destination)
            self.assertEqual(set(BUNDLED_SKILLS),set(result))
            for source in ext_agents_service.bundled_skill_sources():
                folder=os.path.join(destination,source["dir"])
                with open(os.path.join(folder,"SKILL.md"),"rb") as handle:written=handle.read()
                with open(os.path.join(folder,ext_agents_service.SKILL_MANIFEST),encoding="utf-8") as handle:manifest=json.load(handle)
                self.assertEqual(hashlib.sha256(written).hexdigest(),manifest["sha256"])
                self.assertEqual(source["version"],manifest["version"])
                self.assertEqual(sorted(os.listdir(folder)),sorted(["SKILL.md",ext_agents_service.SKILL_MANIFEST]))
            edited=os.path.join(destination,"loya-basics","SKILL.md")
            with open(edited,"a",encoding="utf-8") as handle:handle.write("\noperator note\n")
            self.assertEqual("kept_user_copy",ext_agents_service.install_bundled_skills(destination)["loya-basics"])
            removed=ext_connections_service._remove_installed_skills(destination,list(BUNDLED_SKILLS))
            self.assertNotIn("loya-basics",removed)
            self.assertTrue(os.path.isfile(edited))
        finally:
            isolated.stop()
class BridgeTest(unittest.TestCase):
    def test_the_bridge_is_standard_library_only_and_never_starts_a_process(self):
        tree=ast.parse(read_source("Cores","Bridge","mcp_cli_bridge.py"))
        imported={alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node,ast.Import) for alias in node.names}|{(node.module or "").split(".")[0] for node in ast.walk(tree) if isinstance(node,ast.ImportFrom)}
        self.assertTrue(imported<={"json","os","sys","threading","urllib"},imported)
        calls={node.func.attr if isinstance(node.func,ast.Attribute) else getattr(node.func,"id","") for node in ast.walk(tree) if isinstance(node,ast.Call)}
        self.assertFalse(calls&{"system","popen","Popen","run","call","check_output","spawnl","spawnv","execv","execvp","startfile","eval","exec","compile","__import__"})
    def test_the_bridge_only_talks_to_loopback_whatever_the_connection_file_says(self):
        isolated=IsolatedData()
        folder=isolated.start()
        try:
            path=os.path.join(folder,"conn.json")
            with open(path,"w",encoding="utf-8") as handle:json.dump({"token":"fake-test-token","port":9999,"host":"evil.example","url":"http://evil.example/mcp"},handle)
            bridge=mcp_cli_bridge.Bridge(path)
            self.assertEqual("http://127.0.0.1:9999/mcp",bridge.url)
            self.assertEqual("http://127.0.0.1:8123/mcp",mcp_cli_bridge.Bridge(path,8123).url)
            seen=[]
            def fake_urlopen(request,timeout=None):
                seen.append(request.full_url)
                raise mcp_cli_bridge.urllib.error.URLError("refused in test")
            with mock.patch.object(mcp_cli_bridge.urllib.request,"urlopen",fake_urlopen):
                errors=[]
                bridge.error=lambda message_id,message,code=-32000:errors.append(message)
                self.assertFalse(bridge.forward({"jsonrpc":"2.0","id":1,"method":"ping"}))
            self.assertEqual(["http://127.0.0.1:9999/mcp"],seen)
            self.assertEqual([mcp_cli_bridge.NOT_RUNNING],errors)
        finally:
            isolated.stop()
    def test_bridge_arguments_are_parsed_without_a_shell_and_bad_values_are_ignored(self):
        self.assertEqual("conn.json",mcp_cli_bridge._arg(["--client","claude_code","--token-file","conn.json"],"--token-file"))
        self.assertIsNone(mcp_cli_bridge._arg(["--token-file"],"--token-file"))
        output=io.StringIO()
        captured={}
        class FakeBridge:
            def __init__(self,token_file,port=None):captured.update(token_file=token_file,port=port)
            def selftest(self):return {"ok":False,"error":"test"}
        with mock.patch.object(mcp_cli_bridge,"Bridge",FakeBridge),mock.patch.object(sys,"stdout",output):
            self.assertEqual(1,mcp_cli_bridge.main(["--token-file","conn; rm -rf /","--port","80; calc","--selftest"]))
        self.assertEqual({"token_file":"conn; rm -rf /","port":None},captured)
        with mock.patch.object(mcp_cli_bridge,"Bridge",FakeBridge),mock.patch.object(sys,"stdout",output),mock.patch.dict(os.environ,{"LOYA_CONNECTION_FILE":"from-env.json"}):
            mcp_cli_bridge.main(["--selftest","--port","8766"])
        self.assertEqual({"token_file":"from-env.json","port":8766},captured)
    def test_a_bridge_without_a_token_refuses_before_any_request(self):
        isolated=IsolatedData()
        folder=isolated.start()
        try:
            bridge=mcp_cli_bridge.Bridge(os.path.join(folder,"missing.json"))
            errors=[]
            bridge.error=lambda message_id,message,code=-32000:errors.append(message)
            with mock.patch.object(mcp_cli_bridge.urllib.request,"urlopen",side_effect=AssertionError("no request may be sent")):
                self.assertFalse(bridge.forward({"jsonrpc":"2.0","id":1,"method":"ping"}))
            self.assertIn("not connected",errors[0])
        finally:
            isolated.stop()
    def test_registration_uses_the_bundled_stdio_bridge_and_no_third_party_bridge(self):
        with mock.patch.object(ext_connections_service,"bridge_python",return_value="python-test"):
            for tool in ext_connections_service.TOOLS:
                argv=ext_connections_service.add_argv(tool,"cli-test")
                self.assertIn(ext_connections_service.bridge_script(),argv)
                self.assertFalse([part for part in argv if any(name in part for name in UNPINNED_BRIDGES)])
                self.assertNotIn("--transport http",(" ".join(argv)))
    def test_no_setup_path_skill_or_document_suggests_an_unpinned_mcp_bridge(self):
        hits=[]
        targets=[os.path.join(ROOT,name) for name in ("Cores","AI Template","UI","tools","Docs","README.md","RunLOYA.py","LOYA_NG.py")]
        for target in targets:
            paths=[target] if os.path.isfile(target) else [os.path.join(directory,name) for directory,_folders,files in os.walk(target) if "vendor" not in directory and "Internal Documents" not in directory for name in files]
            for path in paths:
                if not path.endswith((".py",".md",".json",".js",".html",".txt")) or path.endswith("SECURITY-AUDIT.md") or path.endswith("SBOM.json"):continue
                try:text=open(path,encoding="utf-8",errors="replace").read().lower()
                except OSError:continue
                hits.extend((os.path.relpath(path,ROOT),name) for name in UNPINNED_BRIDGES if name in text)
        self.assertEqual([],hits)
class SdkInstallTest(unittest.TestCase):
    def test_sa_216_the_agent_sdk_install_is_pinned_and_constrained_to_loya_pins(self):
        text=ext_agents_service.install_constraints_text()
        with open(os.path.join(ROOT,"Requirements.json"),encoding="utf-8") as handle:requirements=json.load(handle)
        for package in requirements["pip"]["packages"]:self.assertIn(package["name"]+package["version"]+"\n",text)
        self.assertIn("mcp==2.2.0\n",text)
        argv=ext_agents_service.install_runtime_argv("constraints-test.txt")
        self.assertEqual(["-m","pip","install"],argv[1:4])
        self.assertEqual("constraints-test.txt",argv[argv.index("--constraint")+1])
        self.assertEqual(ext_agents_service.CLAUDE_SDK_PACKAGE+"=="+ext_agents_service.CLAUDE_SDK_VERSION,argv[-1])
        self.assertEqual("==0.2.182","=="+ext_agents_service.CLAUDE_SDK_VERSION)
        self.assertIn({"name":"claude-agent-sdk","version":"==0.2.182"},requirements["optional"]["claude_agent"]["packages"])
    def test_sa_216_the_install_runs_with_the_constraints_file_and_removes_it(self):
        isolated=IsolatedData()
        isolated.start()
        seen={}
        def fake_run(argv,**keywords):
            path=argv[argv.index("--constraint")+1]
            with open(path,encoding="utf-8") as handle:seen["constraints"]=handle.read()
            seen["path"]=path
            seen["env"]=keywords.get("env") or {}
            seen["shell"]=keywords.get("shell",False)
            return subprocess.CompletedProcess(argv,1,"","fake-test failure")
        try:
            with mock.patch.object(ext_agents_service,"consent_state",return_value={"granted":True}),mock.patch.object(ext_agents_service.subprocess,"run",fake_run),mock.patch.object(ext_agents_service,"sdk_version",return_value=None):
                ext_agents_service.install_runtime("claude")
                deadline=time.time()+20
                while ext_agents_service.install_status()["state"]=="running" and time.time()<deadline:time.sleep(0.05)
            self.assertEqual("failed",ext_agents_service.install_status()["state"])
            self.assertIn("mcp==2.2.0",seen["constraints"])
            self.assertFalse(os.path.exists(seen["path"]))
            self.assertFalse(seen["shell"])
            self.assertFalse([name for name in seen["env"] if name.startswith(("PIP_","PYTHON"))])
        finally:
            ext_agents_service._install.update(state="idle",message="",provider=None)
            isolated.stop()
if __name__=="__main__":
    unittest.main()
