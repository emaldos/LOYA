import unittest
from _isolate import IsolatedData
from Cores.Services import terminal_listeners as listeners
class PortTests(unittest.TestCase):
    def test_valid_port(self):
        self.assertEqual(4444,listeners.clean_port("4444"))
    def test_rejects_out_of_range(self):
        with self.assertRaises(ValueError):listeners.clean_port(0)
        with self.assertRaises(ValueError):listeners.clean_port(70000)
    def test_rejects_junk(self):
        with self.assertRaises(ValueError):listeners.clean_port("nope")
_LINUX_SPECS=(
    {"id":"nc","binaries":("nc","netcat"),"label":"netcat","detail":"nc / netcat listener"},
    {"id":"ncat","binaries":("ncat",),"label":"Ncat","detail":"Nmap's netcat (ncat)"},
    {"id":"socat","binaries":("socat",),"label":"socat","detail":"socat TCP listener"},
    {"id":"pwncat","binaries":("pwncat-cs","pwncat"),"label":"pwncat","detail":"pwncat reverse shell handler"},
)
class ToolDetectionTests(unittest.TestCase):
    def setUp(self):
        self.real_which=listeners.shutil.which
        self.real_specs=listeners._tool_specs
        listeners._tool_specs=lambda:_LINUX_SPECS
    def tearDown(self):
        listeners.shutil.which=self.real_which
        listeners._tool_specs=self.real_specs
    def test_no_tools_reports_a_message(self):
        listeners.shutil.which=lambda name:None
        tools=listeners.listener_tools()
        self.assertFalse(tools["available"])
        self.assertTrue(tools["message"])
    def test_detected_tool_is_offered(self):
        listeners.shutil.which=lambda name:"/usr/bin/"+name if name in ("ncat","nc") else None
        tools=listeners.listener_tools()
        self.assertTrue(tools["available"])
        self.assertIn(tools["default"],{tool["id"] for tool in tools["tools"] if tool["available"]})
    def test_command_uses_the_detected_binary(self):
        listeners.shutil.which=lambda name:"/usr/bin/"+name if name=="socat" else None
        tool,command=listeners.listener_command("socat",9001)
        self.assertEqual("socat",tool["id"])
        self.assertIn("TCP-LISTEN:9001,reuseaddr",command)
    def test_missing_requested_tool_raises(self):
        listeners.shutil.which=lambda name:"/usr/bin/nc" if name=="nc" else None
        with self.assertRaises(ValueError):listeners.listener_command("socat",9001)
class ParseTests(unittest.TestCase):
    def test_ncat_line(self):
        self.assertEqual([("10.10.14.3",51734)],listeners.parse_connections("Ncat: Connection from 10.10.14.3:51734."))
    def test_openbsd_nc_line(self):
        self.assertEqual([("192.168.1.9",44012)],listeners.parse_connections("Connection received on 192.168.1.9 44012"))
    def test_socat_line(self):
        found=listeners.parse_connections("socat[2211] N accepting connection from AF=2 172.16.0.5:60012 on AF=2 0.0.0.0:4444")
        self.assertEqual("172.16.0.5",found[0][0])
    def test_ignores_non_ip_text(self):
        self.assertEqual([],listeners.parse_connections("listening on [any] 4444 ..."))
class ShellUpgradeTests(unittest.TestCase):
    def test_includes_the_pty_spawn_and_stty(self):
        steps=listeners.shell_upgrade_steps(50,120)
        texts=[step["text"] for step in steps]
        self.assertIn("python3 -c 'import pty; pty.spawn(\"/bin/bash\")'",texts)
        self.assertIn("stty raw -echo; fg",texts)
        self.assertTrue(any(step["text"].startswith("export TERM=") for step in steps))
        self.assertTrue(any("stty rows 50 columns 120"==step["text"] for step in steps))
    def test_the_suspend_step_is_local_and_never_auto_runs_on_the_remote(self):
        steps=listeners.shell_upgrade_steps()
        suspend=[step for step in steps if step.get("key")=="suspend"]
        self.assertEqual(1,len(suspend))
        self.assertEqual("local",suspend[0]["on"])
    def test_term_value_is_sanitised(self):
        steps=listeners.shell_upgrade_steps(term="xterm; rm -rf /")
        value=[step["text"] for step in steps if step["text"].startswith("export TERM=")][0].split("=",1)[1]
        self.assertNotIn(" ",value)
        self.assertNotIn(";",value)
class EventQueueTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData()
        self.isolated.start()
        listeners.reset()
    def tearDown(self):
        listeners.reset()
        self.isolated.stop()
    def _listener(self,project_uid=""):
        return {"id":"ln_test","session_id":"sess1","port":4444,"tool":"nc","tool_label":"netcat","project_uid":project_uid,"connections":[]}
    def test_connection_is_recorded_and_polled(self):
        listener=self._listener()
        listeners._record_connection(listener,"10.0.0.8",51000)
        polled=listeners.poll_connections(0)
        self.assertEqual(1,len(polled["events"]))
        self.assertEqual("10.0.0.8",polled["events"][0]["ip"])
        self.assertEqual(1,len(listener["connections"]))
    def test_poll_cursor_only_returns_new_events(self):
        listener=self._listener()
        listeners._record_connection(listener,"10.0.0.8",1)
        first=listeners.poll_connections(0)
        listeners._record_connection(listener,"10.0.0.9",2)
        second=listeners.poll_connections(first["cursor"])
        self.assertEqual(1,len(second["events"]))
        self.assertEqual("10.0.0.9",second["events"][0]["ip"])
    def test_out_of_scope_connection_is_flagged_not_dropped(self):
        def fake_status(ip,uid):return "out_of_scope"
        real=listeners._scope_status
        listeners._scope_status=fake_status
        try:
            listeners._record_connection(self._listener("pj_0123456789abcdef"),"8.8.8.8",53)
            event=listeners.poll_connections(0)["events"][0]
            self.assertTrue(event["out_of_scope"])
            self.assertIn("Out of scope",event["message"])
        finally:
            listeners._scope_status=real
if __name__=="__main__":
    unittest.main()
