import ipaddress,os,re,shlex,shutil,stat,subprocess,threading,time,uuid
from datetime import datetime,timezone
from Cores import common_db
STORE_KEY="ssh_connections"
KEYRING_SERVICE="LOYA NG - SSH connections"
CONNECTIONS_MAX=200
NAME_MAX=60
HOST_MAX=253
USER_MAX=64
PATH_MAX=1024
SECRET_MAX=1024
DEFAULT_PORT=22
TEST_CONNECT_SECONDS=5
TEST_TIMEOUT_SECONDS=20
AUTOFILL_SECONDS=120
AUTOFILL_POLL_SECONDS=0.15
AUTOFILL_TAIL=4096
SCOPE_PATH="terminal"
NULL_KNOWN_HOSTS="NUL" if os.name=="nt" else "/dev/null"
OPTIONS=(
    ("keepalive","Keep the session alive (a probe every 30 seconds)",("-o","ServerAliveInterval=30","-o","ServerAliveCountMax=3")),
    ("compression","Compression",("-C",)),
    ("identities_only","Offer only this key file",("-o","IdentitiesOnly=yes")),
    ("password_only","Password login only, no keys",("-o","PubkeyAuthentication=no","-o","PreferredAuthentications=password,keyboard-interactive")),
    ("accept_new_host_key","Accept a new host key without asking",("-o","StrictHostKeyChecking=accept-new")),
    ("no_host_key_check","Do not check or save the host key (lab hosts only)",("-o","StrictHostKeyChecking=no","-o","UserKnownHostsFile="+NULL_KNOWN_HOSTS)),
    ("legacy_algorithms","Allow old algorithms (ssh-rsa, SHA1 key exchange)",("-o","HostKeyAlgorithms=+ssh-rsa","-o","PubkeyAcceptedAlgorithms=+ssh-rsa","-o","KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group1-sha1")),
    ("agent_forwarding","Forward the SSH agent (only to hosts you trust)",("-A",)),
    ("ipv4","IPv4 only",("-4",)),
    ("ipv6","IPv6 only",("-6",)),
    ("verbose","Verbose output",("-v",)),
)
OPTION_ARGS={option_id:arguments for option_id,_label,arguments in OPTIONS}
OPTION_CONFLICTS=(("ipv4","ipv6"),("accept_new_host_key","no_host_key_check"))
SECRET_KINDS=("password","passphrase")
ID_PATTERN=re.compile(r"ssh_[0-9a-f]{12}\Z")
HOST_NAME_PATTERN=re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,251}[a-z0-9])?$")
ZONE_PATTERN=re.compile(r"^[A-Za-z0-9_.-]{1,32}$")
USER_PATTERN=re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.$@\\-]{0,%d}$"%(USER_MAX-1))
CONTROL_PATTERN=re.compile("[\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069]")
PROXY_KINDS={"socks5":("socks5","5"),"socks4":("socks4","4"),"http":("http","connect")}
NO_SSH="The OpenSSH client (ssh) was not found. On Windows add it in Settings, Optional features, OpenSSH Client. On Kali run: sudo apt install openssh-client"
NO_KEYRING_NOTICE="No OS keyring is available here, so nothing was saved. ssh asks for it each time."
_live={}
_live_lock=threading.Lock()
class SshError(ValueError):pass
def _norm(value):return (str(value) if value is not None else "").replace("\x00","").strip()
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _require_unlocked():
    if common_db.is_locked():raise SshError("LOYA NG is locked. Unlock it to continue.")
def _terminal():
    from Cores.Services import terminal_service as _terminal_service
    return _terminal_service
def _pivot():
    from Cores.Services import pivot_profiles as _pivot_profiles
    return _pivot_profiles
def _agents():
    from Cores.Services import ext_agents_service as _agents_service
    return _agents_service
def _keyring():
    try:return _agents()._keyring()
    except Exception:return None
def keyring_available():return _keyring() is not None
def _keyring_user(connection_id,kind):return _agents()._kr_user("ssh:"+connection_id+":"+kind)
def _store_secret(connection_id,kind,value):
    keyring=_keyring()
    if keyring is None:return False
    try:
        keyring.set_password(KEYRING_SERVICE,_keyring_user(connection_id,kind),value)
        return keyring.get_password(KEYRING_SERVICE,_keyring_user(connection_id,kind))==value
    except Exception:return False
