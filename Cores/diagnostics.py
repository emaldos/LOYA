import json,os,platform,re,subprocess,sys,threading
from datetime import datetime,timezone
from Cores import gtk_messages as _gtk_messages
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKER_FILE="exit_trace.json"
TRACE_FILE="exit_trace.log"
CRASH_FILE="crash.log"
HEARTBEAT_SECONDS=60
KERNEL_TIMEOUT_SECONDS=2
MEMORY_HINT_RATIO=0.7
CRASH_TAIL_MAX=4000
TRACE_ROTATE_BYTES=512*1024
GTK_TAIL_LINES=20
KERNEL_LINES_MAX=10
WEBVIEW2_CLIENT="{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
OOM_PATTERN=re.compile(r"(?i)out of memory|oom[-_ ]?kill|killed process|oom_reaper|memory cgroup out of memory")
RECORD_KEYS=("app_version","python","os","os_build","machine","pywebview","gui","gtk","webkitgtk","webview2","session_type","desktop","wayland","x11","monitors","scales","memory_total_mb","memory_available_mb","swap_total_mb","swap_free_mb","cgroup_limit_mb","rss_mb")
WEB_PROCESS_REASONS={"crashed":"the page process crashed","exceeded-memory-limit":"the page process went over its memory limit","terminated-by-api":"the page process was ended by the app"}
_lock=threading.RLock()
_state={"dir":None,"pid":None}
def logs_dir():return _state["dir"] or os.path.join(ROOT,"Logs")
def _now():return datetime.now(timezone.utc)
def _iso(moment):return moment.astimezone(timezone.utc).isoformat(timespec="seconds")
def _parse(text):
    try:
        moment=datetime.fromisoformat(str(text or "").replace("Z","+00:00"))
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    except ValueError:return None
def _mb(value):
    try:return int(round(int(value)/(1024*1024)))
    except (TypeError,ValueError):return None
def _read(path):
    try:
        with open(path,"r",encoding="utf-8",errors="replace") as handle:return handle.read()
    except OSError:return ""
def _linux():return sys.platform.startswith("linux")
def _windows():return sys.platform.startswith("win")
def scrub(text):
    out=str(text or "")
    home=os.path.expanduser("~")
    if home and home not in ("~","/"):
        for variant in {home,home.replace("\\","/")}:out=out.replace(variant,"~")
    try:
        from Cores.Services import terminal_service as _terminal
        out=_terminal.scrub_known_secrets(_terminal.redact_secrets(out,keep_placeholders=True)[0])
    except Exception:pass
    return out
def _meminfo():
    found={}
    for line in _read("/proc/meminfo").splitlines():
        name,_sep,rest=line.partition(":")
        parts=rest.split()
        if parts and parts[0].isdigit():found[name.strip()]=int(parts[0])*1024
    return found
def _cgroup_limit():
    for path in ("/sys/fs/cgroup/memory.max","/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        text=_read(path).strip()
        if text.isdigit() and int(text)<(1<<60):return int(text)
    return None
def _linux_rss():
    for line in _read("/proc/self/status").splitlines():
        if line.startswith("VmRSS:"):
            parts=line.split()
            if len(parts)>1 and parts[1].isdigit():return int(parts[1])*1024
    return None
def _windows_memory():
    import ctypes
    from ctypes import wintypes
    class MemoryStatus(ctypes.Structure):
        _fields_=[("dwLength",wintypes.DWORD),("dwMemoryLoad",wintypes.DWORD),("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
    status=MemoryStatus()
    status.dwLength=ctypes.sizeof(MemoryStatus)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):return {}
    return {"total":status.ullTotalPhys,"available":status.ullAvailPhys,"swap_total":max(0,status.ullTotalPageFile-status.ullTotalPhys),"swap_free":min(max(0,status.ullTotalPageFile-status.ullTotalPhys),max(0,status.ullAvailPageFile-status.ullAvailPhys))}
def _windows_rss():
    import ctypes
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD),("PeakWorkingSetSize",ctypes.c_size_t),("WorkingSetSize",ctypes.c_size_t),("QuotaPeakPagedPoolUsage",ctypes.c_size_t),("QuotaPagedPoolUsage",ctypes.c_size_t),("QuotaPeakNonPagedPoolUsage",ctypes.c_size_t),("QuotaNonPagedPoolUsage",ctypes.c_size_t),("PagefileUsage",ctypes.c_size_t),("PeakPagefileUsage",ctypes.c_size_t)]
    counters=Counters()
    counters.cb=ctypes.sizeof(Counters)
    kernel=ctypes.WinDLL("kernel32")
    psapi=ctypes.WinDLL("psapi")
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(counters),counters.cb):return None
    return int(counters.WorkingSetSize)
