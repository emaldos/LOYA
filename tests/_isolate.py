import atexit,os,sys,tempfile,shutil,subprocess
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
    common_db.logs_dir=lambda:_session_folder("Logs")
    health_check.logs_dir=lambda:_session_folder("Logs")
    from Cores.Update import update_helpers
    update_folder=_session_folder("Update")
    for name in ("CurrentVersion.info","CurentVersion.info"):shutil.copyfile(update_helpers.update_dir().joinpath(name),os.path.join(update_folder,name))
    for name,target in (("version_info_path",Path(update_folder,"CurrentVersion.info")),("legacy_version_info_path",Path(update_folder,"CurentVersion.info")),("update_state_path",Path(update_folder,"state.json")),("update_log_path",Path(_session_folder("Logs"),"Update_log.log"))):
        setattr(update_helpers,name,_outside_the_app(getattr(update_helpers,name),target))
    os.environ["HISTFILE"]=os.path.join(SESSION_DIR,"shell_history")
isolate_process()
class IsolatedData:
    def __init__(self):
        self.dir=None
        self._original=None
    def start(self):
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
        if self.dir:shutil.rmtree(self.dir,ignore_errors=True)
        self.dir=None
        self._original=None
