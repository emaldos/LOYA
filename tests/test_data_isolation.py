import os,re,shutil,subprocess,tempfile,time,unittest
from unittest import mock
from _isolate import IsolatedData,REAL_DATA_DIR,ROOT,SESSION_DIR,POWERSHELL_HISTORY,POWERSHELL_HISTORY_REPORT,POWERSHELL_SETUP,without_history
from Cores import common_db
from Cores.Bridge import api
from Cores import target_profiles
from Cores.Services import ai_sessions_service,notes_service,quick_space_service,search_service,security_service,targets_service,terminal_service
from Cores.Theme import tokens
from Cores.Update import backup_restore,health_check,update_helpers
ALLOWED={"Cores/common_db.py","Cores/Theme/tokens.py","Cores/Update/apply_update.py","Cores/launcher.py","Cores/app_main.py"}
HARD_CODED=re.compile(r"_(?:abs|root)\(\s*[\"']Data[\"']")
class DataIsolationTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData()
        self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_every_data_path_stays_in_the_isolated_folder(self):
        paths={
            "api settings":api._settings_path(),
            "ai sessions":ai_sessions_service._sessions_dir(),
            "notes meta":notes_service._notes_meta_path(),
            "notes templates":notes_service._templates_path(),
            "notes settings":notes_service._settings_path(),
            "note images":notes_service._note_images_dir(),
            "quick space settings":quick_space_service._settings_path(),
            "quick space":quick_space_service._quick_space_path(),
            "search settings":search_service._settings_path(),
            "palette recent":search_service._palette_recent_path(),
            "appearance settings":tokens.SETTINGS_PATH,
        }
        root=os.path.realpath(self.dir)
        outside={name:path for name,path in paths.items() if os.path.commonpath([root,os.path.realpath(path)])!=root}
        self.assertEqual({},outside)
    def test_starring_a_command_writes_the_isolated_settings(self):
        search=api.SearchAPI()
        self.assertTrue(search.set_favorites(["CommandsNotes:41"],False))
        with open(os.path.join(self.dir,"settings.json"),encoding="utf-8") as handle:self.assertIn("CommandsNotes:41",handle.read())
    def test_after_a_test_every_path_is_in_the_session_folder_and_never_the_real_one(self):
        self.iso.stop()
        paths=[common_db.data_dir(),common_db.backups_dir(),common_db.db_path(),api._settings_path(),security_service._settings_path(),security_service._audit_path(),tokens.SETTINGS_PATH,notes_service._notes_meta_path(),target_profiles._profiles_index_path(),targets_service._data_dir()]
        session=os.path.realpath(SESSION_DIR)
        self.assertEqual([],[path for path in paths if os.path.commonpath([session,os.path.realpath(path)])!=session])
        self.iso.start()
class LogAndUpdateTests(unittest.TestCase):
    def test_logs_and_update_files_are_in_the_session_folder(self):
        session=os.path.realpath(SESSION_DIR)
        paths=[common_db.logs_dir(),health_check.logs_dir(),health_check.update_state_path(),health_check.version_info_path() if hasattr(health_check,"version_info_path") else update_helpers.version_info_path(),update_helpers.version_info_path(),update_helpers.legacy_version_info_path(),update_helpers.update_state_path(),update_helpers.update_log_path()]
        self.assertEqual([],[str(path) for path in paths if os.path.commonpath([session,os.path.realpath(path)])!=session])
    def test_the_backup_logs_of_the_checkout_are_in_the_session_folder_and_other_installs_keep_theirs(self):
        self.assertEqual(os.path.realpath(SESSION_DIR),os.path.dirname(os.path.realpath(backup_restore._logs_dir())))
        self.assertEqual(os.path.realpath(SESSION_DIR),os.path.dirname(os.path.realpath(backup_restore._logs_dir(ROOT))))
        other=tempfile.mkdtemp(prefix="loya_install_")
        self.addCleanup(shutil.rmtree,other,ignore_errors=True)
        self.assertEqual(os.path.realpath(os.path.join(other,"Logs")),os.path.realpath(backup_restore._logs_dir(other)))
    def test_the_launcher_module_logs_in_the_session_folder(self):
        from Cores import app_main
        self.assertEqual(os.path.realpath(SESSION_DIR),os.path.dirname(os.path.realpath(app_main._abs("Logs"))))
        self.assertEqual(os.path.realpath(os.path.join(ROOT,"Assets")),os.path.realpath(app_main._abs("Assets")))
    def test_no_service_names_the_logs_folder_itself(self):
        found=[]
        for name in os.listdir(os.path.join(ROOT,"Cores","Services")):
            if not name.endswith(".py"):continue
            with open(os.path.join(ROOT,"Cores","Services",name),encoding="utf-8") as handle:
                if re.search(r"_(?:abs|root)\(\s*[\"']Logs[\"']",handle.read()):found.append(name)
        self.assertEqual([],found)