def _read_secret(connection_id,kind):
    keyring=_keyring()
    if keyring is None:return ""
    try:return str(keyring.get_password(KEYRING_SERVICE,_keyring_user(connection_id,kind)) or "")
    except Exception:return ""
def _forget_secret(connection_id,kind):
    keyring=_keyring()
    if keyring is None:return
    try:keyring.delete_password(KEYRING_SERVICE,_keyring_user(connection_id,kind))
    except Exception:pass
def check_host(raw,label="host"):
    host=_norm(raw)
    if host.startswith("[") and host.endswith("]"):host=host[1:-1]
    if not host:raise SshError("Type the %s, for example 10.10.10.5 or web01.example.com"%label)
    if len(host)>HOST_MAX or CONTROL_PATTERN.search(host):raise SshError("The %s has a control character or is too long."%label)
    address,_mark,zone=host.partition("%")
    try:parsed=ipaddress.ip_address(address)
    except ValueError:parsed=None
    if parsed is not None:
        if zone and not (parsed.version==6 and ZONE_PATTERN.match(zone)):raise SshError("The %s has an address zone that cannot be used."%label)
        return str(parsed)+("%"+zone if zone else "")
    lowered=host.lower().rstrip(".")
    if not HOST_NAME_PATTERN.match(lowered):raise SshError("The %s is an IP address or a host name, with no spaces, slashes or options."%label)
    return lowered
def check_port(raw,label="port"):
    text=_norm(raw)
    if not text:return DEFAULT_PORT
    try:port=int(text)
    except (TypeError,ValueError):port=0
    if not 1<=port<=65535:raise SshError("The %s is a number from 1 to 65535."%label)
    return port
def check_user(raw,label="user name"):
    user=_norm(raw)
    if not user:return ""
    if not USER_PATTERN.match(user):raise SshError("The %s can have letters, digits and . _ - $ @ \\ and cannot start with a dash."%label)
    return user
def expand_key_path(path):return os.path.abspath(os.path.expandvars(os.path.expanduser(path)))
def check_key_path(raw,must_exist=True):
    path=_norm(raw)
    if not path:return ""
    if len(path)>PATH_MAX or CONTROL_PATTERN.search(path) or '"' in path:raise SshError("The key file path has a quote or a control character, or it is too long.")
    if path.startswith("-"):raise SshError("The key file path cannot start with a dash.")
    full=expand_key_path(path)
    if must_exist and not os.path.isfile(full):raise SshError("The key file was not found: "+full)
    if must_exist and full.lower().endswith(".pub"):raise SshError("That is the public key. Pick the private key file (the one without .pub).")
    return path
def key_warning(path):
    if not path:return ""
    full=expand_key_path(path)
    if not os.path.isfile(full):return "The key file was not found: "+full
    if os.name!="nt":
        try:mode=stat.S_IMODE(os.stat(full).st_mode)
        except OSError:return ""
        if mode&0o077:return "Other users can read the key file, so ssh will refuse it. Run: chmod 600 "+shlex.quote(full)
    return ""
def parse_jump(raw):
    text=_norm(raw)
    if not text:return None
    if "," in text:raise SshError("One jump host only, as user@host:port")
    user,_mark,rest=text.rpartition("@")
    port=""
    if rest.startswith("["):
        host,_bracket,tail=rest[1:].partition("]")
        if tail and not tail.startswith(":"):raise SshError("The jump host is written as user@host:port")
        port=tail[1:]
    elif rest.count(":")==1:host,_colon,port=rest.partition(":")
    else:host=rest
    return {"user":check_user(user,"jump host user name"),"host":check_host(host,"jump host"),"port":check_port(port,"jump host port")}
def jump_text(jump):
    if not jump:return ""
    host="["+jump["host"]+"]" if ":" in jump["host"] else jump["host"]
    return (jump["user"]+"@" if jump["user"] else "")+host+(":"+str(jump["port"]) if jump["port"]!=DEFAULT_PORT else "")
