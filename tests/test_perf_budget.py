import json,os,shutil,subprocess,sys,tempfile,unittest
from unittest import mock
from _isolate import ROOT
from _osint_fixture import OsintCase,future
from Cores.Bridge import osint_api
from Cores.Services import targets_service
from Cores.Services.osint import actions,policy
from Cores.Services.projects import store as projects_store
sys.path.insert(0,os.path.join(ROOT,"tools"))
import perf_budget
class OsintOverviewTests(OsintCase):
    def test_the_overview_reads_every_authorization_in_one_query(self):
        ok,message,other=targets_service.Store().create_profile_target("Second Corp","organization")
        self.assertTrue(ok,message)
        ended=projects_store.create({"name":"Ended","end_date":future(-5)})
        policy.authorize(self.workspace_id,other["id"],ended["uid"],"SOW-OLD",future(30))
        ok,message,plain=targets_service.Store().create_profile_target("Third Corp","organization")
        expected={row["id"]:policy.authorization(self.workspace_id,row["id"]) for row in targets_service.Store().targets}
        with mock.patch.object(policy,"_stored_authorization",side_effect=AssertionError("one query per target")):
            items=actions.overview(targets_service.Store())["items"]
        states={item["target_id"]:(item["authorization"],item["retention_date"]) for item in items}
        self.assertEqual({target_id:(state["state"],state["retention_date"]) for target_id,state in expected.items()},states)
        self.assertEqual("authorized",states[self.target_id][0])
        self.assertEqual("project_ended",states[other["id"]][0])
        self.assertEqual("not_authorized",states[plain["id"]][0])
    def test_the_bulk_reader_matches_the_single_reader(self):
        found=policy.authorizations(self.workspace_id)
        self.assertEqual({self.target_id:policy.authorization(self.workspace_id,self.target_id)},found)
        self.assertEqual({},policy.authorizations("no-such-workspace"))
class OsintStoreCacheTests(OsintCase):
    def test_osint_calls_share_one_store_until_the_workspace_changes(self):
        api=osint_api.OsintAPI()
        real=targets_service.Store
        made=[]
        def counting(*arguments,**keywords):
            made.append(1)
            return real(*arguments,**keywords)
        with mock.patch.object(osint_api._targets_service,"Store",side_effect=counting):
            api.held_list(self.target_id)
            api.held_list(self.target_id)
            api.view(self.target_id,{})
            self.assertEqual(1,len(made))
            ok,message,_row=real().create_profile_target("Fresh Corp","organization")
            self.assertTrue(ok,message)
            names={item["name"] for item in api.overview()["items"]}
            self.assertEqual(2,len(made))
        self.assertIn("Fresh Corp",names)
