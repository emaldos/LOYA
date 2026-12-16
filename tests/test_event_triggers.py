import unittest
from datetime import date,timedelta
from unittest import mock
from _run_schedule_fixture import NOW,FakeGate,ScheduleCase,install_gate
from _flow_helpers import node as flow_node,graph as flow_graph
from test_flow_nodes import Base as FlowBase,check,codes
from Cores.Services import event_triggers as triggers
from Cores.Services import flow_service
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import targets_service as targets
def graph_of(config=None,trigger_type="event_trigger"):
    return {"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"e1","type":trigger_type,"title":"On change","config":dict(config or {"event":"port_opened"})},{"id":"n2","type":"command","title":"Ping","config":{"commands":[{"text":"ping -c 1 {IPv4}"}]}}],"edges":[{"from":"e1","to":"n2"}]}
def port_event(target_id,workspace,ports=(443,),kind="port_opened"):
    return {"kind":kind,"workspace_id":workspace,"target_id":target_id,"items":[{"label":"192.0.2.10 %d/tcp"%port,"host":"192.0.2.10","port":port,"protocol":"tcp"} for port in ports],"source":"nmap","at":schedules.iso(NOW)}
class EventCase(ScheduleCase):
    def setUp(self):
        super().setUp()
        triggers.reset()
        self.graph=graph_of()
        self.runs=[]
        def plan(chain_id,graph=None,from_node=None,selections=None,target_id=None):
            address="192.0.2.10" if target_id==self.web else "192.0.2.20"
            return {"commands":[{"text":"ping -c 1 {IPv4}","title":"Ping","resolved":"ping -c 1 "+address,"shown":"ping -c 1 "+address,"destructive":False,"unsafe":[]}],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":0,"scripts":[],"actions":[],"fingerprint":"flowfp"}
        patches=[mock.patch.object(schedules,"has_diagram",lambda chain_id:True),mock.patch.object(flow_service,"get",lambda chain_id:{"graph":self.graph}),mock.patch.object(flow_service,"plan",plan),mock.patch.object(flow_service,"run",lambda chain_id,opts:self.runs.append(opts) or {"run_id":"run"+str(len(self.runs))}),mock.patch.object(flow_service,"wait",lambda run_id,timeout=30:{"state":"done"}),mock.patch.object(flow_service,"run_status",lambda run_id,since=0:{"state":"done"})]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        schedules.update_settings({"event_triggers":True})
        triggers.forget_armed()
    def tearDown(self):
        triggers.reset()
        super().tearDown()
    def event_payload(self,**changes):
        return self.payload(**dict({"name":"On new port","spec":{"type":"event"},"entry_node":"e1"},**changes))
    def approved(self,**changes):return schedules.raw(self.approve(self.event_payload(**changes))["id"])
class ApprovalTests(EventCase):
    def test_an_event_run_saves_with_the_schedule_approval_and_no_timetable(self):
        found=schedules.plan(self.event_payload(),NOW)
        self.assertEqual([],found["blocking"])
        self.assertEqual(("When its event happens",""),(found["spec_text"],found["next_run_at"]))
        row=self.approved()
        self.assertEqual(({"type":"event","entry_node":"e1"},"diagram","",True),(row["spec"],row["kind"],row["next_run_at"],row["enabled"]))
        self.assertTrue(row["approval"]["fingerprint"])
        self.assertIsNone(schedules.approval_problem(row,NOW))
        schedules.update_settings({"enabled":True})
        self.assertEqual([],scheduler.tick(NOW+timedelta(days=2),inline=True)["started"])
        self.assertEqual([],self.runs)
    def test_an_event_run_needs_an_event_trigger_node(self):
        self.assertIn("starts at an Event trigger",schedules.plan(self.event_payload(entry_node=""),NOW)["blocking"][0])
        self.graph=graph_of(trigger_type="schedule")
        self.assertIn("Event trigger of this run is no longer",schedules.plan(self.event_payload(),NOW)["blocking"][0])
        with self.assertRaises(ValueError):self.approve(self.event_payload())
    def test_a_timetable_cannot_start_at_an_event_trigger(self):
        found=schedules.plan(self.payload(entry_node="e1"),NOW)
        self.assertIn("Schedule trigger of this schedule is no longer",found["blocking"][0])
    def test_enable_and_disable_keep_the_event_run_without_a_next_time(self):
        row=self.approved()
        self.assertFalse(schedules.enable(row["id"],False,NOW)["enabled"])
        again=schedules.enable(row["id"],True,NOW)
        self.assertEqual((True,""),(again["enabled"],again["next_run_at"]))
class DispatchTests(EventCase):
    def test_an_event_starts_the_approved_chain_on_the_profile_of_the_event_only(self):
        row=self.approved()
        started=triggers.dispatch(port_event(self.web,self.workspace),NOW,True)
        self.assertEqual([row["id"]],started)
        self.assertEqual([(self.web,"schedule","e1",True,"flowfp")],[(opts["target_id"],opts["source"],opts["from_node"],opts["confirmed"],opts["fingerprint"]) for opts in self.runs])
        entry=schedules.log(row["id"],1)[0]
        self.assertEqual(("done","event","port_opened",1),(entry["state"],entry["summary"]["trigger"],entry["summary"]["event"]["kind"],entry["summary"]["event"]["count"]))
        self.assertTrue(entry["message"].startswith("Event: Port opened: 192.0.2.10 443/tcp"))
        self.assertEqual([self.web],[item["target_id"] for item in entry["summary"]["targets"]])
        self.assertEqual([],scheduler.active_ids())
        self.assertEqual({},triggers.current_event(self.chain))
    def test_the_kill_switch_and_the_trigger_switch_stop_every_run(self):
        row=self.approved()
        schedules.update_settings({"event_triggers":False})
        triggers.forget_armed()
        self.assertFalse(triggers.armed())
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        schedules.update_settings({"event_triggers":True})
        schedules.enable(row["id"],False,NOW)
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        self.assertEqual([],self.runs)
        self.assertEqual([],schedules.log(row["id"]))
    def test_scheduled_runs_switch_alone_does_not_arm_event_triggers(self):
        self.approved()
        schedules.update_settings({"event_triggers":False,"enabled":True})
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        self.assertFalse(schedules.get_settings()["event_triggers"])
    def test_a_changed_diagram_needs_a_new_approval_and_never_runs(self):
        row=self.approved()
        self.graph=graph_of({"event":"port_opened","ports":"1-65535"})
        self.assertEqual([row["id"]],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        self.assertEqual([],self.runs)
        entry=schedules.log(row["id"],1)[0]
        self.assertEqual("needs_approval",entry["state"])
        after=schedules.raw(row["id"])
        self.assertEqual((False,"needs_approval"),(after["enabled"],after["state"]))
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace,(8443,)),NOW+timedelta(hours=2),True))
    def test_an_expired_approval_never_runs(self):
        row=self.approved()
        late=NOW+timedelta(days=schedules.APPROVAL_DAYS+1)
        triggers.dispatch(port_event(self.web,self.workspace),late,True)
        self.assertEqual([],self.runs)
        self.assertEqual("expired",schedules.raw(row["id"])["state"])
    def test_out_of_scope_is_skipped_and_never_overridden(self):
        gate=FakeGate();gate.verdicts[self.web]="out_of_scope"
        with install_gate(gate):
            row=self.approved()
            triggers.dispatch(port_event(self.web,self.workspace),NOW,True)
        self.assertEqual([],self.runs)
        entry=schedules.log(row["id"],1)[0]
        self.assertEqual("skipped",entry["state"])
        self.assertIn("never overrides scope",entry["summary"]["targets"][0]["reason"])
        self.assertEqual("schedule",gate.calls[-1][1]["path"])
    def test_filters_profile_workspace_event_kind_and_port_list(self):
        self.graph=graph_of({"event":"port_opened","ports":"22, 8000-8100"})
        row=self.approved(target_ids=[self.web])
        self.assertEqual([],triggers.dispatch(port_event(self.db,self.workspace,(22,)),NOW,True))
        self.assertEqual([],triggers.dispatch(port_event(self.web,"other-workspace",(22,)),NOW,True))
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace,(22,),"port_closed"),NOW,True))
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace,(443,)),NOW,True))
        self.assertEqual([row["id"]],triggers.dispatch(port_event(self.web,self.workspace,(443,8080)),NOW,True))
        self.assertEqual(1,schedules.log(row["id"],1)[0]["summary"]["event"]["count"])
        self.assertEqual(1,len(self.runs))
    def test_the_same_event_is_deduped_and_the_cool_down_holds(self):
        row=self.approved()
        self.assertEqual([row["id"]],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace),NOW+timedelta(hours=3),True))
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace,(8443,)),NOW+timedelta(minutes=5),True))
        self.assertEqual(["duplicate","cool_down"],[item["reason"] for item in triggers.drops()])
        self.assertEqual([row["id"]],triggers.dispatch(port_event(self.web,self.workspace,(8443,)),NOW+timedelta(minutes=11),True))
        self.assertEqual(2,len(self.runs))
    def test_at_most_n_runs_per_trigger_per_hour(self):
        self.graph=graph_of({"event":"port_opened","max_per_hour":2,"cooldown_minutes":0})
        row=self.approved()
        started=[triggers.dispatch(port_event(self.web,self.workspace,(port,)),NOW+timedelta(minutes=index),True) for index,port in enumerate((1001,1002,1003,1004))]
        self.assertEqual([[row["id"]],[row["id"]],[],[]],started)
        self.assertEqual(["rate_limit","rate_limit"],[item["reason"] for item in triggers.drops()])
        self.assertEqual([row["id"]],triggers.dispatch(port_event(self.web,self.workspace,(1005,)),NOW+timedelta(minutes=62),True))
    def test_a_running_trigger_drops_the_events_of_its_own_run(self):
        row=self.approved()
        scheduler._active[row["id"]]={"planned":"","started":""}
        self.assertEqual([],triggers.dispatch(port_event(self.web,self.workspace),NOW,True))
        self.assertEqual(["running"],[item["reason"] for item in triggers.drops()])
    def test_finding_events_filter_by_column_and_severity(self):
        self.graph=graph_of({"event":"finding_status","status":"fixed","severity":"high"})
        row=self.approved(target_ids=[self.web])
        event={"kind":"finding_status","workspace_id":"","target_id":"","items":[{"label":"fd_1","finding_id":1,"to":"fixed","severity":"low"},{"label":"fd_2","finding_id":2,"to":"retest","severity":"high"}],"source":"findings board","at":schedules.iso(NOW)}
        self.assertEqual([],triggers.dispatch(event,NOW,True))
        event["items"].append({"label":"fd_3","finding_id":3,"to":"fixed","severity":"high"})
        self.assertEqual([row["id"]],triggers.dispatch(event,NOW,True))
        self.assertEqual([self.web],[opts["target_id"] for opts in self.runs])
        self.assertIn("fd_3 to fixed",schedules.log(row["id"],1)[0]["message"])
