import json,sqlite3,unittest
from unittest import mock
from _run_schedule_fixture import NOW,ScheduleCase
from _flow_helpers import node,graph
from test_flow_nodes import Base,check,codes
from Cores import common_db
from Cores.Services import flow_engine as engine
from Cores.Services import flow_nodes as nodes
from Cores.Services import flow_schema as schema
from Cores.Services import flow_service as flows
from Cores.Services import flow_store as store
from Cores.Services import playbooks_service as playbooks
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
def diff_graph(source,**config):
    config.setdefault("mode","previous")
    return graph([node("set","input_text",text=source,var="value"),node("d","diff",source="${value}",**config),node("c","log",message="changed"),node("s","log",message="same"),node("f","log",message="first")],["start.out>set","set.out>d","d.changed>c","d.same>s","d.first>f"])
class ComputeDiffTests(unittest.TestCase):
    def test_lines_ignore_blanks_and_order(self):
        result=nodes.compute_diff("a\n b \n\n","b\nc")
        self.assertEqual((["c"],["a"],1,"lines",True),(result["added"],result["removed"],result["unchanged"],result["compare"],result["changed"]))
    def test_items_by_key_report_changes(self):
        before=[{"port":22,"service":"ssh"},{"port":80,"service":"http"}]
        after=[{"port":22,"service":"ssh 9.6"},{"port":443,"service":"https"}]
        result=nodes.compute_diff(before,after,key="port")
        self.assertEqual([443],[item["port"] for item in result["added"]])
        self.assertEqual([80],[item["port"] for item in result["removed"]])
        self.assertEqual([{"key":22,"before":before[0],"after":after[0],"fields":["service"]}],result["changes"])
        self.assertEqual("1 added, 1 removed, 1 changed",result["summary"])
    def test_fields_and_case(self):
        result=nodes.compute_diff({"Server":"nginx","x":1},{"server":"NGINX","y":2},ci=True)
        self.assertEqual(([{"field":"y","value":2}],[{"field":"x","value":1}],[],1),(result["added"],result["removed"],result["changes"],result["unchanged"]))
    def test_no_change(self):
        result=nodes.compute_diff(["a","b"],["b","a","a"])
        self.assertEqual((False,0,"No changes"),(result["changed"],result["count"],result["summary"]))
class EntryNodeSchemaTests(unittest.TestCase):
    def test_schedule_nodes_are_roots_without_inputs(self):
        result=check([node("t1","schedule"),node("t2","schedule"),node("l","log",message="x")],["t1.out>l","t2.out>l"])
        self.assertTrue(result["ok"],result["errors"])
        self.assertNotIn("unreachable",codes(result["warnings"]))
        result=check([node("t1","schedule"),node("l","log",message="x")],["start.out>l","l.out>t1"])
        self.assertIn("bad_edge_target",codes(result["errors"]))
    def test_diff_values_mode_needs_the_second_value(self):
        result=check([node("d","diff",mode="values")],["start.out>d"])
        self.assertIn("empty_field",codes(result["errors"]))
