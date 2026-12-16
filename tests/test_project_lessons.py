import os,sys,unittest
from datetime import date
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,recycle_bin
from Cores.Bridge import projects_api
from Cores.Services import work_export
from Cores.Services.ai_futures import registry
from Cores.Services.projects import engagement_calendar,lessons,store
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        lessons.forget()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):
        lessons.forget()
        common_db.set_locked(False)
        self.iso.stop()
    def project(self,name="Acme external 2026",**extra):return store.create(dict({"name":name,"client":"Acme Ltd"},**extra))
    def time(self,project,started,seconds):
        with store.connection() as con:
            con.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,operator,note,created_at) VALUES(?,?,?,?,'manual','','',?)",(project["id"],started,started,seconds,started))
            con.commit()
    def task(self,project,title,phase,done_at=""):
        task=store.task_add(project["id"],title,"",phase)
        if done_at:
            with store.connection() as con:
                con.execute("UPDATE ProjectTasks SET done=1,done_at=? WHERE id=?",(done_at,task["id"]))
                con.commit()
class LessonStoreTests(Base):
    def test_blank_view_before_anything_is_saved(self):
        view=lessons.get(self.project()["id"])
        self.assertFalse(view["recorded"]);self.assertEqual("",view["worked"])
        self.assertEqual(list(lessons.PHASE_KEYS),[row["phase"] for row in view["phase_time"]])
        self.assertEqual(0,view["total_seconds"])
    def test_save_and_read_back(self):
        project=self.project()
        saved=lessons.save(project["id"],{"worked":"Early recon call\nShared wordlists","not_worked":"VPN dropped","tools":"nuclei templates","phase_time":{"recon":7200,"reporting":"5400","bogus":99}})
        self.assertTrue(saved["recorded"]);self.assertEqual("Early recon call\nShared wordlists",saved["worked"])
        self.assertEqual({"recon":7200,"reporting":5400},{row["phase"]:row["seconds"] for row in saved["phase_time"] if row["seconds"]})
        self.assertEqual("3 h 30 min",saved["total_text"])
        again=lessons.save(project["id"],{"worked":"Changed"})
        self.assertEqual(saved["created_at"],again["created_at"]);self.assertEqual("",again["tools"]);self.assertEqual(0,again["total_seconds"])
    def test_empty_and_bad_input_is_refused(self):
        project=self.project()
        with self.assertRaises(ValueError):lessons.save(project["id"],{"worked":"   "})
        with self.assertRaises(ValueError):lessons.save(project["id"],{"worked":"x","phase_time":{"recon":"many"}})
        with self.assertRaises(ValueError):lessons.save(project["id"],{"worked":"x","phase_time":{"recon":-5}})
        with self.assertRaises(ValueError):lessons.save(999999,{"worked":"x"})
    def test_text_is_capped(self):
        saved=lessons.save(self.project()["id"],{"worked":"a"*(lessons.TEXT_MAX+50)})
        self.assertEqual(lessons.TEXT_MAX,len(saved["worked"]))
    def test_delete(self):
        project=self.project()
        lessons.save(project["id"],{"tools":"bloodhound"})
        self.assertEqual({"deleted":True},lessons.delete(project["id"]))
        self.assertFalse(lessons.get(project["id"])["recorded"])
        self.assertEqual({"deleted":False},lessons.delete(project["id"]))
class PhaseTimeTests(Base):
    def test_split_follows_the_open_phase(self):
        tasks=[("recon",1,"2026-03-02T12:00:00+00:00"),("recon",1,"2026-03-03T12:00:00+00:00"),("exploitation",1,"2026-03-05T12:00:00+00:00"),("reporting",0,"")]
        entries=[("2026-03-01T09:00:00+00:00",3600),("2026-03-03T09:00:00+00:00",1800),("2026-03-04T09:00:00+00:00",7200),("2026-03-06T09:00:00+00:00",600),("broken",50),("2026-03-06T09:00:00+00:00",0)]
        self.assertEqual({"recon":5400,"exploitation":7200,"reporting":600},lessons.phase_split(tasks,entries))
    def test_time_without_phases_is_unassigned(self):
        self.assertEqual({lessons.UNASSIGNED:900},lessons.phase_split([],[("2026-03-01T09:00:00",900)]))
        self.assertEqual({lessons.UNASSIGNED:60},lessons.phase_split([("recon",1,"2026-03-01T00:00:00+00:00")],[("2026-03-09T09:00:00+00:00",60)]))
    def test_suggestion_reads_the_project_time(self):
        project=self.project()
        self.task(project,"Enumerate hosts","recon","2026-03-02T12:00:00+00:00")
        self.task(project,"Write the report","reporting")
        self.time(project,"2026-03-01T09:00:00+00:00",3600);self.time(project,"2026-03-04T09:00:00+00:00",1800)
        view=lessons.get(project["id"])
        self.assertEqual({"recon":3600,"reporting":1800},{row["phase"]:row["seconds"] for row in view["suggestion"] if row["seconds"]})
        self.assertEqual(5400,view["tracked_seconds"]);self.assertEqual(0,view["total_seconds"])
