import json
from datetime import date,datetime,timedelta,timezone
from Cores import common_db as _common_db
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
KINDS=("project_start","project_end","milestone","window","schedule","authorization","retention")
KIND_LABELS={"project_start":"Project start","project_end":"Project end","milestone":"Report milestone","window":"Test window","schedule":"Scheduled run","authorization":"OSINT authorization ends","retention":"OSINT retention date"}
WINDOW_DAYS=("mon","tue","wed","thu","fri","sat","sun")
RANGE_DAYS_MAX=400
ITEMS_MAX=2000
BACK_DAYS=31
AHEAD_DAYS=92
TITLE_MAX=200
def _text(value):return _model.text(value)
def _day(value):
    try:return date.fromisoformat(_text(value)[:10])
    except ValueError:return None
def _tz(value):
    try:return max(-900,min(900,int(value or 0)))
    except (TypeError,ValueError):return 0
def clean_range(start="",end="",today=None):
    today=today or date.today()
    first=_day(start) or today-timedelta(days=BACK_DAYS)
    last=_day(end) or first+timedelta(days=BACK_DAYS+AHEAD_DAYS)
    if last<first:first,last=last,first
    if (last-first).days>RANGE_DAYS_MAX:last=first+timedelta(days=RANGE_DAYS_MAX)
    return first,last
def _reminder_days(kind):
    try:from Cores.Services import alerts_service as _alerts
    except Exception:return []
    return list({"project_start":_alerts.PROJECT_START_DAYS,"project_end":_alerts.PROJECT_END_DAYS,"retention":_alerts.RETENTION_DAYS}.get(kind,()))
def _retention_days():
    try:
        from Cores.Services import alerts_service as _alerts
        return _alerts._retention_days()
    except Exception:return None
def _project_chip(project):return {"id":int(project["id"]),"uid":project["uid"],"name":project["name"],"color":project["color"] if project["color"] in _model.COLORS else "blue"}
def _item(kind,ref,day,title,project=None,end_day=None,time="",detail="",reminders=None,done=False,open_target=None):
    owner=_project_chip(project) if project else None
    target=open_target or ({"kind":"project","project_id":owner["id"],"tab":"overview"} if owner else {"kind":"none"})
    return {"id":f"{kind}:{ref}:{day.isoformat()}","kind":kind,"kind_label":KIND_LABELS[kind],"date":day.isoformat(),"end_date":(end_day or day).isoformat(),"time":time,"title":" ".join(_text(title).split())[:TITLE_MAX],"detail":" ".join(_text(detail).split())[:TITLE_MAX],"project":owner,"reminders":list(_reminder_days(kind) if reminders is None else reminders),"done":bool(done),"open":target}
