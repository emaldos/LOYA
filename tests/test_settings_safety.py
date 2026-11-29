import ast,builtins,glob,json,os,shutil,threading,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db,crypto_store,db_driver,doc_store,recycle_bin,settings_lock,storage_migration
from Cores.Bridge import api
from Cores.Bridge.reports_io_api import ReportsIOAPI
from Cores.Services import ai_element_review,ai_service,archive_service,cve_service,dashboard_service,evidence_service,ext_agents_service,flow_service,notes_service,quick_space_service,reports_service,search_service,settings_service,targets_service,terminal_service,work_export,work_import,wsl_kali_service
from Cores.Services import security_service as sec
from Cores.Theme import tokens
from Cores.Update import health_check,recovery,update_service
REFUSED=getattr(settings_lock,"SettingsUnreadable",LookupError)
FIXTURE=os.path.join(ROOT,"tests","fixtures","settings_2_0_0.json")
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
PIN="482193"
LOCKED={"security":{"app_lock_enabled":True,"enc_enabled":False,"failed_attempts":2},"theme_note":"kept"}
DAMAGED={"empty":b"","cut off":b'{"security":{"app_lock_enabled":true},"theme',"zeros":b"\x00"*512,"a list":b'[{"security":1}]',"a text":b'"settings"',"null":b"null","not utf-8":b'{"a":"\xff\xfe"}',"deep":b"["*200000}
class Case(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.path=os.path.join(self.dir,"settings.json")
        self.forget()
        self.waits=[]
        self.patches=[mock.patch.object(settings_lock.time,"sleep",self.waits.append),mock.patch.object(tokens,"BOOT_JS_PATH",os.path.join(self.dir,"boot.js")),mock.patch.object(update_service,"_settings_path",lambda:self.path),mock.patch.object(sec,"_KDF",FAST_KDF)]
        for patch in self.patches:patch.start()
        sec.clear_session_pin();common_db.set_locked(False)
    def tearDown(self):
        for patch in self.patches:patch.stop()
        sec.clear_session_pin();common_db.set_locked(False)
        self.forget()
        self.iso.stop()
    def forget(self):
        for module in (notes_service,targets_service):module._SETTINGS_CACHE=None;module._SETTINGS_MTIME=None
        common_db._SEC_CACHE.update({"sig":None,"sec":{}})
        for name in ("_GOOD","_BAD"):getattr(settings_lock,name,{}).clear()
        ai_element_review._cleaned.clear()
    def put(self,content):
        with open(self.path,"wb") as handle:handle.write(content if isinstance(content,bytes) else json.dumps(content).encode("utf-8"))
    def raw(self):
        with open(self.path,"rb") as handle:return handle.read()
    def data(self):return json.loads(self.raw().decode("utf-8"))
    def denied(self,times=10**9):
        real=builtins.open;state={"left":times,"reads":0}
        def guarded(file,mode="r",*arguments,**keywords):
            if isinstance(file,(str,os.PathLike)) and os.path.normcase(str(file))==os.path.normcase(self.path) and "r" in mode:
                state["reads"]+=1
                if state["left"]>0:
                    state["left"]-=1
                    raise PermissionError(13,"The process cannot access the file",self.path)
            return real(file,mode,*arguments,**keywords)
        return mock.patch("builtins.open",guarded),state
    def leftovers(self):return [name for name in os.listdir(self.dir) if name.endswith(".tmp")]
    def make_key(self):crypto_store.create_keyfile(PIN,common_db.key_path(),kdf=FAST_KDF)[0].wipe()
class SafeFileTests(Case):
    def refuses(self,work):
        try:work()
        except REFUSED as error:
            self.assertIn("settings.json",str(error));self.assertIn("Nothing was changed",str(error))
            return
        self.fail("the settings were not refused")
    def test_a_missing_file_still_starts_empty(self):
        self.assertEqual({"a":1},settings_lock.read_json(self.path,{"a":1}))
        self.assertTrue(settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)))
        self.assertEqual({"k":1},self.data())
        os.remove(self.path)
        self.assertEqual({},settings_lock.read_json(self.path,{}))
        self.assertTrue(settings_lock.write_json(self.path,{"k":2}))
        self.assertEqual({"k":2},self.data())
    def test_a_damaged_file_refuses_and_stays_byte_for_byte(self):
        for name,content in DAMAGED.items():
            with self.subTest(name):
                self.forget();self.put(content)
                for work in (lambda:settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)),lambda:settings_lock.write_json(self.path,{"k":1})):
                    try:work()
                    except REFUSED:pass
                    self.assertEqual(content,self.raw())
                    self.refuses(work)
                self.refuses(lambda:settings_lock.load_settings(self.path))
                self.assertEqual([],self.leftovers())
                self.assertEqual({"d":1},settings_lock.read_json(self.path,{"d":1}))
    def test_access_denied_refuses_and_stays_byte_for_byte(self):
        self.put(LOCKED);before=self.raw()
        patch,state=self.denied()
        with patch:
            for work in (lambda:settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)),lambda:settings_lock.write_json(self.path,{"k":1})):
                try:work()
                except REFUSED:pass
                self.refuses(work)
        self.assertEqual(before,self.raw())
    def test_a_lock_that_goes_away_is_waited_for(self):
        self.put(LOCKED)
        patch,state=self.denied(3)
        with patch:self.assertTrue(settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)))
        self.assertEqual({**LOCKED,"k":1},self.data())
    def test_the_wait_is_bounded(self):
        self.put(LOCKED)
        patch,state=self.denied()
        with patch:self.refuses(lambda:settings_lock.update_json(self.path,lambda d:None))
        self.assertEqual(settings_lock.READ_ATTEMPTS,state["reads"])
        self.assertLess(sum(self.waits),1.0)
    def test_a_half_written_file_is_read_again(self):
        self.put(b'{"k":')
        def finish(seconds):
            self.waits.append(seconds);self.put({"k":1})
        with mock.patch.object(settings_lock.time,"sleep",finish):self.assertTrue(settings_lock.update_json(self.path,lambda d:d.__setitem__("more",2)))
        self.assertEqual({"k":1,"more":2},self.data())
    def test_a_file_that_is_missing_for_a_moment_is_not_replaced(self):
        self.put(LOCKED);settings_lock.read_json(self.path,{})
        content=self.raw();os.remove(self.path)
        with mock.patch.object(settings_lock.time,"sleep",lambda seconds:self.put(content)):settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1))
        self.assertEqual({**LOCKED,"k":1},self.data())
    @unittest.skipUnless(os.name=="nt","a share lock exists only on Windows")
    def test_a_real_windows_lock_refuses(self):
        import ctypes
        from ctypes import wintypes
        self.put(LOCKED);before=self.raw()
        create=ctypes.windll.kernel32.CreateFileW;create.restype=wintypes.HANDLE;create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
        handle=create(self.path,0x80000000,0,None,3,0,None)
        self.assertNotEqual(wintypes.HANDLE(-1).value,handle)
        try:self.refuses(lambda:settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)))
        finally:
            close=ctypes.windll.kernel32.CloseHandle;close.argtypes=[wintypes.HANDLE];close(handle)
        self.assertEqual(before,self.raw())
        self.assertTrue(settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)))
    def test_a_folder_in_its_place_is_refused(self):
        os.mkdir(self.path)
        self.refuses(lambda:settings_lock.update_json(self.path,lambda d:None))
        self.assertTrue(os.path.isdir(self.path))
    def test_a_display_read_keeps_the_last_good_value(self):
        self.put(LOCKED)
        self.assertEqual(LOCKED,settings_lock.read_json(self.path,{}))
        for name,content in DAMAGED.items():
            with self.subTest(name):
                self.put(content)
                self.assertEqual(LOCKED,settings_lock.read_json(self.path,{}))
        self.put({"new":1})
        self.assertEqual({"new":1},settings_lock.read_json(self.path,{}))
    def test_the_last_good_value_is_a_copy(self):
        self.put(LOCKED)
        settings_lock.read_json(self.path,{})["theme_note"]="changed in memory"
        self.put(b"")
        settings_lock.read_json(self.path,{})["theme_note"]="changed in memory"
        self.assertEqual(LOCKED,settings_lock.read_json(self.path,{}))
    def test_a_write_is_the_last_good_value_at_once(self):
        settings_lock.write_json(self.path,{"k":1})
        self.put(b"broken")
        self.assertEqual({"k":1},settings_lock.read_json(self.path,{}))
    def test_a_slow_read_never_hides_a_newer_write_as_the_last_good_value(self):
        self.put({"lock":"off"})
        parse=settings_lock._parse;state={"armed":True}
        def slow(path,raw):
            value=parse(path,raw)
            if state["armed"]:
                state["armed"]=False
                settings_lock.write_json(self.path,{"lock":"on"})
            return value
        with mock.patch.object(settings_lock,"_parse",slow):settings_lock.read_json(self.path,{})
        self.put(b"broken")
        self.assertEqual({"lock":"on"},settings_lock.read_json(self.path,{}))
    def test_display_reads_do_not_wait_again_and_again(self):
        self.put(b"broken")
        settings_lock.read_json(self.path,{})
        del self.waits[:]
        with mock.patch.object(settings_lock.time,"monotonic",return_value=settings_lock._BAD[settings_lock._name(self.path)]+1):
            for _ in range(50):settings_lock.read_json(self.path,{})
        self.assertEqual([],self.waits)
    def test_a_failed_write_leaves_the_old_file_and_no_temporary_file(self):
        self.put(LOCKED);before=self.raw()
        with mock.patch.object(settings_lock.os,"replace",side_effect=OSError("disk")):self.assertFalse(settings_lock.write_json(self.path,{"k":1}))
        self.assertFalse(settings_lock.write_json(self.path,{"k":object()}))
        self.assertEqual(before,self.raw());self.assertEqual([],self.leftovers())
    def test_settings_are_never_written_as_anything_but_an_object(self):
        self.put(LOCKED);before=self.raw()
        for value in (None,[],"x",5):self.assertFalse(settings_lock.write_json(self.path,value))
        self.assertEqual(before,self.raw())
    def test_the_bytes_reach_the_disk_before_the_rename(self):
        order=[];replace,fsync=os.replace,os.fsync
        with mock.patch.object(settings_lock.os,"replace",lambda *a:(order.append("replace"),replace(*a))),mock.patch.object(settings_lock.os,"fsync",lambda *a:(order.append("fsync"),fsync(*a))):settings_lock.write_json(self.path,{"k":1})
        self.assertEqual(["fsync","replace"],order)
    def test_a_byte_order_mark_is_accepted(self):
        self.put(b"\xef\xbb\xbf"+json.dumps(LOCKED).encode())
        self.assertTrue(settings_lock.update_json(self.path,lambda d:d.__setitem__("k",1)))
        self.assertEqual({**LOCKED,"k":1},self.data())
    def test_changes_from_many_threads_are_all_kept(self):
        self.put(LOCKED)
        threads=[threading.Thread(target=settings_lock.update_json,args=(self.path,lambda d,i=i:d.__setitem__(f"k{i}",i))) for i in range(24)]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual({**LOCKED,**{f"k{i}":i for i in range(24)}},self.data())
    def test_another_store_that_is_damaged_starts_again_as_before(self):
        path=os.path.join(self.dir,"terminal_sessions.json")
        for work in (lambda:settings_lock.update_json(path,lambda d:d.__setitem__("k",1)),lambda:settings_lock.write_json(path,{"k":1})):
            with open(path,"wb") as handle:handle.write(b'{"saved":[')
            self.assertTrue(work())
            with open(path,"rb") as handle:self.assertEqual({"k":1},json.load(handle))
    def test_a_strict_read_of_another_store_never_takes_damage_for_missing(self):
        path=os.path.join(self.dir,"terminal_sessions.json")
        self.assertIsNone(settings_lock.load_json(path))
        with open(path,"wb") as handle:handle.write(b'{"saved":[')
        with self.assertRaises(REFUSED):settings_lock.load_json(path)
    def test_another_store_that_may_not_be_read_is_refused(self):
        self.path=os.path.join(self.dir,"QuicSpace.json")
        self.put({"text":"kept"})
        patch,state=self.denied()
        with patch,self.assertRaises(REFUSED):quick_space_service._write_json(self.path,{"text":""})
        self.assertEqual({"text":"kept"},self.data())
    def test_a_damaged_row_of_the_document_store_is_not_replaced(self):
        path=os.path.join(self.dir,"terminal_sessions.json")
        written=[]
        with mock.patch.object(common_db,"encryption_configured",return_value=True),mock.patch.object(doc_store,"available",return_value=True),mock.patch.object(doc_store,"get_raw",return_value=('{"saved":[',1.0)),mock.patch.object(doc_store,"put_raw",lambda *a,**k:written.append(a)):
            try:settings_lock.update_json(path,lambda d:d.__setitem__("k",1))
            except REFUSED:pass
        self.assertEqual([],written)
    def test_a_locked_document_store_fails_without_a_plain_file(self):
        path=os.path.join(self.dir,"terminal_sessions.json")
        with mock.patch.object(common_db,"encryption_configured",return_value=True),mock.patch.object(doc_store,"get_raw",side_effect=common_db.DatabaseLocked("locked")),mock.patch.object(doc_store,"put_raw",side_effect=common_db.DatabaseLocked("locked")):
            self.assertFalse(settings_lock.update_json(path,lambda d:d.__setitem__("k",1)))
            self.assertEqual({},settings_lock.read_json(path,{}))
        self.assertFalse(os.path.exists(path))