def check_options(raw):
    wanted=raw if isinstance(raw,(list,tuple)) else []
    chosen=[option_id for option_id,_label,_arguments in OPTIONS if option_id in wanted]
    for first,second in OPTION_CONFLICTS:
        if first in chosen and second in chosen:raise SshError("Pick one of these two options, not both: %s, %s"%(first.replace("_"," "),second.replace("_"," ")))
    return chosen
def _project_view(uid):
    try:
        from Cores.Services.projects import store as _projects
        view=_projects.by_uid(uid)
    except Exception:return None
    return view if isinstance(view,dict) else None
def _clean_project(raw):return _terminal().clean_project_uid(raw)
def _fields(raw,must_exist=True):
    name=CONTROL_PATTERN.sub("",_norm(raw.get("name")))[:NAME_MAX]
    host=check_host(raw.get("host"))
    user=check_user(raw.get("user"))
    port=check_port(raw.get("port"))
    project_uid=_clean_project(raw.get("project_uid"))
    return {"name":name or ((user+"@" if user else "")+host)[:NAME_MAX],"host":host,"port":port,"user":user,"key_path":check_key_path(raw.get("key_path"),must_exist),"jump":jump_text(parse_jump(raw.get("jump"))),"use_pivot":bool(raw.get("use_pivot")) and bool(project_uid),"options":check_options(raw.get("options")),"project_uid":project_uid,"target_id":CONTROL_PATTERN.sub("",_norm(raw.get("target_id")))[:120]}
def _clean(stored):
    if not isinstance(stored,dict):return None
    connection_id=_norm(stored.get("id"))
    if not ID_PATTERN.match(connection_id):return None
    try:entry=_fields(stored,False)
    except SshError:return None
    entry["id"]=connection_id
    entry["password_saved"]=stored.get("password_saved") is True
    entry["passphrase_saved"]=stored.get("passphrase_saved") is True and bool(entry["key_path"])
    for stamp in ("created","updated","last_connected"):entry[stamp]=_norm(stored.get(stamp))[:40]
    return entry
def _clean_all(stored):
    seen=set()
    out=[]
    for row in stored if isinstance(stored,list) else ():
        entry=_clean(row)
        if entry and entry["id"] not in seen:
            seen.add(entry["id"])
            out.append(entry)
    return out
def _read_all():return _clean_all(_terminal()._read_sessions_store().get(STORE_KEY))
def _mutate(change):
    result={}
    def apply(data):
        entries=_clean_all(data.get(STORE_KEY))
        result["value"]=change(entries)
        data[STORE_KEY]=entries
    try:_terminal()._update_sessions_store(apply)
    except OSError:raise SshError("The SSH connections could not be saved.") from None
    return result.get("value")
def _find(connection_id):
    wanted=_norm(connection_id)
    for entry in _read_all():
        if entry["id"]==wanted:return entry
    raise SshError("That SSH connection no longer exists.")
def destination(entry):return (entry["user"]+"@" if entry["user"] else "")+entry["host"]
def ssh_binary():
    if os.name=="nt":
        root=os.environ.get("SystemRoot",r"C:\Windows")
        for folder in ("System32","Sysnative"):
            bundled=os.path.join(root,folder,"OpenSSH","ssh.exe")
            if os.path.isfile(bundled):return bundled
    return shutil.which("ssh") or ""
def base_arguments(entry,batch=False):
    arguments=[]
    if batch:arguments+=["-o","BatchMode=yes","-o","ConnectTimeout=%d"%TEST_CONNECT_SECONDS]
    for option_id in entry["options"]:arguments+=list(OPTION_ARGS[option_id])
    if entry["port"]!=DEFAULT_PORT:arguments+=["-p",str(entry["port"])]
    if entry["key_path"]:arguments+=["-i",expand_key_path(entry["key_path"])]
    if entry["jump"]:arguments+=["-J",entry["jump"]]
    if entry["user"]:arguments+=["-l",entry["user"]]
    return arguments
def proxy_tool():
    for name in ("ncat","nc") if os.name!="nt" else ("ncat",):
        if shutil.which(name):return name
    return ""