class BudgetMathTests(unittest.TestCase):
    def pages(self,first=100.0,warm=40.0,error=""):
        call={"first_ms":first,"warm_ms":warm,"bytes":10}
        if error:call["error"]=error
        return {"notes":{"first_ms":first,"warm_ms":warm,"calls":{"notes.sidebar":call}}}
    def entry(self,milestone,platform_name="windows",pages=None):return {"milestone":milestone,"platform":platform_name,"encrypted":False,"recorded_at":"2026-12-17T20:00:00+00:00","workload":{"notes":10},"pages":pages or self.pages()}
    def test_budgets_round_up_with_headroom_and_a_floor(self):
        self.assertEqual(50,perf_budget.round_budget(1))
        self.assertEqual(160,perf_budget.round_budget(101))
        self.assertEqual(1500,perf_budget.round_budget(1000))
        self.assertEqual(15000,perf_budget.round_budget(9900))
        self.assertEqual({"pages":{"notes":150},"calls":{"notes notes.sidebar":60}},perf_budget.budgets_from(self.pages()))
    def test_over_budget_names_pages_calls_and_errors(self):
        budgets={"pages":{"notes":120},"calls":{"notes notes.sidebar":30}}
        found=perf_budget.over_budget(self.pages(130,35,"ValueError: boom"),budgets)
        self.assertEqual(["page","call","error"],[item["kind"] for item in found])
        self.assertEqual([],perf_budget.over_budget(self.pages(100,20),budgets))
    def test_history_keeps_one_run_per_milestone_and_platform(self):
        document=perf_budget.load_document(os.path.join(tempfile.gettempdir(),"loya-no-such-perf-file.json"))
        perf_budget.record(document,self.entry("3.9"),False)
        first_budgets=json.loads(json.dumps(document["budgets"]["windows"]))
        perf_budget.record(document,self.entry("3.9",pages=self.pages(500,300)),False)
        perf_budget.record(document,self.entry("4.0"),False)
        perf_budget.record(document,self.entry("3.9","linux"),False)
        self.assertEqual([("3.9","linux"),("3.9","windows"),("4.0","windows")],[(item["milestone"],item["platform"]) for item in document["history"]])
        self.assertEqual(500,next(item for item in document["history"] if item["milestone"]=="3.9" and item["platform"]=="windows")["pages"]["notes"]["first_ms"])
        self.assertEqual(first_budgets,document["budgets"]["windows"])
        self.assertTrue(next(item for item in document["history"] if item["milestone"]=="3.9" and item["platform"]=="windows")["over_budget"])
        perf_budget.record(document,self.entry("4.0",pages=self.pages(500,300)),True)
        self.assertEqual(750,document["budgets"]["windows"]["pages"]["notes"])
        self.assertIn("linux",document["budgets"])
    def test_the_real_data_folder_is_refused(self):
        with mock.patch.object(perf_budget,"real_data_dir",return_value=os.path.realpath(os.path.join(tempfile.gettempdir()))):
            folder=tempfile.mkdtemp(prefix="loya_perf_refuse_")
            try:
                with mock.patch("bench_profiles.isolate",return_value=folder),mock.patch("Cores.common_db.data_dir",return_value=os.path.join(tempfile.gettempdir())):
                    with self.assertRaisesRegex(perf_budget.PerfError,"inside the app|refusing"):perf_budget.isolate(folder)
            finally:shutil.rmtree(folder,ignore_errors=True)
class PerfRunTests(unittest.TestCase):
    def test_a_small_run_writes_results_and_never_touches_the_real_data(self):
        work=tempfile.mkdtemp(prefix="loya_perf_test_")
        output=os.path.join(work,"perf.json")
        real=os.path.join(ROOT,"Data")
        before=sorted(os.listdir(real)) if os.path.isdir(real) else None
        try:
            environment=dict(os.environ,PYTHONDONTWRITEBYTECODE="1")
            result=subprocess.run([sys.executable,os.path.join(ROOT,"tools","perf_budget.py"),"--milestone","test","--scale","0.004","--repeat","2","--pages","notes","intel","terminal_history","--work",work,"--output",output,"--check"],capture_output=True,text=True,env=environment,timeout=900)
            self.assertEqual(0,result.returncode,result.stdout[-2000:]+result.stderr[-4000:])
            with open(output,encoding="utf-8") as handle:document=json.load(handle)
            entry=document["history"][0]
            self.assertEqual(("test",["notes","intel","terminal_history"]),(entry["milestone"],list(entry["pages"])))
            self.assertIn("notes.sidebar",entry["pages"]["notes"]["calls"])
            self.assertFalse([call for page in entry["pages"].values() for call in page["calls"].values() if call.get("error")])
            self.assertIn("terminal_job_scrub",entry["startup"])
            self.assertIn("notes",document["budgets"][entry["platform"]]["pages"])
            self.assertEqual(["perf.json"],sorted(os.listdir(work)))
            self.assertEqual(before,sorted(os.listdir(real)) if os.path.isdir(real) else None)
        finally:shutil.rmtree(work,ignore_errors=True)
if __name__=="__main__":unittest.main()
