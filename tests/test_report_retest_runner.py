import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import json,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import evidence_service as evidence
from Cores.Services import reports_service as reports
from Cores.Services import report_retest_runner as runner
from Cores.Bridge.reports_api import ReportsAPI
ORIGINAL_OUTPUT="PORT STATE SERVICE\n80/tcp open http\n8443/tcp open tomcat\nTomcat 9.0.31 vulnerable\n"
class FakeTerminal:
    def __init__(self):
        self.started=[];self.jobs={};self.outputs={};self.refuse=None
    def start_batch(self,shell_id,items,max_concurrent=None,source="batch",project_uid="",scope_token=None):
        if self.refuse is not None:raise self.refuse
        self.started.append({"items":items,"source":source,"project_uid":project_uid,"scope_token":scope_token})
        for item in items:self.jobs[item["job_key"]]={"state":"running","exit_code":None,"started_at":"2026-12-17T01:00:00+00:00","ended_at":"","cwd":""}
        return {"job_keys":[item["job_key"] for item in items],"concurrency":1}
    def get_job(self,job_key):return self.jobs.get(job_key)
    def batch_output(self,job_key,full=False):return self.outputs.get(job_key,"")
    def finish(self,job_key,output,code=0,state="done"):
        self.jobs[job_key].update({"state":state,"exit_code":code,"ended_at":"2026-12-17T01:00:05+00:00"});self.outputs[job_key]=output
class FakeFlows:
    def __init__(self):self.runs={};self.chains={7}
    def get(self,chain_id):
        if int(chain_id) not in self.chains:raise ValueError("No such chain.")
        return {"id":int(chain_id)}
    def run_status(self,run_id,since=0):
        if run_id not in self.runs:raise ValueError("No such run.")
        return self.runs[run_id]
    def run_log_text(self,run_id):return "run log of "+run_id
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start();evidence._streams.clear();runner.reset()
        self.api=ReportsAPI();self.terminal=FakeTerminal();self.flows=FakeFlows();self.audit=[]
        self.patches=[mock.patch.object(runner,"_terminal",lambda:self.terminal),mock.patch.object(runner,"_flows",lambda:self.flows),mock.patch.object(runner,"_audit",lambda event,detail,success=True:self.audit.append((event,detail)))]
        for patch in self.patches:patch.start()
        self.rid=self.api.create({"title":"Original","template_id":"web_app"})["id"]
        self.proof=evidence.save_job({"session_id":"s1","job_key":"j1","command":"nmap -sV 10.0.0.5","output":ORIGINAL_OUTPUT,"exit_code":0})
        self.with_command=self.api.finding_add(self.rid,{"title":"Old Tomcat","severity":"high","evidence":[{"evidence_uid":self.proof["uid"],"caption":"scan"}]})
        self.by_hand=self.api.finding_add(self.rid,{"title":"Weak password policy","severity":"medium"})
        self.from_chain=self.api.finding_add(self.rid,{"title":"Open share","severity":"low","description":"<pre>share public is readable</pre>","tags":["chain-draft"]})
        self.chain_run("run-old-1",[self.from_chain["id"]])
        self.retest=self.api.start_retest(self.rid)
        by_title={finding["title"]:finding for finding in self.retest["findings"]}
        self.command_copy=by_title["Old Tomcat"];self.manual_copy=by_title["Weak password policy"];self.chain_copy=by_title["Open share"]
    def tearDown(self):
        for patch in self.patches:patch.stop()
        runner.reset();evidence._streams.clear();common_db.set_locked(False);self.isolated.stop()
    def chain_run(self,run_id,finding_ids,state="done",playbook_id=7):
        data={"run_id":run_id,"playbook_id":playbook_id,"state":state,"nodes":{"n"+str(index):{"output":{"result":{"action":"finding","finding_id":finding_id}}} for index,finding_id in enumerate(finding_ids)}}
        self.flows.runs[run_id]=data
        con=common_db.connect(common_db.db_path())
        try:
            con.execute("INSERT INTO ChainRuns(run_id,playbook_id,chain_name,mode,state,source,target,started_at,ended_at,data) VALUES(?,?,?,?,?,?,?,?,?,?)",(run_id,playbook_id,"Share sweep","run",state,"manual","fs01","2026-12-01T10:00:00","2026-12-01T10:01:00",json.dumps(data)))
            con.commit()
        finally:
            con.close()
    def run_command(self,output,code=0,state="done"):
        started=self.api.retest_start(self.command_copy["id"],True)
        self.terminal.finish(started["run_key"],output,code,state)
        return started["run_key"]
