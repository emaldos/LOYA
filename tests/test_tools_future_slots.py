import json,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.tools import launch,model,store
WINDOWS={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":True},"distros":["kali-linux","Ubuntu-24.04"]}
LINUX={"platform":"linux","kali":{"available":True,"reason":"","shell_id":"shell","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":False}}
def view(**changes):
    record={"id":"t_0123456789ab","source":"user","name":"Burp Suite","alias":"burp","kind":"gui","target":"kali","binary":"burpsuite","package":"burpsuite","arguments":"","terminal_mode":"line","needs_root":False,"working_dir":"","hotkey":"","icon":"globe","category":"web","favorite":False,"description":"","docs_url":"","integration":None,"installed":None,"distro":""}
    record.update(changes)
    return record
def base(**changes):return dict({"name":"Scanner","alias":"scanner","binary":"scanner"},**changes)
class DistroFieldTests(unittest.TestCase):
    def test_distro_is_validated_and_normalized(self):
        self.assertEqual("",model.normalize_record(base())[0]["distro"])
        self.assertEqual("",model.normalize_record(base(distro="kali-linux"))[0]["distro"])
        self.assertEqual("Ubuntu-24.04",model.normalize_record(base(distro="Ubuntu-24.04"))[0]["distro"])
        self.assertEqual("",model.normalize_record(base(target="windows",binary="putty.exe",distro="Ubuntu"))[0]["distro"])
        for bad in ("-x","a b","x;id","../x","x"*80):
            with self.subTest(bad=bad):self.assertIn("distro",[error["field"] for error in model.normalize_record(base(distro=bad))[1]])
    def test_shell_and_argv_follow_the_distro(self):
        tool=view(distro="Ubuntu-24.04")
        self.assertEqual("wsl:Ubuntu-24.04",launch.kali_shell_id(tool,WINDOWS))
        self.assertEqual("shell",launch.kali_shell_id(tool,LINUX))
        self.assertEqual("wsl:kali-linux",launch.kali_shell_id(view(),WINDOWS))
        self.assertEqual(["wsl.exe","-d","Ubuntu-24.04","--cd","~","--exec","burpsuite"],launch.gui_argv(tool,{},None,WINDOWS)[0])
    def test_missing_distro_blocks_the_tool(self):
        error=launch.availability(view(distro="Debian"),WINDOWS)
        self.assertEqual("kali_missing",error.code)
        self.assertIn("Debian",error.message)
        self.assertIsNone(launch.availability(view(distro="Ubuntu-24.04"),WINDOWS))
        self.assertIsNone(launch.availability(view(distro="Debian"),LINUX))
    def test_presence_check_uses_the_distro(self):
        with mock.patch.object(launch,"_run",return_value=(0,"")) as run:
            launch._STATE["presence"].clear()
            self.assertTrue(launch.binary_present(view(distro="Ubuntu-24.04"),WINDOWS))
        self.assertEqual(["wsl.exe","-d","Ubuntu-24.04","--exec","sh","-c",launch.PRESENCE_SCRIPT,"sh","burpsuite"],run.call_args[0][0])
        launch._STATE["presence"].clear()
class RootGuiTests(unittest.TestCase):
    def test_needs_root_gui_offers_a_confirm(self):
        error=launch.availability(view(needs_root=True),WINDOWS)
        self.assertEqual(("needs_root_gui","root","sudo burpsuite"),(error.code,error.confirm,error.staged))
        self.assertIsNone(launch.availability(view(needs_root=True),WINDOWS,as_root=True))
        windows=launch.availability(view(needs_root=True,target="windows",binary="putty.exe"),WINDOWS,as_root=True)
        self.assertEqual(("needs_root_gui",""),(windows.code,windows.confirm))
    def test_wsl_root_argv(self):
        argv,_cwd=launch.gui_argv(view(needs_root=True,arguments="-x {A}"),{"A":"a b; id"},None,WINDOWS,as_root=True)
        self.assertEqual(["wsl.exe","-d","kali-linux","-u","root","--cd","~","--exec","burpsuite","-x","a b; id"],argv)
    def test_linux_root_uses_pkexec_without_a_shell(self):
        with mock.patch.object(launch.shutil,"which",side_effect=lambda name:"/usr/bin/"+name),mock.patch.dict(launch.os.environ,{"DISPLAY":":0","XAUTHORITY":"/home/k/.Xauthority","LOYA_SECRET":"x"},clear=False):
            argv,_cwd=launch.gui_argv(view(needs_root=True),{},None,LINUX,as_root=True)
        self.assertEqual(["/usr/bin/pkexec","env"],argv[:2])
        self.assertIn("DISPLAY=:0",argv)
        self.assertEqual("/usr/bin/burpsuite",argv[-1])
        self.assertFalse(any("LOYA_" in item for item in argv))
    def test_linux_without_pkexec_has_no_confirm(self):
        with mock.patch.object(launch.shutil,"which",return_value=None):
            error=launch.availability(view(needs_root=True),LINUX)
        self.assertEqual("",error.confirm)
    def test_launch_as_root_is_audited(self):
        tool=view(needs_root=True)
        process=mock.Mock(pid=7);process.poll.return_value=None
        with mock.patch.object(store,"get",return_value=tool),mock.patch.object(launch,"environment",return_value=json.loads(json.dumps(WINDOWS))),mock.patch.object(launch,"binary_present",return_value=True),mock.patch.object(launch,"_spawn",return_value=process) as spawn,mock.patch.object(launch,"EXIT_WAIT_SECONDS",0),mock.patch("Cores.Services.security_service.log_audit_event") as audit:
            with self.assertRaises(launch.ToolError):launch.launch_gui(tool["id"])
            result=launch.launch_gui(tool["id"],{},None,True)
        self.assertTrue(result["as_root"])
        self.assertIn("-u",spawn.call_args[0][0])
        self.assertIn("burp as root",audit.call_args[0][1])
        with mock.patch.object(store,"get",return_value=view()),mock.patch.object(launch,"environment",return_value=json.loads(json.dumps(WINDOWS))),mock.patch.object(launch,"binary_present",return_value=True),mock.patch.object(launch,"_spawn",return_value=process) as spawn,mock.patch.object(launch,"EXIT_WAIT_SECONDS",0),mock.patch("Cores.Services.security_service.log_audit_event"):
            self.assertFalse(launch.launch_gui("t_0123456789ab",{},None,True)["as_root"])
        self.assertNotIn("-u",spawn.call_args[0][0])
class AtLineTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual({"alias":"nmap","arguments":None},launch.parse_at_line("  @Nmap"))
        self.assertEqual({"alias":"nmap","arguments":"-p 80 {IPv4}"},launch.parse_at_line("@nmap -p 80 {IPv4}  "))
        for text in ("nmap","@@nmap","@(x)","@nmap\nid","@'x'@","echo @nmap"):
            with self.subTest(text=text):self.assertIsNone(launch.parse_at_line(text))
class StoreSlotTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        for patch in (mock.patch.object(launch,"environment",side_effect=lambda refresh=False:json.loads(json.dumps(WINDOWS))),mock.patch.object(launch,"default_windows_shell",return_value="powershell"),mock.patch.object(launch,"platform",return_value="windows"),mock.patch("Cores.Services.security_service.log_audit_event")):
            patch.start();self.addCleanup(patch.stop)
    def tearDown(self):self.iso.stop()
    def test_expand_at_line_for_chain_steps(self):
        plan=launch.expand_at_line("@nmap -p 80 {IPv4}","wsl:kali-linux")
        self.assertEqual(("nmap -p 80 {IPv4}","b_nmap",["IPv4"]),(plan["line"],plan["tool_id"],plan["unresolved"]))
        self.assertIsNone(launch.expand_at_line("@nothere -x"))
        self.assertIsNone(launch.expand_at_line("echo hi"))
        with self.assertRaises(ValueError):launch.expand_at_line("@burp")
    def test_view_uses_the_distro_shell_and_skips_kali_detection(self):
        saved=store.save({"name":"Ubuntu nmap","alias":"unmap","binary":"nmap","distro":"Ubuntu-24.04"})
        self.assertEqual(("wsl:Ubuntu-24.04",None,"Ubuntu-24.04"),(saved["shell_id"],saved["installed"],saved["distro"]))
        self.assertEqual("wsl:Ubuntu-24.04",launch.cli_plan(saved["id"])["shell_id"])
    def test_root_gui_tool_is_available_after_confirm(self):
        saved=store.save({"name":"Root GUI","alias":"rootgui","binary":"wireshark","kind":"gui","needs_root":True})
        self.assertEqual((True,""),(saved["available"],saved["unavailable_reason"]))
    def test_public_list_hides_machine_details(self):
        store.save({"name":"Secret path tool","alias":"secret","binary":"/opt/private/tool","working_dir":"/home/me/clients/acme","arguments":"-p hunter2","hotkey":"Alt+Shift+Q"})
        rows=store.public_list()
        self.assertTrue(rows)
        text=json.dumps(rows)
        for leak in ("/opt/private","/home/me","hunter2","Alt+Shift+Q","binary","working_dir","arguments","hotkey"):self.assertNotIn(leak,text)
        self.assertEqual(set(store.PUBLIC_KEYS),set(rows[0]))
        store.set_hidden("b_kismet",True)
        self.assertNotIn("b_kismet",[row["id"] for row in store.public_list()])
if __name__=="__main__":unittest.main()