def process_rss():
    try:return _linux_rss() if _linux() else _windows_rss() if _windows() else None
    except Exception:return None
def memory():
    out={"total":None,"available":None,"swap_total":None,"swap_free":None,"cgroup_limit":None}
    try:
        if _linux():
            info=_meminfo()
            out.update(total=info.get("MemTotal"),available=info.get("MemAvailable"),swap_total=info.get("SwapTotal"),swap_free=info.get("SwapFree"),cgroup_limit=_cgroup_limit())
        elif _windows():out.update(_windows_memory())
    except Exception:pass
    return out
def _package_version(name):
    try:
        from importlib import metadata
        return metadata.version(name)
    except Exception:return ""
def _gi_version(namespace,versions,reader):
    try:
        import gi
        required=gi.get_required_version(namespace)
        if not required:
            for version in versions:
                try:
                    gi.require_version(namespace,version)
                    break
                except ValueError:continue
        module=__import__("gi.repository",fromlist=[namespace])
        return reader(getattr(module,namespace))
    except Exception:return ""
def _triple(module):return f"{module.get_major_version()}.{module.get_minor_version()}.{module.get_micro_version()}"
def _webview2_version():
    try:
        import winreg
    except ImportError:return ""
    places=((winreg.HKEY_LOCAL_MACHINE,"SOFTWARE\\WOW6432Node\\Microsoft\\EdgeUpdate\\Clients\\"+WEBVIEW2_CLIENT),(winreg.HKEY_LOCAL_MACHINE,"SOFTWARE\\Microsoft\\EdgeUpdate\\Clients\\"+WEBVIEW2_CLIENT),(winreg.HKEY_CURRENT_USER,"Software\\Microsoft\\EdgeUpdate\\Clients\\"+WEBVIEW2_CLIENT))
    for hive,key in places:
        try:
            with winreg.OpenKey(hive,key) as handle:
                value=str(winreg.QueryValueEx(handle,"pv")[0] or "")
                if value and value!="0.0.0.0":return value
        except OSError:continue
    return ""
def _windows_displays():
    try:
        import ctypes
        count=int(ctypes.windll.user32.GetSystemMetrics(80))
        try:dpi=int(ctypes.windll.user32.GetDpiForSystem())
        except Exception:dpi=96
        return count,[round(dpi/96,2)]
    except Exception:return None,[]
def gdk_displays():
    try:
        from gi.repository import Gdk
        display=Gdk.Display.get_default()
        if display is None:return None,[]
        count=display.get_n_monitors()
        return count,[display.get_monitor(index).get_scale_factor() for index in range(count)]
    except Exception:return None,[]
def start_record(app_version="",now=None):
    mem=memory()
    record={"app_version":str(app_version or ""),"python":sys.version.split()[0],"os":platform.system()+" "+platform.release(),"os_build":platform.version() if _windows() else "","machine":platform.machine(),"pywebview":_package_version("pywebview"),"gui":os.environ.get("PYWEBVIEW_GUI","") or ("edgechromium" if _windows() else "gtk" if _linux() else ""),"gtk":"","webkitgtk":"","webview2":"","session_type":"","desktop":"","wayland":"","x11":"","monitors":None,"scales":[],"memory_total_mb":_mb(mem["total"]),"memory_available_mb":_mb(mem["available"]),"swap_total_mb":_mb(mem["swap_total"]),"swap_free_mb":_mb(mem["swap_free"]),"cgroup_limit_mb":_mb(mem["cgroup_limit"]),"rss_mb":_mb(process_rss())}
    if _linux():
        record["gtk"]=_gi_version("Gtk",("3.0",),_triple)
        record["webkitgtk"]=_gi_version("WebKit2",("4.1","4.0"),_triple)
        record["session_type"]=os.environ.get("XDG_SESSION_TYPE","")[:40]
        record["desktop"]=os.environ.get("XDG_CURRENT_DESKTOP","")[:80]
        record["wayland"]="yes" if os.environ.get("WAYLAND_DISPLAY") else "no"
        record["x11"]="yes" if os.environ.get("DISPLAY") else "no"
        record["monitors"],record["scales"]=gdk_displays()
    elif _windows():
        record["webview2"]=_webview2_version()
        record["monitors"],record["scales"]=_windows_displays()
    return {key:record.get(key) for key in RECORD_KEYS}
