import ctypes,ctypes.util,os,select,sys,threading
DEFAULT_HOTKEY="Ctrl+Alt+L"
MODIFIER_ORDER=("Ctrl","Alt","Shift","Win")
MODIFIER_ALIASES={"ctrl":"Ctrl","control":"Ctrl","alt":"Alt","option":"Alt","shift":"Shift","win":"Win","windows":"Win","super":"Win","meta":"Win","cmd":"Win","command":"Win"}
NAMED_KEYS={"space":"Space","insert":"Insert","ins":"Insert","home":"Home","end":"End","pageup":"PageUp","pgup":"PageUp","pagedown":"PageDown","pgdn":"PageDown","printscreen":"PrintScreen","print":"PrintScreen","prtsc":"PrintScreen","pause":"Pause"}
FUNCTION_KEY_COUNT=12
RESERVED_HOTKEYS=("Alt+F4","Alt+Space","Win+L","Win+D","Win+E","Win+R")
WINDOWS_MODIFIERS={"Alt":0x0001,"Ctrl":0x0002,"Shift":0x0004,"Win":0x0008}
WINDOWS_NO_REPEAT=0x4000
WINDOWS_NAMED_KEYS={"Space":0x20,"Insert":0x2D,"Home":0x24,"End":0x23,"PageUp":0x21,"PageDown":0x22,"PrintScreen":0x2C,"Pause":0x13}
WINDOWS_HOTKEY_MESSAGE=0x0312
WINDOWS_QUIT_MESSAGE=0x0012
WINDOWS_HOTKEY_TAKEN=1409
WINDOWS_HOTKEY_ID=0x4C4E
X11_MODIFIERS={"Shift":0x01,"Ctrl":0x04,"Alt":0x08,"Win":0x40}
X11_LOCK_MASKS=(0x00,0x02,0x10,0x12)
X11_NAMED_KEYS={"Space":0x20,"Insert":0xFF63,"Home":0xFF50,"End":0xFF57,"PageUp":0xFF55,"PageDown":0xFF56,"PrintScreen":0xFF61,"Pause":0xFF13}
X11_FIRST_FUNCTION_KEY=0xFFBE
X11_KEY_PRESS=2
X11_GRAB_ASYNC=1
X11_BAD_ACCESS=10
X11_EVENT_BYTES=192
START_TIMEOUT_SECONDS=3.0
POLL_SECONDS=0.25
class HotkeyError(ValueError):pass
class HotkeyUnavailable(HotkeyError):pass
class HotkeyTaken(HotkeyError):pass
class HotkeySpec:
    def __init__(self,modifiers,key):
        self.modifiers=tuple(modifiers)
        self.key=key
        self.text="+".join(self.modifiers+(key,))
    def __eq__(self,other):return isinstance(other,HotkeySpec) and self.text==other.text
    def __hash__(self):return hash(self.text)
    def __repr__(self):return "HotkeySpec("+self.text+")"
def _key_name(part):
    lowered=part.lower()
    if lowered in NAMED_KEYS:return NAMED_KEYS[lowered]
    if len(part)==1 and (part.isascii() and part.isalnum()):return part.upper()
    if lowered[:1]=="f" and lowered[1:].isdigit() and 1<=int(lowered[1:])<=FUNCTION_KEY_COUNT:return "F"+str(int(lowered[1:]))
    return ""
def parse_hotkey(text):
    parts=[part.strip() for part in str(text or "").split("+")]
    if not parts or any(not part for part in parts):raise HotkeyError("Enter a key combination such as Ctrl+Alt+L.")
    modifiers=[];keys=[]
    for part in parts:
        modifier=MODIFIER_ALIASES.get(part.lower())
        if modifier:
            if modifier in modifiers:raise HotkeyError(modifier+" is listed twice.")
            modifiers.append(modifier)
            continue
        key=_key_name(part)
        if not key:raise HotkeyError(part+" is not a supported key. Use a letter, a digit, F1 to F12, Space, Insert, Home, End, PageUp, PageDown, PrintScreen or Pause.")
        keys.append(key)
    if len(keys)!=1:raise HotkeyError("A hotkey needs exactly one key next to its modifiers.")
    if not any(modifier in modifiers for modifier in ("Ctrl","Alt","Win")):raise HotkeyError("A global hotkey needs Ctrl, Alt or Win, or it would take a key every program uses.")
    spec=HotkeySpec([modifier for modifier in MODIFIER_ORDER if modifier in modifiers],keys[0])
    if spec.text in RESERVED_HOTKEYS:raise HotkeyError(spec.text+" is reserved by the system.")
    if spec.key.startswith("F") and len(spec.key)>1 and set(spec.modifiers)=={"Ctrl","Alt"}:raise HotkeyError(spec.text+" switches consoles on Linux. Choose a different combination.")
    return spec
