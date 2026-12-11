import atexit,hashlib,ipaddress,os,re,shlex,shutil,socket,threading,time
from datetime import datetime,timezone
from Cores import common_db
from Cores import settings_lock as _settings_file
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
SETTINGS_KEY="pivot_profiles"
TYPES=("none","socks5","socks4","http","proxychains")
PROXY_TYPES=("socks5","socks4","http")
LOGIN_TYPES=("socks5","http")
TYPE_LABELS={"none":"No pivot","socks5":"SOCKS5","socks4":"SOCKS4","http":"HTTP proxy","proxychains":"proxychains config file"}
USES=("terminal","chain_commands","chain_http","tools")
USE_LABELS={"terminal":"Terminal sessions of this project","chain_commands":"Chain command nodes and batch runs","chain_http":"Chain HTTP nodes","tools":"Tool launches in the terminal"}
CHAIN_MODES=("strict","dynamic")
CHAIN_LABELS={"strict":"Strict chain","dynamic":"Dynamic chain"}
ENV_NAMES=("ALL_PROXY","HTTPS_PROXY","HTTP_PROXY")
ENV_SCHEMES={"socks5":("socks5","socks5h"),"socks4":("socks4","socks4a"),"http":("http","http")}
PROXYCHAINS_BINARY="proxychains4"
HOST_MAX=253
CREDENTIAL_MAX=255
PATH_MAX=1024
TEST_TIMEOUT_SECONDS=5
CONF_READ_TIMEOUT_MS=15000
CONF_CONNECT_TIMEOUT_MS=8000
KEYRING_SERVICE="LOYA NG - Pivot profiles"
RUN_FOLDER=("run","pivot")
PASSWORD_GONE="The proxy password is gone. Type it again in the Pivot tab of the project."
LOGIN_NEEDS_PROXYCHAINS="This pivot has a login. Commands can use it only through proxychains4 on Linux, because the password is never written into a command line."
UID_PATTERN=re.compile(r"pj_[0-9a-f]{16}\Z")
HOST_PATTERN=re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
NUMERIC_LABEL_PATTERN=re.compile(r"^(?:\d+|0x[0-9a-f]*)$")
CREDENTIAL_PATTERN=re.compile(r"^[\x21-\x7e]{1,%d}$"%CREDENTIAL_MAX)
CONTROL_PATTERN=re.compile("[\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069]")
CONF_NAME_PATTERN=re.compile(r"^pivot_(\d+)_[0-9a-f]{16}\.conf(?:\.new)?$")
CONF_ENTRY_PATTERN=re.compile(r"^(socks5|socks4|http|raw)\s+(\S+)\s+(\d{1,5})(?:\s|$)")
ALREADY_PATTERN=re.compile(r"^\s*(?:sudo\s+(?:-\S+\s+)*)?proxychains4?(?:\s|$)")
SUDO_PATTERN=re.compile(r"^\s*sudo\s+(?!-)")
ENV_IGNORED_TOOLS=frozenset(("nmap","masscan","zmap","rustscan","hping3","ping","ping6","traceroute","tcptraceroute","mtr","arp-scan","netdiscover","fping","nbtscan","onesixtyone","unicornscan"))
ENV_IGNORED_NOTICE="%s ignores the proxy variables, so it goes out directly, not through the pivot %s. Run it through proxychains4 instead: install proxychains4 here, or use a proxychains config file pivot in a Kali tab."
WRAPPER_WORDS=frozenset(("sudo","doas","time","nohup","env","exec","command","nice","stdbuf","timeout"))
SEGMENT_PATTERN=re.compile(r"&&|\|\||[;|&\n(){}]")
ASSIGNMENT_PATTERN=re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
REFUSED_HOSTS=frozenset(("metadata","metadata.google.internal","metadata.goog","instance-data","instance-data.ec2.internal"))
_session_passwords={}
_password_lock=threading.Lock()
_conf_files={}
_conf_lock=threading.RLock()
_swept={"done":False}
class PivotError(ValueError):pass
def _norm(value):return (str(value) if value is not None else "").replace("\x00","").strip()
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _require_unlocked():
    if common_db.is_locked():raise PivotError("LOYA NG is locked. Unlock it to continue.")
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _ext():
    from Cores.Services import ext_agents_service as _agents
    return _agents