def proxy_command(kind,host,port,tool):
    endpoint=("["+host+"]" if ":" in host else host)+":"+str(port)
    if tool=="ncat":return "ncat --proxy %s --proxy-type %s %%h %%p"%(endpoint,PROXY_KINDS[kind][0])
    return "nc -X %s -x %s %%h %%p"%(PROXY_KINDS[kind][1],endpoint)
def pivot_route(entry,owner):
    if not entry["use_pivot"]:return {"prefix":[],"arguments":[],"label":""}
    pivot=_pivot()
    view=pivot.get(entry["project_uid"])
    if view["type"]=="none":raise SshError("This connection uses the project pivot, but the project has no pivot. Set one in the Pivot tab of the project, or switch the pivot off for this connection.")
    plan=pivot.command_plan(entry["project_uid"],"shell" if os.name!="nt" else "powershell",owner,"terminal")
    if not plan["active"]:raise SshError("The project pivot is not switched on for terminal sessions. Turn that on in the Pivot tab of the project, or switch the pivot off for this connection.")
    if plan["mode"]=="proxychains":
        if plan["error"]:raise SshError("The project pivot %s cannot be used here. %s"%(plan["endpoint"],plan["error"]))
        return {"prefix":shlex.split(plan["prefix"]),"arguments":[],"label":plan["label"]}
    if view["username"] or view["password_stored"]:raise SshError("The project pivot has a login, so ssh can use it only through proxychains4 on Linux: the proxy password is never written into a command line.")
    if entry["jump"]:raise SshError("A jump host together with the project pivot needs proxychains4 on Linux.")
    tool=proxy_tool()
    if not tool:raise SshError("ssh needs a helper to go through the pivot %s. Install ncat (it comes with Nmap)%s."%(plan["endpoint"],"" if os.name=="nt" else " or proxychains4"))
    return {"prefix":[],"arguments":["-o","ProxyCommand="+proxy_command(view["type"],view["host"],view["port"],tool)],"label":plan["label"]}
def build_plan(entry,batch=False,owner=""):
    binary=ssh_binary()
    if not binary:raise SshError(NO_SSH)
    if entry["key_path"]:check_key_path(entry["key_path"],True)
    route=pivot_route(entry,owner or "ssh:"+entry.get("id","test"))
    argv=route["prefix"]+[binary]+route["arguments"]+base_arguments(entry,batch)+[entry["host"]]+(["exit"] if batch else [])
    return {"argv":argv,"pivot":route["label"]}
def command_preview(entry):
    words=["ssh"]+base_arguments(entry)+[entry["host"]]
    return subprocess.list2cmdline(words) if os.name=="nt" else shlex.join(words)
def scope_texts(entry):
    texts=["ssh "+("-p %d "%entry["port"])+entry["host"]]
    jump=parse_jump(entry["jump"])
    if jump:texts.append("ssh -p %d %s"%(jump["port"],jump["host"]))
    return texts
def scope_context(entry):return {"project_uid":entry["project_uid"],"target_id":entry["target_id"],"path":SCOPE_PATH}
def require_scope(entry,token=None):
    from Cores.Services.scope import gate as _gate
    try:return _gate.require(scope_texts(entry),scope_context(entry),token)
    except _gate.ScopeCheckRequired:
        _audit("ssh_connect","SSH connection %s to %s was stopped by the scope check"%(entry["name"],destination(entry)),False)
        raise
    except Exception:return None
def _public(entry):
    view=_project_view(entry["project_uid"]) if entry["project_uid"] else None
    out=dict(entry)
    out.update({"destination":destination(entry),"project_name":_norm(view.get("name"))[:120] if view else "","project_color":_norm(view.get("color"))[:20] if view else "","project_missing":bool(entry["project_uid"]) and view is None,"key_warning":key_warning(entry["key_path"]),"command":command_preview(entry)})
    return out
def describe():
    binary=ssh_binary()
    return {"options":[{"id":option_id,"label":label,"arguments":list(arguments)} for option_id,label,arguments in OPTIONS],"keyring":keyring_available(),"ssh":bool(binary),"ssh_path":binary,"ssh_missing":"" if binary else NO_SSH,"platform":"windows" if os.name=="nt" else "linux","default_port":DEFAULT_PORT,"max":CONNECTIONS_MAX}
