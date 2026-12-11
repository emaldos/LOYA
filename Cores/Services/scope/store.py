import contextlib,hashlib,json,threading
from datetime import datetime,timezone
from urllib.parse import urlsplit
from Cores import common_db
from Cores.Services.scope import extract as _extract
from Cores.Services.scope import windows as _windows
TABLE_SQL=(
    "CREATE TABLE IF NOT EXISTS ScopeRules(id INTEGER PRIMARY KEY AUTOINCREMENT,owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,mode TEXT NOT NULL,type TEXT NOT NULL,value TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_scope_rules_owner ON ScopeRules(owner_kind,owner_ref)",
    "CREATE TABLE IF NOT EXISTS ScopeWindows(id INTEGER PRIMARY KEY AUTOINCREMENT,owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,days TEXT NOT NULL DEFAULT '[]',start_time TEXT NOT NULL DEFAULT '',end_time TEXT NOT NULL DEFAULT '',tz TEXT NOT NULL DEFAULT 'local',valid_from TEXT NOT NULL DEFAULT '',valid_to TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS ScopeSettings(owner_kind TEXT NOT NULL,owner_ref TEXT NOT NULL,enforcement TEXT NOT NULL DEFAULT 'warn',check_typed INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL,PRIMARY KEY(owner_kind,owner_ref))",
    "CREATE TABLE IF NOT EXISTS ScopeOverrides(id INTEGER PRIMARY KEY AUTOINCREMENT,ts TEXT NOT NULL,workspace_id TEXT NOT NULL DEFAULT '',project_uid TEXT NOT NULL DEFAULT '',target_id TEXT NOT NULL DEFAULT '',path TEXT NOT NULL,hosts TEXT NOT NULL DEFAULT '[]',reasons TEXT NOT NULL DEFAULT '[]',fingerprint TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',by TEXT NOT NULL DEFAULT 'user')",
    "CREATE INDEX IF NOT EXISTS idx_scope_overrides_project ON ScopeOverrides(project_uid,ts)",
)
TABLES=("ScopeRules","ScopeWindows","ScopeSettings","ScopeOverrides")
OWNER_KINDS=("project","global")
MODES=("include","exclude")
RULE_TYPES=("ip","cidr","range","domain","url","host","email","username")
IDENTITY_TYPES=("email","username")
ENFORCEMENTS=("off","warn","block")
RULES_MAX=2000
VALUE_MAX=2048
NOTE_MAX=300
OVERRIDES_SHOWN=50
DEFAULT_SETTINGS={"enforcement":"warn","check_typed":False,"updated_at":""}
_LOCK=threading.RLock()
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
@contextlib.contextmanager
def connection():
    con=common_db.connect(common_db.db_path(),timeout=5)
    try:
        common_db.ensure_schema(con)
        for sql in TABLE_SQL:con.execute(sql)
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
def _owner(owner_kind,owner_ref):
    kind=_text(owner_kind).lower()
    if kind not in OWNER_KINDS:raise ValueError("Scope belongs to a project or to the global defaults.")
    ref=_text(owner_ref) if kind=="project" else ""
    if kind=="project" and not ref:raise ValueError("Pick a project first.")
    return kind,ref
def _domain(value):
    text=_text(value).lower().rstrip(".")
    wildcard=""
    if text.startswith("*."):wildcard,text="*.",text[2:]
    if text.startswith("."):text=text[1:]
    name=_extract.hostname_of(text)
    return wildcard+name if name else None
def _url(value):
    text=_text(value)
    if "://" not in text:text="https://"+text
    try:
        parts=urlsplit(text)
        port=parts.port
    except ValueError:return None
    host=(parts.hostname or "").lower()
    if not host or not (_extract.hostname_of(host) or _extract.ip_item(host)):return None
    scheme=parts.scheme.lower()
    return scheme+"://"+(("["+host+"]") if ":" in host else host)+(":"+str(port) if port else "")+(parts.path or "/")
