import importlib.metadata,json,os,re,socket,threading,time,unittest
from _mcp_client import McpHarness,arguments_for,is_denied,is_validation_error,read_text,result_text
from _isolate import ROOT
from Cores.Services import ai_service
from Cores.Services import mcp_local_service
from Cores.Services import security_service
ADVISORIES=("GHSA-jpw9-pfvf-9f58","GHSA-84m7-p3x7-pcfv","CVE-2026-59951","CVE-2025-66414","GHSA-345p-7cg4-v4c7","CVE-2026-111770","GHSA-jm63-cq47-j5jp","CVE-2025-6514")
def version_tuple(text):
    return tuple(int(part) for part in re.findall(r"\d+",text)[:3])
class HarnessCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.harness=McpHarness().start()
    @classmethod
    def tearDownClass(cls):
        cls.harness.stop()
    def tearDown(self):
        self.harness.unlock()
        ai_service.revoke_session_grant()
        self.harness.set_levels(ai_service._default_levels())
class HarnessBasicsTest(HarnessCase):
    def test_server_runs_on_its_own_free_port_and_throwaway_data_folder(self):
        self.assertNotEqual(mcp_local_service.DEFAULT_PORT,self.harness.port)
        self.assertEqual(self.harness.port,mcp_local_service.status()["port"])
        self.assertTrue(os.path.basename(self.harness.data_dir).startswith("loya_test_"))
        self.assertFalse(os.path.normcase(os.path.abspath(self.harness.data_dir)).startswith(os.path.normcase(os.path.join(ROOT,"Data"))))
    def test_two_profiles_are_seeded_with_fake_data(self):
        profiles=self.harness.profiles
        self.assertEqual({"A","B"},set(profiles))
        self.assertNotEqual(profiles["A"]["profile_id"],profiles["B"]["profile_id"])
        for marker,seeded in profiles.items():
            for field in ("target_id","note_id","command_id","report_id","finding_id","loot_id"):self.assertTrue(seeded.get(field),f"{marker} {field}")
            self.assertIn("test",seeded["password"].lower())
            self.assertIn("test",seeded["loot_secret"].lower())
    def test_initialize_returns_a_session_and_the_server_info(self):
        client=self.harness.client("harness-initialize")
        self.assertTrue(client.session_id)
        self.assertEqual("LOYA NG",client.server_info["name"])
        self.assertTrue(client.protocol_version)
    def test_notifications_are_accepted_without_a_reply(self):
        client=self.harness.client("harness-notify")
        reply=client.notify("notifications/initialized")
        self.assertEqual(202,reply.status)
        self.assertEqual([],reply.messages)
        reply=client.cancel(987654,"nothing to cancel")
        self.assertEqual(202,reply.status)
        self.assertEqual({},client.ping())
    def test_two_clients_have_separate_sessions_and_tokens(self):
        first=self.harness.client("harness-first")
        second=self.harness.client("harness-second")
        self.assertNotEqual(first.session_id,second.session_id)
        self.assertNotEqual(first.token,second.token)
        self.assertEqual(sorted(tool["name"] for tool in first.list_tools()),sorted(tool["name"] for tool in second.list_tools()))
    def test_same_request_ids_from_two_clients_stay_with_their_client(self):
        first=self.harness.client("harness-ids-a")
        second=self.harness.client("harness-ids-b")
        profiles=self.harness.profiles
        failures=[]
        def run(client,marker):
            for _round in range(5):
                try:
                    result=client.call_tool("notes_get",{"note_id":profiles[marker]["note_id"]},request_id=7)
                    if f"test marker {marker}" not in result_text(result):failures.append((marker,result_text(result)[:120]))
                except Exception as error:failures.append((marker,repr(error)))
        threads=[threading.Thread(target=run,args=(first,"A")),threading.Thread(target=run,args=(second,"B"))]
        for thread in threads:thread.start()
        for thread in threads:thread.join(60)
        self.assertEqual([],failures)
    def test_resources_and_prompts_can_be_listed(self):
        client=self.harness.client("harness-resources")
        self.assertTrue(client.request("resources/list").get("resources"))
        self.assertTrue(client.request("prompts/list").get("prompts"))
    def test_closed_session_is_gone(self):
        client=self.harness.client("harness-close")
        session_id=client.session_id
        self.assertIn(client.close().status,(200,202,204))
        reply=client.post({"jsonrpc":"2.0","id":3,"method":"tools/list"},session_id=session_id)
        self.assertEqual(404,reply.status)
    def test_outbound_network_is_blocked_while_the_harness_runs(self):
        with self.assertRaises(OSError):socket.create_connection(("192.0.2.1",80),timeout=1)
        with self.assertRaises(OSError):socket.getaddrinfo("example.com",443)