class WritePathTests(EventCase):
    def test_a_profile_write_emits_port_subdomain_and_certificate_events(self):
        self.approved()
        seen=[]
        def change(work):
            profile=work.setdefault("profile",{})
            profile.setdefault("ports",[]).append({"host_address":"192.0.2.10","port":8443,"protocol":"tcp","status":"open"})
            return True
        with mock.patch.object(triggers,"emit",lambda kind,workspace_id,target_id,items,source="":seen.append((kind,workspace_id,target_id,[item["label"] for item in items],source))):
            ok,_message,_result=targets.Store().mutate(self.web,change,"nmap")
        self.assertTrue(ok)
        self.assertEqual([("port_opened",self.workspace,self.web,["192.0.2.10 8443/tcp"],"nmap")],seen)
    def test_no_snapshot_is_taken_while_event_triggers_are_off(self):
        self.approved()
        schedules.update_settings({"event_triggers":False})
        triggers.forget_armed()
        self.assertIsNone(triggers.watch({"profile":{"ports":[]}}))
        self.assertEqual(0,triggers.profile_changed(self.workspace,self.web,None,{"profile":{}}))
    def test_snapshot_diff_finds_each_kind(self):
        today=date(2026,12,3)
        before={"profile":{"ports":[{"host_address":"h","port":22,"protocol":"tcp","status":"open"},{"host_address":"h","port":80,"protocol":"tcp","status":"open"}],"fields":{"network.subdomains":[{"id":"a","value":"www.example.com"}]},"records":{"certificates":[{"fields":{"common_name":[{"value":"www.example.com"}],"sha256_fingerprint":[{"value":"aa"}],"valid_until":[{"value":"2027-06-01"}]}},{"fields":{"common_name":[{"value":"old.example.com"}],"valid_until":[{"value":"2026-12-10"}]}}]}}}
        after={"profile":{"ports":[{"host_address":"h","port":22,"protocol":"tcp","status":"open"},{"host_address":"h","port":80,"protocol":"tcp","status":"open","stale":True},{"host_address":"h","port":443,"protocol":"tcp","status":"open"}],"fields":{"network.subdomains":[{"id":"a","value":"www.example.com"},{"id":"b","value":"VPN.example.com"}]},"records":{"domains":[{"fields":{"subdomains":[{"value":"mail.example.com"}]}}],"certificates":[{"fields":{"common_name":[{"value":"www.example.com"}],"sha256_fingerprint":[{"value":"bb"}],"valid_until":[{"value":"2027-06-01"}]}},{"fields":{"common_name":[{"value":"old.example.com"}],"valid_until":[{"value":"2026-12-10"}]}},{"fields":{"common_name":[{"value":"new.example.com"}]}}]}}}
        found=triggers.profile_events(triggers.snapshot(before),triggers.snapshot(after),today)
        self.assertEqual(["h 443/tcp"],[item["label"] for item in found["port_opened"]])
        self.assertEqual(["h 80/tcp"],[item["label"] for item in found["port_closed"]])
        self.assertEqual(["mail.example.com","vpn.example.com"],[item["label"] for item in found["new_subdomain"]])
        self.assertEqual([("new.example.com","new",None),("old.example.com","expiring",7),("www.example.com","changed",180)],[(item["label"],item["change"],item["days_left"]) for item in found["certificate"]])
        config=triggers.clean_config({"event":"certificate","expiring_days":5})
        self.assertEqual(["new.example.com","www.example.com"],[item["label"] for item in triggers.matching_items(config,{"kind":"certificate","items":found["certificate"]})])
        self.assertEqual({},triggers.profile_events(triggers.snapshot(after),triggers.snapshot(after),date(2025,1,1)))
    def test_held_items_carry_a_count_and_no_personal_label(self):
        self.approved()
        seen=[]
        with mock.patch.object(triggers,"emit",lambda kind,workspace_id,target_id,items,source="":seen.append((kind,target_id,items))):
            triggers.held_added(self.workspace,self.web,0,"holehe")
            triggers.held_added(self.workspace,self.web,3,"holehe")
        self.assertEqual([("held_item",self.web,[{"label":"3 held items","count":3}])],seen)
    def test_board_moves_become_one_finding_event(self):
        self.approved()
        seen=[]
        with mock.patch.object(triggers,"emit",lambda kind,workspace_id,target_id,items,source="":seen.append((kind,[(item["label"],item["to"]) for item in items]))):
            triggers.findings_moved([{"id":4,"uid":"fd_4","from":"new","to":"confirmed","updated_at":"t"}])
            triggers.findings_moved([])
        self.assertEqual([("finding_status",[("fd_4","confirmed")])],seen)