def record_line(record):
    parts=[]
    for key in RECORD_KEYS:
        value=record.get(key)
        if value in (None,"",[]):continue
        parts.append(key+"="+(",".join(str(item) for item in value) if isinstance(value,list) else str(value)))
    return "Start record: "+" ".join(parts)
def _marker_path(directory=None):return os.path.join(directory or logs_dir(),MARKER_FILE)
def read_marker(directory=None):
    try:found=json.loads(_read(_marker_path(directory)) or "null")
    except ValueError:return None
    return found if isinstance(found,dict) else None
def write_marker(marker,directory=None):
    path=_marker_path(directory)
    with _lock:
        try:
            os.makedirs(os.path.dirname(path),exist_ok=True)
            temporary=path+".tmp"
            with open(temporary,"w",encoding="utf-8") as handle:json.dump(marker,handle,ensure_ascii=False)
            os.replace(temporary,path)
            return True
        except OSError:return False
def update_marker(changes,directory=None):
    with _lock:
        marker=read_marker(directory)
        if marker is None:return None
        marker.update(changes)
        write_marker(marker,directory)
        return marker
def crash_tail(directory,pid):
    text=_read(os.path.join(directory,CRASH_FILE))
    marker=f"PID {pid} started ==="
    at=text.rfind(marker)
    if at<0:return ""
    body=text[at+len(marker):]
    following=body.find("\n=== ")
    if following>=0:body=body[:following]
    return body.strip()[-CRASH_TAIL_MAX:]
def kernel_lines(pid,since=None,runner=None,linux=None):
    if not (_linux() if linux is None else linux):return {"lines":[],"source":"","note":"Kernel logs are only read on Linux."}
    runner=runner or subprocess.run
    since_text=since.astimezone().strftime("%Y-%m-%d %H:%M:%S") if isinstance(since,datetime) else "-1d"
    notes=[]
    pid_pattern=re.compile(r"\b%d\b"%int(pid))
    for argv in (["dmesg"],["journalctl","-k","--no-pager","-q","--since",since_text]):
        try:done=runner(argv,capture_output=True,text=True,timeout=KERNEL_TIMEOUT_SECONDS)
        except FileNotFoundError:
            notes.append(argv[0]+" is not installed")
            continue
        except subprocess.TimeoutExpired:
            notes.append(argv[0]+" timed out")
            continue
        except OSError as error:
            notes.append(argv[0]+" failed ("+str(error)[:80]+")")
            continue
        if done.returncode!=0:
            notes.append(argv[0]+" is not readable without root")
            continue
        lines=[line.strip() for line in str(done.stdout or "").splitlines() if OOM_PATTERN.search(line) and pid_pattern.search(line)]
        return {"lines":lines[-KERNEL_LINES_MAX:],"source":argv[0],"note":"" if lines else "No out of memory line for this process."}
    return {"lines":[],"source":"","note":"; ".join(notes) or "The kernel log is not readable."}
def memory_hint(rss,record):
    record=record if isinstance(record,dict) else {}
    limits=[(value,label) for value,label in ((record.get("cgroup_limit_mb"),"cgroup memory limit"),(record.get("memory_total_mb"),"memory")) if isinstance(value,(int,float)) and value>0]
    if not limits or not isinstance(rss,(int,float)) or rss<=0:return ""
    limit,label=min(limits)
    rss_mb=rss/(1024*1024)
    if rss_mb<=MEMORY_HINT_RATIO*limit:return ""
    return "The last heartbeat used %d MB, %d%% of the %d MB %s: the system may have stopped LOYA for memory."%(round(rss_mb),round(100*rss_mb/limit),limit,label)