class Window:
    uid="w";x=1;y=2;width=500;height=400;on_top=False
    def resize(self,*_):pass
def mini():
    window=api.MiniWindowAPI();window._window=Window();window._geo=(1,2,500,400);window._size=(500,400);window._collapsed=False
    return window
WRITERS={
    "api.write_settings":lambda:api.write_settings({"k":1}),
    "api.page_size":lambda:api.CommandsAPI().set_page_size(50),
    "api.fill_live":lambda:api.CommandsAPI().set_fill_live(True),
    "tokens.set_mode":lambda:tokens.set_mode("light"),
    "tokens.set_accent":lambda:tokens.set_accent("#111111","#222222"),
    "tokens.set_style":lambda:tokens.set_style("classic"),
    "tokens.set_zoom":lambda:tokens.set_zoom(120),
    "recycle.retention":lambda:recycle_bin.set_retention_days(9),
    "reports_io.prefs":lambda:ReportsIOAPI().export_prefs_set({}),
    "ai.enabled":lambda:ai_service.set_enabled(True),
    "ai.width":lambda:ai_service.set_panel_width(400),
    "ai.layout":lambda:ai_service.set_panel_layout({"mode":"right"}),
    "ai.provider":lambda:ai_service.set_provider("ollama",{"enabled":True}),
    "ai.default":lambda:ai_service.set_default_provider(None),
    "ai.permissions":lambda:ai_service.set_permission_levels({"notes_read":"deny"}),
    "ai.approval":lambda:ai_service.set_terminal_approval_mode("allow"),
    "flow.policy":lambda:flow_service.policy_set({"script_isolation":"sandboxed"}),
    "flow.prefs":lambda:flow_service.prefs_set({}),
    "archive.settings":lambda:archive_service.set_settings(True,30),
    "cve.page":lambda:cve_service.set_news_page_size(50),
    "cve.settings":lambda:cve_service.set_settings({"notify_kev":False}),
    "cve.private":lambda:cve_service._save_private(key_hint="x"),
    "reports.defaults":lambda:reports_service.defaults_set({"redact_evidence":False}),
    "kali.state":lambda:wsl_kali_service._save_state(lambda state:None),
    "update.settings":lambda:update_service.save_update_settings({"auto_enabled":True}),
    "search.favorites":lambda:search_service.save_favorites({"Commands:1"},True),
    "search.favorite":lambda:search_service.set_favorite("Commands:1",True),
    "mini.settings":lambda:quick_space_service._save_mini_settings({"w":400}),
    "dashboard.save":lambda:dashboard_service.save_layout([]),
    "dashboard.save_as":lambda:dashboard_service.save_layout_as("x"),
    "dashboard.delete":lambda:dashboard_service.delete_layout("x"),
    "dashboard.restore":lambda:dashboard_service.restore_default(),
    "agents.config":lambda:ext_agents_service._save_cfg(list(ext_agents_service.PROVIDERS)[0],lambda cfg:None),
    "agents.redaction":lambda:ext_agents_service.set_redaction(True),
    "notes.ref":lambda:notes_service._set_note_ref_color_setting("#123456"),
    "notes.text":lambda:notes_service._set_note_text_color_setting("#123456"),
    "notes.highlight":lambda:notes_service._set_note_highlight_color_setting("#123456"),
    "notes.pref":lambda:notes_service.set_editor_pref("note_text_color","#123456"),
    "notes.sidebar":lambda:notes_service.set_sidebar_pref("view","tags"),
    "settings.backup":lambda:settings_service._save_backup_settings({"auto_enabled":True}),
    "settings.notify":lambda:settings_service.set_notification_settings(True),
    "settings.onboarding":lambda:settings_service.set_onboarding_complete(True),
    "settings.focus":lambda:settings_service.set_focus_mode_enabled(True),
    "settings.notice":lambda:settings_service._set_backup_notice("text"),
    "targets.dots":lambda:targets_service._set_allow_dots_colons(True),
    "terminal.profile":lambda:terminal_service.save_profile({"name":"x"}),
    "terminal.delete":lambda:terminal_service.delete_profile("x"),
    "terminal.shell":lambda:terminal_service.set_default_shell(terminal_service.DEFAULT_SHELL_AUTO),
    "terminal.run":lambda:terminal_service.set_run_behaviour({"suggest_enabled":False}),
    "terminal.layout":lambda:terminal_service.set_panel_layout({"mode":"left"}),
    "terminal.enabled":lambda:terminal_service.set_enabled(True),
    "terminal.shortcuts":lambda:terminal_service.set_shortcuts({}),
    "security.save":lambda:sec.save_security_settings({"app_lock_enabled":False}),
    "security.autolock":lambda:sec.set_auto_lock_minutes(5),
    "security.expiry":lambda:sec.set_audit_expiry(True,10,"days"),
    "import.settings":lambda:work_import._apply_settings(mock.Mock(settings={"appearance":{"mode":"light"}}),mock.Mock()),
    "import.quick_run":lambda:work_import._import_quick_run(mock.Mock(quick_run={"favorites":[],"favorites_only":True}),mock.Mock(),"replace"),
}
QUIET={
    "api.geometry":lambda:api.save_window_geometry(Window(),False,None,(1,2,300,300)),
    "mini.geometry":lambda:mini().save_geometry(),
    "mini.collapsed":lambda:mini().set_collapsed(True),
    "mini.on_top":lambda:mini().set_on_top(True),
    "ai.adopt":lambda:ai_service._adopt_plain_api_key("key"),
    "elements.old_list":lambda:ai_element_review._forget_old_key(),
    "settings.clear_notice":lambda:settings_service.clear_backup_notice(),
    "update.sync":lambda:update_service.sync_update_settings_from_state({"last_checked":"2026-01-01T00:00:00Z"}),
    "reports.library":lambda:reports_service.library_list(),
}
class EveryWriterTests(Case):
    def setUp(self):
        super().setUp()
        with common_db.connection() as con:common_db.ensure_schema(con)
        for patch in (mock.patch.object(api,"_IS_LINUX",True),mock.patch.object(ai_service,"_api_key_vault",return_value=mock.Mock())):
            patch.start();self.patches.append(patch)
    def run_all(self,name,around):
        for label,work in {**WRITERS,**QUIET}.items():
            with self.subTest(name+" "+label):
                before=self.raw();error=None
                with around():
                    try:work()
                    except Exception as failure:error=failure
                self.assertEqual(before,self.raw(),label+" changed the file")
                self.assertEqual([],self.leftovers())
                if label in QUIET:self.assertIsNone(error,f"{label} must not fail: {error!r}")
                else:
                    self.assertIsInstance(error,REFUSED,f"{label} did not refuse: {error!r}")
                    self.assertIn("settings.json",str(error))
    def test_no_writer_replaces_a_damaged_file(self):
        for name in ("cut off","empty","a list"):
            self.forget();self.put(DAMAGED[name])
            self.run_all(name,lambda:mock.patch.object(settings_lock,"_unused",1,create=True))
    def test_no_writer_replaces_a_damaged_file_after_a_good_read(self):
        self.put(LOCKED);settings_lock.read_json(self.path,{})
        self.put(DAMAGED["cut off"])
        self.run_all("after a good read",lambda:mock.patch.object(settings_lock,"_unused",1,create=True))
    def test_no_writer_replaces_a_file_it_may_not_read(self):
        self.put(LOCKED)
        self.run_all("denied",lambda:self.denied()[0])
    def test_the_dialog_folder_is_not_saved_into_a_damaged_file(self):
        self.put(DAMAGED["cut off"])
        api._remember_dialog_dir(self.dir)
        self.assertEqual(DAMAGED["cut off"],self.raw())
    def test_a_writer_keeps_the_keys_of_every_other_writer(self):
        self.put({**LOCKED,"extensions":{"own":1}})
        with mock.patch.object(wsl_kali_service,"get_state",return_value={}):
            for label,work in {**WRITERS,**QUIET}.items():
                if label in ("api.write_settings","security.save"):continue
                with self.subTest(label):
                    work()
                    stored=self.data()
                    self.assertEqual("kept",stored["theme_note"])
                    self.assertEqual(1,stored["extensions"]["own"])
                    self.assertTrue(stored["security"]["app_lock_enabled"])
                    self.assertEqual(2,stored["security"]["failed_attempts"])
    def test_a_failed_write_is_reported(self):
        self.put(LOCKED);before=self.raw()
        quiet={"api.write_settings","tokens.set_mode","tokens.set_accent","settings.notify","settings.onboarding","settings.focus","notes.pref","notes.sidebar","security.autolock","terminal.enabled"}
        with mock.patch.object(settings_lock.os,"replace",side_effect=OSError("disk")):
            for label,work in WRITERS.items():
                if label in quiet:continue
                with self.subTest(label):
                    try:result=work()
                    except Exception:result=None
                    self.assertFalse(result)
        self.assertEqual(before,self.raw())
