import json,os,sqlite3,unittest
from datetime import datetime,timedelta,timezone
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,secret_keys,target_profiles
from Cores.Bridge import alerts_api
from Cores.Services import alerts_service as alerts
NOW=datetime(2026,12,2,10,0,0,tzinfo=timezone.utc)
def _iso(moment):return moment.isoformat()
class AlertsTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.con=sqlite3.connect(common_db.db_path())
        common_db.ensure_schema(self.con)
        self.workspace=target_profiles.active_profile_id()
        self.os_patch=mock.patch.object(alerts,"_os_enabled",lambda:self.os_on)
        self.os_on=True
        self.os_patch.start()
    def tearDown(self):
        self.os_patch.stop()
        self.con.close()
        self.iso.stop()
    def _project(self,name,status="active",start="",end="",archived=None,uid=None):
        uid=uid or "pj_"+format(abs(hash(name))%(16**16),"016x")
        cur=self.con.execute("INSERT INTO Projects(uid,workspace_id,name,status,start_date,end_date,created_at,updated_at,archived_at) VALUES(?,?,?,?,?,?,?,?,?)",(uid,self.workspace,name,status,start,end,_iso(NOW),_iso(NOW),archived))
        self.con.commit()
        return cur.lastrowid
    def _task(self,project_id,title,due,done=0):
        self.con.execute("INSERT INTO ProjectTasks(project_id,title,done,due,position,created_at) VALUES(?,?,?,?,0,?)",(project_id,title,done,due,_iso(NOW)))
        self.con.commit()
    def _job(self,key,label,seconds,state="done",code=0,ended=None,chain_id=None):
        ended=ended or NOW-timedelta(minutes=1)
        self.con.execute("INSERT INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,chain_id) VALUES(?,?,?,?,?,?,?,?,?,?)",(key,"s1",label,label,"terminal",state,code,_iso(ended-timedelta(seconds=seconds)),_iso(ended),chain_id))
        self.con.commit()
    def _chain(self,run_id,name,seconds,state="done"):
        ended=NOW-timedelta(minutes=2)
        self.con.execute("INSERT INTO ChainRuns(run_id,chain_name,mode,state,started_at,ended_at) VALUES(?,?,?,?,?,?)",(run_id,name,"run",state,_iso(ended-timedelta(seconds=seconds)),_iso(ended)))
        self.con.commit()
    def test_project_end_start_and_task_reminders_fire_once_per_channel(self):
        acme=self._project("ACME",end="2026-12-03")
        self._project("Globex",status="planned",start="2026-12-02")
        self._project("Later",end="2026-12-30")
        self._project("Finished",status="done",end="2026-12-02")
        self._project("Shelved",end="2026-12-02",archived=_iso(NOW))
        self._task(acme,"Send the scope",due="2026-12-02")
        self._task(acme,"Done already",due="2026-12-02",done=1)
        rows=alerts.due("app",NOW,jobs=False)
        messages=[row["message"] for row in rows]
        self.assertIn("Project 'ACME' ends tomorrow (2026-12-03)",messages)
        self.assertIn("Project 'Globex' starts today (2026-12-02)",messages)
        self.assertIn("Task 'Send the scope' in 'ACME' is due today (2026-12-02)",messages)
        self.assertEqual(3,len(rows),messages)
        self.assertEqual({"kind":"project","id":acme,"name":"ACME"},next(row for row in rows if row["message"].startswith("Project 'ACME'"))["place"])
        self.assertEqual([],alerts.due("app",NOW,jobs=False))
        self.assertEqual(3,len(alerts.due("os",NOW,jobs=False)))
    def test_a_redated_or_overdue_project_reminds_again(self):
        acme=self._project("ACME",end="2026-12-03")
        self.assertEqual(1,len(alerts.due("app",NOW,jobs=False)))
        self.con.execute("UPDATE Projects SET end_date='2026-12-02' WHERE id=?",(acme,));self.con.commit()
        self.assertEqual(["Project 'ACME' ends today (2026-12-02)"],[row["message"] for row in alerts.due("app",NOW,jobs=False)])
        later=NOW+timedelta(days=2)
        self.assertEqual(["Project 'ACME' ended 2 days ago (2026-12-02) and is not marked done"],[row["message"] for row in alerts.due("app",later,jobs=False)])
        self.assertEqual([],alerts.due("app",later,jobs=False))
    def test_many_due_tasks_of_one_project_show_as_one_notice(self):
        acme=self._project("ACME")
        for title,due in (("One","2026-12-01"),("Two","2026-11-30"),("Three","2026-12-02"),("Four","2026-12-03")):self._task(acme,title,due=due)
        globex=self._project("Globex")
        self._task(globex,"Solo","2026-12-02")
        rows=alerts.due("app",NOW,jobs=False)
        messages=[row["message"] for row in rows]
        self.assertIn("Project 'ACME': 2 tasks overdue and 2 tasks due soon",messages)
        self.assertIn("Task 'Solo' in 'Globex' is due today (2026-12-02)",messages)
        self.assertEqual(2,len(rows),messages)
        self.assertEqual({"kind":"project","id":acme,"name":"ACME","tab":"overview"},next(row for row in rows if row["message"].startswith("Project 'ACME'"))["place"])
        self.assertEqual([],alerts.due("app",NOW,jobs=False))
    def test_old_overdue_items_do_not_flood(self):
        self._project("Ancient",end="2025-01-01")
        self.assertEqual([],alerts.due("app",NOW,jobs=False))
    def test_reminder_text_is_one_safe_line(self):
        self._project("Bad‮\nname",end="2026-12-02")
        message=alerts.due("app",NOW,jobs=False)[0]["message"]
        self.assertNotIn("‮",message);self.assertNotIn("\n",message)
    def test_long_jobs_and_chains_notify_short_ones_do_not(self):
        self._job("k1","nmap -sV 10.0.0.5",600)
        self._job("k2","whoami",5)
        self._job("k3","hydra x",400,state="failed",code=1)
        self._job("k4","step one",900,chain_id="c1")
        self._job("k5","old scan",900,ended=NOW-timedelta(hours=3))
        self._chain("r1","Full recon",1200)
        self._chain("r2","Quick",3)
        rows=alerts.due("app",NOW,projects=False)
        messages=sorted(row["message"] for row in rows)
        self.assertEqual(sorted(["Job finished (exit 0) after 10m 0s: nmap -sV 10.0.0.5","Job failed (exit 1) after 6m 40s: hydra x","Chain 'Full recon' finished after 20m 0s"]),messages)
        self.assertEqual({"kind":"chain_run","id":"r1","name":"Full recon"},next(row for row in rows if row["kind"]=="chain")["place"])
        self.assertEqual("error",next(row for row in rows if "hydra" in row["message"])["level"])
        self.assertEqual([],alerts.due("app",NOW,projects=False))
    def test_threshold_setting_and_switch(self):
        self._job("k1","nmap -sV 10.0.0.5",90)
        self.assertEqual([],alerts.due("app",NOW,projects=False,mark=False))
        saved=alerts.update_settings({"threshold_seconds":60})
        self.assertEqual((True,60),(saved["enabled"],saved["threshold_seconds"]))
        self.assertEqual(1,len(alerts.due("app",NOW,projects=False,mark=False)))
        alerts.update_settings({"enabled":False})
        self.assertEqual([],alerts.due("app",NOW,projects=False,mark=False))
        for bad in (5,10**6,"x",True,None):
            with self.assertRaises(ValueError):alerts.update_settings({"threshold_seconds":bad})
        with open(os.path.join(common_db.data_dir(),"settings.json"),encoding="utf-8") as handle:stored=json.load(handle)
        self.assertEqual({"enabled":False,"threshold_seconds":60},stored["job_notifications"])
    def test_settings_keep_the_os_switch(self):
        with open(os.path.join(common_db.data_dir(),"settings.json"),"w",encoding="utf-8") as handle:json.dump({"notifications":{"os_enabled":True}},handle)
        alerts.update_settings({"threshold_seconds":300})
        with open(os.path.join(common_db.data_dir(),"settings.json"),encoding="utf-8") as handle:stored=json.load(handle)
        self.assertEqual({"os_enabled":True},stored["notifications"])
    def test_job_text_never_carries_a_secret(self):
        with open(target_profiles.profile_targets_json_path(),"w",encoding="utf-8") as handle:json.dump([{"id":"t1","name":"web","values":{"password":"Winter2024!"}}],handle)
        self._job("k1","hydra -p Winter2024! 10.0.0.5",600)
        self._job("k2","mysql --password=Hunter22 -h db",600)
        rows=alerts.due("app",NOW,projects=False)
        text=json.dumps(rows)
        self.assertNotIn("Winter2024!",text);self.assertNotIn("Hunter22",text)
        from Cores.Services import terminal_service
        with mock.patch.object(terminal_service,"stored_job_command",lambda text:text):
            self.assertEqual("hydra -p "+secret_keys.MASK+" 10.0.0.5",alerts.safe_label("hydra -p Winter2024! 10.0.0.5\nsecond line",[{"values":{"password":"Winter2024!"}}]))
    def test_poll_sends_os_toasts_only_in_the_background(self):
        self._project("ACME",end="2026-12-02")
        self._job("k1","nmap -sV 10.0.0.5",600)
        sent=[]
        result=alerts.poll(True,NOW,lambda title,message:sent.append(message))
        self.assertEqual(2,len(result["notices"]))
        self.assertEqual(["Project 'ACME' ends today (2026-12-02)"],sent)
        self._job("k2","ffuf -u x",600)
        sent.clear()
        result=alerts.poll(False,NOW,lambda title,message:sent.append(message))
        self.assertEqual(["Job finished (exit 0) after 10m 0s: ffuf -u x"],sent)
        self.assertEqual(1,len(result["notices"]))
    def test_poll_without_os_notifications_keeps_reminders_for_later(self):
        self.os_on=False
        self._project("ACME",end="2026-12-02")
        sent=[]
        alerts.poll(False,NOW,lambda title,message:sent.append(message))
        self.assertEqual([],sent)
        self.os_on=True
        alerts.poll(False,NOW,lambda title,message:sent.append(message))
        self.assertEqual(["Project 'ACME' ends today (2026-12-02)"],sent)
    def test_nothing_fires_while_locked(self):
        self._project("ACME",end="2026-12-02")
        with mock.patch.object(common_db,"db_locked",lambda *args:True):
            self.assertEqual([],alerts.due("app",NOW))
        self.assertEqual(1,len(alerts.due("app",NOW,jobs=False)))
    def test_bridge(self):
        api=alerts_api.AlertsAPI()
        self.assertIn("threshold_seconds",api.settings())
        self.assertEqual(300,api.save_settings({"threshold_seconds":300})["threshold_seconds"])
        with mock.patch.object(alerts,"poll",lambda focused:{"focused":focused}):
            self.assertEqual({"focused":False},api.poll(False))
            self.assertEqual({"focused":True},api.poll("yes"))
    def test_marks_table_is_created_lazily(self):
        alerts.due("app",NOW)
        names={row[0] for row in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        self.assertIn("AlertMarks",names)
    def test_texts(self):
        self.assertEqual(("today","tomorrow","yesterday","in 3 days","4 days ago"),tuple(alerts.days_text(n) for n in (0,1,-1,3,-4)))
        self.assertEqual(("59s","1m 1s","1h 1m"),tuple(alerts.duration_text(n) for n in (59,61,3700)))
if __name__=="__main__":unittest.main()
