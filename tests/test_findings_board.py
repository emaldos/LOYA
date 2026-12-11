import os,sys,shutil,sqlite3,subprocess,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import reports_service as reports
from Cores.Services import report_board as board
from Cores.Services import report_workflow as workflow
from Cores.Services import security_service as security
from Cores.Bridge.reports_api import ReportsAPI
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNNER=os.path.join(ROOT,"tests","js","findings_board.js")
HOSTILE='<img src=x onerror="alert(1)">'
class WorkflowRulesTest(unittest.TestCase):
    def test_columns_and_transitions_are_closed_sets(self):
        self.assertEqual(workflow.COLUMNS,("new","confirmed","reported","retest","fixed"))
        self.assertEqual(set(workflow.TRANSITIONS),set(workflow.COLUMNS))
        for source,targets in workflow.TRANSITIONS.items():
            self.assertNotIn(source,targets)
            self.assertTrue(set(targets)<=set(workflow.COLUMNS))
    def test_status_maps_to_a_column(self):
        cases=[({"status":"open"},"","new"),({"status":"open"},"final","reported"),({"status":"open","workflow_stage":"confirmed"},"final","confirmed"),({"status":"open","workflow_stage":"reported"},"","reported"),
            ({"status":"open","workflow_stage":HOSTILE},"","new"),({"status":"open","retest_status":"not_fixed"},"","reported"),({"status":"open","retest_status":"partially_fixed"},"","reported"),({"status":"open","retest_of":"abc"},"","reported"),
            ({"status":"retest","workflow_stage":"new"},"","retest"),({"status":"fixed","workflow_stage":"new"},"","fixed"),({"status":"accepted"},"","reported")]
        for finding,report_status,expected in cases:self.assertEqual(workflow.column_of(finding,report_status),expected,finding)
    def test_allowed_moves(self):
        allowed={(source,target) for source in workflow.COLUMNS for target in workflow.COLUMNS if workflow.allowed(source,target)}
        self.assertEqual(allowed,{("new","confirmed"),("new","reported"),("confirmed","new"),("confirmed","reported"),("reported","confirmed"),("reported","retest"),("reported","fixed"),("retest","reported"),("retest","fixed"),("fixed","reported"),("fixed","retest")})
        self.assertFalse(workflow.allowed("new","new"))
        self.assertFalse(workflow.allowed(HOSTILE,"new"))
        self.assertIn("Allowed: Confirmed, Reported",workflow.refusal("new","fixed"))
    def test_unknown_columns_and_results_are_refused(self):
        for value in (HOSTILE,"","done",None,7,["new"],{"id":"new"}):
            with self.assertRaises(ValueError):workflow.column(value)
        self.assertEqual(workflow.column(" Fixed "),"fixed")
        self.assertEqual(workflow.reopen_result("","retest","reported"),"not_fixed")
        self.assertEqual(workflow.reopen_result("partially_fixed","retest","reported"),"partially_fixed")
        self.assertEqual(workflow.reopen_result(None,"new","confirmed"),"")
        for value,source,target in ((HOSTILE,"retest","reported"),("fixed","retest","reported"),("not_fixed","new","confirmed"),("partially_fixed","fixed","reported")):
            with self.assertRaises(ValueError):workflow.reopen_result(value,source,target)
    def test_history_keeps_only_known_shapes_and_the_newest_entries(self):
        rows=[{"at":"2026-12-01T10:00:00+00:00","by":"Ana","from":"new","to":"confirmed"},{"from":HOSTILE,"to":"fixed"},"text",None,{"at":HOSTILE*40,"by":"x"*500,"source":HOSTILE,"from":"retest","to":"reported","result":HOSTILE}]
        clean=workflow.history(rows)
        self.assertEqual(len(clean),2)
        self.assertEqual(clean[0],{"at":"2026-12-01T10:00:00+00:00","by":"Ana","source":"user","from":"new","to":"confirmed","result":"","action":"move","count":0})
        self.assertEqual(workflow.history([dict(rows[0],action="merge",count=3),dict(rows[0],action=HOSTILE,count=HOSTILE)])[0]["action"],"merge")
        self.assertEqual((len(clean[1]["at"]),len(clean[1]["by"]),clean[1]["source"],clean[1]["result"]),(workflow.STAMP_MAX,workflow.ACTOR_MAX,"user",""))
        self.assertEqual(len(workflow.history([rows[0]]*200)),workflow.HISTORY_MAX)
        self.assertEqual(workflow.history(HOSTILE),[])
