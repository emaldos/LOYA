import ctypes,json,os,queue,threading,unittest
from unittest import mock
from _isolate import IsolatedData
from PIL import Image
from Cores import common_db,global_hotkey
from Cores.Bridge import api as bridge_api
from Cores.Bridge import quick_capture_api as capture_api
from Cores.Services import evidence_service,notes_service,security_service
from Cores.Services import quick_capture_service as capture
from Cores.Services.projects import store as project_store
def spec(text="Ctrl+Alt+L"):return global_hotkey.parse_hotkey(text)
class Presses:
    def __init__(self):
        self.count=0
        self.seen=threading.Event()
    def __call__(self):
        self.count+=1
        self.seen.set()
class FakeUser32:
    def __init__(self,register_result=1):
        self.register_result=register_result
        self.messages=queue.Queue()
        self.registered=[];self.unregistered=[];self.posted=[]
    def RegisterHotKey(self,window,identifier,modifiers,key_code):
        self.registered.append((identifier,modifiers,key_code))
        return self.register_result
    def UnregisterHotKey(self,window,identifier):
        self.unregistered.append(identifier)
        return 1
    def GetMessageW(self,reference,window,low,high):
        message,parameter=self.messages.get(timeout=5)
        reference._obj.message=message
        reference._obj.wParam=parameter
        return 0 if message==global_hotkey.WINDOWS_QUIT_MESSAGE else 1
    def PostThreadMessageW(self,thread_id,message,first,second):
        self.posted.append((thread_id,message))
        self.messages.put((message,0))
        return 1
class FakeKernel32:
    def GetCurrentThreadId(self):return 4242
class FakeXlib:
    def __init__(self,display=77,key_code=46,grab_error=0):
        self.display=display;self.key_code=key_code;self.grab_error=grab_error
        self.grabs=[];self.ungrabs=[];self.events=queue.Queue();self.handlers=[];self.closed=[];self.symbols=[]
    def XOpenDisplay(self,name):return self.display
    def XDefaultRootWindow(self,display):return 5
    def XKeysymToKeycode(self,display,symbol):
        self.symbols.append(symbol)
        return self.key_code
    def XSetErrorHandler(self,handler):
        self.handlers.append(handler)
        return None
    def XGrabKey(self,display,key_code,modifiers,root,owner,pointer_mode,keyboard_mode):
        self.grabs.append((key_code,modifiers,root))
        if self.grab_error and len(self.grabs)==1:
            event=global_hotkey.XErrorEvent()
            event.error_code=self.grab_error
            global_hotkey.X_ERROR_HANDLER(self.handlers[-1].value)(display,ctypes.addressof(event))
    def XUngrabKey(self,display,key_code,modifiers,root):self.ungrabs.append((key_code,modifiers,root))
    def XSync(self,display,discard):return 0
    def XConnectionNumber(self,display):return 9
    def XPending(self,display):return self.events.qsize()
    def XNextEvent(self,display,buffer):ctypes.c_int.from_buffer(buffer).value=self.events.get()
    def XCloseDisplay(self,display):self.closed.append(display)
class FakeBackend:
    made=[]
    def __init__(self,hotkey_spec,on_press,error=None):
        self.spec=hotkey_spec;self.on_press=on_press;self.error=error;self.started=False;self.stopped=False
        FakeBackend.made.append(self)
    def start(self):
        if self.error:raise self.error
        self.started=True
    def stop(self):self.stopped=True
class FakeEvent:
    def __init__(self):self.handlers=[]
    def __iadd__(self,handler):
        self.handlers.append(handler)
        return self
class FakeEvents:
    def __init__(self):self.shown=FakeEvent();self.closed=FakeEvent();self.closing=FakeEvent()
class FakeWindow:
    def __init__(self,uid="w"):
        self.uid=uid;self.events=FakeEvents();self.calls=[];self.scripts=[]
    def show(self):self.calls.append("show")
    def hide(self):self.calls.append("hide")
    def destroy(self):self.calls.append("destroy")
    def resize(self,width,height):self.calls.append(("resize",width,height))
    def move(self,left,top):self.calls.append(("move",left,top))
    def run_js(self,script):self.scripts.append(script)
