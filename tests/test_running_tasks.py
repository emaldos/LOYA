import os,sys,time,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import terminal_service as terminal
from Cores.Services import flow_engine,ext_agents_service
try:
    from Cores.Bridge import api
except Exception:
    api=None
_IS_WINDOWS=os.name=="nt"
def wait_for(condition,timeout=20.0,step=0.05):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=condition()
        if value:return value
        time.sleep(step)
    return condition()
def plain_shell():
    ids=[shell["id"] for shell in terminal.list_shells()]
    if _IS_WINDOWS:return "cmd" if "cmd" in ids else ids[0]
    return next((shell for shell in ids if shell in ("bash","sh","zsh")),ids[0])
def long_command(seconds=60):
    return ("ping -n "+str(seconds)+" 127.0.0.1 >nul") if _IS_WINDOWS else ("sleep "+str(seconds))
class _FakeFlowRun:
    def __init__(self):self.stopped=[]
    def stop(self,reason):self.stopped.append(reason);return True
class RunningTasksTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self._flow=(flow_engine.active_runs,flow_engine.get_run)
        self._agents=(ext_agents_service.active_runs,ext_agents_service.stop_run)
        self.flow_run=_FakeFlowRun()
        self.agent_stops=[]
        flow_engine.active_runs=lambda:[]
        ext_agents_service.active_runs=lambda:[]
    def tearDown(self):
        flow_engine.active_runs,flow_engine.get_run=self._flow
        ext_agents_service.active_runs,ext_agents_service.stop_run=self._agents
        for key in list(terminal._batch_procs):terminal.cancel_batch_job(key)
        for job in terminal.list_jobs():
            if job["state"]=="running":terminal.cancel_batch_job(job["job_key"])
        terminal.clear_batch_output()
        self.isolated.stop()
    def tasks(self):
        return {task["id"]:task for task in terminal.running_tasks()}
    def start_detached(self,key):
        terminal.start_batch(plain_shell(),[{"command":long_command(),"job_key":key,"label":"scan "+key}])
        runner=wait_for(lambda:terminal._runner_info(key),20)
        self.assertIsNotNone(runner,"the runner never started")
        return runner
    def test_nothing_running_means_no_tasks(self):
        self.assertEqual([],terminal.running_tasks())
        terminal.start_job("done1","tab1","whoami");terminal.finish_job("done1",0)
        self.assertEqual([],terminal.running_tasks())
    def test_a_terminal_command_can_only_be_stopped(self):
        terminal.start_job("t1","tab1","python3 -m http.server")
        task=self.tasks()["job:t1"]
        self.assertEqual("terminal",task["kind"])
        self.assertFalse(task["can_keep"])
        self.assertEqual("python3 -m http.server",task["name"])
        for field in ("id","name","kind","started","can_keep","target"):self.assertIn(field,task)
    def test_a_batch_job_with_a_live_runner_can_keep_running(self):
        self.start_detached("bkeep1")
        task=self.tasks()["job:bkeep1"]
        self.assertEqual("batch",task["kind"])
        self.assertTrue(task["can_keep"])
        self.assertEqual("scan bkeep1",task["name"])
    def test_a_queued_or_in_process_batch_job_is_stop_only(self):
        terminal.start_job("bq1","batch:cmd","echo queued","batch")
        self.assertFalse(self.tasks()["job:bq1"]["can_keep"])
    def test_a_chain_is_one_task_with_its_step(self):
        chain=terminal.start_chain(plain_shell(),[{"command":long_command()},{"command":"echo later"}],"stop",chain_name="Recon")
        self.assertTrue(wait_for(lambda:terminal._runner_info(chain["job_keys"][0]),20))
        tasks=self.tasks()
        task=tasks["chain:"+chain["chain_id"]]
        self.assertEqual("chain",task["kind"])
        self.assertEqual("Recon",task["name"])
        self.assertTrue(task["can_keep"])
        self.assertIn("step 1 of 2",task["detail"])
        self.assertFalse(any(key.startswith("job:") for key in tasks))
    def test_chain_diagram_runs_and_agents_are_stop_only(self):
        flow_engine.active_runs=lambda:[{"run_id":"runabc","name":"Web sweep","target":"acme.local","started_at":"2026-01-01T00:00:00+00:00","state":"running"}]
        ext_agents_service.active_runs=lambda:[{"id":"ag1","provider":"claude","session_id":"s","started":time.time()}]
        terminal._chain_insert("runabc",0,{"job_key":"fjob1","label":"","command":"nmap"},"cmd","flow","Web sweep")
        terminal._chain_begin_step("fjob1")
        tasks=self.tasks()
        self.assertEqual({"flow:runabc","agent:ag1"},set(tasks))
        self.assertFalse(tasks["flow:runabc"]["can_keep"])
        self.assertEqual("acme.local",tasks["flow:runabc"]["target"])
        self.assertFalse(tasks["agent:ag1"]["can_keep"])
        self.assertEqual("Claude Agent",tasks["agent:ag1"]["name"])
        self.assertTrue(tasks["agent:ag1"]["started"].startswith("20"))
    def test_close_decisions_stop_exactly_the_chosen_ids(self):
        kept=self.start_detached("bkeep2")
        stopped=self.start_detached("bstop2")
        terminal.start_job("t2","tab2","python3")
        flow_engine.active_runs=lambda:[{"run_id":"runxyz","name":"Sweep","target":"","started_at":"2026-01-01T00:00:00+00:00"}]
        flow_engine.get_run=lambda run_id:self.flow_run if run_id=="runxyz" else None
        ext_agents_service.active_runs=lambda:[{"id":"ag2","provider":"codex","session_id":"s","started":time.time()}]
        ext_agents_service.stop_run=lambda run_id,reason="":self.agent_stops.append(run_id) or True
        result=terminal.apply_close_decisions(["job:bkeep2","job:t2","agent:ag2"],["job:bstop2","flow:runxyz"])
        self.assertEqual(["job:bkeep2"],result["kept"])
        self.assertEqual({"job:bstop2","job:t2","flow:runxyz","agent:ag2"},set(result["stopped"]))
        self.assertEqual("killed",terminal.get_job("bstop2")["state"])
        self.assertEqual("killed",terminal.get_job("t2")["state"])
        self.assertEqual(1,len(self.flow_run.stopped))
        self.assertEqual(["ag2"],self.agent_stops)
        self.assertTrue(wait_for(lambda:not terminal.pid_alive(stopped["pid"]),15),"the stopped runner is still alive")
        time.sleep(0.5)
        self.assertTrue(terminal.pid_alive(kept["pid"]),"the kept runner was killed")
        self.assertEqual("running",terminal.get_job("bkeep2")["state"])
    def test_tasks_left_out_follow_their_default(self):
        self.start_detached("bkeep3")
        terminal.start_job("t3","tab3","cat")
        result=terminal.apply_close_decisions([],[])
        self.assertEqual(["job:bkeep3"],result["kept"])
        self.assertEqual(["job:t3"],result["stopped"])
    def test_keeping_a_chain_skips_the_steps_it_cannot_start(self):
        chain=terminal.start_chain(plain_shell(),[{"command":long_command()},{"command":"echo two"},{"command":"echo three"}],"stop")
        first=chain["job_keys"][0]
        runner=wait_for(lambda:terminal._runner_info(first),20)
        result=terminal.apply_close_decisions(["chain:"+chain["chain_id"]],[])
        self.assertEqual(["chain:"+chain["chain_id"]],result["kept"])
        steps=terminal.chain_status(chain["chain_id"])["steps"]
        self.assertEqual("running",steps[0]["state"])
        self.assertEqual(["skipped","skipped"],[step["state"] for step in steps[1:]])
        self.assertIn("closed",steps[1]["skip_reason"])
        self.assertTrue(terminal.pid_alive(runner["pid"]))
    def test_unknown_ids_are_ignored(self):
        self.assertEqual({"kept":[],"stopped":[]},terminal.apply_close_decisions(["job:nope"],["chain:nope"]))
