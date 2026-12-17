import os,json,base64,platform,subprocess,threading,uuid,shutil,sys,socket,tempfile,secrets,hmac,time,codecs,re,unicodedata,bisect,heapq
from datetime import datetime,timezone
from Cores import common_db
_IS_WINDOWS=platform.system()=="Windows"
if not _IS_WINDOWS:
    import pty,fcntl,termios,struct,signal
def _pty_child_setup():
    os.setsid()
    try:fcntl.ioctl(0,termios.TIOCSCTTY,0)
    except OSError:pass
_READ_CHUNK=65536
_DSR_QUERY=b"\x1b[6n"
_CUP_RE=re.compile(rb"\x1b\[(\d+);(\d+)H")
_ANSI_ANY_RE=re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[=>]")
_EDIT_BUF_MAX=65536
_ROW_MOVE_RE=re.compile(rb"\x1b\[(\d*)(?:;\d*)?([HfABE])|\n")
_ECHO_MARKER_RE=re.compile(rb"\s*(?:;__lj\b|;\$LoyaOk=).*$",re.S)
def _last_repaint(line):
    pieces=_CUP_RE.split(line)
    texts=pieces[0::3]
    columns=[0]+[int(column) for column in pieces[2::3]]
    while len(texts)>1 and not _ANSI_ANY_RE.sub(b"",texts[-1]).strip():
        texts.pop();columns.pop()
    if len(texts)==1:return texts[0] if _ANSI_ANY_RE.sub(b"",texts[0]).strip() else b""
    frame=[]
    for index in range(len(texts)-1,0,-1):
        frame.insert(0,texts[index])
        if columns[index]>1:break
    return b"".join(frame)
_MAX_SESSION_BUFFER=4*1024*1024
_SESSION_TAIL_BYTES=64*1024
_sessions={}
_lock=threading.Lock()
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
from Cores import settings_lock as _settings_file
_WSL_PREFIX="wsl:"
_wsl_cache=None
def list_wsl_distros():
    global _wsl_cache
    if _wsl_cache is not None:return _wsl_cache
    _wsl_cache=[]
    if not _IS_WINDOWS or not shutil.which("wsl.exe"):return _wsl_cache
    try:
        res=subprocess.run(["wsl.exe","-l","-q"],capture_output=True,timeout=6,creationflags=subprocess.CREATE_NO_WINDOW)
        text=res.stdout.decode("utf-16-le",errors="ignore") if res.stdout[:2]==b"\xff\xfe" or b"\x00" in res.stdout[:8] else res.stdout.decode("utf-8",errors="ignore")
        _wsl_cache=[line.strip() for line in text.replace("\x00","").splitlines() if line.strip()]
    except Exception:
        _wsl_cache=[]
    return _wsl_cache
def refresh_wsl_distros():
    global _wsl_cache
    _wsl_cache=None
    return list_wsl_distros()
# Linux shells besides the login shell: offered only when they are on PATH and are not already the login shell.
_POSIX_EXTRA_SHELLS=("bash","zsh")
def _kali_wsl_ready():
    try:
        from Cores.Services import wsl_kali_service
        return wsl_kali_service.is_ready_for_sessions()
    except Exception:
        return False
def _shell_entry(shell_id,label,full,detail,path):
    return {"id":shell_id,"label":label,"full":full,"detail":", ".join(x for x in (detail,path) if x)}
def _wsl_labels(distro):
    words=[word for word in re.split(r"[-_\s]+",distro) if word] or [distro]
    plain=[word for word in words if not re.fullmatch(r"v?\d+(\.\d+)*",word)] or words
    return tuple(" ".join(word[:1].upper()+word[1:] for word in part) for part in (plain,words))
def _distinct_labels(shells):
    labels=[s["label"] for s in shells]
    used=set()
    for shell in shells:
        full=shell.pop("full")
        base=full if labels.count(shell["label"])>1 else shell["label"]
        label,number=base,2
        while label in used:label,number=base+" "+str(number),number+1
        shell["label"]=label
        used.add(label)
    return shells
def _available_shells():
    if _IS_WINDOWS:
        shells=[_shell_entry("cmd","CMD","CMD","Command Prompt",shutil.which("cmd.exe"))]
        if shutil.which("powershell.exe"):shells.append(_shell_entry("powershell","PowerShell","PowerShell","Windows PowerShell",shutil.which("powershell.exe")))
        if shutil.which("pwsh.exe"):shells.append(_shell_entry("pwsh","PowerShell","PowerShell 7","PowerShell 7",shutil.which("pwsh.exe")))
        for distro in list_wsl_distros():
            short,full=_wsl_labels(distro)
            shells.append(_shell_entry(_WSL_PREFIX+distro,short,full,"WSL distribution "+distro,""))
        return _distinct_labels(shells)
    sh=os.environ.get("SHELL","/bin/bash")
    login=os.path.basename(sh) or "shell"
    plain="PowerShell" if login=="pwsh" else login[:1].upper()+login[1:]
    shells=[_shell_entry("shell",plain,plain+" (login)","Login shell",sh)]
    for name in _POSIX_EXTRA_SHELLS:
        if name!=login and shutil.which(name):shells.append(_shell_entry(name,name.capitalize(),name.capitalize(),name,shutil.which(name)))
    if shutil.which("pwsh"):shells.append(_shell_entry("pwsh","PowerShell","PowerShell","PowerShell",shutil.which("pwsh")))
    return _distinct_labels(shells)
# The default for new sessions. "auto" (or nothing stored) = PowerShell 7, else Windows PowerShell, else cmd on Windows; the login shell on Linux.
# An explicit choice is kept as stored even while that shell is missing (e.g. pwsh uninstalled) - it is used again once the shell is back.
DEFAULT_SHELL_AUTO="auto"
def _auto_default_shell(ids):
    order=("pwsh","powershell","cmd") if _IS_WINDOWS else ("shell",)
    for candidate in order:
        if candidate in ids:return candidate
    return ids[0] if ids else ""
def _stored_default_shell():
    value=str(_extensions(_read_settings()).get("terminal_default_shell","") or "").strip()
    return value[:80] or DEFAULT_SHELL_AUTO
def default_shell(shells=None):
    ids=[s["id"] for s in (shells if shells is not None else _available_shells())]
    stored=_stored_default_shell()
    if stored!=DEFAULT_SHELL_AUTO and stored in ids:return stored
    return _auto_default_shell(ids)
def list_shells():
    """Shells for new sessions, the default first (the UI and create_session fall back to the first entry)."""
    shells=_available_shells()
    chosen=default_shell(shells)
    shells.sort(key=lambda s:0 if s["id"]==chosen else 1)
    for s in shells:s["default"]=s["id"]==chosen
    return shells
def set_default_shell(value):
    value=str(value or "").strip()
    if value!=DEFAULT_SHELL_AUTO and value not in {s["id"] for s in _available_shells()}:raise ValueError("That shell is not available on this computer.")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        ext["terminal_default_shell"]=value
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
_PWSH_APT_SCRIPT="apt-get update && apt-get install -y powershell"
def _pwsh_install_command():
    return ["sudo","-p","[sudo] password for %p: ","sh","-c",_PWSH_APT_SCRIPT]
def shell_extras():
    """What the new-session menu offers besides the shells: PowerShell install on Linux, Kali-on-WSL readiness on Windows."""
    if _IS_WINDOWS:
        return {"platform":"windows","kali_ready":"kali-linux" in list_wsl_distros() and _kali_wsl_ready()}
    installed=shutil.which("pwsh")
    installable=bool(shutil.which("apt-get") and shutil.which("sudo"))
    return {"platform":"linux","pwsh":{"installed":bool(installed),"path":installed or "","installable":installable and not installed,"command":"sudo sh -c '"+_PWSH_APT_SCRIPT+"'","reason":"" if installable or installed else "Install PowerShell with your distribution's package manager (apt-get and sudo were not found)."}}
# Task sessions run one fixed, known command in a LOYA terminal (installers and first-run steps that need the user to type).
# The argv comes from this table or from wsl_kali_service.task_command - never from text sent by the UI.
def _task_command(task,params):
    task=str(task or "")
    if task=="pwsh_install":
        if _IS_WINDOWS:raise ValueError("PowerShell is already part of Windows.")
        extras=shell_extras()["pwsh"]
        if extras["installed"]:raise ValueError("PowerShell is already installed.")
        if not extras["installable"]:raise ValueError(extras["reason"])
        return {"shell_id":"shell","argv":_pwsh_install_command(),"label":"Install PowerShell","conpty":False,"env":None,"audit":"terminal_pwsh_install"}
    from Cores.Services import wsl_kali_service
    return wsl_kali_service.task_command(task,params)
_SESSION_PREFIXES={"powershell":"PS","pwsh":"PS","cmd":"CMD"}
_SESSION_PREFIX_MAX=8
def _prefix_from_text(text,fallback="TERM"):
    words=re.findall(r"[A-Za-z]+",str(text or ""))
    word=words[0].upper() if words else ""
    return word if 0<len(word)<=_SESSION_PREFIX_MAX else fallback
def session_prefix(shell_id):
    name=str(shell_id or "")
    if name.startswith(_WSL_PREFIX):return _prefix_from_text(name[len(_WSL_PREFIX):],"WSL")
    if name=="shell":name=os.path.basename(os.environ.get("SHELL","/bin/bash"))
    return _SESSION_PREFIXES.get(name) or _prefix_from_text(name)
def _used_labels(skip_id=""):
    return {str(getattr(sess,"label","") or "").casefold() for sid,sess in _sessions.items() if sid!=skip_id}
def _free_label(prefix,skip_id=""):
    used=_used_labels(skip_id)
    number=1
    while (prefix+str(number)).casefold() in used:number+=1
    return prefix+str(number)
def _free_task_label(label):
    used=_used_labels()
    name,number=label,2
    while name.casefold() in used:name,number=label+" "+str(number),number+1
    return name
def session_name(session_id,hint=""):
    with _lock:
        sess=_sessions.get(session_id)
        if sess is None:return {"label":"","auto":False}
        if hint and getattr(sess,"label_auto",False):sess.label=_free_label(_prefix_from_text(hint),session_id)
        return {"label":sess.label,"auto":bool(getattr(sess,"label_auto",False))}
def create_task_session(task,params=None,cols=0,rows=0):
    spec=_task_command(task,params if isinstance(params,dict) else {})
    sess=TerminalSession(spec["shell_id"],spec["argv"],"",spec.get("env"),(cols,rows),prefer_conpty=bool(spec.get("conpty")))
    sess.task=str(task)
    with _lock:
        sess.label=_free_task_label(spec["label"][:56])
        _sessions[sess.id]=sess
    if spec.get("audit"):
        try:
            from Cores.Services import security_service
            security_service.log_audit_event(spec["audit"],subprocess.list2cmdline(spec["argv"]) if _IS_WINDOWS else " ".join(spec["argv"]))
        except Exception:pass
    return {"session_id":sess.id,"shell_id":spec["shell_id"],"label":sess.label}
def close_wsl_sessions(distro=None):
    """Closes LOYA's WSL sessions (all of them, or one distro's) before WSL is stopped. Returns what was closed so the UI can offer to reopen it."""
    closed=[]
    with _lock:items=list(_sessions.items())
    for sid,sess in items:
        shell=str(getattr(sess,"shell_id","") or "")
        if not shell.startswith(_WSL_PREFIX):continue
        if distro and shell!=_WSL_PREFIX+distro:continue
        closed.append({"session_id":sid,"shell_id":shell,"label":getattr(sess,"label","") or ""})
        close_session(sid)
    return closed
def _posix_shell_path(shell_id):
    if shell_id in _POSIX_EXTRA_SHELLS or shell_id=="pwsh":
        found=shutil.which(shell_id)
        if found:return found
    return os.environ.get("SHELL","/bin/bash")
PWSH_JOB_FUNCTION="function global:__lj([string]$k,[bool]$ok){$c=if($ok){0}elseif($global:LASTEXITCODE){$global:LASTEXITCODE}else{1};Write-Output ('__LOYA_JOB__'+$k+'|'+$c+'|'+$PWD.Path+'__END__')}"
def pwsh_short_epilogue(job_key):return " ;__lj "+str(job_key)+" $?"
def _shell_command(shell_id):
    shell_id=str(shell_id or "")
    if shell_id.startswith(_WSL_PREFIX):return ["wsl.exe","-d",shell_id[len(_WSL_PREFIX):]]
    if _IS_WINDOWS:
        if shell_id=="powershell":return ["powershell.exe","-NoLogo"]
        if shell_id=="pwsh":return ["pwsh.exe","-NoLogo"]
        return ["cmd.exe"]
    # LOYA sends whole lines, so PSReadLine (which repaints the line with absolute cursor moves the panel cannot replay) is unloaded;
    # PowerShell then reads lines like it does on Windows pipes. The user's profile and prompt still load.
    if shell_id=="pwsh" and shutil.which("pwsh"):return [shutil.which("pwsh"),"-NoLogo","-NoExit","-Command","Remove-Module PSReadLine -ErrorAction SilentlyContinue;"+PWSH_JOB_FUNCTION]
    return [_posix_shell_path(shell_id),"-i"]
BASH_HISTORY_RC='if [ -f "$HOME/.bashrc" ]; then . "$HOME/.bashrc"; fi\ncase ":${HISTCONTROL-}:" in *:ignorespace:*|*:ignoreboth:*) ;; *) HISTCONTROL="${HISTCONTROL:+$HISTCONTROL:}ignorespace" ;; esac\n'
_HISTORY_GUARD_DIR="shell"
def bash_history_rc():
    try:
        folder=os.path.join(common_db.data_dir(),_HISTORY_GUARD_DIR)
        os.makedirs(folder,exist_ok=True)
        path=os.path.join(folder,"loya_bashrc")
        try:
            with open(path,encoding="utf-8",newline="") as handle:current=handle.read()
        except OSError:current=None
        if current!=BASH_HISTORY_RC:
            temporary=path+".tmp"
            descriptor=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
            with os.fdopen(descriptor,"wb") as handle:handle.write(BASH_HISTORY_RC.encode("utf-8"))
            os.replace(temporary,path)
        return path
    except Exception:return ""
def history_guarded_command(command):
    if _IS_WINDOWS or not isinstance(command,list) or len(command)!=2 or command[1]!="-i":return command
    name=os.path.basename(str(command[0])).lower()
    if name=="zsh":return [command[0],"-o","histignorespace","-i"]
    if name!="bash":return command
    rc=bash_history_rc()
    return [command[0],"--rcfile",rc,"-i"] if rc else command
def history_guarded_environment(shell_id,env):
    if not str(shell_id or "").startswith(_WSL_PREFIX):return env
    merged=dict(env or {})
    shared=[part for part in str(merged.get("WSLENV",os.environ.get("WSLENV",""))).split(":") if part and part.split("/")[0]!="HISTCONTROL"]
    merged["WSLENV"]=":".join(shared+["HISTCONTROL/u"])
    merged.setdefault("HISTCONTROL","ignorespace")
    return merged
def elevation_available():
    if _IS_WINDOWS:return {"platform":"windows","method":"uac"}
    if shutil.which("sudo"):return {"platform":"linux","method":"sudo"}
    if shutil.which("pkexec"):return {"platform":"linux","method":"pkexec"}
    return {"platform":"linux","method":None}
def _sudo_command(shell_id):
    return ["sudo","-p","[sudo] password for %p: "]+_shell_command(shell_id)
_CLOSE_GRACE_SECONDS=3
_CONPTY_PROBE_SECONDS=0.35
_conpty_module=None
def _conpty():
    global _conpty_module
    if _conpty_module is None:
        try:
            from Cores.Services import conpty as module
            _conpty_module=module if module.available() else False
        except Exception:
            _conpty_module=False
    return _conpty_module or None
def conpty_supported():
    return bool(_conpty())
def _clean_size(cols,rows):
    try:
        cols=int(cols or 0);rows=int(rows or 0)
    except Exception:
        return None
    if cols<20 or rows<5 or cols>1000 or rows>500:return None
    return (cols,rows)
