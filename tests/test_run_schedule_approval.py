import json,unittest
from datetime import timedelta
from unittest import mock
from _run_schedule_fixture import NOW,SECRET,FakeGate,ScheduleCase,install_gate
from Cores import common_db
from Cores.Services import playbooks_service as playbooks
from Cores.Services import commands_service as commands
from Cores.Services import run_scheduler as scheduler
from Cores.Services import run_schedules as schedules
from Cores.Services import terminal_service as terminal
class ApprovalTests(ScheduleCase):
    def test_plan_resolves_each_profile_and_masks_secrets(self):
        found=schedules.plan(self.payload(),NOW)
        self.assertEqual(found["kind"],"chain")
        self.assertEqual(found["blocking"],[])
        self.assertEqual([item["state"] for item in found["targets"]],["ready","ready"])
        text=json.dumps(found)
        self.assertNotIn(SECRET,text)
        self.assertIn("ping -c 1 192.0.2.10",found["targets"][0]["commands"])
        self.assertEqual(found["risks"]["noise"],"noisy")
        self.assertIn("password",found["risks"]["secrets_used"])
        self.assertFalse(found["risky"])
        self.assertTrue(found["next_run_at"])
    def test_save_needs_confirm_and_matching_fingerprint(self):
        with self.assertRaises(ValueError):schedules.save(self.payload(),{},NOW)
        with self.assertRaisesRegex(ValueError,"changed after the check"):schedules.save(self.payload(),{"confirm":True,"fingerprint":"0"*32},NOW)
        saved=self.approve()
        self.assertTrue(saved["enabled"])
        self.assertEqual(saved["state"],"ok")
        self.assertEqual(saved["approval"]["expires_at"],schedules.iso(NOW+timedelta(days=30)))
        self.assertNotIn(SECRET,json.dumps(schedules.raw(saved["id"])))
    def test_risky_schedule_needs_the_typed_name(self):
        wipe=commands._insert_cmd(common_db.db_path(),"Wipe","Cleanup","Basic","rm -rf /tmp/loot_{IPv4}","","")
        playbooks.add_step(self.chain,wipe,"CommandsNotes")
        found=schedules.plan(self.payload(),NOW)
        self.assertTrue(found["risky"])
        self.assertTrue(found["typed_name_required"])
        with self.assertRaisesRegex(ValueError,"type its name"):schedules.save(self.payload(),{"confirm":True,"fingerprint":found["fingerprint"],"typed_name":"nightly"},NOW)
        saved=schedules.save(self.payload(),{"confirm":True,"fingerprint":found["fingerprint"],"typed_name":"Nightly"},NOW)
        self.assertTrue(saved["approval"]["risky"])
        self.assertTrue(saved["approval"]["typed"])
    def test_block_enforcement_makes_it_risky(self):
        gate=FakeGate();gate.verdicts[self.web]="blocked"
        with install_gate(gate):found=schedules.plan(self.payload(),NOW)
        self.assertTrue(found["risks"]["block_enforcement"])
        self.assertTrue(found["risky"])
    def test_changed_chain_needs_approval_and_does_not_run(self):
        saved=self.approve()
        extra=commands._insert_cmd(common_db.db_path(),"Whoami","Recon","Basic","whoami","","")
        playbooks.add_step(self.chain,extra,"CommandsNotes")
        row=schedules.raw(saved["id"])
        self.assertEqual(schedules.approval_problem(row,NOW)[0],"needs_approval")
        log_id=schedules.add_log(row["id"],schedules.iso(NOW),"running")
        with mock.patch.object(terminal,"start_chain") as start:
            result=scheduler.execute(row,NOW,log_id,False,NOW)
        start.assert_not_called()
        self.assertEqual(result["state"],"needs_approval")
        after=schedules.raw(row["id"])
        self.assertEqual(after["state"],"needs_approval")
        self.assertFalse(after["enabled"])
        self.assertEqual(schedules.log(row["id"])[0]["state"],"needs_approval")
        self.assertIn("changed after it was approved",scheduler.notices()["notices"][0]["message"])
        with self.assertRaisesRegex(ValueError,"changed"):schedules.enable(row["id"],True,NOW)
    def test_approval_expires_after_thirty_days(self):
        saved=self.approve()
        row=schedules.raw(saved["id"])
        self.assertIsNone(schedules.approval_problem(row,NOW+timedelta(days=29)))
        self.assertEqual(schedules.approval_problem(row,NOW+timedelta(days=30,minutes=1))[0],"expired")
    def test_out_of_scope_profile_is_skipped_never_overridden(self):
        saved=self.approve()
        row=schedules.raw(saved["id"])
        gate=FakeGate();gate.verdicts[self.db]="out_of_scope"
        log_id=schedules.add_log(row["id"],schedules.iso(NOW),"running")
        calls=[]
        def start_chain(shell_id,items,policy,source,chain_name,profile,playbook_id,values,selections,project_uid):
            calls.append({"items":items,"source":source,"profile":profile,"values":values})
            return {"chain_id":"chainabc"+str(len(calls))}
        with install_gate(gate),mock.patch.object(terminal,"start_chain",start_chain),mock.patch.object(terminal,"chain_status",lambda chain_id:{"active":False,"steps":[{"state":"done"}],"failed":0}):
            result=scheduler.execute(row,NOW,log_id,False,NOW)
        self.assertEqual(len(calls),1)
        self.assertEqual(calls[0]["source"],"schedule")
        self.assertEqual(calls[0]["profile"]["target_id"],self.web)
        self.assertEqual(calls[0]["items"][1]["stored_command"],"hydra -p {Password} {IPv4} ssh")
        self.assertIn(SECRET,calls[0]["items"][1]["command"])
        self.assertTrue(all(context["path"]=="schedule" for _commands,context in gate.calls))
        self.assertEqual(result["state"],"partial")
        entry=schedules.log(row["id"])[0]
        states={item["name"]:item["state"] for item in entry["summary"]["targets"]}
        self.assertEqual(states,{"web01":"done","db01":"skipped"})
        self.assertIn("Out of scope",json.dumps(entry["summary"]))
        self.assertNotIn(SECRET,json.dumps(entry))
        self.assertNotIn(SECRET,json.dumps(scheduler.notices()))
    def test_unsafe_value_skips_the_profile(self):
        from Cores.Services import targets_service as targets
        store=targets.Store()
        row=store.get_target(self.db)
        store.upsert_target(self.db,row["name"],row.get("status") or "not_used",{"IPv4":"192.0.2.20;id","Password":SECRET})
        found=schedules.plan(self.payload(),NOW)
        states={item["name"]:item["state"] for item in found["targets"]}
        self.assertEqual(states["db01"],"skipped")
        self.assertEqual(found["risks"]["unsafe_values"],["IPv4"])
    def test_diagram_chain_plans_and_runs_through_the_flow_service(self):
        from Cores.Services import flow_service
        graph={"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"n2","type":"command","title":"Ping","config":{"commands":[{"text":"ping -c 1 {IPv4}"}]}},{"id":"n3","type":"approval"}],"edges":[]}
        def plan(chain_id,graph=None,from_node=None,selections=None,target_id=None):
            address="192.0.2.10" if target_id==self.web else "192.0.2.20"
            return {"commands":[{"text":"ping -c 1 {IPv4}","title":"Ping","resolved":"ping -c 1 "+address,"shown":"ping -c 1 "+address,"destructive":False,"unsafe":[]}],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":1,"scripts":[],"actions":[],"fingerprint":"flowfp"}
        runs=[]
        with mock.patch.object(schedules,"has_diagram",lambda chain_id:True),mock.patch.object(flow_service,"get",lambda chain_id:{"graph":graph}),mock.patch.object(flow_service,"plan",plan):
            found=schedules.plan(self.payload(),NOW)
            self.assertEqual(found["kind"],"diagram")
            self.assertEqual(found["risks"]["approval_steps"],1)
            saved=schedules.save(self.payload(),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)
            row=schedules.raw(saved["id"])
            self.assertEqual(row["kind"],"diagram")
            with mock.patch.object(flow_service,"run",lambda chain_id,opts:runs.append(opts) or {"run_id":"run"+str(len(runs))}),mock.patch.object(flow_service,"wait",lambda run_id,timeout=30:{"state":"done"}),mock.patch.object(flow_service,"run_status",lambda run_id,since=0:{"state":"done"}):
                result=scheduler.execute(row,NOW,schedules.add_log(row["id"],schedules.iso(NOW),"running"),False,NOW)
        self.assertEqual(result["state"],"done")
        self.assertEqual([opts["target_id"] for opts in runs],[self.web,self.db])
        self.assertTrue(all(opts["source"]=="schedule" and opts["confirmed"] and opts["fingerprint"]=="flowfp" for opts in runs))
    def test_diagram_http_destinations_are_in_the_scope_check_and_the_run_carries_the_project(self):
        from Cores.Services import flow_engine
        from Cores.Services import flow_service
        graph={"schema":2,"nodes":[{"id":"n1","type":"start"},{"id":"h1","type":"http","config":{"url":"http://{IPv4}/"}}],"edges":[]}
        def plan(chain_id,graph=None,from_node=None,selections=None,target_id=None):
            address="192.0.2.10" if target_id==self.web else "203.0.113.9"
            return {"commands":[],"missing":[],"choose":[],"new_values":[],"blocked":"","needs_review":False,"approvals":0,"scripts":[],"actions":[{"node":"h1","title":"Fetch","type":"http","summary":"HEAD http://"+address+"/ (TLS not verified)"},{"node":"w1","title":"Write","type":"file_write","summary":"Write file out.txt (overwrite)"}],"fingerprint":"flowfp"}
        gate=FakeGate();gate.verdicts[self.db]="out_of_scope"
        project="pj_"+"b"*16
        prepared=[]
        with install_gate(gate),mock.patch.object(schedules,"has_diagram",lambda chain_id:True),mock.patch.object(flow_service,"get",lambda chain_id:{"graph":graph}),mock.patch.object(flow_service,"plan",plan):
            found=schedules.plan(self.payload(project_uid=project),NOW)
            self.assertIn((["http://192.0.2.10/"],self.web),[(commands_list,context["target_id"]) for commands_list,context in gate.calls])
            self.assertIn((["http://203.0.113.9/"],self.db),[(commands_list,context["target_id"]) for commands_list,context in gate.calls])
            self.assertEqual({item["name"]:item["state"] for item in found["targets"]},{"web01":"ready","db01":"skipped"})
            saved=schedules.save(self.payload(project_uid=project),{"confirm":True,"fingerprint":found["fingerprint"]},NOW)
            row=schedules.raw(saved["id"])
            with mock.patch.object(flow_engine,"prepare_scope",lambda chain_id,context:prepared.append((chain_id,context))),mock.patch.object(flow_service,"run",lambda chain_id,opts:{"run_id":"run1"}),mock.patch.object(flow_service,"wait",lambda run_id,timeout=30:{"state":"done"}),mock.patch.object(flow_service,"run_status",lambda run_id,since=0:{"state":"done"}):
                scheduler.execute(row,NOW,schedules.add_log(row["id"],schedules.iso(NOW),"running"),False,NOW)
        self.assertEqual([(self.chain,{"project_uid":project,"allow":False,"path":"schedule"})],prepared)
    def test_pause_project_and_delete(self):
        payload=self.payload(project_uid="pj_"+"a"*16)
        saved=self.approve(payload)
        self.assertEqual(schedules.pause_project("pj_"+"a"*16),{"paused":1})
        self.assertFalse(schedules.raw(saved["id"])["enabled"])
        with self.assertRaises(ValueError):schedules.pause_project("nope")
        self.assertTrue(schedules.delete(saved["id"]))
        self.assertEqual(schedules.list_schedules(),[])
    def test_list_filters_and_choices(self):
        self.approve()
        self.approve(self.payload(name="Rescan",kind="rescan",command_id=self.scan,command_src="CommandsNotes",target_ids=[self.web]))
        self.assertEqual([row["name"] for row in schedules.list_schedules({"kind":"rescan"})],["Rescan"])
        self.assertEqual([row["name"] for row in schedules.list_schedules({"chain_id":self.chain})],["Nightly"])
        options=schedules.choices(self.workspace)
        self.assertIn({"id":self.chain,"name":"Nightly recon","diagram":False},options["chains"])
        self.assertEqual([item["id"] for item in options["commands"]],[self.scan])
        self.assertEqual({item["name"] for item in options["profiles"]},{"web01","db01"})
    def test_mcp_tool_is_read_only_and_masked(self):
        from Cores.Bridge import mcp_schedule_tools as tools
        from Cores.Services import ai_service
        self.assertIn("schedules_list",ai_service.PERMISSION_TOOL_MAP["chains_read"])
        self.assertIn("chains_list",ai_service.PERMISSION_TOOL_MAP["chains_read"])
        self.approve()
        registered={}
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    registered[function.__name__]=function
                    return function
                return wrap
        checks=[]
        tools.register(Server(),lambda name,arguments,**_keywords:checks.append(name))
        self.assertEqual(list(registered),["schedules_list"])
        out=registered["schedules_list"]()
        self.assertEqual(checks,["schedules_list"])
        self.assertEqual(out["items"][0]["name"],"Nightly")
        self.assertNotIn("approval",out["items"][0])
if __name__=="__main__":unittest.main()
