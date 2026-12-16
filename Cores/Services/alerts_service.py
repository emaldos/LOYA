import contextlib,os
from datetime import date,datetime,timedelta,timezone
from Cores import common_db
from Cores import db_driver as _db_driver
from Cores import doc_store as _doc_store
from Cores import os_toast as _os_toast
from Cores import secret_keys as _secret_keys
from Cores import settings_lock as _settings_file
from Cores import target_profiles as _workspaces
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
CHANNELS=("app","os")
SETTINGS_KEY="job_notifications"
THRESHOLD_DEFAULT=120
THRESHOLD_MIN=10
THRESHOLD_MAX=86400
JOB_WINDOW_SECONDS=1800
JOB_STATES={"done":"finished","failed":"failed","killed":"was stopped"}
CHAIN_STATES={"done":"finished","failed":"failed","cancelled":"was cancelled","stopped":"was stopped"}
PROJECT_END_DAYS=(7,1,0)
PROJECT_START_DAYS=(1,0)
TASK_DUE_DAYS=(1,0)
RETENTION_DAYS=(7,0)
EXPIRY_DAYS=(30,7,1)
EXPIRY_SECTIONS=(("certificates","common_name","valid_until","Certificate"),("domains","domain_name","expiry_date","Domain registration"),("kerberos_tickets","ticket_name","valid_until","Kerberos ticket"))
OVERDUE_LIMIT_DAYS=30
MARKS_KEEP_DAYS=400
MAX_NOTICES=20
TASK_GROUP_MIN=3
LABEL_LIMIT=60
KIND_WORDS={"expiry":"expiry date","project":"project date","task":"task","osint_retention":"retention date","job":"finished job","chain":"finished chain","other":"other alert"}
NAME_LIMIT=80
MARKS_TABLE_SQL="CREATE TABLE IF NOT EXISTS AlertMarks(item_key TEXT NOT NULL,channel TEXT NOT NULL,fired_at TEXT NOT NULL,PRIMARY KEY(item_key,channel))"
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _threshold(value):
    if isinstance(value,bool):raise ValueError("The threshold must be a number of seconds.")
    try:seconds=int(value)
    except (TypeError,ValueError):raise ValueError("The threshold must be a number of seconds.") from None
    if seconds<THRESHOLD_MIN or seconds>THRESHOLD_MAX:raise ValueError(f"The threshold must be between {THRESHOLD_MIN} seconds and {THRESHOLD_MAX//3600} hours.")
    return seconds
def _os_enabled():
    try:
        from Cores.Services import settings_service as _settings_service
        return bool(_settings_service.get_notification_settings().get("os_enabled"))
    except Exception:return False
def get_settings():
    data=_settings_file.read_settings(_settings_path())
    stored=data.get(SETTINGS_KEY) if isinstance(data,dict) and isinstance(data.get(SETTINGS_KEY),dict) else {}
    try:seconds=_threshold(stored.get("threshold_seconds",THRESHOLD_DEFAULT))
    except ValueError:seconds=THRESHOLD_DEFAULT
    return {"enabled":bool(stored.get("enabled",True)),"threshold_seconds":seconds,"threshold_min":THRESHOLD_MIN,"threshold_max":THRESHOLD_MAX,"os_enabled":_os_enabled()}
def update_settings(patch):
    if not isinstance(patch,dict):raise ValueError("The job notification settings are not valid.")
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        current=data.get(SETTINGS_KEY) if isinstance(data.get(SETTINGS_KEY),dict) else {}
        clean={"enabled":bool(current.get("enabled",True)),"threshold_seconds":current.get("threshold_seconds",THRESHOLD_DEFAULT)}
        if "enabled" in patch:clean["enabled"]=bool(patch["enabled"])
        if "threshold_seconds" in patch:clean["threshold_seconds"]=_threshold(patch["threshold_seconds"])
        data[SETTINGS_KEY]=clean
        _settings_file.save_settings(_settings_path(),data)
    return get_settings()
