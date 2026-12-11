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
DIAGRAM_STATUS={"state":"done","nodes":{"a":{"output":{"entity_diff":{"new":{"subdomain":2},"removed":{},"changed":{},"total":2}}},"b":{"output":{"entity_diff":{"new":{"subdomain":1,"email":1},"removed":{"host":1},"changed":{},"total":3}}},"c":{"output":{"parsed":"x"}}}}
class EntityDiffTests(ScheduleCase):
    def test_diagram_counts_add_up_and_reach_the_result(self):
        from Cores.Services import flow_service as flows
        self.assertEqual({"new":{"subdomain":3,"email":1},"removed":{"host":1},"changed":{},"total":5},scheduler.diagram_entity_diff(DIAGRAM_STATUS))
        self.assertEqual(0,scheduler.diagram_entity_diff({"nodes":{}})["total"])
        row=schedules.raw(self.approve()["id"])
        with mock.patch.object(flows,"run",lambda chain_id,opts:{"run_id":"r1"}),mock.patch.object(flows,"wait",lambda run_id,timeout=30:{"state":"done"}),mock.patch.object(flows,"run_status",lambda run_id,since=0:DIAGRAM_STATUS):
            out=scheduler._run_diagram(row,{"target_id":self.web,"diagram":{}})
        self.assertEqual(("done",5),(out["state"],out["entity_diff"]["total"]))
    def test_notice_and_log_name_the_profile_with_counts_only(self):
        row=schedules.raw(self.approve()["id"])
        log_id=schedules.add_log(row["id"],schedules.iso(NOW),"running")
        counts={"new":{"subdomain":3,"account":1},"removed":{},"changed":{},"total":4}
        results=[{"target_id":self.web,"name":"Example Corp","state":"done","reason":"","run_ref":"","entity_diff":counts},{"target_id":self.db,"name":"db01","state":"done","reason":"","run_ref":""}]
        out=scheduler._finish(row,log_id,results,"schedule")
        self.assertIn("Example Corp: 3 new subdomains, 1 new account",out["message"])
        self.assertNotIn("db01:",out["message"])
        self.assertEqual([dict(counts,target_id=self.web,name="Example Corp")],schedules.log(row["id"])[0]["summary"]["entity_diff"])
        self.assertIn("3 new subdomains, 1 new account",scheduler.notices()["notices"][-1]["message"])
    def test_osint_rescan_reports_new_entities(self):
        first=scheduler.import_rescan(self.workspace,self.web,"a.example.com\nb.example.com\n","Subdomains")
        self.assertEqual(("subfinder",{"subdomain":2,"domain":1},0),(first["format"],first["entity_diff"]["new"],first["new"]))
        again=scheduler.import_rescan(self.workspace,self.web,"a.example.com\nb.example.com\nc.example.com\n","Subdomains")
        self.assertEqual(({"subdomain":1},1),(again["entity_diff"]["new"],again["entity_diff"]["total"]))
        self.assertEqual("web01: 1 new subdomain",scheduler.entity_text([{"name":"web01","target_id":self.web,"entity_diff":again["entity_diff"]}]))
    def test_osint_tools_can_be_rescans(self):
        for text in ("theHarvester -d {Domain} -b all","sherlock {Username}","recon-ng -r script.rc","h8mail -t {Email}","whois {Domain}","/opt/spiderfoot/sfcli.py -s x","maigret {Username} --json simple"):
            self.assertTrue(schedules.is_scan_command(text),text)
        self.assertFalse(schedules.is_scan_command("echo whoisx"))
