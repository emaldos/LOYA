import os,sqlite3,sys,unittest
from datetime import datetime,timedelta,timezone
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import alerts_service as alerts
from Cores.Services import terminal_notify as notify
from Cores.Services import terminal_service as terminal
class NotifyCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.os_on=True
        patch=mock.patch.object(alerts,"_os_enabled",lambda:self.os_on);patch.start();self.addCleanup(patch.stop)
        self.sent=[]
        self.counter=0
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def send(self,title,message):self.sent.append((title,message))
    def job(self,command,seconds,exit_code=0,state=""):
        self.counter+=1
        key="job%d"%self.counter
        binding={"project_uid":"","target_id":"","target_name":""}
        with mock.patch.object(terminal,"session_binding",lambda session_id:binding),mock.patch.object(terminal,"_note_job_folder",lambda session_id:None):terminal.start_job(key,"s1",command)
        started=datetime.now(timezone.utc)-timedelta(seconds=seconds)
        con=sqlite3.connect(common_db.db_path());con.execute("UPDATE TerminalJobs SET started_at=? WHERE job_key=?",(started.isoformat(),key));con.commit();con.close()
        terminal.finish_job(key,exit_code,"",10,state)
        return key
    def old_notices(self,channel="app"):return [notice for notice in alerts.due(channel,None,False,True,False) if notice["kind"]=="job"]
class SettingsTests(NotifyCase):
    def test_default_is_on_at_thirty_seconds(self):
        settings=notify.get_settings()
        self.assertEqual((True,30),(settings["enabled"],settings["threshold_seconds"]))
    def test_settings_are_validated_and_kept(self):
        self.assertEqual((False,45),tuple(notify.update_settings({"enabled":False,"threshold_seconds":45})[key] for key in ("enabled","threshold_seconds")))
        self.assertEqual(45,notify.update_settings({"enabled":True})["threshold_seconds"])
        for bad in (1,0,-5,"soon",True,999999):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):notify.update_settings({"threshold_seconds":bad})
        with self.assertRaises(ValueError):notify.update_settings("on")
        self.assertEqual(120,alerts.get_settings()["threshold_seconds"])
class JobDoneTests(NotifyCase):
    def test_long_hidden_job_notifies_with_exit_code_and_duration(self):
        result=notify.job_done(self.job("nmap -sV 10.0.0.5",95),True,False,self.send)
        self.assertTrue(result["notify"],result)
        self.assertEqual("Job finished (exit 0) after 1m 35s: nmap -sV 10.0.0.5",result["message"])
        self.assertEqual(("success",True,"s1"),(result["level"],result["os_sent"],result["session_id"]))
        self.assertEqual([("LOYA NG",result["message"])],self.sent)
    def test_failed_job_is_an_error_notice(self):
        result=notify.job_done(self.job("nmap -sV 10.0.0.5",40,2),True,False,self.send)
        self.assertEqual(("error","Job failed (exit 2) after 40s: nmap -sV 10.0.0.5"),(result["level"],result["message"]))
    def test_short_visible_or_disabled_jobs_stay_silent(self):
        self.assertEqual("short",notify.job_done(self.job("nmap a",10),True,False,self.send)["reason"])
        self.assertEqual("visible",notify.job_done(self.job("nmap a",95),False,False,self.send)["reason"])
        notify.update_settings({"enabled":False})
        self.assertEqual("off",notify.job_done(self.job("nmap a",95),True,False,self.send)["reason"])
        self.assertEqual("no_job",notify.job_done("nope",True,False,self.send)["reason"])
        self.assertEqual([],self.sent)
    def test_cancelled_jobs_never_notify_here_or_from_the_older_poll(self):
        stopped=self.job("nmap a",400,130,"killed")
        interrupted=self.job("nmap b",400,130)
        self.assertEqual(2,len(self.old_notices()))
        self.assertEqual("cancelled",notify.job_done(stopped,True,False,self.send)["reason"])
        self.assertEqual("cancelled",notify.job_done(interrupted,True,True,self.send)["reason"])
        self.assertEqual([],self.sent)
        self.assertEqual([],self.old_notices())
        self.assertEqual([],self.old_notices("os"))
    def test_a_notified_job_is_not_announced_twice_by_the_older_poll(self):
        key=self.job("nmap a",400)
        self.assertEqual(1,len(self.old_notices()))
        self.assertTrue(notify.job_done(key,True,False,self.send)["notify"])
        self.assertEqual([],self.old_notices())
        self.assertEqual([],self.old_notices("os"))
    def test_os_notification_follows_the_os_switch(self):
        self.os_on=False
        result=notify.job_done(self.job("nmap a",95),True,False,self.send)
        self.assertEqual((True,False),(result["notify"],result["os_sent"]))
        self.assertEqual([],self.sent)
    def test_secrets_are_redacted_and_the_command_is_shortened(self):
        result=notify.job_done(self.job("curl -H 'Authorization: Bearer abcdefghijklmnopqrstuvwxyz0123456789' https://example.com/"+"a"*200,95),True,False,self.send)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz0123456789",result["message"])
        self.assertLessEqual(len(result["message"]),len("Job finished (exit 0) after 1m 35s: ")+alerts.LABEL_LIMIT)
if __name__=="__main__":unittest.main()
