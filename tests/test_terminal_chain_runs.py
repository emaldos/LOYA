import io,os,sys,json,stat,time,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from _flow_helpers import cmd,graph,set_live_target
from Cores.Services import terminal_service as terminal
from Cores.Services import chain_history as history
from Cores.Services import flow_engine as engine
from Cores.Services import flow_store as store
from Cores.Services import job_runner
from Cores.Services import playbooks_service as playbooks
def wait_until(check,timeout=15):
    deadline=time.time()+timeout
    while time.time()<deadline:
        found=check()
        if found:return found
        time.sleep(0.02)
    return check()
def fake_execute(failing):
    calls=[]
    def execute(shell_id,job_key,command):
        calls.append(command)
        return True,(1 if command in failing else 0),"out of "+command
    return execute,calls
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        self.shell=terminal.list_shells()[0]["id"]
        self.placeholders=mock.patch.object(terminal,"secret_placeholders",lambda:())
        self.placeholders.start()
    def tearDown(self):
        self.placeholders.stop()
        terminal.clear_batch_output()
        del engine._unsaved[:]
        del engine._unsaved_logs[:]
        self.isolated.stop()
    def run_chain(self,items,policy="stop",failing=(),**keywords):
        execute,calls=fake_execute(set(failing))
        with mock.patch.object(terminal,"_execute_job",execute):
            started=terminal.start_chain(self.shell,items,policy,**keywords)
            status=wait_until(lambda:(lambda found:found if found and not found["active"] else None)(terminal.chain_status(started["chain_id"])))
        return started,status,calls
    def stored_run(self,run_id):
        return wait_until(lambda:next((row for row in history.list_runs({})["items"] if row["run_id"]==run_id),None))
class LoopStopTests(Base):
    def test_stop_on_failure_in_a_loop_skips_only_that_value(self):
        items=[{"command":"scan "+value+" "+str(step),"group":value} for value in ("a","b","c") for step in (1,2)]
        started,status,calls=self.run_chain(items,"stop",failing={"scan b 1"})
        self.assertEqual(["done","done","failed","skipped","done","done"],[step["state"] for step in status["steps"]])
        self.assertEqual(["scan a 1","scan a 2","scan b 1","scan c 1","scan c 2"],calls)
        self.assertEqual("Step 3 failed",status["steps"][3]["skip_reason"])
    def test_continue_in_a_loop_runs_every_step(self):
        items=[{"command":"scan "+value+" "+str(step),"group":value} for value in ("a","b") for step in (1,2)]
        started,status,calls=self.run_chain(items,"continue",failing={"scan a 1"})
        self.assertEqual(["failed","done","done","done"],[step["state"] for step in status["steps"]])
    def test_without_groups_stop_on_failure_stops_the_whole_chain(self):
        started,status,calls=self.run_chain([{"command":"one"},{"command":"two"},{"command":"three"}],"stop",failing={"one"})
        self.assertEqual(["failed","skipped","skipped"],[step["state"] for step in status["steps"]])
        self.assertEqual(["one"],calls)
class ChainHistoryTests(Base):
    def test_a_linear_chain_run_is_listed_in_the_run_history(self):
        book=playbooks.create_playbook("Recon")
        profile={"target_id":"t1","name":"Acme box","values":{"ipv4":"10.0.0.5","password":"hunter2pass"},"selections":{"ipv4":{"values":["10.0.0.5"],"mode":"join"},"password":{"values":["hunter2pass"],"mode":"join"}}}
        started,status,calls=self.run_chain([{"command":"ping 10.0.0.5","label":"Ping"},{"command":"login -p hunter2pass","label":"Login"},{"command":"never","label":"Last"}],"stop",failing={"login -p hunter2pass"},chain_name="Recon",profile=profile)
        row=self.stored_run(started["chain_id"])
        self.assertIsNotNone(row)
        self.assertEqual(("failed","manual","Acme box","t1",True),(row["state"],row["source"],row["target"],row["target_id"],row["linear"]))
        self.assertEqual(book,row["playbook_id"])
        self.assertTrue(row["chain_exists"])
        self.assertEqual({"total":3,"success":1,"fail":1,"skipped":1,"pending":0,"running":0,"other":0},row["nodes"])
        self.assertNotIn("hunter2pass",json.dumps(row))
        self.assertEqual("10.0.0.5",row["values"]["ipv4"])
        self.assertEqual(["10.0.0.5"],row["selections"]["ipv4"]["values"])
        detail=history.run_detail(started["chain_id"])
        self.assertEqual([0,1,None],[node["exit_code"] for node in detail["timeline"]])
        self.assertEqual(["Ping","Login","Last"],[node["title"] for node in detail["timeline"]])
        self.assertNotIn("hunter2pass",json.dumps(detail))
        entries,total=store.get_run_log(started["chain_id"])
        self.assertTrue(total)
        self.assertIn("$ ping 10.0.0.5",[entry["text"] for entry in entries])
    def test_a_cancelled_chain_is_stored_as_cancelled(self):
        record=terminal._chain_record("chainx1","playbook","Recon",None,None,None,None,None)
        terminal._chain_insert("chainx1",0,{"job_key":"cx1","command":"one","label":"One"},self.shell,"playbook","Recon")
        terminal._chain_skip(["cx1"],"Cancelled")
        terminal._record_chain_run("chainx1",record,True)
        self.assertEqual("cancelled",self.stored_run("chainx1")["state"])
    def test_single_command_runs_once_per_value_are_not_chain_runs(self):
        started,status,calls=self.run_chain([{"command":"one"}],"continue",source="command",chain_name="ping")
        self.assertIsNone(terminal._chain_record("c","command","ping",None,None,None,None,None))
        time.sleep(0.2)
        self.assertFalse(any(row["run_id"]==started["chain_id"] for row in history.list_runs({})["items"]))
