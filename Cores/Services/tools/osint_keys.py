import atexit,json,os,re,secrets,shlex,subprocess,threading,time
from Cores import common_db as _common_db
from Cores import settings_lock as _settings_lock
SETTINGS_KEY="osint_tools"
KEYRING_SERVICE="LOYA NG - OSINT tool keys"
SECRET_PREFIX="osint:"
RUN_FOLDER=("run","osint_keys")
LEDGER_NAME="ledger.json"
WSL_FOLDER=".cache/loya_osint_keys"
FILE_SECONDS=300
START_SECONDS=120
SWEEP_SECONDS=60
WSL_TIMEOUT=30
VALUE_RX=re.compile(r"^[A-Za-z0-9_.:+/=@-]{8,400}$")
FILE_NAME_RX=re.compile(r"^(\d+)_([0-9a-f]{16})_[a-z0-9_]+\.(?:yaml|ini)$")
TOKEN_RX=re.compile(r"^[0-9a-f]{16}$")
FILE_TOKEN_RX=re.compile(r"(?<![0-9A-Za-z_])\d+_([0-9a-f]{16})_[a-z0-9_]+\.(?:yaml|ini)(?![0-9A-Za-z_])")
NOT_PASSED_SHELL="Your API keys were not passed: only bash or zsh tabs on Kali or WSL get them. Run the tool in a Kali tab to use them."
NOT_PASSED_LINE="Your API keys were not passed: LOYA NG could not find %s in this command line to add %s. Add the flag yourself or run the tool as listed."
PROVIDERS={
"shodan":{"label":"Shodan","fields":("key",),"host":"api.shodan.io"},
"securitytrails":{"label":"SecurityTrails","fields":("key",),"host":"api.securitytrails.com"},
"virustotal":{"label":"VirusTotal","fields":("key",),"host":"www.virustotal.com"},
"censys":{"label":"Censys","fields":("id","secret"),"host":"search.censys.io"},
"github":{"label":"GitHub","fields":("token",),"host":"api.github.com"},
"binaryedge":{"label":"BinaryEdge","fields":("key",),"host":"api.binaryedge.io"},
"chaos":{"label":"Chaos (ProjectDiscovery)","fields":("key",),"host":"dns.projectdiscovery.io"},
"urlscan":{"label":"urlscan.io","fields":("key",),"host":"urlscan.io"},
"alienvault":{"label":"AlienVault OTX","fields":("key",),"host":"otx.alienvault.com"},
"hibp":{"label":"Have I Been Pwned","fields":("key",),"host":"haveibeenpwned.com"},
"hunterio":{"label":"Hunter.io","fields":("key",),"host":"api.hunter.io"},
"emailrep":{"label":"EmailRep","fields":("key",),"host":"emailrep.io"},
"leaklookup":{"label":"Leak-Lookup","fields":("key",),"host":"leak-lookup.com"},
"intelx":{"label":"Intelligence X","fields":("key",),"host":"2.intelx.io"},
"snusbase":{"label":"Snusbase","fields":("key",),"host":"api.snusbase.com"}}
FIELD_LABELS={"key":"API key","id":"API ID","secret":"API secret","token":"Token"}
AMASS_NAMES={"shodan":"Shodan","securitytrails":"SecurityTrails","virustotal":"VirusTotal","censys":"Censys","github":"GitHub","binaryedge":"BinaryEdge","chaos":"Chaos","urlscan":"URLScan","alienvault":"AlienVault"}
H8MAIL_NAMES={"hibp":"hibp","hunterio":"hunterio","emailrep":"emailrep","leaklookup":"leak-lookup_priv","intelx":"intelx_key","snusbase":"snusbase_token"}
INFRA_PROVIDERS=("shodan","securitytrails","virustotal","censys","github","binaryedge","chaos","urlscan","alienvault")
TOOLS={
"amass":{"flags":("-config",),"flag":"-config","subcommands":("enum","intel"),"providers":INFRA_PROVIDERS},
"subfinder":{"flags":("-pc","-provider-config","--provider-config"),"flag":"-pc","subcommands":(),"providers":INFRA_PROVIDERS},
"h8mail":{"flags":("-c","--config"),"flag":"-c","subcommands":(),"providers":("hibp","hunterio","emailrep","leaklookup","intelx","snusbase")}}
_session={}
_files={}
_lock=threading.RLock()
_state={"swept":False,"wsl_root":{},"sweeper":None}
def _settings_path():return os.path.join(_common_db.data_dir(),"settings.json")
def _stored():
    data=_settings_lock.read_json(_settings_path(),{})
    section=data.get(SETTINGS_KEY) if isinstance(data,dict) else None
    keys=section.get("keys") if isinstance(section,dict) else None
    return keys if isinstance(keys,dict) else {}