class WorkspaceViewTests(Base):
    def test_list_and_search_across_projects(self):
        first=self.project("Acme external");second=self.project("Beta web app",client="Beta GmbH");self.project("Quiet one")
        lessons.save(first["id"],{"worked":"Password spraying window agreed early","tools":"kerbrute"})
        lessons.save(second["id"],{"not_worked":"Staging was unstable","phase_time":{"scanning":3600}})
        listed=lessons.list_all()
        self.assertEqual({"Acme external","Beta web app"},{item["project"]["name"] for item in listed["items"]});self.assertEqual(2,listed["count"])
        self.assertEqual(["Acme external"],[item["project"]["name"] for item in lessons.list_all("KERBRUTE")["items"]])
        self.assertEqual(["Beta web app"],[item["project"]["name"] for item in lessons.list_all("beta unstable")["items"]])
        self.assertEqual([],lessons.list_all("nothing matches this")["items"])
        self.assertEqual("1 h",lessons.list_all("staging")["items"][0]["total_text"])
    def test_other_workspaces_are_left_out_by_default(self):
        project=self.project()
        lessons.save(project["id"],{"worked":"x"})
        with store.connection() as con:
            con.execute("UPDATE Projects SET workspace_id='other' WHERE id=?",(project["id"],));con.commit()
        self.assertEqual(0,lessons.list_all()["count"]);self.assertEqual(1,lessons.list_all("",True)["count"])
    def test_long_text_becomes_a_snippet_near_the_match(self):
        project=self.project()
        lessons.save(project["id"],{"worked":"filler "*100+"needle here "+"tail "*100})
        text=lessons.list_all("needle")["items"][0]["worked"]
        self.assertIn("needle",text);self.assertLessEqual(len(text),lessons.SNIPPET_MAX+6)
class LifecycleTests(Base):
    def test_deleting_a_project_removes_its_lessons_and_the_bin_restores_them(self):
        project=self.project()
        lessons.save(project["id"],{"worked":"Keep me","phase_time":{"recon":60}})
        store.delete(project["id"])
        with lessons.connection() as con:self.assertEqual(0,con.execute("SELECT COUNT(*) FROM ProjectLessons").fetchone()[0])
        entry=next(item for item in recycle_bin.list_entries() if item["entity_type"]=="project")
        self.assertTrue(recycle_bin.restore_entry(entry["id"])[0])
        store.wait_pending()
        restored=next(item for item in store.list_projects() if item["uid"]==project["uid"])
        view=lessons.get(restored["id"])
        self.assertEqual("Keep me",view["worked"]);self.assertEqual(60,view["total_seconds"])
