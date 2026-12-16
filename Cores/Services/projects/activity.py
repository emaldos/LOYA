import csv,io,json,re
from datetime import datetime,timedelta,timezone
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
KINDS=("event","job","command","chain_run","evidence","scope_override","time","schedule_run","sync")
KIND_LABELS={"event":"Event","job":"Terminal job","command":"Command run","chain_run":"Chain run","evidence":"Evidence","scope_override":"Scope override","time":"Time entry","schedule_run":"Scheduled run","sync":"Sync import"}
EVENT_KIND_MAP={"schedule_run":"schedule_run","sync":"sync","scope_override":"scope_override"}
PAGE_MAX=500
EXPORT_MAX=20000
FORMULA_START=("=","+","-","@","\t","\r")
COMMAND_SOURCE_LABELS={"CommandsNotes":"Saved command","Commands":"Note command"}
COMMAND_TABLES={"CommandsNotes":"CommandsNotes"}
SAME_RUN_SECONDS=30
SAME_RUN_SKEW_SECONDS=2
MASKED_PART=re.compile(r"\{[^{}\s]{1,80}\}|\u2022+|\*{6,}|\[redacted\]",re.IGNORECASE)
def _text(value):return _model.text(value)
def command_source_label(source):
    name=_text(source)
    return COMMAND_SOURCE_LABELS.get(name,name)
def _run_key(value):return " ".join(MASKED_PART.sub("\x00",str(value or "")).split())
def _secrets(project_uid=""):
    values=[]
    try:
        from Cores.Services import terminal_service as _terminal
        values+=list(_terminal.known_secret_values())
    except Exception:pass
    try:
        from Cores.Services.projects import elements as _elements
        values+=_elements.secret_values(project_uid) if project_uid else _elements.secret_values()
    except Exception:pass
    return sorted({value for value in values if _text(value)},key=len,reverse=True)
def scrubber(project_uid=""):
    secrets=_secrets(project_uid)
    try:
        from Cores.Services import terminal_service as _terminal
        redact=_terminal.redact_secrets
    except Exception:redact=None
    def scrub(value):
        text=str(value if value is not None else "")
        if redact is not None:text=redact(text,keep_placeholders=True)[0]
        for secret in secrets:
            if secret in text:text=text.replace(secret,"[redacted]")
        return text
    return scrub
def _moment(value):
    text=_text(value)
    if not text:return None
    try:
        if _model.DATE_PATTERN.match(text):return datetime.fromisoformat(text+"T00:00:00").replace(tzinfo=timezone.utc)
        moment=datetime.fromisoformat(text.replace("Z","+00:00"))
        return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    except ValueError:return None
def iso(value):
    moment=_moment(value)
    return moment.astimezone(timezone.utc).isoformat() if moment else ""
def _bounds(filters,tz_offset):
    since=_text(filters.get("since"));until=_text(filters.get("until"))
    shift=timedelta(minutes=tz_offset)
    low=_moment(since);high=_moment(until)
    if low and _model.DATE_PATTERN.match(since):low=low+shift
    if high and _model.DATE_PATTERN.match(until):high=high+shift+timedelta(days=1)
    return (low.isoformat() if low else ""),(high.isoformat() if high else "")
def _tz(filters):
    try:return max(-900,min(900,int(filters.get("tz_offset") or 0)))
    except (TypeError,ValueError):return 0
def _limit(value,default,maximum):
    try:return max(1,min(maximum,int(value)))
    except (TypeError,ValueError):return default
def _kinds(value):
    if not value:return set(KINDS)
    items=value if isinstance(value,(list,tuple,set)) else [value]
    chosen={_text(item).lower() for item in items}&set(KINDS)
    return chosen or set(KINDS)
def _in_range(ts,low,high):
    stamp=iso(ts)
    if not stamp:return not low and not high
    return (not low or stamp>=low) and (not high or stamp<high)