class StoredCommandTests(Base):
    def test_chain_steps_store_the_unresolved_text(self):
        started,status,calls=self.run_chain([{"command":"login -p hunter2pass","stored_command":"login -p {Password}","label":"Login"}],"stop")
        self.assertEqual(["login -p hunter2pass"],calls)
        self.assertEqual("login -p {Password}",status["steps"][0]["command"])
        self.assertFalse(status["steps"][0]["needs_secret"])
    def test_known_secret_values_become_element_placeholders(self):
        self.assertEqual("smbclient -U admin%{Password} //h/c",terminal.stored_job_command("smbclient -U admin%hunter2pass //h/c",(("hunter2pass","{Password}"),)))
        self.assertEqual("login -p {Password}",terminal.stored_job_command("login -p hunter2pass",(("hunter2pass","{Password}"),)))
        self.assertEqual("login -p [redacted]",terminal.stored_job_command("login -p other-secret",()))
    def test_a_terminal_job_stores_the_given_unresolved_text(self):
        job=terminal.start_job("k1","s1","login -p hunter2pass","terminal","login -p {Password}")
        self.assertEqual("login -p {Password}",job["command"])
    def test_a_batch_job_stores_the_given_unresolved_text(self):
        execute,calls=fake_execute(set())
        with mock.patch.object(terminal,"_execute_job",execute):
            started=terminal.start_batch(self.shell,[{"command":"login -p hunter2pass","stored_command":"login -p {Password}"}],1)
        self.assertEqual("login -p {Password}",terminal.get_job(started["job_keys"][0])["command"])
    def test_old_job_rows_are_scrubbed_once(self):
        terminal.start_job("k2","s1","login hunter2pass","terminal")
        self.assertEqual("login hunter2pass",terminal.get_job("k2")["command"])
        terminal._jobs_scrubbed.clear()
        with mock.patch.object(terminal,"secret_placeholders",lambda:(("hunter2pass","{Password}"),)):
            jobs=terminal.list_jobs()
        self.assertEqual("login {Password}",next(job for job in jobs if job["job_key"]=="k2")["command"])
class RunnerCommandTests(Base):
    def test_the_runner_gets_the_command_through_a_private_file_not_its_argv(self):
        folder=terminal._spill_dir()
        log_path,result_path=os.path.join(folder,"r1.log"),os.path.join(folder,"r1.json")
        captured=[]
        class FakePopen:
            def __init__(self,argv,**keywords):captured.append(argv);self.pid=1
        with mock.patch.object(terminal.subprocess,"Popen",FakePopen):terminal.spawn_runner(log_path,result_path,["sh","-c","login -p hunter2pass"])
        self.assertNotIn("hunter2pass"," ".join(captured[0]))
        command_path=terminal.runner_command_path(result_path)
        self.assertEqual(["--command-file",command_path],captured[0][-2:])
        if os.name!="nt":self.assertEqual(0o600,stat.S_IMODE(os.stat(command_path).st_mode))
        self.assertEqual((log_path,result_path,["sh","-c","login -p hunter2pass"]),job_runner.parse_arguments(captured[0][3:]))
        self.assertFalse(os.path.exists(command_path))
    def test_an_unreadable_command_file_is_recorded_as_failed(self):
        folder=terminal._spill_dir()
        log_path,result_path=os.path.join(folder,"r2.log"),os.path.join(folder,"r2.json")
        self.assertEqual(127,job_runner.main(["--log",log_path,"--result",result_path,"--command-file",os.path.join(folder,"missing.command.json")]))
        self.assertEqual("failed",terminal.read_runner_result(result_path)["state"])
    def test_the_command_file_is_removed_with_the_runner_files(self):
        folder=terminal._spill_dir()
        result_path=os.path.join(folder,"r3.json")
        command_path=terminal.runner_command_path(result_path)
        with open(command_path,"w") as handle:handle.write("[]")
        terminal._drop_runner_files(os.path.join(folder,"r3.log"),result_path)
        self.assertFalse(os.path.exists(command_path))
class FakeProcess:
    pid=0
    returncode=0
    def __init__(self,*arguments,**keywords):
        self.stdout=io.BytesIO(b"ok\n")
        self.stderr=io.BytesIO(b"")
    def poll(self):return 0
    def wait(self,timeout=None):return 0
class FlowJobTests(Base):
    def test_flow_command_jobs_keep_the_run_profile_and_placeholders(self):
        set_live_target({"ipv4":"10.0.0.9","password":"hunter2pass"},name="box")
        with mock.patch.object(engine.subprocess,"Popen",FakeProcess):
            run=engine.start_run(graph([cmd("a","login {ipv4} -p {password}")],["start.out>a"]),name="Flow")
            self.assertTrue(run.finished.wait(20))
        steps=terminal.chain_status(run.run_id)["steps"]
        self.assertEqual({"target_id":"t1","name":"box"},steps[0]["profile"])
        self.assertIn("{password}",steps[0]["command"])
        self.assertNotIn("hunter2pass",steps[0]["command"])
        engine._runs.clear()
if __name__=="__main__":
    unittest.main()