def build_unexplained(previous,directory,runner=None,linux=None):
    pid=int(previous.get("pid") or 0)
    started=_parse(previous.get("started_at"))
    kernel=kernel_lines(pid,started,runner,linux) if pid else {"lines":[],"source":"","note":""}
    hint=memory_hint(previous.get("rss"),previous.get("record"))
    entry={"detected_at":_iso(_now()),"pid":pid,"started_at":previous.get("started_at") or "","version":previous.get("version") or "","last_heartbeat":previous.get("last_heartbeat") or "","last_rss_mb":_mb(previous.get("rss")),"threads":previous.get("threads"),"terminals":previous.get("terminals"),"webkit_rss_mb":_mb(previous.get("webkit_rss")),"web_process":previous.get("web_process"),"crash_tail":scrub(crash_tail(directory,pid)) if pid else "","gtk_tail":[scrub(line) for line in _gtk_messages.tail_for_pid(os.path.join(directory,_gtk_messages.FILE_NAME),pid,GTK_TAIL_LINES)] if pid else [],"kernel":{"lines":[scrub(line) for line in kernel["lines"]],"source":kernel["source"],"note":kernel["note"]},"oom":bool(kernel["lines"]),"memory_hint":hint}
    return entry
def append_trace(entry,directory):
    path=os.path.join(directory,TRACE_FILE)
    try:
        if os.path.getsize(path)>TRACE_ROTATE_BYTES:os.replace(path,path+".1")
    except OSError:pass
    try:
        with open(path,"a",encoding="utf-8") as handle:handle.write(json.dumps(entry,ensure_ascii=False)+"\n")
        return True
    except OSError:return False
def last_unexplained(directory=None):
    lines=[line for line in _read(os.path.join(directory or logs_dir(),TRACE_FILE)).splitlines() if line.strip()]
    for line in reversed(lines):
        try:found=json.loads(line)
        except ValueError:continue
        if isinstance(found,dict):return found
    return None
def _short(entry):
    if not entry:return ""
    bits=["started "+str(entry.get("started_at") or "?")]
    if entry.get("last_heartbeat"):bits.append("last heartbeat "+str(entry["last_heartbeat"]))
    if entry.get("last_rss_mb") is not None:bits.append(str(entry["last_rss_mb"])+" MB")
    if entry.get("oom"):bits.append("killed for memory (kernel log)")
    elif entry.get("memory_hint"):bits.append("memory was high")
    if entry.get("crash_tail"):bits.append("native stack in crash.log")
    return ", ".join(bits)
def begin(app_version="",log=None,directory=None,pid=None,now=None,runner=None,linux=None,printer=print):
    directory=directory or logs_dir()
    _state["dir"]=directory
    pid=os.getpid() if pid is None else int(pid)
    _state["pid"]=pid
    try:os.makedirs(directory,exist_ok=True)
    except OSError:pass
    previous=read_marker(directory)
    unexplained=None
    if previous and previous.get("clean") is False and int(previous.get("pid") or 0)!=pid:
        unexplained=build_unexplained(previous,directory,runner,linux)
        append_trace(unexplained,directory)
    notice={"detected_at":unexplained["detected_at"],"summary":_short(unexplained),"oom":unexplained["oom"],"memory_hint":unexplained["memory_hint"]} if unexplained else (previous.get("notice") if previous and previous.get("clean") else None)
    record=start_record(app_version,now)
    marker={"pid":pid,"started_at":_iso(now or _now()),"clean":False,"reason":"","ended_at":"","version":str(app_version or ""),"record":record,"last_heartbeat":"","rss":None,"threads":None,"terminals":None,"webkit_rss":None,"web_process":None,"notice":notice}
    write_marker(marker,directory)
    line=record_line(record)
    try:printer(line,flush=True)
    except Exception:pass
    if log is not None:
        try:
            log("[*]",line)
            if unexplained:log("[!]","The last run ended without a clean exit: "+_short(unexplained)+". Details in Logs/exit_trace.log")
        except Exception:pass
    return {"record":record,"unexplained":unexplained,"line":line}
def heartbeat(extra=None,directory=None,now=None):
    changes={"last_heartbeat":_iso(now or _now()),"rss":process_rss(),"threads":threading.active_count()}
    if isinstance(extra,dict):changes.update({key:extra[key] for key in ("terminals","webkit_rss") if key in extra})
    return update_marker(changes,directory)
def _heartbeat_extra():
    out={}
    try:
        from Cores.Services import terminal_service as _terminal
        out["terminals"]=len(getattr(_terminal,"_sessions",{}) or {})
    except Exception:pass
    out["webkit_rss"]=webkit_process_rss()
    return out
