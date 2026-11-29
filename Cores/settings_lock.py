import os,json,glob,threading,functools,time
# One process-wide lock for every read-modify-write of Data/settings.json. pywebview runs bridge calls on parallel threads, so two writers
# that each read the file, change their own key and write it back can drop each other's key. Re-entrant so a locked writer may call another.
SETTINGS_LOCK=threading.RLock()
_sleep=time.sleep
READ_ATTEMPTS=9
PARSE_ATTEMPTS=3
BAD_SECONDS=2.0
_MISSING=object()
_STATE=threading.Lock()
_GOOD={}
_SAVES={}
_BAD={}
class SettingsUnreadable(ValueError):pass
class SettingsDamaged(SettingsUnreadable):pass
def serialized(fn):
    @functools.wraps(fn)
    def run(*a,**k):
        with SETTINGS_LOCK:return fn(*a,**k)
    return run
def _name(p):return os.path.normcase(os.path.abspath(p))
def _is_settings(p):return os.path.basename(str(p or "")).lower()=="settings.json"
def _docs(p):
    # Data/ JSON stores live in the encrypted DB while encryption at rest is on (Cores/doc_store.py); settings.json never does.
    if _is_settings(p):return None
    try:
        from Cores import doc_store
        return doc_store if doc_store.active(p) else None
    except Exception:return None
def _refusal(p,reason,kind=SettingsUnreadable):return kind(os.path.basename(p)+" "+reason+". Nothing was changed. Close other programs that may be using the file, or restore it from a backup.")
def _bytes(p,attempts):
    for attempt in range(attempts):
        if attempt:_sleep(0.02*attempt)
        error=None
        try:
            with open(p,"rb") as handle:return handle.read()
        except FileNotFoundError:
            if attempt+1>=PARSE_ATTEMPTS or _name(p) not in _GOOD:return _MISSING
        except OSError as failure:error=failure
    if error is None:return _MISSING
    raise _refusal(p,"cannot be read ("+(error.strerror or type(error).__name__)+")")
def _parse(p,raw):
    value=json.loads(raw.decode("utf-8-sig"))
    if _is_settings(p) and not isinstance(value,dict):raise ValueError("settings must be an object")
    return value
def _load(p,attempts=READ_ATTEMPTS):
    name=_name(p)
    for attempt in range(min(PARSE_ATTEMPTS,attempts)):
        if attempt:_sleep(0.05)
        saves=_SAVES.get(name,0)
        raw=_bytes(p,attempts)
        if raw is _MISSING:
            _BAD.pop(name,None)
            return _MISSING
        try:value=_parse(p,raw)
        except (ValueError,RecursionError):continue
        with _STATE:
            if _SAVES.get(name,0)==saves:_GOOD[name]=raw
            _BAD.pop(name,None)
        return value
    raise _refusal(p,"is damaged",SettingsDamaged)
def keep_copy(p):
    with open(p,"rb") as handle:content=handle.read()
    for known in sorted(glob.glob(glob.escape(p)+".broken-*")):
        with open(known,"rb") as handle:
            if handle.read()==content:return os.path.basename(known)
    copy=p+".broken-"+time.strftime("%Y%m%d-%H%M%S")
    with open(copy,"xb") as handle:handle.write(content)
    if os.name!="nt":os.chmod(copy,0o600)
    return os.path.basename(copy)
def _current(p):
    try:return _load(p)
    except SettingsDamaged:
        if _is_settings(p):raise
        return _MISSING
def load_json(p,default=None):
    ds=_docs(p)
    if ds is None:value=_load(p)
    else:
        try:
            row=ds.get_raw(ds.rel_name(p))
            value=json.loads(row[0]) if row else _MISSING
        except ValueError:raise _refusal(p,"is damaged")
        except Exception as failure:raise _refusal(p,"cannot be read ("+type(failure).__name__+")")
    return default if value is _MISSING or value is None else value
def known_json(p,default=None):
    if _docs(p) is not None:return load_json(p,default)
    name=_name(p)
    failed=_BAD.get(name)
    fresh=failed is None or time.monotonic()-failed>=BAD_SECONDS
    try:value=_load(p,READ_ATTEMPTS if fresh else 1)
    except SettingsUnreadable:
        if fresh:_BAD[name]=time.monotonic()
        raw=_GOOD.get(name)
        if raw is None:raise
        value=_parse(p,raw)
    return default if value is _MISSING or value is None else value
def read_json(p,default=None):
    if not p:return default
    try:return known_json(p,default)
    except SettingsUnreadable:return default
def is_unreadable(p):return _name(p) in _BAD
def load_settings(p):return load_json(p,{})
def known_settings(p):return known_json(p,{})
def read_settings(p):return read_json(p,{})
def save_settings(p,value):
    if not write_json(p,value):raise ValueError("Could not save "+os.path.basename(p)+".")
def _replace(source,destination,attempts=20):
    for attempt in range(attempts):
        try:
            os.replace(source,destination);return
        except PermissionError:
            if os.name!="nt" or attempt==attempts-1:raise
            _sleep(0.01*(attempt+1))
def write_json(p,obj):
    ds=_docs(p)
    if ds is not None:return ds.write_json(p,obj)
    with SETTINGS_LOCK:
        _current(p)
        return _write(p,obj)
def _write(p,obj):
    t=f"{p}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        raw=json.dumps(obj,ensure_ascii=False,indent=2).replace("\n",os.linesep).encode("utf-8")
        _parse(p,raw)
        os.makedirs(os.path.dirname(p),exist_ok=True)
        with open(t,"wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        _replace(t,p)
        with _STATE:
            _GOOD[_name(p)]=raw
            _SAVES[_name(p)]=_SAVES.get(_name(p),0)+1
        return True
    except Exception:
        try:
            if os.path.isfile(t):os.remove(t)
        except Exception:pass
        return False
def update_json(p,mutate):
    """Read the dict at p, let mutate(d) change it in place, write it back - all under SETTINGS_LOCK. Returns the write result."""
    with SETTINGS_LOCK:
        try:d=load_json(p,{})
        except SettingsUnreadable as failure:
            ds=_docs(p)
            if ds is not None and not ds.available():return False
            if _is_settings(p) or not isinstance(failure,SettingsDamaged):raise
            d={}
        if not isinstance(d,dict):raise _refusal(p,"is damaged")
        mutate(d)
        return write_json(p,d)