def _metadata_addresses():
    from Cores.Services import flow_nodes as _nodes
    return _nodes.METADATA_ADDRESSES
def clean_uid(value):
    text=_norm(value)
    return text if UID_PATTERN.match(text) else ""
def _project_name(uid):
    from Cores.Services.projects import store as _projects
    view=_projects.by_uid(uid)
    return _norm(view.get("name"))[:80] or uid if isinstance(view,dict) else None
def shown_host(host):return "["+host+"]" if ":" in host else host
def address_refusal(address):
    try:parsed=ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:return "not an address"
    if getattr(parsed,"ipv4_mapped",None):parsed=parsed.ipv4_mapped
    if str(parsed) in _metadata_addresses():return "a cloud metadata address"
    if parsed.is_link_local:return "a link-local address"
    if parsed.is_unspecified:return "an unspecified address"
    if parsed.is_multicast:return "a multicast address"
    if parsed.is_reserved and not parsed.is_loopback:return "a reserved address"
    return ""
def check_host(raw):
    host=_norm(raw).lower()
    if host.startswith("[") and host.endswith("]"):host=host[1:-1]
    host=host.rstrip(".")
    if not host:raise PivotError("Type the proxy host, for example 127.0.0.1")
    if len(host)>HOST_MAX or CONTROL_PATTERN.search(host) or any(mark in host for mark in " \\/@"):raise PivotError("The proxy host has a space, a slash, an @ or a control character, or it is too long.")
    if host in REFUSED_HOSTS:raise PivotError("That host is a cloud metadata address and is refused.")
    try:address=ipaddress.ip_address(host)
    except ValueError:address=None
    if address is None:
        if not HOST_PATTERN.match(host) or NUMERIC_LABEL_PATTERN.match(host.rsplit(".",1)[-1]):raise PivotError("The proxy host is an IP address or a host name, for example 127.0.0.1")
        return host
    why=address_refusal(host)
    if why:raise PivotError("The proxy host %s is %s and is refused. Loopback and private addresses are allowed."%(host,why))
    mapped=getattr(address,"ipv4_mapped",None)
    return str(mapped or address)
def check_port(raw):
    try:port=int(_norm(raw))
    except (TypeError,ValueError):port=0
    if not 1<=port<=65535:raise PivotError("The proxy port is a number from 1 to 65535.")
    return port
def check_credential(raw,label):
    text=str(raw if raw is not None else "")
    if not CREDENTIAL_PATTERN.match(text):raise PivotError("The %s has a space, a line break or a character that cannot be sent, or it is longer than %d characters."%(label,CREDENTIAL_MAX))
    return text
def check_username(kind,raw):
    name=_norm(raw)
    if not name:return ""
    if kind not in PROXY_TYPES:raise PivotError("A proxychains config file holds its own logins.")
    check_credential(name,"user name")
    if kind=="http" and ":" in name:raise PivotError("An HTTP proxy user name cannot contain a colon.")
    return name
def check_conf_path(raw):
    path=_norm(raw)
    if not path:raise PivotError("Type the path of the proxychains config file, for example /etc/proxychains4.conf")
    if len(path)>PATH_MAX or CONTROL_PATTERN.search(path):raise PivotError("The proxychains config path has a control character or is too long.")
    if not path.startswith("/"):raise PivotError("The proxychains config path is an absolute Linux path that starts with /")
    return path
def _clean_uses(raw,kind):
    wanted=raw if isinstance(raw,(list,tuple)) else []
    return [name for name in USES if name in wanted and not (kind=="proxychains" and name=="chain_http")]
def _fields(kind,raw):
    proxied=kind in PROXY_TYPES
    return {"type":kind,"host":check_host(raw.get("host")) if proxied else "","port":check_port(raw.get("port")) if proxied else 0,"username":check_username(kind,raw.get("username")) if proxied else "","chain":"dynamic" if _norm(raw.get("chain")).lower()=="dynamic" else "strict","proxy_dns":raw.get("proxy_dns") is not False,"conf_path":check_conf_path(raw.get("conf_path")) if kind=="proxychains" else "","uses":_clean_uses(raw.get("uses"),kind)}
