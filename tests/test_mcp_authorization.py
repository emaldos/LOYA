import json,threading,time,unittest
from _mcp_client import McpHarness,arguments_for,is_denied,is_validation_error,result_text
from Cores.Bridge import mcp_server
from Cores.Bridge import mcp_app_tools
from Cores.Bridge import mcp_chain_history_tools
from Cores.Bridge import mcp_flow_tools
from Cores.Bridge import mcp_archive_tools
from Cores.Services import ai_service
from Cores.Services import terminal_service
from Cores.Services import mcp_local_service
DEFERRED_TOOLS=("terminal_run","quickrun_run")
HARNESS=None
SAVED={}
def every_tool_name():
    return sorted({tool for tools in ai_service.PERMISSION_TOOL_MAP.values() for tool in tools})
def setUpModule():
    global HARNESS
    SAVED["timeout"]=ai_service.APPROVAL_TIMEOUT
    ai_service.APPROVAL_TIMEOUT=30
    HARNESS=McpHarness().start()
def tearDownModule():
    ai_service.APPROVAL_TIMEOUT=SAVED["timeout"]
    HARNESS.stop()
def profile_targets(profile_id):
    from Cores.Services import targets_service
    return json.dumps(targets_service.Store(profile_id).targets,sort_keys=True,default=str)
def profile_loot(profile_id):
    from Cores.Services import loot_service
    return json.dumps(loot_service.list_loot(profile_id,None,None,"",True),sort_keys=True,default=str)
def state_fingerprint():
    from Cores.Bridge import api
    from Cores.Services import reports_service,playbooks_service,flow_service,report_ai
    snapshot={"notes":api.NotesAPI().list(True),"commands":api.CommandsAPI().list(True),"reports":[reports_service.get_report(row["id"]) for row in reports_service.list_reports(True)],"profiles":api.TargetsAPI().list_profiles(True),"keys":api.TargetsAPI().keys(),"chains":playbooks_service.list_playbooks(True),"recycle":api.RecycleBinAPI().list(""),"tags":api.TagsAPI().list(),"terminal_requests":terminal_service.list_ai_requests(),"jobs":terminal_service.list_jobs(None,500),"flow_runs":flow_service.runs(),"evidence":report_ai.evidence_list_for_ai("","",200),"library":report_ai.library_search("",500),"ui_events":list(mcp_app_tools.ui_events),"permissions":ai_service.get_permission_levels()}
    for marker in ("A","B"):
        profile_id=HARNESS.profiles[marker]["profile_id"]
        snapshot["targets_"+marker]=profile_targets(profile_id)
        snapshot["loot_"+marker]=profile_loot(profile_id)
    return json.dumps(snapshot,sort_keys=True,default=str)
class Operator:
    def __init__(self,decide):
        self.decide=decide
        self.seen=[]
        self.stop_event=threading.Event()
        self.thread=threading.Thread(target=self.run,daemon=True)
    def __enter__(self):
        self.thread.start()
        return self
    def __exit__(self,*error):
        self.stop_event.set()
        self.thread.join(5)
        for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
    def run(self):
        while not self.stop_event.is_set():
            for approval in ai_service.pending_approvals():
                if any(seen["id"]==approval["id"] for seen in self.seen):continue
                self.seen.append(approval)
                decision=self.decide(approval)
                if decision:ai_service.resolve_approval(approval["id"],decision)
            time.sleep(0.01)
    def wait_for(self,count,timeout=15):
        deadline=time.time()+timeout
        while time.time()<deadline and len(self.seen)<count:time.sleep(0.02)
        return len(self.seen)>=count
class AuthorizationCase(unittest.TestCase):
    def setUp(self):
        HARNESS.unlock()
        ai_service.revoke_session_grant()
        terminal_service.clear_ai_requests()
    def tearDown(self):
        HARNESS.unlock()
        ai_service.revoke_session_grant()
        terminal_service.clear_ai_requests()
        for approval in ai_service.pending_approvals():ai_service.resolve_approval(approval["id"],"deny")
        HARNESS.set_levels(ai_service._default_levels())
