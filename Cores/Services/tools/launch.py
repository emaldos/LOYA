import json,os,re,shlex,shutil,subprocess,threading,time
from Cores import elements as _elements
from Cores.hidden_process import hidden_process_flags
from Cores.Services.tools import model as _model
from Cores.Services.tools import registry as _registry
_IS_WINDOWS=os.name=="nt"
DISTRO="kali-linux"
KALI_SHELL_ID="wsl:"+DISTRO
LINUX_SHELL_ID="shell"
GUI_PROBE_SCRIPT='test -n "$WAYLAND_DISPLAY$DISPLAY"'
PRESENCE_SCRIPT='command -v -- "$1"'
PRESENCE_CACHE_SECONDS=600
PROBE_TIMEOUT=30
EXIT_WAIT_SECONDS=1.2
EXIT_POLL_SECONDS=0.05
KALI_MISSING="Kali tools need Kali Linux on WSL. Set it up in Settings > Extensions > Kali Linux on WSL."
WSL_MISSING="Kali tools need WSL with Kali Linux. Install WSL, then set up Kali in Settings > Extensions > Kali Linux on WSL."
GUI_REASON="Linux GUI apps need WSLg (Windows 11 with WSL 2). Update WSL with wsl --update."
LINUX_GUI_REASON="No desktop session was found: DISPLAY and WAYLAND_DISPLAY are empty."
ROOT_PROMPT_PROGRAM="pkexec"
ROOT_DISPLAY_KEYS=("DISPLAY","WAYLAND_DISPLAY","XAUTHORITY","XDG_RUNTIME_DIR")
AT_LINE_RX=re.compile(r"^\s*@([A-Za-z0-9][A-Za-z0-9_.-]{0,31})(?=\s|$)")
CHECK_ORDER=("platform","kali_missing","gui_unsupported","needs_root_gui","not_installed")
CLI_CHECKS=("platform","kali_missing","not_installed")
POWERSHELL_QUOTES=("'","‘","’","‚","‛")
SHELL_LABELS={"cmd":"CMD","powershell":"PowerShell","pwsh":"PowerShell 7","bash":"Bash","zsh":"Zsh",KALI_SHELL_ID:"Kali Linux (WSL)"}
_STATE={"gui":None,"gui_reason":"","presence":{}}
_LOCK=threading.Lock()
class ToolError(ValueError):
    def __init__(self,code,message,install_command="",staged="",confirm=""):
        self.code=code
        self.message=message
        self.install_command=install_command
        self.staged=staged
        self.confirm=confirm
        super().__init__(self.__str__())
    def payload(self):return {"code":self.code,"message":self.message,"install_command":self.install_command,"staged":self.staged,"confirm":self.confirm}
    def __str__(self):return "tool_error: "+json.dumps(self.payload(),ensure_ascii=False)
def platform():return "windows" if _IS_WINDOWS else "linux"
def _child_env():
    environment={key:value for key,value in os.environ.items() if not key.upper().startswith("LOYA_")}
    if "WSLENV" in environment:environment["WSLENV"]=":".join(part for part in environment["WSLENV"].split(":") if part and not part.upper().startswith("LOYA_"))
    if _IS_WINDOWS:environment["WSL_UTF8"]="1"
    return environment
def _decode(raw):
    text=(raw or b"").decode("utf-8",errors="replace") if isinstance(raw,bytes) else str(raw or "")
    return text.replace("\x00","").lstrip("﻿")
def _run(argv,timeout):
    try:result=subprocess.run(list(argv),stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,creationflags=hidden_process_flags(),env=_child_env())
    except subprocess.TimeoutExpired:return None,"timed out"
    except OSError as error:return None,str(error)
    return result.returncode,_decode(result.stdout)
def distro_of(view):return str((view or {}).get("distro") or DISTRO)
def _wsl_argv(*command,distro=DISTRO):return ["wsl.exe","-d",distro,"--exec",*command]
def kali_shell_id(view,environment_state):
    if environment_state.get("platform")=="windows":return "wsl:"+distro_of(view)
    return (environment_state.get("kali") or {}).get("shell_id") or LINUX_SHELL_ID