def _save_meta(provider,meta):
    def mutate(data):
        section=data.get(SETTINGS_KEY) if isinstance(data.get(SETTINGS_KEY),dict) else {}
        keys=section.get("keys") if isinstance(section.get("keys"),dict) else {}
        if meta:keys[provider]=meta
        else:keys.pop(provider,None)
        section["keys"]=keys
        data[SETTINGS_KEY]=section
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("Could not save the key settings.")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,str(detail)[:600],success)
    except Exception:pass
def _ext():
    from Cores.Services import ext_agents_service as _ext_agents
    return _ext_agents
def _keyring():
    try:return _ext()._keyring()
    except Exception:return None
def _secrets():
    try:return _ext()._secrets()
    except Exception:return None
def _keyring_user(provider):
    try:return _ext()._kr_user("osint_"+provider)
    except Exception:return "osint_"+provider
def _require_unlocked():
    if _common_db.is_locked():raise ValueError("LOYA NG is locked. Unlock it to continue.")
def provider_of(provider):
    name=str(provider or "").strip().lower()
    if name not in PROVIDERS:raise ValueError("Unknown key provider: %s"%name[:40])
    return name
def _encode(provider,values):
    fields=PROVIDERS[provider]["fields"]
    clean={}
    for field in fields:
        value=str((values or {}).get(field) or "").strip() if isinstance(values,dict) else (str(values or "").strip() if len(fields)==1 else "")
        if not value:raise ValueError("Enter the %s for %s."%(FIELD_LABELS[field].lower(),PROVIDERS[provider]["label"]))
        if not VALUE_RX.match(value):raise ValueError("The %s for %s has characters a key does not use, or is too short or too long."%(FIELD_LABELS[field].lower(),PROVIDERS[provider]["label"]))
        clean[field]=value
    return clean[fields[0]] if len(fields)==1 else json.dumps(clean,sort_keys=True)
def _decode(provider,stored):
    if not stored:return None
    fields=PROVIDERS[provider]["fields"]
    if len(fields)==1:return {fields[0]:str(stored)}
    try:data=json.loads(stored)
    except (TypeError,ValueError):return None
    return {field:str(data.get(field) or "") for field in fields} if isinstance(data,dict) and all(data.get(field) for field in fields) else None
def _hint(stored):return "..."+str(stored)[-4:] if len(str(stored))>=12 else "set"
def set_key(provider,values):
    _require_unlocked()
    provider=provider_of(provider)
    stored=_encode(provider,values)
    where=""
    keyring=_keyring()
    if keyring is not None:
        try:
            keyring.set_password(KEYRING_SERVICE,_keyring_user(provider),stored)
            if keyring.get_password(KEYRING_SERVICE,_keyring_user(provider))==stored:where="keyring"
        except Exception:where=""
    if not where:
        store=_secrets()
        try:
            if store is not None and store.put(SECRET_PREFIX+provider,stored,_hint(stored)):where="encrypted"
        except Exception:where=""
    if not where:where="session"
    with _lock:_session[provider]=stored
    _save_meta(provider,{"store":where,"hint":_hint(stored)})
    _audit("osint_key","%s key saved (%s)"%(PROVIDERS[provider]["label"],where))
    return key_state(provider)
def clear_key(provider):
    _require_unlocked()
    provider=provider_of(provider)
    keyring=_keyring()
    if keyring is not None:
        try:keyring.delete_password(KEYRING_SERVICE,_keyring_user(provider))
        except Exception:pass
    store=_secrets()
    try:
        if store is not None:store.delete(SECRET_PREFIX+provider)
    except Exception:pass
    with _lock:_session.pop(provider,None)
    _save_meta(provider,None)
    _audit("osint_key","%s key removed"%PROVIDERS[provider]["label"])
    return key_state(provider)
def _stored_value(provider):
    with _lock:
        if _session.get(provider):return _session[provider]
    meta=_stored().get(provider)
    where=meta.get("store") if isinstance(meta,dict) else ""
    value=None
    try:
        if where=="keyring":
            keyring=_keyring()
            if keyring is not None:value=keyring.get_password(KEYRING_SERVICE,_keyring_user(provider))
        elif where=="encrypted":
            store=_secrets()
            if store is not None:value=store.get(SECRET_PREFIX+provider)
    except Exception:value=None
    if value:
        with _lock:_session[provider]=value
    return value or None