def webkit_process_rss():
    if not _linux():return None
    total=0
    own=str(os.getpid())
    try:names=os.listdir("/proc")
    except OSError:return None
    for name in names:
        if not name.isdigit():continue
        status=_read(f"/proc/{name}/status")
        if "WebKitWebProces" not in status.split("\n",1)[0]:continue
        parent=re.search(r"^PPid:\s*(\d+)",status,re.M)
        if not parent or parent.group(1)!=own:continue
        found=re.search(r"^VmRSS:\s*(\d+)",status,re.M)
        if found:total+=int(found.group(1))*1024
    return total or None
def start_heartbeat(stop_event,extra=None,interval=HEARTBEAT_SECONDS):
    source=extra or _heartbeat_extra
    def loop():
        while True:
            try:heartbeat(source())
            except Exception:pass
            if stop_event.wait(interval):return
    thread=threading.Thread(target=loop,name="loya-heartbeat",daemon=True)
    thread.start()
    return thread
def mark_clean(reason,directory=None,now=None,keep=False):
    if keep:
        current=read_marker(directory)
        if current and current.get("clean"):return current
    return update_marker({"clean":True,"reason":str(reason or "closed")[:80],"ended_at":_iso(now or _now())},directory)
def dismiss_notice(directory=None):
    update_marker({"notice":None},directory)
    return True
def note_web_process(reason,directory=None,now=None):
    nick=str(reason or "").strip().lower().replace("_","-")
    event={"reason":nick,"text":WEB_PROCESS_REASONS.get(nick,"the page process stopped ("+nick+")"),"at":_iso(now or _now())}
    update_marker({"web_process":event},directory)
    return event
def _reason_nick(reason):
    nick=getattr(reason,"value_nick",None)
    if nick:return str(nick)
    text=str(reason or "")
    match=re.search(r"(CRASHED|EXCEEDED_MEMORY_LIMIT|TERMINATED_BY_API)",text.upper())
    return match.group(1).lower().replace("_","-") if match else text.lower()
def watch_web_process(log=None,reload_page=True):
    if _windows():return _watch_webview2(log)
    if not _linux():return "not needed"
    try:
        from gi.repository import GLib
        from webview.platforms.gtk import BrowserView
    except Exception as error:return f"unavailable ({error})"
    state={"tries":0}
    def on_terminated(widget,reason):
        event=note_web_process(_reason_nick(reason))
        if log is not None:log("[!]","WebKit web process ended: "+event["text"])
        if reload_page:
            def reload():
                try:widget.reload()
                except Exception:pass
                return False
            GLib.timeout_add(500,reload)
    def attach():
        state["tries"]+=1
        views=list(BrowserView.instances.values())
        if not views:return state["tries"]<40
        for view in views:
            widget=getattr(view,"webview",None)
            if widget is None or getattr(view,"_loya_web_process_watch",False):continue
            try:
                widget.connect("web-process-terminated",on_terminated)
                view._loya_web_process_watch=True
            except Exception as error:
                if log is not None:log("[-]",f"WebKit web process watch not added ({error})")
        return False
    GLib.timeout_add(200,attach)
    return "scheduled on the GTK main loop"
def _watch_webview2(log=None):
    try:
        from webview.platforms.winforms import BrowserView
    except Exception as error:return f"unavailable ({error})"
    def on_failed(_sender,arguments):
        kind=str(getattr(arguments,"ProcessFailedKind","") or "failed")
        event=note_web_process(kind)
        if log is not None:log("[!]","WebView2 process failed: "+event["text"])
    attached=0
    for form in list(getattr(BrowserView,"instances",{}).values()):
        try:
            core=form.browser.webview.CoreWebView2
            core.ProcessFailed+=on_failed
            attached+=1
        except Exception:continue
    return f"watching {attached} view(s)" if attached else "not exposed by pywebview"
def install_signal_logging(log=None,on_close=None,crash_file=None):
    import faulthandler,signal
    done=[]
    if crash_file is not None and hasattr(signal,"SIGUSR1"):
        try:
            faulthandler.register(signal.SIGUSR1,file=crash_file,all_threads=True)
            done.append("SIGUSR1 stack dump")
        except Exception:pass
    previous=sys.unraisablehook
    def unraisable(details):
        try:
            if log is not None:log("[!]","Unraisable error: "+scrub(str(getattr(details,"exc_value","") or getattr(details,"err_msg","")))[:500])
        except Exception:pass
        try:previous(details)
        except Exception:pass
    sys.unraisablehook=unraisable
    done.append("unraisable hook")
    if _linux():
        try:
            from gi.repository import GLib
            add=_unix_signal_add()
            for number,name in ((signal.SIGHUP,"SIGHUP"),(signal.SIGINT,"SIGINT")):
                add(GLib.PRIORITY_HIGH,number,_signal_handler(name,log,on_close))
                done.append(name)
        except Exception as error:
            if log is not None:log("[-]",f"Signal logging not installed ({error})")
    return ", ".join(done)
