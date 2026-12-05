import atexit,importlib.util,os,sys,tempfile,shutil,subprocess
from pathlib import Path
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:sys.path.insert(0,ROOT)
def hide_child_windows():
    if os.name!="nt" or getattr(subprocess.Popen.__init__,"_loya_hidden",False):return
    original=subprocess.Popen.__init__
    def hidden_init(self,*arguments,**keywords):
        flags=keywords.get("creationflags") or 0
        if not flags&(subprocess.CREATE_NEW_CONSOLE|subprocess.DETACHED_PROCESS):keywords["creationflags"]=flags|subprocess.CREATE_NO_WINDOW
        original(self,*arguments,**keywords)
    hidden_init._loya_hidden=True
    subprocess.Popen.__init__=hidden_init
hide_child_windows()
from Cores import common_db
REAL_DATA_DIR=os.path.realpath(os.path.join(ROOT,"Data"))
SESSION_DIR=tempfile.mkdtemp(prefix="loya_test_session_")
atexit.register(shutil.rmtree,SESSION_DIR,True)
POWERSHELL_HISTORY=os.path.join(SESSION_DIR,"powershell_history.txt")
POWERSHELL_HISTORY_REPORT=os.path.join(SESSION_DIR,"powershell_history_report.txt")
POWERSHELL_SETUP="try{Import-Module PSReadLine;Set-PSReadLineOption -HistorySaveStyle SaveNothing -HistorySavePath '"+POWERSHELL_HISTORY.replace("'","''")+"';$LoyaOption=Get-PSReadLineOption;[IO.File]::WriteAllText('"+POWERSHELL_HISTORY_REPORT.replace("'","''")+"',[string]$LoyaOption.HistorySaveStyle+'|'+$LoyaOption.HistorySavePath)}catch{Remove-Module PSReadLine -ErrorAction SilentlyContinue}"
_POWERSHELL_ONE_SHOT=("-c","-f","-e","-enc","-ec","-noni","-noninteractive","/c","/f")
def without_history(command):
    if not isinstance(command,(list,tuple)) or not command:return command
    name=os.path.basename(str(command[0])).lower()
    if name not in ("powershell","powershell.exe","pwsh","pwsh.exe"):return command
    for part in command[1:]:
        option=str(part).lower()
        if option in _POWERSHELL_ONE_SHOT or option.startswith(("-com","-fi","-enco")):return command
    return list(command)+["-NoExit","-Command",POWERSHELL_SETUP]
def keep_powershell_history_out():
    if not getattr(subprocess.Popen.__init__,"_loya_no_history",False):
        original=subprocess.Popen.__init__
        def quiet_init(self,args,*arguments,**keywords):original(self,without_history(args),*arguments,**keywords)
        quiet_init._loya_hidden=getattr(original,"_loya_hidden",False)
        quiet_init._loya_no_history=True
        subprocess.Popen.__init__=quiet_init
    if os.name!="nt":return
    from Cores.Services import conpty
    if getattr(conpty.ConptySession._start,"_loya_no_history",False):return
    start=conpty.ConptySession._start
    def quiet_start(self,cmd,*arguments,**keywords):return start(self,without_history(cmd),*arguments,**keywords)
    quiet_start._loya_no_history=True
    conpty.ConptySession._start=quiet_start
keep_powershell_history_out()
def _session_folder(*parts):
    folder=os.path.join(SESSION_DIR,*parts)
    os.makedirs(folder,exist_ok=True)
    return folder
from Cores.Update import health_check as _app_health_check
REAL_BACKUPS_DIR=common_db.backups_dir
REAL_HEALTH_DATA_DIR=_app_health_check.data_dir
def _outside_the_app(real,target):
    def redirected():
        path=real()
        return target if os.path.normcase(os.path.realpath(path)).startswith(os.path.normcase(os.path.realpath(ROOT))+os.sep) else path
    return redirected