def normalize_rule(raw):
    raw=raw if isinstance(raw,dict) else {}
    mode=_text(raw.get("mode")).lower() or "include"
    if mode not in MODES:raise ValueError("A rule includes or excludes.")
    kind=_text(raw.get("type")).lower() or "auto"
    value=_text(raw.get("value"))[:VALUE_MAX]
    if not value:raise ValueError("A rule needs a value.")
    note=_text(raw.get("note"))[:NOTE_MAX]
    if kind in ("auto","ip","cidr","range"):
        found=_extract.network_item(value)
        if found and not found.get("ignored"):return {"mode":mode,"type":found["kind"],"value":found["host"],"note":note}
        if kind!="auto":raise ValueError(value+" is not an IP address, a CIDR or a range.")
        kind="url" if "://" in value else ("email" if "@" in value else ("domain" if value.startswith("*.") else "host"))
    if kind=="email":
        clean=_extract.email_rule(value)
        if not clean:raise ValueError(value+" is not an email address or a *@domain pattern.")
        return {"mode":mode,"type":"email","value":clean,"note":note}
    if kind=="username":
        clean=_extract.username_of(value)
        if not clean:raise ValueError(value+" is not a username.")
        return {"mode":mode,"type":"username","value":clean,"note":note}
    if kind=="domain":
        clean=_domain(value)
        if not clean:raise ValueError(value+" is not a domain.")
        return {"mode":mode,"type":"domain","value":clean,"note":note}
    if kind=="url":
        clean=_url(value)
        if not clean:raise ValueError(value+" is not a URL.")
        return {"mode":mode,"type":"url","value":clean,"note":note}
    if kind=="host":
        found=_extract.network_item(value)
        if found and not found.get("ignored") and found["kind"]=="ip":return {"mode":mode,"type":"ip","value":found["host"],"note":note}
        clean=_extract.hostname_of(value)
        if not clean:raise ValueError(value+" is not a host name or an IP address.")
        return {"mode":mode,"type":"host","value":clean,"note":note}
    raise ValueError("Unknown rule type "+kind+".")
def _rule_view(row):return {"id":int(row[0]),"mode":row[1],"type":row[2],"value":row[3],"note":row[4] or "","created_at":row[5] or ""}
def _rules(cur,kind,ref):return [_rule_view(row) for row in cur.execute("SELECT id,mode,type,value,note,created_at FROM ScopeRules WHERE owner_kind=? AND owner_ref=? ORDER BY id",(kind,ref)).fetchall()]
def _window_view(row):
    try:days=json.loads(row[1] or "[]")
    except ValueError:days=[]
    return {"id":int(row[0]),"days":[day for day in days if day in _windows.DAYS] if isinstance(days,list) else [],"start_time":row[2] or "","end_time":row[3] or "","tz":row[4] or "local","valid_from":row[5] or "","valid_to":row[6] or "","note":row[7] or ""}
def _windows_of(cur,kind,ref):return [_window_view(row) for row in cur.execute("SELECT id,days,start_time,end_time,tz,valid_from,valid_to,note FROM ScopeWindows WHERE owner_kind=? AND owner_ref=? ORDER BY id",(kind,ref)).fetchall()]
def _settings_of(cur,kind,ref):
    row=cur.execute("SELECT enforcement,check_typed,updated_at FROM ScopeSettings WHERE owner_kind=? AND owner_ref=?",(kind,ref)).fetchone()
    if not row:return dict(DEFAULT_SETTINGS,enforcement="" if kind=="project" else "warn")
    return {"enforcement":row[0] if row[0] in ENFORCEMENTS else "warn","check_typed":bool(row[1]),"updated_at":row[2] or ""}
def rules(owner_kind,owner_ref):
    kind,ref=_owner(owner_kind,owner_ref)
    with connection() as con:return _rules(con.cursor(),kind,ref)
def windows(owner_kind,owner_ref):
    kind,ref=_owner(owner_kind,owner_ref)
    with connection() as con:return _windows_of(con.cursor(),kind,ref)
def settings(owner_kind,owner_ref):
    kind,ref=_owner(owner_kind,owner_ref)
    with connection() as con:return _settings_of(con.cursor(),kind,ref)
def global_settings():return settings("global","")
def _clean_rules(items):
    items=items if isinstance(items,list) else []
    if len(items)>RULES_MAX:raise ValueError("A scope holds up to "+str(RULES_MAX)+" rules.")
    out=[];seen=set();errors=[]
    for position,item in enumerate(items,1):
        try:clean=normalize_rule(item)
        except ValueError as error:
            errors.append("Rule "+str(position)+": "+str(error))
            continue
        key=(clean["mode"],clean["type"],clean["value"])
        if key in seen:continue
        seen.add(key);out.append(clean)
    if errors:raise ValueError(" ".join(errors[:5]))
    return out
def _clean_windows(items):
    items=items if isinstance(items,list) else []
    if len(items)>_windows.WINDOWS_MAX:raise ValueError("A scope holds up to "+str(_windows.WINDOWS_MAX)+" test windows.")
    out=[];warnings=[];errors=[]
    for position,item in enumerate(items,1):
        clean,item_errors,item_warnings=_windows.normalize(item)
        errors+=["Window "+str(position)+": "+text for text in item_errors]
        warnings+=["Window "+str(position)+": "+text for text in item_warnings]
        out.append(clean)
    if errors:raise ValueError(" ".join(errors[:5]))
    return out,warnings