class TerminalSession:
    def __init__(self,shell_id,command=None,cwd="",env=None,size=None,prefer_conpty=False,raw=False):
        self.id=uuid.uuid4().hex[:12]
        self._prefer_conpty=bool(prefer_conpty)
        # Raw (emulator) mode: the panel is an xterm.js terminal that answers cursor queries itself and draws every repaint,
        # so the Linux line-edit collapse and the DSR auto-answer are skipped. Checked per chunk, so it can be toggled live.
        self.raw=bool(raw)
        self._edit_lock=threading.Lock()
        # PowerShell on Linux repaints the input line with "cursor to row N, column 1" on every key; the panel is line based,
        # so that becomes a carriage return (overwrite the current line), which it already renders.
        self._line_redraw_to_cr=not _IS_WINDOWS and shell_id=="pwsh" and command is None
        self._last_line=b""
        self._edit_buf=None
        self._sent_line=None
        self._cursor_row=1
        self.shell_id=shell_id
        self._buf=bytearray()
        self._buf_lock=threading.Lock()
        self._decoder=codecs.getincrementaldecoder("utf-8")("replace")
        self._closed=False
        self._master_fd=None
        self._tail=bytearray()
        self._total_bytes=0
        self._input_total=0
        self._prompt_state=None
        self._last_output=time.monotonic()
        self._pty=None
        self.backend="pipe"
        self.elevated=False
        self.label=""
        self.label_auto=True
        self.project_uid=""
        self.project_target_id=""
        self.project_target_name=""
        self.project_name=""
        self.project_color=""
        self._initial_size=_clean_size(*size) if size else None
        self.cols,self.rows=self._initial_size or (0,0)
        self._history_guard=command is None and shell_id in ("powershell","pwsh")
        if command is None:self._start(history_guarded_command(_shell_command(shell_id)),cwd,history_guarded_environment(shell_id,env))
        else:self._start(command,cwd,env)
    def _try_conpty(self,cmd,workdir,environment):
        module=_conpty()
        if module is None:return False
        try:
            cols,rows=self._initial_size or (120,30)
            factory=getattr(module,"HistoryGuardedSession",None) if getattr(self,"_history_guard",False) else None
            session=(factory or module.ConptySession)(cmd,cols,rows,workdir,environment)
        except Exception:
            return False
        time.sleep(_CONPTY_PROBE_SECONDS)
        if not session.alive():
            try:session.close()
            except Exception:pass
            return False
        self._pty=session
        self.backend="conpty"
        return True
    def _start(self,cmd,cwd="",env=None):
        workdir=cwd if cwd and os.path.isdir(cwd) else None
        environment=None
        if env:
            environment=dict(os.environ)
            environment.update({str(k):str(v) for k,v in env.items()})
        if _IS_WINDOWS:
            # Interactive installers (WSL first-run user creation) need a real console, so task sessions ask for ConPTY even when the setting is off.
            if (self._prefer_conpty or get_settings().get("use_conpty")) and self._try_conpty(cmd,workdir,environment):
                threading.Thread(target=self._read_loop,daemon=True).start()
                return
            self.proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,bufsize=0,cwd=workdir,env=environment)
        else:
            master,slave=pty.openpty()
            if self._initial_size:
                cols,rows=self._initial_size
                try:fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",int(rows),int(cols),0,0))
                except OSError:pass
            self.proc=subprocess.Popen(cmd,stdin=slave,stdout=slave,stderr=slave,preexec_fn=_pty_child_setup,close_fds=True,cwd=workdir,env=environment)
            os.close(slave)
            self._master_fd=master
        threading.Thread(target=self._read_loop,daemon=True).start()
    def _track_line(self,chunk):
        # The raw bytes of the line the cursor is on (the prompt, before input), capped.
        cut=chunk.rfind(b"\n")
        self._last_line=(chunk[cut+1:] if cut>=0 else self._last_line+chunk)[-4096:]
    def _dsr_rows(self):
        # The current grid height (kept by resize), else the size the session started with.
        return getattr(self,"rows",0) or (self._initial_size or (0,24))[1] or 24
    def _answer_cursor_query(self,chunk):
        # PowerShell (and some TUIs) ask "where is the cursor?" (ESC[6n) and block until a terminal answers. LOYA's panel is not a
        # full VT, so answer for it: the last row, and the column right after the text already on the current line (the prompt).
        rows=self._dsr_rows()
        head=chunk[:chunk.find(_DSR_QUERY)]
        cut=head.rfind(b"\n")
        line=head[cut+1:] if cut>=0 else self._last_line+head
        prompt=_ANSI_ANY_RE.sub(b"",line).replace(b"\r",b"")
        col=len(prompt.decode("utf-8","replace"))+1
        for _ in range(chunk.count(_DSR_QUERY)):
            try:os.write(self._master_fd,b"\x1b[%d;%dR"%(rows,col))
            except OSError:break
    def _collapse_line_edit(self,chunk):
        # PowerShell on Linux echoes the input line by repainting it after every character ("cursor to the input start" + the
        # whole line). The panel is line based and LOYA sends whole lines, so the repaints are held back while the line is
        # edited and only the final text is passed on when the line ends (CR LF).
        if self._edit_buf is None:
            at=chunk.find(_DSR_QUERY)
            if at<0:return chunk
            self._edit_buf=b""
            head,chunk=chunk[:at+len(_DSR_QUERY)],chunk[at+len(_DSR_QUERY):]
            return head+self._collapse_line_edit(chunk)
        buf=self._edit_buf+chunk
        end=buf.find(b"\r\n")
        if end<0 and len(buf)>=_EDIT_BUF_MAX:end=len(buf)
        line,rest=(buf,b"") if end<0 else (buf[:end],buf[end:])
        # Asked again mid-line (the input wrapped): answer, but keep holding the line. A query after the line end belongs to the
        # next prompt and is handled when that rest is passed on.
        asked=line.count(_DSR_QUERY)
        if asked:
            line=line.replace(_DSR_QUERY,b"")
            rows=self._dsr_rows()
            for _ in range(asked):
                try:os.write(self._master_fd,b"\x1b[%d;1R"%rows)
                except OSError:break
        if end<0:
            self._edit_buf=line
            return b""
        self._edit_buf=None
        sent,self._sent_line=getattr(self,"_sent_line",None),None
        if sent is not None:typed=_JOB_ECHO_RE.sub("",sent).rstrip().encode("utf-8")
        else:typed=_ECHO_MARKER_RE.sub(b"",_last_repaint(line))
        return typed+self._collapse_line_edit(rest) if rest else typed
    def _track_rows(self,chunk):
        rows=self._dsr_rows()
        row=getattr(self,"_cursor_row",1)
        for found in _ROW_MOVE_RE.finditer(chunk):
            kind=found.group(2)
            count=int(found.group(1) or 1) if kind else 1
            if kind in (b"H",b"f"):row=count
            elif kind==b"A":row-=count
            else:row+=count
            row=max(1,min(rows,row))
        self._cursor_row=row
    def _answer_raw_cursor_query(self,chunk):
        pieces=chunk.split(_DSR_QUERY)
        line=self._last_line
        for piece in pieces[:-1]:
            self._track_rows(piece)
            cut=piece.rfind(b"\n")
            line=piece[cut+1:] if cut>=0 else line+piece
            moves=list(_CUP_RE.finditer(line))
            start=int(moves[-1].group(2)) if moves else 1
            shown=line[moves[-1].end():] if moves else line
            shown=_ANSI_ANY_RE.sub(b"",shown)
            shown=shown[shown.rfind(b"\r")+1:]
            column=start+len(shown.decode("utf-8","replace"))
            try:os.write(self._master_fd,b"\x1b[%d;%dR"%(self._cursor_row,column))
            except OSError:break
        self._track_rows(pieces[-1])
    def _filter_and_append(self,chunk):
        # Linux pty output. Raw mode passes it through untouched (and releases a line held from before the switch).
        if self.raw:
            if self._edit_buf:chunk=self._edit_buf+chunk
            self._edit_buf=None
            if self._line_redraw_to_cr:
                if _DSR_QUERY in chunk:self._answer_raw_cursor_query(chunk)
                else:self._track_rows(chunk)
        else:
            if self._line_redraw_to_cr:self._track_rows(chunk)
            if self._line_redraw_to_cr:chunk=self._collapse_line_edit(chunk)
            if _DSR_QUERY in chunk:self._answer_cursor_query(chunk)
        if not chunk:return
        self._track_line(chunk)
        self._append(chunk)
    def set_raw(self,on):
        with self._edit_lock:
            self.raw=bool(on)
            if self.raw and self._edit_buf:
                held=self._edit_buf;self._edit_buf=None
                self._track_line(held);self._append(held)
            elif self.raw:self._edit_buf=None
        return self.raw
    def _append(self,chunk):
        with self._buf_lock:
            self._buf.extend(chunk)
            if len(self._buf)>_MAX_SESSION_BUFFER:del self._buf[:len(self._buf)-_MAX_SESSION_BUFFER]
            self._tail.extend(chunk)
            self._total_bytes=getattr(self,"_total_bytes",0)+len(chunk)
            self._last_output=time.monotonic()
            if len(self._tail)>_SESSION_TAIL_BYTES:del self._tail[:len(self._tail)-_SESSION_TAIL_BYTES]
    def peek(self):
        with self._buf_lock:
            return bytes(self._tail).decode("utf-8",errors="replace")
    def read_since(self,cursor):
        with self._buf_lock:
            tail=bytes(self._tail)
            total=self._total_bytes
        start=total-len(tail)
        reset=not start<=cursor<=total
        data=tail if reset else tail[cursor-start:]
        if reset and start>0:data=data[data.find(b"\n")+1:]
        decoder=codecs.getincrementaldecoder("utf-8")("replace")
        text=decoder.decode(data)
        return {"text":text,"cursor":total-len(decoder.getstate()[0]),"reset":reset}
    def _read_loop(self):
        try:
            if self._pty is not None:
                while True:
                    chunk=self._pty.read(_READ_CHUNK)
                    if not chunk:break
                    self._append(chunk)
            elif _IS_WINDOWS:
                stream=self.proc.stdout
                while True:
                    chunk=stream.read(_READ_CHUNK)
                    if not chunk:break
                    self._append(chunk)
            else:
                while True:
                    try:chunk=os.read(self._master_fd,_READ_CHUNK)
                    except OSError:break
                    if not chunk:break
                    with self._edit_lock:self._filter_and_append(chunk)
        except Exception:pass
        finally:self._closed=True
    def write(self,data):
        if self._closed:return False
        self._last_output=time.monotonic()
        self._input_total=getattr(self,"_total_bytes",0)
        self._prompt_state=_tty_prompt(self)
        if getattr(self,"_line_redraw_to_cr",False) and not self.raw and isinstance(data,str) and data.endswith(("\r","\n")):
            with self._edit_lock:
                if self._prompt_state is not None or self._edit_buf is not None:
                    self._sent_line=re.split(r"[\r\n]",data,1)[0]
                    if self._edit_buf is None:self._edit_buf=b""
        b=data.encode("utf-8",errors="ignore") if isinstance(data,str) else data
        try:
            if self._pty is not None:return self._pty.write(b)
            if _IS_WINDOWS:self.proc.stdin.write(b);self.proc.stdin.flush()
            else:os.write(self._master_fd,b)
            return True
        except Exception:return False
    def read(self):
        with self._buf_lock:
            data=bytes(self._buf)
            self._buf.clear()
        return self._decoder.decode(data)
    def resize(self,cols,rows):
        size=_clean_size(cols,rows)
        if size is None:return False
        cols,rows=size
        self.cols,self.rows=size
        if self._pty is not None:return self._pty.resize(cols,rows)
        if _IS_WINDOWS or self._master_fd is None:return False
        try:
            fcntl.ioctl(self._master_fd,termios.TIOCSWINSZ,struct.pack("HHHH",int(rows),int(cols),0,0))
            return True
        except Exception:return False
    def alive(self):
        if self._pty is not None:return self._pty.alive()
        return self.proc.poll() is None
    def close(self):
        self._closed=True
        if self._pty is not None:
            try:self._pty.close()
            except Exception:pass
            return
        try:
            if _IS_WINDOWS:self.proc.terminate()
            else:os.killpg(os.getpgid(self.proc.pid),signal.SIGTERM)
        except Exception:pass
        try:
            if not _IS_WINDOWS and self._master_fd is not None:os.close(self._master_fd)
        except Exception:pass
        threading.Thread(target=self._reap,daemon=True).start()
    def _reap(self):
        try:
            self.proc.wait(timeout=_CLOSE_GRACE_SECONDS)
            return
        except Exception:pass
        try:
            if _IS_WINDOWS:self.proc.kill()
            else:os.killpg(os.getpgid(self.proc.pid),signal.SIGKILL)
        except Exception:pass
        try:self.proc.wait(timeout=_CLOSE_GRACE_SECONDS)
        except Exception:pass
_ELEVATED_HELPER_SRC=r'''
import socket,subprocess,sys,threading
HANDSHAKE_TOKEN="__LOYA_ELEVATED_TOKEN__"
def main():
    port=int(sys.argv[1])
    cmd=sys.argv[2:]
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    s.connect(("127.0.0.1",port))
    s.sendall((HANDSHAKE_TOKEN+"\n").encode("ascii"))
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW,bufsize=0)
    def pump_out():
        try:
            while True:
                chunk=proc.stdout.read(65536)
                if not chunk:break
                s.sendall(chunk)
        except Exception:
            pass
        finally:
            try:s.shutdown(socket.SHUT_WR)
            except Exception:pass
    threading.Thread(target=pump_out,daemon=True).start()
    try:
        while True:
            chunk=s.recv(4096)
            if not chunk:break
            try:
                proc.stdin.write(chunk)
                proc.stdin.flush()
            except Exception:
                break
    except Exception:
        pass
    finally:
        try:proc.terminate()
        except Exception:pass
        try:s.close()
        except Exception:pass
if __name__=="__main__":
    main()
'''
_ELEVATED_TOKEN_BYTES=32
_ELEVATED_CONNECT_TIMEOUT=60
_ELEVATED_HANDSHAKE_TIMEOUT=10
_WINDOWS_ADMINISTRATORS_SID="*S-1-5-32-544"
# SA-39: the administrator helper never exists as a file. A script written to a temp folder before the UAC prompt could be swapped
# by any process running as the user in that window (it would then run elevated); instead the source travels base64-encoded
# inside the -c argument of the elevated interpreter, i.e. in the command line ShellExecute hands to the elevated process.
def elevated_helper_source(token):
    if not re.fullmatch(r"[0-9a-f]{16,128}",str(token or "")):raise ValueError("Invalid elevation token.")
    return _ELEVATED_HELPER_SRC.replace("__LOYA_ELEVATED_TOKEN__",token)
def elevated_helper_parameters(token,port,shell_cmd):
    """The lpParameters string for ShellExecuteW(runas, python): -I -S (standard library only), the helper as -c code (base64,
    so no quote or newline needs escaping), then the port and the shell command line. Inside the helper sys.argv[1] is the port."""
    code=base64.b64encode(elevated_helper_source(token).encode("utf-8")).decode("ascii")
    loader=f"import base64;exec(compile(base64.b64decode('{code}'),'loya_elevated_helper','exec'))"
    port=int(port)
    if not 0<port<65536:raise ValueError("Invalid port.")
    args=[]
    for c in shell_cmd:
        c=str(c)
        if '"' in c or "\n" in c or "\r" in c:raise ValueError("The shell command cannot be passed to the elevated helper.")
        args.append(f'"{c}"')
    return f'-I -S -c "{loader}" {port} '+" ".join(args)
def _recv_exact(conn,size,timeout):
    conn.settimeout(timeout)
    buf=b""
    while len(buf)<size:
        chunk=conn.recv(size-len(buf))
        if not chunk:break
        buf+=chunk
    return buf
def _accept_verified_connection(server,token,deadline):
    expected=(token+"\n").encode("ascii")
    while True:
        remaining=deadline-time.monotonic()
        if remaining<=0:break
        server.settimeout(remaining)
        try:conn,_=server.accept()
        except socket.timeout:break
        try:
            received=_recv_exact(conn,len(expected),min(_ELEVATED_HANDSHAKE_TIMEOUT,max(1.0,remaining)))
            if hmac.compare_digest(received,expected):
                conn.settimeout(None)
                return conn
        except OSError:pass
        try:conn.close()
        except OSError:pass
    raise RuntimeError("Elevated session did not authenticate in time.")
class ElevatedSession:
    def __init__(self,shell_id):
        self.id=uuid.uuid4().hex[:12]
        self.shell_id=shell_id
        self.label=""
        self.label_auto=True
        self.raw=False
        self.backend="elevated"
        self._buf=bytearray()
        self._buf_lock=threading.Lock()
        self._decoder=codecs.getincrementaldecoder("utf-8")("replace")
        self._closed=False
        self._conn=None
        self._start(shell_id)
    def _start(self,shell_id):
        import ctypes
        token=secrets.token_hex(_ELEVATED_TOKEN_BYTES)
        server=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        try:
            server.bind(("127.0.0.1",0))
            server.listen(8)
            port=server.getsockname()[1]
            # -I -S: the elevated interpreter loads only the standard library - no PYTHON* variables, no user site-packages and no
            # .pth files from the (user-writable) venv, which would otherwise run with administrator rights. The helper is -c code.
            args=elevated_helper_parameters(token,port,_shell_command(shell_id))
            if int(ctypes.windll.shell32.ShellExecuteW(None,"runas",sys.executable,args,None,0))<=32:
                raise RuntimeError("Elevation was cancelled or failed.")
            self._conn=_accept_verified_connection(server,token,time.monotonic()+_ELEVATED_CONNECT_TIMEOUT)
        finally:
            try:server.close()
            except OSError:pass
        threading.Thread(target=self._read_loop,daemon=True).start()
    def _read_loop(self):
        try:
            while True:
                chunk=self._conn.recv(_READ_CHUNK)
                if not chunk:break
                with self._buf_lock:
                    self._buf.extend(chunk)
                    if len(self._buf)>_MAX_SESSION_BUFFER:del self._buf[:len(self._buf)-_MAX_SESSION_BUFFER]
        except Exception:pass
        finally:self._closed=True
    def write(self,data):
        if self._closed or not self._conn:return False
        b=data.encode("utf-8",errors="ignore") if isinstance(data,str) else data
        try:
            self._conn.sendall(b)
            return True
        except Exception:return False
    def read(self):
        with self._buf_lock:
            data=bytes(self._buf)
            self._buf.clear()
        return self._decoder.decode(data)
    def resize(self,cols,rows):
        return False
    def alive(self):
        return not self._closed
    def close(self):
        self._closed=True
        try:
            if self._conn:self._conn.close()
        except Exception:pass
def _expand_cwd(cwd):
    text=str(cwd or "").strip()
    if not text:return ""
    path=os.path.expandvars(os.path.expanduser(text))
    return path if os.path.isdir(path) else ""
def _startup_payload(shell_id,text):
    lines=[line.rstrip() for line in str(text or "").replace("\r\n","\n").replace("\r","\n").split("\n")]
    lines=[line for line in lines if line.strip()]
    if not lines:return ""
    newline="\r\n" if _IS_WINDOWS and not str(shell_id or "").startswith(_WSL_PREFIX) else "\n"
    return newline.join(lines)+newline
def create_session(shell_id=None,profile_id=None,cols=0,rows=0,cwd="",startup="",label="",emulator=False):
    # cwd and startup come from saved or reopened sessions and override / extend the profile's own.
    profile=get_profile(profile_id) if profile_id else None
    if profile and profile.get("shell_id"):shell_id=profile["shell_id"]
    shells=list_shells()
    ids={s["id"] for s in shells}
    if shell_id not in ids:shell_id=shells[0]["id"]
    workdir=_expand_cwd(cwd) or _expand_cwd((profile or {}).get("cwd",""))
    # An emulator (xterm.js) session hosts full-screen TUIs; the Windows pipe backend cannot, so it asks for ConPTY like task sessions.
    sess=TerminalSession(shell_id,None,workdir,(profile or {}).get("env"),(cols,rows),prefer_conpty=bool(emulator),raw=bool(emulator))
    name=str(label or "").strip()[:60]
    sess.label_auto=not name
    with _lock:
        sess.label=name or _free_label(profile["name"][:56]+" " if profile else session_prefix(shell_id))
        _sessions[sess.id]=sess
    payload=_startup_payload(shell_id,"\n".join(x for x in ((profile or {}).get("startup",""),str(startup or "")[:SAVED_STARTUP_MAX]) if x))
    if payload:
        threading.Timer(0.4,lambda:sess.write(payload)).start()
    return sess.id
def create_process_session(command,label="",cwd="",env=None,cols=0,rows=0,emulator=False,shell_id="proc"):
    sess=TerminalSession(str(shell_id or "proc"),list(command),_expand_cwd(cwd),env,(cols,rows),prefer_conpty=bool(emulator),raw=bool(emulator))
    name=str(label or "").strip()[:60]
    sess.label_auto=not name
    with _lock:
        sess.label=name or _free_label(session_prefix(shell_id or "proc"))
        _sessions[sess.id]=sess
    return sess.id
def session_cwd(session_id):
    """The shell's live working directory where the OS exposes it (Linux /proc); "" otherwise, so the UI falls back to the cwd its shell integration reported."""
    sess=_sessions.get(session_id)
    if sess is None or getattr(sess,"elevated",False) or _IS_WINDOWS:return ""
    proc=getattr(sess,"proc",None)
    if proc is None:return ""
    try:return os.readlink(f"/proc/{proc.pid}/cwd")
    except OSError:return ""
def set_session_label(session_id,label):
    name=str(label or "").strip()[:60]
    with _lock:
        sess=_sessions.get(session_id)
        if sess is None:return False
        if name==sess.label:return True
        sess.label_auto=not name
        sess.label=name or _free_label(session_prefix(sess.shell_id),session_id)
    return True
def poll_sessions(session_ids,alive_ids=None):
    """One bridge round trip for every visible pane instead of one read plus one alive call per session."""
    out={};alive={}
    for sid in list(session_ids or [])[:64]:
        sess=_sessions.get(sid)
        if sess is None:continue
        try:chunk=sess.read()
        except Exception:chunk=""
        if chunk:out[sid]=chunk
    for sid in list(alive_ids or [])[:64]:
        sess=_sessions.get(sid)
        try:alive[sid]=bool(sess) and sess.alive()
        except Exception:alive[sid]=False
    return {"out":out,"alive":alive}
PROFILE_COLORS=["accent","blue","green","amber","rose","violet"]
def _profile_store(d):
    ext=_extensions(d)
    items=ext.get("terminal_profiles",[])
    return items if isinstance(items,list) else []
def _clean_profile(raw):
    if not isinstance(raw,dict):return None
    name=str(raw.get("name","") or "").strip()
    if not name:return None
    env=raw.get("env",{})
    if not isinstance(env,dict):env={}
    color=str(raw.get("color","") or "").strip().lower()
    return {"id":str(raw.get("id") or uuid.uuid4().hex[:10]),"name":name[:60],"shell_id":str(raw.get("shell_id","") or ""),"cwd":str(raw.get("cwd","") or ""),"startup":str(raw.get("startup","") or "")[:500],"env":{str(k)[:64]:str(v)[:512] for k,v in list(env.items())[:32]},"color":color if color in PROFILE_COLORS else "accent"}
def list_profiles():
    return [p for p in (_clean_profile(x) for x in _profile_store(_read_settings())) if p]
def get_profile(profile_id):
    key=str(profile_id or "")
    for profile in list_profiles():
        if profile["id"]==key:return profile
    return None
def save_profile(raw):
    profile=_clean_profile(raw)
    if not profile:raise ValueError("A profile name is required.")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        items=[p for p in (_clean_profile(x) for x in _profile_store(d)) if p]
        replaced=False
        for index,existing in enumerate(items):
            if existing["id"]==profile["id"]:
                items[index]=profile
                replaced=True
                break
        if not replaced:items.append(profile)
        ext["terminal_profiles"]=items[:40]
        d["extensions"]=ext
        _write_settings(d)
    return list_profiles()
def delete_profile(profile_id):
    key=str(profile_id or "")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        items=[p for p in (_clean_profile(x) for x in _profile_store(d)) if p and p["id"]!=key]
        ext["terminal_profiles"]=items
        d["extensions"]=ext
        _write_settings(d)
    return list_profiles()
def _get(session_id):
    sess=_sessions.get(session_id)
    if not sess:raise ValueError("Unknown terminal session.")
    return sess
def write_input(session_id,data):
    return _get(session_id).write(data)
# What hosts a session: "pty" (Linux openpty), "conpty", "pipe" (Windows pipes, cannot run a TUI) or "elevated".
# The session's own .backend stays "pipe" on Linux (existing readers compare it), so the pty case is derived here.
def session_backend(sess):
    backend=getattr(sess,"backend","pipe") or "pipe"
    if backend=="pipe" and getattr(sess,"_master_fd",None) is not None:return "pty"
    return backend
def session_backend_of(session_id):
    """The backend of a live session ("pty" | "conpty" | "pipe" | "elevated"), or None for an unknown id."""
    sess=_sessions.get(session_id)
    return None if sess is None else session_backend(sess)
def set_session_raw(session_id,on):
    sess=_get(session_id)
    setter=getattr(sess,"set_raw",None)
    if callable(setter):setter(on)
    else:setattr(sess,"raw",bool(on))
    return {"raw":bool(getattr(sess,"raw",False)),"backend":session_backend(sess)}
_SETTLE_QUIET_SECONDS=1.0
_SETTLE_TAIL_CHARS=8192
_CONSOLE_HOSTS=("conhost.exe","openconsole.exe")
_CMD_PROMPT_RX=re.compile(r"(?:[A-Za-z]:\\|\\\\)[^\r\n<>|\"*?]*>\Z")
_CUP_TEXT_RX=re.compile(r"\x1b\[\d*;?\d*[Hf]")
def _prompt_line(text):
    tail=_CUP_TEXT_RX.sub("\n",str(text or "")[-_SETTLE_TAIL_CHARS:])
    line=_ANSI_STRIP_RE.sub("",tail).replace("\r\n","\n")
    line=line[line.rfind("\n")+1:]
    return line[line.rfind("\r")+1:]