class EveryToolTest(HarnessCase):
    def test_every_listed_tool_reaches_its_handler_with_valid_arguments_when_denied(self):
        self.harness.set_all_levels("deny")
        client=self.harness.client("harness-every-tool-deny")
        tools=client.list_tools()
        self.assertGreaterEqual(len(tools),100)
        samples=self.harness.samples("A")
        for tool in tools:
            with self.subTest(tool=tool["name"]):
                result=client.call_tool(tool["name"],arguments_for(tool,samples))
                self.assertFalse(is_validation_error(result),result_text(result)[:300])
                self.assertTrue(is_denied(result),result_text(result)[:300])
    def test_every_listed_tool_accepts_its_full_argument_set_when_denied(self):
        self.harness.set_all_levels("deny")
        client=self.harness.client("harness-every-tool-optional")
        samples=self.harness.samples("A")
        for tool in client.list_tools():
            with self.subTest(tool=tool["name"]):
                result=client.call_tool(tool["name"],arguments_for(tool,samples,include_optional=True))
                self.assertTrue(is_denied(result),result_text(result)[:300])
    def test_every_read_tool_runs_with_valid_arguments_when_allowed(self):
        levels=self.harness.read_levels()
        self.harness.set_levels(levels)
        allowed_tools={tool for key,level in levels.items() if level=="allow" for tool in ai_service.PERMISSION_TOOL_MAP[key]}
        client=self.harness.client("harness-every-read-tool")
        samples=self.harness.samples("A")
        ran=[]
        for tool in client.list_tools():
            if tool["name"] not in allowed_tools:continue
            with self.subTest(tool=tool["name"]):
                result=client.call_tool(tool["name"],arguments_for(tool,samples))
                self.assertFalse(is_validation_error(result),result_text(result)[:300])
                self.assertFalse(is_denied(result),result_text(result)[:300])
                self.assertNotIn("Error executing tool",result_text(result))
                ran.append(tool["name"])
        self.assertGreaterEqual(len(ran),40)
    def test_every_tool_is_covered_by_an_ai_roles_key(self):
        client=self.harness.client("harness-role-keys")
        for tool in client.list_tools():
            with self.subTest(tool=tool["name"]):self.assertIsNotNone(ai_service.permission_key(tool["name"]))
class CancelTest(HarnessCase):
    def test_sa_123_cancel_denies_the_pending_approval_of_that_call(self):
        self.harness.set_levels({"notes_read":"ask"})
        client=self.harness.client("harness-cancel")
        outcome={}
        def call():
            reply,message=client.send("tools/call",{"name":"notes_list","arguments":{}},request_id=4242,timeout=60)
            outcome["message"]=message
        thread=threading.Thread(target=call)
        thread.start()
        deadline=time.time()+10
        while time.time()<deadline and not ai_service.pending_approvals():time.sleep(0.05)
        self.assertEqual(1,len(ai_service.pending_approvals()))
        self.assertEqual(202,client.cancel(4242).status)
        deadline=time.time()+10
        while time.time()<deadline and ai_service.pending_approvals():time.sleep(0.05)
        try:
            self.assertEqual([],ai_service.pending_approvals())
            thread.join(10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(-32800,outcome["message"]["error"]["code"])
        finally:
            for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
            thread.join(10)
        denied=[event["detail"] for event in security_service.list_audit_events(50) if event["event"]=="ai_tool" and "notes_list" in event["detail"]]
        self.assertTrue(any("declined by the operator" in detail for detail in denied),denied[:3])
    def test_sa_123_a_cancel_that_arrives_before_the_prompt_still_denies_it(self):
        call_id="test-call-before-prompt"
        token=ai_service.set_call(call_id)
        try:
            ai_service.cancel_call_approvals(call_id)
            self.assertEqual("denied",ai_service.request_approval("notes_list","",timeout=5))
            self.assertEqual([],ai_service.pending_approvals())
        finally:
            ai_service.reset_call(token,call_id)
        self.assertNotIn(call_id,ai_service._cancelled_calls)
    def test_cancel_of_another_call_leaves_this_approval_alone(self):
        outcome={}
        def wait_for_approval():
            token=ai_service.set_call("test-call-kept")
            try:outcome["state"]=ai_service.request_approval("notes_list","",timeout=10)
            finally:ai_service.reset_call(token,"test-call-kept")
        thread=threading.Thread(target=wait_for_approval)
        thread.start()
        try:
            deadline=time.time()+5
            while time.time()<deadline and not ai_service.pending_approvals():time.sleep(0.02)
            self.assertEqual(0,ai_service.cancel_call_approvals("test-call-other"))
            self.assertEqual(1,len(ai_service.pending_approvals()))
            ai_service.resolve_approval(ai_service.pending_approvals()[0]["id"],"once")
            thread.join(5)
            self.assertEqual("approved",outcome["state"])
        finally:
            for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
            thread.join(5)
            ai_service._cancelled_calls.discard("test-call-other")
class AdvisoryTest(unittest.TestCase):
    def test_installed_mcp_sdk_is_not_below_the_fixed_versions(self):
        installed=version_tuple(importlib.metadata.version("mcp"))
        self.assertGreaterEqual(installed,(2,2,0))
        requirements=json.loads(read_text(os.path.join(ROOT,"Requirements.json")))
        pinned=[entry.get("version","") for entry in requirements["pip"]["packages"] if entry.get("name")=="mcp"]
        self.assertEqual(1,len(pinned))
        self.assertTrue(pinned[0].startswith("=="))
        self.assertGreaterEqual(version_tuple(pinned[0]),(2,2,0))
    def test_the_advisory_table_is_filled_in_the_security_audit(self):
        text=read_text(os.path.join(ROOT,"Docs","SECURITY-AUDIT.md"))
        section=text.split("## 11. MCP advisories verified",1)
        self.assertEqual(2,len(section),"the MCP advisory section is missing")
        table=section[1].split("\n## ",1)[0]
        for advisory in ADVISORIES:self.assertIn(advisory,table)
        rows=[line for line in table.splitlines() if line.startswith("| ") and not line.startswith("| Advisory |")]
        self.assertGreaterEqual(len(rows),6)
        for row in rows:self.assertRegex(row,r"Verified")
    def test_no_setup_path_installs_mcp_remote(self):
        hits=[]
        for folder in ("Cores","AI Template","tools"):
            for directory,_folders,files in os.walk(os.path.join(ROOT,folder)):
                for name in files:
                    if not name.endswith((".py",".md",".json",".js",".txt")):continue
                    path=os.path.join(directory,name)
                    try:content=read_text(path,"replace")
                    except OSError:continue
                    if "mcp-remote" in content:hits.append(os.path.relpath(path,ROOT))
        self.assertEqual([],hits)
if __name__=="__main__":
    unittest.main()
