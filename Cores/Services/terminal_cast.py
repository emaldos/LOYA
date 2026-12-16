import os,posixpath,re,shlex,stat,threading
from datetime import datetime,timezone
from Cores import common_db
from Cores import settings_lock as _settings_file
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
SETTINGS_KEY="terminal_cast"
MODES=("off","review","apply")
MODE_DEFAULT="review"
MODE_LABELS={"off":"Off","review":"Review","apply":"Apply"}
NAME_FAMILIES=("subfinder","assetfinder","amass")
TOOLS={"nmap":{"label":"Nmap","families":("nmap",)},"masscan":{"label":"masscan","families":("masscan",)},"nuclei":{"label":"nuclei","families":("nuclei",)},"ffuf":{"label":"ffuf","families":("ffuf",)},"httpx":{"label":"httpx","families":("httpx",)},"naabu":{"label":"naabu","families":("naabu",)},"subfinder":{"label":"subfinder","families":NAME_FAMILIES},"amass":{"label":"amass","families":NAME_FAMILIES},"assetfinder":{"label":"assetfinder","families":NAME_FAMILIES},"dnsx":{"label":"dnsx","families":("dnsx","subfinder")},"dnsrecon":{"label":"dnsrecon","families":("dnsrecon",)},"asnmap":{"label":"asnmap","families":("asnmap",)}}
WRAPPERS=("sudo","doas","proxychains","proxychains4","torsocks","time","nohup","stdbuf")
SEPARATORS=("&&","||",";","|","&","|&",";;")
REDIRECTS=(">",">>")
VALUE_FLAGS=("-oX","-oG","-oN","-oJ","-oL","-o","--output","-output","-json","--json","-json-export","-je","-jsonl-export","-jle")
TOOL_VALUE_FLAGS={"dnsrecon":("-j","-x","--xml","-c","--csv")}
BASE_FLAGS=("-oA",)
BASE_EXTENSIONS=(".xml",".gnmap",".nmap")
RESULT_EXTENSIONS={".xml":0,".json":1,".jsonl":1,".ndjson":1,".gnmap":2,".grep":2,".csv":3,".nmap":4,".txt":4,".log":4,".out":4}
FILE_MAX=8*1024*1024
TEXT_MAX=8*1024*1024
PATH_MAX=1024
FILES_MAX=6
FRESH_SLACK_SECONDS=5
DONE_MAX=400
COMMAND_MAX=8000
_DISTRO_RX=re.compile(r"[A-Za-z0-9._-]{1,64}\Z")
_ASSIGN_RX=re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_MOUNT_RX=re.compile(r"/mnt/([a-z])(/.*)?\Z")
_MSYS_RX=re.compile(r"/([A-Za-z])(/.*)?\Z")
_done={}
_done_lock=threading.Lock()
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _clean_modes(stored):
    stored=stored if isinstance(stored,dict) else {}
    return {tool:(stored.get(tool) if stored.get(tool) in MODES else MODE_DEFAULT) for tool in TOOLS}
def get_settings():
    data=_settings_file.read_settings(_settings_path())
    stored=data.get(SETTINGS_KEY) if isinstance(data,dict) and isinstance(data.get(SETTINGS_KEY),dict) else {}
    modes=_clean_modes(stored.get("modes"))
    return {"modes":modes,"default":MODE_DEFAULT,"choices":[{"id":mode,"label":MODE_LABELS[mode]} for mode in MODES],"tools":[{"id":tool,"label":TOOLS[tool]["label"],"mode":modes[tool]} for tool in TOOLS]}
def set_mode(tool,mode):
    tool=str(tool or "").strip().lower();mode=str(mode or "").strip().lower()
    if tool not in TOOLS:raise ValueError("That tool has no live cast.")
    if mode not in MODES:raise ValueError("The cast mode must be Off, Review or Apply.")
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        current=data.get(SETTINGS_KEY) if isinstance(data.get(SETTINGS_KEY),dict) else {}
        modes=_clean_modes(current.get("modes"))
        modes[tool]=mode
        data[SETTINGS_KEY]={"modes":modes}
        _settings_file.save_settings(_settings_path(),data)
    _audit("terminal_cast_mode","%s set to %s"%(tool,mode))
    return get_settings()
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,str(detail)[:600],success)
    except Exception:pass