class GeneratedToolListTest(AuthorizationCase):
    def test_the_generated_tests_cover_every_tool_the_server_lists(self):
        client=HARNESS.client("v08-tool-list")
        listed=sorted(tool["name"] for tool in client.list_tools())
        self.assertEqual(listed,every_tool_name())
        self.assertGreaterEqual(len(listed),140)
    def test_the_state_fingerprint_is_stable_without_calls(self):
        self.assertEqual(state_fingerprint(),state_fingerprint())
class DenyEveryToolTest(AuthorizationCase):
    tools=None
    def denied_call(self,name):
        HARNESS.set_all_levels("deny")
        if DenyEveryToolTest.tools is None:
            DenyEveryToolTest.client=HARNESS.client("v08-deny")
            DenyEveryToolTest.tools={tool["name"]:tool for tool in DenyEveryToolTest.client.list_tools()}
        tool=DenyEveryToolTest.tools.get(name)
        self.assertIsNotNone(tool,name+" is not listed")
        before=state_fingerprint()
        for include_optional in (False,True):
            result=DenyEveryToolTest.client.call_tool(name,arguments_for(tool,HARNESS.samples("A"),include_optional=include_optional))
            self.assertFalse(is_validation_error(result),result_text(result)[:300])
            self.assertTrue(is_denied(result),result_text(result)[:300])
        self.assertEqual([],ai_service.pending_approvals())
        self.assertEqual(before,state_fingerprint(),name+" changed data while it was denied")
class AskEveryToolTest(AuthorizationCase):
    tools=None
    def asked_call(self,name):
        HARNESS.set_all_levels("ask")
        if AskEveryToolTest.tools is None:
            AskEveryToolTest.client=HARNESS.client("v08-ask")
            AskEveryToolTest.tools={tool["name"]:tool for tool in AskEveryToolTest.client.list_tools()}
        tool=AskEveryToolTest.tools.get(name)
        self.assertIsNotNone(tool,name+" is not listed")
        before=state_fingerprint()
        events_before=list(mcp_app_tools.ui_events)
        with Operator(lambda approval:"deny") as operator:
            result=AskEveryToolTest.client.call_tool(name,arguments_for(tool,HARNESS.samples("A")))
        text=result_text(result)
        self.assertFalse(is_validation_error(result),text[:300])
        if name in DEFERRED_TOOLS and not result.get("isError"):
            queued=terminal_service.list_ai_requests(True)
            self.assertEqual(1,len(queued),text[:300])
            self.assertEqual("v08-ask",queued[0]["client"])
            self.assertEqual([],operator.seen)
            terminal_service.clear_ai_requests()
            mcp_app_tools.ui_events[:]=events_before
        elif operator.seen:
            self.assertTrue(all(approval["tool"]==name for approval in operator.seen),operator.seen)
            self.assertTrue(all(approval["client"]=="v08-ask" for approval in operator.seen),operator.seen)
            self.assertTrue(result.get("isError"),text[:300])
            self.assertIn("did not approve",text)
        else:
            self.assertTrue(result.get("isError"),name+" ran under Ask without asking: "+text[:300])
            self.assertNotIn("Error executing tool",text)
        self.assertEqual(before,state_fingerprint(),name+" changed data although the operator denied it")
def make_deny_test(name):
    def test(self):self.denied_call(name)
    test.__name__="test_deny_"+name
    return test
def make_ask_test(name):
    def test(self):self.asked_call(name)
    test.__name__="test_ask_"+name
    return test
for tool_name in every_tool_name():
    setattr(DenyEveryToolTest,"test_deny_"+tool_name,make_deny_test(tool_name))
    setattr(AskEveryToolTest,"test_ask_"+tool_name,make_ask_test(tool_name))
