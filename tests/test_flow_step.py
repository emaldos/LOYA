import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from _flow_helpers import node,graph,wait_until
from Cores import common_db
from Cores.Services import flow_engine as engine
from Cores.Services import flow_service as flows
from Cores.Services import flow_store as store
from Cores.Services import playbooks_service as chains
from Cores.Services import terminal_service as terminal
def setter(node_id,name,value):
    return node(node_id,"set",assign=[{"var":name,"value":value}])
def three():
    return graph([setter("a","one","1"),setter("b","two","2"),setter("c","three","3")],["start.out>a","a.out>b","b.out>c"])
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.started=[]
    def tearDown(self):
        common_db.set_locked(False)
        flows.stop_all("test teardown")
        for run in self.started+list(engine._runs.values()):
            run.stop("test teardown")
            run.finished.wait(10)
        engine._runs.clear();del engine._unsaved[:]
        terminal.clear_batch_output()
        self.iso.stop()
    def start(self,flow_graph,**keywords):
        keywords.setdefault("name","Step chain")
        run=engine.start_run(flow_graph,**keywords)
        self.started.append(run)
        return run
    def held_at(self,run,node_id):
        return wait_until(lambda:run.status()["state"]=="paused" and run.status()["step"]["next"]==node_id)
    def states(self,run):
        return {key:value["state"] for key,value in run.status()["nodes"].items()}
class EngineStepTests(Base):
    def test_a_step_run_waits_before_the_first_real_node(self):
        run=self.start(three(),step=True)
        self.assertTrue(self.held_at(run,"a"))
        status=run.status()
        self.assertEqual({"start":"success","a":"pending","b":"pending","c":"pending"},self.states(run))
        self.assertEqual((True,"a",None,"start"),(status["step"]["on"],status["step"]["next"],status["step"]["until"],status["step"]["last"]["node"]))
        self.assertEqual({},status["vars"])
    def test_each_step_runs_exactly_one_node_and_shows_what_the_next_one_receives(self):
        run=self.start(three(),step=True)
        self.assertTrue(self.held_at(run,"a"))
        self.assertTrue(run.step())
        self.assertTrue(self.held_at(run,"b"))
        status=run.status()
        self.assertEqual({"start":"success","a":"success","b":"pending","c":"pending"},self.states(run))
        self.assertEqual(("a",{"one":"1"}),(status["step"]["last"]["node"],status["vars"]))
        self.assertTrue(run.step())
        self.assertTrue(self.held_at(run,"c"))
        self.assertEqual({"one":"1","two":"2"},run.status()["vars"])
        self.assertTrue(run.step())
        self.assertTrue(run.finished.wait(10))
        self.assertEqual(("done",{"one":"1","two":"2","three":"3"}),(run.status()["state"],run.status()["vars"]))
    def test_continue_runs_to_the_end_without_another_stop(self):
        run=self.start(three(),step=True)
        self.assertTrue(self.held_at(run,"a"))
        self.assertTrue(run.resume())
        self.assertTrue(run.finished.wait(10))
        status=run.status()
        self.assertEqual(("done",False,None),(status["state"],status["step"]["on"],status["step"]["next"]))
    def test_run_to_here_stops_before_that_node_only(self):
        run=self.start(three(),step=True)
        self.assertTrue(self.held_at(run,"a"))
        with self.assertRaises(ValueError):run.run_to("nope")
        with self.assertRaises(ValueError):run.run_to("start")
        self.assertTrue(run.run_to("c"))
        self.assertTrue(self.held_at(run,"c"))
        self.assertEqual({"start":"success","a":"success","b":"success","c":"pending"},self.states(run))
        self.assertTrue(run.step())
        self.assertTrue(run.finished.wait(10))
    def test_a_stepped_run_never_passes_an_approval_node_on_its_own(self):
        flow_graph=graph([node("ask","approval",message="go?"),setter("yes","answer","approved"),setter("no","answer","rejected")],["start.out>ask","ask.approved>yes","ask.rejected>no"])
        run=self.start(flow_graph,step=True)
        self.assertTrue(self.held_at(run,"ask"))
        self.assertTrue(run.step())
        self.assertTrue(wait_until(lambda:run.status()["state"]=="waiting_approval"))
        self.assertFalse(run.step())
        self.assertFalse(run.run_to("yes"))
        self.assertEqual("waiting",run.status()["nodes"]["ask"]["state"])
        self.assertEqual("pending",run.status()["nodes"]["yes"]["state"])
        self.assertTrue(run.approve("ask",False))
        self.assertTrue(self.held_at(run,"no"))
        self.assertTrue(run.step())
        self.assertTrue(run.finished.wait(10))
        self.assertEqual(({"answer":"rejected"},"skipped"),(run.status()["vars"],run.status()["nodes"]["yes"]["state"]))
    def test_a_held_step_run_can_be_stopped(self):
        run=self.start(three(),step=True)
        self.assertTrue(self.held_at(run,"a"))
        self.assertTrue(run.stop())
        self.assertTrue(run.finished.wait(10))
        self.assertEqual(("cancelled","skipped"),(run.status()["state"],run.status()["nodes"]["a"]["state"]))
        self.assertFalse(run.step())
    def test_a_dry_run_is_never_stepped(self):
        run=self.start(three(),step=True,mode="dry")
        self.assertTrue(run.finished.wait(10))
        self.assertEqual(("done",False),(run.status()["state"],run.status()["step"]["on"]))
        self.assertFalse(run.step())
    def test_a_normal_run_does_not_stop_and_reports_step_off(self):
        run=self.start(three())
        self.assertTrue(run.finished.wait(10))
        self.assertEqual(("done",{"on":False,"next":None,"until":None,"last":None}),(run.status()["state"],run.status()["step"]))
    def test_step_on_a_running_run_holds_before_the_next_node(self):
        flow_graph=graph([node("w","wait",seconds=1),setter("b","two","2")],["start.out>w","w.out>b"])
        run=self.start(flow_graph)
        self.assertTrue(wait_until(lambda:run.status()["nodes"]["w"]["state"]=="running"))
        self.assertTrue(run.step())
        self.assertTrue(self.held_at(run,"b"))
        self.assertEqual("pending",run.status()["nodes"]["b"]["state"])
        self.assertTrue(run.resume())
        self.assertTrue(run.finished.wait(10))
    def test_time_held_at_a_step_does_not_count_against_the_run_timeout(self):
        run=self.start(graph([setter("a","one","1")],["start.out>a"],run_timeout=1),step=True)
        self.assertTrue(self.held_at(run,"a"))
        self.assertFalse(wait_until(lambda:run.status()["state"]!="paused",timeout=2.5,step=0.1))
        self.assertTrue(run.step())
        self.assertTrue(run.finished.wait(10))
        self.assertEqual("done",run.status()["state"])