def _clean(stored):
    if not isinstance(stored,dict):return None
    kind=_norm(stored.get("type")).lower()
    if kind not in TYPES or kind=="none":return None
    try:profile=_fields(kind,stored)
    except PivotError:return None
    store=_norm(stored.get("password_store"))
    profile["password_store"]=store if store in ("keyring","encrypted","session") and kind in LOGIN_TYPES and profile["username"] else ""
    profile["updated_at"]=_norm(stored.get("updated_at"))[:40]
    return profile
def _clean_all(stored):
    out={}
    for uid,row in (stored.items() if isinstance(stored,dict) else ()):
        profile=_clean(row)
        if profile and clean_uid(uid):out[clean_uid(uid)]=profile
    return out
def _stored_all():
    data=_settings_file.read_settings(_settings_path())
    return _clean_all(data.get(SETTINGS_KEY) if isinstance(data,dict) else {})
def _mutate(change):
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        profiles=_clean_all(data.get(SETTINGS_KEY))
        result=change(profiles)
        data[SETTINGS_KEY]=profiles
        _settings_file.save_settings(_settings_path(),data)
    return result
def _keyring_user(uid):return _ext()._kr_user("pivot:"+uid)
def _store_password(uid,password):
    try:keyring=_ext()._keyring()
    except Exception:keyring=None
    if keyring is not None:
        try:
            keyring.set_password(KEYRING_SERVICE,_keyring_user(uid),password)
            if keyring.get_password(KEYRING_SERVICE,_keyring_user(uid))==password:return "keyring"
        except Exception:pass
    try:secrets=_ext()._secrets()
    except Exception:secrets=None
    try:
        if secrets is not None and secrets.put(SETTINGS_KEY+":"+uid,password,"set"):return "encrypted"
    except Exception:pass
    with _password_lock:_session_passwords[uid]=password
    return "session"
def _forget_password(uid):
    try:
        keyring=_ext()._keyring()
        if keyring is not None:keyring.delete_password(KEYRING_SERVICE,_keyring_user(uid))
    except Exception:pass
    try:
        secrets=_ext()._secrets()
        if secrets is not None:secrets.delete(SETTINGS_KEY+":"+uid)
    except Exception:pass
    with _password_lock:_session_passwords.pop(uid,None)
def _read_password(uid,profile):
    store=profile["password_store"]
    try:
        if store=="keyring":
            keyring=_ext()._keyring()
            return str(keyring.get_password(KEYRING_SERVICE,_keyring_user(uid)) or "") if keyring is not None else ""
        if store=="encrypted":
            secrets=_ext()._secrets()
            return str(secrets.get(SETTINGS_KEY+":"+uid) or "") if secrets is not None else ""
    except Exception:return ""
    if store=="session":
        with _password_lock:return _session_passwords.get(uid,"")
    return ""
def _needed_password(uid,profile):
    if not profile["password_store"]:return ""
    password=_read_password(uid,profile)
    if not password:raise PivotError(PASSWORD_GONE)
    return password
def endpoint_text(profile):
    if profile["type"]=="proxychains":return profile["conf_path"]
    return shown_host(profile["host"])+":"+str(profile["port"])
def label_text(profile):
    if profile["type"]=="proxychains":return "via proxychains "+os.path.basename(profile["conf_path"])
    return "via pivot "+endpoint_text(profile)
def proxychains_path():return "" if os.name=="nt" else (shutil.which(PROXYCHAINS_BINARY) or "")
def shell_family(shell_id):
    shell=_norm(shell_id).lower()
    if shell=="cmd":return "cmd"
    if shell in ("powershell","pwsh"):return "powershell"
    return "posix"
def is_wsl_shell(shell_id):return _norm(shell_id).lower().startswith("wsl:")
def _is_loopback(host):
    if host=="localhost":return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False