class CachedReadTests(Case):
    CACHES=((notes_service,"note_text_color","#111111","#222222",lambda value:{"note_text_color":value},lambda:notes_service._read_settings().get("note_text_color"),lambda value:notes_service._set_note_text_color_setting(value)),(targets_service,"targets",True,False,lambda value:{"targets":{"allow_dots_colons":value}},lambda:targets_service._allow_dots_colons(),lambda value:targets_service._set_allow_dots_colons(value)))
    def test_a_read_that_failed_is_not_kept_for_the_file(self):
        for module,_key,old,new,made,read,_write in self.CACHES:
            with self.subTest(module.__name__):
                self.forget();self.put(made(old));settings_lock.read_json(self.path,{})
                module._SETTINGS_CACHE=None
                self.put(made(new))
                patch,state=self.denied()
                with patch:self.assertEqual(old,read())
                self.assertEqual(new,read())
    def test_a_write_is_seen_even_when_the_time_of_the_file_stays_the_same(self):
        for module,_key,old,new,made,read,write in self.CACHES:
            with self.subTest(module.__name__),mock.patch.object(module.os.path,"getmtime",return_value=1.0):
                self.forget();self.put(made(old))
                self.assertEqual(old,read())
                write(new)
                self.assertEqual(new,read())
class OneWayInTests(unittest.TestCase):
    OPENERS={"Cores/settings_lock.py"}
    def sources(self):
        for path in glob.glob(os.path.join(ROOT,"Cores","**","*.py"),recursive=True):
            with open(path,encoding="utf-8") as handle:text=handle.read()
            yield os.path.relpath(path,ROOT).replace(os.sep,"/"),ast.parse(text)
    def test_no_other_module_opens_settings_json(self):
        bad=[]
        for path,tree in self.sources():
            for node in ast.walk(tree):
                if not isinstance(node,ast.Call) or not node.args or path in self.OPENERS:continue
                name=node.func.id if isinstance(node.func,ast.Name) else getattr(node.func,"attr","")
                if name not in ("open","replace","_replace","write_text","write_bytes"):continue
                if any(word in ast.unparse(node) for word in ("settings_path","SETTINGS_PATH","settings.json")):bad.append(f"{path}:{node.lineno}")
        self.assertEqual([],bad)
    def test_no_function_builds_a_change_on_a_display_read(self):
        writes={"_write_settings","write_settings","save_settings","write_json","_write_json"};reads={"_read_settings","read_settings","known_settings","_known_settings","known_json","read_json","_read_json"}
        bad=[]
        for path,tree in self.sources():
            if path=="Cores/settings_lock.py":continue
            for function in ast.walk(tree):
                if not isinstance(function,ast.FunctionDef) or function.name in reads|writes:continue
                calls=[(node.func.id if isinstance(node.func,ast.Name) else getattr(node.func,"attr",""),ast.unparse(node).lower()) for node in ast.walk(function) if isinstance(node,ast.Call)]
                touches=lambda name,text:"settings" in name or "settings" in text
                if any(name in writes and touches(name,text) for name,text in calls) and any(name in reads and touches(name,text) for name,text in calls):bad.append(f"{path}:{function.lineno} {function.name}")
        self.assertEqual([],bad)
