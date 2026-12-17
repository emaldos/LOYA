import inspect,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import api,projects_api
from Cores.Services import commands_service,targets_service,terminal_service
METHODS={"list":["include_archived","all_workspaces"],"get":["project_id"],"create":["payload"],"update":["project_id","patch","revision"],"set_status":["project_id","status"],"delete":["project_id"],"link":["project_id","items"],"unlink":["project_id","kind","ref"],"set_default_target":["project_id","target_id"],"set_default_report":["project_id","report_uid"],"links":["project_id","kind"],"overview":["project_id"],"timeline":["project_id","before","limit","kinds"],"runs":["project_id","limit","before"],"of_item":["kind","ref"],"task_add":["project_id","title","due","phase"],"task_update":["task_id","patch"],"task_delete":["task_id"],"tasks_reorder":["project_id","task_ids"],"event_add":["project_id","payload"],"event_delete":["event_id"],"binding_options":[],"binding_state":["project_uid","target_id"],"export_file":["project_id","options"],"import_file":["staged_path"],"import_apply":["token","decisions"],"chips_for":["kind","refs"],"task_templates":[],"task_template_get":["template_id"],"task_template_preview":["project_id","template_id"],"task_template_apply":["project_id","template_id","task_ids"],"task_template_save":["project_id","name","description","engagement"],"task_template_update":["template_id","patch"],"task_template_delete":["template_id"],"task_template_suggestion":["project_id"],"move_preview":["project_id","workspace_id","options"],"move_apply":["token","revision","confirm"],"finalize_offer":["project_id"],"finalize_apply":["project_id","payload"],"timer_state":[],"timer_start":["project_id","note"],"timer_stop":["project_id"],"time_list":["project_id","filters"],"time_add":["project_id","payload"],"time_update":["entry_id","patch"],"time_delete":["entry_id"],"time_suggest":["project_id","filters"],"time_suggest_apply":["project_id","sessions"],"time_summary":["project_id","tz_offset"],"time_export":["project_id"],"activity":["project_id","filters"],"activity_export":["project_id","export_format","filters"],"activity_table":["project_id","limit"],"elements":["project_id"],"element_set":["project_id","name","value","note"],"element_delete":["project_id","name"],"element_reveal":["project_id","name"],"lessons_get":["project_id"],"lessons_save":["project_id","payload"],"lessons_delete":["project_id"],"lessons_list":["query","all_workspaces"],"calendar":["start","end","all_workspaces","tz_offset"],"project_templates":[],"project_template_get":["template_id"],"project_template_save":["project_id","name","description","options"],"project_template_update":["template_id","patch"],"project_template_delete":["template_id"],"project_template_create":["template_id","payload"],"project_template_report":["project_id"],"closeout_status":["project_id"],"closeout_open":["project_id"],"closeout_rescan":["project_id"],"closeout_set_step":["project_id","step"],"closeout_step":["project_id","step","status","acknowledge"],"closeout_item_add":["project_id","payload"],"closeout_item_update":["item_id","patch"],"closeout_item_delete":["item_id"],"closeout_pause_schedules":["project_id"],"closeout_finalize_reports":["project_id","report_uids"],"closeout_manifest_build":["project_id"],"closeout_osint_plan":["project_id","target_id","erase_on"],"closeout_osint_erase":["project_id","target_id","confirm_name"],"closeout_archive":["project_id","confirm"],"closeout_record_export":["project_id"]}
METHODS.update({"assignments":["project_id"],"assignments_list":["scope","state"],"assignment_assign":["project_id","payload"],"assignment_unassign":["uid"],"assignment_state":["uid","state"],"assignment_send":["uid"],"assignment_remove":["uid"],"purple":["project_id"],"purple_techniques":["query","limit"],"purple_history":["project_id","query","limit"],"purple_save":["project_id","payload"],"purple_delete":["uid"],"purple_export":["project_id","export_format"],"purple_add_to_report":["project_id","report_uid"]})
def public(cls):return {name:[parameter for parameter in inspect.signature(member).parameters if parameter!="self"] for name,member in inspect.getmembers(cls,inspect.isfunction) if not name.startswith("_") and name!="bind"}
class ShapeTests(unittest.TestCase):
    def test_method_list_matches_the_plan(self):
        self.assertEqual(METHODS,public(projects_api.ProjectsAPI))
        self.assertEqual({"binding_state":["project_uid","target_id"]},public(projects_api.MiniProjectsAPI))
    def test_terminal_pass_through_signatures(self):
        def parameters(function):return list(inspect.signature(function).parameters)[1:]
        self.assertEqual(["session_id","project_uid","target_id"],parameters(api.TerminalAPI.session_bind))
        self.assertEqual(["session_id"],parameters(api.TerminalAPI.session_unbind))
        self.assertEqual("project_uid",parameters(api.TerminalAPI.chain_start)[-1]);self.assertEqual("profile",parameters(api.TerminalAPI.chain_start)[-2])
        self.assertEqual(["shell_id","items","max_concurrent","source","project_uid"],parameters(api.TerminalAPI.batch_start))
        self.assertEqual(["session_id","limit","project_uid"],parameters(api.TerminalAPI.jobs_list))
        self.assertEqual(["command_id","src","text","target_snapshot","target_id","project_uid"],parameters(api.CommandsAPI.record_run))