def list_connections():
    _require_unlocked()
    return [_public(entry) for entry in sorted(_read_all(),key=lambda entry:entry["name"].casefold())]
def get(connection_id):
    _require_unlocked()
    return _public(_find(connection_id))
def _summary(entry):
    parts=["%s port %d"%(destination(entry),entry["port"])]
    if entry["key_path"]:parts.append("key file "+entry["key_path"])
    if entry["jump"]:parts.append("jump host "+entry["jump"])
    if entry["use_pivot"]:parts.append("through the project pivot")
    if entry["options"]:parts.append("options "+", ".join(entry["options"]))
    if entry["project_uid"]:parts.append("project "+entry["project_uid"])
    return ", ".join(parts)
def _changes(before,after,secrets_changed):
    names=[name for name in ("name","host","port","user","key_path","jump","use_pivot","options","project_uid","target_id") if before[name]!=after[name]]
    return names+secrets_changed
def _secret_value(payload,kind):
    value=str(payload.get(kind) or "")
    if not value:return ""
    if len(value)>SECRET_MAX or "\n" in value or "\r" in value or "\x00" in value:raise SshError("The %s has a line break or is longer than %d characters."%(kind,SECRET_MAX))
    return value
def save(payload):
    _require_unlocked()
    payload=payload if isinstance(payload,dict) else {}
    entry=_fields(payload,True)
    if entry["project_uid"] and _project_view(entry["project_uid"]) is None:raise SshError("That project no longer exists.")
    connection_id=_norm(payload.get("id"))
    existing=None
    if connection_id:existing=_find(connection_id)
    else:connection_id="ssh_"+uuid.uuid4().hex[:12]
    password=_secret_value(payload,"password")
    passphrase=_secret_value(payload,"passphrase")
    if passphrase and not entry["key_path"]:raise SshError("A passphrase needs a key file.")
    entry["id"]=connection_id
    entry["created"]=existing["created"] if existing else _now()
    entry["updated"]=_now()
    entry["last_connected"]=existing["last_connected"] if existing else ""
    notices=[]
    changed=[]
    for kind,value,keep in (("password",password,True),("passphrase",passphrase,bool(entry["key_path"]))):
        flag=kind+"_saved"
        had=bool(existing and existing[flag])
        entry[flag]=had
        if value:
            if _store_secret(connection_id,kind,value):entry[flag]=True
            else:
                entry[flag]=False
                notices.append(NO_KEYRING_NOTICE)
            changed.append(kind)
        elif had and (payload.get("clear_"+kind) is True or not keep):
            _forget_secret(connection_id,kind)
            entry[flag]=False
            changed.append(kind)
    def change(entries):
        for index,item in enumerate(entries):
            if item["id"]==connection_id:
                entries[index]=entry
                return
        if len(entries)>=CONNECTIONS_MAX:raise SshError("You can keep up to %d SSH connections. Delete one first."%CONNECTIONS_MAX)
        entries.append(entry)
    try:_mutate(change)
    except SshError:
        if existing is None:
            for kind in SECRET_KINDS:_forget_secret(connection_id,kind)
        raise
    if existing is None:_audit("ssh_connection_added","SSH connection %s added: %s"%(entry["name"],_summary(entry)))
    else:
        names=_changes(existing,entry,changed)
        if names:_audit("ssh_connection_changed","SSH connection %s changed (%s): %s"%(entry["name"],", ".join(names),_summary(entry)))
    out=_public(entry)
    out["notices"]=list(dict.fromkeys(notices))
    return out
def delete(connection_id):
    _require_unlocked()
    entry=_find(connection_id)
    _mutate(lambda entries:entries.__setitem__(slice(None),[item for item in entries if item["id"]!=entry["id"]]))
    for kind in SECRET_KINDS:_forget_secret(entry["id"],kind)
    _audit("ssh_connection_deleted","SSH connection %s deleted: %s"%(entry["name"],_summary(entry)))
    return {"deleted":True,"id":entry["id"]}
def _touch_connected(connection_id):
    def change(entries):
        for item in entries:
            if item["id"]==connection_id:item["last_connected"]=_now()
    try:_mutate(change)
    except Exception:pass