def _unquote(token):
    token=str(token)
    if len(token)>=2 and token[0]==token[-1] and token[0] in "\"'":return token[1:-1]
    return token
def _raw_tokens(command):
    lexer=shlex.shlex(str(command or "")[:COMMAND_MAX],posix=False,punctuation_chars=True)
    lexer.whitespace_split=True
    lexer.commenters=""
    try:return list(lexer)
    except ValueError:return []
def segments(command):
    out=[[]]
    for token in _raw_tokens(command):
        if token in SEPARATORS:out.append([])
        else:out[-1].append(token)
    return [part for part in out if part]
def _program(segment):
    words=list(segment)
    while words:
        name=_unquote(words[0])
        base=re.split(r"[\\/]",name)[-1].lower()
        if base in WRAPPERS:
            words.pop(0)
            while words and words[0].startswith("-"):words.pop(0)
            continue
        if _ASSIGN_RX.match(name):
            words.pop(0);continue
        return re.sub(r"\.(?:exe|py)\Z","",base),words[1:]
    return "",[]
def tool_of(command):
    found={name for name,_arguments in (_program(segment) for segment in segments(command)) if name in TOOLS}
    return found.pop() if len(found)==1 else ""
def _flag_value(arguments,index,flags):
    token=arguments[index]
    if token in flags:
        value=_unquote(arguments[index+1]) if index+1<len(arguments) else ""
        return "" if not value or value.startswith("-") or arguments[index+1] in REDIRECTS else value
    name,found,value=token.partition("=")
    return _unquote(value) if found and name in flags else ""
def output_files(command):
    names=[]
    for segment in segments(command):
        name,arguments=_program(segment)
        if name not in TOOLS:continue
        flags=VALUE_FLAGS+TOOL_VALUE_FLAGS.get(name,())
        for index,token in enumerate(arguments):
            if token in REDIRECTS:
                value=_unquote(arguments[index+1]) if index+1<len(arguments) else ""
                if value:names.append(value)
                continue
            value=_flag_value(arguments,index,flags)
            if value:names.append(value)
            base=_flag_value(arguments,index,BASE_FLAGS)
            if base:names.extend(base+extension for extension in BASE_EXTENSIONS)
    seen=[]
    for name in names:
        if name not in seen and _extension(name) in RESULT_EXTENSIONS:seen.append(name)
    seen.sort(key=lambda name:RESULT_EXTENSIONS[_extension(name)])
    return seen[:FILES_MAX]
def _extension(name):return os.path.splitext(str(name or ""))[1].lower()
def _inside(path,folder):
    try:
        real=os.path.realpath(path);root=os.path.realpath(folder)
        return os.path.normcase(os.path.commonpath([real,root]))==os.path.normcase(root) and os.path.normcase(real)!=os.path.normcase(root)
    except (OSError,ValueError):return False
def _wsl_windows_path(path,distro):
    mount=_MOUNT_RX.match(path)
    if mount:return mount.group(1).upper()+":\\"+(mount.group(2) or "/")[1:].replace("/","\\")
    return "\\\\wsl.localhost\\"+distro+path.replace("/","\\")
def _resolve_wsl(name,cwd,distro):
    if not _DISTRO_RX.match(distro) or name.startswith("~"):return None
    explicit=name.startswith("/")
    if not explicit and not str(cwd or "").startswith("/"):return None
    path=posixpath.normpath(name if explicit else posixpath.join(cwd,name))
    if not explicit and not path.startswith(posixpath.normpath(cwd).rstrip("/")+"/"):return None
    local=_wsl_windows_path(path,distro)
    if not explicit and not _inside(local,_wsl_windows_path(posixpath.normpath(cwd),distro)):return None
    return local
def _drive_path(path):
    found=_MSYS_RX.match(path)
    return found.group(1).upper()+":\\"+(found.group(2) or "/")[1:].replace("/","\\") if found else path
def resolve(name,cwd,shell_id=""):
    name=str(name or "").strip();cwd=str(cwd or "").strip();shell_id=str(shell_id or "")
    if not name or "\x00" in name or len(name)>PATH_MAX or _extension(name) not in RESULT_EXTENSIONS:return None
    if os.name=="nt" and shell_id.startswith("wsl:"):return _resolve_wsl(name,cwd,shell_id[4:])
    if name.startswith("~"):name=os.path.expanduser(name)
    if os.name=="nt":name,cwd=_drive_path(name),_drive_path(cwd)
    if os.path.isabs(name):return os.path.normpath(name)
    if not cwd or not os.path.isabs(cwd):return None
    path=os.path.normpath(os.path.join(cwd,name))
    return path if _inside(path,cwd) else None
