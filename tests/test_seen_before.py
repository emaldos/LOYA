import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,doc_store,target_profiles
from Cores.Bridge import api as bridge_api
from Cores.Services import reports_service,search_service,seen_before
from Cores.Services.projects import store
NOW="2026-12-01T10:00:00+00:00"
SECRET="SeenBeforeSecret-77"
PERSON="Jane Roe jane.roe@example.org"
PORTS=[{"id":"port_aaaaaaaaaaaa","port":80,"protocol":"tcp","status":"open","service":"http","product":"Apache httpd","version":"2.4.49 (Unix)"},{"id":"port_bbbbbbbbbbbb","port":445,"protocol":"tcp","status":"open","service":"microsoft-ds","product":"","version":""},{"id":"port_cccccccccccc","port":22,"protocol":"tcp","status":"open","service":"ssh","product":"OpenSSH","version":"8.2p1 Ubuntu"},{"id":"port_dddddddddddd","port":9999,"protocol":"tcp","status":"open","service":"unknown","product":"","version":""}]
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
        reports_service.list_reports()
        search_service._load_cmds(None,True)
        self.workspace=target_profiles.active_profile_id()
        self.write_targets(self.workspace,[{"id":"tg_current","name":"Current host","profile":{"ports":PORTS}},{"id":"tg_past","name":"Past host","profile":{"ports":[]}}])
        self.current=store.create({"name":"Current engagement"})
        self.past=store.create({"name":"Past engagement"})
        store.link(self.current["id"],[{"kind":"target","ref":"tg_current"}])
        search_service.invalidate_search_index()
    def tearDown(self):
        store.wait_pending(5)
        common_db.set_locked(False)
        search_service.invalidate_search_index()
        self.iso.stop()
    def write_targets(self,workspace_id,rows):doc_store.write_json(target_profiles.profile_targets_json_path(workspace_id),rows)
    def report(self,title,project=None,workspace=None,archived=False):
        uid="rp_"+title.lower().replace(" ","_")
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO Reports(uid,title,status,profile_id,created_at,updated_at) VALUES(?,?,?,?,?,?)",(uid,title,"draft",self.workspace if workspace is None else workspace,NOW,NOW))
            report_id=cur.lastrowid
            if archived:cur.execute("UPDATE Reports SET archived_at=? WHERE id=?",(NOW,report_id))
            con.commit()
        if project:store.link(project["id"],[{"kind":"report","ref":uid}])
        return report_id
    def finding(self,report_id,title,**data):
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO ReportFindings(report_id,uid,position,title,severity,status,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(report_id,"fd_"+title.lower().replace(" ","_")[:40],0,title,data.pop("severity","high"),"open",json.dumps(data),NOW,NOW))
            con.commit()
            return cur.lastrowid
    def note(self,name,content="",tags="",group=""):
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",(name,group,tags,content,NOW,NOW))
            con.commit()
            return cur.lastrowid
    def command(self,name,command,tags=""):
        with store.connection() as con:
            cur=con.cursor()
            cur.execute("INSERT INTO CommandsNotes(note_name,category,sub_category,command,tags) VALUES(?,?,?,?,?)",(name,"Web","Apache",command,tags))
            con.commit()
            return cur.lastrowid
    def titles(self,result,kind=None):return [match["title"] for match in result["matches"] if kind is None or match["kind"]==kind]