class ServiceStepTests(Base):
    def diagram(self,name,flow_graph):
        chain_id=chains.create_playbook(name)
        store.save_graph(chain_id,flow_graph)
        return chain_id
    def test_step_needs_the_same_confirmation_as_a_normal_run(self):
        chain_id=self.diagram("Stepped",three())
        with self.assertRaises(ValueError):flows.run(chain_id,{"step":True})
        self.assertEqual([],flows.active_runs())
    def test_only_a_manual_real_run_is_stepped(self):
        chain_id=self.diagram("Stepped",three())
        for source in ("ai","schedule","caller","live"):
            started=flows.run(chain_id,{"confirmed":True,"step":True,"source":source})
            self.assertEqual("done",flows.wait(started["run_id"],10)["state"],source)
        started=flows.run(chain_id,{"confirmed":True,"step":"yes"})
        self.assertEqual("done",flows.wait(started["run_id"],10)["state"])
        started=flows.run(chain_id,{"mode":"dry","step":True})
        self.assertEqual("done",flows.wait(started["run_id"],10)["state"])
    def test_step_controls_through_the_service(self):
        chain_id=self.diagram("Stepped",three())
        run_id=flows.run(chain_id,{"confirmed":True,"step":True})["run_id"]
        self.assertTrue(wait_until(lambda:flows.run_status(run_id)["step"]["next"]=="a"))
        self.assertTrue(flows.step(run_id))
        self.assertTrue(wait_until(lambda:flows.run_status(run_id)["step"]["next"]=="b"))
        with self.assertRaises(ValueError):flows.run_to(run_id,"../x")
        with self.assertRaises(ValueError):flows.run_to(run_id,"missing")
        self.assertTrue(flows.run_to(run_id,"c"))
        self.assertTrue(wait_until(lambda:flows.run_status(run_id)["step"]["next"]=="c"))
        self.assertTrue(flows.resume(run_id))
        self.assertEqual("done",flows.wait(run_id,10)["state"])
        self.assertFalse(flows.step(run_id))
        with self.assertRaises(ValueError):flows.step("no-such-run")
    def test_the_bridge_only_passes_a_true_step_flag_for_a_manual_run(self):
        from Cores.Bridge.flows_api import FlowsAPI
        chain_id=self.diagram("Stepped",three())
        bridge=FlowsAPI()
        for options in ({"confirmed":True,"step":1},{"confirmed":True,"step":True,"source":"caller"},{"mode":"dry","step":True}):
            started=bridge.run(chain_id,dict(options))
            self.assertEqual("done",flows.wait(started["run_id"],10)["state"],options)
        claimed=bridge.run(chain_id,{"confirmed":True,"step":True,"source":"schedule"})
        self.assertTrue(wait_until(lambda:bridge.run_status(claimed["run_id"])["step"]["next"]=="a"))
        self.assertEqual("manual",bridge.run_status(claimed["run_id"])["source"])
        self.assertTrue(bridge.stop(claimed["run_id"]))
        flows.wait(claimed["run_id"],10)
        started=bridge.run(chain_id,{"confirmed":True,"step":True})
        self.assertTrue(wait_until(lambda:bridge.run_status(started["run_id"])["step"]["next"]=="a"))
        self.assertTrue(bridge.step(started["run_id"]))
        self.assertTrue(bridge.run_to(started["run_id"],"c"))
        self.assertTrue(wait_until(lambda:bridge.run_status(started["run_id"])["step"]["next"]=="c"))
        self.assertTrue(bridge.resume(started["run_id"]))
        self.assertEqual("done",flows.wait(started["run_id"],10)["state"])
if __name__=="__main__":unittest.main()