class PrivacyTests(Base):
    def test_lessons_never_reach_reports_or_project_files(self):
        for name in os.listdir(os.path.join(ROOT,"Cores","Services")):
            if not name.startswith("report") or not name.endswith(".py"):continue
            with open(os.path.join(ROOT,"Cores","Services",name),encoding="utf-8") as handle:source=handle.read()
            self.assertNotIn("ProjectLessons",source,name);self.assertNotIn("projects.lessons",source,name);self.assertNotIn("import lessons",source,name)
        for name in ("transfer.py","closeout.py","overview.py","activity.py"):
            with open(os.path.join(ROOT,"Cores","Services","projects",name),encoding="utf-8") as handle:self.assertNotIn("ProjectLessons",handle.read(),name)
    def test_closeout_record_has_no_lessons(self):
        from Cores.Services.projects import closeout
        project=self.project()
        lessons.save(project["id"],{"worked":"LESSON-MARK-771"})
        closeout.open_wizard(project["id"])
        self.assertNotIn("LESSON-MARK-771",closeout.record(project["id"])["content"])
    def test_tables_are_excluded_from_ai_and_kept_out_of_work_exports(self):
        for table in ("ProjectLessons","ProjectBlueprints"):
            self.assertEqual(registry.EXCLUDED,registry.decision("db:"+table).classification)
            self.assertEqual(work_export.MACHINE,work_export.CLASSIFICATION["db:"+table]["class"]);self.assertNotIn(table,work_export.CONTENT_TABLES)
class BridgeTests(Base):
    def test_bridge_round_trip(self):
        api=projects_api.ProjectsAPI()
        project=self.project()
        self.assertTrue(api.lessons_save(project["id"],{"tools":"ffuf"})["recorded"])
        self.assertEqual("ffuf",api.lessons_get(project["id"])["tools"])
        self.assertEqual(1,api.lessons_list("ffuf")["count"])
        self.assertEqual({"deleted":True},api.lessons_delete(project["id"]))
        self.assertIn("items",api.calendar("2026-03-01","2026-03-31"))