def _unix_signal_add():
    import gi
    try:
        gi.require_version("GLibUnix","2.0")
        from gi.repository import GLibUnix
        return GLibUnix.signal_add
    except (ImportError,ValueError,AttributeError):
        from gi.repository import GLib
        return GLib.unix_signal_add
def _signal_handler(name,log,on_close):
    def handler(*_arguments):
        if log is not None:log("[*]",name+" received, closing")
        mark_clean(name)
        if on_close is not None:threading.Thread(target=on_close,name="loya-signal-close",daemon=True).start()
        return False
    return handler
def install_gtk_capture(log=None):
    if not _linux():return None
    try:
        capture=_gtk_messages.install(logs_dir(),scrub)
        if log is not None:log("[+]","GTK message capture installed")
        return capture
    except Exception as error:
        if log is not None:log("[-]",f"GTK message capture not installed ({error})")
        return None
def log_displays_later(log):
    if not _linux() or log is None:return "not needed"
    try:from gi.repository import GLib
    except Exception as error:return f"unavailable ({error})"
    def report():
        count,scales=gdk_displays()
        if count is not None:
            update_marker({"record":dict((read_marker() or {}).get("record") or {},monitors=count,scales=scales)})
            log("[*]",f"Displays: {count} monitor(s), scale "+(",".join(str(item) for item in scales) or "?"))
        return False
    GLib.idle_add(report)
    return "scheduled"
def summary(directory=None):
    directory=directory or logs_dir()
    marker=read_marker(directory) or {}
    last=last_unexplained(directory)
    return {"start_record":marker.get("record") or {},"started_at":marker.get("started_at") or "","version":marker.get("version") or "","last_unexplained":_public_entry(last),"notice":marker.get("notice"),"web_process":marker.get("web_process"),"logs_dir":scrub(directory)}
def _public_entry(entry):
    if not entry:return None
    out={key:entry.get(key) for key in ("detected_at","pid","started_at","version","last_heartbeat","last_rss_mb","threads","terminals","webkit_rss_mb","oom","memory_hint","web_process")}
    out["kernel"]=entry.get("kernel") or {}
    out["crash_tail"]=scrub(entry.get("crash_tail") or "")
    out["gtk_tail"]=[scrub(line) for line in entry.get("gtk_tail") or []]
    out["summary"]=_short(entry)
    return out
def report_text(directory=None,record=None):
    data=summary(directory)
    start=data["start_record"] or record or {}
    lines=["LOYA NG diagnostics","Last start: "+(data["started_at"] or "unknown"),record_line(start)]
    if data["web_process"]:lines.append("Page process: "+str(data["web_process"].get("text"))+" at "+str(data["web_process"].get("at")))
    last=data["last_unexplained"]
    if not last:lines.append("No unexplained exit recorded.")
    else:
        lines.append("Last unexplained exit: "+last["summary"])
        if last.get("memory_hint"):lines.append("Memory: "+last["memory_hint"])
        kernel=last.get("kernel") or {}
        if kernel.get("lines"):lines+=["Kernel ("+str(kernel.get("source"))+"):"]+["  "+line for line in kernel["lines"]]
        elif kernel.get("note"):lines.append("Kernel log: "+str(kernel["note"]))
        if last.get("gtk_tail"):lines+=["GTK messages:"]+["  "+line for line in last["gtk_tail"]]
        if last.get("crash_tail"):lines+=["crash.log:"]+["  "+line for line in last["crash_tail"].splitlines()[-40:]]
    return scrub("\n".join(lines))
def open_logs(directory=None,opener=None):
    directory=directory or logs_dir()
    os.makedirs(directory,exist_ok=True)
    if opener is not None:return opener(directory)
    if _windows():
        os.startfile(directory)
        return True
    command=["open",directory] if sys.platform=="darwin" else ["xdg-open",directory]
    subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
    return True
