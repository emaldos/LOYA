import csv,io,json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import projects_api
from Cores.Services import ai_service,reports_service,security_service
from Cores.Services.projects import purple,store
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        purple.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
        self.project=store.create({"name":"Acme purple 2026","client":"Acme Ltd","code":"AC-7"})
        self.pid=self.project["id"]
    def tearDown(self):
        purple.forget()
        common_db.set_locked(False)
        self.iso.stop()
    def job(self,key,command,started="2026-12-01T10:00:00+00:00",project_uid=None):
        with store.connection() as con:
            con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,project_uid) VALUES(?,?,?,?,'terminal','done',0,?,?,?)",(key,"s1","job",command,started,started,project_uid or self.project["uid"]))
            con.commit()
    def three(self):
        purple.save(self.pid,{"technique_id":"T1110.003","command":"nxc smb 10.0.0.5 -u users.txt","expected":"4625 burst alert","outcome":"alerted","detection_source":"SIEM rule 114","blue_notes":"Fired after 4 min","target":"dc01","ran_at":"2026-12-01T10:00:00+00:00"})
        purple.save(self.pid,{"technique_id":"T1003.001","command":"procdump -ma lsass.exe","expected":"EDR block","outcome":"missed","ran_at":"2026-12-01T11:00:00+00:00"})
        purple.save(self.pid,{"technique_id":"t1059.001","command":"powershell -enc AAAA","expected":"Script block logging","ran_at":"2026-12-01T12:00:00+00:00"})
class RunTests(Base):
    def test_save_reads_the_technique_from_the_bundled_index(self):
        run=purple.save(self.pid,{"technique_id":"t1110.003","command":"nxc smb 10.0.0.5","expected":"4625 burst alert","outcome":"alerted","tactic":"credential access"})
        self.assertEqual(("T1110.003","Brute Force: Password Spraying","Credential Access","alerted","Alerted"),(run["technique_id"],run["technique_name"],run["tactic"],run["outcome"],run["outcome_label"]))
        self.assertEqual("https://attack.mitre.org/techniques/T1110/003",run["url"]);self.assertFalse(run["from_terminal"]);self.assertEqual("user",run["source"])
        self.assertIn("purple_run_saved",[row["event"] for row in security_service.list_audit_events(20)])
    def test_bad_input_is_refused(self):
        for payload in ({"technique_id":"brute force","command":"x"},{"technique_id":"T9999","command":"x"},{"technique_id":"T1110","command":"x","outcome":"maybe"},{"technique_id":"T1110"},{"technique_id":"T1110","command":"x","ran_at":"yesterday"},{"technique_id":"T1110","command":"x","history_kind":"job","history_ref":"nope"}):
            with self.assertRaises(ValueError,msg=str(payload)):purple.save(self.pid,payload)
        self.assertEqual(0,purple.list_runs(self.pid)["count"])
    def test_update_keeps_what_is_not_sent_and_delete(self):
        run=purple.save(self.pid,{"technique_id":"T1110","command":"hydra -l admin ssh://10.0.0.5","expected":"Failed logon alert"})
        self.assertEqual("pending",run["outcome"])
        changed=purple.save(self.pid,{"uid":run["uid"],"outcome":"blocked","blue_notes":"Account lockout after 5 tries"})
        self.assertEqual((run["uid"],"blocked","hydra -l admin ssh://10.0.0.5","Failed logon alert",run["ran_at"],run["created_at"]),(changed["uid"],changed["outcome"],changed["command"],changed["expected"],changed["ran_at"],changed["created_at"]))
        other=store.create({"name":"Other"})
        with self.assertRaises(ValueError):purple.save(other["id"],{"uid":run["uid"],"outcome":"missed"})
        self.assertTrue(purple.delete(run["uid"])["deleted"])
        with self.assertRaises(ValueError):purple.delete(run["uid"])
        self.assertIn("purple_run_deleted",[row["event"] for row in security_service.list_audit_events(20)])
    def test_run_links_to_the_terminal_history_of_the_project(self):
        self.job("j1","nmap -sV 10.0.0.5")
        self.job("j2","whoami","2026-12-01T11:00:00+00:00","pj_ffffffffffffffff")
        found=purple.history(self.pid)
        self.assertEqual([("job","j1","nmap -sV 10.0.0.5")],[(item["kind"],item["ref"],item["command"]) for item in found["items"]])
        self.assertEqual(0,purple.history(self.pid,"sqlmap")["count"])
        run=purple.save(self.pid,{"technique_id":"T1046","history_kind":"job","history_ref":"j1","expected":"Port scan alert"})
        self.assertEqual(("nmap -sV 10.0.0.5","2026-12-01T10:00:00+00:00",True,"job","j1"),(run["command"],run["ran_at"],run["from_terminal"],run["history_kind"],run["history_ref"]))
        with self.assertRaises(ValueError):purple.save(self.pid,{"technique_id":"T1046","history_kind":"job","history_ref":"j2"})
        listed=purple.list_runs(self.pid)["runs"][0]
        self.assertTrue(listed["history_found"])
        kept=purple.save(self.pid,{"uid":run["uid"],"outcome":"detected"})
        self.assertEqual("j1",kept["history_ref"])
        cleared=purple.save(self.pid,{"uid":run["uid"],"history_kind":"","history_ref":""})
        self.assertFalse(cleared["from_terminal"])
    def test_archived_project_is_read_only(self):
        from Cores.Services import archive_service
        archive_service.archive("projects",[self.pid])
        with self.assertRaises(ValueError):purple.save(self.pid,{"technique_id":"T1110","command":"x"})
