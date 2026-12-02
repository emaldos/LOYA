import threading,unittest
from datetime import datetime,timedelta,timezone
from unittest import mock
from _run_schedule_fixture import NOW,FakeGate,ScheduleCase,install_gate
from Cores import common_db
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import terminal_service as terminal
def local(year,month,day,hour,minute):return datetime(year,month,day,hour,minute).astimezone().astimezone(timezone.utc)
class SpecTests(unittest.TestCase):
    def test_once_in_the_future_and_past(self):
        spec=schedules.normalize_spec({"type":"once","at":"2026-12-24T09:30"},NOW)
        self.assertEqual(schedules.next_run(spec,NOW),local(2026,12,24,9,30))
        self.assertIsNone(schedules.next_run(spec,local(2026,12,24,9,30)))
    def test_interval_is_anchored(self):
        spec=schedules.normalize_spec({"type":"interval","minutes":90},NOW)
        self.assertEqual(schedules.next_run(spec,NOW),NOW+timedelta(minutes=90))
        self.assertEqual(schedules.next_run(spec,NOW+timedelta(minutes=100)),NOW+timedelta(minutes=180))
        self.assertEqual(schedules.next_run(spec,NOW+timedelta(minutes=180)),NOW+timedelta(minutes=270))
    def test_interval_limits(self):
        with self.assertRaisesRegex(ValueError,"15 minutes"):schedules.normalize_spec({"type":"interval","minutes":10},NOW)
        with self.assertRaises(ValueError):schedules.normalize_spec({"type":"interval","minutes":"x"},NOW)
        with self.assertRaises(ValueError):schedules.normalize_spec({"type":"interval","minutes":8*24*60},NOW)
    def test_daily_and_weekly(self):
        moment=local(2026,12,3,10,0)
        daily=schedules.normalize_spec({"type":"daily","time":"09:30"},moment)
        self.assertEqual(schedules.next_run(daily,moment),local(2026,12,4,9,30))
        self.assertEqual(schedules.next_run(daily,local(2026,12,3,9,0)),local(2026,12,3,9,30))
        weekly=schedules.normalize_spec({"type":"weekly","days":[0,4],"time":"08:00"},moment)
        self.assertEqual(schedules.next_run(weekly,moment),local(2026,12,4,8,0))
        self.assertEqual(schedules.next_run(weekly,local(2026,12,4,8,0)),local(2026,12,7,8,0))
        with self.assertRaises(ValueError):schedules.normalize_spec({"type":"weekly","days":[],"time":"08:00"},moment)
        with self.assertRaises(ValueError):schedules.normalize_spec({"type":"daily","time":"25:00"},moment)
        with self.assertRaises(ValueError):schedules.normalize_spec({"type":"hourly"},moment)
    def test_spec_text(self):
        self.assertEqual(schedules.spec_text({"type":"interval","minutes":120}),"Every 2 hours")
        self.assertEqual(schedules.spec_text({"type":"weekly","days":[0,4],"time":"08:00"}),"Weekly on Mon, Fri at 08:00")
