import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,sqlite3,sys,types,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services import reports_service as reports
from Cores.Services import report_export as export
from Cores.Bridge.reports_api import ReportsAPI
def entry(value,stamp="2026-11-01T00:00:00+00:00"):return {"id":"v_000000000001","value":value,"source":"manual","added_at":stamp,"last_seen_at":stamp,"seen_by":["manual"],"import_id":""}
class FakeProjectStore:
    def __init__(self):
        self.projects={};self.link_rows=[];self.events=[];self.calls=[]
    def add(self,project_id,**fields):
        view={"id":project_id,"uid":"pj_"+str(project_id).rjust(16,"0"),"workspace_id":"default","workspace_name":"Default","name":"Project "+str(project_id),"client":"","code":"","status":"active","color":"blue","start_date":"","end_date":"","default_target_id":"","default_report_uid":"","scope_note":"","description":"","contacts":[],"revision":1,"archived":False}
        view.update(fields)
        self.projects[project_id]=view
        return view
    def get(self,project_id):
        project=self.projects.get(int(project_id))
        if project is None:raise ValueError("Project not found.")
        return dict(project)
    def by_uid(self,uid):return next((dict(p) for p in self.projects.values() if p["uid"]==uid),None)
    def summary(self,project):return {"id":project["id"],"uid":project["uid"],"name":project["name"],"client":project["client"],"status":project["status"],"color":project["color"],"workspace_id":project["workspace_id"],"archived":project["archived"],"counts":{"targets":0,"reports":0,"notes":0}}
    def link(self,project_id,items,linked_by="user"):
        self.calls.append(("link",project_id,items,linked_by))
        for item in items:
            self.link_rows=[row for row in self.link_rows if not (row["kind"]==item["kind"] and row["ref"]==item["ref"] and (item["kind"]=="report" or row["project_id"]==project_id))]
            self.link_rows.append({"project_id":project_id,"kind":item["kind"],"ref":item["ref"],"label":item.get("label",""),"linked_by":linked_by})
            self.events.append({"project_id":project_id,"kind":"link","title":"Linked "+item.get("label",""),"ref_kind":item["kind"],"ref":item["ref"],"source":linked_by})
        return self.links(project_id)
    def links(self,project_id,kind=None):return [dict(row,state="ok") for row in self.link_rows if row["project_id"]==project_id and (kind is None or row["kind"]==kind)]
    def projects_of(self,kind,ref):return [self.summary(self.projects[row["project_id"]]) for row in self.link_rows if row["kind"]==kind and row["ref"]==ref]
    def report_projects_map(self):return {row["ref"]:self.summary(self.projects[row["project_id"]]) for row in self.link_rows if row["kind"]=="report"}
    def set_default_report(self,project_id,report_uid):self.projects[project_id]["default_report_uid"]=report_uid
    def add_event(self,project_id,kind,title,detail="",ref_kind="",ref="",source="user"):
        event={"project_id":project_id,"kind":kind,"title":title,"detail":detail,"ref_kind":ref_kind,"ref":ref,"source":source}
        self.events.append(event)
        return event
def install_projects(store):
    package=types.ModuleType("Cores.Services.projects")
    module=types.ModuleType("Cores.Services.projects.store")
    for name in ("get","by_uid","link","links","projects_of","report_projects_map","set_default_report","add_event"):setattr(module,name,getattr(store,name))
    package.store=module
    return mock.patch.dict(sys.modules,{"Cores.Services.projects":package,"Cores.Services.projects.store":module})
def acme_rows():
    return [
        {"id":"t-web","name":"web01","status":"live","engagement_status":"in_progress","kind":"company","schema":2,"revision":1,"values":{"IPv4":"10.0.0.5","URL":"https://shop.acme.test","Password":"Sup3r-Secret"},"profile":{"fields":{"company.legal_name":entry("Acme Ltd"),"company.company_name":entry("Acme"),"scope.authorization_reference":entry("SOW-77"),"scope.included_ranges":[entry("10.0.0.0/24")],"scope.included_domains":[entry("acme.test")],"scope.included_hosts":[entry("r_aaaaaaaaaaaa")],"scope.excluded_assets":[entry("mail.acme.test")],"scope.exclusions":entry("No DoS\nNo phishing"),"scope.approved_scope":entry("External perimeter only."),"scope.emergency_contact":entry("SOC +1 555 0100"),"scope.start_date":entry("2026-12-01"),"scope.end_date":entry("2026-12-12"),"company.security_contact":entry("sec@acme.test")},"records":{"hosts":[{"id":"r_aaaaaaaaaaaa","fields":{"host_name":entry("web01.acme.test")}}]},"ports":[],"element_values":{"Password":[entry("ElementSecret-42")]},"defaults":{},"extra":[],"imports":[]}},
        {"id":"t-api","name":"api01","status":"not_used","engagement_status":"not_started","values":{"IPv4":"10.0.0.6"}},
        {"id":"t-mail","name":"mail","status":"not_used","engagement_status":"not_started","values":{"IPv4":"10.0.0.7"}}]