class ProfileApplyApprovalTests(ScheduleCase):
    def patched(self,mode):
        from Cores.Services import flow_service as flows
        graph={"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"t1","type":"schedule"},{"id":"p1","type":"profile_ingest","config":{"mode":mode}}],"edges":[]}
        fake=lambda chain_id,graph=None,from_node=None,selections=None,target_id=None:{"commands":[],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":0,"scripts":[],"actions":[],"fingerprint":"fp"}
        return (mock.patch.object(schedules,"has_diagram",lambda chain_id:True),mock.patch.object(flows,"get",lambda chain_id:{"graph":graph}),mock.patch.object(flows,"plan",fake))
    def test_apply_mode_needs_the_typed_name(self):
        first,second,third=self.patched("review")
        with first,second,third:review=schedules.plan(self.payload(entry_node="t1"),NOW)
        self.assertEqual((False,0),(review["risky"],review["risks"]["profile_apply"]))
        first,second,third=self.patched("apply")
        with first,second,third:
            found=schedules.plan(self.payload(entry_node="t1"),NOW)
            self.assertEqual((True,True,1),(found["risky"],found["typed_name_required"],found["risks"]["profile_apply"]))
            with self.assertRaisesRegex(ValueError,"type its name"):schedules.save(self.payload(entry_node="t1"),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)
            saved=schedules.save(self.payload(entry_node="t1"),{"confirm":True,"fingerprint":found["fingerprint"],"typed_name":"Nightly"},NOW)
        self.assertEqual((True,1),(saved["approval"]["typed"],saved["approval"]["risks"]["profile_apply"]))
    def sub_chains(self):
        from Cores.Services import flow_store as store
        from Cores.Services import playbooks_service as playbooks
        child=playbooks.create_playbook("Ingest helper")
        deep=playbooks.create_playbook("Deep helper")
        store.save_graph(deep,{"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"l1","type":"log","config":{"message":"deep"}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"l1"}]})
        store.save_graph(child,{"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"s1","type":"subchain","config":{"playbook_id":deep}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"s1"}]})
        store.save_graph(self.chain,{"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"t1","type":"schedule"},{"id":"s1","type":"subchain","config":{"playbook_id":child}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"s1"},{"id":"e2","from":"t1","port":"out","to":"s1"}]})
        return child,deep
    def fake_plan(self):
        from Cores.Services import flow_service as flows
        fake=lambda chain_id,graph=None,from_node=None,selections=None,target_id=None:{"commands":[],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":0,"scripts":[],"actions":[],"fingerprint":"fp"}
        return mock.patch.object(flows,"plan",fake)
    def test_a_sub_chain_edit_after_approval_needs_a_new_approval(self):
        from Cores.Services import flow_store as store
        _child,deep=self.sub_chains()
        with self.fake_plan():
            found=schedules.plan(self.payload(entry_node="t1"),NOW)
            self.assertEqual((False,0),(found["risky"],found["risks"]["profile_apply"]))
            saved=schedules.save(self.payload(entry_node="t1"),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)
            self.assertIsNone(schedules.approval_problem(schedules.raw(saved["id"]),NOW))
            store.save_graph(deep,{"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"l1","type":"log","config":{"message":"deep"}},{"id":"p1","type":"profile_ingest","config":{"mode":"apply"}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"l1"},{"id":"e2","from":"l1","port":"out","to":"p1"}]})
            problem=schedules.approval_problem(schedules.raw(saved["id"]),NOW)
            self.assertEqual("needs_approval",problem[0])
            self.assertFalse(schedules.get(saved["id"])["approval_state"]["ok"])
            again=schedules.plan(self.payload(entry_node="t1"),NOW)
            self.assertNotEqual(found["fingerprint"],again["fingerprint"])
            self.assertEqual((True,True,1),(again["risky"],again["typed_name_required"],again["risks"]["profile_apply"]))
            with self.assertRaisesRegex(ValueError,"type its name"):schedules.save(self.payload(id=saved["id"],entry_node="t1"),{"confirm":True,"fingerprint":again["fingerprint"]},NOW)
    def test_sub_chain_loops_and_missing_chains_end(self):
        from Cores.Services import flow_store as store
        child,deep=self.sub_chains()
        store.save_graph(deep,{"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"s1","type":"subchain","config":{"playbook_id":child}},{"id":"s2","type":"subchain","config":{"playbook_id":self.chain}},{"id":"s3","type":"subchain","config":{"playbook_id":987654}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"s1"}]})
        found=schedules.subchain_graphs(store.get_graph_row(self.chain)["graph"],self.chain)
        self.assertEqual([child,deep,987654],[item["playbook_id"] for item in found])
        self.assertIsNone(found[-1]["graph"])
        source=schedules.source_of("chain",self.chain)
        self.assertEqual("diagram",source["kind"])
        self.assertEqual(3,len(source["subchains"]))
        with mock.patch.object(schedules,"SUBCHAINS_MAX",1):
            with self.assertRaisesRegex(ValueError,"sub-chains"):schedules.subchain_graphs(store.get_graph_row(self.chain)["graph"],self.chain)
if __name__=="__main__":unittest.main()