def _warnings(uid,profile):
    out=[]
    has_login=bool(profile["username"] or profile["password_store"])
    if profile["password_store"]=="session":
        out.append("The password is kept only until LOYA NG closes: no OS keyring or encrypted store is available.")
        with _password_lock:gone=not _session_passwords.get(uid)
        if gone:out.append(PASSWORD_GONE)
    if profile["type"]=="proxychains":
        if os.name=="nt":out.append("A proxychains config file works in Kali (WSL) shells only. The path is read inside WSL and is not checked here.")
        elif not proxychains_path():out.append("proxychains4 is not installed, so this pivot cannot be used yet.")
        elif not os.path.isfile(profile["conf_path"]):out.append("The config file was not found: "+profile["conf_path"])
        return out
    if has_login and not proxychains_path():out.append(LOGIN_NEEDS_PROXYCHAINS)
    if has_login and not _is_loopback(profile["host"]):out.append("The proxy login is sent to "+endpoint_text(profile)+" without encryption.")
    if not has_login and not proxychains_path():out.append("Without proxychains4, commands get the ALL_PROXY, HTTPS_PROXY and HTTP_PROXY variables. Tools that ignore them (nmap, for example) are not routed through the pivot.")
    if profile["type"]=="socks4" and "chain_http" in profile["uses"]:out.append("SOCKS4 reaches IPv4 destinations only.")
    return out
def _public(uid,profile):
    if profile is None:return {"project_uid":uid,"type":"none","type_label":TYPE_LABELS["none"],"host":"","port":0,"endpoint":"","label":"","username":"","password_stored":False,"password_store":"","chain":"strict","proxy_dns":True,"conf_path":"","uses":list(USES),"active":False,"warnings":[],"updated_at":""}
    return {"project_uid":uid,"type":profile["type"],"type_label":TYPE_LABELS[profile["type"]],"host":profile["host"],"port":profile["port"],"endpoint":endpoint_text(profile),"label":label_text(profile),"username":profile["username"],"password_stored":bool(profile["password_store"]),"password_store":profile["password_store"],"chain":profile["chain"],"proxy_dns":profile["proxy_dns"],"conf_path":profile["conf_path"],"uses":list(profile["uses"]),"active":bool(profile["uses"]),"warnings":_warnings(uid,profile),"updated_at":profile["updated_at"]}
def describe():
    return {"types":[{"id":kind,"label":TYPE_LABELS[kind]} for kind in TYPES],"uses":[{"id":name,"label":USE_LABELS[name]} for name in USES],"chains":[{"id":mode,"label":CHAIN_LABELS[mode]} for mode in CHAIN_MODES],"platform":"windows" if os.name=="nt" else "linux","proxychains":bool(proxychains_path()),"http_node_types":list(PROXY_TYPES),"login_types":list(LOGIN_TYPES),"env_names":list(ENV_NAMES)}
def get(project_uid):
    uid=clean_uid(project_uid)
    if not uid:raise PivotError("Pick a project first.")
    return _public(uid,_stored_all().get(uid))
def statuses(project_uids=None):
    stored=_stored_all()
    wanted=[clean_uid(uid) for uid in project_uids] if isinstance(project_uids,(list,tuple)) else list(stored)
    return {uid:{"type":stored[uid]["type"],"endpoint":endpoint_text(stored[uid]),"label":label_text(stored[uid]),"uses":list(stored[uid]["uses"]),"active":bool(stored[uid]["uses"])} for uid in wanted if uid in stored}
def _summary(profile):
    uses=", ".join(profile["uses"]) or "nothing"
    return "%s %s, used by %s, login %s"%(TYPE_LABELS[profile["type"]],endpoint_text(profile),uses,"yes" if profile["username"] or profile["password_store"] else "no")
def _changes(before,after,password_changed):
    names=[name for name in ("type","host","port","username","chain","proxy_dns","conf_path","uses") if before[name]!=after[name]]
    if password_changed or before["password_store"]!=after["password_store"]:names.append("password")
    return names