class ProjectBase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start();self.api=ReportsAPI()
        self.store=FakeProjectStore()
        self.patch=install_projects(self.store);self.patch.start()
        self.write("default",acme_rows())
        self.project=self.store.add(7,name="Acme external 2026",client="Acme Corp",code="ACME-26",start_date="2026-12-01",end_date="2026-12-12",contacts=[{"name":"Jane Roe","email":"jane@acme.test","primary":True}],default_target_id="t-web")
    def tearDown(self):
        self.patch.stop();common_db.set_locked(False);self.isolated.stop()
    def write(self,pid,rows):
        with open(target_profiles.profile_targets_json_path(pid),"w",encoding="utf-8") as handle:json.dump(rows,handle)
    def create(self,**extra):
        payload={"title":"Acme external test","template_id":"external_network","project_id":7,"target_ids":["t-web","t-api"]}
        payload.update(extra)
        return self.api.create(payload)
class CreateTests(ProjectBase):
    def test_create_with_project_and_targets_links_both(self):
        rep=self.create()
        self.assertEqual("default",rep["profile_id"])
        self.assertEqual(["web01","api01"],[link["name"] for link in rep["targets"]])
        self.assertNotIn("Sup3r-Secret",json.dumps(rep["targets"]))
        self.assertEqual([("link",7,[{"kind":"report","ref":rep["uid"],"label":"Acme external test"}],"auto")],self.store.calls)
        self.assertEqual(rep["uid"],self.store.projects[7]["default_report_uid"])
        self.assertTrue(any(e["kind"]=="link" and e["ref"]==rep["uid"] for e in self.store.events))
        self.assertEqual({"uid":self.project["uid"],"name":"Acme external 2026","client":"Acme Corp","code":"ACME-26","start_date":"2026-12-01","end_date":"2026-12-12"},rep["meta"]["project"])
        self.assertEqual("Acme external 2026",rep["meta"]["engagement"])
        self.assertEqual(["web01: 10.0.0.5, https://shop.acme.test","api01: 10.0.0.6"],rep["meta"]["scope_in"])
    def test_default_report_is_kept_when_the_project_has_one(self):
        self.store.projects[7]["default_report_uid"]="older"
        self.create()
        self.assertEqual("older",self.store.projects[7]["default_report_uid"])
    def test_workspace_mismatch_is_an_error(self):
        ok,_message,other=target_profiles.create_profile("Client B")
        self.assertTrue(ok)
        with self.assertRaisesRegex(ValueError,"That project is in another workspace."):self.create(profile_id=other)
        self.assertEqual([],self.api.list())
    def test_unknown_project_is_an_error(self):
        with self.assertRaisesRegex(ValueError,"Project not found"):self.create(project_id=99)
    def test_fill_from_fills_empty_fields_only(self):
        rep=self.create(fill_from="t-web",meta={"client":"Typed Client"})
        meta=rep["meta"]
        self.assertEqual("Typed Client",meta["client"])
        self.assertEqual("Jane Roe, jane@acme.test",meta["client_contact"])
        self.assertEqual("ACME-26",meta["project_code"])
        self.assertEqual("SOW-77",meta["authorization_reference"])
        self.assertEqual("External perimeter only.",meta["approved_scope"])
        self.assertEqual(["mail.acme.test","No DoS","No phishing"],meta["scope_out"])
        self.assertEqual("Acme Ltd",meta["profile_fields"]["company.legal_name"])
        self.assertEqual("t-web",meta["profile_source"]["target_id"])
    def test_create_without_project_is_unchanged(self):
        rep=self.api.create({"title":"Plain","template_id":"web_app","profile_id":"default"})
        self.assertEqual([],rep["targets"])
        self.assertNotIn("project",rep["meta"])
        self.assertEqual("Default",rep["meta"]["engagement"])
        self.assertEqual([],self.store.calls)
