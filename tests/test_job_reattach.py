import os,sys,json,time,subprocess,unittest
from _isolate import IsolatedData,ROOT
from Cores.Services import terminal_service as terminal
_IS_WINDOWS=os.name=="nt"
LOYA_STAND_IN="import os,sys,time\nsys.path.insert(0,sys.argv[1])\nfrom Cores import common_db\ndata=sys.argv[2]\ncommon_db.data_dir=lambda:data\nfrom Cores.Update import health_check\nhealth_check.settings_path=lambda:os.path.join(data,'settings.json')\nfrom Cores.Services import terminal_service as terminal\nterminal.start_batch(sys.argv[3],[{'command':sys.argv[4],'job_key':sys.argv[5]}])\ndeadline=time.time()+30\nwhile time.time()<deadline and not terminal._runner_info(sys.argv[5]):time.sleep(0.05)\nos._exit(0 if terminal._runner_info(sys.argv[5]) else 3)\n"
SPAWNER="import sys,json\nsys.path.insert(0,sys.argv[1])\nfrom Cores.Services import terminal_service\nspec=json.loads(sys.argv[2])\nprint(terminal_service.spawn_runner(spec['log'],spec['result'],spec['argv']).pid)\n"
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
def dead_pid():
    process=subprocess.Popen([sys.executable,"-c","pass"])
    process.wait()
    return process.pid
class ReattachTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
        terminal._kept_jobs.clear()
        terminal.kept_jobs_report()
    def tearDown(self):
        for job in terminal.list_jobs():
            if job["state"]=="running":terminal.cancel_batch_job(job["job_key"])
        wait_for(lambda:not terminal._reattach_watchers(),15)
        terminal.clear_batch_output()
        terminal._kept_jobs.clear()
        self.isolated.stop()
    def left_running(self,key,pid):
        terminal.start_job(key,"batch:cmd","echo kept","batch")
        log_path,result_path=terminal.runner_paths(key)
        terminal._record_runner(key,pid,result_path)
        terminal._owned_jobs.discard(key)
        return log_path,result_path
    def write(self,path,text):
        with open(path,"w",encoding="utf-8") as handle:handle.write(text)
    def settled(self,key,timeout=30):
        return wait_for(lambda:(terminal.get_job(key) or {}).get("state") not in ("running","pending",None) and terminal.get_job(key),timeout)
    def test_a_job_that_finished_while_loya_was_closed_gets_its_real_result(self):
        log_path,result_path=self.left_running("kfin1",dead_pid())
        self.write(log_path,"line one\nline two\n")
        self.write(result_path,json.dumps({"state":"finished","exit_code":3,"started_at":"2026-01-01T00:00:00+00:00","ended_at":"2026-01-01T00:05:00+00:00"}))
        self.assertEqual(1,terminal.reap_running_jobs())
        job=terminal.get_job("kfin1")
        self.assertEqual("failed",job["state"])
        self.assertEqual(3,job["exit_code"])
        self.assertEqual("2026-01-01T00:05:00+00:00",job["ended_at"])
        self.assertTrue(job["kept"])
        self.assertIn("line two",terminal.batch_output("kfin1"))
        self.assertFalse(os.path.exists(log_path))
        self.assertFalse(os.path.exists(result_path))
        report=terminal.kept_jobs_report()
        self.assertEqual(["kfin1"],[entry["job_key"] for entry in report["finished"]])
        self.assertEqual("failed",report["finished"][0]["state"])
        self.assertEqual({"finished":[],"running":[]},terminal.kept_jobs_report())
    def test_a_job_whose_runner_is_gone_is_orphaned_with_its_output(self):
        log_path,result_path=self.left_running("kgone1",dead_pid())
        self.write(log_path,"partial output\n")
        self.write(result_path,json.dumps({"state":"running","exit_code":None}))
        self.assertEqual(1,terminal.reap_running_jobs())
        self.assertEqual("orphaned",terminal.get_job("kgone1")["state"])
        self.assertIn("partial output",terminal.batch_output("kgone1"))
        self.left_running("kgone2",dead_pid())
        self.assertEqual(1,terminal.reap_running_jobs())
        self.assertEqual("orphaned",terminal.get_job("kgone2")["state"])
    def test_a_live_runner_is_reattached_and_its_result_read_later(self):
        log_path,result_path=terminal.runner_paths("klive1")
        release=os.path.join(self.dir,"release_klive1")
        argv=[sys.executable,"-c","import os,sys,time\nprint('before',flush=True)\ndeadline=time.monotonic()+120\nwhile not os.path.exists(sys.argv[1]) and time.monotonic()<deadline:time.sleep(0.05)\nprint('after')\nraise SystemExit(0)",release]
        spawner=os.path.join(self.dir,"spawner.py")
        self.write(spawner,SPAWNER)
        parent=subprocess.run([sys.executable,spawner,ROOT,json.dumps({"log":log_path,"result":result_path,"argv":argv})],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
        self.assertEqual(0,parent.returncode,parent.stderr)
        terminal.start_job("klive1","batch:cmd","python sleeper","batch")
        terminal._record_runner("klive1",int(parent.stdout.decode().strip()),result_path)
        terminal._owned_jobs.discard("klive1")
        self.assertTrue(wait_for(lambda:"before" in terminal.read_runner_log(log_path),20))
        self.assertEqual(0,terminal.reap_running_jobs())
        job=terminal.get_job("klive1")
        self.assertEqual("running",job["state"])
        self.assertTrue(job["kept"])
        self.assertEqual(["klive1"],[entry["job_key"] for entry in terminal.kept_jobs_report()["running"]])
        self.assertIn("before",terminal.batch_output("klive1"))
        self.assertEqual(0,terminal.reap_running_jobs())
        self.assertEqual(1,len(terminal._reattach_watchers()))
        self.write(release,"go")
        job=self.settled("klive1")
        self.assertEqual("done",job["state"])
        self.assertEqual(0,job["exit_code"])
        self.assertIn("after",terminal.batch_output("klive1"))
    def test_a_reattached_job_can_be_stopped(self):
        log_path,result_path=terminal.runner_paths("kstop1")
        spawner=os.path.join(self.dir,"spawner.py")
        self.write(spawner,SPAWNER)
        argv=[sys.executable,"-c","import time;time.sleep(60)"]
        parent=subprocess.run([sys.executable,spawner,ROOT,json.dumps({"log":log_path,"result":result_path,"argv":argv})],stdout=subprocess.PIPE,timeout=60)
        pid=int(parent.stdout.decode().strip())
        terminal.start_job("kstop1","batch:cmd","sleep","batch")
        terminal._record_runner("kstop1",pid,result_path)
        terminal._owned_jobs.discard("kstop1")
        self.assertTrue(wait_for(lambda:terminal.read_runner_result(result_path),20))
        terminal.reap_running_jobs()
        self.assertEqual("running",terminal.get_job("kstop1")["state"])
        self.assertTrue(terminal.cancel_batch_job("kstop1"))
        self.assertEqual("killed",self.settled("kstop1")["state"])
        self.assertTrue(wait_for(lambda:not terminal.pid_alive(pid),15))
    def test_jobs_run_by_this_process_or_its_tabs_are_not_reaped(self):
        terminal.start_batch(plain_shell(),[{"command":"ping -n 30 127.0.0.1 >nul" if _IS_WINDOWS else "sleep 30","job_key":"kown1"}])
        class _Session:
            def close(self):pass
        terminal._sessions["livetab"]=_Session()
        try:
            terminal.start_job("ktab1","livetab","python3")
            self.assertEqual(0,terminal.reap_running_jobs())
            self.assertEqual("running",terminal.get_job("kown1")["state"])
            self.assertEqual("running",terminal.get_job("ktab1")["state"])
        finally:
            terminal._sessions.pop("livetab",None)
        self.assertEqual(1,terminal.reap_running_jobs())
        self.assertEqual("orphaned",terminal.get_job("ktab1")["state"])
    def test_a_batch_job_finishes_correctly_when_loya_is_killed_in_the_middle(self):
        stand_in=os.path.join(self.dir,"loya_stand_in.py")
        self.write(stand_in,LOYA_STAND_IN)
        command="echo before& ping -n 3 127.0.0.1 >nul& echo after& exit /b 7" if _IS_WINDOWS else "echo before; sleep 2; echo after; exit 7"
        loya=subprocess.run([sys.executable,stand_in,ROOT,self.dir,plain_shell(),command,"kcrash1"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
        self.assertEqual(0,loya.returncode,loya.stderr)
        self.assertEqual("running",terminal.get_job("kcrash1")["state"])
        terminal.reap_running_jobs()
        job=self.settled("kcrash1",40)
        self.assertEqual("failed",job["state"])
        self.assertEqual(7,job["exit_code"])
        self.assertTrue(job["kept"])
        output=terminal.batch_output("kcrash1")
        self.assertIn("before",output)
        self.assertIn("after",output)
    def test_the_drawer_tags_kept_jobs(self):
        terminal.start_job("plain1","batch:cmd","echo","batch")
        self.assertFalse(terminal.get_job("plain1")["kept"])
if __name__=="__main__":
    unittest.main()