class ConfigTests(unittest.TestCase):
    def test_config_is_clamped(self):
        clean=triggers.clean_config({"event":"nope","ports":"22,443, 8000-8100, 70000, x","max_per_hour":999,"cooldown_minutes":-4,"severity":"HIGH","status":"gone","expiring_days":"abc"})
        self.assertEqual({"event":"port_opened","ports":[(22,22),(443,443),(8000,8100)],"severity":"high","status":"any","expiring_days":triggers.EXPIRING_DAYS_DEFAULT,"max_per_hour":triggers.MAX_PER_HOUR_LIMIT,"cooldown_minutes":0},clean)
        self.assertEqual(triggers.clean_config(None)["max_per_hour"],triggers.MAX_PER_HOUR_DEFAULT)
    def test_the_node_is_an_entry_type_with_the_same_event_kinds(self):
        from Cores.Services import flow_nodes,flow_schema
        spec=flow_nodes.SPECS[triggers.NODE_TYPE]
        self.assertIn(triggers.NODE_TYPE,flow_schema.ENTRY_TYPES)
        self.assertEqual((False,["out"],"input"),(spec["input"],spec["ports"],spec["category"]))
        self.assertEqual(list(triggers.KINDS),[option["value"] for option in spec["fields"][0]["options"]])
        self.assertEqual({option["value"]:option["label"] for option in spec["fields"][0]["options"]},triggers.KIND_LABELS)
        self.assertIn(triggers.NODE_TYPE,flow_nodes.HANDLERS)