class SummaryTests(Base):
    def test_summary_counts_and_coverage(self):
        self.three()
        purple.save(self.pid,{"technique_id":"T1003.001","command":"comsvcs minidump","expected":"EDR block","outcome":"blocked"})
        found=purple.list_runs(self.pid)["summary"]
        self.assertEqual((4,3,3),(found["runs"],found["reported"],found["techniques"]))
        self.assertEqual({"pending":1,"detected":0,"alerted":1,"blocked":1,"missed":1},found["counts"])
        self.assertEqual((67,67,33,33),(found["seen_percent"],found["alerted_percent"],found["blocked_percent"],found["missed_percent"]))
        self.assertEqual({"T1003.001":"partial","T1059.001":"pending","T1110.003":"covered"},{row["technique_id"]:row["coverage"] for row in found["by_technique"]})
        self.assertEqual({"covered":1,"partial":1,"gap":0,"pending":1},found["coverage"])
        tactics={row["tactic"]:row for row in found["by_tactic"]}
        self.assertEqual((3,2,67),(tactics["Credential Access"]["runs"],tactics["Credential Access"]["techniques"],tactics["Credential Access"]["seen_percent"]))
        self.assertEqual("gap",purple.coverage_of({"pending":0,"detected":0,"alerted":0,"blocked":0,"missed":2}))
    def test_empty_project(self):
        data=purple.list_runs(self.pid)
        self.assertEqual((0,0,[]),(data["count"],data["summary"]["seen_percent"],data["summary"]["by_tactic"]))
        self.assertEqual(["pending","detected","alerted","blocked","missed"],[item["id"] for item in data["outcomes"]])
        self.assertTrue(data["attack"]["available"])
        for export_format in ("csv","json","html"):
            with self.assertRaises(ValueError):purple.export(self.pid,export_format)