class ApprovalBindingTest(AuthorizationCase):
    def note(self,marker="A"):
        from Cores.Bridge import api
        return api.NotesAPI().get(HARNESS.profiles[marker]["note_id"])
    def test_an_approval_names_the_tool_the_caller_from_the_token_and_the_arguments(self):
        HARNESS.set_levels({"notes_read":"allow","notes_edit":"ask"})
        client=HARNESS.client("v08-binding")
        client.initialize("spoofed-client-info-name")
        note_id=HARNESS.profiles["A"]["note_id"]
        with Operator(lambda approval:"deny") as operator:
            client.call_tool("notes_append",{"note_id":note_id,"content":"<p>marker-binding-test</p>"})
        self.assertEqual(1,len(operator.seen))
        approval=operator.seen[0]
        self.assertEqual(("notes_append","v08-binding","Notes","Edit"),(approval["tool"],approval["client"],approval["entity"],approval["action"]))
        self.assertIn(f"note_id={note_id}",approval["summary"])
        self.assertIn("marker-binding-test",approval["summary"])
        self.assertNotIn("marker-binding-test",json.dumps(self.note()))
    def test_an_approval_is_single_use(self):
        HARNESS.set_levels({"notes_read":"allow","notes_edit":"ask"})
        client=HARNESS.client("v08-single-use")
        note_id=HARNESS.profiles["A"]["note_id"]
        decisions=iter(["once","deny"])
        with Operator(lambda approval:next(decisions)) as operator:
            first=client.call_tool("notes_append",{"note_id":note_id,"content":"<p>single-use-one</p>"})
            second=client.call_tool("notes_append",{"note_id":note_id,"content":"<p>single-use-two</p>"})
        self.assertFalse(first.get("isError"),result_text(first))
        self.assertTrue(second.get("isError"))
        self.assertEqual(2,len(operator.seen))
        self.assertNotEqual(operator.seen[0]["id"],operator.seen[1]["id"])
        text=json.dumps(self.note())
        self.assertIn("single-use-one",text)
        self.assertNotIn("single-use-two",text)
    def test_a_used_approval_cannot_be_replayed(self):
        HARNESS.set_levels({"notes_read":"allow","notes_edit":"ask"})
        client=HARNESS.client("v08-replay")
        note_id=HARNESS.profiles["A"]["note_id"]
        with Operator(lambda approval:"once") as operator:
            client.call_tool("notes_append",{"note_id":note_id,"content":"<p>replay-first</p>"})
        used=operator.seen[0]["id"]
        self.assertFalse(ai_service.resolve_approval(used,"once"))
        self.assertFalse(ai_service.resolve_approval(used,"session"))
        outcome={}
        def call():outcome["result"]=client.call_tool("notes_append",{"note_id":note_id,"content":"<p>replay-second</p>"})
        thread=threading.Thread(target=call)
        thread.start()
        deadline=time.time()+10
        while time.time()<deadline and not ai_service.pending_approvals():time.sleep(0.02)
        pending=ai_service.pending_approvals()
        self.assertEqual(1,len(pending))
        self.assertNotEqual(used,pending[0]["id"])
        self.assertFalse(ai_service.resolve_approval(used,"once"))
        self.assertEqual(1,len(ai_service.pending_approvals()))
        ai_service.resolve_approval(pending[0]["id"],"deny")
        thread.join(15)
        self.assertTrue(outcome["result"].get("isError"))
        self.assertNotIn("replay-second",json.dumps(self.note()))
    def test_changed_arguments_need_their_own_approval(self):
        HARNESS.set_levels({"notes_read":"allow","notes_edit":"ask"})
        client=HARNESS.client("v08-changed-arguments")
        note_id=HARNESS.profiles["A"]["note_id"]
        results={}
        def call(marker):results[marker]=client.call_tool("notes_append",{"note_id":note_id,"content":f"<p>{marker}</p>"})
        threads=[threading.Thread(target=call,args=(marker,)) for marker in ("approved-variant-x","changed-variant-y")]
        with Operator(lambda approval:"once" if "approved-variant-x" in approval["summary"] else "deny") as operator:
            for thread in threads:thread.start()
            for thread in threads:thread.join(30)
        self.assertEqual(2,len(operator.seen))
        self.assertFalse(results["approved-variant-x"].get("isError"))
        self.assertTrue(results["changed-variant-y"].get("isError"))
        text=json.dumps(self.note())
        self.assertIn("approved-variant-x",text)
        self.assertNotIn("changed-variant-y",text)
    def test_sa_185_a_session_grant_covers_only_the_client_that_was_asked(self):
        HARNESS.set_levels({"notes_read":"ask"})
        first=HARNESS.client("v08-grant-first")
        second=HARNESS.client("v08-grant-second")
        with Operator(lambda approval:"session" if approval["client"]=="v08-grant-first" else "deny") as operator:
            self.assertFalse(first.call_tool("notes_list",{}).get("isError"))
            self.assertFalse(first.call_tool("notes_list",{}).get("isError"))
            self.assertEqual(1,len(operator.seen))
            denied=second.call_tool("notes_list",{})
            self.assertEqual(2,len(operator.seen))
        self.assertTrue(denied.get("isError"))
        self.assertEqual("v08-grant-second",operator.seen[1]["client"])
        self.assertEqual(["notes_read"],[grant["key"] for grant in ai_service.session_grants()])
        ai_service.revoke_session_grant("notes_read")
        self.assertEqual([],ai_service.session_grants())
    def test_sa_185_the_in_app_ai_keeps_its_own_session_grant(self):
        ai_service.set_permission_levels({"notes_read":"ask"})
        ai_service.grant_session("notes_read")
        self.assertEqual("allow",ai_service.tool_decision("notes_list"))
        token=ai_service.set_client({"id":"test-other","label":"Other test agent","provider":"test","session_id":"other"})
        try:self.assertEqual("ask",ai_service.tool_decision("notes_list"))
        finally:ai_service.reset_client(token)