class ParseTests(unittest.TestCase):
    def test_normalizes_order_case_and_aliases(self):
        self.assertEqual("Ctrl+Alt+L",global_hotkey.normalize_hotkey(" alt + CONTROL + l "))
        self.assertEqual("Ctrl+Shift+Win+F5",global_hotkey.normalize_hotkey("super+shift+ctrl+f5"))
        self.assertEqual("Alt+PageUp",global_hotkey.normalize_hotkey("alt+pgup"))
        self.assertEqual("Ctrl+Alt+L",global_hotkey.DEFAULT_HOTKEY)
    def test_rejects_what_cannot_be_a_global_hotkey(self):
        for text in ("","L","Shift+L","Ctrl+","Ctrl+Alt","Ctrl+A+B","Ctrl+Ctrl+A","Ctrl+Escape","Ctrl+F13","Alt+F4","Win+L","Ctrl+Alt+F2","Ctrl+é"):
            with self.assertRaises(global_hotkey.HotkeyError,msg=text):global_hotkey.parse_hotkey(text)
    def test_windows_codes(self):
        self.assertEqual((0x0003,ord("L")),global_hotkey.windows_codes(spec()))
        self.assertEqual((0x000C,0x74),global_hotkey.windows_codes(spec("Win+Shift+F5")))
        self.assertEqual((0x0002,0x20),global_hotkey.windows_codes(spec("Ctrl+Space")))
    def test_x11_codes(self):
        self.assertEqual((0x0C,ord("l")),global_hotkey.x11_codes(spec()))
        self.assertEqual((0x41,0xFFC2),global_hotkey.x11_codes(spec("Win+Shift+F5")))
        self.assertEqual((0x08,0xFF63),global_hotkey.x11_codes(spec("Alt+Insert")))
class PlatformTests(unittest.TestCase):
    def test_desktop_kind(self):
        self.assertEqual("windows",global_hotkey.desktop_kind("win32",{}))
        self.assertEqual("macos",global_hotkey.desktop_kind("darwin",{}))
        self.assertEqual("x11",global_hotkey.desktop_kind("linux",{"DISPLAY":":0","XDG_SESSION_TYPE":"x11"}))
        self.assertEqual("wayland",global_hotkey.desktop_kind("linux",{"DISPLAY":":0","XDG_SESSION_TYPE":"wayland"}))
        self.assertEqual("wayland",global_hotkey.desktop_kind("linux",{"DISPLAY":":0","WAYLAND_DISPLAY":"wayland-0"}))
        self.assertEqual("headless",global_hotkey.desktop_kind("linux",{}))
        self.assertEqual("other",global_hotkey.desktop_kind("freebsd14",{}))
    def test_availability_reasons(self):
        self.assertTrue(global_hotkey.availability("win32",{})["available"])
        self.assertTrue(global_hotkey.availability("linux",{"DISPLAY":":0"},lambda:object())["available"])
        missing=global_hotkey.availability("linux",{"DISPLAY":":0"},lambda:None)
        self.assertFalse(missing["available"]);self.assertIn("libX11",missing["reason"])
        wayland=global_hotkey.availability("linux",{"WAYLAND_DISPLAY":"wayland-0"})
        self.assertFalse(wayland["available"]);self.assertIn("Not available on this desktop",wayland["reason"])
        self.assertIn("macOS",global_hotkey.availability("darwin",{})["reason"])
    def test_default_backend_dispatch(self):
        self.assertIsInstance(global_hotkey.default_backend(spec(),lambda:None,"win32",{}),global_hotkey.WindowsHotkey)
        with mock.patch.object(global_hotkey,"load_xlib",lambda:object()):
            self.assertIsInstance(global_hotkey.default_backend(spec(),lambda:None,"linux",{"DISPLAY":":0"}),global_hotkey.X11Hotkey)
        for platform,environ in (("darwin",{}),("linux",{"WAYLAND_DISPLAY":"w"}),("linux",{})):
            with self.assertRaises(global_hotkey.HotkeyUnavailable):global_hotkey.default_backend(spec(),lambda:None,platform,environ)
class WindowsBackendTests(unittest.TestCase):
    def test_registers_delivers_presses_and_unregisters(self):
        user32=FakeUser32();presses=Presses()
        backend=global_hotkey.WindowsHotkey(spec(),presses,user32,FakeKernel32())
        self.assertTrue(backend.start())
        self.assertEqual([(global_hotkey.WINDOWS_HOTKEY_ID,0x0003|global_hotkey.WINDOWS_NO_REPEAT,ord("L"))],user32.registered)
        user32.messages.put((0x0113,1))
        user32.messages.put((global_hotkey.WINDOWS_HOTKEY_MESSAGE,global_hotkey.WINDOWS_HOTKEY_ID))
        self.assertTrue(presses.seen.wait(5))
        self.assertTrue(backend.stop())
        self.assertEqual(1,presses.count)
        self.assertEqual([(4242,global_hotkey.WINDOWS_QUIT_MESSAGE)],user32.posted)
        self.assertEqual([global_hotkey.WINDOWS_HOTKEY_ID],user32.unregistered)
    def test_taken_hotkey_is_reported(self):
        user32=FakeUser32(register_result=0)
        backend=global_hotkey.WindowsHotkey(spec(),lambda:None,user32,FakeKernel32(),lambda:global_hotkey.WINDOWS_HOTKEY_TAKEN)
        with self.assertRaises(global_hotkey.HotkeyTaken) as raised:backend.start()
        self.assertIn("already used by another program",str(raised.exception))
        self.assertEqual([],user32.unregistered)
        self.assertFalse(backend.alive())
    def test_other_failure_names_the_error_code(self):
        backend=global_hotkey.WindowsHotkey(spec(),lambda:None,FakeUser32(register_result=0),FakeKernel32(),lambda:5)
        with self.assertRaises(global_hotkey.HotkeyError) as raised:backend.start()
        self.assertNotIsInstance(raised.exception,global_hotkey.HotkeyTaken)
        self.assertIn("error 5",str(raised.exception))
    def test_the_windows_backend_builds_where_ctypes_has_no_last_error(self):
        saved=getattr(global_hotkey.ctypes,"get_last_error",None)
        if saved is not None:delattr(global_hotkey.ctypes,"get_last_error")
        try:
            self.assertIsInstance(global_hotkey.default_backend(spec(),lambda:None,"win32",{}),global_hotkey.WindowsHotkey)
            backend=global_hotkey.WindowsHotkey(spec(),lambda:None,FakeUser32(register_result=0),FakeKernel32())
            with self.assertRaises(global_hotkey.HotkeyError) as raised:backend.start()
            self.assertIn("error 0",str(raised.exception))
        finally:
            if saved is not None:global_hotkey.ctypes.get_last_error=saved
    def test_a_failing_handler_does_not_end_the_loop(self):
        user32=FakeUser32();seen=threading.Event();calls=[]
        def handler():
            calls.append(1)
            if len(calls)==1:raise RuntimeError("boom")
            seen.set()
        backend=global_hotkey.WindowsHotkey(spec(),handler,user32,FakeKernel32())
        backend.start()
        for _ in range(2):user32.messages.put((global_hotkey.WINDOWS_HOTKEY_MESSAGE,global_hotkey.WINDOWS_HOTKEY_ID))
        self.assertTrue(seen.wait(5))
        backend.stop()