class ShellHistoryTests(unittest.TestCase):
    def test_shells_started_by_tests_keep_their_history_in_the_session_folder(self):
        self.assertEqual(os.path.realpath(SESSION_DIR),os.path.dirname(os.path.realpath(os.environ["HISTFILE"])))
    @unittest.skipUnless(shutil.which("bash") and os.name!="nt","bash on a POSIX machine")
    def test_an_interactive_bash_writes_its_history_there(self):
        home=tempfile.mkdtemp(prefix="loya_home_")
        self.addCleanup(shutil.rmtree,home,ignore_errors=True)
        environment=dict(os.environ,HOME=home)
        subprocess.run(["bash","--norc","-i"],input="echo loya_history_check\nexit\n",text=True,env=environment,capture_output=True,timeout=120)
        self.assertEqual([],[name for name in os.listdir(home) if "history" in name])
        with open(os.environ["HISTFILE"],encoding="utf-8") as handle:self.assertIn("loya_history_check",handle.read())
class EveryTestFileIsIsolatedTests(unittest.TestCase):
    def imports(self,text,module):
        return any(re.match(r"\s*(?:from|import)\s+"+re.escape(module)+r"(?:[\s.,]|$)",line) for line in text.splitlines())
    def unprotected(self,sources):
        isolated={"_isolate"}
        while True:
            more={name for name,text in sources.items() if any(self.imports(text,helper) for helper in isolated)}-isolated
            if not more:break
            isolated|=more
        return sorted(name for name,text in sources.items() if name.startswith("test_") and name not in isolated and (self.imports(text,"Cores") or self.imports(text,"LOYA_Note")))
    def test_every_test_file_that_uses_the_app_loads_the_isolation(self):
        sources={}
        for name in os.listdir(os.path.join(ROOT,"tests")):
            if not name.endswith(".py"):continue
            with open(os.path.join(ROOT,"tests",name),encoding="utf-8") as handle:sources[name[:-3]]=handle.read()
        self.assertGreater(len(sources),100)
        self.assertEqual([],self.unprotected(sources))
    def test_the_check_itself_finds_an_unprotected_file(self):
        sources={"_isolate":"","_helper":"from _isolate import IsolatedData","test_direct":"import _isolate\nfrom Cores import common_db","test_helped":"from _helper import x\nfrom Cores.Services import notes_service","test_bare":"import os\nfrom Cores import common_db","test_lookalike":"import _isolated\nfrom Cores import common_db","test_other":"import os"}
        self.assertEqual(["test_bare","test_lookalike"],self.unprotected(sources))
class NoHardCodedDataFolderTests(unittest.TestCase):
    def test_services_ask_common_db_for_the_data_folder(self):
        found=[]
        for folder,_directories,files in os.walk(os.path.join(ROOT,"Cores")):
            for name in files:
                if not name.endswith(".py"):continue
                path=os.path.join(folder,name)
                relative=os.path.relpath(path,ROOT).replace(os.sep,"/")
                if relative in ALLOWED:continue
                with open(path,encoding="utf-8") as handle:
                    for number,line in enumerate(handle,1):
                        if HARD_CODED.search(line):found.append(relative+":"+str(number))
        self.assertEqual([],found)