def environment(refresh=False):
    from Cores.Services import terminal_service as _terminal
    if refresh:
        with _LOCK:
            _STATE["gui"]=None;_STATE["gui_reason"]="";_STATE["presence"].clear()
        if _IS_WINDOWS:_terminal.refresh_wsl_distros()
    if not _IS_WINDOWS:
        gui=bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
        return {"platform":"linux","kali":{"available":True,"reason":"","shell_id":LINUX_SHELL_ID,"setup_finished":True,"gui":gui,"gui_reason":"" if gui else LINUX_GUI_REASON},"windows":{"available":False}}
    distros=_terminal.list_wsl_distros()
    available=DISTRO in distros
    reason="" if available else (KALI_MISSING if distros or shutil.which("wsl.exe") else WSL_MISSING)
    try:
        from Cores.Services import wsl_kali_service as _wsl_kali
        setup_finished=bool(available and _wsl_kali.is_ready_for_sessions())
    except Exception:setup_finished=False
    with _LOCK:gui,gui_reason=_STATE["gui"],_STATE["gui_reason"]
    return {"platform":"windows","kali":{"available":available,"reason":reason,"shell_id":KALI_SHELL_ID,"setup_finished":setup_finished,"gui":gui,"gui_reason":gui_reason},"windows":{"available":True},"distros":list(distros)}
def probe_gui(refresh=False):
    if not _IS_WINDOWS:return environment()["kali"]["gui"]
    with _LOCK:
        if _STATE["gui"] is not None and not refresh:return _STATE["gui"]
    code,_output=_run(_wsl_argv("sh","-c",GUI_PROBE_SCRIPT),PROBE_TIMEOUT)
    result=True if code==0 else (False if code==1 else None)
    with _LOCK:
        _STATE["gui"]=result
        _STATE["gui_reason"]=GUI_REASON if result is False else ""
    return result
def install_command(view):
    package=str(view.get("package") or "")
    return "sudo apt install "+package if view.get("target")=="kali" and package else ""
def shell_family(shell_id):
    shell=str(shell_id or "").strip().lower()
    if shell=="cmd":return "cmd"
    if shell in ("powershell","pwsh"):return "powershell"
    return "posix"
def _is_path(binary):return "/" in binary or "\\" in binary
def quote_binary(binary,family):
    binary=str(binary or "")
    if family=="powershell":
        if not _is_path(binary):return binary
        for quote in POWERSHELL_QUOTES:binary=binary.replace(quote,quote+quote)
        return "& '"+binary+"'"
    if family=="cmd":return '"'+binary+'"' if _is_path(binary) else binary
    return shlex.quote(binary)
def root_gui_supported(view,environment_state):
    if view.get("target")!="kali":return False
    if environment_state.get("platform")=="windows":return True
    return shutil.which(ROOT_PROMPT_PROGRAM) is not None
def _distro_missing(view,environment_state):
    distro=distro_of(view)
    if environment_state.get("platform")!="windows" or distro==DISTRO:return None
    if distro in (environment_state.get("distros") or []):return None
    return ToolError("kali_missing","This tool runs in the WSL distro %s, which is not installed. Install it with wsl --install -d %s, or pick another distro in the tool."%(distro,distro))
def _check(view,environment_state,codes,as_root=False):
    name=view.get("name") or "This tool"
    target=view.get("target");kind=view.get("kind")
    kali=environment_state.get("kali") or {}
    if "platform" in codes and target=="windows" and environment_state.get("platform")!="windows":return ToolError("platform","This tool runs on Windows only.")
    if "kali_missing" in codes and target=="kali":
        if distro_of(view)==DISTRO and not kali.get("available"):return ToolError("kali_missing",kali.get("reason") or KALI_MISSING)
        missing=_distro_missing(view,environment_state)
        if missing:return missing
    if "gui_unsupported" in codes and kind=="gui" and target=="kali" and kali.get("gui") is False:return ToolError("gui_unsupported",kali.get("gui_reason") or GUI_REASON)
    if "needs_root_gui" in codes and kind=="gui" and view.get("needs_root") and not (as_root and root_gui_supported(view,environment_state)):
        if target=="kali":
            confirm="root" if root_gui_supported(view,environment_state) else ""
            how="start it as root after you confirm, or type it in a Kali terminal and run it with sudo" if confirm else "type it in a Kali terminal and run it with sudo"
            return ToolError("needs_root_gui","%s needs root. LOYA NG starts GUI tools as root only after you confirm: %s."%(name,how),staged="sudo "+quote_binary(view.get("binary"),"posix"),confirm=confirm)
        return ToolError("needs_root_gui","%s needs administrator rights. LOYA NG does not start programs as administrator."%name)
    if "not_installed" in codes and view.get("installed") is False:return _not_installed(view)
    return None