def prompt_patterns(entry):
    patterns={}
    if entry["key_path"]:patterns["passphrase"]=re.compile(r"(?:^|\n)Enter passphrase for key '"+re.escape(expand_key_path(entry["key_path"]))+r"': ?\Z")
    user=re.escape(entry["user"]) if entry["user"] else r"[^\s@'\x1b]{1,64}"
    patterns["password"]=re.compile(r"(?:^|\n)"+user+"@"+re.escape(entry["host"])+r"'s password: ?\Z",re.IGNORECASE)
    return patterns
def autofill_step(text,patterns,secrets,sent):
    for kind in SECRET_KINDS:
        if kind in sent or not secrets.get(kind) or kind not in patterns:continue
        if patterns[kind].search(text):return kind
    return ""
def _watch_prompts(session,entry,secrets):
    terminal=_terminal()
    patterns=prompt_patterns(entry)
    sent=set()
    cursor=0
    tail=""
    deadline=time.monotonic()+AUTOFILL_SECONDS
    while time.monotonic()<deadline and session.alive() and len(sent)<len([kind for kind in SECRET_KINDS if secrets.get(kind)]):
        time.sleep(AUTOFILL_POLL_SECONDS)
        try:chunk=session.read_since(cursor)
        except Exception:return
        cursor=chunk["cursor"]
        if not chunk["text"]:continue
        tail=(tail+chunk["text"])[-AUTOFILL_TAIL:]
        kind=autofill_step(terminal._terminal_plain(tail),patterns,secrets,sent)
        if kind:
            sent.add(kind)
            tail=""
            session.write(secrets[kind]+"\r")
def _watch_end(session,connection_id,owner):
    while session.alive():time.sleep(1)
    with _live_lock:
        others=_live.get(connection_id,set())
        others.discard(session.id)
        last=not others
        if last:_live.pop(connection_id,None)
    if last:
        try:_pivot().release(owner)
        except Exception:pass
def _session_shell():
    terminal=_terminal()
    if os.name!="nt":return "shell"
    ids=[shell["id"] for shell in terminal.list_shells()]
    for wanted in ("powershell","pwsh","cmd"):
        if wanted in ids:return wanted
    return ids[0] if ids else "powershell"
def _free_label(name):
    terminal=_terminal()
    return terminal._free_task_label(("SSH "+name)[:56])
def connect(connection_id,cols=0,rows=0,emulator=True,scope_token=None):
    _require_unlocked()
    entry=_find(connection_id)
    terminal=_terminal()
    owner="ssh:"+entry["id"]
    try:plan=build_plan(entry,False,owner)
    except SshError as error:
        _audit("ssh_connect","SSH connection %s to %s did not start: %s"%(entry["name"],destination(entry),str(error)[:200]),False)
        raise
    require_scope(entry,scope_token)
    secrets={kind:_read_secret(entry["id"],kind) for kind in SECRET_KINDS if entry[kind+"_saved"]}
    shell_id=_session_shell()
    try:session=terminal.TerminalSession(shell_id,plan["argv"],"",None,(cols,rows),prefer_conpty=True,raw=bool(emulator))
    except Exception as error:
        _audit("ssh_connect","SSH connection %s to %s did not start: %s"%(entry["name"],destination(entry),str(error)[:200]),False)
        raise SshError("ssh could not start: "+str(error)[:200]) from None
    session.ssh_connection=entry["id"]
    session.label_auto=False
    with terminal._lock:
        session.label=_free_label(entry["name"])
        terminal._sessions[session.id]=session
    with _live_lock:_live.setdefault(entry["id"],set()).add(session.id)
    binding=None
    if entry["project_uid"]:
        try:binding=terminal.bind_session(session.id,entry["project_uid"],entry["target_id"])
        except Exception:binding=None
    if any(secrets.values()):threading.Thread(target=_watch_prompts,args=(session,entry,secrets),daemon=True,name="loya-ssh-autofill").start()
    threading.Thread(target=_watch_end,args=(session,entry["id"],owner),daemon=True,name="loya-ssh-end").start()
    _touch_connected(entry["id"])
    _audit("ssh_connect","SSH connection %s opened to %s port %d%s%s%s"%(entry["name"],destination(entry),entry["port"],", jump host "+entry["jump"] if entry["jump"] else "",", "+plan["pivot"] if plan["pivot"] else "",", project "+entry["project_uid"] if binding else ""))
    return {"session_id":session.id,"shell_id":shell_id,"label":session.label,"emulator":bool(emulator),"backend":terminal.session_backend(session),"project_uid":entry["project_uid"] if binding else "","target_id":binding["target_id"] if binding else "","pivot":plan["pivot"],"autofill":[kind for kind in SECRET_KINDS if secrets.get(kind)]}
