import ast,os,subprocess,sys,tempfile,unittest
from unittest import mock
from _isolate import ROOT
from Cores import hidden_process
from Cores.Services import terminal_service as terminal
from Cores.Services import ext_agents_service as ext_agents
from Cores.Services import flow_scripts
from Cores.Update import update_service
DETACHED_PROCESS=0x00000008
CREATE_NO_WINDOW=0x08000000
CREATE_NEW_PROCESS_GROUP=0x00000200
SCANNED_PATHS=("Cores","tools","LOYA_Note.py","RunNote.py")
PROCESS_FUNCTIONS={"subprocess":{"Popen","run","call","check_call","check_output","getoutput","getstatusoutput"},"asyncio":{"create_subprocess_exec","create_subprocess_shell"},"os":{"system","popen","startfile","posix_spawn","posix_spawnp","spawnl","spawnle","spawnlp","spawnlpe","spawnv","spawnve","spawnvp","spawnvpe","execl","execle","execlp","execlpe","execv","execve","execvp","execvpe"}}
VISIBLE_ALLOWED={
    ("Cores/Bridge/api.py","UpdateAPI._open_path"):"shell open of a file or folder, no console program",
    ("Cores/os_toast.py","_dbus_call"):"Linux only: gdbus",
    ("Cores/os_toast.py","_send_linux"):"Linux only: notify-send",
    ("Cores/Services/ext_connections_service.py","_open_os_terminal"):"intentional console: the CLI sign in terminal (CREATE_NEW_CONSOLE)",
    ("Cores/Services/notes_service.py","_open_with_system"):"shell open of an attachment, runnable types are blocked",
    ("Cores/Services/report_pdf_native.py","_gtk_print_worker"):"Linux only: WebKitGTK print helper",
    ("Cores/Update/recovery.py","open_with_desktop"):"Linux and macOS only: xdg-open and open",
    ("Cores/Update/recovery.py","_open_path"):"shell open of a file or folder, no console program",
    ("Cores/Update/recovery.py","_restart_launcher"):"intentional console: the launcher restarts in a new console (CREATE_NEW_CONSOLE)",
    ("Cores/Update/recovery.py","_run_downgrade_interactive"):"runs inside the recovery console and shares it",
    ("LOYA_Note.py","_open_recovery_mode"):"intentional console: the recovery menu (CREATE_NEW_CONSOLE)",
    ("RunNote.py","_restart_self"):"intentional console: the launcher restarts in a new console (CREATE_NEW_CONSOLE)",
    ("RunNote.py","_run"):"the launcher runs in the user's console and shares it",
    ("RunNote.py","_make_hidden_windows"):"the launcher runs in the user's console and shares it",
    ("RunNote.py","_python_mm"):"the launcher runs in the user's console and shares it",
    ("RunNote.py","_venv_imports_ok"):"the launcher runs in the user's console and shares it",
    ("tools/ci_checks.py","crlf_files"):"developer tool run from a console",
    ("tools/ci_install.py","main"):"developer tool run from a console",
    ("tools/secret_scan.py","run_git"):"developer tool run from a console",
}
DETACHED_ALLOWED={("RunNote.py","_spawn_app"):"DETACHED_PROCESS only for pythonw.exe, which never has a console"}
PYTHON_CHILD_ALLOWED={
    ("Cores/Services/flow_rules.py","_matcher_argv"):"the regex matcher starts no process",
    ("Cores/Services/terminal_service.py","_runner_argv"):"the job runner starts every command with CREATE_NO_WINDOW",
    ("Cores/Services/report_pdf_native.py","_gtk_print_worker"):"Linux only: WebKitGTK print helper",
    ("RunNote.py","_ensure_venv"):"the launcher runs in the user's console and shares it",
    ("tools/ci_install.py","install_command"):"developer tool run from a console",
}
WINDOWS_TESTS={"_IS_WINDOWS","_is_win()","_is_windows()","os.name == 'nt'","sys.platform == 'win32'","sys.platform.startswith('win')"}
POSIX_TESTS={"os.name != 'nt'","sys.platform.startswith('linux')","sys.platform == 'darwin'"}
def windows_truth(test):
    if isinstance(test,ast.UnaryOp) and isinstance(test.op,ast.Not):
        inner=windows_truth(test.operand)
        return None if inner is None else not inner
    if isinstance(test,ast.BoolOp):
        parts=[windows_truth(value) for value in test.values]
        if isinstance(test.op,ast.Or):return True if True in parts else (False if all(part is False for part in parts) else None)
        return False if False in parts else (True if all(part is True for part in parts) else None)
    text=ast.unparse(test)
    if text in WINDOWS_TESTS:return True
    if text in POSIX_TESTS:return False
    return None