def _not_installed(view):
    name=view.get("name") or "This tool"
    command=install_command(view)
    if view.get("target")=="windows":return ToolError("not_installed","%s was not found on this computer."%name)
    return ToolError("not_installed","%s is not installed in Kali."%name,install_command=command,staged=command)
def availability(view,environment_state,as_root=False):return _check(view,environment_state,CHECK_ORDER,as_root)
def default_windows_shell():
    if not _IS_WINDOWS:return ""
    from Cores.Services import terminal_service as _terminal
    shells=[shell["id"] for shell in _terminal.list_shells() if not str(shell.get("id","")).startswith("wsl:")]
    return shells[0] if shells else "powershell"
def own_shell(view,environment_state):
    if view.get("target")=="windows":return default_windows_shell()
    return kali_shell_id(view,environment_state)
def shell_label(shell_id):
    if shell_id in SHELL_LABELS:return SHELL_LABELS[shell_id]
    if shell_id==LINUX_SHELL_ID:
        login=os.path.basename(os.environ.get("SHELL","/bin/bash")) or "shell"
        return login[:1].upper()+login[1:]+" (login)"
    if shell_id.startswith("wsl:"):return shell_id[4:]+" (WSL)"
    return shell_id
def _arguments_text(arguments):
    text=str(arguments or "")
    if any(character in text for character in "\x00\r\n"):raise ValueError("The arguments must fit on one line.")
    if len(text)>_model.ARGUMENTS_MAX:raise ValueError("The arguments are longer than %d characters."%_model.ARGUMENTS_MAX)
    return text.strip()
def _unresolved(texts):
    keys=[]
    for text in texts:
        for span in _elements.parse(text):
            if span["kind"] in ("element","forced") and span["key"] not in keys:keys.append(span["key"])
    return keys
def _cd_prefix(working_dir):
    if working_dir=="~":return "cd ~ && "
    if working_dir.startswith("~/"):return "cd -- ~/"+shlex.quote(working_dir[2:])+" && "
    return "cd -- "+shlex.quote(working_dir)+" && "
def _existing_dir(path):
    expanded=os.path.expanduser(path) if path else ""
    return expanded if expanded and os.path.isdir(expanded) else ""
def cli_plan(tool_id,arguments=None,shell_id=""):
    from Cores.Services.tools import store as _store
    view=_store.get(tool_id)
    environment_state=environment()
    error=_check(view,environment_state,CLI_CHECKS)
    if error:raise error
    template=(view.get("arguments") or "") if arguments is None else _arguments_text(arguments)
    shell=str(shell_id or "").strip() or own_shell(view,environment_state)
    line=("sudo " if view.get("needs_root") and view.get("target")=="kali" else "")+quote_binary(view["binary"],shell_family(shell))+(" "+template if template.strip() else "")
    cwd=""
    working_dir=view.get("working_dir") or ""
    if working_dir:
        if environment_state["platform"]=="windows" and view.get("target")=="kali":line=_cd_prefix(working_dir)+line
        else:cwd=os.path.expanduser(working_dir)
    elif environment_state["platform"]=="linux" and view.get("target")=="kali":cwd=os.path.expanduser("~")
    plan={"tool_id":view["id"],"shell_id":shell,"shell_label":shell_label(shell),"line":line,"cwd":cwd,"name":view["name"],"terminal_mode":view.get("terminal_mode") or "line","unresolved":_unresolved([line])}
    return _registry.before_launch(view,plan)
def _value_text(key,value):
    if isinstance(value,(list,tuple)):text=" ".join(str(item) for item in value if item is not None)
    elif isinstance(value,(str,int,float)) and not isinstance(value,bool):text=str(value)
    else:return None
    if any(character in text for character in "\x00\r\n"):raise ValueError("The value of {%s} has a line break or a NUL character."%key)
    return text