class PassThroughTests(unittest.TestCase):
    def setUp(self):
        self.saved={}
    def stub(self,module,name,function):
        self.saved[(module,name)]=getattr(module,name,None)
        setattr(module,name,function)
    def tearDown(self):
        for (module,name),value in self.saved.items():
            if value is None:delattr(module,name)
            else:setattr(module,name,value)
    def test_calls_reach_the_services(self):
        calls=[]
        self.stub(terminal_service,"bind_session",lambda *a,**k:calls.append(("bind",a,k)) or {"ok":True})
        self.stub(terminal_service,"unbind_session",lambda *a,**k:calls.append(("unbind",a,k)) or {"ok":True})
        self.stub(terminal_service,"start_chain",lambda *a,**k:calls.append(("chain",a,k)))
        self.stub(terminal_service,"start_batch",lambda *a,**k:calls.append(("batch",a,k)))
        self.stub(terminal_service,"list_jobs",lambda *a,**k:calls.append(("jobs",a,k)) or [])
        self.stub(commands_service,"log_command_run",lambda *a,**k:calls.append(("run",a,k)))
        bridge=api.TerminalAPI()
        bridge.session_bind("s1","pj_0123456789abcdef","t1");bridge.session_unbind("s1")
        bridge.chain_start("cmd",[],"stop","playbook","C",None,"pj_0123456789abcdef");bridge.chain_start("cmd",[])
        bridge.batch_start("cmd",[],2,"batch","pj_0123456789abcdef");bridge.jobs_list(None,10,"pj_0123456789abcdef");bridge.jobs_list()
        api.CommandsAPI().record_run(None,"none","ls","{}","t1","pj_0123456789abcdef")
        self.assertEqual(("bind",("s1","pj_0123456789abcdef","t1"),{}),calls[0])
        self.assertEqual(("unbind",("s1",),{}),calls[1])
        self.assertEqual({"project_uid":"pj_0123456789abcdef"},calls[2][2]);self.assertEqual({},calls[3][2])
        self.assertEqual({"project_uid":"pj_0123456789abcdef"},calls[4][2]);self.assertEqual({"project_uid":"pj_0123456789abcdef"},calls[5][2]);self.assertEqual({},calls[6][2])
        self.assertEqual(("run",(None,"none","ls","{}","t1"),{"project_uid":"pj_0123456789abcdef"}),calls[7])
class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.saved=(api._save_dialog,api._open_dialog)
    def tearDown(self):
        api._save_dialog,api._open_dialog=self.saved
        common_db.set_locked(False)
        self.iso.stop()
    def test_api_and_mini_api_mount_the_namespace_and_refuse_while_locked(self):
        bridge=api.Api();mini=api.MiniApi()
        self.assertIsInstance(bridge.projects,projects_api.ProjectsAPI);self.assertIsInstance(mini.projects,projects_api.MiniProjectsAPI)
        created=bridge.projects.create({"name":"Acme","source":"ai"})
        self.assertEqual([created["id"]],[item["id"] for item in bridge.projects.list()])
        self.assertEqual("deleted",mini.projects.binding_state("pj_00000000000000aa")["state"])
        common_db.set_locked(True)
        with self.assertRaisesRegex(ValueError,"locked"):bridge.projects.list()
        with self.assertRaisesRegex(ValueError,"locked"):mini.projects.binding_state(created["uid"])
    def test_round_trip_through_the_bridge(self):
        bridge=projects_api.ProjectsAPI()
        ok,message,row=targets_service.Store().create_profile_target("web01","host")
        project=bridge.create({"name":"Acme","target_ids":[row["id"]]})
        self.assertEqual("user",next(link for link in bridge.link(project["id"],{"kind":"target","ref":row["id"]}))["linked_by"])
        task=bridge.task_add(project["id"],"Retest")
        self.assertTrue(bridge.task_update(task["id"],{"done":True})["done"])
        event=bridge.event_add(project["id"],{"kind":"milestone","title":"Kick-off","date":"2026-12-01"})
        with self.assertRaises(ValueError):bridge.event_add(project["id"],{"kind":"status","title":"x"})
        self.assertTrue(bridge.event_delete(event["id"]))
        self.assertEqual(["created","link"],sorted({item["kind"] for item in bridge.timeline(project["id"],"",100,"")}))
        self.assertEqual([project["id"]],[item["id"] for item in bridge.of_item("target",row["id"])])
        self.assertEqual("ok",bridge.binding_state(project["uid"])["state"])
        path=os.path.join(self.dir,"acme.loyaproject")
        api._save_dialog=lambda window,label,ext,default:path
        self.assertEqual(1,bridge.export_file(project["id"],{})["count"])
        api._open_dialog=lambda window,label,ext,extra=():[path]
        preview=bridge.import_file()
        self.assertEqual("Acme (imported)",preview["project"]["final_name"])
        result=bridge.import_apply(preview["token"])
        self.assertEqual("Acme (imported)",result["project"]["name"])
        api._save_dialog=lambda window,label,ext,default:None
        self.assertIsNone(bridge.export_file(project["id"],{}))
        api._open_dialog=lambda window,label,ext,extra=():None
        self.assertIsNone(bridge.import_file())
        self.assertEqual({"recycled":True},bridge.delete(project["id"]))
if __name__=="__main__":unittest.main()