@unittest.skipUnless(os.name=="nt","Windows")
class PowershellHistoryTests(unittest.TestCase):
    def real_history(self):
        path=os.path.join(os.environ["APPDATA"],"Microsoft","Windows","PowerShell","PSReadLine","ConsoleHost_history.txt")
        return (os.path.getsize(path),os.path.getmtime(path)) if os.path.isfile(path) else None
    def test_every_interactive_powershell_is_started_without_a_history(self):
        for command in (["powershell.exe","-NoLogo"],["pwsh.exe","-NoLogo"],["C:\\x\\PowerShell.EXE"],["/usr/bin/pwsh"]):self.assertEqual(command+["-NoExit","-Command",POWERSHELL_SETUP],without_history(command))
        for command in (["powershell.exe","-NoProfile","-Command","1"],["pwsh","-c","1"],["powershell.exe","-File","x.ps1"],["powershell.exe","-EncodedCommand","x"],["powershell","-NonInteractive","-Command","1"],["cmd.exe"],["wsl.exe","-d","x"],"powershell.exe",[]):self.assertEqual(command,without_history(command))
    def test_the_product_starts_powershell_as_before(self):
        self.assertEqual(["powershell.exe","-NoLogo"],terminal_service._shell_command("powershell"))
        self.assertEqual(["pwsh.exe","-NoLogo"],terminal_service._shell_command("pwsh"))
    def started(self,shell,conpty):
        iso=IsolatedData();iso.start()
        self.addCleanup(iso.stop)
        if os.path.exists(POWERSHELL_HISTORY_REPORT):os.remove(POWERSHELL_HISTORY_REPORT)
        settings=terminal_service.get_settings
        with mock.patch.object(terminal_service,"get_settings",lambda:dict(settings(),use_conpty=conpty)),mock.patch.object(terminal_service,"list_wsl_distros",return_value=[]):session=terminal_service.create_session(shell,None,120,30,cwd=iso.dir)
        self.addCleanup(terminal_service.end_session,session)
        self.text=""
        self.wait(session,lambda text:re.search(r"PS [^\r\n]*> ?\Z",text))
        return session
    def wait(self,session,condition):
        for _ in range(6000):
            self.text+=terminal_service.read_output(session)
            if condition(re.sub(r"\x1b(?:\][^\x07]*\x07|\[[0-9;?]*[A-Za-z])","",self.text)):return
            time.sleep(0.02)
        self.fail(self.text[-400:])
    def answer(self,session,path):
        for _ in range(6000):
            self.text+=terminal_service.read_output(session)
            try:
                with open(path,encoding="utf-8-sig") as handle:written=handle.read()
            except OSError:written=""
            if written.endswith("|end"):return written
            time.sleep(0.02)
        self.fail("no answer: "+self.text[-400:])
    def test_a_started_conpty_powershell_saves_nothing(self):
        for shell in ("powershell","pwsh"):
            if not shutil.which(shell+".exe"):continue
            with self.subTest(shell=shell):
                before=self.real_history()
                session=self.started(shell,True)
                self.assertEqual("conpty",terminal_service.session_backend_of(session))
                with open(POWERSHELL_HISTORY_REPORT,encoding="utf-8") as handle:self.assertEqual("SaveNothing|"+POWERSHELL_HISTORY,handle.read())
                answer=os.path.join(SESSION_DIR,"powershell_answer_"+shell+".txt")
                terminal_service.write_input(session,"[IO.File]::WriteAllText('"+answer+"',(Get-PSReadLineOption).HistorySaveStyle.ToString()+'|'+(Get-PSReadLineOption).HistorySavePath+'|end')\r")
                self.assertEqual("SaveNothing|"+POWERSHELL_HISTORY+"|end",self.answer(session,answer))
                terminal_service.write_input(session,"exit\r")
                for _ in range(500):
                    if not terminal_service.session_alive(session):break
                    time.sleep(0.02)
                self.assertFalse(os.path.exists(POWERSHELL_HISTORY))
                self.assertEqual(before,self.real_history())
    def test_a_started_pipe_powershell_saves_nothing(self):
        before=self.real_history()
        session=self.started("powershell",False)
        self.assertEqual("pipe",terminal_service.session_backend_of(session))
        with open(POWERSHELL_HISTORY_REPORT,encoding="utf-8") as handle:self.assertEqual("SaveNothing|"+POWERSHELL_HISTORY,handle.read())
        terminal_service.write_input(session,"'line='+1\r\n")
        self.wait(session,lambda text:"line=1" in text)
        self.assertFalse(os.path.exists(POWERSHELL_HISTORY))
        self.assertEqual(before,self.real_history())
if __name__=="__main__":unittest.main()