class ExportTests(Base):
    def test_csv_is_oldest_first_and_formula_safe(self):
        self.three()
        purple.save(self.pid,{"technique_id":"T1059","command":"=cmd|' /C calc'!A0","expected":"-x","ran_at":"2026-12-01T13:00:00+00:00"})
        data=purple.export(self.pid,"csv")
        rows=list(csv.reader(io.StringIO(data["content"])))
        self.assertEqual([label for _key,label in purple.EXPORT_COLUMNS],rows[0])
        self.assertEqual(["T1110.003","T1003.001","T1059.001","T1059"],[row[1] for row in rows[1:]])
        self.assertEqual("Alerted",rows[1][7]);self.assertEqual("SIEM rule 114",rows[1][8])
        self.assertTrue(rows[4][5].startswith("'="));self.assertTrue(rows[4][6].startswith("'-"))
        self.assertEqual(("csv","Acme_purple_2026_purple_team.csv",4),(data["format"],data["filename"],data["count"]))
    def test_json_holds_runs_and_summary(self):
        self.three()
        document=json.loads(purple.export(self.pid,"json")["content"])
        self.assertEqual(("loya-purple-team",1,"Acme purple 2026","AC-7"),(document["format"],document["version"],document["project"]["name"],document["project"]["code"]))
        self.assertEqual(3,len(document["runs"]));self.assertEqual("missed",document["runs"][1]["outcome"]);self.assertFalse(document["runs"][0]["from_terminal"])
        self.assertEqual(3,document["summary"]["runs"]);self.assertTrue(document["attack_version"])
    def test_secrets_are_masked_in_exports(self):
        purple.save(self.pid,{"technique_id":"T1110","command":"hydra -l admin -p 'Sup3rS3cret!' ssh://10.0.0.5","expected":"alert"})
        for export_format in ("csv","json","html"):self.assertNotIn("Sup3rS3cret!",purple.export(self.pid,export_format)["content"],export_format)
    def test_html_uses_the_report_export_and_escapes_markup(self):
        self.three()
        purple.save(self.pid,{"technique_id":"T1059.007","command":"<script>alert(1)</script>","expected":"<img src=x onerror=alert(2)>","blue_notes":"<b>bold</b>"})
        content=purple.export(self.pid,"html")["content"]
        self.assertIn("Purple team results: Acme purple 2026",content);self.assertIn("Purple team coverage summary",content);self.assertIn("Purple team technique runs",content)
        self.assertIn("Coverage by tactic",content);self.assertIn("T1110.003",content);self.assertIn("Brute Force: Password Spraying",content)
        self.assertNotIn("<script>alert(1)",content);self.assertNotIn("<img src=x",content);self.assertNotIn("<b>bold</b>",content)
        self.assertIn("&lt;script&gt;alert(1)",content)
    def test_pdf_is_written(self):
        self.three()
        path=os.path.join(self.dir,"purple.pdf")
        result=purple.export_pdf(self.pid,path)
        self.assertEqual(("pdf",3),(result["format"],result["count"]))
        with open(path,"rb") as handle:self.assertEqual(b"%PDF",handle.read(4))
    def test_section_can_be_added_to_a_linked_report(self):
        self.three()
        report=reports_service.create_report({"title":"Acme report"})
        with self.assertRaises(ValueError):purple.add_to_report(self.pid,report["uid"])
        store.link(self.pid,[{"kind":"report","ref":report["uid"]}])
        added=purple.add_to_report(self.pid,report["uid"])
        self.assertEqual("Purple team results",added["title"])
        section=[item for item in reports_service.get_report(report["id"])["sections"] if item["id"]==added["section_id"]][0]
        self.assertIn("<table",section["content"]);self.assertIn("T1003.001",section["content"]);self.assertIn("Coverage by technique",section["content"])
    def test_bridge_export_writes_the_file(self):
        self.three()
        api=projects_api.ProjectsAPI()
        folder=self.dir
        real=projects_api._bridge
        class Fake:
            @staticmethod
            def _save_dialog(window,label,extension,name):return os.path.join(folder,"out."+extension)
        projects_api._bridge=lambda:Fake
        try:
            self.assertEqual(3,api.purple_export(self.pid,"json")["count"])
            self.assertEqual(3,api.purple_export(self.pid,"pdf")["count"])
            with self.assertRaises(ValueError):api.purple_export(self.pid,"docx")
        finally:projects_api._bridge=real
        with open(os.path.join(folder,"out.json"),encoding="utf-8") as handle:self.assertEqual("loya-purple-team",json.load(handle)["format"])
        self.assertEqual(3,api.purple(self.pid)["count"]);self.assertTrue(api.purple_techniques("spraying")["results"])
        saved=api.purple_save(self.pid,{"technique_id":"T1110","command":"x","source":"ai"})
        self.assertEqual("user",saved["source"])