def read_result(path,started=None):
    try:info=os.lstat(path)
    except OSError:return None
    if not stat.S_ISREG(info.st_mode) or info.st_size<=0 or info.st_size>FILE_MAX:return None
    if started is not None and info.st_mtime<started-FRESH_SLACK_SECONDS:return None
    try:
        with open(path,"rb") as handle:raw=handle.read(FILE_MAX+1)
    except OSError:return None
    if len(raw)>FILE_MAX or (b"\x00" in raw[:4096] and not raw.startswith((b"\xff\xfe",b"\xfe\xff"))):return None
    from Cores.Services import scan_import as _scan_import
    return _scan_import.decode_text(raw)
def _parse(text,tool):
    from Cores.Services import scan_import as _scan_import
    text=str(text or "")
    if not text.strip() or len(text)>TEXT_MAX:return None
    try:parsed=_scan_import.parse(text,"auto",{})
    except Exception:return None
    if not isinstance(parsed,dict) or _scan_import.FAMILIES.get(parsed.get("format")) not in TOOLS[tool]["families"]:return None
    if not (parsed.get("hosts") or parsed.get("records") or parsed.get("fields")):return None
    return parsed
def _timestamp(raw):
    try:
        stamp=datetime.fromisoformat(str(raw or "").strip().replace("Z","+00:00"))
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:return None
def collect(command,tool,screen_text,cwd,shell_id="",started=None):
    for name in output_files(command):
        path=resolve(name,cwd,shell_id)
        if not path:continue
        text=read_result(path,started)
        parsed=_parse(text,tool) if text else None
        if parsed is not None:return parsed,text,{"kind":"file","name":os.path.basename(path)[:120]}
    parsed=_parse(screen_text,tool)
    if parsed is not None:return parsed,str(screen_text),{"kind":"screen","name":""}
    return None,"",None
def _is_live(target):return str(target.get("status") or "").strip().lower()=="live"
def target_for(job,store):
    profile=job.get("profile") if isinstance(job.get("profile"),dict) else {}
    target_id=str(profile.get("target_id") or "")
    project_uid=str(job.get("project_uid") or "")
    if target_id or not project_uid:return target_id,project_uid
    try:
        from Cores.Services.projects import binding as _binding
        state=_binding.binding_state(project_uid)
    except Exception:return "",project_uid
    if state.get("state")!="ok":return "",project_uid
    linked={str(target.get("target_id") or "") for target in state.get("targets") or []}
    live=next((target for target in store.targets if isinstance(target,dict) and _is_live(target) and str(target.get("id") or "") in linked),None)
    return (str(live["id"]) if live else ""),project_uid
def scope_filter(parsed,project_uid,target_id):
    hosts=[host for host in parsed.get("hosts") or [] if isinstance(host,dict)]
    names=[str(host.get("ip") or host.get("hostname") or "") for host in hosts]
    if not any(names):return parsed,0
    try:
        from Cores.Services.scope import check as _check
        from Cores.Services.scope import gate as _gate
        checked=_gate.check_values([name for name in names if name],{"project_uid":project_uid,"target_id":target_id})
    except Exception:return parsed,0
    if checked.get("status")!="out_of_scope":return parsed,0
    out={str(item.get("host") or "").lower() for item in checked.get("items") or [] if item.get("verdict") in _check.OUT_VERDICTS}
    kept=[host for host,name in zip(hosts,names) if name.lower() not in out]
    if len(kept)==len(hosts):return parsed,0
    clean=dict(parsed);clean["hosts"]=kept
    return clean,len(hosts)-len(kept)
def _batch(parsed,label,raw_text):
    from Cores.Services import scan_import as _scan_import
    from Cores.Services.profiles import ingest as _ingest
    clean=dict(parsed)
    credentials=[item for item in clean.get("credentials") or [] if isinstance(item,dict)]
    clean["credentials"]=[{key:value for key,value in item.items() if key!="secret"} for item in credentials if item.get("held_reason")]
    options={"raw_output":raw_text} if _scan_import.is_osint(clean.get("format")) and raw_text.strip() else {}
    return _ingest.normalize_batch(_scan_import.profile_batch(clean,options,label)),len(credentials)-len(clean["credentials"])
