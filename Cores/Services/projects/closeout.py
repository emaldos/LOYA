import hashlib,html,inspect,json,re,threading,uuid
from datetime import date,datetime,timedelta,timezone
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
STEPS=("cleanup","schedules","report","manifest","osint","archive")
STEP_LABELS={"cleanup":"Cleanup checklist","schedules":"Pause schedules","report":"Final report","manifest":"Evidence manifest","osint":"OSINT retention","archive":"Archive and record"}
STEP_STATES=("open","done","skipped")
ITEM_STATES=("todo","removed","client_informed","not_applicable")
ITEM_STATE_LABELS={"todo":"To do","removed":"Removed","client_informed":"Client informed","not_applicable":"Not applicable"}
CATEGORIES=("account","file","shell","implant","persistence","service","task","key","note","other")
CATEGORY_LABELS={"account":"Account","file":"File","shell":"Shell","implant":"Implant","persistence":"Persistence","service":"Service","task":"Scheduled task","key":"Key or token","note":"Note","other":"Other"}
ORIGINS=("loot","command","note","manual")
ORIGIN_LABELS={"loot":"Loot","command":"Terminal history","note":"Note","manual":"Added by hand"}
EVIDENCE_KINDS=("","loot","job","command_run","note","evidence")
DESCRIPTION_MAX=400
TARGET_MAX=200
NOTE_MAX=1000
DETAIL_MAX=300
ITEMS_MAX=1000
NOTE_LINES_MAX=40
SCAN_ROWS_MAX=20000
SKIPPED_JOB_STATES=("skipped","superseded","pending")
MANIFEST_FUNCTIONS=("build_and_sign","build_signed","build_for_project","build_project_manifest","build_manifest","build")
MANIFEST_PROJECT_NAMES=("project_uid","project_id","project","uid")
MANIFEST_RESULT_KEYS=("id","uid","path","filename","count","items","evidence","files","withheld","changed","sha256","digest","fingerprint","key_store","signed","algorithm","created_at","signed_at","key_id")
MANIFEST_COUNT_KEYS=("evidence","files","withheld","changed")
MANIFEST_MISSING="The evidence manifest is available after an update."
OSINT_MISSING="OSINT is not part of this install."
ARCHIVE_CONFIRM="Confirm the archive first."
ITEM_NOT_FOUND="Cleanup item not found."
TABLES=(
    "CREATE TABLE IF NOT EXISTS ProjectCloseout(project_id INTEGER PRIMARY KEY,project_uid TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT '{}',started_at TEXT NOT NULL,updated_at TEXT NOT NULL,completed_at TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS ProjectCloseoutItems(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,origin TEXT NOT NULL DEFAULT 'manual',origin_ref TEXT NOT NULL,category TEXT NOT NULL DEFAULT 'other',description TEXT NOT NULL,target TEXT NOT NULL DEFAULT '',evidence_kind TEXT NOT NULL DEFAULT '',evidence_ref TEXT NOT NULL DEFAULT '',evidence_label TEXT NOT NULL DEFAULT '',state TEXT NOT NULL DEFAULT 'todo',note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,UNIQUE(project_id,origin,origin_ref))",
    "CREATE INDEX IF NOT EXISTS idx_project_closeout_items ON ProjectCloseoutItems(project_id,state)",
)
ITEM_COLUMNS=("id","project_id","origin","origin_ref","category","description","target","evidence_kind","evidence_ref","evidence_label","state","note","created_at","updated_at")
READ_ONLY_HEADS=frozenset(("grep","egrep","fgrep","rg","man","which","whereis","whatis","apropos","cat","less","more","head","tail","type","help","get-help","get-command","find","locate","history","searchsploit","tldr","info","select-string","findstr","ls","dir"))
PREFIX_WORDS=frozenset(("sudo","doas","proxychains","proxychains4","time","nohup","env"))
COMMAND_RULES=(
    ("account",re.compile(r"(?i)^(?:useradd|adduser)\b"),"Local account created"),
    ("account",re.compile(r"(?i)^net(?:\.exe)?\s+user\b.*\s/add\b"),"Windows account created"),
    ("account",re.compile(r"(?i)^net(?:\.exe)?\s+(?:localgroup|group)\b.*\s/add\b"),"Account added to a group"),
    ("account",re.compile(r"(?i)\bnew-(?:localuser|aduser)\b"),"Windows account created"),
    ("account",re.compile(r"(?i)\badd-(?:localgroupmember|adgroupmember)\b"),"Account added to a group"),
    ("account",re.compile(r"(?i)^dsadd\s+user\b"),"Directory account created"),
    ("task",re.compile(r"(?i)^schtasks(?:\.exe)?\b.*\s/create\b"),"Scheduled task created"),
    ("task",re.compile(r"(?i)\b(?:register-scheduledtask|new-scheduledtask)\b"),"Scheduled task created"),
    ("task",re.compile(r"(?i)^crontab\b(?!\s+(?:-u\s+\S+\s+)?-[lr]\b)"),"Cron entry changed"),
    ("task",re.compile(r"(?i)>>?\s*/etc/cron"),"Cron file written"),
    ("service",re.compile(r"(?i)^systemctl\s+(?:--\S+\s+)*enable\b"),"Service enabled"),
    ("service",re.compile(r"(?i)^sc(?:\.exe)?\s+(?:\\\\\S+\s+)?create\b"),"Windows service created"),
    ("service",re.compile(r"(?i)\bnew-service\b"),"Windows service created"),
    ("persistence",re.compile(r"(?i)^reg(?:\.exe)?\s+add\b.*\\(?:run|runonce)\b"),"Run key added"),
    ("persistence",re.compile(r"(?i)(?:>>?|\btee\b(?:\s+-a)?)\s*\S*authorized_keys\b"),"SSH key added to authorized_keys"),
    ("persistence",re.compile(r"(?i)^ssh-copy-id\b"),"SSH key copied to the host"),
    ("implant",re.compile(r"(?i)^msfvenom\b"),"Payload generated, check where it was uploaded"),
    ("file",re.compile(r"(?i)^(?:put|mput)\s+\S"),"File uploaded"),
    ("file",re.compile(r"(?i)^upload\s+\S"),"File uploaded"),
    ("file",re.compile(r"(?i)^smbclient\b.*\b(?:put|mput)\s+\S"),"File uploaded over SMB"),
    ("file",re.compile(r"(?i)^curl\b.*\s(?:-T|--upload-file)\s+\S"),"File uploaded"),
)
ACCOUNT_SECRETS=(re.compile(r"(?i)(\bnet(?:\.exe)?\s+user\s+\S+\s+)(?!/)(\S+)"),re.compile(r"(?i)(\s(?:-p|--password|-password|-accountpassword)[\s=]+)(\S+)"),re.compile(r"(?i)\b(echo|printf)\s+\S+(\s*\|\s*(?:sudo\s+)?chpasswd\b)"))
HIDDEN="[hidden]"
SCP_HEAD=re.compile(r"(?i)^(?:scp|rsync)\b")
REMOTE_PATH=re.compile(r"^(?:[\w.-]+@)?[\w.-]{2,}:(?!\\)\S*$")
SEGMENT_SPLIT=re.compile(r"\|\||&&|[|;\n]")
CLEANUP_WORD=re.compile(r"(?i)(?<![\w-])(?:#?clean[\s-]?up)(?![\w-])")
LOOT_HINTS=(
    ("shell",re.compile(r"(?i)\b(?:web\s?shell|reverse shell|bind shell|backdoor)\b")),
    ("implant",re.compile(r"(?i)\b(?:implant|beacon|agent dropped|payload dropped)\b")),
    ("persistence",re.compile(r"(?i)\bpersist\w*\b")),
    ("file",re.compile(r"(?i)\b(?:uploaded|dropped|planted|left on)\b")),
    ("account",re.compile(r"(?i)\b(?:created|(?:we|i) added|added (?:the |a |an )?(?:user|account|key|admin)|new account|test account|we made)\b")),
    ("other",CLEANUP_WORD),
)
LOOT_KIND_CATEGORY={"username":"account","password":"account","hash":"account","key":"key","token":"key","other":"other"}
BLOCK_TAGS=re.compile(r"(?i)<\s*(?:br|/p|/div|/li|/h[1-6]|/tr|/pre|/blockquote)\b[^>]*>")
ANY_TAG=re.compile(r"<[^<>]*>")
_ready=set()
_schema_lock=threading.Lock()
_LOCK=threading.RLock()
def _text(value):return _model.text(value)
def now():return datetime.now(timezone.utc).isoformat()
def _clip(value,limit):return " ".join(_text(value).split())[:limit]
def _digest(*parts):return hashlib.sha1("\x1f".join(_text(part) for part in parts).encode("utf-8")).hexdigest()[:16]
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
def connection():
    return _Connection()