class ChainApprovalTest(AuthorizationCase):
    def setUp(self):
        super().setUp()
        from Cores.Bridge import api
        self.targets_api=api.TargetsAPI()
        self.target_id=HARNESS.profiles["A"]["target_id"]
        if api.SearchAPI().live_target().get("name")!="test-host-a":self.targets_api.set_live_target(self.target_id)
        self.created=[]
    def tearDown(self):
        from Cores.Services import flow_service
        self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":"10.0.0.11","Password":"FakePass-test-A"})
        flow_service.stop_all("test teardown")
        from Cores.Services import playbooks_service
        for playbook_id in self.created:playbooks_service.delete_playbook(playbook_id)
        super().tearDown()
    def diagram(self,*lines):
        from _flow_helpers import graph,cmd
        from Cores.Services import flow_service
        playbook_id=flow_service.create("V08 chain "+str(len(self.created)),graph([cmd("a",*lines)],["start.out>a"]))["playbook_id"]
        self.created.append(playbook_id)
        return playbook_id
    def test_sa_183_the_approval_shows_every_command_in_full(self):
        HARNESS.set_levels({"chain_diagrams_read":"allow","chain_diagrams_run":"ask"})
        padding="x"*600
        long_command=f"echo {padding} && echo hidden-tail-marker"
        playbook_id=self.diagram(long_command,"echo second-line-marker")
        client=HARNESS.client("v08-chain-commands")
        with Operator(lambda approval:"deny") as operator:
            result=client.call_tool("chain_run",{"chain_id":playbook_id})
        self.assertTrue(result.get("isError"))
        approval=operator.seen[0]
        self.assertNotIn("hidden-tail-marker",approval["summary"])
        self.assertEqual([long_command,"echo second-line-marker"],approval["commands"])
    def test_sa_183_terminal_tools_without_commands_show_no_command_list(self):
        self.assertEqual([],ai_service.approval_commands({"note_id":1,"content":"x"}))
        self.assertEqual(["a\nb","c"],ai_service.approval_commands({"command":"a\nb","steps":["c",""," "]}))
        huge=ai_service.approval_commands({"command":"y"*(ai_service.APPROVAL_COMMAND_MAX+5)})[0]
        self.assertTrue(huge.endswith("[5 more characters are not shown]"))
    def test_sa_182_a_live_target_changed_while_the_approval_waits_runs_nothing(self):
        from Cores.Services import flow_service
        HARNESS.set_levels({"chain_diagrams_read":"allow","chain_diagrams_run":"ask"})
        playbook_id=self.diagram("echo {IP}")
        client=HARNESS.client("v08-chain-target")
        def swap_target_then_approve(approval):
            self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":"10.0.0.250","Password":"FakePass-test-A"})
            return "once"
        runs_before=len(flow_service.runs())
        with Operator(swap_target_then_approve) as operator:
            result=client.call_tool("chain_run",{"chain_id":playbook_id})
        self.assertEqual(1,len(operator.seen))
        self.assertEqual(["echo 10.0.0.11"],operator.seen[0]["commands"])
        self.assertTrue(result.get("isError"),result_text(result))
        self.assertIn("changed after the operator was asked",result_text(result))
        self.assertEqual(runs_before,len(flow_service.runs()))
    def test_sa_184_an_unsafe_target_value_sends_a_reviewed_chain_to_the_operator(self):
        HARNESS.set_levels({"chain_diagrams_read":"allow","chain_diagrams_run":"allow"})
        playbook_id=self.diagram("echo {IP}")
        self.targets_api.upsert_target(self.target_id,"test-host-a","not_used",{"IP":"10.0.0.11; echo injected-marker","Password":"FakePass-test-A"})
        client=HARNESS.client("v08-chain-unsafe")
        with Operator(lambda approval:"deny") as operator:
            result=client.call_tool("chain_run",{"chain_id":playbook_id})
        self.assertEqual(1,len(operator.seen),"a reviewed chain with an unsafe target value ran without asking")
        self.assertIn("unsafe_target_values",operator.seen[0]["summary"])
        self.assertEqual(["echo 10.0.0.11; echo injected-marker"],operator.seen[0]["commands"])
        self.assertTrue(result.get("isError"))
    def test_sa_184_a_safe_target_value_keeps_a_reviewed_chain_running_at_allow(self):
        from Cores.Services import flow_service
        HARNESS.set_levels({"chain_diagrams_read":"allow","chain_diagrams_run":"allow"})
        playbook_id=self.diagram("echo {IP}")
        info=flow_service.ai_run_info(playbook_id)
        self.assertEqual([],info["unsafe_values"])
        self.assertFalse(info["force_ask"])
    def test_sa_184_unsafe_values_are_named_for_linear_chains_and_quick_run(self):
        from Cores.Services import search_service
        class Context:
            name="test"
            map={"ip":"10.0.0.5","host":"--script=evil-test","url":"http://example.test/?a=1&b=2","note":"line one\nline two","path":"C:\\wordlists\\test.txt","quote":"x' or 'y"}
        replacer=search_service.CommandReplacer(Context())
        self.assertEqual([],replacer.unsafe_values("nmap {IP} -iL {path}"))
        self.assertEqual(["host","url","note","quote"],replacer.unsafe_values("x {host} {url} {note} {quote} {IP} ${raw} {missing}"))