class CalendarTests(Base):
    def items(self,start="2026-03-01",end="2026-04-30",**extra):return engagement_calendar.items(start,end,today=date(2026,3,10),**extra)
    def kinds(self,data):return [(item["kind"],item["date"]) for item in data["items"]]
    def test_project_dates(self):
        project=self.project(start_date="2026-03-05",end_date="2026-03-20",status="planned")
        data=self.items()
        self.assertEqual([("project_start","2026-03-05"),("project_end","2026-03-20")],self.kinds(data))
        start,end=data["items"]
        self.assertEqual(project["id"],start["project"]["id"]);self.assertEqual({"kind":"project","project_id":project["id"],"tab":"overview"},start["open"])
        self.assertEqual([1,0],start["reminders"]);self.assertEqual([7,1,0],end["reminders"]);self.assertFalse(start["done"])
        store.set_status(project["id"],"active")
        self.assertEqual(([],False),(self.items()["items"][0]["reminders"],self.items()["items"][0]["done"]))
        store.set_status(project["id"],"done")
        self.assertEqual([(True,[]),(True,[])],[(item["done"],item["reminders"]) for item in self.items()["items"]])
        self.assertEqual("2026-03-10",data["today"])
        self.assertEqual([],self.items("2026-05-01","2026-05-31")["items"])
    def test_archived_and_other_workspace_projects_are_left_out(self):
        project=self.project(start_date="2026-03-05")
        with store.connection() as con:
            con.execute("UPDATE Projects SET workspace_id='other' WHERE id=?",(project["id"],));con.commit()
        self.assertEqual([],self.items()["items"]);self.assertEqual(1,len(self.items(all_workspaces=True)["items"]))
        with store.connection() as con:
            con.execute("UPDATE Projects SET archived_at='2026-03-06' WHERE id=?",(project["id"],));con.commit()
        self.assertEqual([],self.items(all_workspaces=True)["items"])
    def test_window_spans_merge_following_days(self):
        spans=engagement_calendar.window_spans(["mon","tue","wed","thu","fri"],date(2026,3,3),None,date(2026,3,1),date(2026,3,15))
        self.assertEqual([(date(2026,3,3),date(2026,3,6)),(date(2026,3,9),date(2026,3,13))],spans)
        self.assertEqual([(date(2026,3,1),date(2026,3,4))],engagement_calendar.window_spans([],None,date(2026,3,4),date(2026,3,1),date(2026,3,15)))
    def test_test_windows_of_a_project(self):
        from Cores.Services.scope import store as scope_store
        project=self.project(start_date="2026-03-02",end_date="2026-03-13")
        scope_store.save("project",project["uid"],{"windows":[{"days":["mon","tue","wed","thu","fri"],"start_time":"09:00","end_time":"18:00"}]})
        windows=[item for item in self.items()["items"] if item["kind"]=="window"]
        self.assertEqual([("2026-03-02","2026-03-06"),("2026-03-09","2026-03-13")],[(item["date"],item["end_date"]) for item in windows])
        self.assertEqual("Test window 09:00 to 18:00",windows[0]["title"]);self.assertEqual("details",windows[0]["open"]["tab"])
    def test_report_milestones(self):
        import json
        project=self.project()
        with store.connection() as con:
            con.execute("INSERT INTO Reports(uid,title,status,meta,created_at,updated_at) VALUES('rp_1','Acme report','draft',?,'2026-03-01','2026-03-01')",(json.dumps({"schedule":{"milestones":[{"id":"m1","key":"draft","label":"Draft to client","date":"2026-03-18","time":"10:00","remind":[{"days_before":2}]},{"id":"m2","key":"final","label":"Final","date":"2026-07-01"}]}}),))
            report_id=con.execute("SELECT id FROM Reports WHERE uid='rp_1'").fetchone()[0]
            con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,'report','rp_1','',0,'2026-03-01','user')",(project["id"],));con.commit()
        found=[item for item in self.items()["items"] if item["kind"]=="milestone"]
        self.assertEqual(1,len(found))
        self.assertEqual(("Draft to client","Acme report","10:00",[2]),(found[0]["title"],found[0]["detail"],found[0]["time"],found[0]["reminders"]))
        self.assertEqual({"kind":"report","report_id":report_id},found[0]["open"]);self.assertEqual(project["id"],found[0]["project"]["id"])
    def test_schedule_next_runs_use_the_local_day(self):
        from Cores.Services import run_schedules
        project=self.project()
        with run_schedules.connection() as con:
            con.execute("INSERT INTO RunSchedules(uid,name,kind,project_uid,workspace_id,spec,enabled,next_run_at,created_at,updated_at) VALUES('rs_1','Nightly sweep','chain',?,?,'{}',1,'2026-03-11T22:30:00+00:00','x','x')",(project["uid"],store.active_workspace_id()))
            con.execute("INSERT INTO RunSchedules(uid,name,kind,project_uid,workspace_id,spec,enabled,next_run_at,created_at,updated_at) VALUES('rs_2','Paused','chain','',?,'{}',0,'2026-03-11T22:30:00+00:00','x','x')",(store.active_workspace_id(),));con.commit()
        found=[item for item in self.items(tz_offset=-240)["items"] if item["kind"]=="schedule"]
        self.assertEqual([("Nightly sweep","2026-03-12","02:30")],[(item["title"],item["date"],item["time"]) for item in found])
        self.assertEqual("22:30",[item for item in self.items()["items"] if item["kind"]=="schedule"][0]["time"])
    def test_osint_authorization_and_retention_dates(self):
        from Cores.Services.osint import model as osint_model
        project=self.project(end_date="2026-03-20")
        with osint_model.connection() as con:
            con.execute("INSERT INTO OsintAuthorizations(workspace_id,target_id,project_uid,reference,valid_until,recorded_at) VALUES(?,?,?,?,?,?)",(store.active_workspace_id(),"t1",project["uid"],"SOW 12","2026-03-25","2026-03-01"));con.commit()
        data=engagement_calendar.items("2026-03-01","2026-12-31",today=date(2026,3,10))
        found={item["kind"]:item for item in data["items"]}
        self.assertEqual("2026-03-25",found["authorization"]["date"]);self.assertEqual("SOW 12",found["authorization"]["detail"])
        days=engagement_calendar._retention_days()
        if days is not None:
            from datetime import timedelta
            self.assertEqual((date(2026,3,20)+timedelta(days=int(days))).isoformat(),found["retention"]["date"]);self.assertEqual([7,0],found["retention"]["reminders"])
    def test_range_is_cleaned(self):
        first,last=engagement_calendar.clean_range("2026-05-01","2026-03-01")
        self.assertEqual((date(2026,3,1),date(2026,5,1)),(first,last))
        first,last=engagement_calendar.clean_range("2020-01-01","2030-01-01")
        self.assertEqual(engagement_calendar.RANGE_DAYS_MAX,(last-first).days)
        first,last=engagement_calendar.clean_range("bad","",date(2026,3,10))
        self.assertEqual(date(2026,2,7),first)
if __name__=="__main__":unittest.main()
