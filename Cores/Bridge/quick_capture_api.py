import sys,threading,time
import webview
from Cores import global_hotkey as _global_hotkey
from Cores.Services import quick_capture_service as _capture
COMPACT_SIZE=(500,250)
IMAGE_SIZE=(940,660)
HIDE_BEFORE_GRAB_SECONDS=0.35
DESTROY_DELAY_SECONDS=0.15
ALT_KEY=0x12
KEY_UP_FLAG=0x0002
SHOW_RESTORE=9
_IS_WINDOWS=sys.platform.startswith("win")
_STATE={"window":None,"api":None,"visible":False,"previous":0,"hooked":False,"mode":"compact"}
_STATE_LOCK=threading.RLock()
def _bridge():
    from Cores.Bridge import api
    return api
def _security():
    from Cores.Services import security_service
    return security_service
_USER32=[]
def _user32():
    if _USER32:return _USER32[0]
    import ctypes
    library=ctypes.WinDLL("user32")
    library.GetForegroundWindow.restype=ctypes.c_void_p
    library.SetForegroundWindow.argtypes=[ctypes.c_void_p]
    library.IsIconic.argtypes=[ctypes.c_void_p]
    library.ShowWindow.argtypes=[ctypes.c_void_p,ctypes.c_int]
    library.IsWindow.argtypes=[ctypes.c_void_p]
    library.keybd_event.argtypes=[ctypes.c_ubyte,ctypes.c_ubyte,ctypes.c_uint,ctypes.c_size_t]
    _USER32.append(library)
    return library
def _native_handle(window):
    if not _IS_WINDOWS or window is None:return 0
    try:
        from webview.platforms.winforms import BrowserView
        instance=BrowserView.instances.get(window.uid)
        return int(instance.Handle.ToInt64()) if instance is not None else 0
    except Exception:return 0
def _foreground_handle():
    if not _IS_WINDOWS:return 0
    try:return int(_user32().GetForegroundWindow() or 0)
    except Exception:return 0
def _bring_to_front(window):
    if window is None:return False
    if _IS_WINDOWS:
        handle=_native_handle(window)
        if not handle:return False
        try:
            library=_user32()
            if library.IsIconic(handle):library.ShowWindow(handle,SHOW_RESTORE)
            if not library.SetForegroundWindow(handle):
                library.keybd_event(ALT_KEY,0,0,0);library.keybd_event(ALT_KEY,0,KEY_UP_FLAG,0)
                library.SetForegroundWindow(handle)
            return True
        except Exception:return False
    bridge=_bridge()
    view=bridge._gtk_view(window) if bridge._IS_LINUX else None
    if view is None:return False
    try:
        bridge._run_on_gtk_main(lambda:view.window.present())
        return True
    except Exception:return False
def _return_focus(handle):
    if not _IS_WINDOWS or not handle:return False
    try:
        library=_user32()
        if not library.IsWindow(handle):return False
        return bool(library.SetForegroundWindow(handle))
    except Exception:return False
def _placement(size):
    width,height=size
    screens=webview.screens
    screen=screens[0] if screens else None
    if screen is None:return None,None
    return int(screen.x)+(int(screen.width)-width)//2,int(screen.y)+max(40,(int(screen.height)-height)//4)
def _run_script(window,script):
    try:
        if hasattr(window,"run_js"):window.run_js(script)
        else:window.evaluate_js(script)
        return True
    except Exception:return False
def _run_script_later(window,script):
    threading.Thread(target=_run_script,args=(window,script),name="loya-quick-capture-notify",daemon=True).start()
    return True
def _set_mode(window,mode):
    size=IMAGE_SIZE if mode=="image" else COMPACT_SIZE
    _STATE["mode"]="image" if mode=="image" else "compact"
    try:
        window.resize(size[0],size[1])
        left,top=_placement(size)
        if left is not None:window.move(left,top)
    except Exception:return False
    return True
class CaptureWindowAPI:
    def __init__(self):self._window=None
    def bind(self,window):self._window=window
    def chrome(self):
        return {"rounded":bool(_bridge()._ROUNDED_WINDOWS.get("capture")),"maximized":False}
    def drag_to(self,x,y):
        self._window.move(int(x),int(y))
        return True
    def set_mode(self,mode):
        return _set_mode(self._window,"image" if mode=="image" else "compact")
    def close(self):
        return close_box()
class CaptureSecurityAPI:
    def is_locked(self):return _security().is_locked()
class CaptureBoxAPI:
    def __init__(self,notes_api):
        self._notes=notes_api
        self._window=None
    def bind(self,window):self._window=window
    def context(self):
        choices=_capture.project_choices()
        return {"projects":choices,"project_uid":_capture.default_project_uid(choices),"hotkey":_capture.get_settings()["hotkey"],"text_max":_capture.TEXT_MAX}
    def save_note(self,text,project_uid="",kind="note"):
        saved=_capture.save_text(text,project_uid,self._notes,"clipboard" if kind=="clipboard" else "note")
        if saved["place"]=="quick_space":_mirror_quick_space(saved["content"])
        else:_notify_main("notes")
        saved.pop("content",None)
        return saved
    def clipboard(self):
        return _capture.read_clipboard()
    def screenshot(self):
        window=self._window
        try:window.hide()
        except Exception:pass
        time.sleep(HIDE_BEFORE_GRAB_SECONDS)
        try:
            shot=_capture.begin_screenshot()
            _set_mode(window,"image")
            return shot
        finally:
            try:window.show()
            except Exception:pass
            _bring_to_front(window)
    def save_image(self,token,area=None,title="",project_uid=""):
        saved=_capture.save_image(token,area if isinstance(area,dict) else None,title,project_uid)
        _notify_main("evidence")
        return saved
    def discard(self,token=""):
        return _capture.discard(token)