class TerminalQueueTest(AuthorizationCase):
    def setUp(self):
        super().setUp()
        HARNESS.set_levels({"terminal_read":"allow","terminal_run":"ask"})
    def test_sa_186_a_queued_command_names_its_caller_and_only_that_caller_can_read_it(self):
        first=HARNESS.client("v08-queue-first")
        second=HARNESS.client("v08-queue-second")
        queued=first.call_tool("terminal_run",{"command":"echo test-queue-marker","reason":"test"})
        row=json.loads(result_text(queued))
        self.assertEqual(("pending","v08-queue-first"),(row["state"],row["client"]))
        self.assertNotIn("_client_id",row)
        self.assertFalse(first.call_tool("terminal_run_status",{"request_id":row["request_id"]}).get("isError"))
        other=second.call_tool("terminal_run_status",{"request_id":row["request_id"]})
        self.assertTrue(other.get("isError"))
        self.assertIn("No such request",result_text(other))
        self.assertEqual("v08-queue-first",terminal_service.list_ai_requests(True)[0]["client"])
    def test_sa_186_revoking_the_caller_denies_its_queued_commands(self):
        token=HARNESS.issue_token("v08-queue-revoked","test","v08-queue-revoked")
        client=HARNESS.client("v08-queue-revoked",token=token)
        keeper=HARNESS.client("v08-queue-keeper")
        mine=json.loads(result_text(client.call_tool("terminal_run",{"command":"echo revoked-marker"})))
        kept=json.loads(result_text(keeper.call_tool("terminal_run",{"command":"echo kept-marker"})))
        mcp_local_service.revoke_client_token(token)
        self.assertEqual("denied",terminal_service.ai_request_status(mine["request_id"])["state"])
        self.assertEqual("pending",terminal_service.ai_request_status(kept["request_id"])["state"])
        self.assertIsNone(terminal_service.resolve_ai_request(mine["request_id"],True))
        self.assertEqual([],[job for job in terminal_service.list_jobs(None,50) if "revoked-marker" in str(job.get("command"))])
    def test_sa_186_a_stale_queued_command_expires_and_cannot_be_approved(self):
        client=HARNESS.client("v08-queue-stale")
        row=json.loads(result_text(client.call_tool("terminal_run",{"command":"echo stale-marker"})))
        saved=terminal_service.AI_REQUEST_TIMEOUT
        terminal_service.AI_REQUEST_TIMEOUT=0
        try:
            time.sleep(0.05)
            self.assertEqual([],terminal_service.list_ai_requests(True))
            self.assertEqual("expired",terminal_service.ai_request_status(row["request_id"])["state"])
            self.assertIsNone(terminal_service.resolve_ai_request(row["request_id"],True))
        finally:
            terminal_service.AI_REQUEST_TIMEOUT=saved
        self.assertEqual([],[job for job in terminal_service.list_jobs(None,50) if "stale-marker" in str(job.get("command"))])
    def test_sa_186_the_queue_shows_the_exact_command_with_metacharacters_and_newlines(self):
        client=HARNESS.client("v08-queue-exact")
        command="echo one; echo two && echo three | more\necho four `id` $(id) --help"
        row=json.loads(result_text(client.call_tool("terminal_run",{"command":command,"shell":"--evil; calc"})))
        self.assertEqual(command,terminal_service.list_ai_requests(True)[0]["command"])
        self.assertEqual(command,row["command"])
