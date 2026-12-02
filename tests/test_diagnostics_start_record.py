import os,sys,unittest
from unittest import mock
import _isolate
from Cores import diagnostics
class StartRecordTests(unittest.TestCase):
    def test_only_whitelisted_keys(self):
        with mock.patch.dict(os.environ,{"LOYA_TEST_TOKEN":"tok_abc123secret","XDG_SESSION_TYPE":"wayland"}):
            record=diagnostics.start_record("3.0.0")
            line=diagnostics.record_line(record)
        self.assertEqual(tuple(record),diagnostics.RECORD_KEYS)
        self.assertNotIn("tok_abc123secret",line)
        self.assertNotIn("LOYA_TEST_TOKEN",line)
        self.assertTrue(line.startswith("Start record: app_version=3.0.0 python="))
    def test_windows_record_needs_no_gi(self):
        with mock.patch.object(diagnostics,"_linux",lambda:False),mock.patch.object(diagnostics,"_windows",lambda:True),mock.patch.object(diagnostics,"_webview2_version",lambda:"120.0.1"),mock.patch.object(diagnostics,"_windows_displays",lambda:(2,[1.5])),mock.patch.object(diagnostics,"memory",lambda:{"total":None,"available":None,"swap_total":None,"swap_free":None,"cgroup_limit":None}),mock.patch.dict(sys.modules,{"gi":None}):
            record=diagnostics.start_record("3.0.0")
        self.assertEqual(record["webview2"],"120.0.1")
        self.assertEqual(record["gui"] or "edgechromium","edgechromium")
        self.assertEqual(record["gtk"],"")
        self.assertEqual(record["monitors"],2)
        self.assertIn("scales=1.5",diagnostics.record_line(record))
    def test_linux_record_without_gi_and_session_flags(self):
        environment={"XDG_SESSION_TYPE":"wayland","XDG_CURRENT_DESKTOP":"GNOME","WAYLAND_DISPLAY":"wayland-0","DISPLAY":":0"}
        with mock.patch.object(diagnostics,"_linux",lambda:True),mock.patch.object(diagnostics,"_windows",lambda:False),mock.patch.dict(sys.modules,{"gi":None,"gi.repository":None}),mock.patch.dict(os.environ,environment):
            record=diagnostics.start_record("3.0.0")
        self.assertEqual(record["gtk"],"")
        self.assertEqual(record["webkitgtk"],"")
        self.assertEqual(record["session_type"],"wayland")
        self.assertEqual(record["desktop"],"GNOME")
        self.assertEqual(record["wayland"],"yes")
        self.assertEqual(record["x11"],"yes")
        self.assertNotIn("wayland-0",diagnostics.record_line(record))
    def test_memory_numbers_from_proc(self):
        files={"/proc/meminfo":"MemTotal:       16000000 kB\nMemAvailable:    8000000 kB\nSwapTotal:       2048000 kB\nSwapFree:        1024000 kB\n","/sys/fs/cgroup/memory.max":"max\n","/sys/fs/cgroup/memory/memory.limit_in_bytes":"4294967296\n","/proc/self/status":"Name:\tpython3\nVmRSS:\t  204800 kB\n"}
        with mock.patch.object(diagnostics,"_linux",lambda:True),mock.patch.object(diagnostics,"_read",lambda path:files.get(path,"")):
            found=diagnostics.memory()
            rss=diagnostics.process_rss()
        self.assertEqual(found["total"],16000000*1024)
        self.assertEqual(found["cgroup_limit"],4294967296)
        self.assertEqual(rss,204800*1024)
    def test_record_line_skips_empty_values(self):
        line=diagnostics.record_line({"app_version":"3.0.0","gtk":"","monitors":None,"scales":[]})
        self.assertEqual(line,"Start record: app_version=3.0.0")
if __name__=="__main__":unittest.main()