class X11BackendTests(unittest.TestCase):
    def wait(self,descriptor,seconds):threading.Event().wait(0.005)
    def test_grabs_every_lock_variant_delivers_and_ungrabs(self):
        xlib=FakeXlib();presses=Presses()
        backend=global_hotkey.X11Hotkey(spec(),presses,xlib,self.wait)
        self.assertTrue(backend.start())
        self.assertEqual([ord("l")],xlib.symbols)
        self.assertEqual([(46,0x0C|mask,5) for mask in global_hotkey.X11_LOCK_MASKS],xlib.grabs)
        self.assertEqual(2,len(xlib.handlers))
        self.assertIsNone(xlib.handlers[1])
        xlib.events.put(3);xlib.events.put(global_hotkey.X11_KEY_PRESS)
        self.assertTrue(presses.seen.wait(5))
        self.assertTrue(backend.stop())
        self.assertEqual(1,presses.count)
        self.assertEqual(xlib.grabs,xlib.ungrabs)
        self.assertEqual([77],xlib.closed)
    def test_bad_access_means_taken(self):
        xlib=FakeXlib(grab_error=global_hotkey.X11_BAD_ACCESS)
        backend=global_hotkey.X11Hotkey(spec(),lambda:None,xlib,self.wait)
        with self.assertRaises(global_hotkey.HotkeyTaken):backend.start()
        self.assertEqual(4,len(xlib.ungrabs))
        self.assertEqual([77],xlib.closed)
    def test_no_display_and_no_library(self):
        with self.assertRaises(global_hotkey.HotkeyUnavailable):global_hotkey.X11Hotkey(spec(),lambda:None,FakeXlib(display=0),self.wait).start()
        with mock.patch.object(global_hotkey,"load_xlib",lambda:None):
            with self.assertRaises(global_hotkey.HotkeyUnavailable) as raised:global_hotkey.X11Hotkey(spec(),lambda:None,None,self.wait).start()
        self.assertIn("libX11",str(raised.exception))
    def test_key_missing_from_the_layout(self):
        xlib=FakeXlib(key_code=0)
        with self.assertRaises(global_hotkey.HotkeyError) as raised:global_hotkey.X11Hotkey(spec(),lambda:None,xlib,self.wait).start()
        self.assertIn("keyboard layout",str(raised.exception))
        self.assertEqual([],xlib.grabs)
        self.assertEqual([77],xlib.closed)