class EngineTests(FlowBase):
    def graph(self):return flow_graph([flow_node("e1","event_trigger",event="port_opened",ports="443",max_per_hour=4,cooldown_minutes=10),flow_node("l","log",message="event ${last.parsed.event.kind} count ${last.parsed.event.count}")],["e1.out>l"])
    def test_the_diagram_validates_with_the_trigger_as_a_second_root(self):
        result=check([flow_node("e1","event_trigger",event="certificate",expiring_days=14),flow_node("l","log",message="x")],["e1.out>l"])
        self.assertTrue(result["ok"],result["errors"])
        self.assertNotIn("unreachable",codes(result["warnings"]))
        self.assertIn("bad_edge_target",codes(check([flow_node("e1","event_trigger"),flow_node("l","log",message="x")],["start.out>l","l.out>e1"])["errors"]))
    def test_a_run_started_by_an_event_hands_the_event_to_the_path(self):
        view=triggers.event_view("port_opened",[{"label":"192.0.2.10 443/tcp","host":"192.0.2.10","port":443,"protocol":"tcp","secret":"x"}],"t1","nmap")
        with triggers._lock:triggers._current[77]=view
        try:status=self.run_graph(self.graph(),playbook_id=77,source="schedule",from_node="e1")
        finally:triggers.reset()
        self.assertEqual("done",status["state"])
        parsed=status["nodes"]["e1"]["output"]["parsed"]
        self.assertEqual(("event","port_opened",1,[{"label":"192.0.2.10 443/tcp","host":"192.0.2.10","port":443,"protocol":"tcp"}]),(parsed["trigger"],parsed["event"]["kind"],parsed["event"]["count"],parsed["event"]["items"]))
        self.assertEqual("success",status["nodes"]["l"]["state"])
    def test_a_manual_run_from_the_trigger_has_no_event(self):
        status=self.run_graph(self.graph(),playbook_id=78,from_node="e1")
        parsed=status["nodes"]["e1"]["output"]["parsed"]
        self.assertEqual(("manual",{}),(parsed["trigger"],parsed["event"]))
if __name__=="__main__":unittest.main()