class DiffRunTests(Base):
    def setUp(self):
        super().setUp()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.chain=playbooks.create_playbook("Monitor")
    def branch(self,status):
        return [key for key in ("c","s","f") if status["nodes"].get(key,{}).get("state")=="success"]
    def test_previous_mode_first_same_changed_and_dry(self):
        first=self.run_graph(diff_graph("22/tcp\n80/tcp"),playbook_id=self.chain)
        self.assertEqual(["f"],self.branch(first))
        self.assertTrue(first["vars"]["diff"]["first_run"])
        self.assertEqual(["s"],self.branch(self.run_graph(diff_graph("80/tcp\n22/tcp"),playbook_id=self.chain)))
        dry=self.run_graph(diff_graph("22/tcp\n443/tcp"),playbook_id=self.chain,mode="dry")
        self.assertEqual("planned",dry["nodes"]["d"]["state"])
        changed=self.run_graph(diff_graph("22/tcp\n443/tcp"),playbook_id=self.chain)
        self.assertEqual(["c"],self.branch(changed),"the dry run did not move the baseline")
        self.assertEqual((["443/tcp"],["80/tcp"]),(changed["vars"]["diff"]["added"],changed["vars"]["diff"]["removed"]))
        self.assertEqual(["s"],self.branch(self.run_graph(diff_graph("443/tcp\n22/tcp"),playbook_id=self.chain)))
    def test_settings_change_starts_a_new_baseline(self):
        self.run_graph(diff_graph("a"),playbook_id=self.chain)
        self.assertEqual(["f"],self.branch(self.run_graph(diff_graph("a",ci=True),playbook_id=self.chain)))
    def test_baseline_has_no_secrets_and_follows_the_diagram(self):
        self.run_graph(diff_graph("login password=Hunter2xyz ok"),playbook_id=self.chain)
        con=sqlite3.connect(common_db.db_path())
        stored=con.execute("SELECT value FROM ChainDiffBaselines WHERE playbook_id=?",(self.chain,)).fetchall()
        con.close()
        self.assertEqual(1,len(stored))
        self.assertNotIn("Hunter2xyz",stored[0][0])
        self.assertEqual({"d"},set(store.baseline_summary(self.chain)))
        store.save_graph(self.chain,graph([node("l","log",message="x")],["start.out>l"]))
        self.assertEqual({},store.baseline_summary(self.chain))
        self.run_graph(diff_graph("x"),playbook_id=self.chain)
        store.delete_graph(self.chain)
        self.assertEqual({},store.baseline_summary(self.chain))
    def test_forget_baseline(self):
        store.save_graph(self.chain,diff_graph("x"))
        self.run_graph(diff_graph("x"),playbook_id=self.chain)
        self.assertEqual({"removed":1},flows.forget_baseline(self.chain,"d"))
        with self.assertRaises(ValueError):flows.forget_baseline(self.chain,"../x")
    def test_values_mode_and_unsaved_runs(self):
        status=self.run_graph(diff_graph("a\nb",mode="values",other="a"))
        self.assertEqual(["c"],self.branch(status))
        self.assertEqual(["b"],status["vars"]["diff"]["added"])
        self.assertEqual(["f"],self.branch(self.run_graph(diff_graph("a"))))
    def test_scheduled_source_must_start_at_a_trigger(self):
        g=graph([node("t","schedule"),node("l","log",message="hi")],["start.out>l","t.out>l"])
        store.save_graph(self.chain,g)
        with self.assertRaisesRegex(ValueError,"Schedule trigger"):flows.run(self.chain,{"mode":"run","confirmed":True,"source":"schedule","from_node":"l"})
        with mock.patch.object(engine,"seed_from_status",side_effect=AssertionError("an entry node starts fresh")):
            try:flows.run(self.chain,{"mode":"run","confirmed":True,"source":"schedule","from_node":"t"})
            except ValueError as error:self.assertNotIn("Schedule trigger",str(error))
def entity_graph(text):
    return graph([node("set","input_text",text=text,var="raw"),node("p","scan_parse",source="${raw}",var="scan"),node("d","diff",source="${scan}",compare="entities",var="diff"),node("c","log",message="changed"),node("s","log",message="same"),node("f","log",message="first")],["start.out>set","set.out>p","p.out>d","d.changed>c","d.same>s","d.first>f"])
class EntityDiffRunTests(Base):
    def setUp(self):
        super().setUp()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        self.chain=playbooks.create_playbook("Domain watch")
    def test_new_entities_since_the_last_run(self):
        first=self.run_graph(entity_graph("a.example.com\nb.example.com"),playbook_id=self.chain)
        self.assertEqual("success",first["nodes"]["f"]["state"])
        self.assertNotIn("entity_diff",first["nodes"]["d"]["output"])
        same=self.run_graph(entity_graph("b.example.com\nA.example.com"),playbook_id=self.chain)
        self.assertEqual("success",same["nodes"]["s"]["state"])
        changed=self.run_graph(entity_graph("a.example.com\nc.example.com\nd.example.com"),playbook_id=self.chain)
        self.assertEqual("success",changed["nodes"]["c"]["state"])
        self.assertEqual("2 new subdomains, 1 removed subdomain",changed["vars"]["diff"]["summary"])
        counts={"new":{"subdomain":2},"removed":{"subdomain":1},"changed":{},"total":3}
        self.assertEqual(counts,changed["nodes"]["d"]["output"]["entity_diff"])
        self.assertEqual(counts,scheduler.diagram_entity_diff(changed))
        con=sqlite3.connect(common_db.db_path())
        stored=json.loads(con.execute("SELECT value FROM ChainDiffBaselines WHERE playbook_id=?",(self.chain,)).fetchone()[0])
        con.close()
        self.assertEqual({"type","key","label"},set(stored["value"][0]))