class PlanTests(Base):
    def test_plan_names_the_origin_of_every_finding(self):
        plan=self.api.retest_plan(self.retest["id"])
        self.assertTrue(plan["is_retest"])
        by_id={item["finding_id"]:item for item in plan["items"]}
        self.assertEqual("command",by_id[self.command_copy["id"]]["origin"])
        self.assertEqual("nmap -sV 10.0.0.5",by_id[self.command_copy["id"]]["command"])
        self.assertEqual("chain",by_id[self.chain_copy["id"]]["origin"])
        self.assertEqual(7,by_id[self.chain_copy["id"]]["chain_id"])
        self.assertEqual("manual",by_id[self.manual_copy["id"]]["origin"])
        self.assertIn("No terminal command",by_id[self.manual_copy["id"]]["reason"])
        self.assertEqual({"command":1,"chain":1,"manual":1},plan["counts"])
    def test_plan_for_one_finding(self):
        plan=self.api.retest_plan(self.retest["id"],[self.manual_copy["id"]])
        self.assertEqual([self.manual_copy["id"]],[item["finding_id"] for item in plan["items"]])
    def test_plan_runs_nothing_and_audits_nothing(self):
        self.api.retest_plan(self.retest["id"])
        self.assertEqual([],self.terminal.started);self.assertEqual([],self.audit)
    def test_a_deleted_chain_is_manual(self):
        self.flows.chains.clear()
        item=self.api.retest_plan(self.retest["id"],[self.chain_copy["id"]])["items"][0]
        self.assertEqual("manual",item["origin"]);self.assertIn("no longer exists",item["reason"])
    def test_an_import_without_a_command_is_manual(self):
        finding=self.api.finding_add(self.rid,{"title":"Imported","source":{"kind":"nessus","ref":"scan.nessus"}})
        item=self.api.retest_plan(self.rid,[finding["id"]])["items"][0]
        self.assertEqual("manual",item["origin"]);self.assertIn("nessus import",item["reason"])
class RunTests(Base):
    def test_nothing_runs_without_the_confirmation(self):
        for value in (False,None,"yes",1):
            with self.assertRaisesRegex(ValueError,"Confirm the retest list"):self.api.retest_start(self.command_copy["id"],value)
        with self.assertRaisesRegex(ValueError,"Confirm the retest list"):self.api.retest_chain_request(self.chain_copy["id"])
        self.assertEqual([],self.terminal.started);self.assertEqual([],self.audit)
    def test_a_manual_finding_cannot_be_run(self):
        with self.assertRaisesRegex(ValueError,"by hand"):self.api.retest_start(self.manual_copy["id"],True)
        self.assertEqual([],self.terminal.started)
    def test_the_command_goes_through_the_terminal_batch_path_without_a_scope_token(self):
        started=self.api.retest_start(self.command_copy["id"],True)
        call=self.terminal.started[0]
        self.assertEqual("nmap -sV 10.0.0.5",call["items"][0]["command"]);self.assertEqual("retest",call["source"]);self.assertIsNone(call["scope_token"])
        self.assertEqual(started["run_key"],call["items"][0]["job_key"])
        self.assertEqual("report_retest_run",self.audit[0][0]);self.assertIn("nmap -sV 10.0.0.5",self.audit[0][1])
        self.assertFalse(self.api.retest_status(started["run_key"])["finished"])
    def test_a_scope_refusal_reaches_the_page_and_nothing_is_recorded(self):
        from Cores.Services.scope import gate
        self.terminal.refuse=ValueError("2 hosts out of scope ["+gate.MARKER+"{}]")
        with self.assertRaisesRegex(ValueError,"out of scope"):self.api.retest_start(self.command_copy["id"],True)
        self.assertEqual([],self.audit);self.assertEqual({},runner._RUNS)
    def test_same_output_proposes_still_open_and_saves_the_evidence(self):
        key=self.run_command(ORIGINAL_OUTPUT)
        self.assertTrue(self.api.retest_status(key)["finished"])
        result=self.api.retest_collect(key)
        self.assertEqual("not_fixed",result["proposal"]);self.assertEqual("Still open",result["proposal_label"])
        finding=self.api.finding_get(self.command_copy["id"])
        self.assertEqual([result["evidence_uid"]],[entry["evidence_uid"] for entry in finding["retest_evidence"]])
        self.assertEqual("",finding["retest_status"])
        saved=evidence.get(result["evidence_uid"])
        self.assertEqual("retest",saved["source"]);self.assertIn("8443/tcp open tomcat",saved["content"])
        self.assertEqual(result,self.api.retest_collect(key))
        self.assertEqual(1,len(self.api.finding_get(self.command_copy["id"])["retest_evidence"]))
    def test_gone_output_proposes_fixed(self):
        result=self.api.retest_collect(self.run_command("PORT STATE SERVICE\n80/tcp closed http\n"))
        self.assertEqual("fixed",result["proposal"])
        self.assertIn("Tomcat 9.0.31 vulnerable",result["removed"]);self.assertIn("80/tcp closed http",result["added"])
        self.assertEqual("report_retest_result",self.audit[-1][0]);self.assertIn("proposed Fixed",self.audit[-1][1])
    def test_a_small_change_stays_still_open(self):
        self.assertEqual("not_fixed",self.api.retest_collect(self.run_command(ORIGINAL_OUTPUT+"Nmap done at 02:00\n"))["proposal"])
    def test_a_killed_or_unstarted_run_proposes_nothing(self):
        self.assertEqual("",self.api.retest_collect(self.run_command("",None,"failed"))["proposal"])
        runner.reset()
        self.assertEqual("",self.api.retest_collect(self.run_command("partial",None,"killed"))["proposal"])
    def test_collect_waits_for_the_run(self):
        started=self.api.retest_start(self.command_copy["id"],True)
        with self.assertRaisesRegex(ValueError,"still going"):self.api.retest_collect(started["run_key"])
        with self.assertRaisesRegex(ValueError,"not known"):self.api.retest_collect("nope")