class FailClosedTests(Case):
    def test_a_key_file_means_locked_while_the_settings_cannot_be_read(self):
        self.make_key()
        self.put(DAMAGED["cut off"])
        self.assertTrue(sec.get_security_settings()["app_lock_enabled"])
        self.assertTrue(sec.needs_unlock())
        self.assertTrue(sec.sync_lock_state())
    def test_without_a_key_file_nothing_is_locked(self):
        self.put(DAMAGED["cut off"])
        self.assertFalse(sec.needs_unlock())
        self.assertFalse(common_db.encryption_configured())
    def test_the_last_good_lock_state_is_kept(self):
        self.make_key()
        self.put({"security":{"app_lock_enabled":True}})
        self.assertTrue(sec.needs_unlock())
        self.put(b"{}x")
        self.assertTrue(sec.needs_unlock())
        self.put({"security":{"app_lock_enabled":False}})
        self.assertFalse(sec.needs_unlock())
    def test_a_read_that_failed_is_not_remembered_as_the_state_of_the_new_file(self):
        self.put({"security":{}})
        self.assertFalse(common_db.encryption_configured())
        self.put({"security":{"enc_enabled":True,"enc_version":2}})
        patch,state=self.denied()
        with patch:self.assertFalse(common_db.encryption_configured())
        self.assertTrue(common_db.encryption_configured())
    def test_a_lock_reported_off_before_the_damage_stays_off(self):
        self.make_key()
        self.put({"security":{"app_lock_enabled":False}})
        self.assertFalse(sec.needs_unlock())
        self.put(DAMAGED["cut off"])
        self.assertFalse(sec.needs_unlock())
    def test_unlock_refuses_and_gives_no_free_attempts(self):
        self.make_key()
        self.put(DAMAGED["cut off"]);common_db.set_locked(True)
        tried=[]
        with mock.patch.object(sec,"_check_pin",lambda *a:(tried.append(a),(None,None))[1]):
            ok,message=sec.unlock("000000")
            self.assertFalse(ok);self.assertIn("settings.json",message)
        self.assertEqual([],tried)
        self.assertTrue(common_db.is_locked())
        self.assertEqual(DAMAGED["cut off"],self.raw())
    def test_no_security_change_is_made(self):
        self.make_key()
        self.put(DAMAGED["cut off"])
        with open(common_db.key_path(),"rb") as handle:key=handle.read()
        for work in (lambda:sec.set_pin("777777",PIN),lambda:sec.set_app_lock(False,PIN),lambda:sec.set_app_lock(True),lambda:sec.set_encryption(True,PIN),lambda:sec.set_encryption(False,PIN),sec.reset_pin):
            ok,message=work()
            self.assertFalse(ok);self.assertIn("settings.json",message)
            with open(common_db.key_path(),"rb") as handle:self.assertEqual(key,handle.read())
            self.assertEqual(DAMAGED["cut off"],self.raw())
    def test_a_clock_jump_does_not_break_the_lock_screen(self):
        with mock.patch.object(sec,"save_security_settings",side_effect=REFUSED("x")):self.assertEqual(sec.LOCKOUT_MAX_SECONDS,sec.lockout_remaining(0,{"lockout_until":10**9}))
    def test_ai_permissions_scripts_and_reviews_are_the_strict_ones(self):
        self.put(DAMAGED["cut off"])
        self.assertEqual({"deny"},set(ai_service.get_permission_levels().values()))
        self.assertEqual("sandboxed",flow_service._global_isolation())
        self.assertTrue(ext_agents_service.redaction_enabled())
        self.assertTrue(evidence_service.redact_enabled())
    def test_the_review_list_is_kept_and_asks_while_it_cannot_be_read(self):
        with common_db.connection() as con:common_db.ensure_schema(con)
        ai_element_review.remember([("c:1","ls {a}")])
        row={"src":"CommandsNotes","id":1,"command":"ls {a}"};other={"src":"CommandsNotes","id":2,"command":"ls {b}"}
        self.assertTrue(ai_element_review.needs_review(row));self.assertFalse(ai_element_review.needs_review(other))
        settings=self.path;self.path=os.path.join(self.dir,ai_element_review.DOC);before=self.raw()
        patch,state=self.denied()
        with patch:
            self.assertTrue(ai_element_review.needs_review(other))
            with self.assertRaises(ValueError):ai_element_review.remember([("c:2","ls {b}")])
            ai_element_review.approved(["c:1"],"ls {a}")
        self.assertEqual(before,self.raw())
        for broken in (DAMAGED["cut off"],DAMAGED["empty"],DAMAGED["a list"]):
            self.put(broken)
            self.assertTrue(ai_element_review.needs_review(other))
            with self.assertRaises(ValueError):ai_element_review.remember([("c:2","ls {b}")])
            self.assertEqual(broken,self.raw())
        self.path=settings
    def test_the_review_list_works_while_the_settings_are_damaged(self):
        self.put(DAMAGED["cut off"])
        ai_element_review.remember([("c:1","ls {a}")])
        self.assertTrue(ai_element_review.needs_review({"src":"CommandsNotes","id":1,"command":"ls {a}"}))
        self.assertEqual(DAMAGED["cut off"],self.raw())
    def test_the_old_review_list_goes_once_the_settings_can_be_read(self):
        self.put({**LOCKED,"ai_changed_marks":["x"]})
        patch,state=self.denied()
        with patch:ai_element_review._forget_old_key()
        self.assertIn("ai_changed_marks",self.data())
        ai_element_review._forget_old_key()
        self.assertEqual(LOCKED,self.data())
    def test_an_asset_of_the_report_defaults_is_not_purged(self):
        self.put(LOCKED)
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.execute("INSERT INTO ReportAssets(uid,name,mime,data,created_at) VALUES(?,?,?,?,?)",("a"*32,"logo.png","image/png",b"x","2020-01-01T00:00:00+00:00"))
        def kept():
            with common_db.connection() as con:return con.execute("SELECT COUNT(*) FROM ReportAssets").fetchone()[0]
        for around in (lambda:self.denied()[0],):
            with around():self.assertEqual(0,reports_service.purge_orphan_assets(grace_seconds=0))
            self.assertEqual(1,kept())
        self.assertEqual(1,reports_service.purge_orphan_assets(grace_seconds=0))
        self.assertEqual(0,kept())
    def test_a_deleted_library_entry_does_not_come_back(self):
        self.put(LOCKED)
        entries=len(reports_service.library_list())
        self.assertEqual(1,self.data()["reports"]["library_seed"])
        with common_db.connection() as con:con.execute("DELETE FROM FindingLibrary WHERE id=(SELECT MIN(id) FROM FindingLibrary)")
        self.forget();self.put(DAMAGED["cut off"])
        self.assertEqual(entries-1,len(reports_service.library_list()))
    def test_an_export_without_readable_settings_is_refused(self):
        self.put(DAMAGED["cut off"])
        with self.assertRaises(REFUSED):work_export._read_settings()
    def test_a_storage_migration_stops(self):
        self.put(DAMAGED["cut off"])
        with self.assertRaises(storage_migration.MigrationError):storage_migration._update_security({"enc_enabled":True})
        self.assertEqual(DAMAGED["cut off"],self.raw())