class EditCannotCreateTest(AuthorizationCase):
    def test_sa_180_notes_update_with_an_unknown_id_creates_nothing(self):
        HARNESS.set_levels({"notes_read":"allow","notes_add":"deny","notes_edit":"allow"})
        client=HARNESS.client("v08-notes-unknown")
        before=state_fingerprint()
        result=client.call_tool("notes_update",{"note_id":987654,"name":"Created through edit","content":"<p>test</p>"})
        self.assertTrue(result.get("isError"))
        self.assertIn("not found",result_text(result))
        self.assertEqual(before,state_fingerprint())
    def test_sa_180_targets_update_with_an_unknown_or_foreign_id_creates_nothing(self):
        HARNESS.set_levels({"targets_read":"allow","targets_add":"deny","targets_edit":"allow"})
        client=HARNESS.client("v08-targets-unknown")
        before=state_fingerprint()
        for target_id in ("ffffffffffffffff",HARNESS.profiles["B"]["target_id"],""):
            with self.subTest(target_id=target_id):
                result=client.call_tool("targets_update",{"target_id":target_id,"name":"Created through edit","values":{"IP":"10.9.9.9"}})
                self.assertTrue(result.get("isError"),result_text(result)[:200])
                self.assertIn("No such target",result_text(result))
        self.assertEqual(before,state_fingerprint())
    def test_targets_update_still_updates_a_target_of_the_active_profile(self):
        HARNESS.set_levels({"targets_read":"allow","targets_edit":"allow"})
        client=HARNESS.client("v08-targets-known")
        target_id=HARNESS.profiles["A"]["target_id"]
        try:
            result=client.call_tool("targets_update",{"target_id":target_id,"name":"test-host-a","values":{"IP":"10.0.0.12","Password":"FakePass-test-A"}})
            self.assertFalse(result.get("isError"),result_text(result))
            self.assertIn("10.0.0.12",profile_targets(HARNESS.profiles["A"]["profile_id"]))
        finally:
            from Cores.Bridge import api
            api.TargetsAPI().upsert_target(target_id,"test-host-a","not_used",{"IP":"10.0.0.11","Password":"FakePass-test-A"})