def fill_arguments(template,values):
    text=_arguments_text(template)
    table={}
    for key,value in (values.items() if isinstance(values,dict) else []):
        filled=_value_text(key,value)
        if filled is not None:table[str(key).lower()]=filled
    try:tokens=shlex.split(text,posix=True)
    except ValueError:raise ValueError("The arguments have a quote that is not closed.")
    lookup=lambda key:table.get(str(key).lower())
    return [_elements.fill(token,lookup) for token in tokens]
def resolve_windows_exe(binary):
    binary=str(binary or "")
    if _model.WINDOWS_PATH_RX.match(binary):return binary if binary.lower().endswith(".exe") and os.path.isfile(binary) else None
    if not _model.BINARY_NAME_RX.match(binary):return None
    name=binary if binary.lower().endswith(".exe") else binary+".exe"
    for folder in os.environ.get("PATH","").split(os.pathsep):
        folder=folder.strip().strip('"')
        if not folder:continue
        candidate=os.path.join(folder,name)
        if os.path.isfile(candidate):return candidate
    return None
def _root_display_env():return ["%s=%s"%(key,os.environ[key]) for key in ROOT_DISPLAY_KEYS if os.environ.get(key) and not any(character in os.environ[key] for character in "\x00\r\n")]
def gui_argv(view,values,arguments=None,env=None,as_root=False):
    environment_state=env or environment()
    name=view.get("name") or "This tool"
    template=(view.get("arguments") or "") if arguments is None else arguments
    args=fill_arguments(template,values)
    left=_unresolved(args)
    if left:raise ToolError("unresolved","Fill %s before you start %s."%(", ".join("{"+key+"}" for key in left),name))
    binary=view["binary"]
    working_dir=view.get("working_dir") or ""
    if view.get("target")=="windows":
        if environment_state["platform"]!="windows":raise ToolError("platform","This tool runs on Windows only.")
        program=resolve_windows_exe(binary)
        if not program:raise _not_installed(view)
        return [program,*args],_existing_dir(working_dir) or os.path.dirname(program)
    if environment_state["platform"]=="windows":return ["wsl.exe","-d",distro_of(view)]+(["-u","root"] if as_root else [])+["--cd",working_dir or "~","--exec",binary,*args],None
    program=binary if binary.startswith("/") else shutil.which(binary)
    if not program:raise _not_installed(view)
    cwd=_existing_dir(working_dir) or os.path.expanduser("~")
    if as_root:
        prompt=shutil.which(ROOT_PROMPT_PROGRAM)
        if not prompt:raise ToolError("needs_root_gui","%s needs root, and pkexec was not found to ask for the password."%name,staged="sudo "+quote_binary(binary,"posix"))
        return [prompt,"env",*_root_display_env(),program,*args],cwd
    return [program,*args],cwd
def binary_present(view,env):
    binary=str(view.get("binary") or "")
    if view.get("target")=="windows":return resolve_windows_exe(binary) is not None if env["platform"]=="windows" else False
    if env["platform"]!="windows":
        if binary.startswith("/"):return os.path.isfile(binary) and os.access(binary,os.X_OK)
        return shutil.which(binary) is not None
    if not (_model.BINARY_NAME_RX.match(binary) or binary.startswith("/")):return None
    distro=distro_of(view)
    key=binary if distro==DISTRO else distro+":"+binary
    with _LOCK:
        cached=_STATE["presence"].get(key)
        if cached and time.monotonic()-cached[1]<PRESENCE_CACHE_SECONDS:return cached[0]
    code,_output=_run(_wsl_argv("sh","-c",PRESENCE_SCRIPT,"sh",binary,distro=distro),PROBE_TIMEOUT)
    result=True if code==0 else (False if code in (1,127) else None)
    if result is not None:
        with _LOCK:_STATE["presence"][key]=(result,time.monotonic())
    return result
def _audit(view,detail,success,as_root=False):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("tool_launch_gui",("%s%s: %s"%(view.get("alias") or view.get("id")," as root" if as_root else "",detail))[:600],success)
    except Exception:pass