class FindingsBoardTest(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.api=ReportsAPI()
        self.events=[]
        self._log=security.log_audit_event
        security.log_audit_event=lambda event,detail="",success=True:self.events.append((event,detail,success))
        self.report=self.api.create({"title":"Web test"})
        self.final=self.api.create({"title":"Old test","status":"final"})
    def tearDown(self):
        security.log_audit_event=self._log
        common_db.set_locked(False)
        self.isolated.stop()
    def _finding(self,title="SQL injection",report=None,**fields):
        return self.api.finding_add((report or self.report)["id"],dict({"title":title,"severity":"high"},**fields))
    def _card(self,finding_id):
        return next(card for card in self.api.board()["cards"] if card["id"]==finding_id)
    def _column(self,finding_id):return self._card(finding_id)["column"]
    def _legacy(self,finding_id):
        con=sqlite3.connect(common_db.db_path())
        con.execute("UPDATE ReportFindings SET data='{}' WHERE id=?",(finding_id,));con.commit();con.close()
    def test_a_new_finding_starts_in_new_and_older_data_follows_the_report(self):
        fresh=self._finding("Fresh",report=self.final)
        older=self._finding("Older",report=self.final)
        draft=self._finding("Draft")
        self._legacy(older["id"]);self._legacy(draft["id"])
        self.assertEqual(self.api.finding_get(fresh["id"])["workflow_stage"],"new")
        self.assertEqual((self._column(fresh["id"]),self._column(older["id"]),self._column(draft["id"])),("new","reported","new"))
    def test_board_lists_cards_of_every_report_with_columns_and_counts(self):
        first=self._finding(cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",affected=["web01","10.0.0.5"],tags=["web"],evidence=[{"asset_uid":"asset-123456","caption":"shot"}])
        second=self._finding("Old TLS",report=self.final,severity="low")
        self._legacy(second["id"])
        third=self._finding("In retest",status="retest")
        fourth=self._finding("Done",status="fixed")
        fifth=self._finding("Risk",status="accepted")
        data=self.api.board()
        self.assertEqual([column["id"] for column in data["columns"]],list(workflow.COLUMNS))
        self.assertEqual(data["transitions"]["new"],["confirmed","reported"])
        cards={card["id"]:card for card in data["cards"]}
        self.assertEqual({key:cards[item["id"]]["column"] for key,item in (("first",first),("second",second),("third",third),("fourth",fourth),("fifth",fifth))},{"first":"new","second":"reported","third":"retest","fourth":"fixed","fifth":"reported"})
        self.assertEqual(data["counts"],{"new":1,"confirmed":0,"reported":2,"retest":1,"fixed":1})
        card=cards[first["id"]]
        self.assertEqual((card["title"],card["severity"],card["cvss_score"],card["report_title"],card["targets"],card["tags"],card["evidence_count"],card["accepted"]),("SQL injection","high",9.8,"Web test",["web01","10.0.0.5"],["web"],1,False))
        self.assertTrue(cards[fifth["id"]]["accepted"])
        self.assertEqual({report["title"] for report in data["reports"]},{"Web test","Old test"})
        self.assertNotIn("description",card)
        self.assertIs(data["truncated"],False)
    def test_hostile_text_stays_plain_data(self):
        finding=self._finding(HOSTILE,affected=[HOSTILE],tags=[HOSTILE],description="<p>"+HOSTILE+"</p>")
        card=self._card(finding["id"])
        self.assertEqual(card["title"],HOSTILE)
        self.assertEqual(card["targets"],[HOSTILE])
    def test_archived_reports_are_left_out_and_cannot_be_moved(self):
        finding=self._finding()
        con=sqlite3.connect(common_db.db_path())
        con.execute("UPDATE Reports SET archived_at='2026-12-01T00:00:00+00:00' WHERE id=?",(self.report["id"],));con.commit();con.close()
        self.assertEqual([card for card in self.api.board()["cards"] if card["id"]==finding["id"]],[])
        with self.assertRaises(ValueError):self.api.board_move([finding["id"]],"confirmed")
    def test_board_filter_is_validated(self):
        for value in (HOSTILE,"x"*65,["a"],{"uid":"a"},7):
            with self.assertRaises(ValueError):self.api.board({"project_uid":value})
        with self.assertRaises(ValueError):self.api.board("all")
        self._finding()
        self.assertEqual(self.api.board({"project_uid":"nothing-linked"})["cards"],[])
        self.assertEqual(len(self.api.board({"project_uid":""})["cards"]),1)
    def test_project_filter_keeps_only_linked_reports(self):
        from Cores.Services.projects import store
        project=store.create({"name":"ACME"})
        store.link(project["id"],[{"kind":"report","ref":self.report["uid"],"label":"Web test"}])
        inside=self._finding();self._finding("Other",report=self.final)
        data=self.api.board({"project_uid":project["uid"]})
        self.assertEqual([card["id"] for card in data["cards"]],[inside["id"]])
        self.assertEqual(data["cards"][0]["project_uid"],project["uid"])
        self.assertEqual([chip["uid"] for chip in data["projects"]],[project["uid"]])
        self.assertEqual([chip["uid"] for chip in self.api.board()["projects"]],[project["uid"]])
    def test_walk_through_the_whole_workflow(self):
        finding=self._finding()
        fid=finding["id"]
        self.assertEqual(self.api.board_move([fid],"confirmed")["moved"][0]["from"],"new")
        self.assertEqual((self._column(fid),self.api.finding_get(fid)["status"]),("confirmed","open"))
        self.api.board_move([fid],"reported")
        self.assertEqual(self._column(fid),"reported")
        self.api.board_move([fid],"retest")
        stored=self.api.finding_get(fid)
        self.assertEqual((stored["status"],stored["retest_status"],stored["retest_date"],stored["original_status"]),("retest","not_tested","","open"))
        self.api.board_move([fid],"reported",{"result":"partially_fixed"})
        stored=self.api.finding_get(fid)
        self.assertEqual((stored["status"],stored["retest_status"],self._column(fid)),("open","partially_fixed","reported"))
        self.assertRegex(stored["retest_date"],r"^\d{4}-\d{2}-\d{2}$")
        self.api.board_move([fid],"retest")
        self.api.board_move([fid],"fixed")
        stored=self.api.finding_get(fid)
        self.assertEqual((stored["status"],stored["retest_status"],self._column(fid)),("fixed","fixed","fixed"))
        self.assertRegex(stored["retest_date"],r"^\d{4}-\d{2}-\d{2}$")
        self.api.board_move([fid],"reported")
        stored=self.api.finding_get(fid)
        self.assertEqual((stored["status"],stored["retest_status"],self._column(fid)),("open","not_fixed","reported"))
        self.assertEqual([(entry["from"],entry["to"],entry["result"]) for entry in stored["workflow_history"]],[("new","confirmed",""),("confirmed","reported",""),("reported","retest",""),("retest","reported","partially_fixed"),("reported","retest",""),("retest","fixed",""),("fixed","reported","not_fixed")])
    def test_refused_moves_change_nothing(self):
        finding=self._finding()
        fid=finding["id"]
        before=self.api.finding_get(fid)
        for column in ("retest","fixed","new",HOSTILE,"",None,7):
            with self.assertRaises(ValueError):self.api.board_move([fid],column)
        for ids in ([],None,"1",[0],[-1],[True],["1"],[1.5],[fid,HOSTILE],{"id":fid},list(range(1,board.MOVE_LIMIT+2))):
            with self.assertRaises(ValueError):self.api.board_move(ids,"confirmed")
        for options in ("x",[1],{"result":HOSTILE},{"result":"not_fixed"},{"result":7},{"source":HOSTILE},{"source":7}):
            with self.assertRaises(ValueError):self.api.board_move([fid],"confirmed",options)
        with self.assertRaises(ValueError):self.api.board_move([999999],"confirmed")
        self.assertEqual(self.api.finding_get(fid),before)
        self.assertEqual(self.events,[])
    def test_every_move_records_who_and_when_and_an_audit_event_without_content(self):
        finding=self._finding("Secret title "+HOSTILE)
        done=self.api.board_move([finding["id"]],"confirmed")
        entry=self.api.board_history(finding["id"])["entries"][0]
        self.assertEqual((entry["by"],entry["source"],entry["from"],entry["to"]),("Operator","user","new","confirmed"))
        self.assertRegex(entry["at"],r"^\d{4}-\d{2}-\d{2}T")
        self.assertEqual(done["moved"][0]["last_move"]["by"],"Operator")
        self.assertEqual(self._card(finding["id"])["last_move"]["to"],"confirmed")
        self.assertEqual(len(self.events),1)
        event,detail,success=self.events[0]
        self.assertEqual((event,success),("finding_board_move",True))
        self.assertIn(finding["uid"],detail);self.assertIn(self.report["uid"],detail)
        self.assertNotIn("Secret",detail);self.assertNotIn("<img",detail)
    def test_bulk_move_applies_the_allowed_ones_and_names_the_rest(self):
        fresh=[self._finding(f"Finding {index}") for index in range(4)]
        retest=self._finding("Waiting",status="retest")
        done=self.api.board_move([item["id"] for item in fresh]+[retest["id"],424242],"confirmed")
        self.assertEqual([item["id"] for item in done["moved"]],[item["id"] for item in fresh])
        self.assertEqual({item["id"] for item in done["skipped"]},{retest["id"],424242})
        self.assertIn("cannot move",next(item["reason"] for item in done["skipped"] if item["id"]==retest["id"]))
        self.assertEqual(self.api.board()["counts"],{"new":0,"confirmed":4,"reported":0,"retest":1,"fixed":0})
        self.assertEqual(len(self.events),1)
        self.assertIn("4 findings to confirmed",self.events[0][1])
    def test_accepted_risk_can_be_taken_back_into_the_flow(self):
        finding=self._finding(status="accepted")
        self.api.board_move([finding["id"]],"confirmed")
        self.assertEqual((self.api.finding_get(finding["id"])["status"],self._column(finding["id"])),("open","confirmed"))
    def test_the_editor_cannot_set_the_stage_or_forge_history(self):
        finding=self._finding()
        self.api.board_move([finding["id"]],"confirmed")
        changed=self.api.finding_update(finding["id"],{"workflow_stage":"reported","workflow_history":[{"from":"new","to":"fixed","by":"Mallory"}],"title":"Renamed"})
        self.assertEqual((changed["workflow_stage"],len(changed["workflow_history"]),changed["workflow_history"][0]["by"]),("confirmed",1,"Operator"))
    def test_status_set_in_the_editor_keeps_the_board_coherent(self):
        finding=self._finding()
        self.api.board_move([finding["id"]],"confirmed")
        self.api.finding_update(finding["id"],{"status":"fixed"})
        self.assertEqual(self._column(finding["id"]),"fixed")
        self.api.finding_update(finding["id"],{"status":"open"})
        self.assertEqual(self._column(finding["id"]),"reported")
        self.api.finding_update(finding["id"],{"retest_status":"not_tested"})
        self.assertEqual(self._column(finding["id"]),"retest")
        self.api.findings_bulk(self.report["id"],[finding["id"]],{"status":"fixed"})
        self.assertEqual(self._column(finding["id"]),"fixed")
    def test_retest_report_starts_without_the_old_history(self):
        finding=self._finding()
        self.api.board_move([finding["id"]],"reported")
        retest=self.api.start_retest(self.report["id"])
        copy=retest["findings"][0]
        self.assertEqual((copy["status"],copy["workflow_history"],self._column(copy["id"])),("retest",[],"retest"))
        self.api.board_move([copy["id"]],"fixed")
        self.assertEqual(self.api.finding_get(copy["id"])["retest_status"],"fixed")
        self.assertEqual(self._column(finding["id"]),"reported")
    def test_stage_survives_a_version_restore_and_a_duplicate(self):
        finding=self._finding()
        self.api.board_move([finding["id"]],"confirmed")
        version=self.api.version_create(self.report["id"],"before")
        self.api.board_move([finding["id"]],"reported")
        restored=self.api.version_restore(self.report["id"],version["id"] if isinstance(version,dict) else self.api.versions(self.report["id"])[0]["id"])
        self.assertEqual(self._column(restored["findings"][0]["id"]),"confirmed")
        copy=self.api.duplicate(self.report["id"])
        self.assertEqual(self._column(copy["findings"][0]["id"]),"confirmed")
    def test_older_finding_data_without_the_new_keys_still_loads(self):
        finding=self._finding()
        con=sqlite3.connect(common_db.db_path())
        con.execute("UPDATE ReportFindings SET data=? WHERE id=?",('{"workflow_stage":7,"workflow_history":"x","tags":["a"]}',finding["id"]));con.commit();con.close()
        stored=self.api.finding_get(finding["id"])
        self.assertEqual((stored["workflow_stage"],stored["workflow_history"],stored["tags"]),("",[],["a"]))
        self.assertEqual(self._column(finding["id"]),"new")
    def test_board_stays_quick_with_hundreds_of_findings(self):
        import time
        for index in range(400):self._finding(f"Finding {index}",description="<p>"+"x"*2000+"</p>")
        started=time.perf_counter()
        data=self.api.board()
        self.assertEqual(len(data["cards"]),400)
        self.assertLess(time.perf_counter()-started,3)
    @unittest.skipUnless(shutil.which("node"),"needs node")
    def test_board_logic_runner_passes(self):
        done=subprocess.run(["node",RUNNER],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",timeout=120)
        self.assertEqual(done.returncode,0,done.stdout+done.stderr)
        self.assertIn(", 0 failed",done.stdout)
if __name__=="__main__":unittest.main()