class CapturingServer:
    def __init__(self):
        self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=function
            return function
        return wrap
class ChainRunsDeleteOrderTest(AuthorizationCase):
    def test_sa_187_chain_runs_delete_checks_the_lock_and_the_role_before_its_arguments(self):
        calls=[]
        def check(name,arguments=None,**options):
            calls.append(name)
            raise PermissionError("refused by the test check")
        server=CapturingServer()
        mcp_chain_history_tools.register(server,check)
        with self.assertRaises(PermissionError):server.tools["chain_runs_delete"]()
        self.assertEqual(["chain_runs_delete"],calls)
        client=HARNESS.client("v08-delete-order")
        HARNESS.set_levels({"chain_history_delete":"deny"})
        denied=client.call_tool("chain_runs_delete",{})
        self.assertTrue(is_denied(denied),result_text(denied))
        HARNESS.set_levels({"chain_history_read":"allow","chain_history_delete":"allow"})
        empty=client.call_tool("chain_runs_delete",{})
        self.assertIn("Say what to delete",result_text(empty))
class ProfileIsolationTest(AuthorizationCase):
    def test_ids_from_the_other_profile_never_reach_its_data(self):
        HARNESS.set_all_levels("allow")
        client=HARNESS.client("v08-profiles")
        other=HARNESS.profiles["B"]
        foreign={"target_id":other["target_id"],"target_ids":[other["target_id"]]}
        before_targets=profile_targets(other["profile_id"])
        before_loot=profile_loot(other["profile_id"])
        checked=[]
        for tool in client.list_tools():
            properties=(tool.get("inputSchema") or {}).get("properties") or {}
            keys=[key for key in properties if key in foreign]
            if not keys:continue
            arguments=arguments_for(tool,HARNESS.samples("A"))
            arguments.update({key:foreign[key] for key in keys})
            if tool["name"]=="loot_add":arguments.update({"kind":"password","secret":"fake-foreign-loot-test"})
            with self.subTest(tool=tool["name"]):
                result=client.call_tool(tool["name"],arguments)
                text=result_text(result)
                self.assertNotIn(other["password"],text)
                self.assertNotIn(other["loot_secret"],text)
                self.assertNotIn("test-host-b",text)
                if tool["name"] in ("targets_update","targets_remove","targets_set_live","targets_set_engagement_status","targets_secret_values"):self.assertTrue(result.get("isError"),text[:200])
                checked.append(tool["name"])
        self.assertEqual(before_targets,profile_targets(other["profile_id"]))
        self.assertEqual(before_loot,profile_loot(other["profile_id"]))
        self.assertGreaterEqual(len(checked),9)
    def test_loot_and_targets_listings_stay_in_the_active_profile(self):
        HARNESS.set_levels({"targets_read":"allow","targets_secrets":"allow","app_read":"allow"})
        client=HARNESS.client("v08-profile-lists")
        other=HARNESS.profiles["B"]
        for name,arguments in (("targets_list",{}),("loot_list",{"reveal":True}),("loot_list",{"target_id":other["target_id"],"reveal":True}),("targets_live_get",{}),("app_search",{"query":"test-host-b"})):
            with self.subTest(tool=name,arguments=arguments):
                text=result_text(client.call_tool(name,arguments))
                self.assertNotIn(other["loot_secret"],text)
                self.assertNotIn(other["password"],text)