def values_of(provider):return _decode(provider,_stored_value(provider_of(provider)))
def key_state(provider):
    provider=provider_of(provider)
    meta=_stored().get(provider) if isinstance(_stored().get(provider),dict) else {}
    have=_decode(provider,_stored_value(provider)) is not None
    return {"provider":provider,"set":have,"masked":str(meta.get("hint") or "")[:12] if have else "","store":str(meta.get("store") or "") if have else "","stored_but_locked":bool(meta.get("store")) and not have}
def storage_options():
    return {"keyring":_keyring() is not None,"encrypted":_secrets() is not None}
def providers(tool_key=None):
    names=TOOLS[tool_key]["providers"] if tool_key in TOOLS else tuple(PROVIDERS)
    return [dict({"id":name,"label":PROVIDERS[name]["label"],"host":PROVIDERS[name]["host"],"fields":[{"id":field,"label":FIELD_LABELS[field]} for field in PROVIDERS[name]["fields"]],"tools":[tool for tool,spec in TOOLS.items() if name in spec["providers"]]},**{"state":key_state(name)}) for name in names]
def _yaml(data):return json.dumps(data,indent=1,sort_keys=True)+"\n"
def _amass_files(keys,path_of,stem):
    sources=[]
    for provider,values in keys.items():
        account={"apikey":values["id"],"secret":values["secret"]} if provider=="censys" else {"apikey":values.get("key") or values.get("token")}
        sources.append({"name":AMASS_NAMES[provider],"creds":{"account":account}})
    datasources=path_of(stem+"_datasources.yaml")
    return [(stem+"_config.yaml",_yaml({"options":{"datasources":datasources}})),(stem+"_datasources.yaml",_yaml({"datasources":sources,"global_options":{"minimum_ttl":1440}}))]
def _subfinder_files(keys,path_of,stem):
    data={}
    for provider,values in keys.items():
        data[provider]=[values["id"]+":"+values["secret"] if provider=="censys" else values.get("key") or values.get("token")]
    return [(stem+"_provider_config.yaml",_yaml(data))]
def _h8mail_files(keys,path_of,stem):
    lines=["[h8mail]"]+["%s = %s"%(H8MAIL_NAMES[provider],values["key"]) for provider,values in keys.items()]
    return [(stem+"_h8mail.ini","\n".join(lines)+"\n")]
WRITERS={"amass":_amass_files,"subfinder":_subfinder_files,"h8mail":_h8mail_files}
def tool_keys(tool_key):
    found={}
    for provider in TOOLS[tool_key]["providers"]:
        values=_decode(provider,_stored_value(provider))
        if values:found[provider]=values
    return found
def run_dir():
    path=os.path.join(_common_db.data_dir(),*RUN_FOLDER)
    os.makedirs(path,mode=0o700,exist_ok=True)
    try:os.chmod(path,0o700)
    except OSError:pass
    return path
def _remove(path):
    try:os.unlink(path)
    except OSError:pass