class ManagerTests(unittest.TestCase):
    def setUp(self):
        FakeBackend.made=[]
        self.errors=[]
        def factory(hotkey_spec,on_press):return FakeBackend(hotkey_spec,on_press,self.errors.pop(0) if self.errors else None)
        self.manager=global_hotkey.GlobalHotkey(factory,lambda:{"available":True,"desktop":"windows","reason":""})
    def test_start_stop(self):
        status=self.manager.start("ctrl+alt+l",lambda:None)
        self.assertEqual({"active":True,"hotkey":"Ctrl+Alt+L","error":"","taken":False,"available":True,"desktop":"windows","reason":""},status)
        self.assertTrue(FakeBackend.made[0].started)
        status=self.manager.stop()
        self.assertFalse(status["active"]);self.assertEqual("",status["hotkey"])
        self.assertTrue(FakeBackend.made[0].stopped)
        self.assertFalse(self.manager.active())
    def test_changing_the_hotkey_releases_the_old_one_first(self):
        self.manager.start("Ctrl+Alt+L",lambda:None)
        status=self.manager.start("Ctrl+Shift+K",lambda:None)
        self.assertTrue(FakeBackend.made[0].stopped)
        self.assertTrue(FakeBackend.made[1].started);self.assertFalse(FakeBackend.made[1].stopped)
        self.assertEqual("Ctrl+Shift+K",status["hotkey"])
    def test_taken_failure_path(self):
        self.errors.append(global_hotkey.HotkeyTaken(global_hotkey.taken_message(spec())))
        status=self.manager.start("Ctrl+Alt+L",lambda:None)
        self.assertFalse(status["active"]);self.assertTrue(status["taken"])
        self.assertIn("already used",status["error"])
        self.assertFalse(self.manager.active())
        self.assertTrue(self.manager.start("Ctrl+Alt+K",lambda:None)["active"])
    def test_invalid_text_never_reaches_a_backend(self):
        status=self.manager.start("Shift+L",lambda:None)
        self.assertFalse(status["active"]);self.assertIn("Ctrl, Alt or Win",status["error"])
        self.assertEqual([],FakeBackend.made)
    def test_press_runs_the_handler_off_the_listener_thread(self):
        presses=Presses();threads=[]
        def handler():
            threads.append(threading.current_thread().name)
            presses()
        self.manager.start("Ctrl+Alt+L",handler)
        FakeBackend.made[0].on_press()
        self.assertTrue(presses.seen.wait(5))
        self.assertEqual(["loya-global-hotkey-press"],threads)
    def test_presses_while_the_handler_runs_are_dropped(self):
        release=threading.Event();presses=Presses()
        def handler():
            presses()
            release.wait(5)
        self.manager.start("Ctrl+Alt+L",handler)
        FakeBackend.made[0].on_press()
        self.assertTrue(presses.seen.wait(5))
        FakeBackend.made[0].on_press()
        release.set()
        self.assertEqual(1,presses.count)
class DataCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        self.quick_path=mock.patch.object(capture._quick_space,"_quick_space_path",lambda:os.path.join(self.isolated.dir,"QuicSpace.json"))
        self.quick_path.start()
        capture.discard()
        self.audits=[]
        self.audit_patch=mock.patch.object(security_service,"log_audit_event",lambda event,detail="",success=True:self.audits.append((event,detail,success)))
        self.audit_patch.start()
        self.notes=bridge_api.NotesAPI()
    def tearDown(self):
        self.audit_patch.stop();self.quick_path.stop()
        capture.discard()
        self.isolated.stop()
    def project(self,name="Acme"):return project_store.create({"name":name})
    def quick_space(self):
        with open(os.path.join(self.isolated.dir,"QuicSpace.json"),encoding="utf-8") as handle:return json.load(handle)
class SettingsTests(DataCase):
    def test_off_by_default_with_the_default_hotkey(self):
        self.assertEqual({"enabled":False,"hotkey":"Ctrl+Alt+L","last_project_uid":"","inbox_notes":{}},capture.get_settings())
    def test_save_normalizes_and_validates(self):
        saved=capture.update_settings({"enabled":True,"hotkey":"shift+ctrl+k"})
        self.assertTrue(saved["enabled"]);self.assertEqual("Ctrl+Shift+K",saved["hotkey"])
        with self.assertRaises(ValueError):capture.update_settings({"hotkey":"K"})
        self.assertEqual("Ctrl+Shift+K",capture.get_settings()["hotkey"])
        self.assertFalse(capture.update_settings({"enabled":"yes"})["enabled"])
    def test_other_settings_are_kept(self):
        with open(os.path.join(self.isolated.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"log_retention_days":9},handle)
        capture.update_settings({"enabled":True})
        with open(os.path.join(self.isolated.dir,"settings.json"),encoding="utf-8") as handle:stored=json.load(handle)
        self.assertEqual(9,stored["log_retention_days"])
        self.assertTrue(stored["quick_capture"]["enabled"])
    def test_a_damaged_stored_hotkey_falls_back_to_the_default(self):
        with open(os.path.join(self.isolated.dir,"settings.json"),"w",encoding="utf-8") as handle:json.dump({"quick_capture":{"enabled":True,"hotkey":"nonsense"}},handle)
        self.assertEqual("Ctrl+Alt+L",capture.get_settings()["hotkey"])