class ExpiryReminderTests(ScheduleCase):
    def test_reminds_once_within_three_days(self):
        from datetime import timedelta
        saved=self.approve()
        self.assertEqual([],scheduler.expiry_reminders(NOW+timedelta(days=20)))
        self.assertEqual([saved["id"]],scheduler.expiry_reminders(NOW+timedelta(days=28)))
        self.assertEqual([],scheduler.expiry_reminders(NOW+timedelta(days=28,hours=5)))
        self.assertEqual([],scheduler.expiry_reminders(NOW+timedelta(days=31)))
        text=scheduler.notices()["notices"][-1]["message"]
        self.assertIn("Nightly",text);self.assertIn("2 days",text)
class ScheduleTriggerTests(ScheduleCase):
    GRAPH={"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"t1","type":"schedule"},{"id":"n2","type":"command","title":"Ping","config":{"commands":[{"text":"ping -c 1 {IPv4}"}]}}],"edges":[]}
    def plan(self,calls):
        def fake(chain_id,graph=None,from_node=None,selections=None,target_id=None):
            calls.append(from_node)
            return {"commands":[{"text":"ping -c 1 {IPv4}","title":"Ping","resolved":"ping -c 1 192.0.2.10","shown":"ping -c 1 192.0.2.10","destructive":False,"unsafe":[]}],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":0,"scripts":[],"actions":[],"fingerprint":"flowfp"}
        return fake
    def patched(self,graph_value,calls):
        return (mock.patch.object(schedules,"has_diagram",lambda chain_id:True),mock.patch.object(flows,"get",lambda chain_id:{"graph":graph_value}),mock.patch.object(flows,"plan",self.plan(calls)))
    def test_entry_node_is_planned_approved_and_run(self):
        calls=[];runs=[]
        first,second,third=self.patched(self.GRAPH,calls)
        with first,second,third:
            plain=schedules.plan(self.payload(),NOW)
            found=schedules.plan(self.payload(entry_node="t1"),NOW)
            self.assertEqual([],found["blocking"])
            self.assertNotEqual(plain["fingerprint"],found["fingerprint"])
            self.assertIn("t1",calls)
            saved=schedules.save(self.payload(entry_node="t1"),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)
            row=schedules.raw(saved["id"])
            self.assertEqual("t1",row["spec"]["entry_node"])
            self.assertIsNone(schedules.approval_problem(row,NOW))
            self.assertEqual("ok",schedules.get(saved["id"])["approval_state"]["code"])
            with mock.patch.object(flows,"run",lambda chain_id,opts:runs.append(opts) or {"run_id":"run1"}),mock.patch.object(flows,"wait",lambda run_id,timeout=30:{"state":"done"}),mock.patch.object(flows,"run_status",lambda run_id,since=0:{"state":"done"}):
                scheduler.execute(row,NOW,schedules.add_log(row["id"],schedules.iso(NOW),"running"),False,NOW)
        self.assertTrue(runs and all(opts["from_node"]=="t1" and opts["source"]=="schedule" for opts in runs))
    def test_removed_or_wrong_trigger_blocks(self):
        calls=[]
        first,second,third=self.patched(self.GRAPH,calls)
        with first,second,third:
            self.assertIn("no longer in the diagram",schedules.plan(self.payload(entry_node="n2"),NOW)["blocking"][0])
            found=schedules.plan(self.payload(entry_node="t1"),NOW)
            row=schedules.raw(schedules.save(self.payload(entry_node="t1"),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)["id"])
        gone=dict(self.GRAPH,nodes=[item for item in self.GRAPH["nodes"] if item["id"]!="t1"])
        first,second,third=self.patched(gone,calls)
        with first,second,third:
            self.assertEqual("needs_approval",schedules.approval_problem(row,NOW)[0])
            self.assertEqual("needs_approval",[item for item in schedules.list_schedules({"chain_id":self.chain}) if item["id"]==row["id"]][0]["approval_state"]["code"])
        with self.assertRaises(ValueError):schedules.clean_payload(self.payload(entry_node="bad id!"),NOW)
        with self.assertRaises(ValueError):schedules.clean_payload(self.payload(kind="rescan",command_id=self.scan,entry_node="t1"),NOW)
if __name__=="__main__":
    unittest.main()