class MatchTests(Base):
    def test_ranks_exact_then_product_then_service(self):
        past=self.report("Past report",self.past)
        self.finding(past,"Apache path traversal",description="<p>Apache httpd 2.4.49 allows path traversal (CVE-2021-41773)</p>",affected=[{"name":"web01","value":"10.0.0.5:80"}])
        self.finding(past,"Outdated web server",description="The Apache httpd banner shows an old build 2.4.490")
        self.finding(past,"Missing security headers",tags=["http"])
        self.finding(past,"Weak TLS ciphers",description="TLS 1.0 on the mail gateway")
        result=seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")
        self.assertEqual(["Apache path traversal","Outdated web server"],self.titles(result,"finding"))
        self.assertEqual([3,2],[match["tier"] for match in result["matches"]])
        self.assertEqual("Past engagement",result["matches"][0]["project"])
        self.assertEqual({"finding":2,"note":0,"command":0},result["counts"])
    def test_notes_and_commands_match_by_tag_tool_and_text(self):
        self.note("SMB enumeration checklist",content="<p>password: "+SECRET+"</p>",tags="smb, microsoft-ds")
        self.note("OpenSSH user enumeration",content="OpenSSH 8.2p1 leaks valid users through timing")
        self.note("Unrelated",content="nothing here")
        self.command("Apache version probe","curl -sI http://{IP}/ # apache httpd banner","apache")
        ssh=seen_before.for_service("tg_current","port_cccccccccccc")
        self.assertEqual(["OpenSSH user enumeration"],self.titles(ssh))
        self.assertEqual(3,ssh["matches"][0]["tier"])
        smb=seen_before.for_service("tg_current","port:port_bbbbbbbbbbbb")
        self.assertEqual(["SMB enumeration checklist"],self.titles(smb))
        self.assertEqual(1,smb["matches"][0]["tier"])
        self.assertNotIn(SECRET,json.dumps(smb))
        web=seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")
        self.assertEqual(["Apache version probe"],self.titles(web,"command"))
        self.assertEqual("CommandsNotes",web["matches"][0]["src"])
    def test_port_in_affected_assets_counts_as_service(self):
        past=self.report("Past report",self.past)
        self.finding(past,"SMB signing not required",affected=[{"name":"dc01","value":"10.0.0.9:445"}])
        self.finding(past,"Other host",affected=[{"name":"dc02","value":"10.0.0.445"}])
        self.assertEqual(["SMB signing not required"],self.titles(seen_before.for_service("tg_current","port:port_bbbbbbbbbbbb")))
    def test_skips_the_current_project_and_reports_on_this_target(self):
        own=self.report("Own report",self.current)
        self.finding(own,"Apache httpd in this engagement",description="Apache httpd 2.4.49")
        linked=self.report("Linked report")
        self.finding(linked,"Apache httpd on this very target",description="Apache httpd 2.4.49")
        with store.connection() as con:
            con.execute("INSERT INTO ReportTargets(report_id,uid,target_id,profile_id,name,snapshot,allowed_secret_keys,position,linked_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(linked,"rt_1","tg_current",self.workspace,"Current host","{}","[]",0,NOW,NOW))
            con.commit()
        note_id=self.note("Apache notes of this engagement",content="Apache httpd")
        store.link(self.current["id"],[{"kind":"note","ref":str(note_id)}])
        search_service.invalidate_search_index()
        self.assertEqual([],self.titles(seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")))
    def test_archive_and_osint_are_left_out(self):
        archived=self.report("Archived report",self.past,archived=True)
        self.finding(archived,"Apache httpd archived",description="Apache httpd 2.4.49")
        past=self.report("Past report",self.past)
        self.finding(past,"OSINT finding for "+PERSON,description="Apache httpd 2.4.49 "+PERSON,tags=["osint"],source={"kind":"osint","ref":"x"})
        self.finding(past,"Sourced from OSINT "+PERSON,description="Apache httpd 2.4.49",source={"kind":"osint","ref":"x"})
        self.note("People "+PERSON,content="Apache httpd",tags="osint")
        self.note("Leak "+PERSON,content="Apache httpd",group="OSINT/People")
        archived_note=self.note("Archived apache note",content="Apache httpd")
        with store.connection() as con:
            if "archived_at" in seen_before._columns(con.cursor(),"Notes"):con.execute("UPDATE Notes SET archived_at=? WHERE id=?",(NOW,archived_note))
            else:con.execute("DELETE FROM Notes WHERE id=?",(archived_note,))
            con.commit()
        result=seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")
        self.assertEqual(0,result["total"])
        self.assertNotIn("Jane",json.dumps(result))
    def test_generic_or_empty_service_has_no_matches(self):
        self.note("Unknown things",content="unknown service on 9999",tags="unknown")
        result=seen_before.for_service("tg_current","port:port_dddddddddddd")
        self.assertEqual((True,0,[]),(result["enabled"],result["total"],result["matches"]))
    def test_caps_the_list_and_reports_truncation(self):
        for number in range(seen_before.KIND_CAP+5):self.note(f"Apache note {number}",content="Apache httpd")
        result=seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")
        self.assertEqual(seen_before.KIND_CAP,len(result["matches"]))
        self.assertEqual(seen_before.KIND_CAP+5,result["total"])
        self.assertTrue(result["truncated"])
    def test_for_target_counts_each_port(self):
        self.note("OpenSSH hardening",content="OpenSSH")
        self.note("SMB relay",tags="microsoft-ds")
        self.note("SMB relay two",tags="microsoft-ds")
        self.assertEqual({"enabled":True,"all_workspaces":False,"ports":{"port_cccccccccccc":1,"port_bbbbbbbbbbbb":2}},seen_before.for_target("tg_current"))
    def test_unknown_target_or_port_is_refused(self):
        self.assertRaises(ValueError,seen_before.for_service,"tg_missing","port:port_aaaaaaaaaaaa")
        self.assertRaises(ValueError,seen_before.for_service,"tg_current","port:port_zzzzzzzzzzzz")
        self.assertRaises(ValueError,seen_before.for_target,"tg_missing")
class WorkspaceTests(Base):
    def other_workspace(self):
        created,_message,workspace_id=target_profiles.create_profile("Other client")
        self.assertTrue(created)
        return workspace_id
    def test_other_workspace_is_hidden_until_the_setting_allows_it(self):
        other=self.other_workspace()
        foreign=self.report("Foreign report",workspace=other)
        self.finding(foreign,"Apache httpd elsewhere",description="Apache httpd 2.4.49")
        self.assertEqual([],self.titles(seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")))
        self.assertTrue(seen_before.set_settings({"all_workspaces":True})["all_workspaces"])
        self.assertEqual(["Apache httpd elsewhere"],self.titles(seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")))
        self.assertFalse(seen_before.settings(other)["all_workspaces"])
    def test_switch_off_is_per_workspace_and_survives_a_rename(self):
        other=self.other_workspace()
        self.note("Apache note",content="Apache httpd")
        self.assertEqual({"workspace_id":self.workspace,"enabled":True,"all_workspaces":False},seen_before.settings())
        self.assertFalse(seen_before.set_settings({"enabled":False})["enabled"])
        self.assertEqual((False,0,[]),tuple(seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")[key] for key in ("enabled","total","matches")))
        self.assertEqual({"enabled":False,"all_workspaces":False,"ports":{}},seen_before.for_target("tg_current"))
        self.assertTrue(seen_before.settings(other)["enabled"])
        target_profiles.rename_profile(self.workspace,"Renamed")
        self.assertFalse(seen_before.settings()["enabled"])
        self.assertTrue(seen_before.set_settings({"enabled":True})["enabled"])
        self.assertEqual(1,seen_before.for_service("tg_current","port:port_aaaaaaaaaaaa")["total"])
class BridgeTests(Base):
    def test_bridge_is_read_refused_while_locked(self):
        self.note("Apache note",content="Apache httpd")
        api=bridge_api.SeenAPI()
        self.assertEqual(1,api.for_service("tg_current","port:port_aaaaaaaaaaaa")["total"])
        self.assertNotIn("seen",bridge_api._LOCK_OPEN)
        common_db.set_locked(True)
        try:
            for call in (lambda:api.for_service("tg_current","port:port_aaaaaaaaaaaa"),lambda:api.for_target("tg_current"),lambda:api.set_settings({"enabled":False})):self.assertRaises(ValueError,call)
        finally:common_db.set_locked(False)
if __name__=="__main__":unittest.main()
class SafeTitleTests(unittest.TestCase):
    def test_a_secret_in_a_title_is_masked(self):
        from Cores.Services import seen_before
        self.assertNotIn("S3cretPass",seen_before._safe_title("mysql -u root -pS3cretPass login"))