def hides_console(words,numbers):return any("NO_WINDOW" in word or word=="hidden_process_flags" for word in words) or any(number&CREATE_NO_WINDOW for number in numbers)
def detaches(words,numbers):return "DETACHED_PROCESS" in words or any(number&DETACHED_PROCESS for number in numbers)
def collect_tokens(node,words,numbers,smallest_number=0):
    for child in ast.walk(node):
        if isinstance(child,ast.Name):words.add(child.id)
        elif isinstance(child,ast.Attribute):words.add(child.attr)
        elif isinstance(child,ast.Constant) and isinstance(child.value,str):words.add(child.value)
        elif isinstance(child,ast.Constant) and type(child.value) is int and child.value>=smallest_number:numbers.add(child.value)
def is_process_call(node):
    function=node.func
    return isinstance(function,ast.Attribute) and isinstance(function.value,ast.Name) and function.attr in PROCESS_FUNCTIONS.get(function.value.id,())
def assigned_values(statements,name):
    values=[]
    for node in statements:
        if isinstance(node,ast.Assign):targets=node.targets
        elif isinstance(node,ast.AugAssign):targets=[node.target]
        else:continue
        for target in targets:
            base=target.value if isinstance(target,ast.Subscript) else target
            if isinstance(base,ast.Name) and base.id==name:values.append(node.value)
    return values
class ProcessStartScanner(ast.NodeVisitor):
    def __init__(self,tree):
        self.tree=tree
        self.scope=[]
        self.functions=[]
        self.module_functions={node.name:node for node in tree.body if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))}
        self.process_starts=[]
        self.python_children=[]
        self.posix_only=0
    def qualified_name(self):return ".".join(self.scope) or "<module>"
    def visit_block(self,statements,posix_only=False):
        added=int(posix_only)
        self.posix_only+=added
        for statement in statements:
            self.visit(statement)
            if isinstance(statement,ast.If) and windows_truth(statement.test) is True and statement.body and isinstance(statement.body[-1],(ast.Return,ast.Raise)):
                self.posix_only+=1;added+=1
        self.posix_only-=added
    def visit_If(self,node):
        truth=windows_truth(node.test)
        self.visit(node.test)
        self.visit_block(node.body,truth is False)
        self.visit_block(node.orelse,truth is True)
    def visit_ClassDef(self,node):
        self.scope.append(node.name);self.generic_visit(node);self.scope.pop()
    def visit_FunctionDef(self,node):
        self.scope.append(node.name);self.functions.append(node);self.visit_block(node.body);self.functions.pop();self.scope.pop()
    visit_AsyncFunctionDef=visit_FunctionDef
    def visit_Call(self,node):
        if is_process_call(node) and not self.posix_only:self.process_starts.append((self.qualified_name(),node.lineno,*self.launch_tokens(node)))
        self.generic_visit(node)
    def visit_List(self,node):
        if node.elts and ast.unparse(node.elts[0])=="sys.executable" and not self.posix_only:self.python_children.append((self.qualified_name(),node.lineno))
        self.generic_visit(node)
    def launch_tokens(self,call):
        words=set();numbers=set()
        for keyword in call.keywords:
            if keyword.arg in ("creationflags",None):self.resolve(keyword.value,words,numbers,3)
        return words,numbers
    def resolve(self,expression,words,numbers,depth):
        collect_tokens(expression,words,numbers)
        if depth<=0:return
        local=list(ast.walk(self.functions[-1])) if self.functions else []
        for name in sorted({node.id for node in ast.walk(expression) if isinstance(node,ast.Name)}):
            for value in assigned_values(local,name) or assigned_values(self.tree.body,name):self.resolve(value,words,numbers,depth-1)
            if name in self.module_functions:collect_tokens(self.module_functions[name],words,numbers,smallest_number=0x100)