def _write_private(path,text):
    fresh=path+".new"
    _remove(fresh)
    handle=os.open(fresh,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    try:os.write(handle,text.encode("utf-8"))
    finally:os.close(handle)
    try:os.chmod(fresh,0o600)
    except OSError:pass
    os.replace(fresh,path)
def _ledger_path():return os.path.join(run_dir(),LEDGER_NAME)
def _read_ledger():
    try:
        with open(_ledger_path(),"r",encoding="utf-8") as handle:data=json.load(handle)
    except (OSError,ValueError):return []
    return [entry for entry in data if isinstance(entry,dict) and TOKEN_RX.match(str(entry.get("token") or ""))] if isinstance(data,list) else []
def _write_ledger(entries):_write_private(_ledger_path(),json.dumps(entries,ensure_ascii=False))
def _wsl_argv(distro,*command):return ["wsl.exe","-d",distro,"--exec",*command]
def _run_wsl(argv,stdin_text=None):
    from Cores.hidden_process import hidden_process_flags
    from Cores.Services.tools import launch as _launch
    try:result=subprocess.run(list(argv),input=(stdin_text or "").encode("utf-8"),capture_output=True,timeout=WSL_TIMEOUT,creationflags=hidden_process_flags(),env=_launch._child_env())
    except (OSError,subprocess.TimeoutExpired):return None,""
    return result.returncode,(result.stdout or b"").decode("utf-8","replace").strip()
def _wsl_root(distro):
    with _lock:
        if distro in _state["wsl_root"]:return _state["wsl_root"][distro]
    code,output=_run_wsl(_wsl_argv(distro,"sh","-c",'umask 077; d="$HOME/'+WSL_FOLDER+'"; mkdir -p "$d" && chmod 700 "$d" && printf %s "$d"'))
    if code!=0 or not output.startswith("/") or "\n" in output:raise ValueError("The key file folder could not be made inside WSL.")
    with _lock:_state["wsl_root"][distro]=output
    return output
def _write_wsl(distro,path,text):
    code,_output=_run_wsl(_wsl_argv(distro,"sh","-c",'umask 077; cat > "$1" && chmod 600 "$1"',"sh",path),text)
    if code!=0:raise ValueError("The key file could not be written inside WSL.")
def _remove_wsl(distro,paths):
    if paths:_run_wsl(_wsl_argv(distro,"rm","-f","--",*paths))
def _pid_alive(pid):
    try:
        from Cores.Services import terminal_service as _terminal
        return bool(_terminal.pid_alive(pid))
    except Exception:return True
def _drop_entry(entry):
    where=str(entry.get("where") or "")
    paths=[str(path) for path in entry.get("paths") or [] if isinstance(path,str)]
    if where.startswith("wsl:"):_remove_wsl(where[4:],paths)
    else:
        root=os.path.realpath(run_dir())
        for path in paths:
            if os.path.dirname(os.path.realpath(path))==root:_remove(path)
def _forget(tokens):
    with _lock:
        for token in tokens:
            timer=_files.pop(token,{}).get("timer")
            if timer:timer.cancel()
        entries=[entry for entry in _read_ledger() if entry["token"] not in tokens]
        _write_ledger(entries)
def release(token):
    token=str(token or "")
    if not TOKEN_RX.match(token):return False
    with _lock:entry=next((item for item in _read_ledger() if item["token"]==token),None) or _files.get(token,{}).get("entry")
    if not entry:return False
    _drop_entry(entry)
    _forget([token])
    return True
def release_all():
    with _lock:tokens=[token for token in _files]
    for token in tokens:release(token)
def _expires(entry):
    created=entry.get("created") if isinstance(entry.get("created"),(int,float)) else 0
    expires=entry.get("expires") if isinstance(entry.get("expires"),(int,float)) else created+FILE_SECONDS
    return min(expires,created+FILE_SECONDS)
def _stale(entry,now):
    pid=entry.get("pid") if isinstance(entry.get("pid"),int) else 0
    if now>_expires(entry):return True
    return pid!=os.getpid() and not _pid_alive(pid)
def cleanup_stale(now=None):
    now=time.time() if now is None else now
    with _lock:
        _state["swept"]=True
        entries=_read_ledger()
        stale=[entry for entry in entries if _stale(entry,now)]
    for entry in stale:_drop_entry(entry)
    if stale:_forget([entry["token"] for entry in stale])
    removed=0
    try:names=os.listdir(run_dir())
    except OSError:names=[]
    known={path for entry in _read_ledger() for path in entry.get("paths") or []}
    for name in names:
        found=FILE_NAME_RX.match(name)
        path=os.path.join(run_dir(),name)
        if not found or path in known:continue
        if int(found.group(1))==os.getpid() and found.group(2) in _files:continue
        _remove(path);removed+=1
    return {"released":len(stale),"orphans":removed}
def _timer(token,seconds=None):
    timer=threading.Timer(FILE_SECONDS if seconds is None else max(0,seconds),release,args=(token,))
    timer.daemon=True
    timer.start()
    return timer
def _sweep_tick():
    try:cleanup_stale()
    except Exception:pass
    with _lock:
        _state["sweeper"]=None
        busy=bool(_files) or bool(_read_ledger())
    if busy:start_sweeper()
def start_sweeper():
    with _lock:
        if _state.get("sweeper") is not None:return False
        timer=threading.Timer(SWEEP_SECONDS,_sweep_tick)
        timer.daemon=True
        _state["sweeper"]=timer
    timer.start()
    return True
def startup_sweep():
    try:result=cleanup_stale()
    except Exception:return None
    with _lock:busy=bool(_read_ledger())
    if busy:start_sweeper()
    return result
def _ledger_tokens(text):
    found=FILE_TOKEN_RX.findall(str(text or ""))
    if not found:return []
    with _lock:return [entry for entry in _read_ledger() if entry["token"] in found]
def _shorten(entry,seconds):
    token=entry["token"];expires=min(_expires(entry),time.time()+seconds)
    with _lock:
        entries=_read_ledger()
        for item in entries:
            if item["token"]==token:item["expires"]=expires
        _write_ledger(entries)
        held=_files.get(token)
        if held:
            if held.get("timer"):held["timer"].cancel()
            held["timer"]=_timer(token,expires-time.time())
def job_started(command):
    entries=_ledger_tokens(command)
    for entry in entries:_shorten(entry,START_SECONDS)
    return len(entries)
def job_ended(command):
    entries=_ledger_tokens(command)
    for entry in entries:
        if entry.get("background"):_shorten(entry,START_SECONDS)
        else:release(entry["token"])
    return len(entries)
def _location(plan,environment_state):
    shell=str(plan.get("shell_id") or "")
    if environment_state.get("platform")=="windows":return ("wsl",shell[4:]) if shell.startswith("wsl:") and len(shell)>4 else (None,"")
    return ("local","")
def _has_flag(line,flags):
    try:words=shlex.split(line,posix=True)
    except ValueError:words=line.split()
    return any(word==flag or word.startswith(flag+"=") for word in words for flag in flags)
def insert_flag(line,binary,flag,path,subcommands=()):
    quoted=shlex.quote(str(binary or ""))
    start=line.index("&& ")+3 if line.startswith("cd ") and "&& " in line else 0
    found=re.compile(r"(?:^|(?<=[\s;&|(]))(?:[^\s;&|()'\"]*/)?"+re.escape(quoted)+r"(?=\s|$)").search(line,start)
    if not found:return None
    at=found.end()
    rest=re.match(r"\s+(\S+)",line[at:])
    if rest and rest.group(1) in subcommands:at+=rest.end()
    return line[:at]+" "+flag+" "+shlex.quote(path)+line[at:]
def cleanup_suffix(line,paths):
    text=line.rstrip()
    if "#" in text or text.endswith("&") or text.endswith("\\") or text.endswith("|") or "<<" in text:return ""
    return "; rm -- "+" ".join(shlex.quote(path) for path in paths)
def _background(line):
    text=line.rstrip()
    return text.endswith("&") and not text.endswith("&&")
def inject(tool_key,view,plan):
    if tool_key not in TOOLS or not isinstance(plan,dict) or not isinstance(plan.get("line"),str):return plan
    spec=TOOLS[tool_key]
    from Cores.Services.tools import launch as _launch
    line=plan["line"]
    if _has_flag(line,spec["flags"]):return plan
    try:keys=tool_keys(tool_key)
    except Exception:keys={}
    if not keys:return plan
    if _launch.shell_family(plan.get("shell_id"))!="posix":return dict(plan,osint_keys={"skipped":NOT_PASSED_SHELL})
    where,distro=_location(plan,_launch.environment())
    if where is None:return dict(plan,osint_keys={"skipped":NOT_PASSED_SHELL})
    binary=str(view.get("binary") or "")
    if insert_flag(line,binary,spec["flag"],"/",spec["subcommands"]) is None:return dict(plan,osint_keys={"skipped":NOT_PASSED_LINE%(binary or tool_key,spec["flag"])})
    if not _state["swept"]:
        try:cleanup_stale()
        except Exception:pass
    token=secrets.token_hex(8)
    stem="%d_%s"%(os.getpid(),token)
    folder=_wsl_root(distro) if where=="wsl" else run_dir()
    path_of=(lambda name:folder+"/"+name) if where=="wsl" else (lambda name:os.path.join(folder,name))
    files=WRITERS[tool_key](keys,path_of,stem)
    paths=[path_of(name) for name,_text in files]
    changed=insert_flag(line,binary,spec["flag"],paths[0],spec["subcommands"])
    if changed is None:return dict(plan,osint_keys={"skipped":NOT_PASSED_LINE%(binary or tool_key,spec["flag"])})
    created=time.time()
    entry={"token":token,"tool":tool_key,"pid":os.getpid(),"created":created,"expires":created+FILE_SECONDS,"background":_background(changed),"where":"wsl:"+distro if where=="wsl" else "local","paths":paths}
    with _lock:
        _write_ledger(_read_ledger()+[entry])
        _files[token]={"entry":entry,"timer":None}
    try:
        for (name,text),path in zip(files,paths):
            if where=="wsl":_write_wsl(distro,path,text)
            else:_write_private(path,text)
    except Exception:
        release(token)
        raise
    with _lock:
        if token in _files:_files[token]["timer"]=_timer(token)
    start_sweeper()
    labels=[PROVIDERS[provider]["label"] for provider in keys]
    _audit("osint_keys_used","%s: %d key%s passed in a config file (%s)"%(tool_key,len(keys),"" if len(keys)==1 else "s",", ".join(labels)))
    return dict(plan,line=changed+cleanup_suffix(changed,paths),osint_keys={"token":token,"providers":labels,"flag":spec["flag"],"seconds":FILE_SECONDS})
def active_tokens():
    with _lock:return list(_files)
atexit.register(release_all)