_CMD_ASKS_RX=re.compile(r"\bset\s*/p|%\w[^%\s]*%",re.I)
_POSIX_ASKS_RX=re.compile(r"\b(?:read|readarray|mapfile|vared|select|source|eval|exec|fc|bind|bindkey|zle|trap|emulate|autoload)\b|(?:^|[\s;&|({])\.\s")
def _tty_prompt(sess):
    fd=getattr(sess,"_master_fd",None)
    if _IS_WINDOWS or fd is None:return None
    try:
        if os.tcgetpgrp(fd)!=sess.proc.pid:return None
        state=termios.tcgetattr(fd)
    except (OSError,termios.error):return None
    if state[3]&termios.ICANON:return None
    tail=sess.peek()[-_SETTLE_TAIL_CHARS:]
    line=_plain_line(tail[tail.rfind("\n")+1:],getattr(sess,"cols",0)).rstrip()
    return (state,line) if line else None
_CONTINUATION_PROMPTS=(">",">>")
def _line_editor_waits(sess,command):
    before=getattr(sess,"_prompt_state",None)
    if before is None or _POSIX_ASKS_RX.search(str(command or "")):return False
    now=_tty_prompt(sess)
    return now==before and now[1] not in _CONTINUATION_PROMPTS
_CMD_BUILTINS=frozenset("assoc break cls color copy date del dir echo endlocal erase ftype md mkdir mklink move path pause prompt rd rem ren rename rmdir set setlocal start time title type ver verify vol".split())
_CMD_MOVES=frozenset("cd chdir pushd popd".split())
_CMD_HEAD_RX=re.compile(r"(?i)\bfor\s+(?:/[ldr]\s+)?%\w\s+in\s*\([^()]{0,2000}\)\s*do\b|\bif\s+(?:/i\s+)?(?:not\s+)?(?:(?:exist|defined|errorlevel)\s+[^\s()]{1,400}|[^\s()=]{1,400}\s{0,8}==\s{0,8}[^\s()=]{1,400}|[^\s()]{1,400}\s+(?:equ|neq|lss|leq|gtr|geq)\s+[^\s()]{1,400})|\belse\b")
_CMD_WORD_RX=re.compile(r"[\s@,;=]*([^\s@,;=<>]+)")
_CMD_TEXT_MAX=8192
_CMD_PROGRAMS_MAX=16
def _cmd_words(command):
    quoted=[]
    def keep(found):
        quoted.append(found.group(0).strip('"'))
        return "\x01"+chr(0xE000+len(quoted)-1)
    text=re.sub(r"\^.","x",command,flags=re.S)
    if text.count('"')>2000:return None
    text=_CMD_HEAD_RX.sub("&",re.sub(r'"[^"\n]*"?',keep,text))
    words=[]
    for piece in re.split(r"[&|()\n]",text):
        found=_CMD_WORD_RX.match(piece)
        if found:words.append(re.sub("\x01([\ue000-\uf8ff])",lambda m:quoted[ord(m.group(1))-0xE000],found.group(1)).lower())
    return words
def _cmd_cannot_wait(command,folder):
    if len(command)>_CMD_TEXT_MAX:return False
    words=_cmd_words(command)
    if not words:return False
    outside=[]
    moved=False
    for word in words:
        base=re.match(r"[a-z]+",word)
        name=base.group(0) if base and word[base.end():base.end()+1] in ("",".",":","\\","/","+") and not word.endswith((".exe",".com")) else word
        if name in _CMD_MOVES or re.fullmatch(r"[a-z]:",word):moved=True
        elif name not in _CMD_BUILTINS:outside.append(word)
    outside=set(outside)
    if outside and (moved or not folder) or len(outside)>_CMD_PROGRAMS_MAX:return False
    search=os.pathsep.join((folder,os.environ.get("PATH","")))
    for word in outside:
        found=shutil.which(os.path.join(folder,word),path=search) if os.sep in word or "/" in word else shutil.which(word,path=search)
        if not found or not found.lower().endswith((".exe",".com")):return False
    return True
def _child_names(pid):
    import ctypes
    from ctypes import wintypes
    class Entry(ctypes.Structure):
        _fields_=[("dwSize",wintypes.DWORD),("cntUsage",wintypes.DWORD),("th32ProcessID",wintypes.DWORD),("th32DefaultHeapID",ctypes.c_size_t),("th32ModuleID",wintypes.DWORD),("cntThreads",wintypes.DWORD),("th32ParentProcessID",wintypes.DWORD),("pcPriClassBase",ctypes.c_long),("dwFlags",wintypes.DWORD),("szExeFile",ctypes.c_wchar*260)]
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    for name in ("Process32FirstW","Process32NextW"):getattr(kernel,name).argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    snapshot=kernel.CreateToolhelp32Snapshot(2,0)
    if not snapshot or snapshot==wintypes.HANDLE(-1).value:return None
    names=[]
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(Entry)
        more=kernel.Process32FirstW(snapshot,ctypes.byref(entry))
        while more:
            if entry.th32ParentProcessID==pid and entry.th32ProcessID!=pid:names.append(entry.szExeFile.lower())
            more=kernel.Process32NextW(snapshot,ctypes.byref(entry))
    finally:kernel.CloseHandle(snapshot)
    return names
def _shell_at_prompt(sess,command):
    if not isinstance(sess,TerminalSession) or sess.elevated or sess.raw or getattr(sess,"task",""):return False
    if time.monotonic()-sess._last_output<_SETTLE_QUIET_SECONDS or getattr(sess,"_total_bytes",0)<=getattr(sess,"_input_total",0):return False
    if not _IS_WINDOWS:return _line_editor_waits(sess,command)
    if sess.shell_id!="cmd":return False
    line=_prompt_line(sess.peek())
    if not _CMD_PROMPT_RX.match(line):return False
    asked=str(command or "")
    if _CMD_ASKS_RX.search(asked.replace("^","")):return False
    if not _cmd_cannot_wait(asked,getattr(sess,"_job_folder","")):return False
    pid=sess._pty.pid if sess._pty is not None else sess.proc.pid
    names=_child_names(pid)
    return names is not None and not [name for name in names if name not in _CONSOLE_HOSTS]
def _note_job_folder(session_id):
    sess=_sessions.get(str(session_id or ""))
    if not _IS_WINDOWS or not isinstance(sess,TerminalSession) or sess.shell_id!="cmd":return
    line=_prompt_line(sess.peek())
    folder=line[:-1] if _CMD_PROMPT_RX.match(line) else ""
    sess._job_folder=folder if os.path.isdir(folder) else ""
def settle_job(session_id,job_key):
    key=str(job_key or "")
    job=get_job(key)
    if not job or not session_id or job["session_id"]!=str(session_id):return None
    if job["state"] not in ("running","pending"):return job
    sess=_sessions.get(session_id)
    if not isinstance(sess,TerminalSession):return None
    found=None
    for found in re.finditer(r"__LOYA_JOB__"+re.escape(key)+r"\|(-?\d{1,11})\|([^|\r\n]*)__END__",sess.peek()):pass
    if found:return finish_job(key,int(found.group(1)),found.group(2))
    if not sess.alive() or _shell_at_prompt(sess,job["command"]):return mark_job(key,"orphaned")
    return None
def shared_sessions():
    with _lock:items=list(_sessions.values())
    return [dict({"session_id":s.id,"shell_id":s.shell_id,"label":getattr(s,"label","") or "","backend":session_backend(s),"raw":bool(getattr(s,"raw",False)),"cols":int(getattr(s,"cols",0) or 0)},**session_project_fields(s)) for s in items if isinstance(s,TerminalSession) and not s.elevated and s.alive()]
PROJECT_UID_RX=re.compile(r"pj_[0-9a-f]{16}\Z")
def clean_project_uid(value):
    text=str(value or "").strip()
    return text if PROJECT_UID_RX.match(text) else ""
def session_project_fields(sess):
    return {"project_uid":str(getattr(sess,"project_uid","") or ""),"project_name":str(getattr(sess,"project_name","") or ""),"project_color":str(getattr(sess,"project_color","") or ""),"project_target_id":str(getattr(sess,"project_target_id","") or ""),"project_target_name":str(getattr(sess,"project_target_name","") or ""),"tag":clean_session_tag(getattr(sess,"tag",""))}
SESSION_TAGS=("local","lab","client")
def clean_session_tag(value):
    text=str(value or "").strip().lower()
    return text if text in SESSION_TAGS else ""
def set_session_tag(session_id,tag):
    with _lock:
        sess=_sessions.get(session_id)
        if sess is None:return {"session_id":str(session_id or ""),"tag":"","found":False}
        sess.tag=clean_session_tag(tag)
        return {"session_id":sess.id,"tag":sess.tag,"found":True}
def _tag_entry_fields(raw):
    tag=clean_session_tag(raw.get("tag"))
    return {"tag":tag} if tag else {}
def _project_view(project_uid):
    from Cores.Services.projects import store as _project_store
    view=_project_store.by_uid(project_uid)
    return view if isinstance(view,dict) else None
def _project_binding_state(project_uid,target_id):
    try:
        from Cores.Services.projects import binding as _project_binding
        state=_project_binding.binding_state(project_uid,target_id)
    except Exception:return {}
    return state if isinstance(state,dict) else {}
def _bound_target_name(state,target_id):
    target=state.get("target") if isinstance(state.get("target"),dict) else {}
    if str(target.get("target_id") or "")==target_id:return str(target.get("name") or "")[:200]
    for item in state.get("targets") if isinstance(state.get("targets"),list) else []:
        if isinstance(item,dict) and str(item.get("target_id") or "")==target_id:return str(item.get("name") or "")[:200]
    return ""
def bind_session(session_id,project_uid,target_id=""):
    sess=_get(session_id)
    uid=clean_project_uid(project_uid)
    if not uid:raise ValueError("Unknown project.")
    view=_project_view(uid)
    if not view:raise ValueError("That project no longer exists.")
    wanted=str(target_id or "").strip()[:80] or str(view.get("default_target_id") or "").strip()[:80]
    name=_bound_target_name(_project_binding_state(uid,wanted),wanted) if wanted else ""
    with _lock:
        sess.project_uid=uid
        sess.project_target_id=wanted
        sess.project_target_name=name
        sess.project_name=str(view.get("name") or "")[:120]
        sess.project_color=str(view.get("color") or "")[:20]
    return session_binding(session_id)
def unbind_session(session_id):
    sess=_get(session_id)
    with _lock:
        for field in ("project_uid","project_target_id","project_target_name","project_name","project_color"):setattr(sess,field,"")
    _pivot().release_session(sess.id)
    return {"session_id":sess.id,"project_uid":"","target_id":""}
def session_binding(session_id):
    sess=_sessions.get(str(session_id or ""))
    uid=str(getattr(sess,"project_uid","") or "") if sess is not None else ""
    if not uid:return None
    return {"session_id":sess.id,"project_uid":uid,"target_id":str(getattr(sess,"project_target_id","") or ""),"target_name":str(getattr(sess,"project_target_name","") or ""),"project_name":str(getattr(sess,"project_name","") or ""),"project_color":str(getattr(sess,"project_color","") or "")}
def job_project(job_key):
    con=_job_con()
    try:
        row=con.execute("SELECT project_uid FROM TerminalJobs WHERE job_key=?",(str(job_key or ""),)).fetchone()
    finally:
        con.close()
    return str(row[0] or "") if row else ""
def shared_session(session_id):
    sess=_sessions.get(session_id)
    if not isinstance(sess,TerminalSession) or sess.elevated:raise ValueError("Unknown terminal session.")
    return sess
def end_session(session_id):
    sess=shared_session(session_id)
    for job in list_jobs(session_id):
        if job["state"] in ("running","pending"):mark_job(job["job_key"],"killed")
    if _IS_WINDOWS and sess.alive() and sess._pty is None:kill_job_tree(sess.proc.pid)
    return close_session(session_id)
def peek_output(session_id):
    session=_sessions.get(session_id)
    if session is None:return None
    return session.peek()
# Plain text of raw terminal output, for readers that are not the panel (the AI's terminal_read). Line editors (zsh ZLE with
# syntax highlighting, bash readline) repaint the typed line with backspaces and cursor moves and wrap it with " \r"; each line
# is replayed on a `cols`-wide row so the result is what a terminal shows. LOYA's hidden job markers and their echo are removed.
_PLAIN_SEQ_RE=re.compile(r"\x1b(?:\[([0-9;?:>=!]*)[ -/]*([@-~])|\][^\x07\x1b]*(?:\x07|\x1b\\)?|[PX^_].*?(?:\x1b\\|$)|[()*+#%].?|.?)",re.S)
_JOB_RESULT_RE=re.compile(r"__LOYA_JOB__[0-9a-z]+\|-?\d+\|[^|\r\n]*__END__")
_JOB_ECHO_RE=re.compile(r"(?:(?:;?printf '|;\$LoyaOk=\$\?;Write-Output \")__LOYA_JOB__|;__lj j[0-9a-z]{1,24} \$\?).*$")
CMD_MARKER_KINDS=("code","loop","zero-level","zero-one","zero-strict","keep-strict","clear-level","clear-strict")
def cmd_marker_text(kind):
    def say(value):return "echo {K}^|"+value+"^|%~fm__END__"
    def end(value):return "&echo {K}__DONE__&exit "+value+'"&set {K}='
    head="set {K}=1&call set {K}=%^ERRORLEVEL%"
    shell='&"%COMSPEC%" /q /d /s /c "'
    if kind=="code":return head+shell+"for %m in (.)do "+say("%{K}%")+end("%{K}%")
    if kind=="loop":return head+shell+"(if %{K}%==0 for %m in (.)do "+say("0")+")"+end("%{K}%")
    success,failure=kind.split("-")
    good={"zero":say("0"),"keep":say("%a"),"clear":"if %a==0 "+say("0")}[success]
    bad={"level":"if %a==0 ("+say("1")+")else "+say("%a"),"one":say("1"),"strict":"if %a==0 "+say("1")}[failure]
    return head+";%^{K}%"+shell+'for /f "tokens=1,2 delims=;" %a in ("%{K}%")do for %m in (.)do (if %b==1 ('+good+")else "+bad+")"+end("%a")
_CMD_WRAP=r"(?:\r\n\x1b\[\d+;\d+H[^\r\n\x1b])?"
def _cmd_literal(text):return "".join(re.escape(char)+_CMD_WRAP for char in text)
_CMD_KEY=_cmd_literal("__LOYA_JOB__")+"(?:[0-9a-z]"+_CMD_WRAP+"){1,24}"
def _cmd_shared(texts):
    groups={}
    for text in texts:groups.setdefault(text[:1],[]).append(text[1:])
    parts=[]
    for char,rest in groups.items():
        shown=_CMD_KEY if char=="\0" else _cmd_literal(char)
        parts.append("" if not char else shown+("".join(_CMD_KEY if c=="\0" else _cmd_literal(c) for c in rest[0]) if len(rest)==1 else _cmd_shared(rest)))
    return parts[0] if len(parts)==1 else "(?:"+"|".join(parts)+")"
_CMD_ECHO_RE=re.compile("(?:&"+_CMD_WRAP+"){0,2}"+_cmd_shared([cmd_marker_text(kind).replace("{K}","\0") for kind in CMD_MARKER_KINDS])+"|(?:^|\x07|\x1b\\[[0-9;?]*[A-Za-z])"+_CMD_KEY+_cmd_literal("__DONE__")+"\r?\n?",re.M)
def stricter_confirm(*modes):
    return next((mode for mode in ("always","risky","never") if mode in modes),"risky")
CMD_LINE_MAX=8190
CMD_LINE_RESERVE=160
def cmd_marker_fits(line):
    return len(line.encode("utf-8","replace"))+CMD_LINE_RESERVE<=CMD_LINE_MAX
def cmd_job_lines(command,job_key):
    yield command
    for line in _cmd_marked_lines(command,job_key):
        if cmd_marker_fits(line):yield line
def _cmd_marked_lines(command,job_key):
    key="__LOYA_JOB__"+job_key
    for kind in CMD_MARKER_KINDS:
        marker=cmd_marker_text(kind).replace("{K}",key)
        yield command+("&" if kind=="code" else "&&")+marker
        if kind in ("zero-level","loop"):yield command+"\r\n"+marker
        if kind in ("code","loop") and command.rstrip().endswith("&"):yield command+marker
_PLAIN_MAX_DOWN=2000
def _plain_number(params):
    return int(params[:6]) if params and params.isascii() and params.isdigit() else 0