def _table_exists(cur,name):return cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None
def _columns(cur,name):return {row[1] for row in cur.execute(f"PRAGMA table_info({name})").fetchall()}
def _events(cur,project,kinds,scrub):
    out=[]
    for row in cur.execute("SELECT id,ts,kind,title,detail,ref_kind,ref,source FROM ProjectEvents WHERE project_id=?",(project["id"],)).fetchall():
        kind=EVENT_KIND_MAP.get(row[2],"event")
        if row[2]=="time" or kind not in kinds:continue
        out.append({"ts":iso(row[1]),"kind":kind,"title":scrub(row[3]),"detail":scrub(row[4]),"source":_text(row[7]) or "system","ref_kind":_text(row[5]),"ref":_text(row[6]),"event_kind":_text(row[2])})
    return out
def _jobs(cur,project,scrub):
    if not _table_exists(cur,"TerminalJobs") or "project_uid" not in _columns(cur,"TerminalJobs"):return []
    out=[]
    for job_key,label,command,source,state,exit_code,started_at,ended_at,profile in cur.execute("SELECT job_key,label,command,source,state,exit_code,started_at,ended_at,profile FROM TerminalJobs WHERE project_uid=?",(project["uid"],)).fetchall():
        detail=", ".join(part for part in (_text(state),f"exit {exit_code}" if exit_code is not None else "",_text(profile)) if part)
        out.append({"ts":iso(started_at),"ended_at":iso(ended_at),"kind":"job","title":scrub(command or label or "Terminal job")[:500],"detail":scrub(detail),"source":_text(source) or "terminal","ref_kind":"job","ref":_text(job_key),"run_key":_run_key(scrub(command))})
    return out
def _commands(cur,project,scrub):
    if not _table_exists(cur,"CommandRuns") or "project_uid" not in _columns(cur,"CommandRuns"):return []
    stored={}
    for src,command_id in cur.execute("SELECT DISTINCT src,command_id FROM CommandRuns WHERE project_uid=? AND command_id IS NOT NULL",(project["uid"],)).fetchall():stored.setdefault(COMMAND_TABLES.get(_text(src),"Commands"),{})[command_id]=""
    for table,found in stored.items():
        if not _table_exists(cur,table):continue
        ids=list(found)
        for start in range(0,len(ids),400):
            part=ids[start:start+400]
            for command_id,text in cur.execute(f"SELECT id,command FROM {table} WHERE id IN ("+",".join("?"*len(part))+")",part).fetchall():found[command_id]=_text(text)
    out=[]
    for run_id,command_id,src,text,ran_at,profile in cur.execute("SELECT id,command_id,src,text,ran_at,profile FROM CommandRuns WHERE project_uid=?",(project["uid"],)).fetchall():
        shown=stored.get(COMMAND_TABLES.get(_text(src),"Commands"),{}).get(command_id) or _text(text) or "Command run"
        label=command_source_label(src)
        out.append({"ts":iso(ran_at),"kind":"command","title":scrub(shown)[:500],"detail":scrub(", ".join(part for part in (label,_text(profile)) if part)),"source":label or "command","ref_kind":"command_run","ref":str(run_id),"run_key":_run_key(scrub(text))})
    return out
def _same_run(job_moment,command_moment):
    if job_moment is None or command_moment is None:return False
    return -SAME_RUN_SKEW_SECONDS<=(command_moment-job_moment).total_seconds()<=SAME_RUN_SECONDS
def _one_row_per_run(items):
    jobs={}
    for item in items:
        if item["kind"]=="job" and item.get("run_key"):jobs.setdefault(item["run_key"],[]).append([_moment(item["ts"]),item,False])
    for candidates in jobs.values():candidates.sort(key=lambda entry:entry[1]["ts"])
    dropped=set()
    for item in sorted((entry for entry in items if entry["kind"]=="command" and entry.get("run_key")),key=lambda entry:entry["ts"]):
        moment=_moment(item["ts"])
        match=next((entry for entry in jobs.get(item["run_key"],()) if not entry[2] and _same_run(entry[0],moment)),None)
        if match is None:continue
        match[2]=True
        match[1]["source"]=item["source"]
        match[1]["command_run"]=item["ref"]
        dropped.add(id(item))
    return [item for item in items if id(item) not in dropped]