class _Connection:
    def __enter__(self):
        self.inner=_store.connection()
        con=self.inner.__enter__()
        try:ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def scrub(value):
    text=_text(value)
    if not text:return ""
    try:
        from Cores.Services import terminal_service as _terminal
        return _terminal.scrub_known_secrets(_terminal.redact_secrets(text)[0])
    except Exception:return "[hidden]"
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _event(project_id,title,detail=""):
    try:_store.add_event(project_id,"closeout",title[:_model.EVENT_TITLE_MAX],detail[:_model.EVENT_DETAIL_MAX],"closeout","","system")
    except Exception:pass
def _blank_state():return {"step":STEPS[0],"steps":{step:{"status":"open","at":"","detail":""} for step in STEPS},"osint_plans":{},"osint_erased":[],"reports_final":[],"schedules_paused":0,"manifest":{},"scanned_at":""}
def _clean_state(raw):
    state=_blank_state()
    raw=raw if isinstance(raw,dict) else {}
    if raw.get("step") in STEPS:state["step"]=raw["step"]
    steps=raw.get("steps") if isinstance(raw.get("steps"),dict) else {}
    for step in STEPS:
        entry=steps.get(step) if isinstance(steps.get(step),dict) else {}
        status=entry.get("status") if entry.get("status") in STEP_STATES else "open"
        state["steps"][step]={"status":status,"at":_text(entry.get("at")),"detail":_clip(entry.get("detail"),DETAIL_MAX)}
    plans=raw.get("osint_plans") if isinstance(raw.get("osint_plans"),dict) else {}
    state["osint_plans"]={_text(key)[:64]:_text(value)[:10] for key,value in plans.items() if _model.valid_date(value) and _text(value)}
    state["osint_erased"]=[{"target_id":_text(item.get("target_id"))[:64],"name":_clip(item.get("name"),TARGET_MAX),"at":_text(item.get("at"))} for item in raw.get("osint_erased") or [] if isinstance(item,dict)][:200]
    state["reports_final"]=[{"uid":_text(item.get("uid"))[:80],"title":_clip(item.get("title"),300),"at":_text(item.get("at"))} for item in raw.get("reports_final") or [] if isinstance(item,dict)][:200]
    try:state["schedules_paused"]=max(0,int(raw.get("schedules_paused") or 0))
    except (TypeError,ValueError):state["schedules_paused"]=0
    manifest=raw.get("manifest") if isinstance(raw.get("manifest"),dict) else {}
    state["manifest"]={key:manifest[key] for key in MANIFEST_RESULT_KEYS+("built_at",) if isinstance(manifest.get(key),(str,int,float,bool))}
    state["scanned_at"]=_text(raw.get("scanned_at"))
    return state
