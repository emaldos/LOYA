import contextlib,hashlib,importlib,json,math,os,re,shlex,threading,uuid
from datetime import datetime,time,timedelta,timezone
from Cores import common_db
from Cores import settings_lock as _settings_file
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
KINDS=("chain","diagram","rescan")
CHOSEN_KINDS=("chain","rescan")
SPEC_TYPES=("once","interval","daily","weekly","event")
EVENT_SPEC="event"
EVENT_NODE_TYPE="event_trigger"
SCHEDULE_NODE_TYPE="schedule"
WEEKDAY_NAMES=("Mon","Tue","Wed","Thu","Fri","Sat","Sun")
INTERVAL_MIN_MINUTES=15
INTERVAL_MAX_MINUTES=7*24*60
APPROVAL_DAYS=30
CATCH_UP_LIMIT_SECONDS=7200
MAX_CONCURRENT_LIMIT=2
SETTINGS_KEY="run_schedules"
NAME_MAX=120
TARGETS_MAX=50
LOG_KEEP=200
LOG_LIMIT_MAX=500
MESSAGE_MAX=500
NOISE_ORDER=("stealthy","normal","noisy","destructive")
SUBCHAINS_MAX=50
SUBCHAIN_DEPTH_MAX=8
TLS_OFF_SUFFIX=" (TLS not verified)"
OUTPUT_ELEMENT="Output_File"
OUTPUT_KEY=OUTPUT_ELEMENT.lower()
OUTPUT_SHOWN="<scan output file>"
SCAN_TOOL_PATTERN=re.compile(r"(?i)(?:^|[\s/\\])(nmap|masscan|nuclei|ffuf|naabu|httpx|subfinder|dnsx|amass|assetfinder|theharvester|holehe|sherlock|maigret|spiderfoot|sfcli|recon-ng|recon-cli|exiftool|metagoofil|whois|dnsrecon|asnmap|h8mail)(?:\.exe|\.py)?(?=\s|$)")
UID_PATTERN=re.compile(r"^rs_[0-9a-f]{16}$")
PROJECT_UID_PATTERN=re.compile(r"^pj_[0-9a-f]{16}$")
TIME_PATTERN=re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
ENTRY_NODE_PATTERN=re.compile(r"^[A-Za-z0-9_-]{1,40}$")
SCHEDULE_COLUMNS=("id","uid","name","kind","chain_id","command_id","project_uid","workspace_id","target_ids","spec","enabled","approval","state","last_run_at","next_run_at","created_at","updated_at")
LOG_COLUMNS=("id","schedule_id","planned_at","started_at","ended_at","state","run_ref","summary","message")
TABLES_SQL=(
"CREATE TABLE IF NOT EXISTS RunSchedules(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,kind TEXT NOT NULL,chain_id INTEGER,command_id INTEGER,project_uid TEXT NOT NULL DEFAULT '',workspace_id TEXT NOT NULL,target_ids TEXT NOT NULL DEFAULT '[]',spec TEXT NOT NULL,enabled INTEGER NOT NULL DEFAULT 1,approval TEXT NOT NULL DEFAULT '{}',state TEXT NOT NULL DEFAULT 'ok',last_run_at TEXT NOT NULL DEFAULT '',next_run_at TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
"CREATE TABLE IF NOT EXISTS RunScheduleLog(id INTEGER PRIMARY KEY AUTOINCREMENT,schedule_id INTEGER NOT NULL,planned_at TEXT NOT NULL,started_at TEXT NOT NULL DEFAULT '',ended_at TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,run_ref TEXT NOT NULL DEFAULT '',summary TEXT NOT NULL DEFAULT '{}',message TEXT NOT NULL DEFAULT '')",
"CREATE INDEX IF NOT EXISTS idx_run_schedule_log_schedule ON RunScheduleLog(schedule_id,planned_at)",
)
_ready=set()
_ready_lock=threading.Lock()
_write_lock=threading.RLock()
def _norm(value):return (str(value) if value is not None else "").strip()
def utc_now():return datetime.now(timezone.utc)
def iso(moment):return moment.astimezone(timezone.utc).isoformat(timespec="seconds") if isinstance(moment,datetime) else ""
def parse_iso(text):
    raw=_norm(text)
    if not raw:return None
    try:moment=datetime.fromisoformat(raw.replace("Z","+00:00"))
    except ValueError:return None
    return moment.astimezone(timezone.utc) if moment.tzinfo else moment.astimezone().astimezone(timezone.utc)
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _clean_settings(stored):
    stored=stored if isinstance(stored,dict) else {}
    try:concurrent=int(stored.get("max_concurrent",MAX_CONCURRENT_LIMIT))
    except (TypeError,ValueError):concurrent=MAX_CONCURRENT_LIMIT
    return {"enabled":stored.get("enabled") is True,"event_triggers":stored.get("event_triggers") is True,"catch_up":stored.get("catch_up") is True,"max_concurrent":max(1,min(MAX_CONCURRENT_LIMIT,concurrent)),"tags_pruned_at":_norm(stored.get("tags_pruned_at"))}
def get_settings():
    data=_settings_file.read_settings(_settings_path())
    clean=_clean_settings(data.get(SETTINGS_KEY) if isinstance(data,dict) else {})
    clean["max_concurrent_limit"]=MAX_CONCURRENT_LIMIT
    return clean