@unittest.skipUnless(db_driver.has_sqlcipher() and sec._HAS_CRYPTO,"sqlcipher3/cryptography not installed")
class EncryptedTests(Case):
    def setUp(self):
        super().setUp()
        self.put({"theme_note":"kept"})
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.execute("INSERT INTO Notes(note_name,content) VALUES('n','secret-body')")
        ok,message=sec.set_encryption(True,new_pin=PIN);self.assertTrue(ok,message)
        self.good=self.raw()
        self.quick=os.path.join(self.dir,"QuicSpace.json")
    def break_it(self,forget):
        if forget:self.forget()
        self.put(DAMAGED["cut off"])
    def test_nothing_is_written_in_plain_text_while_the_settings_are_damaged(self):
        for forget in (False,True):
            with self.subTest(forget=forget):
                self.put(self.good);settings_lock.read_json(self.path,{})
                self.break_it(forget)
                self.assertTrue(common_db.encryption_configured())
                self.assertTrue(doc_store.write_json(self.quick,{"text":"secret"}))
                self.assertFalse(os.path.exists(self.quick))
                self.assertEqual({"text":"secret"},quick_space_service._read_json(self.quick,{}))
                sec.lock_now("idle")
                self.assertTrue(sec.needs_unlock())
                self.assertFalse(doc_store.write_json(self.quick,{"text":"secret"}))
                self.assertFalse(os.path.exists(self.quick))
                self.assertFalse(sec.unlock(PIN)[0])
                self.put(self.good)
                ok,message=sec.unlock(PIN);self.assertTrue(ok,message)
    def test_a_locked_app_changes_settings_and_keeps_the_encryption_state(self):
        sec.lock_now("idle")
        self.assertTrue(tokens.set_mode("light"))
        self.assertTrue(sec.needs_unlock())
        self.assertFalse(quick_space_service._write_json(self.quick,{"text":"secret"}))
        self.assertFalse(os.path.exists(self.quick))
        ok,message=sec.unlock(PIN);self.assertTrue(ok,message)
        self.assertTrue(self.data()["security"]["enc_enabled"])
        self.assertEqual("kept",self.data()["theme_note"])
    def test_wrong_pins_are_counted_and_the_right_one_opens(self):
        sec.lock_now("idle")
        self.assertFalse(sec.unlock("111111")[0])
        self.assertEqual(1,self.data()["security"]["failed_attempts"])
        self.assertTrue(sec.unlock(PIN)[0])
        self.assertEqual(0,self.data()["security"]["failed_attempts"])
    def test_the_data_key_is_wiped_when_unlock_stops_on_the_settings(self):
        sec.lock_now("idle");sec.unlock("111111")
        made=[];check=sec._check_pin
        def watch(*arguments):
            kind,key=check(*arguments);made.append(key);return kind,key
        with mock.patch.object(sec,"_check_pin",watch),mock.patch.object(sec,"save_security_settings",side_effect=REFUSED("settings.json is damaged")):ok,message=sec.unlock(PIN)
        self.assertFalse(ok);self.assertIn("settings.json",message)
        self.assertTrue(common_db.is_locked());self.assertIsNone(common_db.session_key())
        with self.assertRaises(crypto_store.CryptoStoreError):made[0].sqlcipher_key()
    def test_the_start_check_makes_no_plain_target_files(self):
        sec.lock_now("idle");self.forget();self.put(DAMAGED["cut off"])
        with mock.patch.object(health_check,"data_dir",lambda:self.dir):report=health_check.run_health_check()
        self.assertTrue(report.fatal)
        self.assertFalse(os.path.exists(os.path.join(self.dir,"Targets.json")))
        self.assertFalse(os.path.exists(os.path.join(self.dir,"target_values.json")))
        self.assertEqual("encrypted",db_driver.file_kind(common_db.db_path()))