def _chain_runs(project,scrub,limit):
    try:
        from Cores.Services import chain_history as _chain_history
        items=_chain_history.list_runs({"project_uid":project["uid"],"limit":limit}).get("items") or []
    except Exception:return []
    out=[]
    for item in items:
        if not isinstance(item,dict) or _text(item.get("project_uid")) not in ("",project["uid"]):continue
        out.append({"ts":iso(item.get("started_at")),"ended_at":iso(item.get("ended_at")),"kind":"chain_run","title":scrub(item.get("chain_name") or "Chain run"),"detail":scrub(", ".join(part for part in (_text(item.get("state")),_text(item.get("target"))) if part)),"source":_text(item.get("source")) or "chain","ref_kind":"chain_run","ref":_text(item.get("run_id"))})
    return out
def _evidence(cur,project,scrub):
    if not _table_exists(cur,"ReportEvidence"):return []
    return [{"ts":iso(created_at),"kind":"evidence","title":scrub(title or command or "Evidence")[:500],"detail":_text(kind),"source":"terminal","ref_kind":"evidence","ref":_text(uid)} for uid,title,kind,command,created_at in cur.execute("SELECT uid,title,kind,command,created_at FROM ReportEvidence WHERE project_uid=?",(project["uid"],)).fetchall()]
def _overrides(cur,project,scrub):
    if not _table_exists(cur,"ScopeOverrides"):return []
    columns=_columns(cur,"ScopeOverrides")
    if not {"ts","project_uid","hosts"}<=columns:return []
    out=[]
    for row in cur.execute("SELECT id,ts,hosts,"+("reason" if "reason" in columns else "''")+","+("by" if "by" in columns else "''")+" FROM ScopeOverrides WHERE project_uid=?",(project["uid"],)).fetchall():
        try:hosts=json.loads(row[2] or "[]")
        except ValueError:hosts=[]
        names=[_text(item.get("host") if isinstance(item,dict) else item) for item in hosts if item][:10]
        out.append({"ts":iso(row[1]),"kind":"scope_override","title":f"Scope override: {len(hosts)} host(s)","detail":scrub(", ".join(name for name in names if name)+(f". Reason: {row[3]}" if _text(row[3]) else "")),"source":_text(row[4]) or "user","ref_kind":"scope_override","ref":str(row[0])})
    return out
def _time_rows(cur,project,scrub):
    out=[]
    for entry_id,started_at,ended_at,seconds,source,operator,note in cur.execute("SELECT id,started_at,ended_at,seconds,source,operator,note FROM ProjectTime WHERE project_id=?",(project["id"],)).fetchall():
        running=not _text(ended_at)
        out.append({"ts":iso(started_at),"ended_at":iso(ended_at),"kind":"time","title":"Timer running" if running else "Time: "+duration_label(seconds),"detail":scrub(note),"source":_text(source) or "manual","operator":_text(operator),"ref_kind":"time","ref":str(entry_id)})
    return out
def collect(project_id,filters=None,cap=EXPORT_MAX):
    filters=filters if isinstance(filters,dict) else {}
    kinds=_kinds(filters.get("kinds"))
    tz_offset=_tz(filters)
    low,high=_bounds(filters,tz_offset)
    project=_store.get(project_id)
    scrub=scrubber(project["uid"])
    items=[]
    with _store.connection() as con:
        cur=con.cursor()
        items+=_events(cur,project,kinds,scrub)
        if "job" in kinds:items+=_jobs(cur,project,scrub)
        if "command" in kinds:items+=_commands(cur,project,scrub)
        if "evidence" in kinds:items+=_evidence(cur,project,scrub)
        if "scope_override" in kinds:items+=_overrides(cur,project,scrub)
        if "time" in kinds:items+=_time_rows(cur,project,scrub)
    if "chain_run" in kinds:items+=_chain_runs(project,scrub,min(cap,PAGE_MAX))
    items=_one_row_per_run(items)
    for item in items:item.pop("run_key",None)
    items=[item for item in items if _in_range(item["ts"],low,high)]
    items.sort(key=lambda item:(item["ts"],item["kind"],item["ref"]),reverse=True)
    return project,items[:cap]