@contextlib.contextmanager
def _connection():
    con=common_db.connect(common_db.db_path(),timeout=5)
    try:
        common_db.ensure_schema(con)
        con.execute(MARKS_TABLE_SQL)
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
def _parse_ts(raw):
    text=str(raw or "").strip()
    if not text:return None
    try:
        stamp=datetime.fromisoformat(text.replace("Z","+00:00"))
        return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    except ValueError:return None
def _to_date(raw):
    try:return datetime.strptime(str(raw or "")[:10],"%Y-%m-%d").date()
    except ValueError:return None
def _today(now):
    if isinstance(now,datetime):return now.astimezone().date() if now.tzinfo else now.date()
    if isinstance(now,date):return now
    return datetime.now().date()
def _utc_now(now):
    if isinstance(now,datetime):return (now if now.tzinfo else now.astimezone()).astimezone(timezone.utc)
    return datetime.now(timezone.utc)
def days_text(days_left):
    if days_left==0:return "today"
    if days_left==1:return "tomorrow"
    if days_left==-1:return "yesterday"
    return f"in {days_left} days" if days_left>0 else f"{-days_left} days ago"
def duration_text(seconds):
    seconds=max(0,int(round(seconds)))
    if seconds<60:return f"{seconds}s"
    if seconds<3600:return f"{seconds//60}m {seconds%60}s"
    return f"{seconds//3600}h {(seconds%3600)//60}m"
def _due_keys(base,when,days_before,today,overdue):
    left=(when-today).days
    if left<0:return left,([base+"|overdue"] if overdue and -left<=OVERDUE_LIMIT_DAYS else [])
    return left,[f"{base}|{count}" for count in days_before if left<=count]
def _project_notices(cur,today):
    notices=[]
    projects={}
    for project_id,uid,name,status,start,end in cur.execute("SELECT id,uid,name,status,start_date,end_date FROM Projects WHERE (archived_at IS NULL OR archived_at='') AND status<>'done'").fetchall():
        title=_os_toast.clean_text(name,NAME_LIMIT) or "Untitled project"
        projects[int(project_id)]=(uid,title)
        place={"kind":"project","id":int(project_id),"name":title}
        start_date=_to_date(start) if status=="planned" else None
        if start_date:
            left,keys=_due_keys(f"project:{uid}|start|{start_date.isoformat()}",start_date,PROJECT_START_DAYS,today,False)
            if keys:notices.append({"keys":keys,"kind":"project","date":start_date.isoformat(),"days_left":left,"message":f"Project '{title}' starts {days_text(left)} ({start_date.isoformat()})","place":place})
        end_date=_to_date(end)
        if end_date:
            left,keys=_due_keys(f"project:{uid}|end|{end_date.isoformat()}",end_date,PROJECT_END_DAYS,today,True)
            text=f"Project '{title}' ended {days_text(left)} ({end_date.isoformat()}) and is not marked done" if left<0 else f"Project '{title}' ends {days_text(left)} ({end_date.isoformat()})"
            if keys:notices.append({"keys":keys,"kind":"project","date":end_date.isoformat(),"days_left":left,"message":text,"place":place})
    if not projects:return notices
    for task_id,project_id,task_title,due in cur.execute("SELECT id,project_id,title,due FROM ProjectTasks WHERE done=0 AND due<>''").fetchall():
        owner=projects.get(int(project_id))
        due_date=_to_date(due)
        if not owner or not due_date:continue
        uid,title=owner
        left,keys=_due_keys(f"task:{uid}:{int(task_id)}|{due_date.isoformat()}",due_date,TASK_DUE_DAYS,today,True)
        if not keys:continue
        task=_os_toast.clean_text(task_title,NAME_LIMIT) or "Task"
        verb="was due" if left<0 else "is due"
        notices.append({"keys":keys,"kind":"task","date":due_date.isoformat(),"days_left":left,"message":f"Task '{task}' in '{title}' {verb} {days_text(left)} ({due_date.isoformat()})","place":{"kind":"project","id":int(project_id),"name":title,"tab":"overview"}})
    notices.sort(key=lambda notice:(notice["date"],notice["message"]))
    return notices