class CaptureApi:
    def __init__(self):
        bridge=_bridge()
        self.window=CaptureWindowAPI()
        self.theme=bridge.ThemeAPI()
        self.security=CaptureSecurityAPI()
        self.capture=CaptureBoxAPI(bridge.NotesAPI())
        bridge._guard_while_locked(self)
class QuickCaptureAPI:
    def settings(self):
        stored=_capture.get_settings()
        return {"enabled":stored["enabled"],"hotkey":stored["hotkey"],"default_hotkey":_global_hotkey.DEFAULT_HOTKEY,"status":_global_hotkey.status()}
    def validate(self,hotkey):
        return _global_hotkey.normalize_hotkey(hotkey)
    def save_settings(self,patch):
        stored=_capture.update_settings(patch)
        status=apply_settings(stored)
        _capture.audit("quick_capture_hotkey","enabled="+("1" if stored["enabled"] else "0")+"; hotkey="+stored["hotkey"]+"; active="+("1" if status["active"] else "0"),not stored["enabled"] or status["active"])
        return self.settings()
    def open_box(self):
        return open_box()
def _mirror_quick_space(content):
    mini=_bridge()._windows.get("mini")
    if mini is None:return False
    import json
    script="(function(){var body=document.getElementById('miniQuickBody');if(!body)return;var holder=document.createElement('template');holder.innerHTML="+json.dumps(content)+";body.appendChild(holder.content);body.dispatchEvent(new Event('input',{bubbles:true}))})();0"
    return _run_script_later(mini,script)
def _notify_main(kind):
    main=_bridge()._windows.get("main")
    if main is None:return False
    return _run_script_later(main,"typeof quickCaptureSaved==='function'&&quickCaptureSaved("+repr(str(kind))+");0")
def _create_window():
    bridge=_bridge()
    api=CaptureApi()
    width,height=COMPACT_SIZE
    left,top=_placement(COMPACT_SIZE)
    page=bridge._root("UI","windows","capture.html").replace("\\","/")
    window=webview.create_window("LOYA NG Capture",f"file:///{page}",js_api=api,width=width,height=height,x=left,y=top,min_size=COMPACT_SIZE,frameless=True,easy_drag=False,resizable=True,on_top=True,**bridge._window_color_kwargs(),**bridge._round_kwargs("capture"))
    if _IS_WINDOWS:window.events.shown+=lambda:bridge._win_round_corners(window)
    window.events.shown+=lambda:bridge._install_nav_guard(window)
    window.events.shown+=lambda:_bring_to_front(window)
    window.events.closed+=_on_capture_closed
    api.window.bind(window)
    api.capture.bind(window)
    _STATE["window"]=window;_STATE["api"]=api;_STATE["mode"]="compact"
    return window
def _on_capture_closed():
    with _STATE_LOCK:
        _STATE["window"]=None;_STATE["api"]=None;_STATE["visible"]=False
    _capture.discard()
def show_unlock():
    bridge=_bridge()
    main=bridge._windows.get("main")
    if main is None:return False
    mini=bridge._windows.get("mini")
    try:
        main.show()
        if mini is not None:mini.hide()
    except Exception:return False
    _bring_to_front(main)
    return True
def open_box():
    bridge=_bridge()
    if bridge._CLOSE_STATE["approved"]:return "closing"
    if _security().is_locked():
        close_box(False)
        show_unlock()
        return "locked"
    with _STATE_LOCK:
        window=_STATE["window"]
        own=_native_handle(window)
        foreground=_foreground_handle()
        if foreground and foreground!=own:_STATE["previous"]=foreground
        if window is None:
            _create_window()
            _STATE["visible"]=True
            return "created"
        was_visible=_STATE["visible"]
        if not was_visible:_set_mode(window,"compact")
        try:window.show()
        except Exception:return "failed"
        _STATE["visible"]=True
    _bring_to_front(window)
    _run_script(window,"typeof captureOpened==='function'&&captureOpened("+("false" if was_visible else "true")+");0")
    return "shown"
def close_box(return_focus=True):
    with _STATE_LOCK:
        window=_STATE["window"]
        previous=_STATE["previous"]
        was_visible=_STATE["visible"]
        _STATE["visible"]=False
    _capture.discard()
    if window is None:return False
    try:window.hide()
    except Exception:return False
    if return_focus and was_visible:_return_focus(previous)
    return True
def on_hotkey():
    try:return open_box()
    except Exception as error:
        try:bridge=_bridge();bridge._diag_log.warning("[-] Quick capture could not open (%s)",type(error).__name__)
        except Exception:pass
        return "failed"
def apply_settings(stored=None):
    stored=stored or _capture.get_settings()
    if not stored["enabled"]:return _global_hotkey.stop()
    return _global_hotkey.start(stored["hotkey"],on_hotkey)
def _destroy_window():
    with _STATE_LOCK:
        window=_STATE["window"]
        _STATE["window"]=None;_STATE["api"]=None;_STATE["visible"]=False
    if window is None:return False
    def destroy():
        try:window.destroy()
        except Exception:pass
    threading.Timer(DESTROY_DELAY_SECONDS,destroy).start()
    return True
def _on_main_closed():
    stop()
def start():
    main=_bridge()._windows.get("main")
    if main is not None and not _STATE["hooked"]:
        main.events.closed+=_on_main_closed
        _STATE["hooked"]=True
    status=apply_settings()
    if status["active"]:return "listening on "+status["hotkey"]
    if status["error"]:return "not registered ("+status["error"]+")"
    return "off"
def stop():
    _global_hotkey.stop()
    _capture.discard()
    return _destroy_window()