def scanned_files(root):
    for entry in SCANNED_PATHS:
        path=os.path.join(root,entry)
        if os.path.isfile(path):yield path
        for folder,_subfolders,names in os.walk(path):
            for name in sorted(names):
                if name.endswith(".py"):yield os.path.join(folder,name)
def scan(root):
    problems=[];used=set()
    for path in scanned_files(root):
        relative_path=os.path.relpath(path,root).replace(os.sep,"/")
        with open(path,encoding="utf-8") as handle:tree=ast.parse(handle.read(),filename=path)
        scanner=ProcessStartScanner(tree)
        scanner.visit(tree)
        for name,line,words,numbers in scanner.process_starts:
            key=(relative_path,name)
            if detaches(words,numbers):
                if key in DETACHED_ALLOWED:used.add(("detached",key))
                else:problems.append(f"{relative_path}:{line} {name} uses DETACHED_PROCESS: a console child of it opens a visible window, use CREATE_NO_WINDOW")
            elif not hides_console(words,numbers):
                if key in VISIBLE_ALLOWED:used.add(("visible",key))
                else:problems.append(f"{relative_path}:{line} {name} starts a process without CREATE_NO_WINDOW: it opens a visible console window on Windows")
        for name,line in scanner.python_children:
            key=(relative_path,name)
            if key in PYTHON_CHILD_ALLOWED:used.add(("python",key))
            else:problems.append(f"{relative_path}:{line} {name} starts sys.executable (pythonw.exe in the app, so every console program it starts opens a window): use console_python()")
    for kind,allowed in (("visible",VISIBLE_ALLOWED),("detached",DETACHED_ALLOWED),("python",PYTHON_CHILD_ALLOWED)):
        problems+=[f"stale {kind} allow list entry {key}" for key in allowed if (kind,key) not in used]
    return problems
class CapturedPopen:
    calls=[]
    def __init__(self,argv,**keywords):
        CapturedPopen.calls.append((argv,keywords))
        self.pid=4242
class ProcessStartAuditTests(unittest.TestCase):
    def test_every_windows_reachable_process_start_hides_its_console(self):
        self.assertEqual([],scan(ROOT))
    def test_the_scan_covers_the_database_server_starts(self):
        path=os.path.join(ROOT,"Cores","pg_runtime.py")
        with open(path,encoding="utf-8") as handle:tree=ast.parse(handle.read(),filename=path)
        scanner=ProcessStartScanner(tree)
        scanner.visit(tree)
        names={name for name,_line,words,numbers in scanner.process_starts if hides_console(words,numbers) and not detaches(words,numbers)}
        self.assertEqual({"run_program","launch_program"},names)
        self.assertEqual(len(scanner.process_starts),len(names))
    def test_the_scanner_catches_a_visible_console_a_detached_launcher_and_a_pythonw_helper(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root,"Cores"))
            with open(os.path.join(root,"Cores","sample.py"),"w",encoding="utf-8") as handle:
                handle.write("import subprocess,sys\ndef visible():subprocess.Popen(['codex'])\ndef detached():\n    flags=0x00000008\n    subprocess.Popen(['python'],creationflags=flags)\ndef hidden():subprocess.run(['git'],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))\ndef helper():return [sys.executable,'-I','x.py']\ndef linux():\n    if _IS_WINDOWS:return None\n    subprocess.Popen(['xdg-open'])\n")
            problems=[problem for problem in scan(root) if not problem.startswith("stale")]
        self.assertEqual(3,len(problems),problems)
        self.assertIn("without CREATE_NO_WINDOW",problems[0])
        self.assertIn("DETACHED_PROCESS",problems[1])
        self.assertIn("console_python",problems[2])