def _load(cur,project):
    row=cur.execute("SELECT project_uid,state,started_at,updated_at,completed_at FROM ProjectCloseout WHERE project_id=?",(project["id"],)).fetchone()
    if not row or _text(row[0])!=project["uid"]:return None
    return {"state":_clean_state(_store._loads(row[1],{})),"started_at":_text(row[2]),"updated_at":_text(row[3]),"completed_at":_text(row[4])}
def _save(cur,project,state,completed_at=None):
    stamp=now()
    cur.execute("UPDATE ProjectCloseout SET state=?,updated_at=?"+(",completed_at=?" if completed_at is not None else "")+" WHERE project_id=?",[json.dumps(state,ensure_ascii=False),stamp]+([completed_at] if completed_at is not None else [])+[project["id"]])
def _begin(cur,project):
    found=_load(cur,project)
    if found:return found,False
    stamp=now()
    cur.execute("DELETE FROM ProjectCloseout WHERE project_id=?",(project["id"],))
    cur.execute("DELETE FROM ProjectCloseoutItems WHERE project_id=?",(project["id"],))
    cur.execute("INSERT INTO ProjectCloseout(project_id,project_uid,state,started_at,updated_at) VALUES(?,?,?,?,?)",(project["id"],project["uid"],json.dumps(_blank_state()),stamp,stamp))
    return {"state":_blank_state(),"started_at":stamp,"updated_at":stamp,"completed_at":""},True
def _mark(state,step,status,detail=""):state["steps"][step]={"status":status,"at":now() if status!="open" else "","detail":_clip(detail,DETAIL_MAX)}
def _item(row):
    item=dict(zip(ITEM_COLUMNS,row))
    item["id"]=int(item["id"]);item["project_id"]=int(item["project_id"])
    item["category_label"]=CATEGORY_LABELS.get(item["category"],"Other")
    item["origin_label"]=ORIGIN_LABELS.get(item["origin"],"")
    item["state_label"]=ITEM_STATE_LABELS.get(item["state"],item["state"])
    return item
def _items(cur,project_id):
    return [_item(row) for row in cur.execute("SELECT "+",".join(ITEM_COLUMNS)+" FROM ProjectCloseoutItems WHERE project_id=? ORDER BY CASE state WHEN 'todo' THEN 0 ELSE 1 END,target COLLATE NOCASE,id",(int(project_id),)).fetchall()]
def _counts(items):
    counts={state:0 for state in ITEM_STATES}
    for item in items:counts[item["state"] if item["state"] in counts else "todo"]+=1
    counts["total"]=len(items)
    return counts
def _target_names(project):
    names={}
    try:
        for row in _store.workspace_targets(project["workspace_id"]):names[_text(row.get("id"))]=_text(row.get("name"))
    except Exception:pass
    return names
def _project_targets(cur,project):
    names=_target_names(project)
    return [(link["ref"],names.get(link["ref"]) or link["label"] or link["ref"]) for link in _store._link_rows(cur,project["id"],"target")]