class _Timer:
    started=[]
    def __init__(self,delay,fn):self.fn=fn
    def start(self):_Timer.started.append(self.fn);self.fn()
class _Window:
    def __init__(self):self.scripts=[]
    def evaluate_js(self,script):self.scripts.append(script)
@unittest.skipIf(api is None,"pywebview not installed for this interpreter")
class CloseFlowTests(unittest.TestCase):
    def setUp(self):
        self.tasks=[]
        self.applied=[]
        self.destroyed=[]
        outer=self
        class _Service:
            def running_tasks(self):return list(outer.tasks)
            def apply_close_decisions(self,keep,stop):outer.applied.append((list(keep),list(stop)));return {"kept":list(keep),"stopped":list(stop)}
            def close_all_sessions(self):pass
        self._saved=(api._terminal_svc,api._destroy_soon,api.save_window_geometry,api._mcp_local_svc,api._security_svc,api.threading.Timer,dict(api._CLOSE_STATE))
        api._terminal_svc=_Service()
        class _Quiet:
            def __getattr__(self,name):return lambda *a,**k:None
        api._mcp_local_svc=api._security_svc=_Quiet()
        api._destroy_soon=lambda window,delay=0.15:self.destroyed.append(window)
        api.save_window_geometry=lambda *a,**k:None
        api.threading.Timer=_Timer
        api._CLOSE_STATE["approved"]=False
        self.window=_Window()
        self.api=api.WindowAPI()
        self.api._window=self.window
        self.api._geo=None
    def tearDown(self):
        api._terminal_svc,api._destroy_soon,api.save_window_geometry,api._mcp_local_svc,api._security_svc,api.threading.Timer,state=self._saved
        api._CLOSE_STATE.clear();api._CLOSE_STATE.update(state)
    def test_closing_with_nothing_running_does_not_show_the_card(self):
        self.assertIsNot(False,self.api._on_closing())
        self.assertEqual([],self.window.scripts)
    def test_closing_with_tasks_cancels_and_opens_the_card(self):
        self.tasks=[{"id":"job:b1","name":"scan","kind":"batch","started":"","can_keep":True,"target":""}]
        self.assertIs(False,self.api._on_closing())
        self.assertEqual(1,len(self.window.scripts))
        self.assertIn("runningTasksOpen",self.window.scripts[0])
        self.assertEqual(self.tasks,self.api.running_tasks())
        self.assertIs(False,self.api._on_closing())
    def test_a_page_that_never_answers_does_not_trap_the_user(self):
        self.tasks=[{"id":"job:b1","name":"scan","kind":"batch","started":"","can_keep":True,"target":""}]
        self.assertIs(False,self.api._on_closing())
        self.assertIsNot(False,self.api._on_closing())
    def test_close_with_tasks_applies_the_choices_then_closes(self):
        self.tasks=[{"id":"job:b1","name":"scan","kind":"batch","started":"","can_keep":True,"target":""}]
        self.assertIs(False,self.api._on_closing())
        self.api.running_tasks()
        result=self.api.close_with_tasks({"keep":["job:b1"],"stop":["job:t1"]})
        self.assertEqual([(["job:b1"],["job:t1"])],self.applied)
        self.assertEqual({"kept":["job:b1"],"stopped":["job:t1"]},result)
        self.assertEqual([self.window],self.destroyed)
        self.assertIsNot(False,self.api._on_closing())
    def test_bad_payloads_are_cleaned(self):
        self.api.close_with_tasks({"keep":"job:b1","stop":[1,None,"job:x"]})
        self.assertEqual([([],["1","job:x"])],self.applied)
    def test_a_locked_app_closes_without_the_card(self):
        self.tasks=[{"id":"job:b1","name":"scan","kind":"batch","started":"","can_keep":True,"target":""}]
        common_db.set_locked(True)
        try:
            self.assertIsNot(False,self.api._on_closing())
            with self.assertRaises(ValueError):self.api.running_tasks()
            with self.assertRaises(ValueError):self.api.close_with_tasks({})
        finally:
            common_db.set_locked(False)
        self.assertEqual([],self.window.scripts)
if __name__=="__main__":
    unittest.main()