class TextCaptureTests(DataCase):
    def test_note_goes_to_the_project_inbox_and_is_linked(self):
        project=self.project()
        first=capture.save_text("creds in <b>config.php</b>\nsecond line",project["uid"],self.notes)
        second=capture.save_text("another",project["uid"],self.notes)
        self.assertEqual("inbox",first["place"])
        self.assertEqual(first["note_id"],second["note_id"])
        note=notes_service.note_by_id(first["note_id"])
        self.assertEqual("Inbox - Acme",note["note_name"]);self.assertEqual("Inbox",note["group_name"])
        self.assertIn("creds in &lt;b&gt;config.php&lt;/b&gt;<br>second line",note["content"])
        self.assertIn("another",note["content"])
        self.assertEqual([str(first["note_id"])],[link["ref"] for link in project_store.links(project["id"],"note")])
        self.assertEqual({project["uid"]:first["note_id"]},capture.get_settings()["inbox_notes"])
        self.assertEqual(project["uid"],capture.get_settings()["last_project_uid"])
    def test_a_deleted_inbox_note_is_made_again(self):
        project=self.project()
        first=capture.save_text("one",project["uid"],self.notes)
        notes_service._delete_note(notes_service._db_path(),"Inbox - Acme")
        second=capture.save_text("two",project["uid"],self.notes)
        self.assertNotEqual(first["note_id"],second["note_id"])
        self.assertIn("two",notes_service.note_by_id(second["note_id"])["content"])
    def test_a_remembered_note_that_is_not_linked_to_the_project_is_not_trusted(self):
        project=self.project()
        foreign=self.notes.save(None,"Client secrets","Private","<p>keep out</p>",[])["id"]
        capture._store({"inbox_notes":{project["uid"]:foreign}})
        saved=capture.save_text("captured",project["uid"],self.notes)
        self.assertNotEqual(foreign,saved["note_id"])
        self.assertNotIn("captured",notes_service.note_by_id(foreign)["content"])
        self.assertEqual({project["uid"]:saved["note_id"]},capture.get_settings()["inbox_notes"])
    def test_without_a_project_it_goes_to_quick_space(self):
        with open(os.path.join(self.isolated.dir,"QuicSpace.json"),"w",encoding="utf-8") as handle:json.dump({"html":"<div>kept</div>","text":"kept","wrap":False},handle)
        saved=capture.save_text("loose <i>thought</i>","",self.notes)
        self.assertEqual("quick_space",saved["place"])
        stored=self.quick_space()
        self.assertTrue(stored["html"].startswith("<div>kept</div><p><strong>Quick capture "))
        self.assertIn("loose &lt;i&gt;thought&lt;/i&gt;",stored["html"])
        self.assertEqual("kept\nloose <i>thought</i>",stored["text"])
        self.assertFalse(stored["wrap"])
    def test_clipboard_text_is_labelled(self):
        saved=capture.save_text("pasted","",self.notes,"clipboard")
        self.assertIn("<strong>Clipboard ",self.quick_space()["html"])
        self.assertEqual("quick_capture_clipboard",self.audits[-1][0])
        self.assertEqual("quick_space",saved["place"])
    def test_refuses_empty_too_long_unknown_and_archived(self):
        project=self.project()
        for text in (""," \n ",None):
            with self.assertRaises(ValueError):capture.save_text(text,"",self.notes)
        with self.assertRaises(ValueError):capture.save_text("x"*(capture.TEXT_MAX+1),"",self.notes)
        with self.assertRaises(ValueError):capture.save_text("x","pj_ffffffffffffffff",self.notes)
        with mock.patch.object(project_store,"by_uid",lambda uid:dict(project,archived=True)):
            with self.assertRaises(ValueError):capture.save_text("x",project["uid"],self.notes)
    def test_audit_events_carry_no_content(self):
        project=self.project()
        capture.save_text("TOPSECRET-hunter2",project["uid"],self.notes)
        capture.save_text("TOPSECRET-hunter2","",self.notes)
        self.assertEqual(["quick_capture_note","quick_capture_note"],[entry[0] for entry in self.audits])
        self.assertIn("project="+project["uid"],self.audits[0][1]);self.assertIn("chars=17",self.audits[0][1])
        self.assertEqual("place=quick_space; chars=17",self.audits[1][1])
        self.assertFalse(any("TOPSECRET" in entry[1] for entry in self.audits))
    def test_locked_saves_nothing(self):
        with mock.patch.object(common_db,"is_locked",lambda:True):
            with self.assertRaises(ValueError) as raised:capture.save_text("secret","",self.notes)
            self.assertIn("locked",str(raised.exception).lower())
            for call in (capture.read_clipboard,capture.begin_screenshot,lambda:capture.save_image("t")):
                with self.assertRaises(ValueError):call()
        self.assertFalse(os.path.exists(os.path.join(self.isolated.dir,"QuicSpace.json")))
        self.assertEqual([],self.audits)
class ProjectChoiceTests(DataCase):
    def test_default_project_order(self):
        self.assertEqual("",capture.default_project_uid())
        first=self.project("First");second=self.project("Second")
        self.assertEqual([second["uid"],first["uid"]],[choice["uid"] for choice in capture.project_choices()])
        self.assertEqual(second["uid"],capture.default_project_uid())
        capture.save_text("x",first["uid"],self.notes)
        with mock.patch.object(capture,"project_choices",lambda:[{"uid":second["uid"],"name":"Second","status":"active"},{"uid":first["uid"],"name":"First","status":"active"}]):
            self.assertEqual(first["uid"],capture.default_project_uid())
            with mock.patch.object(capture._project_time(),"running",lambda:{"project_uid":second["uid"]}):
                self.assertEqual(second["uid"],capture.default_project_uid())
    def test_archived_projects_are_not_offered(self):
        project=self.project()
        with mock.patch.object(project_store,"list_projects",lambda:[{"uid":project["uid"],"name":"Acme","archived":True}]):
            self.assertEqual([],capture.project_choices())
