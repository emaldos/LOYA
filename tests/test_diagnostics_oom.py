import subprocess,unittest
from datetime import datetime,timezone
import _isolate
from Cores import diagnostics
STARTED=datetime(2026,12,3,9,0,0,tzinfo=timezone.utc)
KERNEL="""[ 100.1] usb 1-1: new device
[ 200.2] Out of memory: Killed process 4242 (python3) total-vm:9000000kB, anon-rss:7000000kB
[ 200.3] oom_reaper: reaped process 4242 (python3), now anon-rss:0kB
[ 201.0] Out of memory: Killed process 5555 (firefox) total-vm:1kB
"""
class Done:
    def __init__(self,returncode,stdout=""):
        self.returncode=returncode
        self.stdout=stdout
def runner_for(answers):
    calls=[]
    def run(argv,**keywords):
        calls.append((list(argv),keywords))
        answer=answers[argv[0]]
        if isinstance(answer,BaseException):raise answer
        return answer
    return run,calls
class KernelTests(unittest.TestCase):
    def test_dmesg_lines_for_the_pid_only(self):
        run,calls=runner_for({"dmesg":Done(0,KERNEL)})
        found=diagnostics.kernel_lines(4242,STARTED,run,True)
        self.assertEqual(found["source"],"dmesg")
        self.assertEqual(len(found["lines"]),2)
        self.assertTrue(all("4242" in line for line in found["lines"]))
        self.assertEqual(calls[0][1]["timeout"],2)
        self.assertNotIn("sudo",calls[0][0])
    def test_permission_denied_falls_back_to_journalctl(self):
        run,calls=runner_for({"dmesg":Done(1,""),"journalctl":Done(0,KERNEL)})
        found=diagnostics.kernel_lines(4242,STARTED,run,True)
        self.assertEqual(found["source"],"journalctl")
        self.assertEqual([argv[0] for argv,_keywords in calls],["dmesg","journalctl"])
        self.assertIn("--since",calls[1][0])
        self.assertIn("-k",calls[1][0])
    def test_nothing_readable_gives_a_note(self):
        run,_calls=runner_for({"dmesg":Done(1,""),"journalctl":subprocess.TimeoutExpired("journalctl",2)})
        found=diagnostics.kernel_lines(4242,STARTED,run,True)
        self.assertEqual(found["lines"],[])
        self.assertIn("not readable without root",found["note"])
        self.assertIn("timed out",found["note"])
        run,_calls=runner_for({"dmesg":FileNotFoundError("dmesg"),"journalctl":FileNotFoundError("journalctl")})
        self.assertIn("not installed",diagnostics.kernel_lines(1,STARTED,run,True)["note"])
    def test_not_linux_reads_nothing(self):
        run,calls=runner_for({})
        self.assertEqual(diagnostics.kernel_lines(1,STARTED,run,False)["lines"],[])
        self.assertEqual(calls,[])
    def test_no_match_has_a_note(self):
        run,_calls=runner_for({"dmesg":Done(0,KERNEL)})
        found=diagnostics.kernel_lines(77,STARTED,run,True)
        self.assertEqual(found["lines"],[])
        self.assertIn("No out of memory line",found["note"])
class MemoryHintTests(unittest.TestCase):
    def test_hint_above_seventy_percent(self):
        hint=diagnostics.memory_hint(800*1024*1024,{"memory_total_mb":1000})
        self.assertIn("80%",hint)
        self.assertIn("memory",hint)
        self.assertEqual(diagnostics.memory_hint(600*1024*1024,{"memory_total_mb":1000}),"")
    def test_lower_cgroup_limit_wins(self):
        hint=diagnostics.memory_hint(600*1024*1024,{"memory_total_mb":16000,"cgroup_limit_mb":800})
        self.assertIn("cgroup memory limit",hint)
    def test_missing_numbers_give_no_hint(self):
        self.assertEqual(diagnostics.memory_hint(None,{"memory_total_mb":1000}),"")
        self.assertEqual(diagnostics.memory_hint(5,None),"")
    def test_unexplained_entry_carries_oom_and_hint(self):
        import os,shutil,tempfile
        folder=tempfile.mkdtemp(prefix="loya_diag_",dir=os.environ.get("TEMP") or None)
        try:
            run,_calls=runner_for({"dmesg":Done(0,KERNEL)})
            entry=diagnostics.build_unexplained({"pid":4242,"started_at":"2026-12-03T09:00:00+00:00","rss":900*1024*1024,"record":{"memory_total_mb":1000}},folder,run,True)
        finally:shutil.rmtree(folder,True)
        self.assertTrue(entry["oom"])
        self.assertEqual(len(entry["kernel"]["lines"]),2)
        self.assertIn("90%",entry["memory_hint"])
        self.assertIn("killed for memory",diagnostics._short(entry))
if __name__=="__main__":unittest.main()