def _retention_days():
    try:
        from Cores.Services import osint_privacy as _privacy
        return _privacy.settings()["retention_days_after_project"]
    except Exception:return None
def _holds_personal(workspace_id,target_ids,cache):
    if not target_ids:return False
    if workspace_id not in cache:cache[workspace_id]=_workspace_targets(workspace_id or None)
    try:from Cores.Services import osint_privacy as _privacy
    except Exception:return False
    wanted=set(target_ids)
    return any(str(row.get("id") or "") in wanted and _privacy.has_personal(row.get("profile")) for row in cache[workspace_id])
def _authorized_targets(cur,project_uid):
    if not common_db.table_cols(cur,"OsintAuthorizations"):return []
    return [str(row[0]) for row in cur.execute("SELECT target_id FROM OsintAuthorizations WHERE project_uid=?",(str(project_uid or ""),)).fetchall()]
def _retention_notices(cur,today):
    days=_retention_days()
    if days is None:return []
    notices=[];cache={}
    for project_id,uid,name,workspace_id,end in cur.execute("SELECT id,uid,name,workspace_id,end_date FROM Projects WHERE end_date IS NOT NULL AND end_date<>''").fetchall():
        end_date=_to_date(end)
        if not end_date:continue
        due_date=end_date+timedelta(days=days)
        left,keys=_due_keys(f"osint_retention:{uid}|{due_date.isoformat()}",due_date,RETENTION_DAYS,today,True)
        if not keys:continue
        targets=[str(row[0]) for row in cur.execute("SELECT ref FROM ProjectLinks WHERE project_id=? AND kind='target'",(int(project_id),)).fetchall()]+_authorized_targets(cur,uid)
        if not _holds_personal(str(workspace_id or ""),targets,cache):continue
        title=_os_toast.clean_text(name,NAME_LIMIT) or "Untitled project"
        text=f"OSINT personal data of project '{title}' passed its retention date {days_text(left)} ({due_date.isoformat()}). Erase it or keep it on purpose" if left<0 else f"OSINT personal data of project '{title}' reaches its retention date {days_text(left)} ({due_date.isoformat()}). Erase it when it is no longer needed"
        notices.append({"keys":keys,"kind":"osint_retention","date":due_date.isoformat(),"days_left":left,"message":text,"place":{"kind":"project","id":int(project_id),"name":title}})
    return notices
def _entry_text(stored):
    entries=stored if isinstance(stored,list) else [stored]
    for entry in entries:
        if isinstance(entry,dict) and not entry.get("masked"):
            value=entry.get("value")
            if isinstance(value,(list,tuple)):value=next((item for item in value if str(item or "").strip()),"")
            if str(value or "").strip():return str(value).strip()
    return ""
def _expiry_notices(today,targets=None):
    notices=[]
    for row in _workspace_targets() if targets is None else targets:
        if row.get("archived_at"):continue
        profile=row.get("profile") if isinstance(row.get("profile"),dict) else {}
        records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
        target_id=str(row.get("id") or "")
        profile_name=_os_toast.clean_text(row.get("name"),NAME_LIMIT) or "profile"
        for section,label_field,date_field,what in EXPIRY_SECTIONS:
            for record in records.get(section) or []:
                fields=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
                when=_to_date(_entry_text(fields.get(date_field)))
                if not when:continue
                record_id=str(record.get("id") or "")
                label=_os_toast.clean_text(_entry_text(fields.get(label_field)),NAME_LIMIT)
                left,keys=_due_keys(f"expiry:{target_id}:{section}:{record_id or label}|{when.isoformat()}",when,EXPIRY_DAYS,today,False)
                if not keys:continue
                named=f"{what} {label}" if label else what
                notices.append({"keys":keys,"kind":"expiry","date":when.isoformat(),"days_left":left,"message":f"{named} of '{profile_name}' expires {days_text(left)} ({when.isoformat()})","place":{"kind":"target","id":target_id,"name":profile_name}})
    notices.sort(key=lambda notice:(notice["date"],notice["message"]))
    return notices