class ImageCaptureTests(DataCase):
    def shot(self,size=(400,200)):return capture.begin_screenshot(lambda:Image.new("RGB",size,"red"))
    def test_screenshot_region_becomes_sealed_project_evidence(self):
        project=self.project()
        shot=self.shot()
        self.assertEqual((400,200,"screenshot"),(shot["width"],shot["height"],shot["source"]))
        self.assertTrue(shot["preview"].startswith("data:image/jpeg;base64,"))
        saved=capture.save_image(shot["token"],{"x":0.25,"y":0.5,"w":0.5,"h":0.5},"Login page",project["uid"])
        self.assertEqual((200,100),(saved["width"],saved["height"]))
        self.assertTrue(saved["sealed"])
        item=evidence_service.get(saved["evidence_id"])
        self.assertEqual("image",item["kind"]);self.assertEqual("Login page",item["title"])
        self.assertEqual(project["uid"],item["project_uid"])
        self.assertEqual("image",item["meta"]["sha256_of"]);self.assertEqual(saved["sha256"],item["meta"]["sha256"])
        self.assertEqual((200,100),(item["meta"]["width"],item["meta"]["height"]))
        self.assertEqual("ok",evidence_service.verify(saved["evidence_id"])["state"])
        self.assertEqual(0,capture.pending_count())
        self.assertEqual("quick_capture_screenshot",self.audits[-1][0])
        self.assertIn("width=200; height=100",self.audits[-1][1])
    def test_whole_image_without_a_project(self):
        shot=self.shot((64,48))
        saved=capture.save_image(shot["token"])
        self.assertEqual((64,48,""),(saved["width"],saved["height"],saved["project_uid"]))
        self.assertTrue(evidence_service.get(saved["evidence_id"])["title"].startswith("Screenshot "))
    def test_token_is_single_use_and_replaced_by_a_newer_capture(self):
        first=self.shot();second=self.shot()
        with self.assertRaises(ValueError):capture.save_image(first["token"])
        capture.save_image(second["token"])
        with self.assertRaises(ValueError):capture.save_image(second["token"])
    def test_stale_and_discarded_captures_are_gone(self):
        shot=self.shot()
        capture._PENDING[shot["token"]]["at"]-=capture.PENDING_SECONDS+1
        with self.assertRaises(ValueError):capture.save_image(shot["token"])
        shot=self.shot()
        self.assertTrue(capture.discard(shot["token"]))
        self.assertFalse(capture.discard(shot["token"]))
        self.assertEqual(0,capture.pending_count())
    def test_crop_box(self):
        self.assertEqual((0,0,100,50),capture.crop_box(100,50,None))
        self.assertEqual((10,5,60,30),capture.crop_box(100,50,{"x":0.1,"y":0.1,"w":0.5,"h":0.5}))
        self.assertEqual((50,25,100,50),capture.crop_box(100,50,{"x":0.5,"y":0.5,"w":9,"h":9}))
        self.assertEqual((0,0,100,50),capture.crop_box(100,50,{"x":"bad","y":-3}))
        with self.assertRaises(ValueError):capture.crop_box(100,50,{"x":0,"y":0,"w":0.01,"h":0.5})
    def test_an_oversized_capture_falls_back_to_jpeg(self):
        shot=self.shot((64,48))
        with mock.patch.object(evidence_service,"MAX_IMAGE_BYTES",60):
            with self.assertRaises(ValueError):capture.save_image(shot["token"])
        raw,extension=capture._encode(Image.new("RGB",(64,48),"red"),60)
        self.assertEqual("jpg",extension);self.assertTrue(raw.startswith(b"\xff\xd8\xff"))
    def test_clipboard_reader_kinds(self):
        self.assertEqual({"kind":"empty","text":""},capture.read_clipboard(lambda:("text"," \n")))
        self.assertEqual({"kind":"text","text":"abc","truncated":False},capture.read_clipboard(lambda:("text","abc")))
        long_text=capture.read_clipboard(lambda:("text","y"*(capture.TEXT_MAX+5)))
        self.assertTrue(long_text["truncated"]);self.assertEqual(capture.TEXT_MAX,len(long_text["text"]))
        picture=capture.read_clipboard(lambda:("image",Image.new("RGB",(30,20),"blue")))
        self.assertEqual(("image","clipboard",30,20),(picture["kind"],picture["source"],picture["width"],picture["height"]))
        saved=capture.save_image(picture["token"])
        self.assertTrue(evidence_service.get(saved["evidence_id"])["title"].startswith("Clipboard image "))
        self.assertEqual("quick_capture_clipboard",self.audits[-1][0])
    def test_a_failing_grab_is_a_plain_message(self):
        from PIL import ImageGrab
        with mock.patch.object(ImageGrab,"grab",side_effect=OSError("no display")):
            with self.assertRaises(ValueError) as raised:capture.grab_screen()
        self.assertIn("screenshot could not be taken",str(raised.exception))