def update_settings(patch):
    if not isinstance(patch,dict):raise ValueError("The scheduled run settings are not valid.")
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        clean=_clean_settings(data.get(SETTINGS_KEY))
        for key in ("enabled","catch_up","event_triggers"):
            if key in patch:clean[key]=bool(patch[key])
        if "max_concurrent" in patch:
            try:wanted=int(patch["max_concurrent"])
            except (TypeError,ValueError):raise ValueError("Max concurrent runs must be a number.") from None
            if wanted<1 or wanted>MAX_CONCURRENT_LIMIT:raise ValueError(f"Max concurrent runs is 1 or {MAX_CONCURRENT_LIMIT}.")
            clean["max_concurrent"]=wanted
        if "tags_pruned_at" in patch:clean["tags_pruned_at"]=_norm(patch["tags_pruned_at"])[:40]
        data[SETTINGS_KEY]=clean
        _settings_file.save_settings(_settings_path(),data)
    if "enabled" in patch:_audit("schedules_switch","scheduled runs "+("on" if clean["enabled"] else "off"))
    if "event_triggers" in patch:_audit("event_triggers_switch","event triggers "+("on" if clean["event_triggers"] else "off"))
    return get_settings()
def _ensure_tables(con):
    path=common_db.db_path()
    with _ready_lock:
        if path in _ready:return
    for statement in TABLES_SQL:con.execute(statement)
    con.commit()
    with _ready_lock:_ready.add(path)
@contextlib.contextmanager
def connection():
    con=common_db.connect(common_db.db_path(),timeout=5)
    try:
        common_db.ensure_schema(con)
        _ensure_tables(con)
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _local_wall(text):
    raw=_norm(text).replace(" ","T")
    try:moment=datetime.fromisoformat(raw)
    except ValueError:raise ValueError("Use a date and time like 2026-12-24T09:30.") from None
    if moment.tzinfo:moment=moment.astimezone().replace(tzinfo=None)
    return moment.replace(second=0,microsecond=0)
def _clock(text):
    match=TIME_PATTERN.match(_norm(text))
    if not match:raise ValueError("Use a time like 09:30.")
    return int(match.group(1)),int(match.group(2))
def normalize_spec(raw,now=None):
    raw=raw if isinstance(raw,dict) else {}
    kind=_norm(raw.get("type")).lower()
    if kind not in SPEC_TYPES:raise ValueError("Choose when it runs: once, every N minutes, daily or weekly.")
    if kind==EVENT_SPEC:return {"type":EVENT_SPEC}
    if kind=="once":return {"type":"once","at":_local_wall(raw.get("at")).isoformat(timespec="minutes")}
    if kind=="interval":
        try:minutes=int(raw.get("minutes"))
        except (TypeError,ValueError):raise ValueError("The interval must be a number of minutes.") from None
        if minutes<INTERVAL_MIN_MINUTES:raise ValueError(f"The shortest interval is {INTERVAL_MIN_MINUTES} minutes.")
        if minutes>INTERVAL_MAX_MINUTES:raise ValueError("The longest interval is 7 days.")
        anchor=parse_iso(raw.get("anchor")) or (now or utc_now())
        return {"type":"interval","minutes":minutes,"anchor":iso(anchor)}
    hour,minute=_clock(raw.get("time"))
    if kind=="daily":return {"type":"daily","time":"%02d:%02d"%(hour,minute)}
    days=sorted({int(day) for day in raw.get("days") or [] if str(day).lstrip("-").isdigit() and 0<=int(day)<=6})
    if not days:raise ValueError("Pick at least one day of the week.")
    return {"type":"weekly","days":days,"time":"%02d:%02d"%(hour,minute)}