def save(project_uid,payload):
    _require_unlocked()
    uid=clean_uid(project_uid)
    if not uid:raise PivotError("Pick a project first.")
    name=_project_name(uid)
    if name is None:raise PivotError("That project no longer exists.")
    payload=payload if isinstance(payload,dict) else {}
    kind=_norm(payload.get("type")).lower() or "none"
    if kind not in TYPES:raise PivotError("Pick SOCKS5, SOCKS4, an HTTP proxy or a proxychains config file.")
    if kind=="none":return remove(uid)
    profile=_fields(kind,payload)
    password=str(payload.get("password") or "")
    if password:
        if kind not in LOGIN_TYPES:raise PivotError(TYPE_LABELS[kind]+" has no password.")
        if not profile["username"]:raise PivotError("A password needs a user name.")
        check_credential(password,"password")
    existing=_stored_all().get(uid)
    kept=existing["password_store"] if existing and existing["type"]==kind and existing["username"]==profile["username"] and payload.get("clear_password") is not True else ""
    if password:store=_store_password(uid,password)
    elif kept:store=kept
    else:
        store=""
        if existing and existing["password_store"]:_forget_password(uid)
    profile["password_store"]=store
    profile["updated_at"]=_now()
    _mutate(lambda profiles:profiles.__setitem__(uid,profile))
    release_project(uid)
    if existing is None:_audit("pivot_set","Project %s pivot set: %s"%(name,_summary(profile)))
    else:
        changed=_changes(existing,profile,bool(password))
        if changed:_audit("pivot_changed","Project %s pivot changed (%s): %s"%(name,", ".join(changed),_summary(profile)))
    return _public(uid,profile)
def _drop(uid):
    removed=_mutate(lambda profiles:profiles.pop(uid,None))
    _forget_password(uid)
    release_project(uid)
    return removed
def remove(project_uid):
    _require_unlocked()
    uid=clean_uid(project_uid)
    if not uid:raise PivotError("Pick a project first.")
    removed=_drop(uid)
    if removed:_audit("pivot_removed","Project %s pivot removed: %s %s"%(_project_name(uid) or uid,TYPE_LABELS[removed["type"]],endpoint_text(removed)))
    return _public(uid,None)
def export_owner(project_uid):
    profile=_stored_all().get(clean_uid(project_uid))
    return dict(profile,password_store="") if profile else None
def export_payload(project_uid):
    profile=export_owner(project_uid)
    return {"pivot":profile} if profile else {}
def delete_owner(project_uid):
    uid=clean_uid(project_uid)
    removed=_drop(uid) if uid and uid in _stored_all() else None
    if removed:_audit("pivot_removed","Project %s was deleted, pivot removed: %s %s"%(uid,TYPE_LABELS[removed["type"]],endpoint_text(removed)))
    return bool(removed)
def restore_owner(project_uid,data):
    uid=clean_uid(project_uid)
    profile=_clean(dict(data,password_store="")) if isinstance(data,dict) else None
    if not uid or profile is None:return False
    profile["updated_at"]=_now()
    _mutate(lambda profiles:profiles.__setitem__(uid,profile))
    _audit("pivot_set","Project %s pivot restored: %s"%(uid,_summary(profile)))
    return True
def resolved_addresses(host,port):
    try:found=socket.getaddrinfo(host,port,proto=socket.IPPROTO_TCP)
    except OSError:raise PivotError("The proxy host %s could not be resolved."%host) from None
    out=[]
    for entry in found:
        address=str(entry[4][0]).split("%")[0]
        why=address_refusal(address)
        if why:raise PivotError("The proxy host %s resolves to %s, %s, and is refused."%(host,address,why))
        if address not in out:out.append(address)
    if not out:raise PivotError("The proxy host %s could not be resolved."%host)
    return out
def conf_text(profile,password,address):
    lines=[profile["chain"]+"_chain"]
    if profile["proxy_dns"]:lines+=["proxy_dns","remote_dns_subnet 224"]
    lines+=["tcp_read_time_out %d"%CONF_READ_TIMEOUT_MS,"tcp_connect_time_out %d"%CONF_CONNECT_TIMEOUT_MS,"[ProxyList]"]
    entry=[profile["type"],address,str(profile["port"])]
    if profile["username"]:entry.append(check_credential(profile["username"],"user name"))
    if profile["username"] and password and profile["type"] in LOGIN_TYPES:entry.append(check_credential(password,"password"))
    return "\n".join(lines+[" ".join(entry)])+"\n"
