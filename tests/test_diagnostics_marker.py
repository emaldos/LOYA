import json,os,shutil,tempfile,unittest
from datetime import datetime,timezone
from unittest import mock
import _isolate
from Cores import diagnostics
NOW=datetime(2026,12,3,10,0,0,tzinfo=timezone.utc)
def quiet_runner(argv,**_keywords):raise FileNotFoundError(argv[0])
class MarkerTests(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.mkdtemp(prefix="loya_diag_",dir=os.environ.get("TEMP") or None)
        self.state=dict(diagnostics._state)
        self.lines=[]
        self.printed=[]
    def tearDown(self):
        diagnostics._state.update(self.state)
        shutil.rmtree(self.dir,True)
    def log(self,tag,message):self.lines.append((tag,message))
    def begin(self,pid):return diagnostics.begin("3.0.0",self.log,self.dir,pid,NOW,quiet_runner,True,lambda line,flush=True:self.printed.append(line))
    def test_start_writes_an_unclean_marker_and_one_record_line(self):
        result=self.begin(100)
        marker=diagnostics.read_marker(self.dir)
        self.assertEqual(marker["pid"],100)
        self.assertFalse(marker["clean"])
        self.assertEqual(marker["started_at"],"2026-12-03T10:00:00+00:00")
        self.assertIsNone(result["unexplained"])
        self.assertEqual(len(self.printed),1)
        self.assertTrue(self.printed[0].startswith("Start record: app_version=3.0.0"))
        self.assertEqual(self.lines[0],("[*]",self.printed[0]))
    def test_clean_exit_leaves_no_unexplained_entry(self):
        self.begin(100)
        diagnostics.mark_clean("window closed",self.dir)
        marker=diagnostics.read_marker(self.dir)
        self.assertTrue(marker["clean"])
        self.assertEqual(marker["reason"],"window closed")
        result=self.begin(101)
        self.assertIsNone(result["unexplained"])
        self.assertIsNone(diagnostics.last_unexplained(self.dir))
    def test_each_clean_reason_is_kept(self):
        for reason in ("SIGTERM","SIGHUP","update restart","recovery"):
            self.begin(100)
            diagnostics.mark_clean(reason,self.dir)
            self.assertEqual(diagnostics.read_marker(self.dir)["reason"],reason)
    def test_window_closed_keeps_an_earlier_reason(self):
        self.begin(100)
        diagnostics.mark_clean("update restart",self.dir)
        diagnostics.mark_clean("window closed",self.dir,keep=True)
        self.assertEqual(diagnostics.read_marker(self.dir)["reason"],"update restart")
        self.begin(101)
        diagnostics.mark_clean("window closed",self.dir,keep=True)
        self.assertEqual(diagnostics.read_marker(self.dir)["reason"],"window closed")
    def test_unclean_exit_becomes_an_entry_and_a_one_time_notice(self):
        self.begin(100)
        with open(os.path.join(self.dir,"crash.log"),"w",encoding="utf-8") as handle:handle.write("\n=== 2026-12-03 09:00:00 PID 100 started ===\nFatal Python error: Segmentation fault\nThread 0x1 (most recent call first):\n  File \"/home/kali/LOYA/x.py\", line 3\n\n=== 2026-12-03 09:30:00 PID 222 started ===\nother run\n")
        diagnostics.heartbeat({"terminals":2,"webkit_rss":50*1024*1024},self.dir,NOW)
        result=self.begin(101)
        entry=result["unexplained"]
        self.assertEqual(entry["pid"],100)
        self.assertEqual(entry["last_heartbeat"],"2026-12-03T10:00:00+00:00")
        self.assertEqual(entry["terminals"],2)
        self.assertIn("Segmentation fault",entry["crash_tail"])
        self.assertNotIn("other run",entry["crash_tail"])
        self.assertEqual(diagnostics.last_unexplained(self.dir)["pid"],100)
        self.assertTrue(any(tag=="[!]" for tag,_message in self.lines))
        notice=diagnostics.read_marker(self.dir)["notice"]
        self.assertTrue(notice and notice["summary"])
        diagnostics.mark_clean("window closed",self.dir)
        self.begin(102)
        self.assertEqual(diagnostics.read_marker(self.dir)["notice"],notice)
        diagnostics.dismiss_notice(self.dir)
        self.assertIsNone(diagnostics.read_marker(self.dir)["notice"])
        self.assertIsNone(diagnostics.summary(self.dir)["notice"])
    def test_heartbeat_records_rss_threads_and_extras(self):
        self.begin(100)
        with mock.patch.object(diagnostics,"process_rss",lambda:123*1024*1024):diagnostics.heartbeat({"terminals":3,"webkit_rss":None,"ignored":1},self.dir,NOW)
        marker=diagnostics.read_marker(self.dir)
        self.assertEqual(marker["rss"],123*1024*1024)
        self.assertGreaterEqual(marker["threads"],1)
        self.assertEqual(marker["terminals"],3)
        self.assertNotIn("ignored",marker)
    def test_same_pid_is_not_reported(self):
        self.begin(100)
        self.assertIsNone(self.begin(100)["unexplained"])
    def test_report_text_is_scrubbed(self):
        self.begin(100)
        home=os.path.expanduser("~")
        with open(os.path.join(self.dir,"crash.log"),"w",encoding="utf-8") as handle:handle.write("=== x PID 100 started ===\n  File \""+home+"/LOYA/a.py\"\n")
        self.begin(101)
        text=diagnostics.report_text(self.dir)
        self.assertIn("Last unexplained exit",text)
        self.assertNotIn(home,text)
        self.assertIn("~/LOYA/a.py",text.replace("\\","/"))
    def test_web_process_event_is_recorded(self):
        self.begin(100)
        event=diagnostics.note_web_process("EXCEEDED_MEMORY_LIMIT",self.dir,NOW)
        self.assertEqual(event["reason"],"exceeded-memory-limit")
        self.assertIn("memory limit",diagnostics.summary(self.dir)["web_process"]["text"])
        class Reason:value_nick="crashed"
        self.assertEqual(diagnostics._reason_nick(Reason()),"crashed")
        self.assertEqual(diagnostics._reason_nick("<enum WEBKIT_WEB_PROCESS_TERMINATED_BY_API>"),"terminated-by-api")
    def test_open_logs_uses_the_opener(self):
        opened=[]
        self.assertEqual(diagnostics.open_logs(self.dir,lambda path:opened.append(path) or True),True)
        self.assertEqual(opened,[self.dir])
    def test_runloya_diagnostics_flag(self):
        import RunLOYA
        self.assertTrue(RunLOYA._parse_args(["--diagnostics"])["diagnostics"])
        self.assertIn("--diagnostics",RunLOYA._USAGE)
        with mock.patch.object(diagnostics,"_state",{"dir":self.dir,"pid":None}):
            self.begin(100)
            text=RunLOYA._diagnostics_text()
        self.assertTrue(text.startswith("LOYA NG diagnostics"))
if __name__=="__main__":unittest.main()