def _clean_enforcement(value,kind):
    text=_text(value).lower()
    if kind=="project" and text in ("","default"):return ""
    if text not in ENFORCEMENTS:raise ValueError("Enforcement is off, warn or block.")
    return text
def _write_rules(cur,kind,ref,items,stamp):
    cur.execute("DELETE FROM ScopeRules WHERE owner_kind=? AND owner_ref=?",(kind,ref))
    cur.executemany("INSERT INTO ScopeRules(owner_kind,owner_ref,mode,type,value,note,created_at) VALUES(?,?,?,?,?,?,?)",[(kind,ref,item["mode"],item["type"],item["value"],item["note"],stamp) for item in items])
def _write_windows(cur,kind,ref,items):
    cur.execute("DELETE FROM ScopeWindows WHERE owner_kind=? AND owner_ref=?",(kind,ref))
    cur.executemany("INSERT INTO ScopeWindows(owner_kind,owner_ref,days,start_time,end_time,tz,valid_from,valid_to,note) VALUES(?,?,?,?,?,?,?,?,?)",[(kind,ref,json.dumps(item["days"]),item["start_time"],item["end_time"],item["tz"],item["valid_from"],item["valid_to"],item["note"]) for item in items])
def _write_scope_settings(cur,kind,ref,enforcement,check_typed,stamp):
    if kind=="project" and not enforcement:
        cur.execute("DELETE FROM ScopeSettings WHERE owner_kind=? AND owner_ref=?",(kind,ref))
        return
    cur.execute("INSERT INTO ScopeSettings(owner_kind,owner_ref,enforcement,check_typed,updated_at) VALUES(?,?,?,?,?) ON CONFLICT(owner_kind,owner_ref) DO UPDATE SET enforcement=excluded.enforcement,check_typed=excluded.check_typed,updated_at=excluded.updated_at",(kind,ref,enforcement,1 if check_typed else 0,stamp))
def _state(cur,kind,ref):
    return {"rules":[{key:rule[key] for key in ("mode","type","value","note")} for rule in _rules(cur,kind,ref)],"windows":[{key:window[key] for key in ("days","start_time","end_time","tz","valid_from","valid_to","note")} for window in _windows_of(cur,kind,ref)],"settings":{key:value for key,value in _settings_of(cur,kind,ref).items() if key!="updated_at"}}
def _revision(state):return hashlib.sha256(json.dumps(state,sort_keys=True).encode("utf-8")).hexdigest()[:16]
def get(owner_kind,owner_ref):
    kind,ref=_owner(owner_kind,owner_ref)
    with connection() as con:
        cur=con.cursor()
        state=_state(cur,kind,ref)
        rules_list=_rules(cur,kind,ref);windows_list=_windows_of(cur,kind,ref);current=_settings_of(cur,kind,ref)
    warnings=[]
    for position,window in enumerate(windows_list,1):
        _zone,_name,warning=_windows.zone(window.get("tz"))
        if warning:warnings.append("Window "+str(position)+": "+warning)
    return {"owner_kind":kind,"owner_ref":ref,"rules":rules_list,"windows":windows_list,"settings":current,"revision":_revision(state),"warnings":warnings}
def save(owner_kind,owner_ref,payload,revision=None):
    kind,ref=_owner(owner_kind,owner_ref)
    payload=payload if isinstance(payload,dict) else {}
    with _LOCK,connection() as con:
        cur=con.cursor()
        state=_state(cur,kind,ref)
        if revision not in (None,"") and _text(revision)!=_revision(state):raise ValueError("conflict: The scope was changed elsewhere and was reloaded.")
        stamp=now()
        if "rules" in payload:_write_rules(cur,kind,ref,_clean_rules(payload.get("rules")),stamp)
        warnings=[]
        if "windows" in payload:
            clean_windows,warnings=_clean_windows(payload.get("windows"))
            _write_windows(cur,kind,ref,clean_windows)
        if "settings" in payload and isinstance(payload.get("settings"),dict):
            patch=payload["settings"]
            current=_settings_of(cur,kind,ref)
            enforcement=_clean_enforcement(patch.get("enforcement",current["enforcement"]),kind)
            check_typed=bool(patch.get("check_typed",current["check_typed"]))
            _write_scope_settings(cur,kind,ref,enforcement,check_typed,stamp)
    out=get(kind,ref)
    out["warnings"]=list(dict.fromkeys(out["warnings"]+warnings))
    return out
def set_rules(owner_kind,owner_ref,items):return save(owner_kind,owner_ref,{"rules":items})["rules"]
def set_windows(owner_kind,owner_ref,items):return save(owner_kind,owner_ref,{"windows":items})["windows"]
def set_settings(owner_kind,owner_ref,patch):return save(owner_kind,owner_ref,{"settings":patch if isinstance(patch,dict) else {}})["settings"]
@contextlib.contextmanager
def _cursor(cur=None):
    if cur is not None:
        for sql in TABLE_SQL:cur.execute(sql)
        yield cur
        return
    with _LOCK,connection() as con:yield con.cursor()