def normalize_hotkey(text):return parse_hotkey(text).text
def windows_codes(spec):
    modifiers=0
    for modifier in spec.modifiers:modifiers|=WINDOWS_MODIFIERS[modifier]
    if spec.key in WINDOWS_NAMED_KEYS:return modifiers,WINDOWS_NAMED_KEYS[spec.key]
    if len(spec.key)==1:return modifiers,ord(spec.key)
    return modifiers,0x70+int(spec.key[1:])-1
def x11_codes(spec):
    modifiers=0
    for modifier in spec.modifiers:modifiers|=X11_MODIFIERS[modifier]
    if spec.key in X11_NAMED_KEYS:return modifiers,X11_NAMED_KEYS[spec.key]
    if len(spec.key)==1:return modifiers,ord(spec.key.lower())
    return modifiers,X11_FIRST_FUNCTION_KEY+int(spec.key[1:])-1
def desktop_kind(platform=None,environ=None):
    platform=sys.platform if platform is None else platform
    environ=os.environ if environ is None else environ
    if platform.startswith("win"):return "windows"
    if platform=="darwin":return "macos"
    if not platform.startswith("linux"):return "other"
    if str(environ.get("XDG_SESSION_TYPE") or "").lower()=="wayland" or environ.get("WAYLAND_DISPLAY"):return "wayland"
    if not environ.get("DISPLAY"):return "headless"
    return "x11"
UNAVAILABLE_REASONS={"macos":"Global hotkeys are not supported on macOS.","wayland":"Not available on this desktop: Wayland does not let a program take a system-wide key. Use an X11 session.","headless":"Not available on this desktop: there is no X11 display.","other":"Global hotkeys are not supported on this system.","no_libx11":"Not available on this desktop: the libX11 library was not found."}
class XErrorEvent(ctypes.Structure):
    _fields_=[("type",ctypes.c_int),("display",ctypes.c_void_p),("resourceid",ctypes.c_ulong),("serial",ctypes.c_ulong),("error_code",ctypes.c_ubyte),("request_code",ctypes.c_ubyte),("minor_code",ctypes.c_ubyte)]
X_ERROR_HANDLER=ctypes.CFUNCTYPE(ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p)
class WindowsMessage(ctypes.Structure):
    _fields_=[("hwnd",ctypes.c_void_p),("message",ctypes.c_uint),("wParam",ctypes.c_size_t),("lParam",ctypes.c_ssize_t),("time",ctypes.c_uint),("x",ctypes.c_long),("y",ctypes.c_long),("lPrivate",ctypes.c_uint)]
def load_user32():
    library=ctypes.WinDLL("user32",use_last_error=True)
    library.RegisterHotKey.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint,ctypes.c_uint]
    library.RegisterHotKey.restype=ctypes.c_int
    library.UnregisterHotKey.argtypes=[ctypes.c_void_p,ctypes.c_int]
    library.UnregisterHotKey.restype=ctypes.c_int
    library.GetMessageW.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint,ctypes.c_uint]
    library.GetMessageW.restype=ctypes.c_int
    library.PostThreadMessageW.argtypes=[ctypes.c_uint,ctypes.c_uint,ctypes.c_size_t,ctypes.c_ssize_t]
    library.PostThreadMessageW.restype=ctypes.c_int
    return library
def load_kernel32():
    library=ctypes.WinDLL("kernel32",use_last_error=True)
    library.GetCurrentThreadId.restype=ctypes.c_uint
    return library
def load_xlib():
    name=ctypes.util.find_library("X11") or "libX11.so.6"
    try:library=ctypes.CDLL(name)
    except OSError:return None
    library.XOpenDisplay.argtypes=[ctypes.c_char_p];library.XOpenDisplay.restype=ctypes.c_void_p
    library.XDefaultRootWindow.argtypes=[ctypes.c_void_p];library.XDefaultRootWindow.restype=ctypes.c_ulong
    library.XKeysymToKeycode.argtypes=[ctypes.c_void_p,ctypes.c_ulong];library.XKeysymToKeycode.restype=ctypes.c_ubyte
    library.XGrabKey.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint,ctypes.c_ulong,ctypes.c_int,ctypes.c_int,ctypes.c_int]
    library.XUngrabKey.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_uint,ctypes.c_ulong]
    library.XSync.argtypes=[ctypes.c_void_p,ctypes.c_int]
    library.XPending.argtypes=[ctypes.c_void_p];library.XPending.restype=ctypes.c_int
    library.XNextEvent.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
    library.XConnectionNumber.argtypes=[ctypes.c_void_p];library.XConnectionNumber.restype=ctypes.c_int
    library.XCloseDisplay.argtypes=[ctypes.c_void_p]
    library.XSetErrorHandler.argtypes=[ctypes.c_void_p];library.XSetErrorHandler.restype=ctypes.c_void_p
    return library