class ConfirmTests(Base):
    def test_the_status_only_changes_on_confirm_and_is_audited(self):
        key=self.run_command("PORT STATE SERVICE\n")
        self.api.retest_collect(key)
        self.assertEqual("retest",self.api.finding_get(self.command_copy["id"])["status"])
        updated=self.api.retest_confirm(self.command_copy["id"],"fixed",key)
        self.assertEqual("fixed",updated["retest_status"]);self.assertEqual("fixed",updated["status"]);self.assertTrue(updated["retest_date"])
        self.assertIn("proposed Fixed, confirmed Fixed",updated["retest_notes"])
        self.assertEqual("report_retest_status",self.audit[-1][0]);self.assertIn("set to Fixed",self.audit[-1][1])
        self.assertEqual({},runner._RUNS)
    def test_the_operator_can_overrule_the_proposal(self):
        key=self.run_command("PORT STATE SERVICE\n")
        self.api.retest_collect(key)
        updated=self.api.retest_confirm(self.command_copy["id"],"not_fixed",key)
        self.assertEqual("not_fixed",updated["retest_status"]);self.assertEqual("open",updated["status"])
        self.assertIn("proposed Fixed, confirmed Not fixed",updated["retest_notes"])
    def test_a_manual_finding_can_be_confirmed_without_a_run(self):
        updated=self.api.retest_confirm(self.manual_copy["id"],"partially_fixed")
        self.assertEqual("partially_fixed",updated["retest_status"]);self.assertIn("no proposal",self.audit[-1][1])
    def test_an_unknown_result_is_refused(self):
        with self.assertRaisesRegex(ValueError,"Pick Fixed"):self.api.retest_confirm(self.manual_copy["id"],"accepted")
        self.assertEqual([],self.audit)
class ChainTests(Base):
    def start_chain(self,run_id,finding_ids,state="done",playbook_id=7):
        request=self.api.retest_chain_request(self.chain_copy["id"],True)
        self.assertEqual(7,request["chain_id"])
        self.flows.runs[run_id]={"run_id":run_id,"playbook_id":playbook_id,"state":"running","nodes":{}}
        started=self.api.retest_chain_started(self.chain_copy["id"],run_id)
        self.flows.runs[run_id]={"run_id":run_id,"playbook_id":playbook_id,"state":state,"nodes":{"a":{"output":{"result":{"finding_id":finding_id}}} for finding_id in finding_ids}}
        return started["run_key"]
    def test_a_run_of_another_chain_is_refused(self):
        self.flows.runs["run-x"]={"run_id":"run-x","playbook_id":9,"state":"running","nodes":{}}
        with self.assertRaisesRegex(ValueError,"another chain"):self.api.retest_chain_started(self.chain_copy["id"],"run-x")
    def test_a_chain_that_raises_no_finding_proposes_fixed(self):
        key=self.start_chain("run-new-1",[])
        result=self.api.retest_collect(key)
        self.assertEqual("fixed",result["proposal"])
        finding=self.api.finding_get(self.chain_copy["id"])
        self.assertEqual(1,len(finding["retest_evidence"]))
        self.assertIn("run log of run-new-1",evidence.get(result["evidence_uid"])["content"])
    def test_a_chain_that_raises_the_finding_again_proposes_still_open(self):
        again=self.api.finding_add(self.rid,{"title":"Open share","description":"<pre>share public is readable</pre>","tags":["chain-draft"]})
        result=self.api.retest_collect(self.start_chain("run-new-2",[again["id"]]))
        self.assertEqual("not_fixed",result["proposal"]);self.assertEqual("No changes",result["summary"])
    def test_a_failed_chain_proposes_nothing_and_approvals_show(self):
        key=self.start_chain("run-new-3",[],"failed")
        self.assertEqual("",self.api.retest_collect(key)["proposal"])
        self.flows.runs["run-new-3"].update({"state":"running","approval":{"node":"a"}})
        self.assertTrue(self.api.retest_status(key)["waiting_approval"])
if __name__=="__main__":unittest.main()
