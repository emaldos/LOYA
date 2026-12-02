import json,os,shlex,subprocess,tempfile,unittest
from unittest import mock
from _isolate import ROOT
from Cores import hidden_process
from Cores.Services import terminal_service,wsl_kali_service
from Cores.Services.tools import launch,store
DETACHED_PROCESS=0x00000008
CREATE_NO_WINDOW=0x08000000
WINDOWS={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":True}}
LINUX={"platform":"linux","kali":{"available":True,"reason":"","shell_id":"shell","setup_finished":True,"gui":True,"gui_reason":""},"windows":{"available":False}}
def environment(base,**kali):
    copy=json.loads(json.dumps(base))
    copy["kali"].update(kali)
    return copy
def view(**changes):
    record={"id":"t_0123456789ab","source":"user","name":"Burp Suite","alias":"burp","kind":"gui","target":"kali","binary":"burpsuite","package":"burpsuite","arguments":"","terminal_mode":"line","needs_root":False,"working_dir":"","hotkey":"","icon":"globe","category":"web","favorite":False,"description":"","docs_url":"","integration":None,"installed":None}
    record.update(changes)
    return record
class FakeProcess:
    def __init__(self,code=None):
        self.code=code
        self.pid=4321
    def poll(self):return self.code
class Recorder:
    def __init__(self,code=None):
        self.calls=[]
        self.code=code
    def __call__(self,argv,**keywords):
        self.calls.append((argv,keywords))
        return FakeProcess(self.code)
class ToolErrorTests(unittest.TestCase):
    def test_error_text_carries_json(self):
        error=launch.ToolError("not_installed","Nmap is not installed in Kali.","sudo apt install nmap","sudo apt install nmap")
        text=str(error)
        self.assertTrue(text.startswith("tool_error: "))
        self.assertEqual({"code":"not_installed","message":"Nmap is not installed in Kali.","install_command":"sudo apt install nmap","staged":"sudo apt install nmap","confirm":""},json.loads(text[len("tool_error: "):]))
        self.assertIsInstance(error,ValueError)
class EnvironmentTests(unittest.TestCase):
    def test_windows_environment_without_running_wsl(self):
        with mock.patch.object(launch,"_IS_WINDOWS",True),mock.patch.object(terminal_service,"list_wsl_distros",return_value=["Ubuntu"]),mock.patch.object(wsl_kali_service,"is_ready_for_sessions",return_value=True),mock.patch.object(launch,"_run") as run:
            state=launch.environment()
            self.assertEqual(("windows",False,"wsl:kali-linux",False,None,True),(state["platform"],state["kali"]["available"],state["kali"]["shell_id"],state["kali"]["setup_finished"],state["kali"]["gui"],state["windows"]["available"]))
            self.assertIn("Kali Linux on WSL",state["kali"]["reason"])
            run.assert_not_called()
    def test_gui_probe_uses_exec_and_is_cached(self):
        with mock.patch.object(launch,"_IS_WINDOWS",True),mock.patch.object(launch,"_run",return_value=(1,"")) as run,mock.patch.object(launch,"_STATE",{"gui":None,"gui_reason":"","presence":{}}):
            self.assertFalse(launch.probe_gui())
            self.assertFalse(launch.probe_gui())
            self.assertEqual(1,run.call_count)
            argv=run.call_args[0][0]
            self.assertEqual(["wsl.exe","-d","kali-linux","--exec","sh","-c",launch.GUI_PROBE_SCRIPT],argv)
            self.assertEqual(launch.GUI_REASON,launch._STATE["gui_reason"])
    def test_linux_environment(self):
        with mock.patch.object(launch,"_IS_WINDOWS",False),mock.patch.dict(os.environ,{"DISPLAY":"","WAYLAND_DISPLAY":":wayland-0"}):
            state=launch.environment()
        self.assertEqual(("linux",True,"shell",True,False),(state["platform"],state["kali"]["available"],state["kali"]["shell_id"],state["kali"]["gui"],state["windows"]["available"]))
class AvailabilityTests(unittest.TestCase):
    def test_order(self):
        everything=view(target="windows",needs_root=True,installed=False,binary="putty.exe")
        self.assertEqual("platform",launch.availability(everything,LINUX).code)
        self.assertEqual("kali_missing",launch.availability(view(needs_root=True,installed=False),environment(WINDOWS,available=False,reason="Set up Kali.")).code)
        self.assertEqual("gui_unsupported",launch.availability(view(needs_root=True,installed=False),environment(WINDOWS,gui=False,gui_reason=launch.GUI_REASON)).code)
        root=launch.availability(view(needs_root=True,installed=False),WINDOWS)
        self.assertEqual(("needs_root_gui","sudo burpsuite"),(root.code,root.staged))
        missing=launch.availability(view(installed=False),WINDOWS)
        self.assertEqual(("not_installed","Burp Suite is not installed in Kali.","sudo apt install burpsuite","sudo apt install burpsuite"),(missing.code,missing.message,missing.install_command,missing.staged))
        self.assertIsNone(launch.availability(view(),environment(WINDOWS,gui=None)))
        self.assertIsNone(launch.availability(view(kind="cli",needs_root=True),environment(WINDOWS,gui=False)))
class QuotingTests(unittest.TestCase):
    def test_quote_binary_per_family(self):
        self.assertEqual("nmap",launch.quote_binary("nmap","posix"))
        self.assertEqual("'/opt/my tool/run'",launch.quote_binary("/opt/my tool/run","posix"))
        self.assertEqual("& 'C:\\Program Files\\it''s\\x.exe'",launch.quote_binary("C:\\Program Files\\it's\\x.exe","powershell"))
        self.assertEqual("& 'C:\\a\u2019\u2019b\\x.exe'",launch.quote_binary("C:\\a\u2019b\\x.exe","powershell"))
        self.assertEqual("putty",launch.quote_binary("putty","powershell"))
        self.assertEqual('"C:\\Program Files\\x.exe"',launch.quote_binary("C:\\Program Files\\x.exe","cmd"))
        self.assertEqual("ipconfig",launch.quote_binary("ipconfig","cmd"))
        self.assertEqual(("cmd","powershell","powershell","posix","posix"),tuple(launch.shell_family(shell) for shell in ("cmd","powershell","pwsh","wsl:kali-linux","shell")))
class CliPlanTests(unittest.TestCase):
    def plan(self,tool,state,platform_windows=True,**keywords):
        with mock.patch.object(store,"get",return_value=tool),mock.patch.object(launch,"environment",return_value=state),mock.patch.object(launch,"_IS_WINDOWS",platform_windows),mock.patch.object(launch,"default_windows_shell",return_value="pwsh"):
            return launch.cli_plan(tool["id"],**keywords)
    def test_sudo_and_cd_prefix_on_windows(self):
        tool=view(kind="cli",name="Masscan",binary="masscan",arguments="-p{Ports} {IPv4}",needs_root=True,working_dir="/home/kali/my work",terminal_mode="full")
        plan=self.plan(tool,WINDOWS)
        self.assertEqual("cd -- '/home/kali/my work' && sudo masscan -p{Ports} {IPv4}",plan["line"])
        self.assertEqual(("wsl:kali-linux","Kali Linux (WSL)","","full",["Ports","IPv4"]),(plan["shell_id"],plan["shell_label"],plan["cwd"],plan["terminal_mode"],plan["unresolved"]))
        self.assertEqual({"tool_id","shell_id","shell_label","line","cwd","name","terminal_mode","unresolved"},set(plan))
        self.assertEqual("cd -- ~/'a b' && sudo masscan",self.plan(dict(tool,working_dir="~/a b"),WINDOWS,arguments="")["line"])
        self.assertEqual("cd ~ && sudo masscan -sV",self.plan(dict(tool,working_dir="~"),WINDOWS,arguments="-sV")["line"])
    def test_linux_uses_cwd_and_the_given_shell(self):
        tool=view(kind="cli",binary="/opt/tools/my scan",arguments="",working_dir="/tmp")
        plan=self.plan(tool,LINUX,platform_windows=False,arguments="-x {URL}",shell_id="zsh")
        self.assertEqual(("'/opt/tools/my scan' -x {URL}","/tmp","zsh",["URL"]),(plan["line"],plan["cwd"],plan["shell_id"],plan["unresolved"]))
    def test_linux_without_working_dir_starts_in_home(self):
        plan=self.plan(view(kind="cli",binary="tcpdump",arguments="-w capture.pcap",working_dir=""),LINUX,platform_windows=False)
        self.assertEqual(os.path.expanduser("~"),plan["cwd"])
        self.assertEqual("",self.plan(view(kind="cli",binary="nmap",working_dir=""),WINDOWS)["cwd"])
    def test_windows_tool_quoting_per_shell(self):
        tool=view(kind="cli",target="windows",binary="C:\\Tools\\scan.exe",arguments="/all")
        self.assertEqual(("pwsh","& 'C:\\Tools\\scan.exe' /all"),(self.plan(tool,WINDOWS)["shell_id"],self.plan(tool,WINDOWS)["line"]))
        self.assertEqual('"C:\\Tools\\scan.exe" /all',self.plan(tool,WINDOWS,shell_id="cmd")["line"])
    def test_cli_availability_rules(self):
        with self.assertRaises(launch.ToolError) as error:self.plan(view(kind="cli",target="windows",binary="x"),LINUX,platform_windows=False)
        self.assertEqual("platform",error.exception.code)
        with self.assertRaises(launch.ToolError) as error:self.plan(view(kind="cli"),environment(WINDOWS,available=False,reason="No Kali."))
        self.assertEqual(("kali_missing","No Kali."),(error.exception.code,error.exception.message))
        with self.assertRaises(launch.ToolError) as error:self.plan(view(kind="cli",installed=False),WINDOWS)
        self.assertEqual("not_installed",error.exception.code)
        self.assertEqual("burpsuite",self.plan(view(kind="cli",needs_root=True),environment(WINDOWS,gui=False))["line"].split()[-1])
    def test_arguments_with_line_breaks_are_refused(self):
        with self.assertRaises(ValueError):self.plan(view(kind="cli"),WINDOWS,arguments="-a\nrm -rf /")
class FillTests(unittest.TestCase):
    def test_token_fill_keeps_hostile_values_in_one_item(self):
        hostile='a b"; rm -rf /'
        self.assertEqual(["--name",hostile,"-u","http://x/"+hostile],launch.fill_arguments("--name {Value} -u 'http://x/{value}'",{"VALUE":hostile}))
        self.assertEqual(["-i","10.0.0.1 10.0.0.2"],launch.fill_arguments("-i {Hosts}",{"hosts":["10.0.0.1","10.0.0.2"]}))
    def test_bad_values_and_quotes_are_refused(self):
        for bad in ("a\nb","a\rb","a\x00b"):
            with self.assertRaises(ValueError):launch.fill_arguments("{X}",{"X":bad})
        with self.assertRaises(ValueError):launch.fill_arguments("'open",{})
    def test_unresolved_is_refused(self):
        with self.assertRaises(launch.ToolError) as error:launch.gui_argv(view(arguments="-t {IPv4}"),{},None,WINDOWS)
        self.assertEqual("unresolved",error.exception.code)
        self.assertIn("{IPv4}",error.exception.message)
class ArgvTests(unittest.TestCase):
    def test_wsl_gui_argv_uses_exec_without_a_shell(self):
        argv,cwd=launch.gui_argv(view(arguments="--project {Name}",working_dir="/home/kali"),{"name":"x; id"},None,WINDOWS)
        self.assertEqual(["wsl.exe","-d","kali-linux","--cd","/home/kali","--exec","burpsuite","--project","x; id"],argv)
        self.assertIsNone(cwd)
        self.assertNotIn("sh",argv);self.assertNotIn("-c",argv)
        self.assertEqual("~",launch.gui_argv(view(),{},None,WINDOWS)[0][4])
        self.assertEqual(["wsl.exe","-d","kali-linux","--cd","~","--exec","burpsuite","-x"],launch.gui_argv(view(arguments="--ignored"),{},"-x",WINDOWS)[0])
    def test_linux_argv_resolves_the_binary(self):
        with mock.patch.object(launch.shutil,"which",return_value="/usr/bin/burpsuite"):
            argv,cwd=launch.gui_argv(view(),{},None,LINUX)
        self.assertEqual((["/usr/bin/burpsuite"],os.path.expanduser("~")),(argv,cwd))
        with mock.patch.object(launch.shutil,"which",return_value=None),self.assertRaises(launch.ToolError) as error:launch.gui_argv(view(),{},None,LINUX)
        self.assertEqual("not_installed",error.exception.code)
    def test_windows_programs_must_be_exe(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TEMP")) as folder:
            for name in ("app.exe","app.bat","tool.bat"):open(os.path.join(folder,name),"w").close()
            with mock.patch.dict(os.environ,{"PATH":folder}):
                self.assertEqual(os.path.join(folder,"app.exe"),launch.resolve_windows_exe("app"))
                self.assertIsNone(launch.resolve_windows_exe("tool"))
                self.assertIsNone(launch.resolve_windows_exe(os.path.join(folder,"app.bat")))
                argv,cwd=launch.gui_argv(view(target="windows",binary="app"),{},"",WINDOWS)
                self.assertEqual(([os.path.join(folder,"app.exe")],folder),(argv,cwd))
                with self.assertRaises(launch.ToolError):launch.gui_argv(view(target="windows",binary="tool"),{},"",WINDOWS)
class PresenceTests(unittest.TestCase):
    def test_wsl_presence_check_passes_the_name_as_an_argument_and_caches(self):
        with mock.patch.object(launch,"_run",return_value=(127,"")) as run,mock.patch.object(launch,"_STATE",{"gui":None,"gui_reason":"","presence":{}}):
            self.assertFalse(launch.binary_present(view(),WINDOWS))
            self.assertFalse(launch.binary_present(view(),WINDOWS))
            self.assertEqual(1,run.call_count)
            self.assertEqual(["wsl.exe","-d","kali-linux","--exec","sh","-c",launch.PRESENCE_SCRIPT,"sh","burpsuite"],run.call_args[0][0])
            run.return_value=(None,"timed out")
            self.assertIsNone(launch.binary_present(view(binary="other"),WINDOWS))
class SpawnTests(unittest.TestCase):
    def test_windows_spawn_hides_the_console_and_drops_loya_variables(self):
        recorder=Recorder()
        with mock.patch.object(launch,"_IS_WINDOWS",True),mock.patch.object(launch.subprocess,"Popen",recorder),mock.patch.dict(os.environ,{"LOYA_SECRET":"x","loya_lower":"y","WSLENV":"LOYA_SECRET:PATH/l"}):
            launch._spawn(["wsl.exe","-d","kali-linux","--exec","burpsuite"],None)
        argv,keywords=recorder.calls[0]
        self.assertEqual(hidden_process.hidden_process_flags(new_group=True),keywords["creationflags"])
        if os.name=="nt":self.assertTrue(keywords["creationflags"]&CREATE_NO_WINDOW)
        self.assertFalse(keywords["creationflags"]&DETACHED_PROCESS)
        self.assertNotIn("shell",keywords);self.assertNotIn("start_new_session",keywords)
        self.assertEqual((subprocess.DEVNULL,subprocess.DEVNULL,subprocess.DEVNULL,True),(keywords["stdin"],keywords["stdout"],keywords["stderr"],keywords["close_fds"]))
        self.assertFalse([key for key in keywords["env"] if key.upper().startswith("LOYA_")])
        self.assertEqual(("1","PATH/l"),(keywords["env"]["WSL_UTF8"],keywords["env"]["WSLENV"]))
    def test_linux_spawn_starts_a_new_session(self):
        recorder=Recorder()
        with mock.patch.object(launch,"_IS_WINDOWS",False),mock.patch.object(launch.subprocess,"Popen",recorder),mock.patch.dict(os.environ,{"LOYA_SECRET":"x"}):
            launch._spawn(["/usr/bin/burpsuite"],"/tmp")
        argv,keywords=recorder.calls[0]
        self.assertEqual((["/usr/bin/burpsuite"],True,"/tmp"),(argv,keywords["start_new_session"],keywords["cwd"]))
        self.assertNotIn("creationflags",keywords);self.assertNotIn("shell",keywords)
        self.assertNotIn("LOYA_SECRET",keywords["env"]);self.assertNotIn("WSL_UTF8",keywords["env"])
class LaunchGuiTests(unittest.TestCase):
    def launch(self,tool,state=WINDOWS,code=None,present=True,**keywords):
        recorder=Recorder(code)
        audit=[]
        with mock.patch.object(store,"get",return_value=tool),mock.patch.object(launch,"environment",return_value=state),mock.patch.object(launch,"_IS_WINDOWS",state["platform"]=="windows"),mock.patch.object(launch,"binary_present",return_value=present),mock.patch.object(launch.subprocess,"Popen",recorder),mock.patch.object(launch,"EXIT_WAIT_SECONDS",0.01),mock.patch("Cores.Services.security_service.log_audit_event",side_effect=lambda *arguments:audit.append(arguments)):
            try:return launch.launch_gui(tool["id"],**keywords),recorder,audit
            except launch.ToolError as error:return error,recorder,audit
    def test_started_and_audited(self):
        result,recorder,audit=self.launch(view(arguments="--config {File}"),values={"file":"/tmp/my config.json"})
        self.assertEqual({"started":True,"pid":4321,"preview":subprocess.list2cmdline(recorder.calls[0][0]),"as_root":False},result)
        self.assertEqual(["wsl.exe","-d","kali-linux","--cd","~","--exec","burpsuite","--config","/tmp/my config.json"],recorder.calls[0][0])
        self.assertEqual(("tool_launch_gui",True),(audit[0][0],audit[0][2]))
        self.assertTrue(audit[0][1].startswith("burp: wsl.exe"))
    def test_linux_preview_uses_posix_quoting(self):
        with mock.patch.object(launch.shutil,"which",return_value="/usr/bin/burpsuite"):result,_recorder,_audit=self.launch(view(),LINUX,arguments="-x 'a b'")
        self.assertEqual(shlex.join(["/usr/bin/burpsuite","-x","a b"]),result["preview"])
    def test_early_exit(self):
        error,_recorder,audit=self.launch(view(),code=3)
        self.assertEqual("exited",error.code)
        self.assertIn("exit 3",error.message)
        self.assertEqual("burpsuite",error.staged)
        self.assertFalse(audit[0][2])
        error,_recorder,_audit=self.launch(view(working_dir="~/work",arguments="--project {Name}"),code=1,values={"name":"a b"})
        self.assertEqual("cd -- ~/work && burpsuite --project 'a b'",error.staged)
        result,_recorder,_audit=self.launch(view(),code=0)
        self.assertTrue(result["started"])
    def test_refusals_never_spawn(self):
        for tool,state,present,code in ((view(),environment(WINDOWS,gui=False),True,"gui_unsupported"),(view(needs_root=True),WINDOWS,True,"needs_root_gui"),(view(),WINDOWS,False,"not_installed"),(view(arguments="{IPv4}"),WINDOWS,True,"unresolved")):
            with self.subTest(code=code):
                error,recorder,_audit=self.launch(tool,state,present=present)
                self.assertEqual(code,error.code)
                self.assertEqual([],recorder.calls)
        with mock.patch.object(store,"get",return_value=view(kind="cli")),self.assertRaises(ValueError):launch.launch_gui("t_0123456789ab")
    def test_probe_runs_once_when_unknown(self):
        with mock.patch.object(launch,"probe_gui") as probe:
            self.launch(view(),environment(WINDOWS,gui=None))
        probe.assert_called_once_with()
if __name__=="__main__":unittest.main()