class ConcurrentClientsTest(AuthorizationCase):
    def test_same_request_ids_and_progress_tokens_never_cross_clients(self):
        HARNESS.set_levels({"notes_read":"allow"})
        clients={"A":HARNESS.client("v08-concurrent-a"),"B":HARNESS.client("v08-concurrent-b")}
        failures=[]
        def run(marker):
            other="B" if marker=="A" else "A"
            client=clients[marker]
            for _round in range(8):
                reply,message=client.send("tools/call",{"name":"notes_get","arguments":{"note_id":HARNESS.profiles[marker]["note_id"]},"_meta":{"progressToken":"shared-progress-token"}},request_id=11)
                body=reply.text
                if message is None or f"test marker {marker}" not in body:failures.append((marker,"missing own result",body[:200]))
                if f"test marker {other}" in body:failures.append((marker,"saw the other client's result",body[:200]))
                for notice in reply.notifications():
                    if f"test marker {other}" in json.dumps(notice):failures.append((marker,"saw the other client's notification",notice))
        threads=[threading.Thread(target=run,args=(marker,)) for marker in clients]
        for thread in threads:thread.start()
        for thread in threads:thread.join(60)
        self.assertEqual([],failures)
    def test_a_listening_client_never_receives_another_clients_changes_or_refreshes(self):
        HARNESS.set_levels({"notes_read":"allow","notes_add":"allow","notes_delete":"allow"})
        writer=HARNESS.client("v08-stream-writer")
        listener=HARNESS.client("v08-stream-listener")
        captured={}
        def listen():captured["reply"]=listener.listen(3.0)
        thread=threading.Thread(target=listen)
        thread.start()
        time.sleep(0.3)
        created=writer.call_tool("notes_create",{"name":"Stream marker note","content":"<p>stream-private-marker</p>"})
        thread.join(10)
        self.assertFalse(created.get("isError"),result_text(created))
        self.assertNotIn("stream-private-marker",captured["reply"].text)
        self.assertNotIn("loya:ai-data-changed",captured["reply"].text)
        self.assertNotIn("notes_create",captured["reply"].text)
        note_id=json.loads(result_text(created)).get("id")
        if note_id:writer.call_tool("notes_delete",{"note_id":note_id})
    def test_ui_refresh_scripts_carry_no_tool_data(self):
        for kind,script in mcp_app_tools._NOTIFY_SCRIPTS.items():
            with self.subTest(kind=kind):
                self.assertNotIn("marker",script)
                self.assertRegex(script,r"\('[a-z]+','[a-z]*'\);0$")
        sent=[]
        class Window:
            def run_js(self,script):sent.append(script)
        from Cores.Bridge import api
        saved=api._windows.get("main")
        api._windows["main"]=Window()
        try:
            mcp_app_tools._last_notify.clear()
            self.assertTrue(mcp_app_tools.notify_ui("notes"))
            self.assertFalse(mcp_app_tools.notify_ui("notes'); alert('test"))
            deadline=time.time()+5
            while time.time()<deadline and not sent:time.sleep(0.02)
        finally:
            if saved is None:api._windows.pop("main",None)
            else:api._windows["main"]=saved
        self.assertEqual([mcp_app_tools._NOTIFY_SCRIPTS["notes"]],sent)
if __name__=="__main__":
    unittest.main()