class StartTests(Case):
    def check(self):
        with mock.patch.object(health_check,"data_dir",lambda:self.dir),mock.patch.object(health_check,"_check_database"):return health_check.run_health_check()
    def copies(self):return sorted(glob.glob(self.path+".broken-*"))
    def test_damaged_settings_stay_have_a_copy_and_open_the_recovery(self):
        for protected in (False,True):
            if protected:self.make_key()
            for name,content in DAMAGED.items():
                with self.subTest(name,protected=protected):
                    for copy in self.copies():os.remove(copy)
                    self.forget();self.put(content)
                    report=self.check()
                    self.assertTrue(report.fatal)
                    self.assertEqual(content,self.raw())
                    self.assertEqual(1,len(self.copies()))
                    with open(self.copies()[0],"rb") as handle:self.assertEqual(content,handle.read())
                    self.assertIn(os.path.basename(self.copies()[0]),report.fatal_text())
                    self.assertTrue(recovery.needs_recovery({"report":report,"state":{}}))
    def test_the_copy_is_not_made_again_for_the_same_content(self):
        self.put(DAMAGED["cut off"])
        for number in range(3):
            with mock.patch.object(settings_lock.time,"strftime",return_value=f"2026010{number}-000000"):self.check()
        self.assertEqual(1,len(self.copies()))
        self.put(b'{"other":')
        with mock.patch.object(settings_lock.time,"strftime",return_value="20260109-000000"):self.check()
        self.assertEqual(2,len(self.copies()))
    def test_settings_that_may_not_be_read_stop_the_start_unchanged(self):
        self.put(LOCKED);before=self.raw()
        patch,state=self.denied()
        with patch:report=self.check()
        self.assertTrue(report.fatal);self.assertIn("cannot be read",report.fatal_text())
        self.assertEqual(before,self.raw())
    def test_a_lock_that_goes_away_does_not_stop_the_start(self):
        self.put(LOCKED);before=self.raw()
        patch,state=self.denied(3)
        with patch:report=self.check()
        self.assertFalse(report.fatal);self.assertEqual(before,self.raw());self.assertEqual([],self.copies())
    def test_missing_settings_start_with_the_defaults(self):
        report=self.check()
        self.assertFalse(report.fatal)
        self.assertEqual(health_check.default_settings(),self.data())
        self.assertIn("Created Data/settings.json",report.repairs)
    def test_a_full_start_after_the_file_is_restored(self):
        self.make_key();self.put(LOCKED);good=self.raw()
        self.put(DAMAGED["empty"]);self.forget()
        self.assertTrue(self.check().fatal)
        self.put(good)
        self.assertFalse(self.check().fatal)
        self.assertTrue(sec.needs_unlock())
        self.assertEqual(good,self.raw())