def conf_dir():
    path=os.path.join(common_db.data_dir(),*RUN_FOLDER)
    os.makedirs(path,mode=0o700,exist_ok=True)
    try:os.chmod(path,0o700)
    except OSError:pass
    return path
def _remove_file(path):
    try:os.unlink(path)
    except OSError:pass
def _write_private(path,text):
    fresh=path+".new"
    _remove_file(fresh)
    handle=os.open(fresh,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    try:os.write(handle,text.encode("utf-8"))
    finally:os.close(handle)
    os.replace(fresh,path)
def _process_alive(pid):
    try:
        from Cores.Services import terminal_service as _terminal
        return bool(_terminal.pid_alive(pid))
    except Exception:return True
def sweep_stale():
    removed=0
    try:names=os.listdir(conf_dir())
    except OSError:return 0
    for name in names:
        found=CONF_NAME_PATTERN.match(name)
        if not found or int(found.group(1))==os.getpid() or _process_alive(int(found.group(1))):continue
        _remove_file(os.path.join(conf_dir(),name))
        removed+=1
    return removed
def _ensure_conf(uid,profile,owner):
    address=resolved_addresses(profile["host"],profile["port"])[0]
    text=conf_text(profile,_needed_password(uid,profile),address)
    digest=hashlib.sha256(text.encode("utf-8")).hexdigest()
    path=os.path.join(conf_dir(),"pivot_%d_%s.conf"%(os.getpid(),hashlib.sha256((uid+"|"+owner).encode("utf-8")).hexdigest()[:16]))
    with _conf_lock:
        if not _swept["done"]:
            _swept["done"]=True
            sweep_stale()
        known=_conf_files.get(owner)
        if known and known["path"]!=path:_remove_file(known["path"])
        if not (known and known["path"]==path and known["digest"]==digest and os.path.isfile(path)):_write_private(path,text)
        _conf_files[owner]={"uid":uid,"path":path,"digest":digest}
    return path
def conf_files():
    with _conf_lock:return {owner:entry["path"] for owner,entry in _conf_files.items()}
def release(owner):
    with _conf_lock:entry=_conf_files.pop(str(owner or ""),None)
    if entry:_remove_file(entry["path"])
    return bool(entry)
def release_project(project_uid):
    with _conf_lock:owners=[owner for owner,entry in _conf_files.items() if entry["uid"]==project_uid]
    for owner in owners:release(owner)
    return len(owners)
def release_session(session_id):return release("session:"+str(session_id or ""))
def release_all():
    with _conf_lock:owners=list(_conf_files)
    for owner in owners:release(owner)
atexit.register(release_all)
def env_url(profile):
    plain,remote=ENV_SCHEMES[profile["type"]]
    return (remote if profile["proxy_dns"] else plain)+"://"+endpoint_text(profile)
def env_prefix(profile,family):
    url=env_url(profile)
    if family=="cmd":return "".join('set "%s=%s"&'%(name,url) for name in ENV_NAMES)
    if family=="powershell":return "".join("$env:%s='%s';"%(name,url) for name in ENV_NAMES)+" "
    return "export "+" ".join("%s=%s"%(name,url) for name in ENV_NAMES+tuple(name.lower() for name in ENV_NAMES))+"; "
def _programs(command):
    found=[]
    for segment in SEGMENT_PATTERN.split(str(command or "")):
        try:words=shlex.split(segment,posix=True)
        except ValueError:words=segment.split()
        index=0
        while index<len(words):
            word=words[index]
            name=re.split(r"[\\/]",word)[-1].lower()
            if ASSIGNMENT_PATTERN.match(word) or word.startswith("-") or re.match(r"^\d+[smhd]?$",word):index+=1;continue
            if name in WRAPPER_WORDS:
                index+=1
                if name in ("sudo","doas"):
                    while index<len(words) and words[index].startswith("-"):index+=2 if words[index] in ("-u","-g","-C","-h","-p","-U") else 1
                continue
            found.append(name[:-4] if name.endswith(".exe") else name)
            break
    return found
def env_notice(plan,command):
    if not plan.get("active") or plan.get("mode")!="env" or not plan.get("prefix"):return ""
    ignored=[name for name in dict.fromkeys(_programs(command)) if name in ENV_IGNORED_TOOLS]
    return ENV_IGNORED_NOTICE%(", ".join(ignored),plan.get("endpoint") or "") if ignored else ""
def _inactive():return {"active":False,"project_uid":"","type":"none","endpoint":"","label":"","mode":"","prefix":"","error":""}
def command_plan(project_uid,shell_id="",owner="",use="terminal"):
    uid=clean_uid(project_uid)
    profile=_stored_all().get(uid) if uid else None
    if profile is None or use not in profile["uses"]:return _inactive()
    plan={"active":True,"project_uid":uid,"type":profile["type"],"endpoint":endpoint_text(profile),"label":label_text(profile),"mode":"","prefix":"","error":""}
    family=shell_family(shell_id)
    wsl=is_wsl_shell(shell_id)
    binary=proxychains_path() if family=="posix" and not wsl else ""
    if profile["type"]=="proxychains":
        plan["mode"]="proxychains"
        if wsl:plan["prefix"]=PROXYCHAINS_BINARY+" -q -f "+shlex.quote(profile["conf_path"])+" "
        elif family!="posix" or os.name=="nt":plan["error"]="A proxychains config file needs a Linux or Kali (WSL) shell."
        elif not binary:plan["error"]="proxychains4 is not installed."
        elif not os.path.isfile(profile["conf_path"]):plan["error"]="The proxychains config file was not found: "+profile["conf_path"]
        else:plan["prefix"]=PROXYCHAINS_BINARY+" -q -f "+shlex.quote(profile["conf_path"])+" "
        return plan
    if binary:
        plan["mode"]="proxychains"
        try:plan["prefix"]=PROXYCHAINS_BINARY+" -q -f "+shlex.quote(_ensure_conf(uid,profile,owner or "project:"+uid))+" "
        except (PivotError,OSError) as error:plan["error"]=str(error)[:300]
        return plan
    plan["mode"]="env"
    if profile["username"] or profile["password_store"]:plan["error"]=LOGIN_NEEDS_PROXYCHAINS
    else:plan["prefix"]=env_prefix(profile,family)
    return plan
def apply_prefix(plan,command):
    text=str(command if command is not None else "")
    if not plan.get("active") or not plan.get("prefix") or not text.strip():return text
    if plan["mode"]=="proxychains":
        if ALREADY_PATTERN.match(text):return text
        found=SUDO_PATTERN.match(text)
        if found:return text[:found.end()]+plan["prefix"]+text[found.end():]
    elif text.startswith(plan["prefix"]):return text
    return plan["prefix"]+text
def _usable(plan):
    if plan["error"]:raise PivotError("The project pivot %s cannot be used here. %s"%(plan["endpoint"],plan["error"]))
    return plan
def wrap_command(project_uid,command,shell_id="",owner="",use="terminal"):
    text=str(command if command is not None else "")
    plan=command_plan(project_uid,shell_id,owner,use)
    if not plan["active"]:return {"command":text,"wrapped":False,"mode":"","label":"","endpoint":"","notice":""}
    wrapped=apply_prefix(_usable(plan),text)
    return {"command":wrapped,"wrapped":wrapped!=text,"mode":plan["mode"],"label":plan["label"],"endpoint":plan["endpoint"],"notice":env_notice(plan,text)}
def wrap_items(items,project_uid,shell_id="",use="chain_commands"):
    uid=clean_uid(project_uid)
    if not uid:return items
    plan=command_plan(uid,shell_id,"project:"+uid,use)
    if not plan["active"]:return items
    _usable(plan)
    for item in items:
        item["command"]=apply_prefix(plan,item["command"])
        if item.get("stored_command"):item["stored_command"]=apply_prefix(plan,item["stored_command"])
    return items
def _run_project(run):
    context=getattr(run,"scope_context",None)
    if getattr(run,"mode","run")!="run" or not isinstance(context,dict):return ""
    return clean_uid(context.get("project_uid"))
def flow_lines(run,lines,shell_id="",output=None):
    uid=_run_project(run)
    plan=command_plan(uid,shell_id,"project:"+uid,"chain_commands") if uid else _inactive()
    if not plan["active"]:return lines
    _usable(plan)
    for line in lines:line["text"]=apply_prefix(plan,line["text"])
    if isinstance(output,dict):output["resolved"]=[line["text"] for line in lines]
    return lines
def http_proxy(project_uid):
    uid=clean_uid(project_uid)
    profile=_stored_all().get(uid) if uid else None
    if profile is None or "chain_http" not in profile["uses"] or profile["type"] not in PROXY_TYPES:return None
    return {"type":profile["type"],"host":profile["host"],"port":profile["port"],"username":profile["username"],"password":_needed_password(uid,profile),"proxy_dns":profile["proxy_dns"],"endpoint":endpoint_text(profile),"label":label_text(profile)}
def flow_http_route(run,node):
    uid=_run_project(run)
    proxy=http_proxy(uid) if uid else None
    if proxy is None:return None
    try:run._event(node["id"],"info","Request goes "+proxy["label"]+" ("+TYPE_LABELS[proxy["type"]]+")","http",{"pivot":proxy["endpoint"],"pivot_type":proxy["type"]})
    except Exception:pass
    return proxy
def _session(session_id):
    from Cores.Services import terminal_service as _terminal
    sid=str(session_id or "")
    binding=_terminal.session_binding(sid)
    session=_terminal._sessions.get(sid)
    return (binding["project_uid"],str(getattr(session,"shell_id","") or "")) if binding and session is not None else ("","")
def session_plan(session_id,use="terminal"):
    uid,shell_id=_session(session_id)
    if not uid:return _inactive()
    return command_plan(uid,shell_id,"session:"+str(session_id),use if use in USES else "terminal")
def wrap_session_command(session_id,command,use="terminal"):
    uid,shell_id=_session(session_id)
    return wrap_command(uid,command,shell_id,"session:"+str(session_id),use if use in USES else "terminal")
def _conf_endpoint(path):
    try:
        with open(path,"r",encoding="utf-8",errors="replace") as handle:lines=handle.read(262144).splitlines()
    except OSError:raise PivotError("The config file could not be read: "+path) from None
    listed=False
    for line in lines:
        line=line.split("#",1)[0].strip()
        if line.lower()=="[proxylist]":listed=True
        found=CONF_ENTRY_PATTERN.match(line) if listed else None
        if found:return check_host(found.group(2)),check_port(found.group(3))
    raise PivotError("The config file has no proxy under [ProxyList].")
def _test_target(project_uid,payload):
    if isinstance(payload,dict) and _norm(payload.get("type")).lower() in TYPES and _norm(payload.get("type")).lower()!="none":profile=_fields(_norm(payload.get("type")).lower(),payload)
    else:profile=_stored_all().get(clean_uid(project_uid))
    if profile is None:raise PivotError("Set a pivot first.")
    if profile["type"]!="proxychains":return profile["host"],profile["port"]
    if os.name=="nt":raise PivotError("A proxychains config file is read inside Kali (WSL), so it cannot be tested from here.")
    return _conf_endpoint(profile["conf_path"])
def test(project_uid="",payload=None):
    _require_unlocked()
    host,port=_test_target(project_uid,payload)
    shown=shown_host(host)+":"+str(port)
    began=time.monotonic()
    try:
        address=resolved_addresses(host,port)[0]
        socket.create_connection((address,port),TEST_TIMEOUT_SECONDS).close()
        result={"ok":True,"endpoint":shown,"message":"Connected to %s. Only the proxy port was checked, nothing was sent through it."%shown}
    except PivotError as error:result={"ok":False,"endpoint":shown,"message":str(error)}
    except OSError as error:result={"ok":False,"endpoint":shown,"message":"Could not connect to %s: %s"%(shown,str(getattr(error,"strerror",None) or error)[:160])}
    result["elapsed_ms"]=int((time.monotonic()-began)*1000)
    _audit("pivot_test","Pivot test, TCP connect to %s: %s"%(shown,"connected" if result["ok"] else "failed"),result["ok"])
    return result