def classify_test(code,output):
    text=str(output or "")
    low=text.lower()
    last=next((line.strip() for line in reversed(text.splitlines()) if line.strip()),"")[:240]
    if code==0:return {"ok":True,"state":"connected","message":"Connected and logged in without a prompt."}
    if "remote host identification has changed" in low:return {"ok":False,"state":"host_key_changed","message":"The host key of this server changed since the last time. Check that it is the right machine before you connect."}
    if "host key verification failed" in low:return {"ok":True,"state":"host_key_unknown","message":"The server answered. Its host key is not known yet: connect once and accept it."}
    if "permission denied" in low:return {"ok":True,"state":"needs_login","message":"The server answered. The login needs a password or a passphrase, which the test never sends."}
    if "passphrase" in low or "incorrect passphrase" in low:return {"ok":True,"state":"needs_login","message":"The server answered. The key needs its passphrase, which the test never sends."}
    if "could not resolve hostname" in low:return {"ok":False,"state":"unresolved","message":"The host name could not be resolved."}
    if "connection refused" in low:return {"ok":False,"state":"refused","message":"The connection was refused: nothing listens on that port."}
    if "timed out" in low or "timeout" in low:return {"ok":False,"state":"timeout","message":"No answer within %d seconds."%TEST_CONNECT_SECONDS}
    if "unprotected private key" in low or "bad permissions" in low:return {"ok":False,"state":"key_permissions","message":"ssh refused the key file because other users can read it."}
    return {"ok":False,"state":"failed","message":last or "ssh ended with exit code %s."%code}
def _run_test(argv):
    flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
    try:done=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=TEST_TIMEOUT_SECONDS,creationflags=flags)
    except subprocess.TimeoutExpired:return None,"timed out"
    return done.returncode,done.stdout.decode("utf-8",errors="replace")
def test(connection_id="",payload=None,scope_token=None):
    _require_unlocked()
    if isinstance(payload,dict) and _norm(payload.get("host")):
        entry=_fields(payload,True)
        entry["id"]=_norm(payload.get("id")) if ID_PATTERN.match(_norm(payload.get("id"))) else "test"
    else:entry=_find(connection_id)
    owner="ssh-test:"+entry["id"]
    plan=build_plan(entry,True,owner)
    require_scope(entry,scope_token)
    began=time.monotonic()
    try:
        code,output=_run_test(plan["argv"])
        result=classify_test(code,output)
    except OSError as error:result={"ok":False,"state":"failed","message":"ssh could not start: "+str(getattr(error,"strerror",None) or error)[:160]}
    finally:
        try:_pivot().release(owner)
        except Exception:pass
    result["elapsed_ms"]=int((time.monotonic()-began)*1000)
    result["destination"]=destination(entry)
    result["pivot"]=plan["pivot"]
    _audit("ssh_test","SSH test to %s port %d%s: %s"%(destination(entry),entry["port"],", "+plan["pivot"] if plan["pivot"] else "",result["state"]),result["ok"])
    return result
def prefill(target_id="",host="",project_uid=""):
    _require_unlocked()
    target=CONTROL_PATTERN.sub("",_norm(target_id))[:120]
    address=_norm(host)
    try:address=check_host(address) if address else ""
    except SshError:address=""
    known=[_public(entry) for entry in _read_all() if address and entry["host"]==address]
    return {"name":"","host":address,"port":DEFAULT_PORT,"user":"","key_path":"","jump":"","use_pivot":False,"options":[],"project_uid":_clean_project(project_uid),"target_id":target,"existing":known}