def export_owner(project_uid,cur=None):
    ref=_text(project_uid)
    if not ref:return {"rules":[],"windows":[],"settings":{}}
    with _cursor(cur) as found:state=_state(found,"project",ref)
    if not state["settings"].get("enforcement"):state["settings"]={}
    return state
def import_owner(project_uid,data,cur=None):
    ref=_text(project_uid)
    if not ref:raise ValueError("Pick a project first.")
    data=data if isinstance(data,dict) else {}
    rules_list=[]
    for item in data.get("rules") if isinstance(data.get("rules"),list) else []:
        try:rules_list.append(normalize_rule(item))
        except ValueError:continue
    windows_list=[]
    for item in data.get("windows") if isinstance(data.get("windows"),list) else []:
        clean,errors,_warnings=_windows.normalize(item)
        if not errors:windows_list.append(clean)
    settings_data=data.get("settings") if isinstance(data.get("settings"),dict) else {}
    enforcement=_text(settings_data.get("enforcement")).lower()
    with _cursor(cur) as found:
        stamp=now()
        _write_rules(found,"project",ref,rules_list[:RULES_MAX],stamp)
        _write_windows(found,"project",ref,windows_list[:_windows.WINDOWS_MAX])
        _write_scope_settings(found,"project",ref,enforcement if enforcement in ENFORCEMENTS else "",bool(settings_data.get("check_typed")),stamp)
    return {"rules":len(rules_list),"windows":len(windows_list)}
def delete_owner(project_uid,cur=None):
    ref=_text(project_uid)
    if not ref:return {"rules":[],"windows":[],"settings":{}}
    with _cursor(cur) as found:
        data=export_owner(ref,found)
        for table in ("ScopeRules","ScopeWindows","ScopeSettings"):found.execute(f"DELETE FROM {table} WHERE owner_kind='project' AND owner_ref=?",(ref,))
    return data
def restore_owner(project_uid,data,cur=None):return import_owner(project_uid,data,cur)
def has_owner(project_uid):
    ref=_text(project_uid)
    if not ref:return False
    with connection() as con:
        cur=con.cursor()
        return any(cur.execute(f"SELECT 1 FROM {table} WHERE owner_kind='project' AND owner_ref=? LIMIT 1",(ref,)).fetchone() for table in ("ScopeRules","ScopeWindows"))
def log_override(entry):
    entry=entry if isinstance(entry,dict) else {}
    with _LOCK,connection() as con:
        cur=con.cursor()
        cur.execute("INSERT INTO ScopeOverrides(ts,workspace_id,project_uid,target_id,path,hosts,reasons,fingerprint,reason,by) VALUES(?,?,?,?,?,?,?,?,?,?)",(now(),_text(entry.get("workspace_id"))[:120],_text(entry.get("project_uid"))[:60],_text(entry.get("target_id"))[:120],_text(entry.get("path"))[:40] or "run",json.dumps(list(entry.get("hosts") or [])[:_extract.HOSTS_MAX]),json.dumps(list(entry.get("reasons") or [])[:20]),_text(entry.get("fingerprint"))[:64],_text(entry.get("reason"))[:NOTE_MAX],_text(entry.get("by"))[:20] or "user"))
        return int(cur.lastrowid)
def forget_target(workspace_id,target_id):
    workspace_id=_text(workspace_id);target_id=_text(target_id)
    if not workspace_id or not target_id:return 0
    with _LOCK,connection() as con:return con.execute("DELETE FROM ScopeOverrides WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
def overrides(project_uid="",limit=OVERRIDES_SHOWN):
    try:limit=max(1,min(int(limit),500))
    except (TypeError,ValueError):limit=OVERRIDES_SHOWN
    ref=_text(project_uid)
    with connection() as con:
        rows=con.execute("SELECT id,ts,workspace_id,project_uid,target_id,path,hosts,reasons,reason,by FROM ScopeOverrides"+(" WHERE project_uid=?" if ref else "")+" ORDER BY id DESC LIMIT ?",((ref,limit) if ref else (limit,))).fetchall()
    out=[]
    for row in rows:
        try:hosts=json.loads(row[6] or "[]")
        except ValueError:hosts=[]
        try:reasons=json.loads(row[7] or "[]")
        except ValueError:reasons=[]
        out.append({"id":int(row[0]),"ts":row[1],"workspace_id":row[2],"project_uid":row[3],"target_id":row[4],"path":row[5],"hosts":hosts,"reasons":reasons,"reason":row[8],"by":row[9]})
    return out