class ListAndStatusTests(ProjectBase):
    def test_list_rows_carry_the_project_chip(self):
        rep=self.create()
        plain=self.api.create({"title":"Plain","template_id":"blank"})
        rows={row["id"]:row for row in self.api.list()}
        self.assertEqual({"id":7,"uid":self.project["uid"],"name":"Acme external 2026","color":"blue","archived":False},rows[rep["id"]]["project"])
        self.assertIsNone(rows[plain["id"]]["project"])
    def test_list_works_without_the_projects_package(self):
        self.patch.stop()
        try:
            with mock.patch.dict(sys.modules,{"Cores.Services.projects":None}):
                rows=self.api.list()
        finally:self.patch.start()
        self.assertEqual([],rows)
    def test_status_change_adds_a_timeline_event(self):
        rep=self.create()
        self.store.events.clear()
        self.api.update(rep["id"],{"status":"review"})
        self.assertEqual([("report_status",7,"report",rep["uid"])],[(e["kind"],e["project_id"],e["ref_kind"],e["ref"]) for e in self.store.events])
        self.assertIn("Review",self.store.events[0]["title"])
        self.api.update(rep["id"],{"status":"review"})
        self.assertEqual(1,len(self.store.events))
    def test_status_change_of_a_report_without_project_adds_nothing(self):
        rep=self.api.create({"title":"Plain","template_id":"blank"})
        self.api.update(rep["id"],{"status":"final"})
        self.assertEqual([],self.store.events)
class PlaceholderTests(ProjectBase):
    def test_project_and_profile_tokens_fill_at_export(self):
        rep=self.create(fill_from="t-web")
        section=next(s for s in rep["sections"] if s["kind"]=="executive_summary")
        reports.update_section(section["id"],{"content":"<p>{{project.name}} for {{profile.company.legal_name}} ({{project.code}}), auth {{authorization_reference}}, call {{emergency_contact}}. Missing {{profile.company.industry}} and {{project.unknown}}.</p>"})
        text=export.build_html(self.api.get(rep["id"]))
        self.assertIn("Acme external 2026 for Acme Ltd (ACME-26), auth SOW-77, call SOC +1 555 0100.",text)
        self.assertIn("{{profile.company.industry}}",text)
        self.assertIn("{{project.unknown}}",text)
    def test_snapshots_keep_export_deterministic(self):
        rep=self.create(fill_from="t-web")
        rows=acme_rows();rows[0]["profile"]["fields"]["company.legal_name"]=entry("Renamed Ltd")
        self.write("default",rows)
        self.store.projects[7]["name"]="Renamed project"
        section=next(s for s in rep["sections"] if s["kind"]=="executive_summary")
        reports.update_section(section["id"],{"content":"<p>{{project.name}} / {{profile.company.legal_name}}</p>"})
        self.assertIn("Acme external 2026 / Acme Ltd",export.build_html(self.api.get(rep["id"])))
    def test_dotted_placeholder_chips_survive_the_sanitiser(self):
        chip='<span class="rpt-ph" data-token="profile.company.legal_name">{{profile.company.legal_name}}</span>'
        self.assertIn('data-token="profile.company.legal_name"',reports.sanitize_html("<p>"+chip+"</p>"))
        self.assertNotIn("data-token",reports.sanitize_html('<p><span class="rpt-ph" data-token="a.b.c.d.e">x</span></p>'))
    def test_template_placeholders_list_the_new_tokens(self):
        tokens=[p["token"] for p in self.api.placeholders()]
        for token in ("{{project.name}}","{{project.client}}","{{project.code}}","{{project.start_date}}","{{project.end_date}}","{{profile.company.legal_name}}","{{profile.scope.review_window}}","{{profile.company.security_contact}}","{{authorization_reference}}","{{emergency_contact}}"):self.assertIn(token,tokens)
class ProjectTimePlaceholderTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):self.isolated.stop()
    def test_testing_window_and_hours_come_from_the_project(self):
        from Cores.Services.projects import store,time_store
        project=store.create({"name":"Acme external 2026"})
        time_store.time_add(project["id"],{"started_at":"2026-12-01T09:00:00Z","minutes":150})
        with common_db.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,started_at,ended_at,project_uid) VALUES('j1','s','x','whoami','terminal','done','2026-12-01T10:00:00+00:00','',?)",(project["uid"],))
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,started_at,ended_at,project_uid) VALUES('j2','s','x','whoami','terminal','done','2026-12-04T10:00:00+00:00','',?)",(project["uid"],))
            con.commit()
        with mock.patch.object(time_store,"local_offset",return_value=0):
            values=export._placeholders({"title":"R"},{"project":{"uid":project["uid"],"name":project["name"]}},{},[])
        self.assertEqual(("2026-12-01 to 2026-12-04","2.5"),(values["project.testing_window"],values["project.hours"]))
        self.assertEqual("Window 2026-12-01 to 2026-12-04, 2.5 h",export.substitute("Window {{project.testing_window}}, {{project.hours}} h",values))
        tokens=[p["token"] for p in ReportsAPI().placeholders()]
        self.assertIn("{{project.testing_window}}",tokens);self.assertIn("{{project.hours}}",tokens)
        self.assertEqual("",export._placeholders({"title":"R"},{"project":{"name":"x"}},{},[])["project.hours"])
if __name__=="__main__":unittest.main()