def _overlaps(first,last,day,end_day=None):return day<=last and (end_day or day)>=first
def _projects(cur,all_workspaces):
    active=_store.active_workspace_id()
    rows=[dict(zip(_store.PROJECT_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(_store.PROJECT_COLUMNS)+" FROM Projects WHERE archived_at IS NULL OR archived_at=''").fetchall()]
    return [row for row in rows if all_workspaces or row["workspace_id"]==active]
def _project_items(projects,first,last):
    out=[]
    for project in projects:
        done=project["status"]=="done"
        start=_day(project["start_date"]);end=_day(project["end_date"])
        if start and _overlaps(first,last,start):out.append(_item("project_start",project["uid"],start,project["name"]+" starts",project,done=done,reminders=_reminder_days("project_start") if project["status"]=="planned" else []))
        if end and _overlaps(first,last,end):out.append(_item("project_end",project["uid"],end,project["name"]+" ends",project,done=done,reminders=[] if done else None))
    return out
def _milestone_items(cur,by_uid,scoped_uids,first,last):
    if not _common_db.table_cols(cur,"Reports"):return []
    try:from Cores.Services import report_schedule as _schedule
    except Exception:return []
    archived="archived_at" in _common_db.table_cols(cur,"Reports")
    owners={row[0]:row[1] for row in cur.execute("SELECT l.ref,p.uid FROM ProjectLinks l JOIN Projects p ON p.id=l.project_id WHERE l.kind='report'").fetchall()}
    out=[]
    for report_id,uid,title,status,meta in cur.execute("SELECT id,uid,title,status,meta FROM Reports"+(" WHERE archived_at IS NULL OR archived_at=''" if archived else "")).fetchall():
        owner_uid=owners.get(uid)
        if owner_uid and owner_uid not in scoped_uids:continue
        try:data=json.loads(meta or "{}")
        except ValueError:data={}
        for milestone in _schedule.normalize((data if isinstance(data,dict) else {}).get("schedule"))["milestones"]:
            day=_day(milestone["date"])
            if not day or not _overlaps(first,last,day):continue
            done=milestone["done"] or status=="final"
            out.append(_item("milestone",f"{int(report_id)}:{milestone['id']}",day,milestone["label"],by_uid.get(owner_uid),time=milestone["time"],detail=title or "Untitled report",reminders=[] if done else [entry["days_before"] for entry in milestone["remind"]],done=done,open_target={"kind":"report","report_id":int(report_id)}))
    return out
def window_spans(days,valid_from,valid_to,first,last):
    wanted={WINDOW_DAYS.index(name) for name in days if name in WINDOW_DAYS} or set(range(7))
    begin=max(first,valid_from) if valid_from else first
    finish=min(last,valid_to) if valid_to else last
    spans=[];cursor=begin
    while cursor<=finish:
        if cursor.weekday() in wanted:
            if spans and spans[-1][1]==cursor-timedelta(days=1):spans[-1][1]=cursor
            else:spans.append([cursor,cursor])
        cursor+=timedelta(days=1)
    return [(start,end) for start,end in spans]
def _window_items(cur,by_uid,first,last):
    if not _common_db.table_cols(cur,"ScopeWindows"):return []
    out=[]
    for window_id,owner_ref,days,start_time,end_time,valid_from,valid_to,note in cur.execute("SELECT id,owner_ref,days,start_time,end_time,valid_from,valid_to,note FROM ScopeWindows WHERE owner_kind='project' ORDER BY id").fetchall():
        project=by_uid.get(owner_ref)
        if not project or project["status"]=="done":continue
        try:names=json.loads(days or "[]")
        except ValueError:names=[]
        begin=_day(valid_from) or _day(project["start_date"]);finish=_day(valid_to) or _day(project["end_date"])
        hours=f"{start_time} to {end_time}" if start_time and end_time else "all day"
        for start,end in window_spans(names if isinstance(names,list) else [],begin,finish,first,last):
            out.append(_item("window",int(window_id),start,"Test window "+hours,project,end_day=end,time=start_time or "",detail=note or "",reminders=[],open_target={"kind":"project","project_id":int(project["id"]),"tab":"details"}))
    return out
def _schedule_items(cur,by_uid,all_workspaces,first,last,tz_offset):
    if not _common_db.table_cols(cur,"RunSchedules"):return []
    active=_store.active_workspace_id()
    out=[]
    for schedule_id,name,kind,project_uid,workspace_id,next_run_at in cur.execute("SELECT id,name,kind,project_uid,workspace_id,next_run_at FROM RunSchedules WHERE enabled=1 AND next_run_at<>''").fetchall():
        if not all_workspaces and workspace_id!=active:continue
        try:moment=datetime.fromisoformat(_text(next_run_at).replace("Z","+00:00"))
        except ValueError:continue
        if not moment.tzinfo:moment=moment.replace(tzinfo=timezone.utc)
        local=moment.astimezone(timezone.utc)-timedelta(minutes=tz_offset)
        if not _overlaps(first,last,local.date()):continue
        project=by_uid.get(project_uid)
        out.append(_item("schedule",int(schedule_id),local.date(),name or "Scheduled run",project,time=local.strftime("%H:%M"),detail="Next run of this "+(kind if kind in ("chain","command","rescan") else "scheduled")+" schedule",reminders=[],open_target={"kind":"schedule","schedule_id":int(schedule_id),"project_id":int(project["id"]) if project else None}))
    return out
def _target_names(projects):
    names={}
    for workspace_id in {project["workspace_id"] for project in projects}:
        for row in _store.workspace_targets(workspace_id):names[(workspace_id,_text(row.get("id")))]=_text(row.get("name")) or _text(row.get("ip")) or "Target"
    return names
def _osint_items(cur,projects,by_uid,first,last):
    if not _common_db.table_cols(cur,"OsintAuthorizations"):return []
    rows=cur.execute("SELECT workspace_id,target_id,project_uid,reference,valid_until FROM OsintAuthorizations").fetchall()
    if not rows:return []
    names=_target_names(projects)
    out=[];holders=set()
    for workspace_id,target_id,project_uid,reference,valid_until in rows:
        project=by_uid.get(project_uid)
        if not project:continue
        holders.add(project_uid)
        day=_day(valid_until)
        if day and _overlaps(first,last,day):out.append(_item("authorization",f"{workspace_id}:{target_id}",day,"OSINT authorization ends: "+names.get((workspace_id,_text(target_id)),"Target"),project,detail=reference or "",reminders=[],open_target={"kind":"target","target_id":_text(target_id),"project_id":int(project["id"])}))
    days=_retention_days()
    if days is None:return out
    for uid in sorted(holders):
        project=by_uid[uid]
        end=_day(project["end_date"])
        if not end:continue
        due=end+timedelta(days=int(days))
        if _overlaps(first,last,due):out.append(_item("retention",uid,due,"OSINT retention date: "+project["name"],project,detail=f"{int(days)} days after the project end"))
    return out
def items(start="",end="",all_workspaces=False,tz_offset=0,today=None):
    today=today or date.today()
    first,last=clean_range(start,end,today)
    with _store.connection() as con:
        cur=con.cursor()
        projects=_projects(cur,bool(all_workspaces))
        by_uid={project["uid"]:project for project in projects}
        found=_project_items(projects,first,last)
        for collect in (lambda:_milestone_items(cur,by_uid,set(by_uid),first,last),lambda:_window_items(cur,by_uid,first,last),lambda:_schedule_items(cur,by_uid,bool(all_workspaces),first,last,_tz(tz_offset)),lambda:_osint_items(cur,projects,by_uid,first,last)):
            try:found+=collect()
            except Exception:continue
    found.sort(key=lambda item:(item["date"],item["time"] or "99:99",KINDS.index(item["kind"]),item["title"].lower()))
    counts={kind:sum(1 for item in found if item["kind"]==kind) for kind in KINDS}
    return {"start":first.isoformat(),"end":last.isoformat(),"today":today.isoformat(),"kinds":[{"id":kind,"label":KIND_LABELS[kind],"count":counts[kind]} for kind in KINDS],"items":found[:ITEMS_MAX],"truncated":len(found)>ITEMS_MAX}