def command_segments(command):
    out=[]
    for raw in SEGMENT_SPLIT.split(str(command or "")):
        words=raw.strip().split()
        while words and (words[0].lower() in PREFIX_WORDS or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S*$",words[0])):words=words[1:]
        if words:out.append(" ".join(words))
    return out
def _uploads_to_remote(segment):
    if not SCP_HEAD.match(segment):return False
    words=[word for word in segment.split()[1:] if not word.startswith("-")]
    return len(words)>=2 and bool(REMOTE_PATH.match(words[-1])) and not re.match(r"^[A-Za-z]:[\\/]",words[-1])
def classify_command(command):
    for segment in command_segments(command):
        head=segment.split()[0].lower().rsplit("/",1)[-1]
        if head in READ_ONLY_HEADS:continue
        if _uploads_to_remote(segment):return {"category":"file","reason":"File copied to a remote host"}
        for category,pattern,reason in COMMAND_RULES:
            if pattern.search(segment):return {"category":category,"reason":reason}
    return None
def note_lines(content):
    text=html.unescape(ANY_TAG.sub("",BLOCK_TAGS.sub("\n",str(content or ""))))
    return [" ".join(line.split()) for line in text.replace("\r","\n").split("\n") if line.strip()]
def cleanup_lines(content):return [line for line in note_lines(content) if CLEANUP_WORD.search(line)][:NOTE_LINES_MAX]
def _has_cleanup_tag(tags):return any(CLEANUP_WORD.fullmatch(part.strip()) for part in re.split(r"[,;\n]",str(tags or "")) if part.strip())
def loot_category(kind,source,note):
    text=_text(source)+" "+_text(note)
    for category,pattern in LOOT_HINTS:
        if not pattern.search(text):continue
        if category in ("account","other"):return LOOT_KIND_CATEGORY.get(_text(kind),category)
        return category
    return ""
def mask_account_secrets(command):
    text=str(command or "")
    for pattern in ACCOUNT_SECRETS[:2]:text=pattern.sub(lambda found:found.group(1)+HIDDEN,text)
    return ACCOUNT_SECRETS[2].sub(lambda found:found.group(1)+" "+HIDDEN+found.group(2),text)
def _loot_candidates(cur,project,targets):
    if not targets:return []
    names=dict(targets)
    marks=",".join("?"*len(names))
    out=[]
    try:rows=cur.execute(f"SELECT id,target_id,kind,username,source,note FROM TargetLoot WHERE profile_id=? AND target_id IN ({marks}) ORDER BY id LIMIT {SCAN_ROWS_MAX}",[project["workspace_id"]]+list(names)).fetchall()
    except Exception:return []
    for loot_id,target_id,kind,username,source,note in rows:
        category=loot_category(_text(kind),source,note)
        if not category:continue
        label=_clip(username,120) or {"key":"key","token":"token","hash":"hash","password":"password"}.get(_text(kind),"entry")
        detail=_clip(scrub(note) or scrub(source),DETAIL_MAX)
        out.append({"origin":"loot","origin_ref":"loot:%d"%int(loot_id),"category":category,"description":_clip(f"{CATEGORY_LABELS[category]} from Loot: {label}"+(f" ({detail})" if detail else ""),DESCRIPTION_MAX),"target":names.get(_text(target_id),""),"evidence_kind":"loot","evidence_ref":str(int(loot_id)),"evidence_label":"Loot entry %d"%int(loot_id)})
    return out
def _command_candidates(cur,project):
    seen={};out=[]
    sources=(("SELECT job_key,command,profile,state,started_at FROM TerminalJobs WHERE project_uid=? ORDER BY started_at,id LIMIT %d"%SCAN_ROWS_MAX,"job"),("SELECT id,text,profile,'',ran_at FROM CommandRuns WHERE project_uid=? ORDER BY ran_at,id LIMIT %d"%SCAN_ROWS_MAX,"command_run"))
    for sql,kind in sources:
        try:rows=cur.execute(sql,(project["uid"],)).fetchall()
        except Exception:continue
        for ref,command,target,state,started in rows:
            if _text(state) in SKIPPED_JOB_STATES:continue
            found=classify_command(command)
            if not found:continue
            shown=_clip(scrub(mask_account_secrets(command) if found["category"]=="account" else command),DESCRIPTION_MAX-80)
            key=_digest(shown.lower(),_text(target).lower())
            if key in seen:continue
            seen[key]=True
            out.append({"origin":"command","origin_ref":"command:"+key,"category":found["category"],"description":_clip(found["reason"]+": "+shown,DESCRIPTION_MAX),"target":_clip(target,TARGET_MAX),"evidence_kind":kind,"evidence_ref":_text(ref)[:_model.REF_MAX],"evidence_label":("Terminal job" if kind=="job" else "Command run")+(" of "+_text(started)[:10] if _text(started) else "")})
    return out
def _project_notes(cur,project,targets):
    ids=[]
    for link in _store._link_rows(cur,project["id"],"note"):
        if link["ref"].isdigit():ids.append(int(link["ref"]))
    if targets:
        marks=",".join("?"*len(targets))
        try:ids+=[int(row[0]) for row in cur.execute(f"SELECT DISTINCT note_id FROM NoteTargets WHERE profile_id=? AND target_id IN ({marks})",[project["workspace_id"]]+[target_id for target_id,_name in targets]).fetchall()]
        except Exception:pass
    return list(dict.fromkeys(ids))
def _tagged_notes(cur):
    try:return {int(row[0]) for row in cur.execute("SELECT l.ref FROM TagLinks l JOIN Tags t ON t.id=l.tag_id WHERE l.kind IN ('note','notes') AND lower(t.key) IN ('cleanup','clean-up','clean_up','clean up')").fetchall() if str(row[0]).isdigit()}
    except Exception:return set()
def _note_candidates(cur,project,targets):
    out=[];tagged=_tagged_notes(cur)
    for note_id in _project_notes(cur,project,targets):
        try:row=cur.execute("SELECT note_name,tags,content FROM Notes WHERE id=?",(note_id,)).fetchone()
        except Exception:row=None
        if not row:continue
        name=_clip(row[0],120) or "Note"
        lines=cleanup_lines(row[2])
        if not lines and (note_id in tagged or _has_cleanup_tag(row[1])):out.append({"origin":"note","origin_ref":"note:%d:tag"%note_id,"category":"note","description":_clip(f"Note tagged cleanup: {name}",DESCRIPTION_MAX),"target":"","evidence_kind":"note","evidence_ref":str(note_id),"evidence_label":name})
        for line in lines:
            shown=_clip(scrub(line),DESCRIPTION_MAX)
            out.append({"origin":"note","origin_ref":"note:%d:%s"%(note_id,_digest(shown.lower())),"category":"note","description":shown,"target":"","evidence_kind":"note","evidence_ref":str(note_id),"evidence_label":name})
    return out
def candidates(cur,project):
    targets=_project_targets(cur,project)
    return _loot_candidates(cur,project,targets)+_command_candidates(cur,project)+_note_candidates(cur,project,targets)
def _collect(cur,project,state):
    stamp=now();added=0
    room=ITEMS_MAX-int(cur.execute("SELECT COUNT(*) FROM ProjectCloseoutItems WHERE project_id=?",(project["id"],)).fetchone()[0])
    for found in candidates(cur,project):
        if room<=0:break
        cur.execute("INSERT OR IGNORE INTO ProjectCloseoutItems(project_id,origin,origin_ref,category,description,target,evidence_kind,evidence_ref,evidence_label,state,note,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,'todo','',?,?)",(project["id"],found["origin"],found["origin_ref"],found["category"],found["description"],found["target"],found["evidence_kind"],found["evidence_ref"],_clip(found["evidence_label"],DETAIL_MAX),stamp,stamp))
        if cur.rowcount:added+=1;room-=1
    state["scanned_at"]=stamp
    return added
def _reports(cur,project):
    out=[]
    for link in _store._link_rows(cur,project["id"],"report"):
        row=cur.execute("SELECT id,uid,title,status,archived_at FROM Reports WHERE uid=?",(link["ref"],)).fetchone()
        if not row or _text(row[4]):continue
        out.append({"id":int(row[0]),"uid":_text(row[1]),"title":_text(row[2]) or "Untitled report","status":_text(row[3]) or "draft","default":_text(row[1])==project["default_report_uid"]})
    if out and not any(report["default"] for report in out if report["status"]!="final"):
        for report in out:
            if report["status"]!="final":report["default"]=True;break
    return out
def _schedules(cur,uid):
    try:
        if not cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='RunSchedules'").fetchone():return {"available":False,"enabled":0,"total":0}
        enabled,total=cur.execute("SELECT COALESCE(SUM(CASE WHEN enabled=1 THEN 1 ELSE 0 END),0),COUNT(*) FROM RunSchedules WHERE project_uid=?",(uid,)).fetchone()
        return {"available":True,"enabled":int(enabled or 0),"total":int(total or 0)}
    except Exception:return {"available":False,"enabled":0,"total":0}
def _manifest_module():
    try:
        from Cores.Services import evidence_manifest as _manifest
        return _manifest
    except Exception:return None
def _manifest_function(module):
    for name in MANIFEST_FUNCTIONS:
        found=getattr(module,name,None)
        if callable(found):return found
    return None
def manifest_available():
    module=_manifest_module()
    return bool(module and _manifest_function(module))
def _manifest_call(function,project):
    try:parameters=list(inspect.signature(function).parameters.values())
    except (TypeError,ValueError):parameters=[]
    values={"project_uid":project["uid"],"uid":project["uid"],"project_id":project["id"],"project":project}
    for parameter in parameters:
        if parameter.name in MANIFEST_PROJECT_NAMES:return function(**{parameter.name:values[parameter.name]})
    return function(project["uid"])
def _manifest_summary(result):
    if not isinstance(result,dict):return {"path":result} if isinstance(result,str) and len(result)<600 else {}
    out={key:result[key] for key in MANIFEST_RESULT_KEYS if isinstance(result.get(key),(str,int,float,bool))}
    for key in ("items","files"):
        if isinstance(result.get(key),(list,tuple)):out[key]=len(result[key])
    counts=result.get("counts") if isinstance(result.get("counts"),dict) else {}
    for key in MANIFEST_COUNT_KEYS:
        if isinstance(counts.get(key),int) and not isinstance(counts.get(key),bool):out[key]=counts[key]
    if "signed" not in out and _text(result.get("signature")):out["signed"]=True
    return {key:(value[:300] if isinstance(value,str) else value) for key,value in out.items()}
def _osint_modules():
    try:
        from Cores.Services.osint import erase as _erase
        from Cores.Services.osint import policy as _policy
        return _erase,_policy
    except Exception:return None,None
def _retention_fallback(end_date):
    if not end_date:return ""
    try:
        from Cores.Services.osint import model as _osint_model
        return (date.fromisoformat(end_date)+timedelta(days=int(_osint_model.settings()["retention_days_after_project"]))).isoformat()
    except Exception:return ""
def _osint(project,targets,state):
    erase,policy=_osint_modules()
    if erase is None or not callable(getattr(erase,"erase",None)):return {"available":False,"profiles":[],"message":OSINT_MISSING,"can_schedule":False}
    erased={item["target_id"]:item["at"] for item in state["osint_erased"]}
    profiles=[]
    for target_id,name in targets:
        try:found=policy.authorization(project["workspace_id"],target_id)
        except Exception:found=None
        if not isinstance(found,dict) or _text(found.get("project_uid"))!=project["uid"]:
            if target_id not in erased:continue
            found={}
        profiles.append({"target_id":target_id,"name":name,"reference":_clip(found.get("reference"),120),"retention_date":_text(found.get("retention_date")) or _retention_fallback(project["end_date"]),"planned_date":state["osint_plans"].get(target_id,""),"erased_at":erased.get(target_id,"")})
    return {"available":True,"profiles":profiles,"message":"" if profiles else "No profile of this project holds OSINT data collected under its authorization.","can_schedule":callable(getattr(erase,"schedule",None))}
def _view(cur,project,found):
    state=found["state"]
    items=_items(cur,project["id"])
    targets=_project_targets(cur,project)
    steps=[{"id":step,"label":STEP_LABELS[step],**state["steps"][step]} for step in STEPS]
    return {"project":{"id":project["id"],"uid":project["uid"],"name":project["name"],"client":project["client"] or "","code":project["code"] or "","status":project["status"],"start_date":project["start_date"] or "","end_date":project["end_date"] or "","archived":bool(_text(project["archived_at"]))},"started":True,"started_at":found["started_at"],"updated_at":found["updated_at"],"completed_at":found["completed_at"],"step":state["step"],"steps":steps,"items":items,"counts":_counts(items),"scanned_at":state["scanned_at"],"targets":[name for _target_id,name in targets],"schedules":dict(_schedules(cur,project["uid"]),paused=state["schedules_paused"]),"reports":_reports(cur,project),"reports_final":state["reports_final"],"manifest":{"available":manifest_available(),"message":"" if manifest_available() else MANIFEST_MISSING,"result":state["manifest"]},"osint":_osint(project,targets,state),"item_states":[{"id":key,"label":ITEM_STATE_LABELS[key]} for key in ITEM_STATES],"categories":[{"id":key,"label":CATEGORY_LABELS[key]} for key in CATEGORIES]}
def _change(project_id,work,create=False):
    with _LOCK,connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        if create:found,created=_begin(cur,project)
        else:
            found,created=_load(cur,project),False
            if not found:raise ValueError("Start the close-out first.")
        result=work(cur,project,found["state"],created)
        completed=None
        if all(found["state"]["steps"][step]["status"]!="open" for step in STEPS):
            if not found["completed_at"]:completed=now()
        elif found["completed_at"]:completed=""
        _save(cur,project,found["state"],completed)
        con.commit()
        fresh=_load(cur,project)
        view=_view(cur,project,fresh)
    return project,view,result,(completed if completed else "")
def _require_started(project_id):
    with connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        if not _load(cur,project):raise ValueError("Start the close-out first.")
    return project
def _finish(project,completed):
    if completed:
        _audit("closeout_completed",f"project {project['uid']} close-out completed")
        _event(project["id"],"Close-out completed")
def open_wizard(project_id):
    def work(cur,project,state,created):
        added=_collect(cur,project,state)
        return {"created":created,"added":added}
    project,view,result,completed=_change(project_id,work,True)
    if result["created"]:
        _audit("closeout_started",f"project {project['uid']} close-out started, {result['added']} cleanup candidate(s)")
        _event(project["id"],"Close-out started",f"{result['added']} cleanup candidate(s) collected")
    _finish(project,completed)
    view["added"]=result["added"]
    return view
def rescan(project_id):
    project,view,added,completed=_change(project_id,lambda cur,project,state,created:_collect(cur,project,state))
    _audit("closeout_rescan",f"project {project['uid']} rescanned, {added} new candidate(s)")
    view["added"]=added
    return view
def status(project_id):
    with connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        found=_load(cur,project)
        if not found:return {"project":{"id":project["id"],"uid":project["uid"],"name":project["name"]},"started":False,"steps":[{"id":step,"label":STEP_LABELS[step],"status":"open","at":"","detail":""} for step in STEPS],"items":[],"counts":_counts([])}
        return _view(cur,project,found)
def set_step(project_id,step):
    step=_text(step).lower()
    if step not in STEPS:raise ValueError("Unknown close-out step.")
    def work(cur,project,state,created):state["step"]=step
    return _change(project_id,work)[1]
def _clean_item(payload,current=None):
    payload=payload if isinstance(payload,dict) else {}
    out=dict(current or {"category":"other","description":"","target":"","state":"todo","note":""})
    if "description" in payload:out["description"]=_clip(payload.get("description"),DESCRIPTION_MAX+1)
    if "target" in payload:out["target"]=_clip(payload.get("target"),TARGET_MAX)
    if "category" in payload:out["category"]=_text(payload.get("category")).lower() or "other"
    if "state" in payload:out["state"]=_text(payload.get("state")).lower()
    if "note" in payload:out["note"]=_model.multiline(payload.get("note"))
    if not out["description"]:raise ValueError("Describe what was left on the client's system.")
    if len(out["description"])>DESCRIPTION_MAX:raise ValueError(f"Keep the description to {DESCRIPTION_MAX} characters.")
    if out["category"] not in CATEGORIES:raise ValueError("Unknown cleanup category.")
    if out["state"] not in ITEM_STATES:raise ValueError("Unknown cleanup state.")
    if len(out["note"])>NOTE_MAX:raise ValueError(f"Keep the note to {NOTE_MAX} characters.")
    return out
def _item_id(value):return _store._int_id(value,ITEM_NOT_FOUND)
def _reopen_cleanup(state):
    if state["steps"]["cleanup"]["status"]=="done":_mark(state,"cleanup","open")
def item_add(project_id,payload):
    clean=_clean_item(payload)
    def work(cur,project,state,created):
        if int(cur.execute("SELECT COUNT(*) FROM ProjectCloseoutItems WHERE project_id=?",(project["id"],)).fetchone()[0])>=ITEMS_MAX:raise ValueError(f"A close-out can hold up to {ITEMS_MAX} cleanup items.")
        stamp=now()
        cur.execute("INSERT INTO ProjectCloseoutItems(project_id,origin,origin_ref,category,description,target,state,note,created_at,updated_at) VALUES(?,'manual',?,?,?,?,?,?,?,?)",(project["id"],"manual:"+uuid.uuid4().hex[:16],clean["category"],clean["description"],clean["target"],clean["state"],clean["note"],stamp,stamp))
        if clean["state"]=="todo":_reopen_cleanup(state)
        return int(cur.lastrowid)
    project,view,item_id,completed=_change(project_id,work)
    _audit("closeout_item_added",f"project {project['uid']} cleanup item {item_id} added by hand, state {clean['state']}")
    view["item_id"]=item_id
    return view
def _item_project(item_id):
    with connection() as con:
        row=con.execute("SELECT project_id FROM ProjectCloseoutItems WHERE id=?",(_item_id(item_id),)).fetchone()
    if not row:raise ValueError(ITEM_NOT_FOUND)
    return int(row[0])
def item_update(item_id,patch):
    item_id=_item_id(item_id)
    patch=patch if isinstance(patch,dict) else {}
    changed={}
    def work(cur,project,state,created):
        row=cur.execute("SELECT "+",".join(ITEM_COLUMNS)+" FROM ProjectCloseoutItems WHERE id=? AND project_id=?",(item_id,project["id"])).fetchone()
        if not row:raise ValueError(ITEM_NOT_FOUND)
        current=dict(zip(ITEM_COLUMNS,row))
        allowed=("state","note") if current["origin"]!="manual" else ("state","note","description","target","category")
        clean=_clean_item({key:patch[key] for key in allowed if key in patch},{key:current[key] for key in ("category","description","target","state","note")})
        cur.execute("UPDATE ProjectCloseoutItems SET category=?,description=?,target=?,state=?,note=?,updated_at=? WHERE id=?",(clean["category"],clean["description"],clean["target"],clean["state"],clean["note"],now(),item_id))
        changed.update({"from":current["state"],"to":clean["state"]})
        if clean["state"]=="todo" and current["state"]!="todo":_reopen_cleanup(state)
    project,view,_result,completed=_change(_item_project(item_id),work)
    if changed["from"]!=changed["to"]:_audit("closeout_item_state",f"project {project['uid']} cleanup item {item_id} {changed['from']} to {changed['to']}")
    _finish(project,completed)
    return view
def item_delete(item_id):
    item_id=_item_id(item_id)
    def work(cur,project,state,created):
        row=cur.execute("SELECT origin FROM ProjectCloseoutItems WHERE id=? AND project_id=?",(item_id,project["id"])).fetchone()
        if not row:raise ValueError(ITEM_NOT_FOUND)
        if row[0]!="manual":raise ValueError("A collected item stays in the list. Mark it as not applicable instead.")
        cur.execute("DELETE FROM ProjectCloseoutItems WHERE id=?",(item_id,))
    project,view,_result,completed=_change(_item_project(item_id),work)
    _audit("closeout_item_deleted",f"project {project['uid']} cleanup item {item_id} deleted")
    return view
def step_set(project_id,step,status,acknowledge=False):
    step=_text(step).lower();status=_text(status).lower()
    if step not in STEPS:raise ValueError("Unknown close-out step.")
    if status not in STEP_STATES:raise ValueError("Unknown step state.")
    def work(cur,project,state,created):
        detail=""
        if step=="cleanup" and status!="open":
            counts=_counts(_items(cur,project["id"]))
            if counts["todo"] and not acknowledge:raise ValueError(f"{counts['todo']} cleanup item(s) are still to do. Finish them or confirm that you leave them open.")
            detail=f"{counts['removed']} removed, {counts['client_informed']} client informed, {counts['not_applicable']} not applicable, {counts['todo']} left open"
        if step=="archive" and status=="done" and not _text(project["archived_at"]):raise ValueError("Archive the project to finish this step.")
        _mark(state,step,status,detail)
        return detail
    project,view,detail,completed=_change(project_id,work)
    _audit("closeout_step",f"project {project['uid']} step {step} {status}"+(f" ({detail})" if detail else ""))
    _event(project["id"],f"Close-out: {STEP_LABELS[step]} {'reopened' if status=='open' else status}",detail)
    _finish(project,completed)
    return view
def pause_schedules(project_id):
    _require_started(project_id)
    project=_store.get(project_id)
    from Cores.Services import run_schedules as _run_schedules
    result=_run_schedules.pause_project(project["uid"])
    paused=int(result.get("paused") or 0) if isinstance(result,dict) else int(result or 0)
    def work(cur,row,state,created):
        state["schedules_paused"]+=paused
        _mark(state,"schedules","done",f"{state['schedules_paused']} schedule(s) paused")
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_schedules",f"project {project['uid']} {paused} schedule(s) paused")
    _event(project["id"],"Close-out: schedules paused",f"{paused} schedule(s) paused")
    _finish(project,completed)
    view["paused_now"]=paused
    return view
def finalize_reports(project_id,report_uids):
    from Cores.Services.projects import overview as _overview
    _require_started(project_id)
    wanted=[_text(uid) for uid in (report_uids if isinstance(report_uids,list) else []) if _text(uid)]
    outcome=_overview.finalize_apply(project_id,{"reports":wanted}) if wanted else {"finalized":[],"failed":[]}
    def work(cur,project,state,created):
        known={item["uid"] for item in state["reports_final"]}
        reports=_reports(cur,project)
        titles={report["uid"]:report["title"] for report in reports}
        for uid in outcome["finalized"]:
            if uid not in known:state["reports_final"].append({"uid":uid,"title":titles.get(uid,""),"at":now()})
        final=[report for report in reports if report["status"]=="final"]
        if final and not outcome["failed"]:_mark(state,"report","done",f"{len(final)} report(s) final")
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_reports",f"project {project['uid']} {len(outcome['finalized'])} report(s) marked final, {len(outcome['failed'])} failed",not outcome["failed"])
    if outcome["finalized"]:_event(project["id"],"Close-out: report marked final",f"{len(outcome['finalized'])} report(s)")
    _finish(project,completed)
    view["finalized"]=outcome["finalized"];view["failed"]=outcome["failed"]
    return view
def manifest_build(project_id):
    _require_started(project_id)
    project=_store.get(project_id)
    module=_manifest_module()
    function=_manifest_function(module) if module else None
    if function is None:raise ValueError(MANIFEST_MISSING)
    try:summary=_manifest_summary(_manifest_call(function,project))
    except ValueError:raise
    except Exception as error:
        _audit("closeout_manifest",f"project {project['uid']} evidence manifest failed ({type(error).__name__})",False)
        raise ValueError("The evidence manifest could not be built.") from None
    summary["built_at"]=now()
    def work(cur,row,state,created):
        state["manifest"]=summary
        _mark(state,"manifest","done","Manifest built"+(" and signed" if summary.get("signed") else ""))
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_manifest",f"project {project['uid']} evidence manifest built")
    _event(project["id"],"Close-out: evidence manifest built")
    _finish(project,completed)
    return view
def osint_plan(project_id,target_id,erase_on):
    target_id=_text(target_id)[:64];erase_on=_text(erase_on)
    _require_started(project_id)
    if erase_on and not (_model.DATE_PATTERN.match(erase_on) and _model.valid_date(erase_on)):raise ValueError("Use a date like 2026-12-01.")
    erase,_policy=_osint_modules()
    if erase is None:raise ValueError(OSINT_MISSING)
    def work(cur,project,state,created):
        if target_id not in {key for key,_name in _project_targets(cur,project)}:raise ValueError("That profile is not in this project.")
        if erase_on:state["osint_plans"][target_id]=erase_on
        else:state["osint_plans"].pop(target_id,None)
        schedule=getattr(erase,"schedule",None)
        if callable(schedule):
            try:schedule(project["workspace_id"],target_id,erase_on)
            except Exception:pass
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_osint_plan",f"project {project['uid']} OSINT erase date {'set to '+erase_on if erase_on else 'cleared'} for profile {target_id}")
    return view
def osint_erase(project_id,target_id,confirm_name):
    target_id=_text(target_id)[:64]
    _require_started(project_id)
    project=_store.get(project_id)
    erase,_policy=_osint_modules()
    if erase is None or not callable(getattr(erase,"erase",None)):raise ValueError(OSINT_MISSING)
    if target_id not in {row["ref"] for row in _store.links(project["id"],"target")}:raise ValueError("That profile is not in this project.")
    from Cores.Services import targets_service as _targets
    store=_targets.Store(project["workspace_id"])
    row=store.get_target(target_id)
    name=_text((row or {}).get("name"))
    result=erase.erase(store,target_id,confirm_name)
    def work(cur,current,state,created):
        state["osint_erased"]=[item for item in state["osint_erased"] if item["target_id"]!=target_id]+[{"target_id":target_id,"name":name,"at":now()}]
        state["osint_plans"].pop(target_id,None)
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_osint_erase",f"project {project['uid']} OSINT data of profile {target_id} erased")
    _event(project["id"],"Close-out: OSINT data erased","1 profile")
    view["erase_note"]=_text(result.get("note")) if isinstance(result,dict) else ""
    return view
def archive(project_id,confirm=False):
    if confirm is not True:raise ValueError(ARCHIVE_CONFIRM)
    _require_started(project_id)
    project=_store.get(project_id)
    from Cores.Services import archive_service as _archive
    if not project["archived"]:_archive.archive("projects",[project["id"]],"manual")
    def work(cur,row,state,created):_mark(state,"archive","done","Project archived")
    project,view,_result,completed=_change(project_id,work)
    _audit("closeout_archive",f"project {project['uid']} archived at close-out")
    _event(project["id"],"Close-out: project archived")
    _finish(project,completed)
    return view
def progress(project_id):
    view=status(project_id)
    out={"project_id":view["project"]["id"],"project_uid":view["project"]["uid"],"project_name":view["project"]["name"],"started":view["started"],"started_at":view.get("started_at",""),"completed_at":view.get("completed_at",""),"current_step":view.get("step",""),"steps":[{key:step[key] for key in ("id","label","status","at","detail")} for step in view["steps"]],"counts":view["counts"],"open_items":[{key:item[key] for key in ("id","category","description","target","origin","evidence_kind","evidence_ref","note")} for item in view["items"] if item["state"]=="todo"]}
    return out
def _cell(value):return _text(value).replace("\\","\\\\").replace("|","\\|").replace("\n"," ").replace("\r"," ")
def _day(value):return _text(value)[:10]
def _item_table(lines,title,items,empty):
    lines+=["","## "+title,""]
    if not items:
        lines.append(empty);return
    lines+=["| What | Target | Source | Note | Updated |","| --- | --- | --- | --- | --- |"]
    for item in items:lines.append("| "+" | ".join((_cell(item["category_label"]+": "+item["description"]),_cell(item["target"]),_cell(item["origin_label"]+(" ("+item["evidence_label"]+")" if item["evidence_label"] else "")),_cell(item["note"]),_day(item["updated_at"])))+" |")
def record_markdown(view,generated_at=""):
    project=view["project"]
    stamp=generated_at or now()
    lines=["# Close-out record: "+_cell(project["name"]),"","- Client: "+(_cell(project.get("client")) or "not set"),"- Project code: "+(_cell(project.get("code")) or "not set"),"- Engagement dates: "+((_day(project.get("start_date")) or "not set")+" to "+(_day(project.get("end_date")) or "not set")),"- Close-out started: "+(_day(view.get("started_at")) or "not started"),"- Close-out completed: "+(_day(view.get("completed_at")) or "not completed"),"- Record generated: "+stamp[:19].replace("T"," ")+" UTC","","## Steps","","| Step | State | Date | Detail |","| --- | --- | --- | --- |"]
    for step in view["steps"]:lines.append("| "+" | ".join((_cell(step["label"]),{"open":"Open","done":"Done","skipped":"Skipped"}[step["status"]],_day(step["at"]),_cell(step["detail"])))+" |")
    items=view.get("items") or []
    def of(state):return [item for item in items if item["state"]==state]
    _item_table(lines,"Removed from the client's systems",of("removed"),"Nothing was recorded as removed.")
    _item_table(lines,"Left in place, client informed",of("client_informed"),"Nothing was left in place.")
    _item_table(lines,"Still open",of("todo"),"No cleanup item is open.")
    _item_table(lines,"Not applicable",of("not_applicable"),"Nothing was marked as not applicable.")
    lines+=["","## Schedules","",f"{int((view.get('schedules') or {}).get('paused') or 0)} schedule(s) paused during the close-out, {int((view.get('schedules') or {}).get('enabled') or 0)} still enabled."]
    lines+=["","## Reports",""]
    reports=view.get("reports") or []
    lines+=["- "+_cell(report["title"])+": "+_cell(report["status"]) for report in reports] or ["No report is linked to this project."]
    manifest=(view.get("manifest") or {}).get("result") or {}
    lines+=["","## Evidence manifest",""]
    if manifest:lines+=["- Built: "+_text(manifest.get("built_at"))[:19].replace("T"," ")+" UTC"]+["- "+key.replace("_"," ").capitalize()+": "+_cell(manifest[key]) for key in MANIFEST_RESULT_KEYS if key in manifest]
    else:lines.append("No evidence manifest was built.")
    osint=view.get("osint") or {}
    lines+=["","## OSINT retention",""]
    profiles=osint.get("profiles") or []
    if not osint.get("available"):lines.append("OSINT is not part of this install.")
    elif not profiles:lines.append("No profile of this project holds OSINT data collected under its authorization.")
    else:
        lines+=["| Profile | Retention date | Planned erase | Erased |","| --- | --- | --- | --- |"]
        for profile in profiles:lines.append("| "+" | ".join((_cell(profile["name"]),_day(profile["retention_date"]),_day(profile["planned_date"]),_day(profile["erased_at"])))+" |")
    lines+=["","## Archive","","The project is archived." if project.get("archived") else "The project is not archived.",""]
    return "\n".join(lines)
def record(project_id):
    view=status(project_id)
    if not view["started"]:raise ValueError("Start the close-out first.")
    name=re.sub(r"[^A-Za-z0-9._-]+","_",view["project"]["name"]).strip("_")[:60] or "project"
    _audit("closeout_record",f"project {view['project']['uid']} close-out record exported, {view['counts']['total']} item(s)")
    return {"filename":f"closeout_{name}_{now()[:10]}.md","content":record_markdown(view),"count":view["counts"]["total"],"format":"md"}