def activity(project_id,filters=None):
    filters=filters if isinstance(filters,dict) else {}
    limit=_limit(filters.get("limit"),100,PAGE_MAX)
    try:offset=max(0,int(filters.get("offset") or 0))
    except (TypeError,ValueError):offset=0
    project,items=collect(project_id,filters)
    counts={}
    for item in items:counts[item["kind"]]=counts.get(item["kind"],0)+1
    return {"project_id":project["id"],"items":items[offset:offset+limit],"total":len(items),"offset":offset,"limit":limit,"counts":counts,"kinds":[{"id":kind,"label":KIND_LABELS[kind]} for kind in KINDS]}
def first_last(project_id):
    _project,items=collect(project_id,{"kinds":[kind for kind in KINDS if kind!="event"]})
    stamps=sorted(item["ts"] for item in items if item["ts"])
    return (stamps[0],stamps[-1]) if stamps else ("","")
def duration_label(seconds):
    try:seconds=max(0,int(seconds or 0))
    except (TypeError,ValueError):seconds=0
    hours,rest=divmod(seconds,3600)
    minutes=rest//60
    if hours and minutes:return f"{hours} h {minutes} min"
    if hours:return f"{hours} h"
    return f"{minutes} min"
def safe_cell(value):
    text=str(value if value is not None else "")
    return "'"+text if text.startswith(FORMULA_START) else text
def to_csv(rows,columns):
    buffer=io.StringIO()
    writer=csv.writer(buffer,lineterminator="\n")
    writer.writerow([label for _key,label in columns])
    for row in rows:writer.writerow([safe_cell(row.get(key,"")) for key,_label in columns])
    return buffer.getvalue()
def _markdown_cell(value):return str(value if value is not None else "").replace("|","\\|").replace("\n"," ").replace("\r"," ")
def to_markdown(title,rows,columns):
    lines=["# "+_markdown_cell(title),"| "+" | ".join(label for _key,label in columns)+" |","|"+"|".join(" --- " for _column in columns)+"|"]
    lines+=["| "+" | ".join(_markdown_cell(row.get(key,"")) for key,_label in columns)+" |" for row in rows]
    return "\n".join(lines)+"\n"
EXPORT_COLUMNS=(("ts","Time (UTC)"),("kind_label","Kind"),("title","What"),("detail","Detail"),("source","Source"),("operator","Operator"))
def export(project_id,export_format="csv",filters=None):
    export_format=_text(export_format).lower() or "csv"
    if export_format not in ("csv","markdown","md"):raise ValueError("Export as csv or markdown.")
    project,items=collect(project_id,filters)
    rows=[dict(item,kind_label=KIND_LABELS.get(item["kind"],item["kind"])) for item in items]
    if export_format=="csv":return {"format":"csv","filename":_filename(project["name"],"activity","csv"),"content":to_csv(rows,EXPORT_COLUMNS),"count":len(rows)}
    return {"format":"markdown","filename":_filename(project["name"],"activity","md"),"content":to_markdown(f"Activity of {project['name']}",rows,EXPORT_COLUMNS),"count":len(rows)}
def _filename(name,kind,extension):
    stem="".join(char if char.isalnum() or char in "-_ " else "_" for char in _text(name)).strip().replace(" ","_")[:60] or "project"
    return f"{stem}_{kind}.{extension}"