class UpgradeTests(Case):
    def setUp(self):
        super().setUp()
        shutil.copyfile(FIXTURE,self.path)
        self.before=self.raw();self.old=self.data()
    def test_reading_everything_leaves_a_2_0_0_file_unchanged(self):
        with mock.patch.object(health_check,"data_dir",lambda:self.dir):report=health_check.run_health_check()
        self.assertFalse(report.fatal,report.fatal_text())
        self.assertEqual("royal",tokens.current_mode())
        self.assertEqual(("#6366f1","#8b5cf6"),tokens.current_accent())
        self.assertEqual(110,tokens.current_zoom())
        self.assertEqual({"auto_enabled":True,"interval_hours":12,"keep":7,"offsite_dir":""},settings_service._get_backup_settings())
        self.assertTrue(settings_service.get_onboarding_state()["first_run_complete"])
        self.assertEqual("#ff8800",notes_service.editor_prefs()["note_text_color"])
        self.assertEqual("tags",notes_service.sidebar_prefs()["view"])
        self.assertEqual("bottom",terminal_service.get_settings()["panel_mode"])
        self.assertEqual(["Ünïcode"],[profile["name"] for profile in terminal_service.list_profiles()])
        self.assertFalse(ai_service.get_settings()["enabled"])
        self.assertEqual("deny",ai_service.get_permission_levels()["notes_read"])
        self.assertEqual(["Mine"],dashboard_service.list_layouts())
        self.assertEqual((["Commands:3"],True),search_service.load_favorites())
        self.assertEqual(600,quick_space_service._get_mini_settings()["w"])
        self.assertFalse(reports_service.defaults_get()["redact_evidence"])
        self.assertFalse(ext_agents_service.redaction_enabled())
        self.assertEqual(90,archive_service.get_settings()["suggest_days"])
        self.assertTrue(targets_service._allow_dots_colons())
        self.assertEqual(15,sec.get_security_settings()["auto_lock_minutes"])
        self.assertFalse(sec.needs_unlock())
        self.assertEqual(self.before,self.raw())
    def test_a_change_keeps_every_other_value_of_a_2_0_0_file(self):
        tokens.set_mode("light")
        settings_service.set_focus_mode_enabled(True)
        expected=json.loads(json.dumps(self.old))
        expected["appearance"]["mode"]="light";expected["appearance"]["theme"]="light";expected["focus_mode"]={"enabled":True}
        self.assertEqual(expected,self.data())
        self.assertEqual(list(self.old),list(self.data())[:len(self.old)])
        self.assertIn("\\\"hi\\\"".encode(),self.raw());self.assertIn("Ünïcode".encode("utf-8"),self.raw())
if __name__=="__main__":unittest.main()
