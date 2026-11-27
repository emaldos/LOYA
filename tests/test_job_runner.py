import os,sys,io,json,time,contextlib,subprocess,unittest
from _isolate import IsolatedData,ROOT
from Cores import common_db
from Cores.Services import terminal_service as terminal
from Cores.Services import job_runner
_IS_WINDOWS=os.name=="nt"
HELPER="import sys,json\nsys.path.insert(0,sys.argv[1])\nfrom Cores.Services import terminal_service\nspec=json.loads(sys.argv[2])\nprocess=terminal_service.spawn_runner(spec['log'],spec['result'],spec['argv'])\nprint(process.pid)\n"
TREE="import subprocess,sys,time\nchild=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])\nopen(sys.argv[1],'w').write(str(child.pid))\ntime.sleep(60)\n"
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
def shell_command(text_windows,text_posix):
    shell=plain_shell()
    return shell,terminal._one_shot_command(shell,text_windows if _IS_WINDOWS else text_posix)
class JobRunnerProcessTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
        self.log=os.path.join(self.dir,"job.log")
        self.result=os.path.join(self.dir,"job.json")
    def tearDown(self):
        self.isolated.stop()
    def finished(self):
        data=terminal.read_runner_result(self.result)
        return data if data and data.get("state")!="running" else None
    def test_arguments_are_checked(self):
        with self.assertRaises(ValueError):job_runner.parse_arguments(["--log","a","--result","b"])
        with self.assertRaises(ValueError):job_runner.parse_arguments(["--log","a","--"])
        self.assertEqual(("a","b",["x","y"]),job_runner.parse_arguments(["--log","a","--result","b","--","x","y"]))
        with contextlib.redirect_stderr(io.StringIO()) as errors:self.assertEqual(2,job_runner.main(["--log","a"]))
        self.assertIn("usage",errors.getvalue())
    def test_output_and_exit_code_match_a_direct_run(self):
        shell,argv=shell_command("echo runner says hi& exit /b 3","echo runner says hi; exit 3")
        direct=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0)
        process=terminal.spawn_runner(self.log,self.result,argv)
        self.assertEqual(3,process.wait(timeout=30))
        result=self.finished()
        self.assertEqual("finished",result["state"])
        self.assertEqual(direct.returncode,result["exit_code"])
        self.assertTrue(result["ended_at"])
        with open(self.log,"rb") as handle:self.assertEqual(direct.stdout,handle.read())
        self.assertIn("runner says hi",terminal.read_runner_log(self.log))
    def test_a_command_that_cannot_start_is_recorded_as_failed(self):
        process=terminal.spawn_runner(self.log,self.result,[os.path.join(self.dir,"no-such-program")])
        self.assertEqual(127,process.wait(timeout=30))
        result=self.finished()
        self.assertEqual("failed",result["state"])
        self.assertIsNone(result["exit_code"])
        self.assertTrue(terminal.read_runner_log(self.log))
    def test_the_runner_outlives_the_process_that_started_it(self):
        helper=os.path.join(self.dir,"helper.py")
        with open(helper,"w",encoding="utf-8") as handle:handle.write(HELPER)
        argv=[sys.executable,"-c","import time;time.sleep(2);print('still here');raise SystemExit(4)"]
        spec=json.dumps({"log":self.log,"result":self.result,"argv":argv})
        parent=subprocess.run([sys.executable,helper,ROOT,spec],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60)
        self.assertEqual(0,parent.returncode,parent.stderr)
        runner_pid=int(parent.stdout.decode().strip())
        running=wait_for(lambda:terminal.read_runner_result(self.result),10)
        self.assertEqual("running",running["state"])
        self.assertTrue(terminal.pid_alive(runner_pid))
        result=wait_for(self.finished,30)
        self.assertIsNotNone(result,"the runner never wrote its result")
        self.assertEqual(4,result["exit_code"])
        self.assertIn("still here",terminal.read_runner_log(self.log))
        self.assertTrue(wait_for(lambda:not terminal.pid_alive(runner_pid),10))
    def test_killing_a_job_kills_the_whole_tree(self):
        script=os.path.join(self.dir,"tree.py")
        pid_file=os.path.join(self.dir,"grandchild.pid")
        with open(script,"w",encoding="utf-8") as handle:handle.write(TREE)
        process=terminal.spawn_runner(self.log,self.result,[sys.executable,script,pid_file])
        self.assertTrue(wait_for(lambda:os.path.exists(pid_file) and os.path.getsize(pid_file)>0,30),"the grandchild never started")
        with open(pid_file,encoding="utf-8") as handle:grandchild=int(handle.read().strip())
        child=terminal.read_runner_result(self.result)["child_pid"]
        self.assertTrue(terminal.pid_alive(grandchild))
        self.assertTrue(terminal.kill_job_tree(process.pid))
        try:process.wait(timeout=15)
        except subprocess.TimeoutExpired:pass
        for pid in (child,grandchild):self.assertTrue(wait_for(lambda:not terminal.pid_alive(pid),15),"process "+str(pid)+" survived")
        self.assertFalse(terminal.kill_job_tree(process.pid))
    def test_pid_alive_handles_bad_values(self):
        self.assertTrue(terminal.pid_alive(os.getpid()))
        for value in (None,0,-5,"x"):self.assertFalse(terminal.pid_alive(value))
class DetachedBatchTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.dir=self.isolated.start()
    def tearDown(self):
        for key in list(terminal._batch_procs):terminal.cancel_batch_job(key)
        terminal.clear_batch_output()
        self.isolated.stop()
    def settled(self,key,timeout=30):
        return wait_for(lambda:(terminal.get_job(key) or {}).get("state") not in ("running","pending",None) and terminal.get_job(key),timeout)
    def test_detached_jobs_follow_encryption_at_rest(self):
        original=common_db.encryption_configured
        try:
            common_db.encryption_configured=lambda:True
            self.assertFalse(terminal.detached_jobs_enabled())
            common_db.encryption_configured=lambda:False
            self.assertTrue(terminal.detached_jobs_enabled())
        finally:
            common_db.encryption_configured=original
    def test_a_batch_job_runs_through_the_runner(self):
        shell=plain_shell()
        started=terminal.start_batch(shell,[{"command":"echo detached batch","job_key":"bdetach1"}])
        self.assertEqual(["bdetach1"],started["job_keys"])
        job=self.settled("bdetach1")
        self.assertEqual("done",job["state"])
        self.assertEqual(0,job["exit_code"])
        self.assertTrue(job["detached"])
        self.assertIn("detached batch",terminal.batch_output("bdetach1"))
        log_path,result_path=terminal.runner_paths("bdetach1")
        self.assertFalse(os.path.exists(log_path))
        self.assertFalse(os.path.exists(result_path))
    def test_a_failing_batch_job_keeps_its_exit_code(self):
        shell=plain_shell()
        terminal.start_batch(shell,[{"command":"exit 5","job_key":"bdetach2"}])
        job=self.settled("bdetach2")
        self.assertEqual("failed",job["state"])
        self.assertEqual(5,job["exit_code"])
    def test_encryption_on_keeps_jobs_in_process(self):
        original=terminal.detached_jobs_enabled
        try:
            terminal.detached_jobs_enabled=lambda:False
            shell=plain_shell()
            terminal.start_batch(shell,[{"command":"echo in process","job_key":"bplain1"}])
            job=self.settled("bplain1")
        finally:
            terminal.detached_jobs_enabled=original
        self.assertEqual("done",job["state"])
        self.assertFalse(job["detached"])
        self.assertIn("in process",terminal.batch_output("bplain1"))
    def test_chain_steps_run_through_the_runner(self):
        shell=plain_shell()
        chain=terminal.start_chain(shell,[{"command":"echo step one"},{"command":"echo step two"}],"stop")
        self.assertTrue(wait_for(lambda:not terminal.chain_status(chain["chain_id"])["active"],40))
        steps=terminal.chain_status(chain["chain_id"])["steps"]
        self.assertEqual(["done","done"],[step["state"] for step in steps])
        self.assertTrue(all(step["detached"] for step in steps))
        self.assertIn("step two",terminal.batch_output(steps[1]["job_key"]))
    def test_live_output_is_read_from_the_log_and_cancel_kills_the_runner(self):
        shell=plain_shell()
        command="echo first line& ping -n 30 127.0.0.1 >nul" if _IS_WINDOWS else "echo first line; sleep 30"
        terminal.start_batch(shell,[{"command":command,"job_key":"bdetach3"}])
        runner=wait_for(lambda:terminal._runner_info("bdetach3"),20)
        self.assertIsNotNone(runner)
        self.assertTrue(wait_for(lambda:"first line" in terminal.batch_output("bdetach3"),20))
        self.assertTrue(terminal.batch_output_info("bdetach3").get("live"))
        self.assertTrue(terminal.cancel_batch_job("bdetach3"))
        job=self.settled("bdetach3")
        self.assertEqual("killed",job["state"])
        self.assertTrue(wait_for(lambda:not terminal.pid_alive(runner["pid"]),15))
    def test_the_job_table_has_the_runner_columns(self):
        con=common_db.connect(common_db.db_path())
        try:
            common_db.ensure_schema(con)
            columns={row[1] for row in con.execute("PRAGMA table_info(TerminalJobs)").fetchall()}
            version=con.execute("PRAGMA user_version").fetchone()[0]
        finally:
            con.close()
        self.assertTrue({"runner_pid","runner_result"}<=columns)
        self.assertGreaterEqual(version,21)
if __name__=="__main__":
    unittest.main()