def _plain_line(line,cols):
    width=cols if cols and cols>=20 else 80
    rows=[[]];row=col=0;wrap=False;i=0
    while i<len(line):
        ch=line[i]
        if ch=="\x1b":
            m=_PLAIN_SEQ_RE.match(line,i)
            i=m.end() if m and m.end()>i else i+1
            if m and m.group(2) and not (m.group(1) or "").startswith(("?",">")):
                final=m.group(2);params=m.group(1) or "";mode=_plain_number(params);n=max(1,mode)
                if final=="D":col=max(0,col-n);wrap=False
                elif final=="C":col=min(width-1,col+n);wrap=False
                elif final=="G":col=min(width-1,n-1);wrap=False
                elif final=="A":row=max(0,row-n);wrap=False
                elif final=="B":
                    row=min(row+n,max(len(rows)-1,_PLAIN_MAX_DOWN));wrap=False
                    while len(rows)<=row:rows.append([])
                elif final=="K" and mode==0:del rows[row][col:]
                elif final=="K" and mode==2:rows[row].clear()
                elif final=="J" and mode==0:del rows[row][col:];del rows[row+1:]
            continue
        i+=1
        if ch=="\r":col=0;wrap=False;continue
        if ch=="\b":col=max(0,col-1);wrap=False;continue
        if ch=="\t":col=min(width-1,(col//8+1)*8);continue
        if ord(ch)<32 or ch=="\x7f":continue
        wide=2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if wrap or (wide==2 and col==width-1):
            row+=1;col=0;wrap=False
            if len(rows)<=row:rows.append([])
        cells=rows[row]
        while len(cells)<col+wide:cells.append(" ")
        cells[col]=ch
        if wide==2:cells[col+1]=""
        col+=wide
        if col>=width:col=width-1;wrap=True
    return "".join("".join(r) for r in rows)
def peek_plain(session_id):
    session=_sessions.get(session_id)
    if session is None:return None
    return plain_terminal_text(session.peek(),getattr(session,"cols",0))
def plain_terminal_text(text,cols=0):
    out=[]
    for line in _CMD_ECHO_RE.sub("",str(text or "")).split("\n"):
        plain=_JOB_RESULT_RE.sub("",_plain_line(line,cols))
        echo=_JOB_ECHO_RE.search(plain)
        plain=(plain[:echo.start()] if echo else plain).rstrip()
        if plain or not _JOB_RESULT_RE.search(line):out.append(plain)
    return "\n".join(out)
def read_output(session_id):
    return _get(session_id).read()
def resize_session(session_id,cols,rows):
    return _get(session_id).resize(cols,rows)
def session_alive(session_id):
    sess=_sessions.get(session_id)
    return bool(sess) and sess.alive()
def session_exit_code(session_id):
    sess=_sessions.get(session_id)
    if not sess or sess.alive():return None
    proc=getattr(sess,"proc",None)
    return None if proc is None else proc.returncode
def _pivot():
    from Cores.Services import pivot_profiles as _pivot_profiles
    return _pivot_profiles
def _terminal_closed_hooks(session_id):
    try:
        from Cores.Services import ext_cli_launch as _cli_launch
        return _cli_launch.terminal_closed(session_id)
    except Exception:return 0
def close_session(session_id):
    sess=_sessions.pop(session_id,None)
    if not sess:return False
    _pivot().release_session(session_id)
    _terminal_closed_hooks(session_id)
    sess.close()
    try:reap_running_jobs(session_id)
    except Exception:pass
    return True
def close_all_sessions():
    with _lock:
        ids=list(_sessions.keys())
    for sid in ids:close_session(sid)
def launch_elevated(shell_id=None):
    shells=list_shells()
    ids={s["id"] for s in shells}
    if shell_id not in ids:shell_id=shells[0]["id"]
    if _IS_WINDOWS:
        try:
            sess=ElevatedSession(shell_id)
            with _lock:
                sess.label=_free_label("ADMIN")
                _sessions[sess.id]=sess
            return True,{"kind":"session","session_id":sess.id}
        except Exception as e:
            return False,f"Elevation failed: {e}"
    info=elevation_available()
    method=info["method"]
    if method in ("sudo","pkexec"):
        command=_sudo_command(shell_id) if method=="sudo" else ["pkexec"]+_shell_command(shell_id)
        try:
            sess=TerminalSession(shell_id,command=command)
            sess.elevated=True
            with _lock:
                sess.label=_free_label("ROOT")
                _sessions[sess.id]=sess
            return True,{"kind":"session","session_id":sess.id,"method":method}
        except Exception as e:
            return False,f"{method} launch failed: {e}"
    return False,"No elevation mechanism available on this system."
JOB_STATES=("pending","running","done","failed","killed","orphaned","skipped","superseded")
_BACKGROUND_SESSION_PREFIXES=("batch:","chain:")
def _is_tab_session(session_id):
    sid=str(session_id or "")
    return bool(sid) and not sid.startswith(_BACKGROUND_SESSION_PREFIXES)
_JOB_LIST_LIMIT=500
# skip_reason and chain_name (v14) are additive: older readers that pick columns by name keep working.
_JOB_COLUMNS="id,job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,cwd,bytes_out,chain_id,chain_pos,skip_reason,chain_name,runner_pid,target_id,profile,project_uid"
_kept_jobs=set()
_owned_jobs=set()
_reattach_threads={}
_kept_report={"finished":[],"running":[]}
_reap_lock=threading.Lock()
_RUNNER_WATCH_SECONDS=0.5
def _job_now():
    return datetime.now(timezone.utc).isoformat()
_job_columns_ok=set()
def _job_con():
    con=common_db.connect(common_db.db_path(),timeout=5)
    common_db.ensure_schema(con)
    path=common_db.db_path()
    if path not in _job_columns_ok:
        # Self-heal the v14 columns once per DB file, in case its user_version was written by a build without that migration.
        try:
            have={r[1] for r in con.execute("PRAGMA table_info(TerminalJobs)").fetchall()}
            for col,kind in (("skip_reason","TEXT"),("chain_name","TEXT"))+tuple(common_db.JOB_RUNNER_COLUMNS)+tuple(common_db.RUN_PROFILE_COLUMNS)+_project_job_columns():
                if col not in have:con.execute("ALTER TABLE TerminalJobs ADD COLUMN "+col+" "+kind)
            con.commit()
            _job_columns_ok.add(path)
        except Exception:
            pass
    return con
def _project_job_columns():
    pairs=getattr(common_db,"PROJECT_UID_COLUMNS",(("TerminalJobs","project_uid"),))
    return tuple((column,"TEXT") for table,column in pairs if table=="TerminalJobs")
def _job_row(row):
    if not row:return None
    job=dict(zip(_JOB_COLUMNS.split(","),row))
    job["project_uid"]=job.get("project_uid") or ""
    job["detached"]=bool(job.pop("runner_pid",None))
    target_id,name=job.pop("target_id",None) or "",job.pop("profile",None) or ""
    job["profile"]={"target_id":target_id,"name":name} if target_id or name else None
    job["kept"]=job["job_key"] in _kept_jobs
    job["needs_secret"]=_REDACTION in str(job.get("command") or "")
    return job
def known_secret_values():
    try:
        from Cores.Services import mcp_local_service as _mcp_local
        return _mcp_local.live_secret_values()
    except Exception:return []
def command_secret_values(command,secrets=None):
    body=str(command or "")
    found=[secret for secret in (known_secret_values() if secrets is None else secrets) if secret and secret in body]
    captured=[]
    redact_secrets(body,captured)
    for label,match in captured:
        end=match.start(2) if label=="private key" else match.start(3) if label=="connection string" else match.end()
        value=body[match.end(1):end].strip().strip("'\"")
        if value and value!=_REDACTION:found.append(value)
    return sorted(set(found),key=lambda value:(-len(value),value))
def history_hidden_line(shell_id,command,line,secrets=None):
    text=str(line or "")
    if shell_id=="cmd" or text[:1] in (" ","\t") or not command_secret_values(command,secrets):return text
    return " "+text
def scrub_known_secrets(text,secrets=None):
    for secret in known_secret_values() if secrets is None else secrets:text=text.replace(secret,_REDACTION)
    return text
_secret_placeholder_cache={"signature":None,"pairs":()}
_secret_placeholder_lock=threading.Lock()
def _collect_secret_placeholders():
    from Cores.Bridge import mcp_app_tools as _app_tools
    from Cores.Services import mcp_local_service as _mcp_local
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import resolve as _resolve
    config=_element_config.load()
    elements=config.get("elements") or {}
    names=_app_tools.secret_element_names(config)
    masks=_mcp_local._secret_masks()
    found={}
    def keep(key,value):
        text="" if isinstance(value,(dict,list)) else str(value or "").strip()
        lower=str(key or "").strip().strip("{}").strip().lower()
        if len(text)>=_mcp_local.SECRET_MIN_LENGTH and text not in masks and lower:found.setdefault(text,"{"+str((elements.get(lower) or {}).get("name") or lower)+"}")
    for lower,definition in elements.items():
        if definition.get("secret"):
            for choice in definition.get("choices") or []:
                if isinstance(choice,dict):keep(lower,choice.get("value"))
    for workspace_id in _mcp_local._workspace_ids():
        for row in _resolve.workspace_rows(workspace_id,config):
            for key,values in _app_tools.secret_direct_values(row,config).items():
                for value in values:keep(key,value)
            for key,value in (row.get("values") or {}).items():
                if _app_tools.is_secret_name(key,names):keep(key,value)
    return found
def secret_placeholders():
    try:
        from Cores.Services import mcp_local_service as _mcp_local
        signature=_mcp_local._workspace_signature()
    except Exception:return ()
    with _secret_placeholder_lock:
        if _secret_placeholder_cache["signature"]==signature:return _secret_placeholder_cache["pairs"]
    try:found=_collect_secret_placeholders()
    except Exception:found={}
    pairs=tuple(sorted(found.items(),key=lambda pair:(-len(pair[0]),pair[0])))
    with _secret_placeholder_lock:_secret_placeholder_cache.update(signature=signature,pairs=pairs)
    return pairs
def placeholder_text(command,pairs):
    text=str(command or "")
    for value,placeholder in pairs or ():
        if value and value in text:text=text.replace(value,placeholder)
    return text
def _is_secret_element_key(name):
    try:
        from Cores import secret_keys as _secret_keys
        return _secret_keys.is_secret_key(name)
    except Exception:return False
def secret_value_placeholders(values,secret_values=()):
    secrets={str(value) for value in secret_values or () if str(value or "").strip()}
    pairs={}
    for key,value in values.items() if isinstance(values,dict) else ():
        text="" if isinstance(value,(dict,list)) else str(value or "").strip()
        name=str(key or "").strip().strip("{}").strip()
        if len(text)>=3 and name and (text in secrets or _is_secret_element_key(name)):pairs.setdefault(text,"{"+name+"}")
    return tuple(sorted(pairs.items(),key=lambda pair:(-len(pair[0]),pair[0])))
def stored_job_command(command,placeholders=None,secrets=None):
    text=placeholder_text(command,secret_placeholders() if placeholders is None else placeholders)
    return scrub_known_secrets(redact_secrets(text,keep_placeholders=True)[0],secrets)
_jobs_scrubbed=set()
def scrub_stored_jobs():
    con=_job_con()
    try:
        rows=con.execute("SELECT job_key,label,command FROM TerminalJobs").fetchall()
        changes=[]
        placeholders=secret_placeholders() if rows else ()
        secrets=known_secret_values() if rows else []
        for job_key,label,command in rows:
            new_label=stored_job_command(label,placeholders,secrets)[:80] if label else label
            new_command=stored_job_command(command,placeholders,secrets) if command else command
            if new_label!=label or new_command!=command:changes.append((new_label,new_command,job_key))
        if changes:
            con.executemany("UPDATE TerminalJobs SET label=?,command=? WHERE job_key=?",changes)
            con.commit()
    finally:
        con.close()
    return len(changes)
def _scrub_jobs_once():
    path=common_db.db_path()
    if path in _jobs_scrubbed or common_db.db_locked():return
    _jobs_scrubbed.add(path)
    try:scrub_stored_jobs()
    except Exception:_jobs_scrubbed.discard(path)
def _job_label(command):
    text=str(command or "").strip()
    if not text:return "command"
    return text.splitlines()[0].strip()[:80]
def _osint_key_files(command,started):
    try:
        from Cores.Services.tools import osint_keys as _osint_keys
        return _osint_keys.job_started(command) if started else _osint_keys.job_ended(command)
    except Exception:return 0
def start_job(job_key,session_id,command,source="terminal",stored_command=""):
    key=str(job_key or "").strip()
    if not key:raise ValueError("A job key is required.")
    _osint_key_files(command,True)
    audit_command(stored_command or command,source,session_id)
    _note_job_folder(session_id)
    stored=stored_job_command(stored_command or command)
    binding=session_binding(session_id) or {"project_uid":"","target_id":"","target_name":""}
    con=_job_con()
    try:
        if _is_tab_session(session_id):con.execute("UPDATE TerminalJobs SET state='superseded',ended_at=? WHERE session_id=? AND job_key<>? AND state IN ('running','pending')",(_job_now(),str(session_id),key))
        con.execute("INSERT OR REPLACE INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,cwd,bytes_out,chain_id,chain_pos,target_id,profile,project_uid) VALUES(?,?,?,?,?,'running',NULL,?,NULL,NULL,0,NULL,NULL,?,?,?)",(key,str(session_id or ""),_job_label(stored),stored,str(source or "terminal"),_job_now(),binding["target_id"] or None,binding["target_name"] or None,binding["project_uid"] or None))
        con.commit()
    finally:
        con.close()
    return get_job(key)
def finish_job(job_key,exit_code=None,cwd="",bytes_out=0,state="",ended_at=None):
    key=str(job_key or "").strip()
    if not key:return None
    code=None if exit_code is None else int(exit_code)
    resolved=state if state in JOB_STATES else ("done" if code==0 else "failed" if code is not None else "orphaned")
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET state=?,exit_code=?,ended_at=?,cwd=?,bytes_out=? WHERE job_key=?",(resolved,code,str(ended_at or "") or _job_now(),str(cwd or ""),int(bytes_out or 0),key))
        con.commit()
    finally:
        con.close()
    job=get_job(key)
    if job and resolved not in ("running","pending"):_osint_key_files(job.get("command"),False)
    return job
def mark_job(job_key,state):
    if state not in JOB_STATES:raise ValueError("Unknown job state.")
    key=str(job_key or "").strip()
    ended=None if state=="running" else _job_now()
    query="UPDATE TerminalJobs SET state=?,ended_at=? WHERE job_key=?"+(" AND state IN ('running','pending')" if state=="superseded" else "")
    con=_job_con()
    try:
        con.execute(query,(state,ended,key))
        con.commit()
    finally:
        con.close()
    job=get_job(key)
    if job and state not in ("running","pending"):_osint_key_files(job.get("command"),False)
    return job
def get_job(job_key):
    con=_job_con()
    try:
        row=con.execute("SELECT "+_JOB_COLUMNS+" FROM TerminalJobs WHERE job_key=?",(str(job_key or ""),)).fetchone()
    finally:
        con.close()
    return _job_row(row)
def list_jobs(session_id=None,limit=200,project_uid=""):
    try:limit=max(1,min(int(limit or 200),_JOB_LIST_LIMIT))
    except (TypeError,ValueError):limit=200
    query="SELECT "+_JOB_COLUMNS+" FROM TerminalJobs"
    clauses,params=[],[]
    if session_id:
        clauses.append("session_id=?")
        params.append(str(session_id))
    if project_uid:
        clauses.append("project_uid=?")
        params.append(clean_project_uid(project_uid) or "-")
    if clauses:query+=" WHERE "+" AND ".join(clauses)
    query+=" ORDER BY id DESC LIMIT ?"
    params.append(limit)
    _scrub_jobs_once()
    con=_job_con()
    try:
        rows=con.execute(query,params).fetchall()
    finally:
        con.close()
    return [_job_row(r) for r in rows]
def delete_job(job_key):
    con=_job_con()
    try:
        changed=con.execute("DELETE FROM TerminalJobs WHERE job_key=?",(str(job_key or ""),)).rowcount
        con.commit()
    finally:
        con.close()
    return changed>0
def clear_finished_jobs(session_id=None):
    query="DELETE FROM TerminalJobs WHERE state NOT IN ('running','pending')"
    params=[]
    if session_id:
        query+=" AND session_id=?"
        params.append(str(session_id))
    con=_job_con()
    try:
        changed=con.execute(query,params).rowcount
        con.commit()
    finally:
        con.close()
    return changed
def _reap_session_jobs(session_id):
    con=_job_con()
    try:
        commands=[row[0] for row in con.execute("SELECT command FROM TerminalJobs WHERE state IN ('running','pending') AND session_id=?",(str(session_id),)).fetchall()]
        changed=con.execute("UPDATE TerminalJobs SET state='orphaned',ended_at=? WHERE state IN ('running','pending') AND session_id=?",(_job_now(),str(session_id))).rowcount
        con.commit()
    finally:
        con.close()
    for command in commands:_osint_key_files(command,False)
    return changed
def reap_running_jobs(session_id=None):
    if session_id:return _reap_session_jobs(session_id)
    with _reap_lock:
        con=_job_con()
        try:
            rows=con.execute("SELECT job_key,session_id,label,command,runner_pid FROM TerminalJobs WHERE state IN ('running','pending') ORDER BY id ASC").fetchall()
        finally:
            con.close()
        with _lock:live_sessions=set(_sessions)
        with _batch_lock:busy=set(_owned_jobs)|set(_reattach_threads)
        changed=0
        for key,row_session,label,command,runner_pid in rows:
            if key in busy or str(row_session or "") in live_sessions:continue
            if runner_pid:
                outcome=_reattach_runner_job(key,int(runner_pid),label or _job_label(command))
                if outcome!="running":changed+=1
                continue
            mark_job(key,"orphaned")
            changed+=1
        return changed
def _report_entry(job_key,label):
    job=get_job(job_key) or {}
    return {"job_key":job_key,"label":str(label or "")[:120],"state":job.get("state") or "","exit_code":job.get("exit_code")}
def _reattach_runner_job(job_key,pid,label):
    log_path,result_path=runner_paths(job_key)
    result=read_runner_result(result_path)
    with _batch_lock:_kept_jobs.add(job_key)
    if result and result.get("state") in ("finished","failed"):
        _finish_runner_job(job_key,log_path,result_path)
        with _batch_lock:_kept_report["finished"].append(_report_entry(job_key,label))
        return "finished"
    if runner_alive(pid,job_key):
        with _batch_lock:
            _batch_outputs[job_key]={"tail":"","total":0,"path":None,"log":log_path}
            thread=threading.Thread(target=_watch_reattached,args=(job_key,pid,log_path,result_path),name="loya-kept-job",daemon=True)
            _reattach_threads[job_key]=thread
            _kept_report["running"].append({"job_key":job_key,"label":str(label or "")[:120],"state":"running","exit_code":None})
        thread.start()
        return "running"
    if os.path.exists(log_path):_batch_store_output(job_key,read_runner_log(log_path))
    _drop_runner_files(log_path,result_path)
    mark_job(job_key,"orphaned")
    with _batch_lock:_kept_report["finished"].append(_report_entry(job_key,label))
    return "orphaned"
def _finish_runner_job(job_key,log_path,result_path):
    result=read_runner_result(result_path) or {}
    started,code,text=collect_runner_job(job_key,log_path,result_path)
    if not started:return finish_job(job_key,None,"",0,"failed",result.get("ended_at"))
    killed=(get_job(job_key) or {}).get("state")=="killed"
    return finish_job(job_key,code,"",len(text),"killed" if killed else "",result.get("ended_at"))
def _watch_reattached(job_key,pid,log_path,result_path):
    try:
        while runner_alive(pid,job_key):time.sleep(_RUNNER_WATCH_SECONDS)
        _finish_runner_job(job_key,log_path,result_path)
    except Exception:
        pass
    finally:
        with _batch_lock:_reattach_threads.pop(job_key,None)
def _reattach_watchers():
    with _batch_lock:return list(_reattach_threads)
def kept_jobs_report():
    with _batch_lock:
        report={"finished":list(_kept_report["finished"]),"running":list(_kept_report["running"])}
        _kept_report["finished"].clear()
        _kept_report["running"].clear()
    return report
def interrupt_session(session_id):
    sess=_sessions.get(session_id)
    if not sess:return False
    return bool(sess.write("\x03"))
_BATCH_MAX_OUTPUT=512*1024
_BATCH_DEFAULT_CONCURRENCY=4
_BATCH_MAX_CONCURRENCY=16
_batch_outputs={}
_batch_procs={}
_batch_lock=threading.Lock()
def _one_shot_command(shell_id,text):
    if _IS_WINDOWS:
        if shell_id=="pwsh":return ["pwsh.exe","-NoLogo","-NoProfile","-Command",text]
        if shell_id=="powershell":return ["powershell.exe","-NoLogo","-NoProfile","-Command",text]
        return ["cmd.exe","/c",text]
    if shell_id=="pwsh" and shutil.which("pwsh"):return [shutil.which("pwsh"),"-NoLogo","-NoProfile","-Command",text]
    return [_posix_shell_path(shell_id),"-lc",text]
_POSIX_STDIN_SHELLS=frozenset(("bash","zsh","sh","dash","ksh","mksh","ash","yash","busybox"))
POSIX_STDIN_SCRIPT='eval "$(cat)" </dev/null'
POWERSHELL_STDIN_SCRIPT="Invoke-Expression ((New-Object System.IO.StreamReader([Console]::OpenStandardInput(),(New-Object System.Text.UTF8Encoding($false)))).ReadToEnd()+[char]10+'if(-not $?){exit 1}')"
CMD_STDIN_COMMAND=["cmd.exe","/q","/k","@echo off"]
def _oem_codec():
    try:
        import ctypes
        return "cp"+str(int(ctypes.windll.kernel32.GetOEMCP()))
    except Exception:return "cp437"
def _cmd_stdin_bytes(text):
    lines=str(text).replace("\r\n","\n").replace("\r","\n")
    try:return (lines.replace("\n","\r\n")+"\r\nexit\r\n").encode(_oem_codec())
    except (UnicodeError,LookupError):return None
def one_shot_spec(shell_id,text):
    text=str(text)
    if _IS_WINDOWS:
        if shell_id in ("pwsh","powershell"):return [shell_id+".exe","-NoLogo","-NoProfile","-Command",POWERSHELL_STDIN_SCRIPT],text.encode("utf-8")
        data=_cmd_stdin_bytes(text)
        if data is None:return _one_shot_command(shell_id,text),None
        return list(CMD_STDIN_COMMAND),data
    if shell_id=="pwsh" and shutil.which("pwsh"):return [shutil.which("pwsh"),"-NoLogo","-NoProfile","-Command",POWERSHELL_STDIN_SCRIPT],text.encode("utf-8")
    path=_posix_shell_path(shell_id)
    if os.path.basename(path).lower() in _POSIX_STDIN_SHELLS:return [path,"-lc",POSIX_STDIN_SCRIPT],text.encode("utf-8")
    return _one_shot_command(shell_id,text),None
_SPILL_DIR_NAME="job_output"
_SPILL_THRESHOLD=_BATCH_MAX_OUTPUT
def _spill_dir():
    path=os.path.join(common_db.data_dir(),_SPILL_DIR_NAME)
    os.makedirs(path,exist_ok=True)
    return path
def _spill_path(job_key):
    safe=re.sub(r"[^A-Za-z0-9_-]","",str(job_key or ""))[:64]
    if not safe:return None
    return os.path.join(_spill_dir(),safe+".txt")
def _batch_store_output(job_key,text):
    body=str(text or "")
    path=None
    if len(body)>_SPILL_THRESHOLD:
        try:
            path=_spill_path(job_key)
            if path:
                data=body.encode("utf-8",errors="replace")
                if common_db.encryption_configured():
                    # Encryption at rest on: the spilled output (it can hold credentials) is an AES-GCM stream, never plaintext.
                    from Cores import crypto_store as _cs
                    key=common_db.session_key()
                    if key is None:raise common_db.DatabaseLocked(common_db.ENCRYPTED_MESSAGE)
                    data=_cs.encrypt_bytes(data,key)
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
                with os.fdopen(fd,"wb") as handle:handle.write(data)
        except Exception:
            path=None
    with _batch_lock:
        _batch_outputs[job_key]={"tail":body[-_BATCH_MAX_OUTPUT:],"total":len(body),"path":path}
_RUNNER_SCRIPT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"job_runner.py")
_RUNNER_KILL_GRACE=1.5
def detached_jobs_enabled():
    return not common_db.encryption_configured()
def runner_paths(job_key):
    safe=re.sub(r"[^A-Za-z0-9_-]","",str(job_key or ""))[:64]
    if not safe:raise ValueError("A job key is required.")
    base=os.path.join(_spill_dir(),safe)
    return base+".log",base+".json"
def runner_command_path(result_path):
    return os.path.splitext(str(result_path))[0]+".command.json"
def _write_runner_command(command_path,command_argv,command_input=None):
    argv=[str(part) for part in command_argv]
    body=argv if command_input is None else {"argv":argv,"input":base64.b64encode(bytes(command_input)).decode("ascii")}
    descriptor=os.open(command_path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"wb") as handle:handle.write(json.dumps(body).encode("utf-8"))
def _runner_argv(log_path,result_path,command_path):
    return [sys.executable,"-I",_RUNNER_SCRIPT,"--log",log_path,"--result",result_path,"--command-file",command_path]
def spawn_runner(log_path,result_path,command_argv,command_input=None):
    command_path=runner_command_path(result_path)
    for path in (log_path,result_path,command_path):
        try:os.remove(path)
        except FileNotFoundError:pass
    try:_write_runner_command(command_path,command_argv,command_input)
    except OSError:pass
    argv=_runner_argv(log_path,result_path,command_path)
    quiet={"stdin":subprocess.DEVNULL,"stdout":subprocess.DEVNULL,"stderr":subprocess.DEVNULL,"close_fds":True}
    if not _IS_WINDOWS:return subprocess.Popen(argv,start_new_session=True,**quiet)
    flags=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW
    try:return subprocess.Popen(argv,creationflags=flags|subprocess.CREATE_BREAKAWAY_FROM_JOB,**quiet)
    except OSError:return subprocess.Popen(argv,creationflags=flags,**quiet)
def _windows_process_alive(pid):
    import ctypes
    kernel32=ctypes.windll.kernel32
    handle=kernel32.OpenProcess(0x1000,False,int(pid))
    if not handle:return False
    try:
        code=ctypes.c_ulong(0)
        return bool(kernel32.GetExitCodeProcess(handle,ctypes.byref(code))) and code.value==259
    finally:
        kernel32.CloseHandle(handle)
def pid_alive(pid):
    try:pid=int(pid or 0)
    except (TypeError,ValueError):return False
    if pid<=0:return False
    if _IS_WINDOWS:return _windows_process_alive(pid)
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    except PermissionError:return True
    except OSError:return False
    try:
        with open("/proc/"+str(pid)+"/stat","rb") as handle:return handle.read().rsplit(b")",1)[-1].split()[0]!=b"Z"
    except OSError:return True
def _process_identity(pid):
    if _IS_WINDOWS:
        import ctypes
        kernel32=ctypes.windll.kernel32
        handle=kernel32.OpenProcess(0x1000,False,int(pid))
        if not handle:return None
        try:
            buffer=ctypes.create_unicode_buffer(1024)
            size=ctypes.c_ulong(1024)
            return buffer.value.lower() if kernel32.QueryFullProcessImageNameW(handle,0,buffer,ctypes.byref(size)) else None
        finally:
            kernel32.CloseHandle(handle)
    try:
        with open("/proc/"+str(int(pid))+"/cmdline","rb") as handle:return handle.read().decode("utf-8",errors="ignore").lower()
    except OSError:return None
def process_started_at(pid):
    try:pid=int(pid or 0)
    except (TypeError,ValueError):return None
    if pid<=0:return None
    if _IS_WINDOWS:
        import ctypes
        kernel32=ctypes.windll.kernel32
        handle=kernel32.OpenProcess(0x1000,False,pid)
        if not handle:return None
        try:
            created,exited,kernel_time,user_time=(ctypes.c_ulonglong(0) for _ in range(4))
            if not kernel32.GetProcessTimes(handle,ctypes.byref(created),ctypes.byref(exited),ctypes.byref(kernel_time),ctypes.byref(user_time)):return None
            return int(created.value) or None
        finally:
            kernel32.CloseHandle(handle)
    try:
        with open("/proc/"+str(pid)+"/stat","rb") as handle:return int(handle.read().rsplit(b")",1)[-1].split()[19])
    except (OSError,ValueError,IndexError):return None
def runner_stamp_path(result_path):
    return os.path.splitext(str(result_path))[0]+".pid"
def _write_runner_stamp(result_path,pid):
    path=runner_stamp_path(result_path)
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(descriptor,"wb") as handle:handle.write(json.dumps({"pid":int(pid),"started":process_started_at(pid)}).encode("utf-8"))
def _runner_stamp_matches(job_key,pid):
    try:path=runner_stamp_path(runner_paths(job_key)[1])
    except ValueError:return False
    try:
        with open(path,"rb") as handle:stamp=json.loads(handle.read().decode("utf-8"))
    except (OSError,ValueError):return not _IS_WINDOWS
    if not isinstance(stamp,dict) or stamp.get("pid")!=int(pid) or stamp.get("started") is None:return False
    return process_started_at(pid)==stamp.get("started")
def runner_alive(pid,job_key=None):
    if not pid_alive(pid):return False
    identity=_process_identity(pid)
    if identity is not None and not (("python" in identity) if _IS_WINDOWS else ("job_runner" in identity)):return False
    return True if job_key is None else _runner_stamp_matches(job_key,pid)
def kill_job_tree(pid):
    try:pid=int(pid or 0)
    except (TypeError,ValueError):return False
    if pid<=0 or not pid_alive(pid):return False
    if _IS_WINDOWS:
        try:subprocess.run(["taskkill","/T","/F","/PID",str(pid)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:return False
        return True
    try:os.killpg(pid,signal.SIGTERM)
    except OSError:return False
    deadline=time.monotonic()+_RUNNER_KILL_GRACE
    while time.monotonic()<deadline:
        try:os.killpg(pid,0)
        except OSError:return True
        time.sleep(0.05)
    try:os.killpg(pid,signal.SIGKILL)
    except OSError:pass
    return True
def read_runner_result(result_path):
    try:
        with open(result_path,"rb") as handle:data=json.loads(handle.read().decode("utf-8"))
    except (OSError,ValueError):return None
    return data if isinstance(data,dict) else None
def read_runner_log(log_path,limit=None):
    try:
        with open(log_path,"rb") as handle:
            if limit:
                handle.seek(0,os.SEEK_END)
                size=handle.tell()
                handle.seek(max(0,size-limit))
            raw=handle.read()
    except OSError:return ""
    return raw.decode("utf-8",errors="replace")
def _drop_runner_files(log_path,result_path):
    for path in (log_path,result_path,result_path+".tmp",runner_stamp_path(result_path),runner_command_path(result_path)):
        try:os.remove(path)
        except OSError:pass
def _record_runner(job_key,pid,result_path):
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET runner_pid=?,runner_result=? WHERE job_key=?",(int(pid),str(result_path),str(job_key)))
        con.commit()
    finally:
        con.close()
    _write_runner_stamp(result_path,pid)
def _runner_info(job_key):
    con=_job_con()
    try:
        row=con.execute("SELECT runner_pid,runner_result FROM TerminalJobs WHERE job_key=?",(str(job_key or ""),)).fetchone()
    finally:
        con.close()
    if not row or not row[0]:return None
    return {"pid":int(row[0]),"result":row[1] or ""}
def collect_runner_job(job_key,log_path,result_path):
    result=read_runner_result(result_path) or {}
    text=read_runner_log(log_path)
    _batch_store_output(job_key,text)
    _drop_runner_files(log_path,result_path)
    started=result.get("state")!="failed"
    return started,result.get("exit_code"),text
def _execute_detached(shell_id,job_key,command):
    log_path,result_path=runner_paths(job_key)
    try:proc=spawn_runner(log_path,result_path,*one_shot_spec(shell_id,command))
    except Exception as exc:return False,None,str(exc)
    with _batch_lock:
        _batch_procs[job_key]=proc
        _batch_outputs[job_key]={"tail":"","total":0,"path":None,"log":log_path}
    try:_record_runner(job_key,proc.pid,result_path)
    except Exception:pass
    try:proc.wait()
    except Exception:pass
    finally:
        with _batch_lock:_batch_procs.pop(job_key,None)
    return collect_runner_job(job_key,log_path,result_path)
def _execute_in_process(shell_id,job_key,command):
    argv,command_input=one_shot_spec(shell_id,command)
    try:
        proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL if command_input is None else subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if _IS_WINDOWS else 0,start_new_session=not _IS_WINDOWS)
    except Exception as exc:
        return False,None,str(exc)
    with _batch_lock:_batch_procs[job_key]=proc
    try:
        raw=proc.communicate(command_input)[0] or b""
    except Exception:
        raw=b""
    finally:
        with _batch_lock:_batch_procs.pop(job_key,None)
    text=raw.decode("utf-8",errors="replace")
    _batch_store_output(job_key,text)
    return True,proc.returncode,text
def _execute_job(shell_id,job_key,command):
    if detached_jobs_enabled():return _execute_detached(shell_id,job_key,command)
    return _execute_in_process(shell_id,job_key,command)
def _finish_executed(job_key,started,code,text):
    if not started:
        _batch_store_output(job_key,text)
        finish_job(job_key,None,"",0,"failed")
        return "failed"
    killed=(get_job(job_key) or {}).get("state")=="killed"
    finish_job(job_key,code,"",len(text),"killed" if killed else "")
    if killed:return "killed"
    return "done" if code==0 else "failed"
def _run_batch_item(shell_id,item,semaphore):
    job_key=item["job_key"]
    with semaphore:
        current=get_job(job_key)
        if current is None or current.get("state")=="killed":return
        started,code,text=_execute_job(shell_id,job_key,item["command"])
        _finish_executed(job_key,started,code,text)
def scope_require(commands,context,token=None):
    from Cores.Services.scope import gate as _scope_gate
    try:return _scope_gate.require(commands,context,token)
    except _scope_gate.ScopeCheckRequired:raise
    except Exception:return None
def start_batch(shell_id,items,max_concurrent=None,source="batch",project_uid="",scope_token=None):
    shells={s["id"] for s in list_shells()}
    if shell_id not in shells:shell_id=list_shells()[0]["id"]
    prepared=[]
    for item in items or []:
        if not isinstance(item,dict):continue
        command=str(item.get("command","") or "").strip()
        if not command:continue
        job_key=str(item.get("job_key") or "").strip() or ("b"+uuid.uuid4().hex[:11])
        prepared.append({"job_key":job_key,"command":command,"stored_command":str(item.get("stored_command","") or ""),"label":str(item.get("label","") or ""),"profile":run_profile_of(item.get("profile"))})
    if not prepared:raise ValueError("No commands to run.")
    targets=[(item["profile"] or {}).get("target_id") or "" for item in prepared]
    scope_require([item["command"] for item in prepared],dict({"project_uid":clean_project_uid(project_uid),"path":"batch"},**({"target_ids":targets} if any(targets) else {})),scope_token)
    _pivot().wrap_items(prepared,project_uid,shell_id)
    try:limit=_BATCH_DEFAULT_CONCURRENCY if max_concurrent is None or max_concurrent=="" else int(max_concurrent)
    except (TypeError,ValueError):limit=_BATCH_DEFAULT_CONCURRENCY
    limit=max(1,min(limit,_BATCH_MAX_CONCURRENCY))
    project=clean_project_uid(project_uid)
    for item in prepared:
        with _batch_lock:_owned_jobs.add(item["job_key"])
        start_job(item["job_key"],"batch:"+shell_id,item["command"],source,item["stored_command"])
        if item["label"]:_set_job_label(item["job_key"],item["label"])
        if item["profile"]:_set_job_profile(item["job_key"],item["profile"])
        if project:_set_job_project(item["job_key"],project)
    semaphore=threading.Semaphore(limit)
    for item in prepared:
        threading.Thread(target=_run_batch_item,args=(shell_id,item,semaphore),daemon=True).start()
    return {"job_keys":[i["job_key"] for i in prepared],"concurrency":limit}
def _set_job_label(job_key,label):
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET label=? WHERE job_key=?",(stored_job_command(label)[:80],str(job_key)))
        con.commit()
    finally:
        con.close()
def _set_job_profile(job_key,profile):
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET target_id=?,profile=? WHERE job_key=?",(profile.get("target_id") or None,profile.get("name") or None,str(job_key)))
        con.commit()
    finally:
        con.close()
def _set_job_project(job_key,project_uid):
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET project_uid=? WHERE job_key=?",(project_uid or None,str(job_key)))
        con.commit()
    finally:
        con.close()
def batch_output(job_key,full=False):
    with _batch_lock:
        record=_batch_outputs.get(str(job_key or ""))
    if not record:return ""
    if record.get("log"):return read_runner_log(record["log"],None if full else _BATCH_MAX_OUTPUT)
    if not full or not record.get("path"):return record["tail"]
    try:
        with open(record["path"],"rb") as handle:raw=handle.read()
        from Cores import crypto_store as _cs
        if raw[:8]==_cs.MAGIC:raw=_cs.decrypt_bytes(raw,common_db.session_key())
        return raw.decode("utf-8",errors="replace").replace("\r\n","\n").replace("\r","\n")  # same as text-mode reading
    except Exception:
        return record["tail"]
def batch_output_info(job_key):
    with _batch_lock:
        record=_batch_outputs.get(str(job_key or ""))
    if not record:return {"total":0,"held":0,"spilled":False}
    if record.get("log"):
        try:size=os.path.getsize(record["log"])
        except OSError:size=0
        return {"total":size,"held":min(size,_BATCH_MAX_OUTPUT),"spilled":False,"live":True}
    return {"total":record["total"],"held":len(record["tail"]),"spilled":bool(record.get("path"))}
def cancel_batch_job(job_key):
    key=str(job_key or "")
    with _batch_lock:
        proc=_batch_procs.get(key)
    mark_job(key,"killed")
    runner=_runner_info(key)
    if runner and (proc is None or proc.pid==runner["pid"]):return kill_job_tree(runner["pid"]) if runner_alive(runner["pid"],key) else False
    if proc is None:return False
    try:
        if _IS_WINDOWS:
            if not kill_job_tree(proc.pid):proc.terminate()
        else:os.killpg(os.getpgid(proc.pid),signal.SIGTERM)
        return True
    except Exception:
        return False
_CHAIN_POLICIES=("stop","continue")
_cancelled_chains=set()
def run_profile_of(profile):
    if not isinstance(profile,dict):return None
    target_id=str(profile.get("target_id") or "").strip()[:80]
    name=str(profile.get("name") or "").strip()[:200]
    return {"target_id":target_id,"name":name} if target_id or name else None
def _chain_insert(chain_id,position,item,shell_id,source,chain_name="",profile=None,project_uid=""):
    # A step that arrives with a skip_reason (the run was told to stop before it) is stored as skipped straight away.
    with _batch_lock:_owned_jobs.add(item["job_key"])
    reason=item.get("skip_reason") or None
    state="skipped" if reason else "pending"
    stored=stored_job_command(item.get("stored_command") or item["command"])
    now=_job_now()
    con=_job_con()
    try:
        con.execute("INSERT OR REPLACE INTO TerminalJobs(job_key,session_id,label,command,source,state,exit_code,started_at,ended_at,cwd,bytes_out,chain_id,chain_pos,skip_reason,chain_name,target_id,profile,project_uid) VALUES(?,?,?,?,?,?,NULL,?,?,NULL,0,?,?,?,?,?,?,?)",(item["job_key"],"chain:"+shell_id,stored_job_command(item["label"])[:80] or _job_label(stored),stored,source,state,now,now if reason else None,chain_id,position,reason,str(chain_name or "")[:120] or None,(profile or {}).get("target_id") or None,(profile or {}).get("name") or None,clean_project_uid(project_uid) or None))
        con.commit()
    finally:
        con.close()
def _chain_begin_step(job_key):
    con=_job_con()
    try:
        con.execute("UPDATE TerminalJobs SET state='running',started_at=? WHERE job_key=? AND state='pending'",(_job_now(),job_key))
        con.commit()
    finally:
        con.close()
def _chain_skip(job_keys,reason=""):
    if not job_keys:return
    con=_job_con()
    try:
        con.executemany("UPDATE TerminalJobs SET state='skipped',ended_at=?,skip_reason=COALESCE(skip_reason,?) WHERE job_key=? AND state='pending'",[(_job_now(),reason or None,key) for key in job_keys])
        con.commit()
    finally:
        con.close()
def _run_chain_step(shell_id,item):
    job_key=item["job_key"]
    current=get_job(job_key)
    if current is None:return "skipped"
    if current.get("state")in("killed","skipped"):return current["state"]
    _chain_begin_step(job_key)
    started,code,text=_execute_job(shell_id,job_key,item["command"])
    return _finish_executed(job_key,started,code,text)
def _run_chain(chain_id,shell_id,items,policy,record=None):
    cancelled=False
    try:
        failed_groups=set()
        for index,item in enumerate(items):
            with _batch_lock:cancelled=chain_id in _cancelled_chains
            if cancelled:
                _chain_skip([i["job_key"] for i in items[index:]],"Cancelled")
                return
            group=item.get("group")
            if group is not None and group in failed_groups:continue
            outcome=_run_chain_step(shell_id,item)
            if outcome=="done":continue
            if outcome!="killed" and policy=="stop" and group is not None:
                failed_groups.add(group)
                _chain_skip([i["job_key"] for i in items[index+1:] if i.get("group")==group],"Step "+str(index+1)+" failed")
                continue
            if outcome=="killed" or policy=="stop":
                _chain_skip([i["job_key"] for i in items[index+1:]],("Step "+str(index+1)+" was stopped") if outcome=="killed" else ("Step "+str(index+1)+" failed"))
                return
    finally:
        with _batch_lock:
            cancelled=cancelled or chain_id in _cancelled_chains
            _cancelled_chains.discard(chain_id)
        if record is not None:_record_chain_run(chain_id,record,cancelled)
_HISTORY_SOURCES={"playbook":"manual","ai":"ai","schedule":"schedule"}
_HISTORY_OUTPUT_TAIL=4000
def _chain_group(value):
    if isinstance(value,bool) or not isinstance(value,(int,str)):return None
    return str(value)[:80] or None
def _playbook_id_by_name(name):
    if not name:return None
    try:
        from Cores.Services import playbooks_service as _playbooks
        found=[book.get("id") for book in _playbooks.list_playbooks(True) if str(book.get("name") or "").strip().lower()==str(name).strip().lower()]
    except Exception:return None
    return int(found[0]) if len(found)==1 and str(found[0]).isdigit() else None
def _history_playbook_id(value,chain_name):
    if value is None or isinstance(value,bool) or not str(value).strip().isdigit():return _playbook_id_by_name(chain_name)
    return int(str(value).strip())
def _chain_record(chain_id,source,chain_name,profile,raw_profile,playbook_id,values,selections,project_uid=""):
    if source not in _HISTORY_SOURCES:return None
    extra=raw_profile if isinstance(raw_profile,dict) else {}
    secrets=known_secret_values()
    try:
        from Cores.Services import chain_history as _history
        shown_values=_history.mask_map(values if isinstance(values,dict) else extra.get("values"),secrets)
        shown_selections=_history.mask_selections(selections if isinstance(selections,dict) else extra.get("selections"),secrets)
    except Exception:shown_values,shown_selections={},{}
    return {"run_id":chain_id,"playbook_id":_history_playbook_id(playbook_id if playbook_id is not None else extra.get("playbook_id"),chain_name),"name":str(chain_name or "")[:200] or "Action chain","mode":"run","kind":"linear","source":_HISTORY_SOURCES[source],"target":(profile or {}).get("name") or "","target_id":(profile or {}).get("target_id") or "","values":shown_values,"selections":shown_selections,"started_at":_job_now(),"project_uid":clean_project_uid(project_uid)}
_STEP_NODE_STATES={"done":"success","failed":"fail","killed":"fail","orphaned":"fail","skipped":"skipped","superseded":"skipped","running":"running","pending":"pending"}
def _step_error(step):
    state=step.get("state")
    if state=="killed":return "Stopped"
    if state=="skipped":return str(step.get("skip_reason") or "")
    if state=="failed" and step.get("exit_code") is not None:return "exit code "+str(step.get("exit_code"))
    return ""
def _step_duration_ms(step):
    try:return max(0,int((datetime.fromisoformat(str(step.get("ended_at")))-datetime.fromisoformat(str(step.get("started_at")))).total_seconds()*1000))
    except (TypeError,ValueError):return 0
def _step_log(node_id,title,step,error,log):
    state=step.get("state") or "pending"
    if state not in ("skipped","pending"):log.append({"seq":len(log)+1,"ts":str(step.get("started_at") or ""),"node":node_id,"title":title,"level":"info","kind":"command","text":"$ "+str(step.get("command") or "")[:500]})
    text="Exit code "+str(step.get("exit_code")) if state in ("done","failed") and step.get("exit_code") is not None else (state.capitalize()+(": "+error if error else ""))
    log.append({"seq":len(log)+1,"ts":str(step.get("ended_at") or step.get("started_at") or ""),"node":node_id,"title":title,"level":"error" if state in ("failed","killed","orphaned") else "info","kind":"exit","text":text})
def _chain_run_snapshot(chain_id,record,cancelled=False,log=None):
    status=chain_status(chain_id) or {"steps":[]}
    nodes,titles,types,reasons=({},{},{},[])
    log=[] if log is None else log
    for step in status["steps"]:
        node_id="step"+str(int(step.get("chain_pos") or 0)+1)
        state=step.get("state") or "pending"
        ran=state not in ("skipped","pending")
        error=_step_error(step)
        titles[node_id]=str(step.get("label") or node_id)[:120]
        types[node_id]="command"
        output={"exit_code":step.get("exit_code"),"resolved":[str(step.get("command") or "")],"stdout":batch_output(step.get("job_key"))[-_HISTORY_OUTPUT_TAIL:] if ran else "","stderr":""}
        nodes[node_id]={"state":_STEP_NODE_STATES.get(state,"other"),"visits":1 if ran else 0,"started_at":str(step.get("started_at") or "") if ran else "","ended_at":str(step.get("ended_at") or ""),"duration_ms":_step_duration_ms(step) if ran else 0,"error":error,"output":output}
        _step_log(node_id,titles[node_id],step,error,log)
        if state in ("failed","killed","orphaned"):reasons.append(titles[node_id]+": "+(error or "failed"))
        elif state=="skipped" and step.get("skip_reason") and not cancelled and not reasons:reasons.append(str(step["skip_reason"]))
    final="cancelled" if cancelled else "failed" if reasons else "done"
    return dict(record,state=final,reason="Cancelled" if cancelled else (reasons[0] if reasons else ""),ended_at=_job_now(),nodes=nodes,node_titles=titles,node_types=types,events=[],edges_taken=[],results=[],vars={},notices=[])
def _record_chain_run(chain_id,record,cancelled=False):
    try:
        log=[]
        snapshot=_chain_run_snapshot(chain_id,record,cancelled,log)
        from Cores.Services import flow_engine as _flow_engine
        _flow_engine.save_snapshot(snapshot,log)
    except Exception:
        pass
def start_chain(shell_id,items,policy="stop",source="playbook",chain_name="",profile=None,playbook_id=None,values=None,selections=None,project_uid="",scope_token=None):
    shells={s["id"] for s in list_shells()}
    if shell_id not in shells:shell_id=list_shells()[0]["id"]
    prepared=[]
    for item in items or []:
        if not isinstance(item,dict):continue
        command=str(item.get("command","") or "").strip()
        if not command:continue
        prepared.append({"job_key":str(item.get("job_key") or "").strip() or ("c"+uuid.uuid4().hex[:11]),"command":command,"stored_command":str(item.get("stored_command","") or ""),"label":str(item.get("label","") or ""),"skip_reason":str(item.get("skip_reason","") or "").strip()[:200],"group":_chain_group(item.get("group"))})
    if not prepared:raise ValueError("No commands to run.")
    if policy not in _CHAIN_POLICIES:policy="stop"
    # The chain stops before the first step that carries a skip_reason; every later step is skipped too.
    stop_at=next((i for i,item in enumerate(prepared) if item["skip_reason"]),None)
    if stop_at is not None:
        for item in prepared[stop_at+1:]:
            if not item["skip_reason"]:item["skip_reason"]="Chain stopped before step "+str(stop_at+1)
    runnable=prepared if stop_at is None else prepared[:stop_at]
    run_profile=run_profile_of(profile)
    if runnable:scope_require([item["command"] for item in runnable],{"project_uid":clean_project_uid(project_uid),"target_id":(run_profile or {}).get("target_id") or "","path":"chain"},scope_token)
    _pivot().wrap_items(runnable,project_uid,shell_id)
    chain_id="chain"+uuid.uuid4().hex[:10]
    typed=secret_value_placeholders(values if isinstance(values,dict) else (profile or {}).get("values") if isinstance(profile,dict) else {})
    for item in prepared:
        if typed:item["stored_command"]=placeholder_text(item["stored_command"] or item["command"],typed)
    for position,item in enumerate(prepared):
        _chain_insert(chain_id,position,item,shell_id,source,chain_name,run_profile,project_uid)
        if not item["skip_reason"]:audit_command(item["stored_command"] or item["command"],source,"chain:"+shell_id)
    record=_chain_record(chain_id,source,chain_name,run_profile,profile,playbook_id,values,selections,project_uid)
    threading.Thread(target=_run_chain,args=(chain_id,shell_id,runnable,policy,record),daemon=True).start()
    return {"chain_id":chain_id,"policy":policy,"job_keys":[i["job_key"] for i in prepared],"stop_at":stop_at,"profile":run_profile,"project_uid":clean_project_uid(project_uid)}
def chain_status(chain_id):
    key=str(chain_id or "")
    if not key:return None
    con=_job_con()
    try:
        rows=con.execute("SELECT "+_JOB_COLUMNS+" FROM TerminalJobs WHERE chain_id=? ORDER BY chain_pos ASC",(key,)).fetchall()
    finally:
        con.close()
    steps=[_job_row(r) for r in rows]
    if not steps:return None
    states=[s["state"] for s in steps]
    finished=[s for s in states if s not in("pending","running")]
    return {"chain_id":key,"chain_name":steps[0].get("chain_name") or "","profile":steps[0].get("profile"),"steps":steps,"total":len(steps),"finished":len(finished),"failed":states.count("failed"),"skipped":states.count("skipped"),"active":"running"in states or "pending"in states}
def cancel_chain(chain_id):
    status=chain_status(chain_id)
    if status is None:return False
    with _batch_lock:_cancelled_chains.add(str(chain_id))
    _chain_skip([s["job_key"] for s in status["steps"] if s["state"]=="pending"],"Cancelled")
    for step in status["steps"]:
        if step["state"]=="running":cancel_batch_job(step["job_key"])
    return True
def _drop_spill(record):
    path=record.get("path") if isinstance(record,dict) else None
    if not path:return
    try:os.remove(path)
    except Exception:pass
def clear_batch_output(job_key=None):
    with _batch_lock:
        if job_key:
            _drop_spill(_batch_outputs.pop(str(job_key),None) or {})
        else:
            for record in _batch_outputs.values():_drop_spill(record)
            _batch_outputs.clear()
    return True
_TERMINAL_CHAIN_PREFIX="chain"
_CLOSED_SKIP_REASON="LOYA was closed before this step"
def _running_job_rows():
    con=_job_con()
    try:
        return con.execute("SELECT job_key,session_id,label,command,state,started_at,chain_id,chain_name,runner_pid,profile FROM TerminalJobs WHERE state IN ('running','pending') ORDER BY id ASC").fetchall()
    finally:
        con.close()
def _chain_step_count(chain_id):
    con=_job_con()
    try:
        total,done=con.execute("SELECT COUNT(*),SUM(CASE WHEN state IN ('running','pending') THEN 0 ELSE 1 END) FROM TerminalJobs WHERE chain_id=?",(str(chain_id),)).fetchone()
    finally:
        con.close()
    return int(total or 0),int(done or 0)
def _session_detail(session_id):
    with _lock:sess=_sessions.get(session_id)
    if sess is None:return "closed tab"
    return str(getattr(sess,"label","") or getattr(sess,"shell_id","") or "terminal tab")
def _iso_from_epoch(value):
    try:return datetime.fromtimestamp(float(value),timezone.utc).isoformat()
    except (TypeError,ValueError,OSError):return ""
def _flow_tasks():
    engine=sys.modules.get("Cores.Services.flow_engine")
    if engine is None:return []
    try:runs=engine.active_runs()
    except Exception:return []
    return [{"id":"flow:"+str(run.get("run_id")),"name":str(run.get("name") or "Chain diagram"),"kind":"flow","started":str(run.get("started_at") or ""),"can_keep":False,"target":str(run.get("target") or ""),"detail":"","keep_note":"Chain diagrams run inside LOYA and stop when it closes"} for run in runs if run.get("run_id")]
def _agent_tasks():
    agents=sys.modules.get("Cores.Services.ext_agents_service")
    if agents is None:return []
    try:runs=agents.active_runs()
    except Exception:return []
    labels=getattr(agents,"PROVIDER_LABELS",{})
    return [{"id":"agent:"+str(run.get("id")),"name":str(labels.get(run.get("provider"),run.get("provider") or "External agent")),"kind":"agent","started":_iso_from_epoch(run.get("started")),"can_keep":False,"target":"","detail":"","keep_note":"External agents run inside LOYA and stop when it closes"} for run in runs if run.get("id")]
def running_tasks():
    tasks=[]
    chains={}
    for row in _running_job_rows():
        key,session_id,label,command,state,started,chain_id,chain_name,runner_pid=row[:9]
        target=str(row[9] or "") if len(row)>9 else ""
        session_id=str(session_id or "")
        if not chain_id and _is_tab_session(session_id):
            try:settled=settle_job(session_id,key)
            except Exception:settled=None
            if settled and settled["state"] not in ("running","pending"):continue
        if chain_id:
            if not str(chain_id).startswith(_TERMINAL_CHAIN_PREFIX):continue
            group=chains.setdefault(str(chain_id),{"name":chain_name or label or _job_label(command),"started":started,"alive":False,"running":False,"target":target})
            if state=="running":
                group["running"]=True
                group["alive"]=group["alive"] or (bool(runner_pid) and runner_alive(runner_pid,key))
            continue
        name=label or _job_label(command)
        if session_id.startswith("batch:"):
            alive=bool(runner_pid) and runner_alive(runner_pid,key)
            note="" if alive else ("This job runs inside LOYA while encryption at rest is on" if not detached_jobs_enabled() else "This job has not started yet")
            tasks.append({"id":"job:"+key,"name":name,"kind":"batch","started":started or "","can_keep":alive,"target":target,"detail":"" if alive else "not started" if detached_jobs_enabled() else "","keep_note":note})
        elif _is_tab_session(session_id):
            tasks.append({"id":"job:"+key,"name":name,"kind":"terminal","started":started or "","can_keep":False,"target":target,"detail":_session_detail(session_id),"keep_note":"Commands in a terminal tab stop when LOYA closes"})
    for chain_id,group in chains.items():
        total,done=_chain_step_count(chain_id)
        step=min(total,done+1) if total else 0
        tasks.append({"id":"chain:"+chain_id,"name":group["name"],"kind":"chain","started":group["started"] or "","can_keep":group["alive"],"target":group["target"],"detail":"step "+str(step)+" of "+str(total),"keep_note":"" if group["alive"] else "This chain runs inside LOYA while encryption at rest is on"})
    return tasks+_flow_tasks()+_agent_tasks()
def _stop_task(task):
    kind,_,ref=task["id"].partition(":")
    if kind=="job" and task["kind"]=="batch":return cancel_batch_job(ref) or True
    if kind=="job":
        mark_job(ref,"killed")
        return True
    if kind=="chain":return cancel_chain(ref)
    if kind=="flow":
        engine=sys.modules.get("Cores.Services.flow_engine")
        run=engine.get_run(ref) if engine else None
        return bool(run and run.stop("LOYA was closed"))
    if kind=="agent":
        agents=sys.modules.get("Cores.Services.ext_agents_service")
        return bool(agents and agents.stop_run(ref,"LOYA was closed"))
    return False
def _keep_task(task):
    kind,_,ref=task["id"].partition(":")
    if kind=="chain":
        with _batch_lock:_cancelled_chains.add(ref)
        status=chain_status(ref) or {"steps":[]}
        _chain_skip([step["job_key"] for step in status["steps"] if step["state"]=="pending"],_CLOSED_SKIP_REASON)
def apply_close_decisions(keep=None,stop=None):
    stop_ids={str(i) for i in stop or []}
    kept=[];stopped=[]
    for task in running_tasks():
        if task["can_keep"] and task["id"] not in stop_ids:
            _keep_task(task)
            kept.append(task["id"])
            continue
        try:_stop_task(task)
        except Exception:pass
        stopped.append(task["id"])
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("close_with_tasks","Closed with "+str(len(kept))+" task(s) kept running and "+str(len(stopped))+" stopped",True)
    except Exception:
        pass
    return {"kept":kept,"stopped":stopped}
_AI_REQUEST_LIMIT=50
_AI_DESTRUCTIVE_PATTERNS=[
    re.compile(r"\brm\s+(-[a-z]*\s+)*-[a-z]*[rf]",re.I),
    re.compile(r"(?:^|[\n])(?:(?!\bdd\s)[^\n])*\bdd\s[^\n]*\bof=/dev/",re.I),
    re.compile(r"\bmkfs(\.[a-z0-9]+)?\b",re.I),
    re.compile(r"\b(shutdown|reboot|halt|poweroff)\b",re.I),
    re.compile(r"\bformat\s+[a-z]:",re.I),
    re.compile(r"\b(del|erase)\s+/[sq]",re.I),
    re.compile(r"(?:^|[\n])(?:(?!\bRemove-Item\b)[^\n])*\bRemove-Item\b[^\n]*-Recurse",re.I),
    re.compile(r"(?:^|[|])(?:(?!\b(?:curl|wget|iwr|Invoke-WebRequest)\b)[^|])*\b(?:curl|wget|iwr|Invoke-WebRequest)\b[^|]*\|\s*(sudo\s+)?(ba)?sh\b",re.I),
    re.compile(r"\|\s*iex\b",re.I),
    re.compile(r"\bchmod\s+(-R\s+)?777\b",re.I),
    re.compile(r"\b(sudo|doas|runas|pkexec)\b",re.I),
    re.compile(r"^(?:(?!:\(\)\s*\{)[\s\S])*:\(\)\s*\{[\s\S]*\};\s*:"),
    re.compile(r"(?:^|[\n|&;])(?:(?!\brm\b)[^\n|&;])*\brm\b[^\n|&;]*\s(?:-[a-z]*[rf]|--(?:recursive|force|no-preserve-root)\b)",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\b(?:rmdir|rd)\b)[^\n|&;])*\b(?:rmdir|rd)\b[^\n|&;]*\s/s\b",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\b(?:del|erase)\b)[^\n|&;])*\b(?:del|erase)\b[^\n|&;]*\s/[sqf]\b",re.I),
    re.compile(r"(?:^|[\n|;])(?:(?!\b(?:Remove-Item|ri|rd|rmdir|del|erase)\b)[^\n|;])*\b(?:Remove-Item|ri|rd|rmdir|del|erase)\b[^\n|;]*\s-r(?:e[a-z]*)?\b",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\bfind\b)[^\n|&;])*\bfind\b[^\n|&;]*\s-(?:delete\b|exec(?:dir)?\s+(?:\S*/)?(?:rm|shred|unlink)\b)",re.I),
    re.compile(r"\|\s*xargs\b[^\n|&;]*\b(?:rm|shred|unlink)\b",re.I),
    re.compile(r"\b(?:shred|wipefs|sdelete|sdelete64|srm|blkdiscard)\b",re.I),
    re.compile(r"\bcipher(?:\.exe)?\s+/w\b",re.I),
    re.compile(r"\b(?:diskpart|Format-Volume|Clear-Disk|Remove-Partition|Initialize-Disk)\b",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\b(?:vssadmin|wbadmin)\b)[^\n|&;])*\b(?:vssadmin|wbadmin)\b[^\n|&;]*\bdelete\b",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\bshadowcopy\b)[^\n|&;])*\bshadowcopy\b[^\n|&;]*\bdelete\b",re.I),
    re.compile(r"(?:^|[\n|&;])(?:(?!\bbcdedit\b)[^\n|&;])*\bbcdedit\b[^\n|&;]*/(?:delete|set|deletevalue)\b",re.I),
    re.compile(r">\s*/dev/(?:sd|hd|nvme|xvd|vd|mmcblk|disk)",re.I),
]
def command_is_destructive(command):
    text=str(command or "")
    return any(pattern.search(text) for pattern in _AI_DESTRUCTIVE_PATTERNS)