def spec_text(spec):
    kind=(spec or {}).get("type")
    if kind==EVENT_SPEC:return "When its event happens"
    if kind=="once":return "Once at "+str(spec.get("at","")).replace("T"," ")
    if kind=="interval":
        minutes=int(spec.get("minutes") or 0)
        if minutes%1440==0:return "Every %d day%s"%(minutes//1440,"" if minutes==1440 else "s")
        if minutes%60==0:return "Every %d hour%s"%(minutes//60,"" if minutes==60 else "s")
        return "Every %d minutes"%minutes
    if kind=="daily":return "Daily at "+str(spec.get("time",""))
    if kind=="weekly":return "Weekly on "+", ".join(WEEKDAY_NAMES[day] for day in spec.get("days") or [])+" at "+str(spec.get("time",""))
    return ""
def next_run(spec,after):
    after=after.astimezone(timezone.utc)
    kind=(spec or {}).get("type")
    if kind=="once":
        moment=_local_wall(spec.get("at")).astimezone().astimezone(timezone.utc)
        return moment if moment>after else None
    if kind=="interval":
        step=timedelta(minutes=int(spec["minutes"]))
        anchor=parse_iso(spec.get("anchor")) or after
        if anchor>after:return anchor
        count=math.floor((after-anchor)/step)+1
        return anchor+count*step
    if kind in ("daily","weekly"):
        hour,minute=_clock(spec.get("time"))
        local_day=after.astimezone().date()
        days=set(spec.get("days") or range(7))
        for offset in range(0,9):
            day=local_day+timedelta(days=offset)
            if day.weekday() not in days:continue
            moment=datetime.combine(day,time(hour,minute)).astimezone().astimezone(timezone.utc)
            if moment>after:return moment
    return None
def _json(value,default):
    try:
        found=json.loads(value) if isinstance(value,str) else value
    except ValueError:return default
    return found if isinstance(found,type(default)) else default
def _row_view(row):
    data=dict(zip(SCHEDULE_COLUMNS,row))
    data["target_ids"]=[_norm(item) for item in _json(data["target_ids"],[]) if _norm(item)]
    data["spec"]=_json(data["spec"],{})
    data["approval"]=_json(data["approval"],{})
    data["enabled"]=bool(data["enabled"])
    return data
def _public(row):
    approval=row["approval"]
    expires=parse_iso(approval.get("expires_at"))
    out={key:row[key] for key in ("id","uid","name","kind","chain_id","command_id","project_uid","workspace_id","target_ids","spec","enabled","state","last_run_at","next_run_at","created_at","updated_at")}
    out["command_src"]=_norm(row["spec"].get("command_src"))
    out["spec"]={key:value for key,value in row["spec"].items() if key!="command_src"}
    out["spec_text"]=spec_text(row["spec"])
    out["approval"]={"approved_at":_norm(approval.get("approved_at")),"expires_at":_norm(approval.get("expires_at")),"expired":bool(expires and expires<=utc_now()),"risky":bool(approval.get("risky")),"typed":bool(approval.get("typed")),"risks":approval.get("risks") if isinstance(approval.get("risks"),dict) else {}}
    return out
def _fetch(cur,schedule_id):
    try:wanted=int(schedule_id)
    except (TypeError,ValueError):raise ValueError("That schedule does not exist.") from None
    row=cur.execute("SELECT "+",".join(SCHEDULE_COLUMNS)+" FROM RunSchedules WHERE id=?",(wanted,)).fetchone()
    if not row:raise ValueError("That schedule does not exist.")
    return _row_view(row)
def raw(schedule_id):
    with connection() as con:return _fetch(con.cursor(),schedule_id)
def get(schedule_id):
    with connection() as con:
        cur=con.cursor()
        row=_fetch(cur,schedule_id)
        last=cur.execute("SELECT "+",".join(LOG_COLUMNS)+" FROM RunScheduleLog WHERE schedule_id=? ORDER BY id DESC LIMIT 1",(row["id"],)).fetchone()
    out=_public(row)
    out["last_log"]=_log_view(last) if last else None
    out["approval_state"]=approval_state(row)
    return out
def list_schedules(filters=None):
    filters=filters if isinstance(filters,dict) else {}
    clauses,params=[],[]
    project=_norm(filters.get("project_uid"))
    if project:clauses.append("project_uid=?");params.append(project)
    if _norm(filters.get("workspace_id")):clauses.append("workspace_id=?");params.append(_norm(filters.get("workspace_id")))
    if _norm(filters.get("kind")) in KINDS:clauses.append("kind=?");params.append(_norm(filters.get("kind")))
    if str(filters.get("chain_id") or "").isdigit():clauses.append("chain_id=?");params.append(int(filters["chain_id"]))
    if "enabled" in filters and filters["enabled"] is not None:clauses.append("enabled=?");params.append(1 if filters["enabled"] else 0)
    query="SELECT "+",".join(SCHEDULE_COLUMNS)+" FROM RunSchedules"+(" WHERE "+" AND ".join(clauses) if clauses else "")+" ORDER BY name COLLATE NOCASE,id"
    with connection() as con:
        cur=con.cursor()
        rows=[_row_view(row) for row in cur.execute(query,params).fetchall()]
        lasts={}
        for row in rows:
            found=cur.execute("SELECT "+",".join(LOG_COLUMNS)+" FROM RunScheduleLog WHERE schedule_id=? ORDER BY id DESC LIMIT 1",(row["id"],)).fetchone()
            if found:lasts[row["id"]]=_log_view(found)
    out=[]
    for row in rows:
        item=_public(row)
        item["last_log"]=lasts.get(row["id"])
        item["approval_state"]=approval_state(row)
        out.append(item)
    return out
def enabled_rows():
    with connection() as con:
        return [_row_view(row) for row in con.execute("SELECT "+",".join(SCHEDULE_COLUMNS)+" FROM RunSchedules WHERE enabled=1 AND next_run_at<>'' ORDER BY next_run_at,id").fetchall()]
def _log_view(row):
    data=dict(zip(LOG_COLUMNS,row))
    data["summary"]=_json(data["summary"],{})
    return data
def add_log(schedule_id,planned_at,state,message="",summary=None,started_at="",ended_at="",run_ref=""):
    with _write_lock,connection() as con:
        cur=con.execute("INSERT INTO RunScheduleLog(schedule_id,planned_at,started_at,ended_at,state,run_ref,summary,message) VALUES(?,?,?,?,?,?,?,?)",(int(schedule_id),_norm(planned_at),_norm(started_at),_norm(ended_at),_norm(state),_norm(run_ref)[:200],json.dumps(summary if isinstance(summary,dict) else {},ensure_ascii=False),scrub(message)[:MESSAGE_MAX]))
        log_id=int(cur.lastrowid)
        con.execute("DELETE FROM RunScheduleLog WHERE schedule_id=? AND id NOT IN (SELECT id FROM RunScheduleLog WHERE schedule_id=? ORDER BY id DESC LIMIT ?)",(int(schedule_id),int(schedule_id),LOG_KEEP))
    return log_id
def update_log(log_id,**fields):
    allowed={key:fields[key] for key in ("started_at","ended_at","state","run_ref","summary","message") if key in fields}
    if not allowed:return
    if "summary" in allowed:allowed["summary"]=json.dumps(allowed["summary"] if isinstance(allowed["summary"],dict) else {},ensure_ascii=False)
    if "message" in allowed:allowed["message"]=scrub(allowed["message"])[:MESSAGE_MAX]
    with _write_lock,connection() as con:
        con.execute("UPDATE RunScheduleLog SET "+",".join(key+"=?" for key in allowed)+" WHERE id=?",list(allowed.values())+[int(log_id)])
def log(schedule_id,limit=50):
    try:limit=max(1,min(LOG_LIMIT_MAX,int(limit or 50)))
    except (TypeError,ValueError):limit=50
    with connection() as con:
        row=_fetch(con.cursor(),schedule_id)
        return [_log_view(item) for item in con.execute("SELECT "+",".join(LOG_COLUMNS)+" FROM RunScheduleLog WHERE schedule_id=? ORDER BY id DESC LIMIT ?",(row["id"],limit)).fetchall()]
def set_run_times(schedule_id,last_run_at=None,next_run_at=None,state=None,enabled=None):
    sets,params=["updated_at=?"],[iso(utc_now())]
    if last_run_at is not None:sets.append("last_run_at=?");params.append(last_run_at)
    if next_run_at is not None:sets.append("next_run_at=?");params.append(next_run_at)
    if state is not None:sets.append("state=?");params.append(state)
    if enabled is not None:sets.append("enabled=?");params.append(1 if enabled else 0)
    with _write_lock,connection() as con:con.execute("UPDATE RunSchedules SET "+",".join(sets)+" WHERE id=?",params+[int(schedule_id)])
def scrub(text):
    text=_norm(text)
    if not text:return ""
    try:
        from Cores.Services import terminal_service as _terminal
        return _terminal.scrub_known_secrets(_terminal.redact_secrets(text,keep_placeholders=True)[0])
    except Exception:return text
def _commands():
    from Cores.Services import commands_service as _commands_service
    return _commands_service._load_cmds(True)[1]
def find_command(command_id,command_src):
    for item in _commands():
        if str(item.get("id"))==str(command_id) and _norm(item.get("src"))==_norm(command_src):return item
    return None
def is_scan_command(text):return OUTPUT_ELEMENT.lower() in _norm(text).lower() or bool(SCAN_TOOL_PATTERN.search(_norm(text)))
def _noise(levels):
    found=[_norm(level).lower() for level in levels if _norm(level).lower() in NOISE_ORDER]
    return max(found,key=NOISE_ORDER.index) if found else "normal"
def has_diagram(chain_id):
    try:
        from Cores.Services import flow_store as _flow_store
        return bool(_flow_store.has_graph(int(chain_id)))
    except Exception:return False
def source_of(kind,chain_id=None,command_id=None,command_src=""):
    if kind in ("chain","diagram"):
        from Cores.Services import playbooks_service as _playbooks
        book=_playbooks.get_playbook(int(chain_id)) if str(chain_id or "").isdigit() else None
        if not book:raise ValueError("That Action Chain no longer exists.")
        if has_diagram(chain_id):
            from Cores.Services import flow_service as _flow_service
            from Cores.Services import terminal_service as _terminal
            graph=_flow_service.get(int(chain_id))["graph"]
            from Cores.Services.flow_schema import graph_commands
            subchains=subchain_graphs(graph,chain_id)
            inner=[item["graph"] for item in subchains if item["graph"]]
            lines=graph_commands(graph)
            inner_lines=[line for child in inner for line in graph_commands(child)]
            nodes=[node for node in graph.get("nodes") or [] if isinstance(node,dict)]+[node for child in inner for node in child.get("nodes") or [] if isinstance(node,dict)]
            body=graph if not subchains else {"graph":graph,"subchains":subchains}
            return {"kind":"diagram","name":book["name"],"texts":[line["text"] for line in lines+inner_lines],"labels":[line.get("title") or "" for line in lines+inner_lines],"body":json.dumps(body,sort_keys=True,ensure_ascii=False,separators=(",",":")),"noise":"normal","approvals":sum(1 for node in nodes if node.get("type")=="approval"),"profile_apply":profile_apply_count(nodes),"subchains":subchains,"subchain_destructive":any(_terminal.command_is_destructive(line["text"]) for line in inner_lines),"archived":bool(book.get("archived"))}
        steps=_playbooks.playbook_commands(int(chain_id))
        if not steps:raise ValueError("That Action Chain has no steps.")
        texts=[step["command"] for step in steps]
        return {"kind":"chain","name":book["name"],"texts":texts,"labels":[step["label"] for step in steps],"body":json.dumps(texts,ensure_ascii=False),"noise":_noise(step.get("noise_level") for step in steps),"approvals":0,"archived":bool(book.get("archived"))}
    if kind=="rescan":
        command=find_command(command_id,command_src)
        if not command:raise ValueError("That saved command no longer exists.")
        text=_norm(command.get("command"))
        if not text:raise ValueError("That saved command is empty.")
        return {"kind":"rescan","name":_norm(command.get("title")) or _norm(command.get("category")) or "Rescan","texts":[text],"labels":[_norm(command.get("title")) or "rescan"],"body":json.dumps([text],ensure_ascii=False),"noise":_noise([command.get("noise_level")]),"approvals":0,"archived":bool(command.get("archived"))}
    raise ValueError("Choose an Action Chain or a saved scan command.")
def subchain_graphs(graph,root_id=None):
    from Cores.Services import flow_service as _flow_service
    seen={int(root_id)} if str(root_id or "").isdigit() else set()
    found=[]
    pending=[(graph,0)]
    while pending:
        current,depth=pending.pop(0)
        if depth>=SUBCHAIN_DEPTH_MAX or not isinstance(current,dict):continue
        for node in current.get("nodes") or []:
            if not isinstance(node,dict) or node.get("type")!="subchain":continue
            try:child_id=int((node.get("config") or {}).get("playbook_id"))
            except (TypeError,ValueError):continue
            if child_id in seen:continue
            seen.add(child_id)
            if len(found)>=SUBCHAINS_MAX:raise ValueError(f"The chain runs more than {SUBCHAINS_MAX} sub-chains, too many to check for an unattended run.")
            try:child=_flow_service.get(child_id)["graph"]
            except ValueError:child=None
            found.append({"playbook_id":child_id,"graph":child if isinstance(child,dict) else None})
            if isinstance(child,dict):pending.append((child,depth+1))
    return found
def http_destinations(actions):
    out=[]
    for action in actions or []:
        if not isinstance(action,dict) or action.get("type")!="http":continue
        parts=_norm(action.get("summary")).split(" ",1)
        if len(parts)==2 and parts[1].strip():out.append(parts[1].replace(TLS_OFF_SUFFIX,"").strip())
    return out
def profile_apply_count(nodes):return sum(1 for node in nodes or [] if isinstance(node,dict) and node.get("type")=="profile_ingest" and isinstance(node.get("config"),dict) and node["config"].get("mode")=="apply")
def element_names(texts):
    try:
        from Cores.Services.profiles import resolve as _resolve
        return sorted({name.lower() for name in _resolve.elements_in_texts(list(texts))})
    except Exception:return []
def entry_node_of(spec):
    found=_norm((spec or {}).get("entry_node"))
    return found if ENTRY_NODE_PATTERN.match(found) else ""
def is_event(spec):return isinstance(spec,dict) and spec.get("type")==EVENT_SPEC
def entry_problem(chain_id,entry,spec=None):
    event=is_event(spec)
    if event and not entry:return "An event run starts at an Event trigger node of a diagram."
    if not entry:return ""
    if not has_diagram(chain_id):return "The chain has no diagram, so it has no "+("Event" if event else "Schedule")+" trigger."
    from Cores.Services import flow_service as _flow_service
    graph=_flow_service.get(int(chain_id))["graph"]
    node=next((item for item in graph.get("nodes") or [] if isinstance(item,dict) and item.get("id")==entry),None)
    if event:return "" if node is not None and node.get("type")==EVENT_NODE_TYPE else "The Event trigger of this run is no longer in the diagram."
    if node is None or node.get("type")!=SCHEDULE_NODE_TYPE:return "The Schedule trigger of this schedule is no longer in the diagram."
    return ""
def fingerprint(source,target_ids,entry=""):
    body={"kind":source["kind"],"body":source["body"],"targets":sorted(_norm(item) for item in target_ids),"elements":element_names(source["texts"])}
    if entry:body["entry_node"]=entry
    return hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode("utf-8","replace")).hexdigest()[:32]
def _clean_target_ids(raw):
    items=raw if isinstance(raw,(list,tuple)) else [raw] if raw else []
    out=[]
    for item in items:
        text=_norm(item)[:80]
        if text and text not in out:out.append(text)
    if not out:raise ValueError("Pick at least one profile.")
    if len(out)>TARGETS_MAX:raise ValueError(f"A schedule runs on at most {TARGETS_MAX} profiles.")
    return out
def _active_workspace():
    from Cores import target_profiles as _target_profiles
    return _norm(_target_profiles.active_profile_id())
def clean_payload(payload,now=None):
    payload=payload if isinstance(payload,dict) else {}
    name=" ".join(_norm(payload.get("name")).split())
    if not name:raise ValueError("Give the schedule a name.")
    if len(name)>NAME_MAX:raise ValueError(f"A schedule name can be up to {NAME_MAX} characters.")
    kind=_norm(payload.get("kind")).lower()
    if kind=="diagram":kind="chain"
    if kind not in CHOSEN_KINDS:raise ValueError("Choose an Action Chain or a saved scan command.")
    project=_norm(payload.get("project_uid"))
    if project and not PROJECT_UID_PATTERN.match(project):raise ValueError("That project is not valid.")
    chain_id=command_id=None;command_src=""
    if kind=="chain":
        if not str(payload.get("chain_id") or "").isdigit():raise ValueError("Choose the Action Chain to run.")
        chain_id=int(payload["chain_id"])
    else:
        if not str(payload.get("command_id") or "").isdigit():raise ValueError("Choose the saved scan command.")
        command_id=int(payload["command_id"]);command_src=_norm(payload.get("command_src"))[:40] or "Commands"
    spec=normalize_spec(payload.get("spec"),now)
    if command_src:spec["command_src"]=command_src
    raw_spec=payload.get("spec") if isinstance(payload.get("spec"),dict) else {}
    entry=_norm(payload.get("entry_node")) or _norm(raw_spec.get("entry_node"))
    if entry:
        if kind!="chain" or not ENTRY_NODE_PATTERN.match(entry):raise ValueError("That Schedule trigger is not valid.")
        spec["entry_node"]=entry
    schedule_id=int(payload["id"]) if str(payload.get("id") or "").isdigit() else None
    return {"id":schedule_id,"name":name,"kind":kind,"chain_id":chain_id,"command_id":command_id,"command_src":command_src,"project_uid":project,"workspace_id":_norm(payload.get("workspace_id"))[:80] or _active_workspace(),"target_ids":_clean_target_ids(payload.get("target_ids")),"spec":spec,"enabled":payload.get("enabled") is not False}
def _gate():
    try:
        return importlib.import_module("Cores.Services.scope.gate")
    except Exception:return None
def scope_evaluation(commands,context,unattended=False):
    gate=_gate()
    if gate is None:return {"status":"no_scope","enforcement":"warn","items":[],"window":None,"scope_label":"","sources":[],"checked":False}
    found=(gate.unattended if unattended else gate.evaluate)(list(commands),dict(context))
    found=dict(found) if isinstance(found,dict) else {"status":"no_scope"}
    found["checked"]=True
    return found
def scope_blocks(evaluation):return _norm(evaluation.get("status")) not in ("no_scope","in_scope")
class _OutputContext:
    def __init__(self,context,output_value):
        self.ctx=context
        self.map=dict(getattr(context,"map",{}) or {})
        if output_value is not None:self.map[OUTPUT_KEY]=output_value
        self.names=list(getattr(context,"names",()) or ())
        self.target_id=getattr(context,"target_id","")
        self.name=getattr(context,"name","")
def output_value(text,path):
    if not path or " " not in path:return path
    lowered=_norm(text).lower()
    for quote in ('"',"'"):
        if quote+"{"+OUTPUT_KEY+"}"+quote in lowered:return path
    if os.name=="nt":return '"'+path+'"'
    return shlex.quote(path)
def _workspace_row(workspace_id,target_id):
    from Cores.Services.profiles import resolve as _resolve
    for row in _resolve.workspace_rows(workspace_id):
        if _norm(row.get("id"))==_norm(target_id):return row
    return None
def resolve_target(source,schedule,target_id,output_path=None,unattended=False,when=None):
    from Cores.Services import search_service as _search
    from Cores.Services import terminal_service as _terminal
    from Cores.Services.profiles import resolve as _resolve
    from Cores import secret_keys as _secret_keys
    workspace=schedule["workspace_id"]
    out={"target_id":target_id,"name":"","state":"ready","reasons":[],"commands":[],"items":[],"destructive":False,"unsafe":[],"secrets_used":[],"missing":[],"choose":[],"new_values":[],"scope":{"status":"no_scope","items":[],"checked":False},"values":{},"secret_values":[]}
    row=_workspace_row(workspace,target_id)
    if row is None:
        out.update(state="skipped",reasons=["The profile is not in the workspace of this schedule."]);return out
    out["name"]=_norm(row.get("name"))
    if row.get("archived_at"):
        out.update(state="skipped",reasons=["The profile is archived."]);return out
    if source["kind"]=="diagram":return _resolve_diagram(source,schedule,target_id,out,unattended,when)
    context=_resolve.RunContext(target_id=target_id,strict=True,workspace_id=workspace)
    used={name.lower() for name in _resolve.elements_in_texts(source["texts"])}
    out["choose"]=[name for name in context.choose if name.lower() in used]
    out["new_values"]=[_norm(item.get("element")) for item in context.new_values if _norm(item.get("element")).lower() in used]
    secrets=list(context.secret_values)
    out["secret_values"]=secrets
    out["values"]={key:value for key,value in context.map.items() if key in used}
    probe=_search.CommandReplacer(_OutputContext(context,"scan.out" if OUTPUT_KEY in used else None))
    shown_replacer=_search.ShownReplacer(_OutputContext(context,OUTPUT_SHOWN if OUTPUT_KEY in used else None))
    for index,text in enumerate(source["texts"]):
        missing=[name for name in probe.missing(text) if name.lower() not in {item.lower() for item in out["choose"]}]
        out["missing"]+=[name for name in missing if name not in out["missing"]]
        out["unsafe"]+=[name for name in probe.unsafe_values(text) if name not in out["unsafe"] and name.lower()!=OUTPUT_KEY]
        replacer=_search.CommandReplacer(_OutputContext(context,output_value(text,output_path) if OUTPUT_KEY in used and output_path else ("scan.out" if OUTPUT_KEY in used else None)))
        resolved=replacer.apply(text)
        if _terminal.command_is_destructive(resolved):out["destructive"]=True
        out["commands"].append(_terminal.scrub_known_secrets(shown_replacer.apply(text),secrets))
        out["items"].append({"command":resolved,"stored_command":text,"label":(source["labels"][index] if index<len(source["labels"]) else "")[:80]})
    out["secrets_used"]=sorted({name for name in used if _secret_keys.is_secret_key(name) or (context.map.get(name) and context.map.get(name) in secrets)})
    if out["choose"]:out["reasons"].append("Pick a default value on the profile for "+", ".join("{"+name+"}" for name in out["choose"])+".")
    if out["missing"]:out["reasons"].append("The profile has no value for "+", ".join("{"+name+"}" for name in out["missing"])+".")
    if out["unsafe"]:out["reasons"].append("Unsafe characters in the value of "+", ".join("{"+name+"}" for name in out["unsafe"])+": an unattended run skips this profile.")
    if out["choose"] or out["missing"] or out["unsafe"]:out["state"]="skipped"
    context_for_scope={"project_uid":schedule.get("project_uid",""),"target_id":target_id,"workspace_id":workspace,"when":iso(when or utc_now()),"secrets":secrets,"path":"schedule"}
    out["scope"]=scope_evaluation([item["command"] for item in out["items"]],context_for_scope,unattended)
    _scope_reason(out)
    return out
def _scope_reason(out):
    status=_norm(out["scope"].get("status"))
    if status=="outside_window":
        out["reasons"].append("Outside the test window of the project.")
        if out["state"]=="ready":out["state"]="waiting"
    elif status in ("out_of_scope","blocked"):
        hosts=[_norm(item.get("host")) for item in out["scope"].get("items") or [] if isinstance(item,dict) and _norm(item.get("verdict")) not in ("in",)]
        out["reasons"].append("Out of scope"+(": "+", ".join(hosts[:10]) if hosts else "")+". An unattended run never overrides scope.")
        out["state"]="skipped"
def _resolve_diagram(source,schedule,target_id,out,unattended,when):
    from Cores.Services import flow_service as _flow_service
    if _active_workspace()!=schedule["workspace_id"]:
        out.update(state="skipped",reasons=["A diagram runs only while its workspace is the active one."]);return out
    try:info=_flow_service.plan(int(schedule["chain_id"]),from_node=entry_node_of(schedule.get("spec")) or None,target_id=target_id)
    except ValueError as error:
        out.update(state="skipped",reasons=[str(error)]);return out
    out["commands"]=[line.get("shown") or "" for line in info.get("commands") or []]
    out["items"]=[{"command":line.get("resolved") or "","stored_command":line.get("text") or "","label":(line.get("title") or "")[:80]} for line in info.get("commands") or []]
    out["destructive"]=any(line.get("destructive") for line in info.get("commands") or [])
    out["unsafe"]=sorted({name for line in info.get("commands") or [] for name in line.get("unsafe") or []})
    out["missing"]=list(info.get("missing") or [])
    out["choose"]=list(info.get("choose") or [])
    out["new_values"]=[_norm(item.get("element")) for item in info.get("new_values") or [] if isinstance(item,dict)]
    out["diagram"]={"fingerprint":info.get("fingerprint"),"needs_review":bool(info.get("needs_review")),"approvals":int(info.get("approvals") or 0),"scripts":len(info.get("scripts") or []),"actions":len(info.get("actions") or [])}
    if info.get("blocked"):out["reasons"].append(str(info["blocked"]))
    if info.get("needs_review"):out["reasons"].append("The diagram has not been reviewed. Review it in the diagram editor first.")
    if out["unsafe"]:out["reasons"].append("Unsafe characters in the value of "+", ".join("{"+name+"}" for name in out["unsafe"])+": an unattended run skips this profile.")
    if info.get("blocked") or info.get("needs_review") or out["unsafe"]:out["state"]="skipped"
    context_for_scope={"project_uid":schedule.get("project_uid",""),"target_id":target_id,"workspace_id":schedule["workspace_id"],"when":iso(when or utc_now()),"secrets":[],"path":"schedule"}
    checked=[item["command"] for item in out["items"]]+http_destinations(info.get("actions"))+_subchain_destinations(source,target_id)
    out["scope"]=scope_evaluation([text for text in checked if text],context_for_scope,unattended)
    _scope_reason(out)
    return out
def _subchain_destinations(source,target_id):
    from Cores.Services import flow_service as _flow_service
    out=[]
    for item in source.get("subchains") or []:
        if not item.get("graph"):continue
        try:info=_flow_service.plan(int(item["playbook_id"]),target_id=target_id)
        except Exception:continue
        out+=[line.get("resolved") or "" for line in info.get("commands") or []]+http_destinations(info.get("actions"))
    return out
def _target_view(item):
    scope=item["scope"]
    return {"target_id":item["target_id"],"name":item["name"],"state":item["state"],"reasons":item["reasons"],"commands":item["commands"],"destructive":item["destructive"],"unsafe":item["unsafe"],"secrets_used":item["secrets_used"],"new_values":item["new_values"],"scope":{"status":_norm(scope.get("status")) or "no_scope","enforcement":_norm(scope.get("enforcement")) or "warn","scope_label":_norm(scope.get("scope_label")),"checked":bool(scope.get("checked")),"items":[{key:entry.get(key) for key in ("host","kind","verdict")} for entry in scope.get("items") or [] if isinstance(entry,dict)][:200]}}
def plan(payload,now=None):
    clean=clean_payload(payload,now)
    source=source_of(clean["kind"],clean["chain_id"],clean["command_id"],clean["command_src"])
    clean["kind"]=source["kind"]
    targets=[resolve_target(source,clean,target_id,None,False,now) for target_id in clean["target_ids"]]
    views=[_target_view(item) for item in targets]
    destructive=any(item["destructive"] for item in targets) or source["noise"]=="destructive" or bool(source.get("subchain_destructive"))
    block=any(_norm(item["scope"].get("enforcement"))=="block" for item in targets)
    risks={"destructive":destructive,"unsafe_values":sorted({name for item in targets for name in item["unsafe"]}),"new_values":sorted({name for item in targets for name in item["new_values"]}),"out_of_scope":sorted({item["name"] or item["target_id"] for item in targets if _norm(item["scope"].get("status")) in ("out_of_scope","blocked")}),"outside_window":sorted({item["name"] or item["target_id"] for item in targets if _norm(item["scope"].get("status"))=="outside_window"}),"secrets_used":sorted({name for item in targets for name in item["secrets_used"]}),"noise":source["noise"],"block_enforcement":block,"approval_steps":source.get("approvals",0),"profile_apply":source.get("profile_apply",0),"scope_checked":all(item["scope"].get("checked") for item in targets) if targets else False}
    risky=destructive or block or bool(source.get("profile_apply"))
    blocking=[]
    if source.get("archived"):blocking.append("The chosen item is archived. Unarchive it first.")
    wrong_entry=entry_problem(clean["chain_id"],entry_node_of(clean["spec"]),clean["spec"])
    if wrong_entry:blocking.insert(0,wrong_entry)
    if not any(item["state"] in ("ready","waiting") for item in targets):blocking.append("No profile can run this as it stands: see the reasons per profile.")
    first=next_run(clean["spec"],now or utc_now())
    if first is None and not is_event(clean["spec"]):blocking.append("That time is in the past.")
    return {"name":clean["name"],"kind":source["kind"],"source_name":source["name"],"commands":list(source["texts"]),"labels":list(source["labels"]),"targets":views,"risks":risks,"risky":risky,"typed_name_required":risky,"fingerprint":fingerprint(source,clean["target_ids"],entry_node_of(clean["spec"])),"elements":element_names(source["texts"]),"blocking":blocking,"spec":{key:value for key,value in clean["spec"].items() if key!="command_src"},"spec_text":spec_text(clean["spec"]),"next_run_at":iso(first) if first else ""}
def _approval_record(found,typed,now):
    return {"fingerprint":found["fingerprint"],"approved_at":iso(now),"expires_at":iso(now+timedelta(days=APPROVAL_DAYS)),"elements":found["elements"],"risky":found["risky"],"typed":bool(typed),"by":"user","risks":{key:found["risks"][key] for key in ("destructive","noise","block_enforcement","secrets_used","out_of_scope","outside_window","unsafe_values","approval_steps","profile_apply")}}
def save(payload,approval,now=None):
    now=now or utc_now()
    approval=approval if isinstance(approval,dict) else {}
    if approval.get("confirm") is not True:raise ValueError("Approve the unattended run first.")
    clean=clean_payload(payload,now)
    found=plan(payload,now)
    if found["blocking"]:raise ValueError(found["blocking"][0])
    if _norm(approval.get("fingerprint")) and _norm(approval.get("fingerprint"))!=found["fingerprint"]:raise ValueError("The chain, the command or the profiles changed after the check. Check the plan again.")
    typed=_norm(approval.get("typed_name"))
    if found["risky"] and typed!=clean["name"]:raise ValueError("This schedule is risky: type its name exactly to approve it.")
    record=_approval_record(found,found["risky"],now)
    stamp=iso(now)
    spec=json.dumps(clean["spec"],ensure_ascii=False)
    with _write_lock,connection() as con:
        cur=con.cursor()
        if clean["id"] is not None:
            _fetch(cur,clean["id"])
            cur.execute("UPDATE RunSchedules SET name=?,kind=?,chain_id=?,command_id=?,project_uid=?,workspace_id=?,target_ids=?,spec=?,enabled=?,approval=?,state='ok',next_run_at=?,updated_at=? WHERE id=?",(clean["name"],found["kind"],clean["chain_id"],clean["command_id"],clean["project_uid"],clean["workspace_id"],json.dumps(clean["target_ids"]),spec,1 if clean["enabled"] else 0,json.dumps(record),found["next_run_at"],stamp,clean["id"]))
            schedule_id=clean["id"]
        else:
            cur.execute("INSERT INTO RunSchedules(uid,name,kind,chain_id,command_id,project_uid,workspace_id,target_ids,spec,enabled,approval,state,last_run_at,next_run_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,'ok','',?,?,?)",("rs_"+uuid.uuid4().hex[:16],clean["name"],found["kind"],clean["chain_id"],clean["command_id"],clean["project_uid"],clean["workspace_id"],json.dumps(clean["target_ids"]),spec,1 if clean["enabled"] else 0,json.dumps(record),found["next_run_at"],stamp,stamp))
            schedule_id=int(cur.lastrowid)
    _audit("schedule_approved",f"schedule {schedule_id} '{clean['name'][:80]}' {found['kind']} on {len(clean['target_ids'])} profile(s), {found['spec_text']}"+(", risky, name typed" if found["risky"] else ""))
    return get(schedule_id)
def approval_problem(row,now=None):
    approval=row.get("approval") if isinstance(row.get("approval"),dict) else {}
    if not approval.get("fingerprint"):return "needs_approval","This schedule has no approval."
    expires=parse_iso(approval.get("expires_at"))
    if expires is None or expires<=(now or utc_now()):return "expired","The approval of this schedule expired. Check and approve it again."
    try:source=source_of(row["kind"] if row["kind"]!="diagram" else "chain",row.get("chain_id"),row.get("command_id"),row["spec"].get("command_src",""))
    except ValueError as error:return "needs_approval",str(error)
    entry=entry_node_of(row.get("spec"))
    wrong_entry=entry_problem(row.get("chain_id"),entry,row.get("spec"))
    if wrong_entry:return "needs_approval",wrong_entry
    if source["kind"]!=row["kind"] or fingerprint(source,row["target_ids"],entry)!=approval.get("fingerprint"):return "needs_approval","The "+("command" if row["kind"]=="rescan" else "chain")+" changed after it was approved. Check and approve the schedule again."
    return None
def approval_state(row,now=None):
    try:problem=approval_problem(row,now)
    except Exception:problem=("needs_approval","The schedule could not be checked. Check and approve it again.")
    return {"ok":True,"code":"ok","message":""} if problem is None else {"ok":False,"code":problem[0],"message":problem[1]}
def enable(schedule_id,on,now=None):
    now=now or utc_now()
    row=raw(schedule_id)
    if on:
        problem=approval_problem(row,now)
        if problem:
            set_run_times(row["id"],state=problem[0],enabled=False)
            raise ValueError(problem[1])
        upcoming=next_run(row["spec"],now)
        if upcoming is None and not is_event(row["spec"]):raise ValueError("That time is in the past. Edit the schedule to set a new time.")
        set_run_times(row["id"],next_run_at=iso(upcoming) if upcoming else "",state="ok",enabled=True)
    else:set_run_times(row["id"],enabled=False)
    _audit("schedule_"+("enabled" if on else "disabled"),f"schedule {row['id']} '{row['name'][:80]}'")
    return get(row["id"])
def delete(schedule_id):
    row=raw(schedule_id)
    with _write_lock,connection() as con:
        con.execute("DELETE FROM RunScheduleLog WHERE schedule_id=?",(row["id"],))
        con.execute("DELETE FROM RunSchedules WHERE id=?",(row["id"],))
    _audit("schedule_deleted",f"schedule {row['id']} '{row['name'][:80]}'")
    return True
def pause_project(project_uid):
    project=_norm(project_uid)
    if not PROJECT_UID_PATTERN.match(project):raise ValueError("That project is not valid.")
    with _write_lock,connection() as con:
        cur=con.execute("UPDATE RunSchedules SET enabled=0,updated_at=? WHERE project_uid=? AND enabled=1",(iso(utc_now()),project))
        paused=int(cur.rowcount or 0)
    if paused:_audit("schedules_paused",f"{paused} schedule(s) of project {project} paused")
    return {"paused":paused}
def choices(workspace_id=None):
    from Cores.Services import playbooks_service as _playbooks
    from Cores.Services.profiles import resolve as _resolve
    workspace=_norm(workspace_id) or _active_workspace()
    try:
        from Cores.Services import flow_store as _flow_store
        diagrams=set(_flow_store.graph_index())
    except Exception:diagrams=set()
    chains=[{"id":int(book["id"]),"name":_norm(book.get("name")),"diagram":int(book["id"]) in diagrams} for book in _playbooks.list_playbooks(False)]
    commands=[{"id":int(item["id"]),"src":_norm(item.get("src")),"title":_norm(item.get("title")) or _norm(item.get("category")),"output_file":OUTPUT_KEY in _norm(item.get("command")).lower()} for item in _commands() if not item.get("archived") and is_scan_command(item.get("command"))]
    profiles=[{"target_id":_norm(row.get("id")),"name":_norm(row.get("name")),"live":_norm(row.get("status")).lower()=="live"} for row in _resolve.workspace_rows(workspace) if not row.get("archived_at")]
    profiles.sort(key=lambda item:(not item["live"],item["name"].lower()))
    try:
        from Cores.Services.projects import store as _projects
        projects=[{"uid":item["uid"],"name":item["name"]} for item in _projects.list_projects() if _norm(item.get("workspace_id")) in ("",workspace)]
    except Exception:projects=[]
    return {"workspace_id":workspace,"chains":chains,"commands":commands,"profiles":profiles,"projects":projects}