def isolate_process():
    from Cores.Update import health_check
    from Cores.Theme import tokens
    common_db.data_dir=lambda:_session_folder("Data")
    common_db.backups_dir=lambda:_session_folder("Backups")
    health_check.data_dir=lambda:common_db.data_dir()
    health_check.settings_path=lambda:os.path.join(common_db.data_dir(),"settings.json")
    tokens.SETTINGS_PATH=os.path.join(_session_folder("Data"),"settings.json")
    theme_folder=_session_folder("Theme")
    for attribute in ("CSS_PATH","JSON_PATH","BOOT_JS_PATH"):
        source=getattr(tokens,attribute)
        target=os.path.join(theme_folder,os.path.basename(source))
        if os.path.exists(source) and not os.path.exists(target):shutil.copyfile(source,target)
        setattr(tokens,attribute,target)
    common_db.logs_dir=lambda:_session_folder("Logs")
    health_check.logs_dir=lambda:_session_folder("Logs")
    from Cores.Update import update_helpers
    update_folder=_session_folder("Update")
    for name in ("CurrentVersion.info","CurentVersion.info"):shutil.copyfile(update_helpers.update_dir().joinpath(name),os.path.join(update_folder,name))
    for name,target in (("version_info_path",Path(update_folder,"CurrentVersion.info")),("legacy_version_info_path",Path(update_folder,"CurentVersion.info")),("update_state_path",Path(update_folder,"state.json")),("update_log_path",Path(_session_folder("Logs"),"Update_log.log"))):
        setattr(update_helpers,name,_outside_the_app(getattr(update_helpers,name),target))
    from Cores.Update import backup_restore
    real_logs_dir=backup_restore._logs_dir
    def logs_outside_the_app(root_dir=None):
        root=backup_restore._root_dir(root_dir)
        return Path(_session_folder("Logs")) if os.path.normcase(os.path.realpath(root))==os.path.normcase(os.path.realpath(ROOT)) else real_logs_dir(root_dir)
    backup_restore._logs_dir=logs_outside_the_app
    class LauncherLogs:
        def find_spec(self,name,path=None,target=None):
            if name!="LOYA_NG":return None
            sys.meta_path.remove(self)
            try:found=importlib.util.find_spec(name)
            finally:sys.meta_path.insert(0,self)
            if found is None or found.loader is None:return found
            run=found.loader.exec_module
            def exec_module(module):
                run(module)
                real=module._abs
                module._abs=lambda *parts:_session_folder(*parts) if parts[:1]==("Logs",) else real(*parts)
            found.loader.exec_module=exec_module
            return found
    sys.meta_path.insert(0,LauncherLogs())
    os.environ["HISTFILE"]=os.path.join(SESSION_DIR,"shell_history")
isolate_process()
def forget_unsaved_from_other_data():
    engine=sys.modules.get("Cores.Services.flow_engine")
    if engine is not None:
        with engine._runs_lock:
            del engine._unsaved[:]
            del engine._unsaved_logs[:]
    history=sys.modules.get("Cores.Services.ai_futures.history")
    if history is not None:
        with history._unsaved_lock:del history._unsaved[:]
class IsolatedData:
    def __init__(self):
        self.dir=None
        self._original=None
    def start(self):
        forget_unsaved_from_other_data()
        self.dir=tempfile.mkdtemp(prefix="loya_test_")
        self._original=common_db.data_dir
        common_db.data_dir=lambda:self.dir
        # The storage rebuild reads encryption state from settings.json on every DB open: never let a test see the real one.
        from Cores.Update import health_check as _hc
        self._settings_path=_hc.settings_path
        _hc.settings_path=lambda:os.path.join(self.dir,"settings.json")
        from Cores.Theme import tokens as _tokens
        self._tokens_settings=_tokens.SETTINGS_PATH
        _tokens.SETTINGS_PATH=os.path.join(self.dir,"settings.json")
        self._session_key=common_db.session_key();common_db.set_session_key(None)
        # Backups (pre-encryption .loyabak, data backups) stay in the scratch area, never the app's real Backups/.
        self._backups_dir=common_db.backups_dir
        common_db.backups_dir=lambda:(os.makedirs(os.path.join(self.dir,"Backups"),exist_ok=True),os.path.join(self.dir,"Backups"))[1]
        # A developer checkout may hold the real 20 MB offline CVE index seed (Assets/cve, git-ignored). Tests must not install it:
        # it would change what CVE lookups return and unpack 96 MB per test. Tests that want a seed set cve_index.seed_dir themselves.
        try:
            from Cores.Services import cve_index
            self._seed_dir=cve_index.seed_dir
            cve_index.seed_dir=lambda:os.path.join(self.dir,"no_cve_seed")
            cve_index._state["checked"]=None
        except Exception:self._seed_dir=None
        return self.dir
    def stop(self):
        if self._original is not None:common_db.data_dir=self._original
        if getattr(self,"_settings_path",None) is not None:
            from Cores.Update import health_check as _hc
            _hc.settings_path=self._settings_path;self._settings_path=None
            from Cores.Theme import tokens as _tokens
            _tokens.SETTINGS_PATH=self._tokens_settings
            common_db.set_session_key(self._session_key)
            common_db.backups_dir=self._backups_dir
        if getattr(self,"_seed_dir",None) is not None:
            from Cores.Services import cve_index
            cve_index.seed_dir=self._seed_dir;cve_index._state["checked"]=None
            self._seed_dir=None
        forget_unsaved_from_other_data()
        if self.dir:shutil.rmtree(self.dir,ignore_errors=True)
        self.dir=None
        self._original=None