class TickTests(ScheduleCase):
    def setUp(self):
        super().setUp()
        schedules.update_settings({"enabled":True})
        self.started=[]
        def start_chain(shell_id,items,policy,source,chain_name,profile,playbook_id,values,selections,project_uid):
            self.started.append(profile["target_id"])
            return {"chain_id":"chain"+str(len(self.started))}
        self.patches=[mock.patch.object(terminal,"start_chain",start_chain),mock.patch.object(terminal,"chain_status",lambda chain_id:{"active":False,"steps":[{"state":"done"}],"failed":0})]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in self.patches:patch.stop()
        super().tearDown()
    def test_settings_are_off_by_default_and_clamped(self):
        schedules.update_settings({"enabled":False})
        fresh=schedules.get_settings()
        self.assertFalse(fresh["enabled"])
        self.assertEqual(fresh["max_concurrent"],2)
        with self.assertRaises(ValueError):schedules.update_settings({"max_concurrent":3})
    def test_locked_and_off_skip(self):
        saved=self.approve()
        self.set_due(saved["id"],NOW)
        with mock.patch.object(common_db,"db_locked",lambda *arguments:True):
            self.assertEqual(scheduler.tick(NOW,True)["skipped"],"locked")
        schedules.update_settings({"enabled":False})
        self.assertEqual(scheduler.tick(NOW,True)["skipped"],"off")
        self.assertEqual(self.started,[])
    def test_due_schedule_runs_and_advances(self):
        saved=self.approve()
        self.set_due(saved["id"],NOW-timedelta(seconds=20))
        report=scheduler.tick(NOW,True)
        self.assertEqual(report["started"],[saved["id"]])
        self.assertEqual(sorted(self.started),sorted([self.web,self.db]))
        row=schedules.raw(saved["id"])
        self.assertEqual(row["last_run_at"],schedules.iso(NOW))
        self.assertGreater(schedules.parse_iso(row["next_run_at"]),NOW)
        entry=schedules.log(saved["id"])[0]
        self.assertEqual(entry["state"],"done")
        self.assertEqual(entry["run_ref"],"chain1,chain2")
        self.assertEqual(scheduler.active_ids(),[])
        self.assertEqual(scheduler.notices()["notices"][0]["level"],"success")
    def test_missed_while_closed_without_catch_up(self):
        saved=self.approve()
        self.set_due(saved["id"],NOW-timedelta(hours=1))
        report=scheduler.tick(NOW,True)
        self.assertEqual(report["missed"],[saved["id"]])
        self.assertEqual(self.started,[])
        self.assertEqual(schedules.log(saved["id"])[0]["state"],"missed")
        self.assertGreater(schedules.parse_iso(schedules.raw(saved["id"])["next_run_at"]),NOW)
    def test_catch_up_runs_once_when_less_than_two_hours_late(self):
        schedules.update_settings({"catch_up":True})
        saved=self.approve()
        self.set_due(saved["id"],NOW-timedelta(hours=1))
        report=scheduler.tick(NOW,True)
        self.assertEqual(report["started"],[saved["id"]])
        self.assertEqual(schedules.log(saved["id"])[0]["summary"]["trigger"],"catch_up")
        late=self.approve(self.payload(name="Late"))
        self.set_due(late["id"],NOW-timedelta(hours=3))
        self.assertEqual(scheduler.tick(NOW,True)["missed"],[late["id"]])
    def test_concurrency_defers_and_one_run_per_schedule(self):
        schedules.update_settings({"max_concurrent":1})
        first=self.approve()
        second=self.approve(self.payload(name="Second"))
        self.set_due(first["id"],NOW-timedelta(seconds=10))
        self.set_due(second["id"],NOW-timedelta(seconds=10))
        scheduler._active[999]={"planned":"","started":""}
        report=scheduler.tick(NOW,True)
        self.assertEqual(sorted(report["deferred"]),sorted([first["id"],second["id"]]))
        scheduler._active.pop(999)
        scheduler._active[first["id"]]={"planned":"","started":""}
        schedules.update_settings({"max_concurrent":2})
        later=NOW+timedelta(minutes=30)
        report=scheduler.tick(later,True)
        self.assertEqual(report["missed"],[])
        self.assertEqual(report["started"],[second["id"]])
        self.assertNotIn(first["id"],report["started"])
    def test_run_now_queues_when_full(self):
        saved=self.approve()
        scheduler._active[999]={"planned":"","started":""};scheduler._active[998]={"planned":"","started":""}
        self.assertEqual(scheduler.run_now(saved["id"]),{"started":False,"queued":True})
        scheduler._active.clear()
        report=scheduler.tick(NOW,True)
        self.assertEqual(report["started"],[saved["id"]])
        self.assertEqual(schedules.log(saved["id"])[0]["summary"]["trigger"],"manual")
    def test_run_now_refuses_changed_approval_and_while_locked(self):
        saved=self.approve()
        with mock.patch.object(common_db,"db_locked",lambda *arguments:True):
            with self.assertRaisesRegex(ValueError,"locked"):scheduler.run_now(saved["id"])
        with mock.patch.object(schedules,"approval_problem",lambda row,now=None:("expired","The approval of this schedule expired.")):
            with self.assertRaisesRegex(ValueError,"expired"):scheduler.run_now(saved["id"])
        self.assertEqual(schedules.raw(saved["id"])["state"],"expired")
    def test_outside_window_waits_then_skips_when_the_next_run_passes(self):
        saved=self.approve(self.payload(spec={"type":"interval","minutes":60}))
        gate=FakeGate();gate.verdicts={self.web:"outside_window",self.db:"outside_window"}
        planned=NOW+timedelta(minutes=60)
        self.set_due(saved["id"],planned)
        with install_gate(gate):
            scheduler.tick(planned+timedelta(seconds=10),True)
            self.assertEqual(scheduler.waiting_ids(),[saved["id"]])
            self.assertEqual(schedules.log(saved["id"])[0]["state"],"waiting")
            self.assertEqual(schedules.raw(saved["id"])["next_run_at"],schedules.iso(planned))
            scheduler.tick(planned+timedelta(minutes=20),True)
            self.assertEqual(len(schedules.log(saved["id"])),1)
            gate.verdicts={}
            scheduler.tick(planned+timedelta(minutes=30),True)
        self.assertEqual(scheduler.waiting_ids(),[])
        self.assertEqual(schedules.log(saved["id"])[0]["state"],"done")
        self.assertEqual(len(self.started),2)
    def test_window_that_never_opens_is_skipped(self):
        saved=self.approve(self.payload(spec={"type":"interval","minutes":60}))
        gate=FakeGate();gate.verdicts={self.web:"outside_window",self.db:"outside_window"}
        self.set_due(saved["id"],NOW)
        with install_gate(gate):
            scheduler.tick(NOW,True)
            report=scheduler.tick(NOW+timedelta(minutes=61),True)
        self.assertEqual(report["window_passed"],[saved["id"]])
        self.assertEqual(schedules.log(saved["id"])[0]["state"],"skipped")
        self.assertEqual(self.started,[])
    def test_once_schedule_turns_itself_off(self):
        saved=self.approve(self.payload(spec={"type":"once","at":(NOW+timedelta(hours=1)).astimezone().strftime("%Y-%m-%dT%H:%M")}))
        self.set_due(saved["id"],NOW)
        scheduler.tick(NOW,True)
        row=schedules.raw(saved["id"])
        self.assertFalse(row["enabled"])
        self.assertEqual(row["next_run_at"],"")
    def test_os_toast_only_when_not_focused(self):
        sent=[]
        scheduler.notify("one","success")
        with mock.patch.object(scheduler,"_os_enabled",lambda:True):
            scheduler.notices(True,lambda title,text:sent.append(text))
            scheduler.notify("two","error")
            out=scheduler.notices(False,lambda title,text:sent.append(text))
        self.assertEqual(sent,["two"])
        self.assertEqual(out["notices"][0]["message"],"two")
    def test_start_runs_one_named_thread(self):
        stop=threading.Event();stop.set()
        scheduler._state["thread"]=None
        thread=scheduler.start(stop)
        self.assertEqual(thread.name,"loya-run-scheduler")
        thread.join(2)
        scheduler._state["thread"]=None
    def test_maintenance_prunes_tags_weekly(self):
        import sys,types
        calls=[]
        module=types.ModuleType("Cores.Services.tags_service")
        module.prune=lambda:calls.append(1) or {"removed":0}
        with mock.patch.dict(sys.modules,{"Cores.Services.tags_service":module}):
            scheduler.maintenance(NOW)
            scheduler.maintenance(NOW+timedelta(days=1))
            scheduler.maintenance(NOW+timedelta(days=8))
        self.assertEqual(len(calls),2)
if __name__=="__main__":unittest.main()