_ai_requests={}
_ai_lock=threading.Lock()
AI_REQUEST_TIMEOUT=900
def _ai_request_row(record):
    return {k:v for k,v in record.items() if k!="job_key" and not k.startswith("_")} if record else None
def _ai_request_client():
    try:
        from Cores.Services import ai_service as _ai
        client=_ai.current_client()
        return str((client or {}).get("id") or ""),_ai.client_label(client)
    except Exception:return "","LOYA AI"
def _expire_ai_requests_locked(now=None):
    now=time.time() if now is None else now
    for record in _ai_requests.values():
        if record["state"]=="pending" and now-record.get("_created",now)>AI_REQUEST_TIMEOUT:
            record["state"]="expired"
            record["resolved_at"]=_job_now()
def cancel_client_ai_requests(client_id):
    if not client_id:return 0
    with _ai_lock:
        records=[record for record in _ai_requests.values() if record["state"]=="pending" and record.get("_client_id")==client_id]
        for record in records:
            record["state"]="denied"
            record["resolved_at"]=_job_now()
    return len(records)
def _ai_scope_view(evaluation):
    if not isinstance(evaluation,dict) or evaluation.get("status") in (None,"no_scope","in_scope"):return None
    hosts=[item.get("host") for item in evaluation.get("items") or [] if item.get("verdict") in ("excluded","not_included","partial")]
    window=evaluation.get("window") or {}
    return {"status":evaluation.get("status"),"label":str(evaluation.get("scope_label") or ""),"hosts":hosts[:50],"window":str(window.get("message") or "") if window.get("ok") is False else ""}