def availability(platform=None,environ=None,xlib_loader=None):
    kind=desktop_kind(platform,environ)
    if kind=="windows":return {"available":True,"desktop":kind,"reason":""}
    if kind!="x11":return {"available":False,"desktop":kind,"reason":UNAVAILABLE_REASONS[kind]}
    if (xlib_loader or load_xlib)() is None:return {"available":False,"desktop":kind,"reason":UNAVAILABLE_REASONS["no_libx11"]}
    return {"available":True,"desktop":kind,"reason":""}
def taken_message(spec):return spec.text+" is already used by another program. Choose a different combination."
class _ThreadedHotkey:
    thread_name="loya-global-hotkey"
    def __init__(self,spec,on_press):
        self.spec=spec
        self.on_press=on_press
        self.error=None
        self._ready=threading.Event()
        self._stop=threading.Event()
        self._thread=None
    def start(self,timeout=START_TIMEOUT_SECONDS):
        self._thread=threading.Thread(target=self._guarded_run,name=self.thread_name,daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            self.stop()
            raise HotkeyError("The hotkey could not be registered in time.")
        if self.error is not None:
            self._thread.join(timeout)
            raise self.error
        return True
    def _guarded_run(self):
        try:self._run()
        except HotkeyError as error:self.error=error
        except Exception as error:self.error=HotkeyError("The hotkey could not be registered ("+type(error).__name__+").")
        finally:self._ready.set()
    def _pressed(self):
        try:self.on_press()
        except Exception:pass
    def alive(self):return self._thread is not None and self._thread.is_alive()
    def stop(self,timeout=START_TIMEOUT_SECONDS):
        self._stop.set()
        self._wake()
        thread=self._thread
        if thread is not None and thread is not threading.current_thread():thread.join(timeout)
        return not self.alive()
    def _wake(self):pass
class WindowsHotkey(_ThreadedHotkey):
    def __init__(self,spec,on_press,user32=None,kernel32=None,last_error=None):
        super().__init__(spec,on_press)
        self._user32=user32
        self._kernel32=kernel32
        self._last_error=last_error or getattr(ctypes,"get_last_error",None) or (lambda:0)
        self._thread_id=0
    def _run(self):
        user32=self._user32 or load_user32()
        kernel32=self._kernel32 or load_kernel32()
        self._user32=user32
        modifiers,key_code=windows_codes(self.spec)
        self._thread_id=int(kernel32.GetCurrentThreadId())
        if not user32.RegisterHotKey(None,WINDOWS_HOTKEY_ID,modifiers|WINDOWS_NO_REPEAT,key_code):
            code=int(self._last_error())
            if code==WINDOWS_HOTKEY_TAKEN:raise HotkeyTaken(taken_message(self.spec))
            raise HotkeyError("Windows refused the hotkey "+self.spec.text+" (error "+str(code)+").")
        self._ready.set()
        message=WindowsMessage()
        try:
            while not self._stop.is_set() and user32.GetMessageW(ctypes.byref(message),None,0,0)>0:
                if message.message==WINDOWS_HOTKEY_MESSAGE and message.wParam==WINDOWS_HOTKEY_ID:self._pressed()
        finally:
            user32.UnregisterHotKey(None,WINDOWS_HOTKEY_ID)
    def _wake(self):
        if self._user32 is not None and self._thread_id:self._user32.PostThreadMessageW(self._thread_id,WINDOWS_QUIT_MESSAGE,0,0)
def wait_readable(descriptor,seconds):
    try:select.select([descriptor],[],[],seconds)
    except (OSError,ValueError):threading.Event().wait(seconds)
class X11Hotkey(_ThreadedHotkey):
    def __init__(self,spec,on_press,xlib=None,wait=None):
        super().__init__(spec,on_press)
        self._xlib=xlib
        self._wait=wait or wait_readable
    def _grab(self,xlib,display,root,key_code,modifiers):
        errors=[]
        def on_error(_display,event):
            errors.append(int(ctypes.cast(event,ctypes.POINTER(XErrorEvent)).contents.error_code))
            return 0
        handler=X_ERROR_HANDLER(on_error)
        previous=xlib.XSetErrorHandler(ctypes.cast(handler,ctypes.c_void_p))
        try:
            for lock_mask in X11_LOCK_MASKS:xlib.XGrabKey(display,key_code,modifiers|lock_mask,root,1,X11_GRAB_ASYNC,X11_GRAB_ASYNC)
            xlib.XSync(display,0)
        finally:
            xlib.XSetErrorHandler(previous)
        return errors
    def _ungrab(self,xlib,display,root,key_code,modifiers):
        for lock_mask in X11_LOCK_MASKS:xlib.XUngrabKey(display,key_code,modifiers|lock_mask,root)
        xlib.XSync(display,0)
    def _run(self):
        xlib=self._xlib or load_xlib()
        if xlib is None:raise HotkeyUnavailable(UNAVAILABLE_REASONS["no_libx11"])
        display=xlib.XOpenDisplay(None)
        if not display:raise HotkeyUnavailable(UNAVAILABLE_REASONS["headless"])
        grabbed=False
        try:
            root=xlib.XDefaultRootWindow(display)
            modifiers,key_symbol=x11_codes(self.spec)
            key_code=int(xlib.XKeysymToKeycode(display,key_symbol))
            if not key_code:raise HotkeyError("The key "+self.spec.key+" is not on this keyboard layout.")
            errors=self._grab(xlib,display,root,key_code,modifiers)
            if errors:
                self._ungrab(xlib,display,root,key_code,modifiers)
                if X11_BAD_ACCESS in errors:raise HotkeyTaken(taken_message(self.spec))
                raise HotkeyError("The X server refused the hotkey "+self.spec.text+" (error "+str(errors[0])+").")
            grabbed=True
            self._ready.set()
            event=ctypes.create_string_buffer(X11_EVENT_BYTES)
            descriptor=xlib.XConnectionNumber(display)
            while not self._stop.is_set():
                if xlib.XPending(display)>0:
                    xlib.XNextEvent(display,event)
                    if ctypes.c_int.from_buffer(event).value==X11_KEY_PRESS:self._pressed()
                else:self._wait(descriptor,POLL_SECONDS)
        finally:
            if grabbed:self._ungrab(xlib,display,root,key_code,modifiers)
            xlib.XCloseDisplay(display)
def default_backend(spec,on_press,platform=None,environ=None):
    state=availability(platform,environ)
    if not state["available"]:raise HotkeyUnavailable(state["reason"])
    if state["desktop"]=="windows":return WindowsHotkey(spec,on_press)
    return X11Hotkey(spec,on_press)
class GlobalHotkey:
    def __init__(self,backend_factory=None,availability_check=None):
        self._factory=backend_factory or default_backend
        self._availability=availability_check or availability
        self._lock=threading.RLock()
        self._backend=None
        self._spec=None
        self._error=""
        self._taken=False
        self._busy=threading.Lock()
        self._on_press=None
    def _fire(self):
        if not self._busy.acquire(False):return
        def work():
            try:
                handler=self._on_press
                if handler is not None:handler()
            except Exception:pass
            finally:self._busy.release()
        threading.Thread(target=work,name="loya-global-hotkey-press",daemon=True).start()
    def start(self,hotkey_text,on_press):
        with self._lock:
            self._stop_backend()
            self._error="";self._taken=False;self._spec=None
            try:
                spec=parse_hotkey(hotkey_text)
                self._on_press=on_press
                backend=self._factory(spec,self._fire)
                backend.start()
                self._backend=backend
                self._spec=spec
            except HotkeyError as error:
                self._error=str(error)
                self._taken=isinstance(error,HotkeyTaken)
            return self.status()
    def _stop_backend(self):
        backend=self._backend
        self._backend=None
        if backend is None:return False
        try:backend.stop()
        except Exception:pass
        return True
    def stop(self):
        with self._lock:
            self._stop_backend()
            self._spec=None;self._error="";self._taken=False;self._on_press=None
            return self.status()
    def active(self):
        with self._lock:return self._backend is not None
    def status(self):
        with self._lock:
            state=self._availability()
            return {"active":self._backend is not None,"hotkey":self._spec.text if self._spec else "","error":self._error,"taken":self._taken,"available":bool(state["available"]),"desktop":state["desktop"],"reason":state["reason"]}
_MANAGER=GlobalHotkey()
def start(hotkey_text,on_press):return _MANAGER.start(hotkey_text,on_press)
def stop():return _MANAGER.stop()
def status():return _MANAGER.status()
def active():return _MANAGER.active()