class BridgeTests(DataCase):
    def setUp(self):
        super().setUp()
        self.main=FakeWindow("main")
        self.started=[];self.stops=[]
        self.status={"active":True,"hotkey":"Ctrl+Alt+L","error":"","taken":False,"available":True,"desktop":"windows","reason":""}
        def start(text,handler):
            self.started.append((text,handler))
            return dict(self.status,hotkey=text)
        def stop():
            self.stops.append(1)
            return dict(self.status,active=False,hotkey="")
        self.patches=[mock.patch.dict(bridge_api._windows,{"main":self.main},clear=True),mock.patch.object(global_hotkey,"start",start),mock.patch.object(global_hotkey,"stop",stop),mock.patch.object(global_hotkey,"status",lambda:dict(self.status)),mock.patch.dict(capture_api._STATE,{"window":None,"api":None,"visible":False,"previous":0,"hooked":False,"mode":"compact"}),mock.patch.dict(bridge_api._CLOSE_STATE,{"approved":False}),mock.patch.object(capture_api,"_bring_to_front",lambda window:self.fronted.append(window) or True),mock.patch.object(capture_api,"_return_focus",lambda handle:self.returned.append(handle) or True),mock.patch.object(capture_api,"_foreground_handle",lambda:991),mock.patch.object(capture_api,"_native_handle",lambda window:0),mock.patch.object(capture_api,"_placement",lambda size:(10,20)),mock.patch.object(capture_api,"_run_script_later",lambda window,script:capture_api._run_script(window,script))]
        self.fronted=[];self.returned=[]
        for patch in self.patches:patch.start()
    def tearDown(self):
        for patch in reversed(self.patches):patch.stop()
        super().tearDown()
    def test_startup_registers_nothing_until_enabled(self):
        self.assertEqual("off",capture_api.start())
        self.assertEqual([],self.started);self.assertEqual(1,len(self.stops))
        self.assertEqual([capture_api._on_main_closed],self.main.events.closed.handlers)
        capture_api.start()
        self.assertEqual(1,len(self.main.events.closed.handlers))
    def test_startup_registers_the_saved_hotkey(self):
        capture.update_settings({"enabled":True,"hotkey":"Ctrl+Shift+K"})
        self.assertEqual("listening on Ctrl+Shift+K",capture_api.start())
        self.assertEqual([("Ctrl+Shift+K",capture_api.on_hotkey)],self.started)
    def test_startup_reports_a_failed_registration(self):
        capture.update_settings({"enabled":True})
        self.status.update(active=False,error="Ctrl+Alt+L is already used by another program. Choose a different combination.",taken=True)
        self.assertIn("not registered (Ctrl+Alt+L is already used",capture_api.start())
    def test_settings_changes_register_again_and_are_audited_without_content(self):
        api=capture_api.QuickCaptureAPI()
        self.assertFalse(api.settings()["enabled"])
        self.assertEqual("Ctrl+Alt+L",api.settings()["default_hotkey"])
        api.save_settings({"enabled":True})
        api.save_settings({"hotkey":"alt+shift+j"})
        self.assertEqual(["Ctrl+Alt+L","Alt+Shift+J"],[entry[0] for entry in self.started])
        api.save_settings({"enabled":False})
        self.assertEqual(1,len(self.stops))
        self.assertEqual([("quick_capture_hotkey","enabled=1; hotkey=Ctrl+Alt+L; active=1",True),("quick_capture_hotkey","enabled=1; hotkey=Alt+Shift+J; active=1",True),("quick_capture_hotkey","enabled=0; hotkey=Alt+Shift+J; active=0",True)],self.audits)
        with self.assertRaises(ValueError):api.save_settings({"hotkey":"J"})
        self.assertEqual("Ctrl+Win+F9",api.validate("win+ctrl+f9"))
    def test_hotkey_while_locked_opens_the_unlock_prompt_and_no_box(self):
        mini=FakeWindow("mini")
        bridge_api._windows["mini"]=mini
        with mock.patch.object(security_service,"is_locked",lambda:True),mock.patch.object(capture_api,"_create_window") as create:
            self.assertEqual("locked",capture_api.on_hotkey())
        create.assert_not_called()
        self.assertEqual(["show"],self.main.calls);self.assertEqual(["hide"],mini.calls)
        self.assertEqual([self.main],self.fronted)
        self.assertIsNone(capture_api._STATE["window"])
    def test_locking_hides_an_open_box_and_drops_its_capture(self):
        box=FakeWindow("box")
        capture_api._STATE.update(window=box,visible=True)
        capture.begin_screenshot(lambda:Image.new("RGB",(40,40),"red"))
        with mock.patch.object(security_service,"is_locked",lambda:True):capture_api.on_hotkey()
        self.assertEqual(["hide"],box.calls)
        self.assertEqual(0,capture.pending_count())
        self.assertEqual([],self.returned)
    def test_hotkey_opens_shows_and_closes_the_box(self):
        box=FakeWindow("box")
        def create():
            capture_api._STATE["window"]=box
            return box
        with mock.patch.object(security_service,"is_locked",lambda:False),mock.patch.object(capture_api,"_create_window",create):
            self.assertEqual("created",capture_api.on_hotkey())
            self.assertEqual(991,capture_api._STATE["previous"])
            self.assertTrue(capture_api.close_box())
            self.assertEqual([991],self.returned)
            self.assertEqual("shown",capture_api.on_hotkey())
            self.assertIn("captureOpened(true)",box.scripts[-1])
            self.assertEqual("shown",capture_api.on_hotkey())
            self.assertIn("captureOpened(false)",box.scripts[-1])
        self.assertEqual(["hide",("resize",)+capture_api.COMPACT_SIZE,("move",10,20),"show","show"],box.calls)
    def test_nothing_opens_while_the_app_is_closing(self):
        bridge_api._CLOSE_STATE["approved"]=True
        with mock.patch.object(capture_api,"_create_window") as create:self.assertEqual("closing",capture_api.on_hotkey())
        create.assert_not_called()
    def test_stop_unregisters_and_destroys_the_box(self):
        box=FakeWindow("box")
        capture_api._STATE.update(window=box,visible=True)
        with mock.patch.object(capture_api,"DESTROY_DELAY_SECONDS",0):
            self.assertTrue(capture_api.stop())
            for _ in range(200):
                if box.calls:break
                threading.Event().wait(0.01)
        self.assertEqual(["destroy"],box.calls)
        self.assertEqual(1,len(self.stops))
        self.assertIsNone(capture_api._STATE["window"])
        self.assertFalse(capture_api.stop())
    def test_box_bridge_is_shut_while_locked_except_closing(self):
        api=capture_api.CaptureApi()
        self.assertEqual({"window","theme","security","capture"},{name for name in vars(api)})
        box=FakeWindow("box")
        api.window.bind(box);api.capture.bind(box)
        capture_api._STATE.update(window=box,visible=True)
        with mock.patch.object(common_db,"is_locked",lambda:True):
            for call in (api.capture.context,lambda:api.capture.save_note("x",""),api.capture.clipboard,api.capture.screenshot,lambda:api.capture.save_image("t"),api.capture.discard):
                with self.assertRaises(ValueError) as raised:call()
                self.assertIn("locked",str(raised.exception).lower())
            self.assertTrue(api.security.is_locked())
            self.assertTrue(api.window.close())
        self.assertEqual(["hide"],box.calls)
    def test_box_saves_through_the_bridge_and_tells_the_other_windows(self):
        project=self.project()
        mini=FakeWindow("mini")
        bridge_api._windows["mini"]=mini
        api=capture_api.CaptureApi()
        context=api.capture.context()
        self.assertEqual(project["uid"],context["project_uid"]);self.assertEqual("Ctrl+Alt+L",context["hotkey"])
        saved=api.capture.save_note("to the inbox",project["uid"])
        self.assertEqual("inbox",saved["place"]);self.assertNotIn("content",saved)
        self.assertIn("quickCaptureSaved('notes')",self.main.scripts[-1])
        self.assertEqual([],mini.scripts)
        api.capture.save_note("it's \"quoted\" </script>","")
        self.assertIn("miniQuickBody",mini.scripts[-1])
        self.assertNotIn("</script>",mini.scripts[-1])
    def test_a_busy_main_window_cannot_hold_up_a_save(self):
        release=threading.Event();ran=threading.Event()
        def slow(script):
            release.wait(5)
            ran.set()
        self.main.run_js=slow
        for patch in self.patches[-1:]:patch.stop()
        try:
            self.assertEqual("inbox",capture_api.CaptureApi().capture.save_note("quick",self.project()["uid"])["place"])
            self.assertFalse(ran.is_set())
        finally:
            release.set()
            self.assertTrue(ran.wait(5))
            self.patches[-1].start()
    def test_screenshot_hides_the_box_before_the_grab_and_shows_it_after(self):
        api=capture_api.CaptureApi()
        box=FakeWindow("box")
        api.capture.bind(box)
        order=[]
        def grab():
            order.append(list(box.calls))
            return Image.new("RGB",(80,60),"red")
        with mock.patch.object(capture,"grab_screen",grab),mock.patch.object(capture_api,"HIDE_BEFORE_GRAB_SECONDS",0):shot=api.capture.screenshot()
        self.assertEqual([["hide"]],order)
        self.assertEqual(["hide",("resize",)+capture_api.IMAGE_SIZE,("move",10,20),"show"],box.calls)
        self.assertEqual((80,60),(shot["width"],shot["height"]))
        with mock.patch.object(capture,"grab_screen",side_effect=ValueError("A screenshot could not be taken on this desktop.")),mock.patch.object(capture_api,"HIDE_BEFORE_GRAB_SECONDS",0):
            with self.assertRaises(ValueError):api.capture.screenshot()
        self.assertEqual("show",box.calls[-1])
if __name__=="__main__":unittest.main()