def _ai_project_view(project):
    if not isinstance(project,dict) or not clean_project_uid(project.get("uid")):return None
    return {"uid":clean_project_uid(project.get("uid")),"name":str(project.get("name") or "Project")[:120],"color":str(project.get("color") or "blue")[:12]}
def request_ai_command(command,shell_id="",reason="",mode="ask",project=None,scope=None,profile=None):
    text=str(command or "").strip()
    if not text:raise ValueError("No command was supplied.")
    destructive=command_is_destructive(text)
    scope_view=_ai_scope_view(scope)
    auto=mode=="allow" and not destructive and scope_view is None
    request_id="air"+uuid.uuid4().hex[:11]
    client_id,client_label=_ai_request_client()
    record={"request_id":request_id,"command":text,"shell_id":str(shell_id or ""),"reason":str(reason or "")[:400],"destructive":destructive,"state":"approved" if auto else "pending","requested_at":_job_now(),"job_key":None,"auto":auto,"client":client_label,"project":_ai_project_view(project),"scope":scope_view,"_scope":scope if scope_view else None,"_profile":run_profile_of(profile),"_client_id":client_id,"_created":time.time()}
    with _ai_lock:
        if len(_ai_requests)>=_AI_REQUEST_LIMIT:
            stale=[k for k,v in _ai_requests.items() if v["state"] not in("pending","running")]
            for key in stale[:max(1,len(stale)//2)]:_ai_requests.pop(key,None)
        _ai_requests[request_id]=record
    if auto:_launch_ai_request(request_id)
    return _ai_request_row(dict(record))
def _launch_ai_request(request_id):
    with _ai_lock:
        record=_ai_requests.get(request_id)
        if not record or record["state"] not in("approved",):return None
        command=record["command"]
        shell_id=record["shell_id"]
        project_uid=(record.get("project") or {}).get("uid") or ""
        evaluation=record.get("_scope")
        profile=record.get("_profile")
    try:
        token=None
        if evaluation:
            from Cores.Services.scope import gate as _scope_gate
            token=_scope_gate.operator_override(evaluation,"mcp","Approved the AI request in the app")
        started=start_batch(shell_id,[dict({"command":command,"label":"AI"},**({"profile":profile} if profile else {}))],1,"ai",project_uid,token)
    except ValueError as error:
        with _ai_lock:
            record=_ai_requests.get(request_id)
            if record:
                record["state"]="failed"
                record["error"]=str(error).split(" [scope_check:",1)[0][:400]
        return None
    job_key=started["job_keys"][0]
    with _ai_lock:
        record=_ai_requests.get(request_id)
        if record:
            record["job_key"]=job_key
            record["state"]="running"
    return job_key
def list_ai_requests(pending_only=False):
    with _ai_lock:
        _expire_ai_requests_locked()
        rows=[dict(record) for record in _ai_requests.values()]
    rows.sort(key=lambda r:r["requested_at"])
    if pending_only:rows=[r for r in rows if r["state"]=="pending"]
    shown=[_ai_request_row(r) for r in rows]
    secrets=known_secret_values() if shown else []
    for row in shown:row["secret_values"]=command_secret_values(row.get("command"),secrets)
    return shown
def resolve_ai_request(request_id,approved):
    with _ai_lock:
        _expire_ai_requests_locked()
        record=_ai_requests.get(str(request_id or ""))
        if not record or record["state"]!="pending":return None
        record["state"]="approved" if approved else "denied"
        record["resolved_at"]=_job_now()
    if approved:_launch_ai_request(request_id)
    with _ai_lock:
        record=_ai_requests.get(str(request_id or ""))
        return _ai_request_row(dict(record)) if record else None
def ai_request_status(request_id,client_id=None):
    with _ai_lock:
        _expire_ai_requests_locked()
        record=_ai_requests.get(str(request_id or ""))
        if not record:return None
        if client_id is not None and record.get("_client_id","")!=client_id:return None
        row=_ai_request_row(dict(record))
        job_key=record["job_key"]
    if not job_key:return row
    job=get_job(job_key)
    if job:
        row["job_state"]=job["state"]
        row["exit_code"]=job["exit_code"]
        if job["state"] not in("running","pending"):
            row["state"]="finished"
            row["output"]=batch_output(job_key)
            with _ai_lock:
                if request_id in _ai_requests:_ai_requests[request_id]["state"]="finished"
    return row
def clear_ai_requests():
    with _ai_lock:_ai_requests.clear()
    return True
_EMPTY_VALUE=r"(?!={0,2}(?:''|\"\")(?:\s|$))"
_URL_OPAQUE=r"(?i:%40|%3a)|[\w-]{20}"
_URL_NAMES=r"(?i:pass|pwd|secret|token|key|auth|sess|sid|jwt|sig|cred|hash|otp|pin|code|cookie|csrf|ticket)"
_PLAIN_URL=r"(?i:https?)://(?:[\w.{}$*-]{1,253}|\[[0-9A-Fa-f:.]{2,45}\])(?::\d{1,5})?(?:/(?:(?!"+_URL_OPAQUE+r")[^\s'\"@:\\?#])*)?(?:[?#](?:(?!"+_URL_OPAQUE+"|"+_URL_NAMES+r")[^\s'\"@:\\])*)?(?:['\"][,;)}\]]*)?(?=\s|$)"
def _pair_rx(flags,mark,skip=""):
    def option(before,length):
        return before+flags+r"[ =]+(?![ =])(?:['\"]?"+skip+"[^"+mark+r"\s'\"]"+length+mark+"|(?<=[ =]=)"+mark+")"
    return re.compile("((?:"+option(r"(?<![^\s'\"])","+")+"|"+option(r"(?<![\w-])","{1,512}")+r"))([^\s'\"]+)")
_FLAG_NEAR_TOOLS=r"mysql(?:dump|admin|show|import|check|pump|slap)?|mariadb(?:-dump|-admin|-check|-import|-show)?|x?hydra|medusa|nxc|netexec|crackmapexec|cme|evil-winrm|smbmap|enum4linux(?:-ng)?|rdesktop|mongo(?:sh|dump|restore|export|import)?|bloodhound-python|certipy(?:-ad)?|ldapdomaindump|7z[ar]?|(?:un)?rar"
_FLAG_FAR_TOOLS=r"(?:docker|podman|az|oc)\s+login"
_FLAG_SSHPASS=r"sshpass(?:\.exe)?"
_FLAG_SSHPASS_OPTIONS=r"(?:\s+-(?:v|P\s*\S+))*"
_FLAG_REACH=256
_PASSWORD_FLAG_TOOLS=r"(?<![\w.-])(?:"+_FLAG_SSHPASS+_FLAG_SSHPASS_OPTIONS+r"\s+|(?:"+_FLAG_NEAR_TOOLS+"|"+_FLAG_FAR_TOOLS+r")(?:\.exe)?(?=\s)[^\n|;&]{0,"+str(_FLAG_REACH)+r"}?)"
_PORT_VALUE=r"(?:-|\d+(?:[-,:.]\d+)*-?)(?:\s|$)"
_FLAG_BARE=r"(?<![\w-])-p(?![ =]?"+_PORT_VALUE+r")[ =]?"
_FLAG_VALUE=_EMPTY_VALUE+r"(\S+)"
_FLAG_GOOD_RX=re.compile(r"(?<![\w-])(?=-p[ =]?"+_EMPTY_VALUE+r"\S)")
_FLAG_NEAR_RX=re.compile(r"(?<![\w.-])(?:"+_FLAG_NEAR_TOOLS+r")(?:\.exe)?(?=\s)")
_FLAG_FAR_RX=re.compile(r"(?<![\w.-])"+_FLAG_FAR_TOOLS+r"(?:\.exe)?(?=\s)")
_FLAG_SSHPASS_RX=re.compile(r"(?<![\w.-])"+_FLAG_SSHPASS+r"(?=\s)")
_FLAG_SSHPASS_CHAIN_RX=re.compile(_FLAG_SSHPASS+_FLAG_SSHPASS_OPTIONS)
_FLAG_SPACES_RX=re.compile(r"\s*")
_FLAG_SEPARATORS="\n|;&"
_FLAG_NEAR_WINDOW=_FLAG_REACH+32
_FLAG_WASTE_MAX=262144
_FLAG_SPARSE_MAX=20000
def _flag_last_separator(text,flag_at):
    return max(text.rfind(mark,max(0,flag_at-_FLAG_REACH),flag_at) for mark in _FLAG_SEPARATORS)
class _PasswordFlagPattern:
    def __init__(self):
        self.full=re.compile(r"("+_PASSWORD_FLAG_TOOLS+r"(?<![\w-])-p[ =]?|"+_FLAG_BARE+")"+_FLAG_VALUE)
        self.bare=re.compile("("+_FLAG_BARE+")"+_FLAG_VALUE)
        self.pattern=self.full.pattern
        self.flags=self.full.flags
        self.sparse_max=_FLAG_SPARSE_MAX
    def _near_for_flag(self,text,low,flag_at):
        for found in _FLAG_NEAR_RX.finditer(text,low,flag_at):
            if flag_at-found.end()<=_FLAG_REACH:return found.start()
        return -1
    def _near_low(self,text,good,index):
        flag_at=good[index]
        return max(flag_at-_FLAG_NEAR_WINDOW,_flag_last_separator(text,flag_at)+1,good[index-1]+1 if index else 0)
    def _near_leftmost(self,text,good):
        events=[]
        for index,flag_at in enumerate(good):
            start=self._near_for_flag(text,self._near_low(text,good,index),flag_at)
            if start>=0:events.append((start,index))
        return events
    def _reaching(self,text,good,pattern):
        starts=[];waste=0;at=0;count=len(good);marked_for=-1;last_mark=-1
        for found in pattern.finditer(text):
            end=found.end()
            while at<count and good[at]<end:at+=1
            if at<count and good[at]-end<=_FLAG_REACH:
                if marked_for!=at:
                    marked_for=at
                    last_mark=_flag_last_separator(text,good[at])
                if last_mark<end:
                    starts.append(found.start())
                    continue
            waste+=_FLAG_REACH
        return starts,waste
    def _sshpass_starts(self,text,good):
        starts=[];waste=0;chain_start=chain_end=-1;reaches=False
        for found in _FLAG_SSHPASS_RX.finditer(text):
            if not chain_start<=found.start()<chain_end:
                chain_start=found.start()
                chain_end=_FLAG_SSHPASS_CHAIN_RX.match(text,chain_start).end()
                flag_at=_FLAG_SPACES_RX.match(text,chain_end).end()
                at=bisect.bisect_left(good,flag_at)
                reaches=flag_at>chain_end and at<len(good) and good[at]==flag_at
            if reaches:starts.append(found.start())
            else:waste+=chain_end-found.start()
        return starts,waste
    def _plan(self,text):
        if "-p" not in text:return None,None,None
        has_near=bool(_FLAG_NEAR_RX.search(text))
        if not has_near and not _FLAG_FAR_RX.search(text) and not _FLAG_SSHPASS_RX.search(text):return self.bare,None,None
        good=[found.start() for found in _FLAG_GOOD_RX.finditer(text)]
        if not good:return None,None,None
        far,far_waste=self._reaching(text,good,_FLAG_FAR_RX)
        wrapped,wrapped_waste=self._sshpass_starts(text,good)
        others=[(start,-1) for start in far+wrapped]+[(flag_at,-1) for flag_at in good]
        if has_near and len(good)<=self.sparse_max:
            near=self._near_leftmost(text,good)
            if not near and not far and not wrapped:return self.bare,None,None
            return self.full,sorted(set(near+others)),good
        near,near_waste=self._reaching(text,good,_FLAG_NEAR_RX) if has_near else ([],0)
        if not near and not far and not wrapped:return self.bare,None,None
        if near_waste+far_waste+wrapped_waste<=_FLAG_WASTE_MAX:return self.full,None,None
        return self.full,sorted(set([(start,-1) for start in near]+others)),good
    def _merged(self,text,events,good):
        position=0
        heapq.heapify(events)
        while events:
            start,index=heapq.heappop(events)
            if start<position:
                if index<0 or good[index]<position:continue
                later=self._near_for_flag(text,max(position,self._near_low(text,good,index)),good[index])
                if later>=0:heapq.heappush(events,(later,-1))
                continue
            match=self.full.match(text,start)
            if match:
                position=match.end()
                yield match
    def finditer(self,text):
        text=str(text)
        native,events,good=self._plan(text)
        if native is None:return iter(())
        return native.finditer(text) if events is None else self._merged(text,events,good)
    def search(self,text):
        return next(self.finditer(text),None)
    def subn(self,replacement,text,count=0):
        text=str(text)
        native,events,good=self._plan(text)
        if native is None:return text,0
        if events is None:return native.subn(replacement,text,count)
        parts=[];last=0;done=0
        for match in self._merged(text,events,good):
            parts.append(text[last:match.start()])
            parts.append(replacement(match) if callable(replacement) else match.expand(replacement))
            last=match.end();done+=1
            if count and done>=count:break
        parts.append(text[last:])
        return "".join(parts),done
    def sub(self,replacement,text,count=0):
        return self.subn(replacement,text,count)[0]
_SECRET_PATTERNS=[
    (re.compile(r"(-{1,2}(?:pass|password|passwd|pwd)[ =]+)"+_EMPTY_VALUE+r"(\S+)",re.I),"password"),
    # (?<![\w-]): only a real -p option, never the "-p" inside --protocols / --port-range / ssh-pass.
    (_PasswordFlagPattern(),"password flag"),
    # curl -u user:pass / --user user:pass, smbclient -U user%pass, impacket -hashes LM:NT.
    (_pair_rx("(?:-u|--user|--proxy-user)",":","(?!"+_PLAIN_URL+")"),"user:password"),
    (_pair_rx("-U","%"),"user%password"),
    (re.compile(r"((?<![\w-])-{1,2}hashes[ =]+)(\S+)",re.I),"ntlm hashes"),
    (re.compile(r"((?:api[_-]?key|apikey|token|secret|access[_-]?key|client[_-]?secret|password|passwd|passphrase)\s*[:=]\s*)"+_EMPTY_VALUE+r"(\S+)",re.I),"credential"),
    (re.compile(r"(Authorization:\s*(?:Bearer|Basic)\s+)(\S+)",re.I),"authorization header"),
    (re.compile(r"(-----BEGIN [A-Z ]{0,40}PRIVATE KEY-----)(?:[^-]|-(?!----)){0,65536}?(-----END [A-Z ]{0,40}PRIVATE KEY-----)"),"private key"),
    # Any scheme with user:password@ (https://u:p@host, ftp://, smb://, mysql://...), and impacket's domain/user:password@host.
    (re.compile(r"(\b[a-z][a-z0-9+.-]{1,20}://[^:@/\s]{1,256}:)([^@\s]{1,256})(@)",re.I),"connection string"),
    (re.compile(r"((?<![\w/:.-])[\w.-]{1,64}/[\w.$-]{1,64}:)([^@\s]{1,256})(@[\w.-])"),"connection string"),
    (re.compile(r"(\bAWS_SECRET_ACCESS_KEY\s*=\s*)(\S+)",re.I),"aws secret"),
    (re.compile(r"()(?<![A-Za-z0-9])((?:AKIA|ASIA)[0-9A-Z]{16})(?![A-Za-z0-9])"),"aws access key"),
    (re.compile(r"()(?<![A-Za-z0-9_])(gh[pousr]_[A-Za-z0-9]{36,255}|github_pat_[A-Za-z0-9_]{22,255})(?![A-Za-z0-9_])"),"github token"),
    (re.compile(r"()(?<![A-Za-z0-9])(xox[abprs]-[A-Za-z0-9-]{10,200})"),"slack token"),
    (re.compile(r"()(?<![A-Za-z0-9_-])(AIza[0-9A-Za-z_-]{35})(?![A-Za-z0-9_-])"),"google api key"),
    (re.compile(r"(:\s*)(\$[0-9a-z]\$[^\s:]{10,})",re.I),"password hash"),
]
_REDACTION="[redacted]"
_PLACEHOLDER_RX=re.compile(r"""['"]?\{[^{}\s'"]{1,80}\}['"]?""")
def redact_secrets(text,captured=None,keep_placeholders=False):
    if not text:return "",[]
    out=str(text)
    found=[]
    for pattern,label in _SECRET_PATTERNS:
        def replace(match,label=label):
            if keep_placeholders and label!="private key" and _PLACEHOLDER_RX.fullmatch(match.group(2)):return match.group(0)
            if captured is not None:captured.append((label,match))
            if label=="private key":return match.group(1)+_REDACTION+match.group(2)
            if label=="connection string":return match.group(1)+_REDACTION+match.group(3)
            return match.group(1)+_REDACTION
        out,count=pattern.subn(replace,out)
        if count:found.append({"kind":label,"count":count})
    return out,found
DETECT_TEXT_MAX=512*1024
DETECT_COMMAND_MAX=4000
DETECT_ITEMS_MAX=50
_DETECT_KINDS={"password":"password","password flag":"password","user:password":"password","user%password":"password","connection string":"password","credential":"password","authorization header":"token","private key":"key","aws secret":"key","aws access key":"key","github token":"token","slack token":"token","google api key":"key","ntlm hashes":"hash","password hash":"hash"}
_DETECT_COMMAND_ONLY=frozenset(("password","password flag","user:password","user%password","ntlm hashes"))
_DETECT_PLACEHOLDER_RX=re.compile(r"^(?:\$\{?\w+\}?|%\w+%|<[^<>]*>|\{[^{}]*\}|\*+|x{3,}|\.{3,}|%s|null|none|true|false|undefined|redacted|hidden|changeme)$",re.I)
_DETECT_METAVAR_RX=re.compile(r"^[A-Z][A-Z_:-]*$")
_DETECT_QUOTED_RX=re.compile(r"^(['\"])(.*)\1[,;]?$",re.S)
_DETECT_USER_RX=re.compile(r"([^\s'\"=:%]+)[:%]$")
_DETECT_LINE_USER_RX=re.compile(r"([^\s:|,;'\"]+)$")
_DETECT_COMMAND_USER_RX=re.compile(r"(?<![\w-])(?:-u|-U|-l|--user|--username|--login)[ =]+['\"]?([^\s'\":%/@]+)['\"]?(?=\s|$)")
_DETECT_NT_PAIR_RX=re.compile(r"^(?:[0-9a-fA-F]{32})?:([0-9a-fA-F]{32})$")
_DETECT_TOKEN_SPLIT_RX=re.compile(r"[\s|,;\"'`<>()]+")
_DETECT_HASH_HINT_RX=re.compile(r"^(?:\$|0x0[12]|\*[0-9A-Fa-f]|md5[0-9a-f]|\{S|eyJ|pbkdf2_)|::|:\d+:[0-9a-fA-F]{32}:")
_DETECT_HASH_USER_RX=(re.compile(r"^([^:\s]+)::"),re.compile(r"^\$krb5asrep\$(?:\d+\$)?([^:@$]+)"),re.compile(r"^\$krb5tgs\$\d+\$\*?([^$*]+)"))
def _terminal_plain(text):
    plain=_ANSI_STRIP_RE.sub("",str(text or "").replace("\r\n","\n"))
    return "\n".join(line[line.rfind("\r")+1:] if "\r" in line else line for line in plain.split("\n"))
def _detected_plain(value):
    text=str(value or "").strip()
    quoted=_DETECT_QUOTED_RX.match(text)
    return quoted.group(2) if quoted else text.strip("'\"")
def _detected_from_match(label,match):
    if label=="private key":return "key","",match.group(0)
    prefix=match.group(1)
    secret=_detected_plain(match.group(2))
    kind=_DETECT_KINDS.get(label,"other")
    username=""
    if label in ("user:password","user%password"):
        found=_DETECT_USER_RX.search(prefix)
        username=found.group(1) if found else ""
    elif label=="connection string":username=prefix[:-1].split("://")[-1].strip("'\"")
    elif label=="password hash":
        line=match.string[match.string.rfind("\n",0,match.start())+1:match.start()]
        found=_DETECT_LINE_USER_RX.search(line)
        username=found.group(1) if found else ""
    elif label=="credential":kind="password" if "pass" in prefix.lower() else "token"
    elif label=="authorization header" and "basic" in prefix.lower():
        try:decoded=base64.b64decode(secret,validate=True).decode("utf-8")
        except Exception:decoded=""
        if ":" in decoded:
            username,secret=decoded.split(":",1);kind="password"
    elif label=="ntlm hashes":
        pair=_DETECT_NT_PAIR_RX.match(secret)
        if pair:secret=pair.group(1)
    return kind,username,secret
def _hash_username(token):
    for rx in _DETECT_HASH_USER_RX:
        found=rx.match(token)
        if found:return found.group(1)
    return ""
def mask_detected_secret(kind,secret):
    text=str(secret or "")
    if kind=="key" and text.startswith("-----BEGIN"):return text.split("\n",1)[0][:60]+" ..."
    if kind in ("hash","token","key") and len(text)>=16:return text[:4]+"..."+text[-4:]
    return (text[:1] if len(text)>5 else "")+"*"*8
def _detected_item(kind,username,secret,label,hint):
    from Cores.Services import hash_identify as _hash_identify
    guess=_hash_identify.best(secret,hint) if len(secret)>=13 else None
    if guess and (kind=="hash" or guess["score"]>=_hash_identify.HIGH):
        kind="token" if guess["hashcat_mode"]==16500 else "hash"
        username=username or guess.get("username","")
        secret=guess["value"]
    else:guess=None
    return {"kind":kind,"username":str(username or "")[:200],"secret":secret,"masked":mask_detected_secret(kind,secret),"length":len(secret),"hash_type":guess["name"] if guess else "","hashcat_mode":guess["hashcat_mode"] if guess else None,"confidence":guess["confidence"] if guess else "","found_as":label}
def detect_credentials(text,command=""):
    from Cores.Services import hash_identify as _hash_identify
    hint=_terminal_plain(command)[:DETECT_COMMAND_MAX]
    plain=_terminal_plain(text)[-DETECT_TEXT_MAX:]
    source=hint+"\n"+plain if hint.strip() else plain
    from_command=[];from_output=[]
    redact_secrets(hint,from_command)
    redact_secrets(plain,from_output)
    captured=[(label,match,True) for label,match in from_command]+[(label,match,False) for label,match in from_output if label not in _DETECT_COMMAND_ONLY]
    items=[];seen={}
    def keep(kind,username,secret,label):
        if len(items)>=DETECT_ITEMS_MAX:return
        secret=str(secret or "").strip()
        if len(secret)<3 or _REDACTION in secret or _DETECT_PLACEHOLDER_RX.match(secret) or _DETECT_METAVAR_RX.match(secret):return
        item=_detected_item(kind,username,secret,label,hint)
        known=seen.get(item["secret"])
        if known is not None:
            if item["username"] and not known["username"]:known["username"]=item["username"]
            return
        seen[item["secret"]]=item;items.append(item)
    command_user=_DETECT_COMMAND_USER_RX.search(hint)
    for label,match,in_command in captured:
        kind,username,secret=_detected_from_match(label,match)
        if command_user and in_command and kind=="password" and not username:username=command_user.group(1)
        keep(kind,username,secret,label)
    for line in source.split("\n"):
        if len(items)>=DETECT_ITEMS_MAX:break
        for token in _DETECT_TOKEN_SPLIT_RX.split(line):
            if not 16<=len(token)<=8192 or not _DETECT_HASH_HINT_RX.search(token):continue
            found=_hash_identify.identify(token,hint)
            if found and found[0]["score"]>=_hash_identify.HIGH:keep("hash",found[0].get("username") or _hash_username(token),token,"hash")
    return {"items":items,"count":len(items)}
def _mask_known_secrets(text):
    try:
        from Cores.Services import mcp_local_service as _mcp_local
        for value in _mcp_local.live_secret_values():
            if value in text:text=text.replace(value,_REDACTION)
    except Exception:pass
    return text
def audit_command(command,source="terminal",session_id="",exit_code=None):
    try:
        from Cores.Services import security_service as _security
    except Exception:
        return False
    safe,found=redact_secrets(command)
    known=_mask_known_secrets(safe)
    if known!=safe:safe,found=known,found+[{"kind":"workspace secret","count":1}]
    detail=safe if not found else safe+"  [redacted: "+", ".join(f["kind"] for f in found)+"]"
    try:
        _security.log_audit_event("terminal_command",f"{source}:{session_id or '-'} {detail}"[:1000],exit_code in (None,0))
        return True
    except Exception:
        return False
_EXPORT_ANSI_COLORS={"black":"#6b7280","red":"#f87171","green":"#4ade80","yellow":"#facc15","blue":"#60a5fa","magenta":"#e879f9","cyan":"#22d3ee","white":"#e5e7eb","brblack":"#9ca3af","brred":"#fca5a5","brgreen":"#86efac","bryellow":"#fde047","brblue":"#93c5fd","brmagenta":"#f0abfc","brcyan":"#67e8f9","brwhite":"#f9fafb"}
def _export_styles():
    rules=["body{margin:0;padding:24px;background:#05060a;color:#eaf6ff;font-family:Consolas,'Courier New',monospace;font-size:13px;line-height:1.5}","h1{font-size:15px;font-weight:700;margin:0 0 14px;color:#9fb3c8}","pre{margin:0;white-space:pre-wrap;word-break:break-word}",".ansi-bold{font-weight:700}",".ansi-dim{opacity:0.65}",".ansi-italic{font-style:italic}",".ansi-underline{text-decoration:underline}",".term-ioc{text-decoration:underline dotted}"]
    for name,color in _EXPORT_ANSI_COLORS.items():
        rules.append(".ansi-fg-%s{color:%s}"%(name,color))
        rules.append(".ansi-bg-%s{background:%s3d}"%(name,color))
    return "".join(rules)
def render_export_html(title,body_html):
    safe_title=str(title or "Terminal session").replace("<","&lt;").replace(">","&gt;")
    return "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>"+safe_title+"</title><style>"+_export_styles()+"</style></head><body><h1>"+safe_title+"</h1><pre>"+(body_html or "")+"</pre></body></html>"
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _read_settings():return _settings_file.read_settings(_settings_path())
def _load_settings():return _settings_file.load_settings(_settings_path())
def _write_settings(d):
    if isinstance(d.get("extensions"),dict):d["extensions"].pop("terminal_enabled",None)
    _settings_file.save_settings(_settings_path(),d)
def _extensions(d):
    ext=d.get("extensions",{})
    return ext if isinstance(ext,dict) else {}
CLICK_ACTIONS=("copy","run","insert","ask")
CONFIRM_MODES=("always","risky","never")
RUN_DESTINATIONS=("active","new","pick")
_RUN_DEFAULTS={"snippet_click_action":"copy","snippet_run_confirm":"risky","command_click_action":"copy","command_run_confirm":"risky","run_destination":"active"}
_RUN_CHOICES={"snippet_click_action":CLICK_ACTIONS,"snippet_run_confirm":CONFIRM_MODES,"command_click_action":CLICK_ACTIONS,"command_run_confirm":CONFIRM_MODES,"run_destination":RUN_DESTINATIONS}
def _run_behaviour(ext):
    out={}
    for key,default in _RUN_DEFAULTS.items():
        value=str(ext.get("terminal_"+key,"") or "").strip().lower()
        out[key]=value if value in _RUN_CHOICES[key] else default
    return out
_PANEL_MODES=("right","left","bottom")
def _clamp_int(value,low,high,default):
    try:return max(low,min(high,int(value)))
    except Exception:return default
def _panel_mode(ext):
    mode=str(ext.get("terminal_panel_mode","") or "").strip().lower()
    return mode if mode in _PANEL_MODES else "right"
def get_settings():
    ext=_extensions(_read_settings())
    settings={"enabled":True,"panel_width":_clamp_int(ext.get("terminal_width",380),260,900,380),"panel_height":_clamp_int(ext.get("terminal_panel_height",320),160,1200,320),"panel_mode":_panel_mode(ext),"panel_maximized":bool(ext.get("terminal_panel_maximized",False)),"confirm_multiline_paste":bool(ext.get("terminal_confirm_multiline_paste",True)),"use_conpty":bool(ext.get("terminal_use_conpty",False)),"conpty_supported":conpty_supported(),"full_terminal_default":bool(ext.get("terminal_full_default",False))}
    settings.update(_run_behaviour(ext))
    settings["suggest_enabled"]=bool(ext.get("terminal_suggest_enabled",True))
    settings["font_size"]=_clamp_int(ext.get("terminal_font_size",12),9,22,12)
    settings["appearance"]=_appearance(ext)
    settings["shortcuts"]=_shortcuts(ext)
    settings["platform"]="windows" if _IS_WINDOWS else "linux"
    settings["default_shell_choice"]=str(ext.get("terminal_default_shell","") or "").strip()[:80] or DEFAULT_SHELL_AUTO
    settings["tmux_enabled"]=bool(ext.get("terminal_tmux_enabled",False))
    return settings
def set_tmux_enabled(enabled=False):
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        ext["terminal_tmux_enabled"]=bool(enabled)
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
def set_run_behaviour(values):
    values=values if isinstance(values,dict) else {}
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        for key,choices in _RUN_CHOICES.items():
            if key not in values:continue
            value=str(values.get(key) or "").strip().lower()
            if value in choices:ext["terminal_"+key]=value
        if "confirm_multiline_paste" in values:ext["terminal_confirm_multiline_paste"]=bool(values.get("confirm_multiline_paste"))
        if "use_conpty" in values:ext["terminal_use_conpty"]=bool(values.get("use_conpty"))
        if "full_terminal_default" in values:ext["terminal_full_default"]=bool(values.get("full_terminal_default"))
        if "suggest_enabled" in values:ext["terminal_suggest_enabled"]=bool(values.get("suggest_enabled"))
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
def set_enabled(enabled=True):
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        if "terminal_enabled" in ext:_write_settings(d)
    return get_settings()
def set_panel_width(width):
    return set_panel_layout({"width":width})
APPEARANCE_FONTS=("app","system","consolas","cascadia","dejavu","liberation","courier")
APPEARANCE_CURSORS=("block","bar","underline")
APPEARANCE_SCHEMES=("app","midnight","paper","solarized","phosphor")
APPEARANCE_DEFAULTS={"font_family":"app","line_height":145,"cursor_style":"block","color_scheme":"app"}
def _appearance(ext):
    stored=ext.get("terminal_appearance") if isinstance(ext.get("terminal_appearance"),dict) else {}
    return _clean_appearance(stored,dict(APPEARANCE_DEFAULTS))
def _clean_appearance(values,base):
    out=dict(base)
    for key,choices in (("font_family",APPEARANCE_FONTS),("cursor_style",APPEARANCE_CURSORS),("color_scheme",APPEARANCE_SCHEMES)):
        value=str(values.get(key) or "").strip().lower()
        if value in choices:out[key]=value
    if "line_height" in values:out["line_height"]=_clamp_int(values.get("line_height"),100,200,APPEARANCE_DEFAULTS["line_height"])
    return out
def set_panel_layout(values):
    values=values if isinstance(values,dict) else {}
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        if "mode" in values:
            mode=str(values.get("mode") or "").strip().lower()
            if mode in _PANEL_MODES:ext["terminal_panel_mode"]=mode
        if "width" in values:ext["terminal_width"]=_clamp_int(values.get("width"),260,900,380)
        if "height" in values:ext["terminal_panel_height"]=_clamp_int(values.get("height"),160,1200,320)
        if "maximized" in values:ext["terminal_panel_maximized"]=bool(values.get("maximized"))
        if "font_size" in values:ext["terminal_font_size"]=_clamp_int(values.get("font_size"),9,22,12)
        if isinstance(values.get("appearance"),dict):ext["terminal_appearance"]=_clean_appearance(values["appearance"],_appearance(ext))
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
SHORTCUT_DEFAULTS={"suggest":"Ctrl+Space","toggle_suggest":"Ctrl+Shift+Space","command_search":"Ctrl+Shift+P","reopen_closed":"Ctrl+Shift+T","pane_left":"Alt+ArrowLeft","pane_right":"Alt+ArrowRight","pane_up":"Alt+ArrowUp","pane_down":"Alt+ArrowDown"}
_SHORTCUT_MODS=("Ctrl","Alt","Shift")
_SHORTCUT_NAMED={"space":"Space","enter":"Enter","tab":"Tab","escape":"Escape","esc":"Escape","backspace":"Backspace","delete":"Delete","insert":"Insert","home":"Home","end":"End","pageup":"PageUp","pagedown":"PageDown","arrowup":"ArrowUp","arrowdown":"ArrowDown","arrowleft":"ArrowLeft","arrowright":"ArrowRight","up":"ArrowUp","down":"ArrowDown","left":"ArrowLeft","right":"ArrowRight"}
_SHORTCUT_RESERVED={m+k for m in ("Ctrl+","Ctrl+Shift+") for k in "CDZLRUWAEFKVXY/"}|{"Ctrl+"+k for k in "123456789"}|{"Ctrl+Tab","Ctrl+Shift+Tab","Ctrl+Shift+Enter","Ctrl+ArrowUp","Ctrl+ArrowDown","Ctrl+Alt+T","Ctrl+Alt+Delete","Ctrl+Alt+L","Alt+Tab","Alt+F4","F11"}|{"Ctrl+Alt+"+k for k in ("ArrowLeft","ArrowRight","ArrowUp","ArrowDown")}
def normalize_shortcut(value):
    parts=[p.strip() for p in str(value or "").replace(" ","").split("+")]
    if len(parts)>1 and parts[-1]=="" and parts[-2]=="":parts=parts[:-2]+["+"]
    parts=[p for p in parts if p]
    if not parts:return ""
    mods=set();key=None
    for part in parts:
        low=part.lower()
        if low in ("ctrl","control"):mods.add("Ctrl")
        elif low=="alt":mods.add("Alt")
        elif low=="shift":mods.add("Shift")
        elif low in ("meta","super","win","cmd","os"):return None
        elif key is not None:return None
        elif low in _SHORTCUT_NAMED:key=_SHORTCUT_NAMED[low]
        elif re.fullmatch(r"f([1-9]|1[0-2])",low):key=low.upper()
        elif len(part)==1 and part.isprintable():key=part.upper()
        else:return None
    if key is None:return None
    if not mods.intersection({"Ctrl","Alt"}) and not re.fullmatch(r"F\d+",key):return None
    return "+".join([m for m in _SHORTCUT_MODS if m in mods]+[key])
def shortcut_conflict(combo):
    if combo in _SHORTCUT_RESERVED:return combo+" is already used by the terminal, the app or the desktop."
    return ""
def _shortcuts(ext):
    saved=ext.get("terminal_shortcuts")
    saved=saved if isinstance(saved,dict) else {}
    out={}
    for action,default in SHORTCUT_DEFAULTS.items():
        if action not in saved:out[action]=default;continue
        combo=normalize_shortcut(saved.get(action))
        out[action]=combo if combo is not None and not (combo and shortcut_conflict(combo)) else default
    return out
def set_shortcuts(values):
    values=values if isinstance(values,dict) else {}
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        merged=_shortcuts(ext)
        for action in SHORTCUT_DEFAULTS:
            if action not in values:continue
            raw=values.get(action)
            combo=SHORTCUT_DEFAULTS[action] if raw is None else normalize_shortcut(raw)
            if combo is None:raise ValueError(f"'{raw}' is not a usable shortcut. Use Ctrl or Alt with a key, or F1-F12.")
            reason=shortcut_conflict(combo) if combo else ""
            if reason:raise ValueError(reason)
            merged[action]=combo
        used={}
        for action,combo in merged.items():
            if not combo:continue
            if combo in used:raise ValueError(f"{combo} is assigned twice.")
            used[combo]=action
        ext["terminal_shortcuts"]=merged
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
_SHELL_FAMILIES={"linux shell":"posix","linux":"posix","bash":"posix","sh":"posix","zsh":"posix","shell":"posix","posix":"posix","powershell":"powershell","pwsh":"powershell","cmd":"cmd","batch":"cmd"}
def command_family(command_type):
    return _SHELL_FAMILIES.get(str(command_type or "").strip().lower(),"any")
def build_command_index(rows):
    out=[];seen=set()
    for row in rows or []:
        if not isinstance(row,dict):continue
        cmd=str(row.get("command") or "").strip()
        if not cmd or cmd.lower() in seen:continue
        seen.add(cmd.lower())
        ctype=str(row.get("command_type") or "").strip() or "other"
        out.append({"command":cmd,"title":str(row.get("title") or "").strip(),"category":str(row.get("category") or "").strip(),"sub":str(row.get("sub") or "").strip(),"tags":str(row.get("tags") or "").strip(),"type":ctype,"family":command_family(ctype),"noise_level":str(row.get("noise_level") or "normal").strip().lower(),"src":row.get("src") or "","id":row.get("id")})
    return out
def _index_signature(dbp):
    parts=[]
    for path in (dbp,dbp+"-wal"):
        try:
            st=os.stat(path)
            parts.append(f"{st.st_mtime_ns}:{st.st_size}")
        except OSError:parts.append("-")
    return "|".join(parts)
def command_index(known_sig=None):
    from Cores.Services import commands_service as _cmds
    dbp=_cmds._db_path()
    sig=_index_signature(dbp)
    if known_sig and known_sig==sig:return {"sig":sig,"unchanged":True}
    _path,rows=_cmds._load_cmds()
    return {"sig":_index_signature(dbp),"entries":build_command_index(rows)}
# Saved sessions, recently closed sessions and the split-pane workspace live in Data/terminal_sessions.json rather than
# settings.json: they carry scrollback text, and settings.json is re-read by every settings writer in the app.
# A dead process cannot be resurrected, so everything here describes how to start a FRESH shell (name, shell, cwd,
# startup commands) plus, optionally, old output to show above it as greyed history.
SAVED_SESSIONS_MAX=50
SAVED_STARTUP_MAX=2000
SAVED_SCROLLBACK_MAX=64*1024
CLOSED_SESSIONS_MAX=10
CLOSED_SCROLLBACK_MAX=32*1024
WORKSPACE_LAYOUTS={"single":1,"cols2":2,"rows2":2,"top1bottom2":3,"left2right1":3,"grid4":4}
_ANSI_STRIP_RE=re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[PX^_][^\x1b]*(?:\x1b[^\\PX^_][^\x1b]*)*\x1b\\|\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()*+][0-9A-Za-z]|\x1b[=>NOM78c]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
def _sessions_path():return os.path.join(common_db.data_dir(),"terminal_sessions.json")
def _now_iso():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _short(value,limit):return str(value if value is not None else "").strip()[:limit]
def _clean_id(value):
    text=re.sub(r"[^0-9a-zA-Z_-]","",str(value or ""))[:32]
    return text or uuid.uuid4().hex[:12]
def clean_scrollback(text,limit):
    """Plain text only (escape sequences and control bytes stripped), secrets redacted, and only the newest `limit` characters."""
    if not text:return ""
    plain=_terminal_plain(text)
    if len(plain)>limit:
        plain=plain[-limit:]
        cut=plain.find("\n")
        if 0<=cut<200:plain=plain[cut+1:]
    plain,_found=redact_secrets(plain)
    return plain
def _project_entry_fields(raw):
    uid=clean_project_uid(raw.get("project_uid"))
    return {"project_uid":uid,"project_target_id":_short(raw.get("project_target_id"),80)} if uid else {}
def _clean_saved_session(raw):
    if not isinstance(raw,dict):return None
    name=_short(raw.get("name"),60)
    if not name:return None
    created=_short(raw.get("created"),40) or _now_iso()
    return dict({"id":_clean_id(raw.get("id")),"name":name,"shell_id":_short(raw.get("shell_id"),64),"profile_id":_short(raw.get("profile_id"),32),"cwd":_short(raw.get("cwd"),1024),"startup":str(raw.get("startup") or "").replace("\r\n","\n")[:SAVED_STARTUP_MAX],"scrollback":clean_scrollback(raw.get("scrollback"),SAVED_SCROLLBACK_MAX),"created":created,"updated":_short(raw.get("updated"),40) or created},**_project_entry_fields(raw),**_tag_entry_fields(raw))
_LEGACY_SHELL_LABELS={"cmd":"Command Prompt","powershell":"Windows PowerShell","pwsh":"PowerShell 7"}
def _automatic_name(raw):
    if "auto" in raw:return raw["auto"] is True
    shell_id=_short(raw.get("shell_id"),64)
    if raw.get("profile_id"):return False
    labels={_LEGACY_SHELL_LABELS.get(shell_id)}
    if shell_id.startswith(_WSL_PREFIX):labels={"WSL: "+shell_id[len(_WSL_PREFIX):]}
    if shell_id==_WSL_PREFIX+"kali-linux":labels.add("Kali Linux (WSL)")
    found=re.fullmatch(r"(.+) [1-9]\d{0,2}",_short(raw.get("name"),60))
    return bool(found) and found.group(1) in labels
def _clean_closed_session(raw,keep_output=True):
    if not isinstance(raw,dict):return None
    return dict({"id":_clean_id(raw.get("id")),"auto":_automatic_name(raw),"name":_short(raw.get("name"),60) or "Terminal","shell_id":_short(raw.get("shell_id"),64),"profile_id":_short(raw.get("profile_id"),32),"cwd":_short(raw.get("cwd"),1024),"scrollback":clean_scrollback(raw.get("scrollback"),CLOSED_SCROLLBACK_MAX) if keep_output else "","closed_at":_short(raw.get("closed_at"),40) or _now_iso()},**_project_entry_fields(raw),**_tag_entry_fields(raw))
def _clamp_ratio(value):
    try:value=float(value)
    except Exception:return 0.5
    if value!=value:return 0.5
    return round(max(0.1,min(0.9,value)),4)
def clean_workspace(raw):
    raw=raw if isinstance(raw,dict) else {}
    layout=str(raw.get("layout") or "single")
    if layout not in WORKSPACE_LAYOUTS:layout="single"
    ratios=raw.get("ratios") if isinstance(raw.get("ratios"),dict) else {}
    panes=[]
    for pane in (raw.get("panes") if isinstance(raw.get("panes"),list) else [])[:WORKSPACE_LAYOUTS[layout]]:
        if not isinstance(pane,dict):panes.append(None);continue
        panes.append(dict({"auto":_automatic_name(pane),"name":_short(pane.get("name"),60),"shell_id":_short(pane.get("shell_id"),64),"profile_id":_short(pane.get("profile_id"),32),"cwd":_short(pane.get("cwd"),1024)},**_project_entry_fields(pane),**_tag_entry_fields(pane)))
    try:focus=int(raw.get("focus") or 0)
    except Exception:focus=0
    return {"layout":layout,"ratios":{"v":_clamp_ratio(ratios.get("v",0.5)),"h":_clamp_ratio(ratios.get("h",0.5))},"focus":max(0,min(WORKSPACE_LAYOUTS[layout]-1,focus)),"panes":panes}
def _read_sessions_store():
    from Cores.settings_lock import read_json
    d=read_json(_sessions_path(),{})
    return d if isinstance(d,dict) else {}
def _store_list(d,key,cleaner):
    items=d.get(key)
    return [x for x in (cleaner(item) for item in (items if isinstance(items,list) else [])) if x]
def _update_sessions_store(mutate):
    from Cores.settings_lock import update_json
    if not update_json(_sessions_path(),mutate):raise OSError("Could not write terminal_sessions.json.")
def sessions_state():
    d=_read_sessions_store()
    keep=d.get("remember_output") is not False
    return {"saved":_store_list(d,"saved",_clean_saved_session),"closed":_store_list(d,"closed",lambda x:_clean_closed_session(x,keep)),"workspace":clean_workspace(d.get("workspace")),"remember_output":keep}
def save_saved_session(raw):
    entry=_clean_saved_session(raw)
    if not entry:raise ValueError("A session name is required.")
    def mutate(d):
        items=_store_list(d,"saved",_clean_saved_session)
        for index,existing in enumerate(items):
            if existing["id"]==entry["id"]:
                # Editing without sending scrollback keeps the output that was saved with it, unless the caller clears it explicitly.
                if "scrollback" not in raw:entry["scrollback"]=existing.get("scrollback","")
                entry["created"]=existing.get("created") or entry["created"]
                entry["updated"]=_now_iso()
                items[index]=entry
                break
        else:
            if len(items)>=SAVED_SESSIONS_MAX:raise ValueError(f"You can keep up to {SAVED_SESSIONS_MAX} saved sessions. Delete one first.")
            items.append(entry)
        d["saved"]=items
    _update_sessions_store(mutate)
    return sessions_state()
def delete_saved_session(entry_id):
    key=str(entry_id or "")
    _update_sessions_store(lambda d:d.__setitem__("saved",[x for x in _store_list(d,"saved",_clean_saved_session) if x["id"]!=key]))
    return sessions_state()
def remember_closed_session(session_id,raw):
    raw=dict(raw) if isinstance(raw,dict) else {}
    live=session_cwd(session_id) if session_id else ""
    if live:raw["cwd"]=live
    raw["closed_at"]=_now_iso()
    raw["id"]=uuid.uuid4().hex[:12]
    def mutate(d):
        keep=d.get("remember_output") is not False
        entry=_clean_closed_session(raw,keep)
        d["closed"]=([entry]+_store_list(d,"closed",lambda x:_clean_closed_session(x,keep)))[:CLOSED_SESSIONS_MAX]
    _update_sessions_store(mutate)
    return sessions_state()
def pop_closed_session(entry_id=None):
    """Take one entry (the newest when entry_id is empty) off the recently closed list and return it, so reopening it twice opens two shells only on purpose."""
    key=str(entry_id or "")
    found={}
    def mutate(d):
        keep=d.get("remember_output") is not False
        items=_store_list(d,"closed",lambda x:_clean_closed_session(x,keep))
        for index,item in enumerate(items):
            if not key or item["id"]==key:
                found["entry"]=items.pop(index)
                break
        d["closed"]=items
    _update_sessions_store(mutate)
    state=sessions_state()
    state["entry"]=found.get("entry")
    return state
def forget_closed_session(entry_id=None):
    key=str(entry_id or "")
    _update_sessions_store(lambda d:d.__setitem__("closed",[] if not key else [x for x in _store_list(d,"closed",_clean_closed_session) if x["id"]!=key]))
    return sessions_state()
def set_remember_output(enabled):
    def mutate(d):
        d["remember_output"]=bool(enabled)
        if not enabled:d["closed"]=_store_list(d,"closed",lambda x:_clean_closed_session(x,False))
    _update_sessions_store(mutate)
    return sessions_state()
def set_workspace(raw):
    ws=clean_workspace(raw)
    _update_sessions_store(lambda d:d.__setitem__("workspace",ws))
    return ws