def _workspace_targets(workspace_id=None):
    try:
        data=_doc_store.read_json(_workspaces.profile_targets_json_path(workspace_id),[])
        return [row for row in data if isinstance(row,dict)] if isinstance(data,list) else []
    except Exception:return []
def safe_label(text,targets=None):
    first=(str(text or "").strip().splitlines() or [""])[0]
    try:
        from Cores.Services import terminal_service as _terminal
        first=_terminal.stored_job_command(first)
    except Exception:pass
    first=_secret_keys.hide_values(first,_workspace_targets() if targets is None else targets)
    return _os_toast.clean_text(first,LABEL_LIMIT) or "command"
def _job_notices(cur,threshold,now):
    notices=[];since=now-timedelta(seconds=JOB_WINDOW_SECONDS);targets=None
    for key,label,command,state,code,started,ended in cur.execute("SELECT job_key,label,command,state,exit_code,started_at,ended_at FROM TerminalJobs WHERE ended_at IS NOT NULL AND (chain_id IS NULL OR chain_id='') AND state IN ('done','failed','killed') ORDER BY id DESC LIMIT 300").fetchall():
        start=_parse_ts(started);end=_parse_ts(ended)
        if not start or not end or end<since or end>now+timedelta(minutes=5):continue
        seconds=(end-start).total_seconds()
        if seconds<threshold:continue
        if targets is None:targets=_workspace_targets()
        shown=safe_label(label or command,targets)
        exit_text=f" (exit {code})" if code is not None and state!="killed" else ""
        notices.append({"keys":[f"job:{key}"],"kind":"job","date":end.isoformat(),"days_left":0,"message":f"Job {JOB_STATES[state]}{exit_text} after {duration_text(seconds)}: {shown}","place":{"kind":"jobs"},"level":"error" if state!="done" else "success"})
    for run_id,name,state,started,ended in cur.execute("SELECT run_id,chain_name,state,started_at,ended_at FROM ChainRuns WHERE ended_at IS NOT NULL ORDER BY id DESC LIMIT 100").fetchall():
        start=_parse_ts(started);end=_parse_ts(ended)
        if state not in CHAIN_STATES or not start or not end or end<since or end>now+timedelta(minutes=5):continue
        seconds=(end-start).total_seconds()
        if seconds<threshold:continue
        title=_os_toast.clean_text(name,NAME_LIMIT) or "Chain"
        notices.append({"keys":[f"chain:{run_id}"],"kind":"chain","date":end.isoformat(),"days_left":0,"message":f"Chain '{title}' {CHAIN_STATES[state]} after {duration_text(seconds)}","place":{"kind":"chain_run","id":str(run_id),"name":title},"level":"error" if state!="done" else "success"})
    notices.sort(key=lambda notice:notice["date"])
    return notices
def _fired(cur,keys,channel):
    found=set();keys=list(keys)
    for start in range(0,len(keys),400):
        part=keys[start:start+400]
        found|={row[0] for row in cur.execute("SELECT item_key FROM AlertMarks WHERE channel=? AND item_key IN ("+",".join("?"*len(part))+")",[channel]+part).fetchall()}
    return found
def _mark(cur,keys,channel,stamp):
    cur.executemany("INSERT OR REPLACE INTO AlertMarks(item_key,channel,fired_at) VALUES(?,?,?)",[(key,channel,stamp) for key in keys])
