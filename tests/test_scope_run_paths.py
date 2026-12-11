import http.server,json,os,sys,threading,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Bridge import mcp_server
from Cores.Services import ai_chat_service as chat
from Cores.Services import ai_service as ai
from Cores.Services import flow_engine
from Cores.Services import flow_nodes
from Cores.Services import playbooks_service as playbooks
from Cores.Services import terminal_service as terminal
from Cores.Services.projects import store as projects
from Cores.Services.scope import gate,store
from Cores.Services.tools import launch,store as tools_store
def entry(value):return {"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}
ROWS=[{"id":"t-web","name":"web01","status":"live","schema":2,"kind":"host","values":{},"profile":{"fields":{"scope.included_ranges":[entry("192.0.2.0/24")]},"records":{}}}]
def call(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if not ok:raise AssertionError(f"{tool_name} failed: {result}")
    return result
def error_of(tool_name,**arguments):
    ok,result=chat._call_tool(tool_name,arguments)
    if ok:raise AssertionError(f"{tool_name} should have failed: {result}")
    return str(result)
class Operator:
    def __init__(self,decision):
        self.decision=decision;self.seen=[];self.stop=threading.Event()
        self.worker=threading.Thread(target=self.run,daemon=True)
    def __enter__(self):
        self.worker.start()
        return self
    def __exit__(self,*error):
        self.stop.set();self.worker.join(10)
        for approval in ai.pending_approvals():ai.resolve_approval(approval["id"],"deny")
    def run(self):
        while not self.stop.is_set():
            for approval in ai.pending_approvals():
                if any(seen["id"]==approval["id"] for seen in self.seen):continue
                self.seen.append(approval)
                ai.resolve_approval(approval["id"],self.decision)
            time.sleep(0.01)
class _ScopeHandler(http.server.BaseHTTPRequestHandler):
    hits=[]
    def log_message(self,*arguments):pass
    def do_GET(self):
        type(self).hits.append(self.path)
        if self.path=="/away":
            self.send_response(302);self.send_header("Location","http://out-of-scope.example.invalid/");self.send_header("Content-Length","0");self.end_headers()
            return
        self.send_response(200);self.send_header("Content-Length","2");self.end_headers();self.wfile.write(b"ok")
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        gate.reset();terminal.clear_ai_requests();ai.revoke_session_grant()
        with open(target_profiles.profile_targets_json_path(target_profiles.active_profile_id()),"w",encoding="utf-8") as handle:json.dump(ROWS,handle)
        self.project=projects.create({"name":"Acme","target_ids":["t-web"]})
        self.patches=[mock.patch.object(terminal,"_run_batch_item",lambda *arguments:None),mock.patch.object(terminal,"_run_chain",lambda *arguments,**keywords:None),mock.patch.object(terminal,"audit_command",lambda *arguments,**keywords:True)]
        for patch in self.patches:patch.start()
        self.shell=terminal.list_shells()[0]["id"]
    def tearDown(self):
        for patch in reversed(self.patches):patch.stop()
        gate.reset();terminal.clear_ai_requests();ai.revoke_session_grant()
        common_db.set_locked(False)
        self.isolated.stop()
    def ctx(self,**extra):return dict({"project_uid":self.project["uid"]},**extra)
class PythonRunPaths(Base):
    def test_start_chain_requires_an_override(self):
        items=[{"command":"nmap 203.0.113.9"}]
        with self.assertRaises(gate.ScopeCheckRequired) as caught:terminal.start_chain(self.shell,items,"stop","playbook","Recon",project_uid=self.project["uid"])
        gate.override(caught.exception.evaluation["fingerprint"],"chain","client approved")
        started=terminal.start_chain(self.shell,items,"stop","playbook","Recon",project_uid=self.project["uid"])
        self.assertEqual(self.project["uid"],started["project_uid"])
        self.assertEqual(["203.0.113.9"],store.overrides(self.project["uid"])[0]["hosts"])
    def test_start_chain_in_scope_and_without_scope(self):
        terminal.start_chain(self.shell,[{"command":"nmap 192.0.2.9"}],"stop","playbook","Recon",project_uid=self.project["uid"])
        terminal.start_chain(self.shell,[{"command":"echo one"}],"stop")
    def test_skipped_steps_are_not_checked(self):
        terminal.start_chain(self.shell,[{"command":"nmap 192.0.2.9"},{"command":"nmap 203.0.113.9","skip_reason":"stopped"}],"stop",project_uid=self.project["uid"])
    def test_start_batch_checks_each_target(self):
        with self.assertRaises(gate.ScopeCheckRequired):terminal.start_batch(self.shell,[{"command":"nmap 203.0.113.9","profile":{"target_id":"t-web","name":"web01"}}])
        terminal.start_batch(self.shell,[{"command":"nmap 192.0.2.9","profile":{"target_id":"t-web","name":"web01"}}])
    def test_block_cannot_be_passed(self):
        store.save("project",self.project["uid"],{"settings":{"enforcement":"block"}})
        with self.assertRaises(gate.ScopeCheckRequired) as caught:terminal.start_batch(self.shell,[{"command":"nmap 203.0.113.9"}],project_uid=self.project["uid"])
        self.assertEqual("blocked",caught.exception.evaluation["status"])
        with self.assertRaises(ValueError):gate.override(caught.exception.evaluation["fingerprint"],"batch","")
    def test_flow_command_node_fails_out_of_scope_unless_allowed(self):
        graph={"schema":2,"nodes":[{"id":"n1","type":"start","config":{}}],"edges":[]}
        flow_engine.prepare_scope(77,{"project_uid":self.project["uid"],"allow":False})
        run=flow_engine.FlowRun(graph,playbook_id=77,mode="run")
        with self.assertRaises(ValueError) as caught:run._scope_gate("n2",["nmap 203.0.113.9"])
        self.assertTrue(str(caught.exception).startswith("Out of scope"))
        run._scope_gate("n2",["nmap 192.0.2.9"])
        flow_engine.prepare_scope(78,{"project_uid":self.project["uid"],"allow":True})
        allowed=flow_engine.FlowRun(graph,playbook_id=78,mode="run")
        allowed._scope_gate("n2",["nmap 203.0.113.9"])
        self.assertIsNone(flow_engine.take_scope(78))
        dry=flow_engine.FlowRun(graph,playbook_id=79,mode="dry")
        self.assertEqual({},dry.scope_context)
    def http_run(self,url,allow,source="manual",follow=True):
        chain=playbooks.create_playbook("Header watch "+source+str(allow))
        graph={"schema":2,"nodes":[{"id":"n1","type":"start","config":{}},{"id":"h","type":"http","config":{"url":url,"timeout":5,"follow_redirects":follow}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"h"}]}
        flow_engine.prepare_scope(chain,{"project_uid":self.project["uid"],"allow":allow})
        run=flow_engine.start_run(graph,playbook_id=chain,name="Header watch",source=source)
        self.assertTrue(run.finished.wait(30))
        return run.status()
    def test_flow_http_node_is_scope_checked_and_a_schedule_never_overrides(self):
        sent=[]
        def request(method,url,*arguments,**keywords):
            sent.append(url)
            return {"status":200,"headers":{"Server":"lab"},"body":"ok","url":url,"elapsed_ms":1,"truncated":False}
        with mock.patch.object(flow_nodes,"http_request",request):
            refused=self.http_run("http://203.0.113.9/page",False)
            self.assertEqual("failed",refused["state"])
            self.assertIn("Out of scope",refused["nodes"]["h"]["error"])
            self.assertEqual([],sent)
            scheduled=self.http_run("http://203.0.113.9/page",True,"schedule")
            self.assertIn("Out of scope",scheduled["nodes"]["h"]["error"])
            self.assertEqual([],sent)
            allowed=self.http_run("http://203.0.113.9/page",True)
            self.assertEqual("done",allowed["state"],allowed.get("reason"))
            self.assertEqual(["http://203.0.113.9/page"],sent)
            self.assertEqual("done",self.http_run("http://192.0.2.9/page",False)["state"])
            store.save("project",self.project["uid"],{"settings":{"enforcement":"block"}})
            self.assertIn("Out of scope",self.http_run("http://203.0.113.9/page",True)["nodes"]["h"]["error"])
            self.assertEqual(2,len(sent))
    def test_flow_http_redirect_out_of_scope_is_refused(self):
        server=http.server.ThreadingHTTPServer(("127.0.0.1",0),_ScopeHandler)
        server.daemon_threads=True
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        del _ScopeHandler.hits[:]
        moved=self.http_run("http://127.0.0.1:%d/away"%server.server_address[1],False)
        self.assertEqual("failed",moved["state"])
        self.assertIn("Out of scope",moved["nodes"]["h"]["error"])
        self.assertEqual(["/away"],_ScopeHandler.hits)
    def test_launch_gui_is_checked_before_the_tool_starts(self):
        view={"id":"t_0123456789ab","name":"Burp Suite","alias":"burp","kind":"gui","target":"kali","binary":"burpsuite","arguments":"--host 203.0.113.9","needs_root":False,"working_dir":""}
        state={"platform":"linux","kali":{"available":True,"gui":True},"windows":{"available":False}}
        spawned=[]
        with mock.patch.object(tools_store,"get",return_value=view),mock.patch.object(launch,"environment",return_value=state),mock.patch.object(launch,"availability",return_value=None),mock.patch.object(launch,"binary_present",return_value=True),mock.patch.object(launch.shutil,"which",return_value="/usr/bin/burpsuite"),mock.patch.object(launch,"_spawn",side_effect=lambda argv,cwd:(spawned.append(argv),mock.Mock(pid=4321))[1]),mock.patch.object(launch,"_audit"):
            with self.assertRaises(gate.ScopeCheckRequired) as caught:launch.launch_gui(view["id"],{},None,False,{"project_uid":self.project["uid"]})
            self.assertEqual([],spawned)
            gate.override(caught.exception.evaluation["fingerprint"],"tools","")
            with mock.patch.object(launch,"_wait_exit",return_value=None):launch.launch_gui(view["id"],{},None,False,{"project_uid":self.project["uid"]})
        self.assertEqual(1,len(spawned))
class McpRunPaths(Base):
    def setUp(self):
        super().setUp()
        ai.set_permission_levels({"terminal_read":"allow","terminal_run":"allow","chains_run":"allow","chains_read":"allow","quickrun_run":"allow"})
        ai.set_terminal_approval_mode("allow")
    def test_in_scope_runs_on_auto_approval_with_the_project(self):
        result=call("terminal_run",command="nmap 192.0.2.9",project_uid=self.project["uid"])
        self.assertEqual("running",terminal.ai_request_status(result["request_id"])["state"])
        job=terminal.get_job(terminal._ai_requests[result["request_id"]]["job_key"])
        self.assertEqual(self.project["uid"],job["project_uid"])
        self.assertEqual({"uid":self.project["uid"],"name":"Acme","color":"blue"},result["project"])
    def test_out_of_scope_forces_the_ask_card_even_under_auto_approval(self):
        result=call("terminal_run",command="nmap 203.0.113.9",project_uid=self.project["uid"])
        self.assertEqual("pending",result["state"])
        self.assertEqual(["203.0.113.9"],result["scope"]["hosts"])
        self.assertNotIn("_scope",result)
        terminal.resolve_ai_request(result["request_id"],True)
        self.assertEqual("running",terminal.ai_request_status(result["request_id"])["state"])
        logged=store.overrides(self.project["uid"])
        self.assertEqual(("mcp","user"),(logged[0]["path"],logged[0]["by"]))
    def test_block_makes_the_tool_fail(self):
        store.save("project",self.project["uid"],{"settings":{"enforcement":"block"}})
        self.assertIn("Scope",error_of("terminal_run",command="nmap 203.0.113.9",project_uid=self.project["uid"]))
        self.assertEqual([],terminal.list_ai_requests())
    def test_project_uid_validation(self):
        self.assertIn("project uid",error_of("terminal_run",command="id",project_uid="acme"))
        self.assertIn("No such project",error_of("terminal_run",command="id",project_uid="pj_0000000000000000"))
        projects_conn=common_db.connect(common_db.db_path())
        try:
            projects_conn.execute("UPDATE Projects SET archived_at='2026-12-01' WHERE uid=?",(self.project["uid"],));projects_conn.commit()
        finally:projects_conn.close()
        self.assertIn("archived",error_of("terminal_run",command="id",project_uid=self.project["uid"]))
    def test_another_workspace_is_refused(self):
        with mock.patch.object(gate,"_active_workspace",return_value="other"):self.assertIn("another workspace",error_of("terminal_run",command="id",project_uid=self.project["uid"]))
    def test_chains_run_asks_and_a_denial_runs_nothing(self):
        chain=playbooks.create_playbook("scan")
        with mock.patch.object(playbooks,"playbook_commands",return_value=[{"command":"nmap 203.0.113.9","label":"scan"}]):
            with Operator("deny") as operator:self.assertIn("did not approve",error_of("chains_run",chain_id=chain,project_uid=self.project["uid"]))
            self.assertIn("scope_warning",json.dumps(operator.seen[0]))
            self.assertEqual([],store.overrides(self.project["uid"]))
            with Operator("once"):started=call("chains_run",chain_id=chain,project_uid=self.project["uid"])
        self.assertEqual(self.project["uid"],started["project_uid"])
        self.assertEqual("mcp",store.overrides(self.project["uid"])[0]["path"])
    def test_scope_tools_are_read_only_and_listed_under_targets_read(self):
        self.assertIn("scope_get",ai.PERMISSION_TOOL_MAP["targets_read"])
        self.assertIn("scope_check",ai.PERMISSION_TOOL_MAP["targets_read"])
        ai.set_permission_levels({"targets_read":"allow"})
        found=call("scope_check",command="nmap 203.0.113.9 192.0.2.9",project_id=self.project["id"])
        self.assertEqual("out_of_scope",found["status"])
        self.assertNotIn("fingerprint",found)
        self.assertEqual("project Acme",call("scope_get",project_id=self.project["id"])["scope"])
if __name__=="__main__":unittest.main()