def _plural(count,word):return "%d %s%s"%(count,word,"" if count==1 else "s")
def summary_text(counts,held=0,unchecked=False,skipped=0):
    counts=counts if isinstance(counts,dict) else {}
    parts=[]
    for key,word,verb in (("ports_new","port","added"),("ports_updated","port","updated"),("records_new","record","added"),("records_updated","record","updated"),("values_new","value","added")):
        count=int(counts.get(key) or 0)
        if count:parts.append(_plural(count,word)+" "+verb)
    text=", ".join(parts[:3]) or "nothing new"
    if held:text+=", %d held"%held
    if skipped:text+=", %d out of scope left out"%skipped
    if unchecked and parts:text+=", review"
    return text
def _skip(reason,message="",**extra):return dict({"cast":False,"reason":reason,"message":str(message or "")[:300]},**extra)
def _claim(job_key):
    with _done_lock:
        if job_key in _done:return False
        while len(_done)>=DONE_MAX:_done.pop(next(iter(_done)))
        _done[job_key]=True
        return True
def _release(job_key):
    with _done_lock:_done.pop(job_key,None)
def cast_job(job_key,screen_text="",cwd="",shell_id="",store=None):
    from Cores.Services import terminal_service as _terminal
    key=str(job_key or "").strip()[:80]
    job=_terminal.get_job(key) if key else None
    if not job:return _skip("no_job")
    if job.get("state")!="done":return _skip("not_done")
    command=str(job.get("command") or "")
    tool=tool_of(command)
    if not tool:return _skip("unknown_tool")
    mode=get_settings()["modes"][tool]
    if mode=="off":return _skip("off",tool=tool)
    from Cores.Services import targets_service as _targets
    store=store or _targets.Store()
    target_id,project_uid=target_for(job,store)
    if not target_id:return _skip("no_profile",tool=tool)
    if not _claim(key):return _skip("already",tool=tool)
    try:return _cast(key,job,command,tool,mode,store,target_id,project_uid,str(screen_text or ""),str(cwd or job.get("cwd") or ""),str(shell_id or ""))
    except Exception:
        _release(key)
        raise
def _cast(key,job,command,tool,mode,store,target_id,project_uid,screen_text,cwd,shell_id):
    from Cores.Services.osint import policy as _policy
    parsed,raw_text,source=collect(command,tool,screen_text,cwd,shell_id,_timestamp(job.get("started_at")))
    if parsed is None:
        _release(key)
        return _skip("no_results",tool=tool)
    parsed,skipped=scope_filter(parsed,project_uid,target_id)
    label=("Live cast: %s (%s)"%(TOOLS[tool]["label"],source["name"] or "screen output"))[:200]
    try:
        batch,dropped=_batch(parsed,label,raw_text)
        review=True if mode=="review" else (None if _policy.applies(batch) else False)
        result=_policy.commit(store,target_id,batch,"operator",True,review)
    except ValueError as error:
        _release(key)
        _audit("terminal_cast","job %s %s %s into profile %s refused: %s"%(key,tool,mode,target_id,error),False)
        return _skip("blocked",str(error),tool=tool,target_id=target_id)
    osint=result.get("osint") or {}
    held=int(osint.get("held") or 0);unchecked=bool(osint.get("unchecked"))
    row=store.get_target(target_id) or {}
    text=summary_text(result["counts"],held,unchecked,skipped)
    _audit("terminal_cast","job %s %s %s into profile %s from %s: %s"%(key,tool,mode,target_id,source["kind"],text))
    return {"cast":True,"tool":tool,"tool_label":TOOLS[tool]["label"],"mode":mode,"target_id":target_id,"target_name":str(row.get("name") or "")[:120],"import_id":result["import_id"],"counts":result["counts"],"text":text,"unchecked":unchecked,"held":held,"skipped_scope":skipped,"dropped_credentials":dropped,"source":source}
def undone(job_key,target_id,import_id):
    _audit("terminal_cast_undo","job %s cast %s into profile %s undone"%(str(job_key or "")[:80],str(import_id or "")[:40],str(target_id or "")[:80]))
    return {"undone":True}