def _prune(cur,now):
    cur.execute("DELETE FROM AlertMarks WHERE fired_at<?",((now-timedelta(days=MARKS_KEEP_DAYS)).isoformat(),))
def _collect(cur,now,projects,jobs):
    settings=get_settings() if jobs else {"enabled":False,"threshold_seconds":THRESHOLD_DEFAULT}
    notices=_project_notices(cur,_today(now))+_retention_notices(cur,_today(now))+_expiry_notices(_today(now)) if projects else []
    if jobs and settings["enabled"]:notices+=_job_notices(cur,settings["threshold_seconds"],_utc_now(now))
    return notices
def _plural(count,word):return f"{count} {word}"+("" if count==1 else "s")
def _group_tasks(notices):
    groups={}
    for notice in notices:
        if notice["kind"]=="task":groups.setdefault(notice["place"]["id"],[]).append(notice)
    out=[];done=set()
    for notice in notices:
        group=groups.get(notice["place"]["id"]) if notice["kind"]=="task" else None
        if not group or len(group)<TASK_GROUP_MIN:
            out.append(notice);continue
        project_id=notice["place"]["id"]
        if project_id in done:continue
        done.add(project_id)
        overdue=sum(1 for item in group if item["days_left"]<0)
        due_soon=len(group)-overdue
        parts=([_plural(overdue,"task")+" overdue"] if overdue else [])+([_plural(due_soon,"task")+" due soon"] if due_soon else [])
        out.append({"keys":[key for item in group for key in item["keys"]],"kind":"task","date":min(item["date"] for item in group),"days_left":min(item["days_left"] for item in group),"message":f"Project '{notice['place']['name']}': "+" and ".join(parts),"place":notice["place"]})
    return out
def _public(notice):return {key:notice[key] for key in ("kind","date","days_left","message","place","level") if key in notice}
def due(channel="app",now=None,projects=True,jobs=True,mark=True):
    if channel not in CHANNELS:channel="app"
    try:
        if common_db.db_locked():return []
        moment=_utc_now(now)
        with _connection() as con:
            cur=con.cursor()
            notices=_collect(cur,now,projects,jobs)
            fired=_fired(cur,[key for notice in notices for key in notice["keys"]],channel)
            out=_group_tasks([notice for notice in notices if not set(notice["keys"])<=fired])[:MAX_NOTICES]
            if mark and out:
                _mark(cur,[key for notice in out for key in notice["keys"]],channel,moment.isoformat())
                _prune(cur,moment)
        return [_public(notice) for notice in out]
    except (common_db.DatabaseLocked,_db_driver.Error):
        return []
def kinds_label(notices):
    counts={}
    for notice in notices:
        kind=notice.get("kind") if notice.get("kind") in KIND_WORDS else "other"
        counts[kind]=counts.get(kind,0)+1
    return ", ".join(_plural(counts[kind],KIND_WORDS[kind]) for kind in KIND_WORDS if counts.get(kind))
def _publish_channels(notices):
    if not notices:return 0
    try:
        from Cores.Services import notify_channels as _channels
        return _channels.publish_alert(len(notices),kinds_label(notices))
    except Exception:return 0
def poll(focused=True,now=None,send=None):
    app=due("app",now)
    _publish_channels(app)
    os_on=_os_enabled()
    reminders=due("os",now,projects=True,jobs=False,mark=os_on)
    jobs=due("os",now,projects=False,jobs=True)
    outgoing=(reminders if os_on else [])+([] if focused or not os_on else jobs)
    sender=send or _os_toast.send_async
    for notice in outgoing:
        try:sender("LOYA NG",notice["message"])
        except Exception:pass
    return {"notices":app,"os_sent":len(outgoing)}
def notify_os(send,enabled,now=None):
    try:
        if not enabled:return 0
        sent=0
        for notice in due("os",now,projects=True,jobs=False):
            try:
                send("LOYA NG",notice["message"])
                sent+=1
            except Exception:pass
        return sent
    except Exception:return 0