def _spawn(argv,cwd):
    options={"cwd":cwd or None,"env":_child_env(),"stdin":subprocess.DEVNULL,"stdout":subprocess.DEVNULL,"stderr":subprocess.DEVNULL,"close_fds":True}
    if _IS_WINDOWS:return subprocess.Popen(list(argv),creationflags=hidden_process_flags(new_group=True),**options)
    return subprocess.Popen(list(argv),start_new_session=True,**options)
def terminal_line(view,values=None,arguments=None,env=None):
    environment_state=env or environment()
    template=(view.get("arguments") or "") if arguments is None else arguments
    try:args=fill_arguments(template,values)
    except ValueError:args=[]
    family=shell_family(own_shell(view,environment_state))
    if family=="posix":line=shlex.join([str(view.get("binary") or ""),*args])
    else:line=" ".join([quote_binary(view.get("binary"),family)]+([subprocess.list2cmdline(args)] if args else []))
    working_dir=view.get("working_dir") or ""
    if working_dir and view.get("target")=="kali" and environment_state["platform"]=="windows":line=_cd_prefix(working_dir)+line
    return line
def _wait_exit(process):
    deadline=time.monotonic()+EXIT_WAIT_SECONDS
    while True:
        code=process.poll()
        if code is not None or time.monotonic()>=deadline:return code
        time.sleep(EXIT_POLL_SECONDS)
def _scope_context(context):
    context=context if isinstance(context,dict) else {}
    return {"project_uid":str(context.get("project_uid") or "").strip()[:60],"target_id":str(context.get("target_id") or "").strip()[:120],"path":"tools"}
def launch_gui(tool_id,values=None,arguments=None,as_root=False,scope_context=None,scope_token=None):
    from Cores.Services.tools import store as _store
    view=_store.get(tool_id)
    as_root=bool(as_root and view.get("needs_root"))
    name=view.get("name") or "This tool"
    if view.get("kind")!="gui":raise ValueError("%s is a CLI tool: it starts in a terminal."%name)
    environment_state=environment()
    if environment_state["platform"]=="windows" and view.get("target")=="kali" and environment_state["kali"]["available"] and environment_state["kali"]["gui"] is None:
        probe_gui()
        environment_state=environment()
    error=availability(view,environment_state,as_root)
    if error is None and binary_present(view,environment_state) is False:error=_not_installed(view)
    if error:
        _audit(view,error.message,False,as_root)
        raise error
    argv,cwd=gui_argv(view,values,arguments,environment_state,as_root)
    from Cores.Services.scope import gate as _scope_gate
    try:_scope_gate.require([" ".join(str(part) for part in argv)],_scope_context(scope_context),scope_token)
    except _scope_gate.ScopeCheckRequired:
        _audit(view,"stopped by the scope check",False,as_root)
        raise
    except Exception:pass
    plan=_registry.before_launch(view,{"argv":argv,"cwd":cwd})
    argv=list(plan.get("argv") or argv);cwd=plan.get("cwd",cwd)
    preview=subprocess.list2cmdline(argv) if environment_state["platform"]=="windows" else shlex.join(argv)
    try:process=_spawn(argv,cwd)
    except OSError as failure:
        _audit(view,preview,False,as_root)
        raise ToolError("exited","%s could not start: %s"%(name,failure.strerror or failure),staged=terminal_line(view,values,arguments,environment_state))
    code=_wait_exit(process)
    if code not in (None,0):
        _audit(view,preview,False,as_root)
        raise ToolError("exited","%s closed right away (exit %d). Open it in a terminal to see why."%(name,code),staged=terminal_line(view,values,arguments,environment_state))
    _audit(view,preview,True,as_root)
    return {"started":True,"pid":process.pid,"preview":preview,"as_root":as_root}
def parse_at_line(text):
    text=str(text or "")
    if "\n" in text or "\r" in text or text.lstrip().startswith("@@"):return None
    match=AT_LINE_RX.match(text)
    if not match:return None
    rest=text[match.end():].strip()
    return {"alias":match.group(1).lower(),"arguments":rest or None}
def expand_at_line(text,shell_id=""):
    from Cores.Services.tools import store as _store
    found=parse_at_line(text)
    if not found:return None
    view=_store.by_alias(found["alias"])
    if not view:return None
    if view.get("kind")=="gui":raise ValueError("@%s is a GUI tool. A step can only run CLI tools."%view["alias"])
    return cli_plan(view["id"],found["arguments"],shell_id)
