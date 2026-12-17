import platform,re,shutil,subprocess,uuid
_IS_WINDOWS=platform.system()=="Windows"
LOYA_PREFIX="loya_"
_NAME_RX=re.compile(r"[^A-Za-z0-9_-]+")
_LIST_FORMAT="#{session_name}\t#{session_windows}\t#{session_created}\t#{session_attached}"
_RUN_TIMEOUT=8
def _terminal():
    from Cores.Services import terminal_service as _terminal_service
    return _terminal_service
def enabled():
    try:return bool(_terminal().get_settings().get("tmux_enabled"))
    except Exception:return False
def set_enabled(value=False):
    return _terminal().set_tmux_enabled(bool(value))
def _wsl_distros():
    try:return _terminal().list_wsl_distros()
    except Exception:return []
def _run(argv,**keywords):
    extra={"creationflags":subprocess.CREATE_NO_WINDOW} if _IS_WINDOWS else {}
    return subprocess.run(argv,capture_output=True,text=True,timeout=_RUN_TIMEOUT,**extra,**keywords)
def _tmux_distro():
    for distro in _wsl_distros():
        try:
            result=_run(["wsl.exe","-d",distro,"tmux","-V"])
            if result.returncode==0 and "tmux" in (result.stdout or "").lower():return distro
        except Exception:continue
    return ""
def _tmux_argv(distro=""):
    if _IS_WINDOWS:return ["wsl.exe","-d",distro,"tmux"] if distro else []
    path=shutil.which("tmux")
    return [path] if path else []
def tmux_available():
    if _IS_WINDOWS:
        distros=_wsl_distros()
        if not distros:return {"platform":"windows","supported":False,"available":False,"distro":"","reason":"Persistent sessions need tmux in WSL. Install WSL with a Linux distribution, then tmux inside it."}
        distro=_tmux_distro()
        if not distro:return {"platform":"windows","supported":True,"available":False,"distro":"","reason":"tmux was not found in your WSL distribution. Install it there (for example: sudo apt install tmux)."}
        return {"platform":"windows","supported":True,"available":True,"distro":distro,"reason":""}
    path=shutil.which("tmux")
    if not path:return {"platform":"linux","supported":True,"available":False,"distro":"","reason":"tmux was not found. Install it with your package manager (for example: sudo apt install tmux)."}
    return {"platform":"linux","supported":True,"available":True,"distro":"","reason":""}
def _require_available():
    info=tmux_available()
    if not info["available"]:raise ValueError(info["reason"] or "tmux is not available.")
    return info
def _base_argv(info):
    argv=_tmux_argv(info.get("distro",""))
    if not argv:raise ValueError("tmux is not available.")
    return argv
def is_loya_session(name):
    return str(name or "").startswith(LOYA_PREFIX)
def _session_name(label):
    safe=_NAME_RX.sub("_",str(label or "").strip()).strip("_")[:24]
    return LOYA_PREFIX+(safe+"_" if safe else "")+uuid.uuid4().hex[:6]
def list_sessions():
    info=tmux_available()
    if not info["available"]:return []
    argv=_tmux_argv(info.get("distro",""))
    if not argv:return []
    try:result=_run(argv+["list-sessions","-F",_LIST_FORMAT])
    except Exception:return []
    if result.returncode!=0:return []
    sessions=[]
    for line in (result.stdout or "").splitlines():
        parts=line.split("\t")
        if len(parts)<4 or not is_loya_session(parts[0]):continue
        try:windows=int(parts[1])
        except ValueError:windows=0
        sessions.append({"name":parts[0],"windows":windows,"created":parts[2],"attached":parts[3]!="0"})
    return sessions
def _session_exists(info,name):
    argv=_base_argv(info)
    try:return _run(argv+["has-session","-t",name]).returncode==0
    except Exception:return False
def attach_command(name):
    info=_require_available()
    if not is_loya_session(name):raise ValueError("That is not a LOYA persistent session.")
    if not _session_exists(info,name):raise ValueError("That session is no longer running.")
    return _base_argv(info)+["attach","-t",name]
def start_persistent(label="",shell_id=""):
    if not enabled():raise ValueError("Persistent sessions are off. Turn them on in Settings.")
    info=_require_available()
    terminal=_terminal()
    name=_session_name(label)
    argv=_base_argv(info)
    try:created=_run(argv+["new-session","-d","-s",name])
    except Exception as error:raise ValueError("tmux could not start the session: "+str(error)) from None
    if created.returncode!=0:raise ValueError("tmux could not start the session: "+(created.stderr or created.stdout or "unknown error").strip()[:200])
    session_id=terminal.create_process_session(argv+["attach","-t",name],label=(str(label or "").strip() or "tmux")+" (persistent)",shell_id=shell_id or "tmux",emulator=True)
    return {"session_id":session_id,"name":name,"label":str(label or "").strip() or name}
def reattach(name):
    terminal=_terminal()
    argv=attach_command(name)
    session_id=terminal.create_process_session(argv,label=name[len(LOYA_PREFIX):].rstrip("_") or "tmux",shell_id="tmux",emulator=True)
    return {"session_id":session_id,"name":name}
def kill_session(name):
    info=_require_available()
    if not is_loya_session(name):raise ValueError("Only LOYA persistent sessions can be stopped here.")
    argv=_base_argv(info)
    try:result=_run(argv+["kill-session","-t",name])
    except Exception as error:raise ValueError("tmux could not stop the session: "+str(error)) from None
    return result.returncode==0
def state():
    info=tmux_available()
    return {"enabled":enabled(),"info":info,"sessions":list_sessions() if info["available"] else []}