@unittest.skipUnless(os.name=="nt","Windows process flags")
class HiddenWindowTests(unittest.TestCase):
    def setUp(self):
        CapturedPopen.calls=[]
    def fake_pythonw(self,folder):
        for name in ("python.exe","pythonw.exe"):open(os.path.join(folder,name),"w").close()
        return os.path.join(folder,"pythonw.exe")
    def test_the_job_runner_gets_a_hidden_console_not_a_detached_one(self):
        with mock.patch.object(terminal,"_IS_WINDOWS",True),mock.patch.object(terminal.subprocess,"Popen",CapturedPopen):
            terminal.spawn_runner(os.path.join(ROOT,"no_such_dir","x.log"),os.path.join(ROOT,"no_such_dir","x.json"),["cmd.exe","/c","echo hi"])
        flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertFalse(flags&DETACHED_PROCESS,"a detached venv launcher gives the real python a visible console that Windows Terminal grabs")
        self.assertTrue(flags&CREATE_NO_WINDOW)
    def test_the_update_helper_gets_a_hidden_console_not_a_detached_one(self):
        with mock.patch.object(update_service.subprocess,"Popen",CapturedPopen):
            update_service._spawn_apply_helper(os.path.join(ROOT,"Cores","Update","apply_update.py"),os.path.join(ROOT,"no_such_plan.json"))
        flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertFalse(flags&DETACHED_PROCESS)
        self.assertTrue(flags&CREATE_NO_WINDOW)
    def test_the_database_server_and_its_tools_get_hidden_consoles(self):
        from Cores import pg_runtime
        def captured_run(argv,**keywords):
            CapturedPopen.calls.append((argv,keywords))
            return subprocess.CompletedProcess(argv,0,"","")
        with mock.patch.object(pg_runtime.subprocess,"Popen",CapturedPopen),mock.patch.object(pg_runtime.subprocess,"run",captured_run):
            pg_runtime.launch_program(["postgres.exe","-D","cluster"],None)
            pg_runtime.run_program(["pg_ctl.exe","stop","-D","cluster"])
        server_flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertTrue(server_flags&CREATE_NO_WINDOW)
        self.assertTrue(server_flags&CREATE_NEW_PROCESS_GROUP)
        self.assertFalse(server_flags&DETACHED_PROCESS)
        self.assertEqual(CREATE_NO_WINDOW,CapturedPopen.calls[1][1]["creationflags"])
    def test_hidden_process_flags(self):
        self.assertEqual(CREATE_NO_WINDOW,hidden_process.hidden_process_flags())
        self.assertEqual(CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP,hidden_process.hidden_process_flags(new_group=True))
        self.assertEqual({"creationflags":CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP},ext_agents._popen_flags(True))
        self.assertEqual({"creationflags":CREATE_NO_WINDOW},ext_agents._popen_flags(new_group=False))
    def test_python_helpers_that_start_console_programs_use_the_console_interpreter(self):
        with tempfile.TemporaryDirectory() as folder:
            pythonw=self.fake_pythonw(folder)
            python=os.path.join(folder,"python.exe")
            with mock.patch.object(sys,"executable",pythonw):
                self.assertEqual(python,ext_agents.claude_runner_argv()[0],"the Claude CLI started by a pythonw runner opens a visible console")
                self.assertEqual(python,flow_scripts.script_argv("python",os.path.join(folder,"script.py"))[0])
                self.assertEqual(python,hidden_process.console_python())
            self.assertEqual(python,hidden_process.console_python(python))
    def test_the_launcher_detaches_only_pythonw(self):
        import RunNote
        with tempfile.TemporaryDirectory() as folder,mock.patch.object(RunNote.subprocess,"Popen",CapturedPopen),mock.patch.object(RunNote,"_LAST_APP_PROC",None):
            app_path=os.path.join(folder,"LOYA_Note.py")
            RunNote._spawn_app(os.path.join(folder,"python.exe"),os.path.join(folder,"no_such_pythonw.exe"),app_path,None,None,None)
            pythonw=self.fake_pythonw(folder)
            RunNote._spawn_app(os.path.join(folder,"python.exe"),pythonw,app_path,None,None,None)
        console_flags=CapturedPopen.calls[0][1]["creationflags"]
        self.assertFalse(console_flags&DETACHED_PROCESS)
        self.assertTrue(console_flags&CREATE_NO_WINDOW)
        self.assertEqual(pythonw,CapturedPopen.calls[1][0][0])
        self.assertTrue(CapturedPopen.calls[1][1]["creationflags"]&DETACHED_PROCESS)
if __name__=="__main__":
    unittest.main()
