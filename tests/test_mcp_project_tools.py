import copy,importlib.util,json,threading,time,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import mcp_project_tools as tools
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
EXPECTED_KEYS={"projects_list":"projects_read","projects_get":"projects_read","project_overview":"projects_read","project_timeline":"projects_read","project_runs":"projects_read","projects_of_item":"projects_read","projects_archived_list":"projects_read","projects_create":"projects_add","projects_update":"projects_edit","project_link":"projects_edit","project_unlink":"projects_edit","project_task_add":"projects_edit","project_task_update":"projects_edit","project_event_add":"projects_edit","projects_archive":"projects_edit","projects_unarchive":"projects_edit","projects_delete":"projects_delete","project_task_delete":"projects_delete","project_task_templates_list":"projects_read","project_activity":"projects_read","project_time_summary":"projects_read","project_elements_list":"projects_read","project_task_template_apply":"projects_edit","project_element_set":"projects_edit"}
LOOT_SECRET="LootSecret-project-7"
REAL_SERVICE=all(importlib.util.find_spec("Cores.Services.projects."+name) is not None for name in ("store","overview"))
def call(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    if not ok:raise AssertionError(f"{_tool} failed: {result}")
    return result
def fails(_tool,**args):
    ok,result=chat._call_tool(_tool,args)
    return None if ok else str(result)
class Approver:
    def __init__(self,decision="once"):
        self.decision=decision;self.seen=None
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        end=time.time()+10
        while time.time()<end:
            rows=ai.pending_approvals()
            if rows:
                self.seen=rows[0];ai.resolve_approval(rows[0]["id"],self.decision);return
            time.sleep(0.02)
    def join(self):self.thread.join(12);return self.seen
class FakeStore:
    def __init__(self,workspace):
        self.workspace=workspace;self.projects={};self.link_rows={};self.tasks_by_id={};self.events=[];self.deleted=[]
    def create(self,payload):
        project_id=len(self.projects)+1
        view={"id":project_id,"uid":f"pj_{project_id:016x}","workspace_id":self.workspace,"workspace_name":"Default","name":payload["name"],"client":payload.get("client",""),"code":payload.get("code",""),"status":payload.get("status","active"),"color":"blue","start_date":payload.get("start_date",""),"end_date":payload.get("end_date",""),"default_target_id":"","default_report_uid":"","scope_note":payload.get("scope_note",""),"description":"","contacts":[],"revision":1,"archived":False,"created_at":"2026-12-01T10:00:00Z","updated_at":"2026-12-01T10:00:00Z"}
        self.projects[project_id]=view;self.link_rows[project_id]=[]
        if payload.get("target_ids"):self.link(project_id,[{"kind":"target","ref":target} for target in payload["target_ids"]],"ai" if payload.get("source")=="ai" else "user")
        self.events.append({"project_id":project_id,"kind":"created","source":payload.get("source","user")})
        return copy.deepcopy(self.projects[project_id])
    def get(self,project_id):
        if project_id not in self.projects:raise ValueError("Project not found.")
        return copy.deepcopy(self.projects[project_id])
    def summary(self,view):return {"id":view["id"],"uid":view["uid"],"name":view["name"],"client":view["client"],"status":view["status"],"color":view["color"],"workspace_id":view["workspace_id"],"archived":view["archived"],"counts":{"targets":len([row for row in self.link_rows[view["id"]] if row["kind"]=="target"]),"reports":0,"notes":0}}
    def list_projects(self,include_archived=False,all_workspaces=False):
        return [self.summary(view) for view in self.projects.values() if (include_archived or not view["archived"]) and (all_workspaces or view["workspace_id"]==self.workspace)]
    def links(self,project_id,kind=None):return [copy.deepcopy(row) for row in self.link_rows[project_id] if kind is None or row["kind"]==kind]
    def link(self,project_id,items,linked_by="user"):
        for item in items:
            if item["kind"]=="report":
                owner=next((other for other,rows in self.link_rows.items() if other!=project_id and any(row["kind"]=="report" and row["ref"]==item["ref"] for row in rows)),None)
                if owner is not None and not item.get("move"):raise ValueError(f"moved: That report is in project {self.projects[owner]['name']}.")
                if owner is not None:self.link_rows[owner]=[row for row in self.link_rows[owner] if not (row["kind"]=="report" and row["ref"]==item["ref"])]
            self.link_rows[project_id].append({"kind":item["kind"],"ref":item["ref"],"label":item.get("label") or item["ref"].upper(),"state":"ok","linked_at":"2026-12-01T10:00:00Z","linked_by":linked_by,"extra":{"note":"internal"}})
            if item["kind"]=="target" and not self.projects[project_id]["default_target_id"]:self.projects[project_id]["default_target_id"]=item["ref"]
        return self.links(project_id)
    def unlink(self,project_id,kind,ref,source="user"):
        self.events.append({"project_id":project_id,"kind":"unlink","source":source})
        self.link_rows[project_id]=[row for row in self.link_rows[project_id] if not (row["kind"]==kind and row["ref"]==ref)]
        return self.links(project_id)
    def update(self,project_id,patch,revision=None):
        view=self.projects[project_id]
        if revision is not None and revision!=view["revision"]:raise ValueError("conflict: the project changed")
        self.events.append({"project_id":project_id,"kind":"update","source":patch.get("source","user")})
        view.update({key:value for key,value in patch.items() if key!="source"});view["revision"]+=1
        return copy.deepcopy(view)
    def delete(self,project_id):
        self.deleted.append(self.projects.pop(project_id));return {"recycled":True}
    def projects_of(self,kind,ref):return [self.summary(self.projects[project_id]) for project_id,rows in self.link_rows.items() if project_id in self.projects and any(row["kind"]==kind and row["ref"]==ref for row in rows)]
    def tasks(self,project_id):return [dict(task) for task in self.tasks_by_id.values() if task["project_id"]==project_id]
    def task_add(self,project_id,title,due=""):
        task={"id":len(self.tasks_by_id)+1,"project_id":project_id,"title":title,"done":False,"due":due};self.tasks_by_id[task["id"]]=task
        return dict(task)
    def task_update(self,task_id,patch):
        if task_id not in self.tasks_by_id:raise ValueError("Task not found.")
        self.tasks_by_id[task_id].update(patch);return dict(self.tasks_by_id[task_id])
    def task_delete(self,task_id):self.tasks_by_id.pop(task_id,None)
    def add_event(self,project_id,kind,title,detail="",ref_kind="",ref="",source="user"):
        event={"id":len(self.events)+1,"project_id":project_id,"kind":kind,"title":title,"detail":detail,"ref_kind":ref_kind,"ref":ref,"source":source,"ts":"2026-12-01T11:00:00Z"}
        self.events.append(event);return dict(event)
class FakeOverview:
    def __init__(self,store):self.store=store
    def runs(self,project_id,limit=50,before=""):return [{"job_key":"job1","command":"nmap -sV 10.0.0.5","state":"done","exit_code":0,"started_at":"2026-12-01T12:00:00Z","ended_at":"2026-12-01T12:01:00Z","target_name":"web01","source":"tab","session_id":"s1","chain_name":"","output":"raw output"}][:limit]
    def overview(self,project_id):
        return {"project":self.store.get(project_id),"targets":[{"target_id":"t1","name":"web01","engagement_status":"active","live":True,"default":True,"state":"ok","values":{"Password":"x"}}],"reports":[{"id":1,"uid":"r1","title":"Acme external","status":"draft","deadline":"","findings":{"critical":1,"high":0,"medium":0,"low":0,"info":0}}],"findings_total":1,"runs":self.runs(project_id),"tasks_open":[{"id":1,"title":"Retest","done":False,"due":""}],"notes":[{"id":4,"name":"Recon","via":"link","content":"note body"}],"loot_count":2,"evidence_count":1,"sessions":[]}
    def timeline(self,project_id,before="",limit=100,kinds=None):return [{"ts":"2026-12-01T12:00:00Z","kind":"run","title":"nmap -sV 10.0.0.5","detail":"exit 0","ref_kind":"job","ref":"job1","source":"system"},{"ts":"2026-12-01T10:00:00Z","kind":"milestone","title":"Kickoff","detail":"","ref_kind":"","ref":"","source":"user"}][:limit]
class FakeModel:
    @staticmethod
    def normalize_project(raw,current=None):
        errors=[]
        if not str(raw.get("name") or "").strip():errors.append({"field":"name","message":"Give the project a name"})
        if raw.get("status") not in ("planned","active","on_hold","done"):errors.append({"field":"status","message":"Unknown status"})
        if raw.get("start_date") and raw.get("end_date") and raw["end_date"]<raw["start_date"]:errors.append({"field":"end_date","message":"The end is before the start"})
        return dict(raw),errors
class FakeArchive:
    def __init__(self,store):self.store=store;self.calls=[]
    def archive(self,area,items,reason="manual",cascade=False,profile_id=None):
        self.calls.append(("archive",area,list(items),reason))
        for item in items:self.store.projects[item]["archived"]=True
        return {"archived":len(items)}
    def unarchive(self,area,items,cascade=False,profile_id=None):
        self.calls.append(("unarchive",area,list(items)))
        for item in items:self.store.projects[item]["archived"]=False
        return {"unarchived":len(items)}
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
        self.store=FakeStore(tools._active_workspace())
        self.archive=FakeArchive(self.store)
        for name,value in (("_store",lambda:self.store),("_overview",lambda:FakeOverview(self.store)),("_model",lambda:FakeModel),("_archive",lambda:self.archive)):
            patcher=mock.patch.object(tools,name,value);patcher.start();self.addCleanup(patcher.stop)
    def tearDown(self):
        common_db.set_locked(False)
        ai.revoke_session_grant()
        self.isolated.stop()
    def seed(self):
        made=call("projects_create",name="Acme external 2026",client="Acme Ltd",code="ACME-26",start_date="2026-12-01",end_date="2026-12-12",scope_note="No DoS.",target_ids=["t1","t2"])
        self.assertTrue(made["created"],made)
        return made["project"]["id"]
class RegistryTest(Base):
    def test_every_tool_is_registered_once_under_the_projects_entity(self):
        names={tool.name for tool in chat._list_tools()}
        self.assertEqual(sorted(EXPECTED_KEYS),sorted(tools.all_tool_names()))
        for name,key in EXPECTED_KEYS.items():
            self.assertIn(name,names)
            self.assertEqual(key,ai.permission_key(name),name)
            self.assertEqual(1,sum(name in listed for listed in ai.PERMISSION_TOOL_MAP.values()),name)
        self.assertEqual({("Projects","Read"),("Projects","Add"),("Projects","Edit"),("Projects","Delete")},{ai.PERMISSION_LABELS[key] for key in set(EXPECTED_KEYS.values())})
        self.assertIn("projects_delete",ai._DELETE_PERMISSION_KEYS)
        self.assertFalse({name for name in names if "bind" in name or ("project" in name and ("export" in name or "import" in name))})
    def test_defaults_and_presets(self):
        levels=ai.get_permission_levels()
        self.assertEqual(("allow","allow","allow","deny"),tuple(levels[key] for key in ("projects_read","projects_add","projects_edit","projects_delete")))
        keys=("projects_read","projects_add","projects_edit","projects_delete")
        self.assertEqual(("allow","deny","deny","deny"),tuple(ai.preset_levels("read_only")[key] for key in keys))
        self.assertEqual(("allow","ask","ask","deny"),tuple(ai.preset_levels("assistant")[key] for key in keys))
        self.assertEqual(("allow","allow","allow","ask"),tuple(ai.preset_levels("full")[key] for key in keys))
    def test_every_tool_is_exercised_here(self):
        with open(__file__,encoding="utf-8") as handle:source=handle.read().split("class ToolsTest",1)[1]
        for name in tools.all_tool_names():self.assertIn('"'+name+'"',source,name)
class ToolsTest(Base):
    def test_create_links_targets_as_ai_and_validates(self):
        project_id=self.seed()
        self.assertEqual(["ai","ai"],[row["linked_by"] for row in self.store.link_rows[project_id]])
        self.assertEqual("t1",self.store.projects[project_id]["default_target_id"])
        self.assertEqual("ai",self.store.events[-1]["source"])
        bad=call("projects_create",name="",status="active")
        self.assertFalse(bad["created"]);self.assertEqual("name",bad["errors"][0]["field"])
        self.assertEqual(1,len(self.store.projects))
    def test_read_shapes(self):
        project_id=self.seed()
        listed=call("projects_list")
        self.assertEqual(set(tools.SUMMARY_KEYS),set(listed["items"][0]));self.assertEqual(0,listed["other_workspaces"])
        got=call("projects_get",project_id=project_id)
        self.assertEqual(set(tools.VIEW_KEYS),set(got["project"]))
        self.assertEqual([{"kind":"target","ref":"t1","label":"T1","state":"ok"},{"kind":"target","ref":"t2","label":"T2","state":"ok"}],got["links"])
        overview=call("project_overview",project_id=project_id)
        self.assertNotIn("values",overview["targets"][0]);self.assertNotIn("content",overview["notes"][0]);self.assertNotIn("output",overview["runs"][0])
        self.assertEqual((2,1,1),(overview["loot_count"],overview["evidence_count"],overview["findings_total"]))
        self.assertEqual([project_id],[row["id"] for row in call("projects_of_item",kind="target",ref="t1")["items"]])
        self.assertIn("kind is one of",fails("projects_of_item",kind="loot",ref="x"))
    def test_run_commands_need_terminal_read(self):
        project_id=self.seed()
        runs=call("project_runs",project_id=project_id)
        self.assertFalse(runs["commands_shown"]);self.assertEqual(tools.HIDDEN_COMMAND,runs["items"][0]["command"])
        timeline=call("project_timeline",project_id=project_id)["items"]
        self.assertEqual(tools.HIDDEN_COMMAND,timeline[0]["title"]);self.assertEqual("Kickoff",timeline[1]["title"])
        self.assertNotIn("nmap",json.dumps(call("project_overview",project_id=project_id)))
        ai.set_permission_levels({"terminal_read":"allow"})
        self.assertEqual("nmap -sV 10.0.0.5",call("project_runs",project_id=project_id)["items"][0]["command"])
    def test_update_asks_with_before_and_after(self):
        project_id=self.seed()
        ai.set_permission_levels({"projects_edit":"ask"})
        approver=Approver()
        out=call("projects_update",project_id=project_id,patch={"client":"Acme Group","status":"done"})
        seen=approver.join()
        self.assertEqual(["Before","After"],seen["labels"])
        self.assertIn("client: Acme Ltd",seen["commands"][0]);self.assertIn("client: Acme Group",seen["commands"][1]);self.assertIn("status: done",seen["commands"][1])
        self.assertEqual(("Acme Group","done"),(out["project"]["client"],out["project"]["status"]))
        self.assertEqual(["client","status"],out["changed"])
        self.assertEqual("ai",self.store.events[-1]["source"])
        ai.set_permission_levels({"projects_edit":"allow"})
        self.assertIn("cannot be changed",fails("projects_update",project_id=project_id,patch={"workspace_id":"x"}))
        self.assertIn("Nothing changes",fails("projects_update",project_id=project_id,patch={"client":"Acme Group"}))
        self.assertIn("changed elsewhere",fails("projects_update",project_id=project_id,patch={"code":"NEW"},revision=1))
    def test_link_and_unlink_plans(self):
        project_id=self.seed()
        ai.set_permission_levels({"projects_edit":"ask"})
        approver=Approver()
        links=call("project_link",project_id=project_id,items=[{"kind":"report","ref":"r1","label":"Acme external"},{"kind":"note","ref":"4"}])["links"]
        seen=approver.join()
        self.assertEqual(["Links added"],seen["labels"]);self.assertIn("report: Acme external (r1)",seen["commands"][0])
        self.assertTrue(all(set(row)=={"kind","ref","label","state"} for row in links))
        approver=Approver()
        call("project_unlink",project_id=project_id,kind="note",ref="4")
        seen=approver.join()
        self.assertEqual(["Link removed"],seen["labels"])
        self.assertEqual("ai",self.store.events[-1]["source"])
        ai.set_permission_levels({"projects_edit":"allow"})
        self.assertIn("not linked",fails("project_unlink",project_id=project_id,kind="note",ref="4"))
        other=call("projects_create",name="Beta internal")["project"]["id"]
        self.assertIn("move",fails("project_link",project_id=other,items=[{"kind":"report","ref":"r1"}]))
        approver=Approver()
        call("project_link",project_id=other,items=[{"kind":"report","ref":"r1","move":True}])
        self.assertIsNotNone(approver.join(),"a move always asks")
        self.assertEqual([other],[row["id"] for row in call("projects_of_item",kind="report",ref="r1")["items"]])
    def test_tasks_and_events_are_marked_ai(self):
        project_id=self.seed()
        task=call("project_task_add",project_id=project_id,title="Retest SQLi",due="2026-12-10")["task"]
        ai.set_permission_levels({"projects_edit":"ask"})
        approver=Approver()
        self.assertTrue(call("project_task_update",task_id=task["id"],patch={"done":True})["task"]["done"])
        seen=approver.join()
        self.assertEqual((["Before","After"],"done: False","done: True"),(seen["labels"],seen["commands"][0],seen["commands"][1]))
        ai.set_permission_levels({"projects_edit":"allow"})
        self.assertIn("not in a project of the active workspace",fails("project_task_update",task_id=999,patch={"done":True}))
        self.assertIn("only title, done and due",fails("project_task_update",task_id=task["id"],patch={"project_id":2}))
        event=call("project_event_add",project_id=project_id,kind="milestone",title="Draft sent")["event"]
        self.assertEqual("ai",event["source"])
        self.assertIn("milestone or entry",fails("project_event_add",project_id=project_id,kind="status",title="x"))
        self.assertIn("Deny",fails("project_task_delete",task_id=task["id"]))
        ai.set_permission_levels({"projects_delete":"allow"})
        self.assertTrue(call("project_task_delete",task_id=task["id"])["deleted"])
        self.assertEqual({},self.store.tasks_by_id)
    def test_archive_and_unarchive(self):
        project_id=self.seed()
        call("projects_archive",project_ids=[project_id])
        self.assertEqual(("archive","projects",[project_id],"manual"),self.archive.calls[0])
        self.assertEqual([],call("projects_list")["items"])
        self.assertEqual([project_id],[row["id"] for row in call("projects_archived_list")["items"]])
        call("projects_unarchive",project_ids=[project_id])
        self.assertEqual([project_id],[row["id"] for row in call("projects_list")["items"]])
    def test_delete_is_denied_by_default(self):
        project_id=self.seed()
        self.assertIn("Projects > Delete is set to Deny",fails("projects_delete",project_id=project_id))
        self.assertIn(project_id,self.store.projects)
        ai.set_permission_levels({"projects_delete":"allow"})
        out=call("projects_delete",project_id=project_id)
        self.assertEqual((True,True),(out["deleted"],out["recycled"]))
        self.assertNotIn(project_id,self.store.projects)
    def test_locked_and_other_workspace_are_refused(self):
        project_id=self.seed()
        common_db.set_locked(True)
        for tool,args in (("projects_list",{}),("projects_get",{"project_id":project_id}),("projects_create",{"name":"x"}),("projects_update",{"project_id":project_id,"patch":{"client":"y"}}),("projects_delete",{"project_id":project_id})):
            self.assertIn("locked",fails(tool,**args) or "",tool)
        common_db.set_locked(False)
        self.store.projects[project_id]["workspace_id"]="elsewhere"
        self.assertIn("another workspace",fails("projects_get",project_id=project_id))
        self.assertIn("another workspace",fails("projects_update",project_id=project_id,patch={"client":"y"}))
        self.assertEqual(1,call("projects_list")["other_workspaces"])
    def test_secrets_never_leave_through_project_tools(self):
        target=call("profile_create",name="web01")["profile"]["id"]
        call("loot_add",secret=LOOT_SECRET,username="alice",kind="password",target_id=target)
        project_id=self.seed()
        self.store.projects[project_id]["description"]="creds "+LOOT_SECRET
        self.store.projects[project_id]["contacts"]=[{"name":"Bob","note":LOOT_SECRET}]
        for tool in ("projects_get","project_overview"):self.assertNotIn(LOOT_SECRET,json.dumps(call(tool,project_id=project_id)),tool)
@unittest.skipUnless(REAL_SERVICE,"the projects service (P1) is not in this tree yet")
class RealServiceTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
    def tearDown(self):
        common_db.set_locked(False)
        ai.revoke_session_grant()
        self.isolated.stop()
    def test_create_read_edit_and_delete_through_the_service(self):
        target=call("profile_create",name="web01")["profile"]["id"]
        made=call("projects_create",name="Acme external 2026",client="Acme Ltd",target_ids=[target])
        self.assertTrue(made["created"],made)
        project_id=made["project"]["id"]
        got=call("projects_get",project_id=project_id)
        self.assertEqual([("target",target)],[(row["kind"],row["ref"]) for row in got["links"]])
        self.assertEqual(target,got["project"]["default_target_id"])
        updated=call("projects_update",project_id=project_id,patch={"client":"Acme Group","status":"on_hold"},revision=got["project"]["revision"])
        self.assertEqual(("Acme Group","on_hold"),(updated["project"]["client"],updated["project"]["status"]))
        self.assertIn("Acme external 2026",[row["name"] for row in call("projects_list")["items"]])
        self.assertEqual([target],[row["target_id"] for row in call("project_overview",project_id=project_id)["targets"]])
        self.assertIn("ai",[item["source"] for item in call("project_timeline",project_id=project_id)["items"]])
        self.assertEqual([],call("project_runs",project_id=project_id)["items"])
        task=call("project_task_add",project_id=project_id,title="Retest")["task"]
        self.assertTrue(call("project_task_update",task_id=task["id"],patch={"done":True})["task"]["done"])
        self.assertEqual("ai",call("project_event_add",project_id=project_id,kind="milestone",title="Kickoff")["event"]["source"])
        call("projects_archive",project_ids=[project_id])
        self.assertEqual([project_id],[row["id"] for row in call("projects_archived_list")["items"]])
        call("projects_unarchive",project_ids=[project_id])
        self.assertIn("Deny",fails("projects_delete",project_id=project_id))
        ai.set_permission_levels({"projects_delete":"allow"})
        self.assertTrue(call("projects_delete",project_id=project_id)["deleted"])
        self.assertEqual([],call("projects_list")["items"])
class ProjectExtrasTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        ai.revoke_session_grant()
    def tearDown(self):
        common_db.set_locked(False)
        ai.revoke_session_grant()
        self.isolated.stop()
    def test_templates_activity_time_and_elements(self):
        from Cores.Services.projects import elements,store,time_store
        project_id=call("projects_create",name="Acme external 2026",start_date="2026-12-01",end_date="2026-12-12")["project"]["id"]
        listed=call("project_task_templates_list",project_id=project_id)
        self.assertEqual(6,len([item for item in listed["items"] if item["builtin"]]));self.assertIsNone(listed["suggested"])
        ai.set_permission_levels({"projects_edit":"ask"})
        approver=Approver()
        applied=call("project_task_template_apply",project_id=project_id,template_id="builtin:retest",task_ids=["rt-01","rt-02"])
        seen=approver.join()
        self.assertEqual(["Tasks added"],seen["labels"]);self.assertIn("Confirm the signed authorization for the retest (due 2026-11-29)",seen["commands"][0])
        self.assertEqual(2,applied["added"])
        ai.set_permission_levels({"projects_edit":"allow"})
        self.assertIn("already in the project",fails("project_task_template_apply",project_id=project_id,template_id="builtin:retest",task_ids=["rt-01"]))
        self.assertIn("Secret elements",fails("project_element_set",project_id=project_id,name="Password",value="x"))
        self.assertEqual("AcmeUA",call("project_element_set",project_id=project_id,name="User_Agent",value="AcmeUA")["element"]["value"])
        elements.set_value(project_id,"Api_Token",LOOT_SECRET)
        shown=call("project_elements_list",project_id=project_id)
        self.assertNotIn(LOOT_SECRET,json.dumps(shown));self.assertEqual(2,len(shown["items"]))
        uid=store.get(project_id)["uid"]
        with common_db.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,started_at,ended_at,project_uid) VALUES('j1','s','x',?,'terminal','done','2026-12-01T10:00:00+00:00','',?)",("curl -H 'X-Token: "+LOOT_SECRET+"' https://acme.example",uid));con.commit()
        activity=call("project_activity",project_id=project_id)
        self.assertNotIn(LOOT_SECRET,json.dumps(activity))
        self.assertIn(tools.HIDDEN_COMMAND,[item["title"] for item in activity["items"] if item["kind"]=="job"])
        ai.set_permission_levels({"terminal_read":"allow"})
        job=[item for item in call("project_activity",project_id=project_id,since="2026-12-01",until="2026-12-01")["items"] if item["kind"]=="job"][0]
        self.assertIn("curl",job["title"]);self.assertNotIn(LOOT_SECRET,job["title"])
        time_store.time_add(project_id,{"started_at":"2026-12-01T09:00:00Z","minutes":90})
        summary=call("project_time_summary",project_id=project_id)
        self.assertEqual((1.5,False),(summary["hours"],summary["running"]))
        out=call("projects_update",project_id=project_id,patch={"status":"done"})
        self.assertIn("Final",out["hint"])
if __name__=="__main__":
    unittest.main()