class McpToolTests(Base):
    def setUp(self):
        super().setUp()
        from Cores.Bridge import mcp_team_tasks_tools
        self.tools_module=mcp_team_tasks_tools
        mcp_team_tasks_tools.register_permissions()
        self.tools={};self.checks=[]
        tools=self.tools
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    tools[function.__name__]=(function,description);return function
                return wrap
        mcp_team_tasks_tools.register(Server(),lambda name,arguments,**extra:self.checks.append((name,arguments,extra)))
        self.real_decision=ai_service.tool_decision
        ai_service.tool_decision=lambda name:"allow"
    def tearDown(self):
        ai_service.tool_decision=self.real_decision
        super().tearDown()
    def test_tools_sit_in_the_read_and_edit_classes(self):
        self.assertEqual(["my_tasks_list","purple_runs_list","purple_run_record"],list(self.tools))
        self.assertEqual("projects_read",ai_service.permission_key("my_tasks_list"));self.assertEqual("projects_read",ai_service.permission_key("purple_runs_list"));self.assertEqual("projects_edit",ai_service.permission_key("purple_run_record"))
        with open(os.path.join(ROOT,"Cores","Bridge","mcp_server.py"),encoding="utf-8") as handle:self.assertIn("mcp_team_tasks_tools",handle.read())
    def test_denied_role_stops_the_record_before_anything_is_read(self):
        ai_service.tool_decision=lambda name:"deny"
        def refuse(name,arguments,**extra):raise PermissionError("denied")
        tools={}
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    tools[function.__name__]=function;return function
                return wrap
        self.tools_module.register(Server(),refuse)
        for call in (lambda:tools["purple_run_record"](self.pid,"T1110","x"),lambda:tools["purple_runs_list"](self.pid),lambda:tools["my_tasks_list"]()):
            with self.assertRaises(PermissionError):call()
        self.assertEqual(0,purple.list_runs(self.pid)["count"])
    def test_my_tasks_list(self):
        from Cores.Services.projects import assignments
        assignments.forget()
        task=store.task_add(self.pid,"Enumerate SMB shares")
        assignments.assign(self.pid,{"kind":"task","ref":task["id"],"due":"2026-12-20"})
        data=self.tools["my_tasks_list"][0]()
        self.assertEqual((1,1,"Enumerate SMB shares","You"),(data["count"],data["open"],data["tasks"][0]["title"],data["tasks"][0]["assigned_by"]))
        self.assertEqual("Acme purple 2026",data["tasks"][0]["project"]["name"])
        self.assertEqual("my_tasks_list",self.checks[0][0])
        self.assertEqual(0,self.tools["my_tasks_list"][0]("done")["count"])
    def test_record_and_list_runs(self):
        made=self.tools["purple_run_record"][0](self.pid,"t1110.003","nxc smb 10.0.0.5","4625 burst alert","alerted")
        self.assertEqual(("T1110.003","alerted","ai"),(made["run"]["technique_id"],made["run"]["outcome"],made["run"]["source"]))
        name,arguments,extra=self.checks[-1]
        self.assertEqual(("purple_run_record","Acme purple 2026","T1110.003"),(name,arguments["project"],arguments["technique_id"]));self.assertTrue(extra["shown"])
        listed=self.tools["purple_runs_list"][0](self.pid)
        self.assertEqual((1,1,"nxc smb 10.0.0.5"),(listed["count"],listed["summary"]["counts"]["alerted"],listed["runs"][0]["command"]))
        with self.assertRaises(ValueError):self.tools["purple_run_record"][0](self.pid,"nope","x")
    def test_terminal_history_stays_hidden_without_terminal_read(self):
        self.job("j1","nmap -sV 10.0.0.5")
        purple.save(self.pid,{"technique_id":"T1046","history_kind":"job","history_ref":"j1","expected":"Port scan alert"})
        project_tools=self.tools_module._project_tools
        real=project_tools.terminal_visible
        project_tools.terminal_visible=lambda:False
        try:
            self.assertEqual(project_tools.HIDDEN_COMMAND,self.tools["purple_runs_list"][0](self.pid)["runs"][0]["command"])
            with self.assertRaises(ValueError):self.tools["purple_run_record"][0](self.pid,"T1046",job_key="j1")
            project_tools.terminal_visible=lambda:True
            self.assertEqual("nmap -sV 10.0.0.5",self.tools["purple_runs_list"][0](self.pid)["runs"][0]["command"])
            linked=self.tools["purple_run_record"][0](self.pid,"T1046",expected="alert",job_key="j1")
            self.assertTrue(linked["run"]["from_terminal"])
        finally:project_tools.terminal_visible=real
    def test_project_of_another_workspace_is_refused(self):
        project_tools=self.tools_module._project_tools
        real=project_tools._active_workspace
        project_tools._active_workspace=lambda:"other-workspace"
        try:
            with self.assertRaises(ValueError):self.tools["purple_runs_list"][0](self.pid)
            with self.assertRaises(ValueError):self.tools["purple_run_record"][0](self.pid,"T1110","x")
        finally:project_tools._active_workspace=real
        self.assertEqual(0,purple.list_runs(self.pid)["count"])
if __name__=="__main__":unittest.main()
