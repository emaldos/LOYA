from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
SEVERITIES=("critical","high","medium","low","info")
TIMELINE_LIMIT_MAX=500
RUNS_LIMIT_MAX=500
NOTES_MAX=200
def _text(value):return _model.text(value)
def _limit(value,default,maximum):
    try:value=int(value)
    except (TypeError,ValueError):value=default
    return max(1,min(maximum,value))
def _deadline(cur,report_id,title,status,meta):
    try:
        from Cores.Services import report_schedule as _schedule
        found=_schedule.next_deadline({"id":report_id,"title":title,"status":status,"meta":_store._loads(meta,{})})
        return _text(found.get("date")) if found else ""
    except Exception:return ""
def _findings(cur,report_id):
    counts={severity:0 for severity in SEVERITIES}
    for severity,count in cur.execute("SELECT severity,COUNT(*) FROM ReportFindings WHERE report_id=? GROUP BY severity",(int(report_id),)).fetchall():
        key=_text(severity).lower()
        counts[key if key in counts else "info"]+=int(count)
    return counts
def _report_rows(cur,link_rows):
    out=[]
    for link in link_rows:
        row=cur.execute("SELECT id,uid,title,status,meta,archived_at FROM Reports WHERE uid=?",(link["ref"],)).fetchone()
        if not row:
            out.append({"id":None,"uid":link["ref"],"title":link["label"] or link["ref"],"status":"","deadline":"","findings":{severity:0 for severity in SEVERITIES},"state":"missing"})
            continue
        out.append({"id":int(row[0]),"uid":row[1],"title":_text(row[2]) or "Untitled report","status":_text(row[3]) or "draft","deadline":_deadline(cur,row[0],row[2],row[3],row[4]),"findings":_findings(cur,row[0]),"state":"archived" if _text(row[5]) else "ok"})
    return out
def _target_rows(resolver,link_rows,default_target_id):
    out=[]
    for link in link_rows:
        found=resolver.lookup("target",link["ref"])
        if found is None:out.append({"target_id":link["ref"],"name":link["label"] or link["ref"],"engagement_status":"","live":False,"default":link["ref"]==default_target_id,"state":"missing"})
        else:out.append({"target_id":link["ref"],"name":found["label"],"engagement_status":found["extra"]["engagement_status"],"live":found["extra"]["live"],"default":link["ref"]==default_target_id,"state":found["state"]})
    return out
def _notes(cur,project,link_rows,target_ids):
    found={}
    for link in link_rows:
        if not link["ref"].isdigit():continue
        row=cur.execute("SELECT id,note_name,group_name,updated_at,archived_at FROM Notes WHERE id=?",(int(link["ref"]),)).fetchone()
        if row:found[int(row[0])]={"id":int(row[0]),"name":_text(row[1]),"group":_text(row[2]),"updated_at":_text(row[3]),"via":"link","state":"archived" if _text(row[4]) else "ok"}
        else:found[int(link["ref"])]={"id":int(link["ref"]),"name":link["label"],"group":"","updated_at":"","via":"link","state":"missing"}
    if target_ids:
        marks=",".join("?"*len(target_ids))
        for row in cur.execute(f"SELECT DISTINCT n.id,n.note_name,n.group_name,n.updated_at,n.archived_at FROM NoteTargets t JOIN Notes n ON n.id=t.note_id WHERE t.profile_id=? AND t.target_id IN ({marks})",[project["workspace_id"]]+list(target_ids)).fetchall():
            if int(row[0]) in found:continue
            found[int(row[0])]={"id":int(row[0]),"name":_text(row[1]),"group":_text(row[2]),"updated_at":_text(row[3]),"via":"target","state":"archived" if _text(row[4]) else "ok"}
    notes=sorted(found.values(),key=lambda note:note["updated_at"],reverse=True)
    return notes[:NOTES_MAX]
def _loot_count(cur,workspace_id,target_ids):
    if not target_ids:return 0
    marks=",".join("?"*len(target_ids))
    return int(cur.execute(f"SELECT COUNT(*) FROM TargetLoot WHERE profile_id=? AND target_id IN ({marks})",[workspace_id]+list(target_ids)).fetchone()[0])
def _evidence_uids(cur,project,link_rows):
    uids={row[0] for row in cur.execute("SELECT uid FROM ReportEvidence WHERE project_uid=?",(project["uid"],)).fetchall()}
    for link in link_rows:
        if cur.execute("SELECT 1 FROM ReportEvidence WHERE uid=?",(link["ref"],)).fetchone():uids.add(link["ref"])
    return uids
def _sessions(resolver,project,link_rows):
    out=[];seen=set()
    for link in link_rows:
        found=resolver.lookup("session",link["ref"])
        out.append({"id":link["ref"],"name":found["label"] if found else link["label"],"shell_id":found["extra"]["shell_id"] if found else "","linked":True,"state":found["state"] if found else "missing"})
        seen.add(link["ref"])
    for session_id,item in resolver.sessions().items():
        if session_id in seen or _text(item.get("project_uid"))!=project["uid"]:continue
        out.append({"id":session_id,"name":_text(item.get("name")) or "Session","shell_id":_text(item.get("shell_id")),"linked":False,"state":"ok"})
    return out
def overview(project_id):
    project=_store.get(project_id)
    with _store.connection() as con:
        cur=con.cursor()
        resolver=_store.Resolver(cur,project["workspace_id"])
        rows=_store._link_rows(cur,project["id"])
        by_kind={kind:[row for row in rows if row["kind"]==kind] for kind in _model.LINK_KINDS}
        targets=_target_rows(resolver,by_kind["target"],project["default_target_id"])
        target_ids=[target["target_id"] for target in targets if target["state"]!="missing"]
        reports=_report_rows(cur,by_kind["report"])
        for report in reports:report["default"]=report["uid"]==project["default_report_uid"]
        all_tasks=[_store._task_view(row) for row in cur.execute("SELECT "+",".join(_store.TASK_COLUMNS)+" FROM ProjectTasks WHERE project_id=? ORDER BY position,id",(project["id"],)).fetchall()]
        tasks_open=[task for task in all_tasks if not task["done"]]
        notes=_notes(cur,project,by_kind["note"],target_ids)
        loot_count=_loot_count(cur,project["workspace_id"],target_ids)
        evidence_count=len(_evidence_uids(cur,project,by_kind["evidence"]))
        sessions=_sessions(resolver,project,by_kind["session"])
        counts={kind:len(by_kind[kind]) for kind in _model.LINK_KINDS}
    hints=_hints(tasks_open)
    for task in tasks_open:task["hint"]=hints.get(int(task["id"]),"")
    return {"project":project,"targets":targets,"reports":reports,"findings_total":sum(sum(report["findings"].values()) for report in reports),"runs":runs(project["id"],10),"tasks_open":tasks_open,"tasks_phases":task_phases(all_tasks),"tasks_total":len(all_tasks),"tasks_done":sum(1 for task in all_tasks if task["done"]),"checklist_suggestion":_suggestion(project["id"]),"timer":_timer(project["id"]),"notes":notes,"loot_count":loot_count,"evidence_count":evidence_count,"sessions":sessions,"link_counts":counts}
def task_phases(tasks):
    groups={}
    for task in tasks:
        phase=task.get("phase") or ""
        group=groups.setdefault(phase,{"phase":phase,"label":_model.PHASE_LABELS.get(phase,phase.replace("_"," ").capitalize() or "Other"),"done":0,"total":0})
        group["total"]+=1
        if task.get("done"):group["done"]+=1
    order=list(_model.PHASES)+sorted(key for key in groups if key and key not in _model.PHASES)+[""]
    return [groups[phase] for phase in order if phase in groups]
def _hints(tasks):
    try:
        from Cores.Services.projects import templates as _templates
        return _templates.hints_for(tasks)
    except Exception:return {}
def _suggestion(project_id):
    try:
        from Cores.Services.projects import templates as _templates
        return _templates.suggestion(project_id)
    except Exception:return None
def _timer(project_id):
    try:
        from Cores.Services.projects import time_store as _time
        live=_time.running()
        return live if live and live["project_id"]==int(project_id) else None
    except Exception:return None
def _schedule_count(cur,uid):
    try:
        if not cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='RunSchedules'").fetchone():return 0,False
        return int(cur.execute("SELECT COUNT(*) FROM RunSchedules WHERE project_uid=? AND enabled=1",(uid,)).fetchone()[0]),True
    except Exception:return 0,False
def finalize_offer(project_id):
    project=_store.get(project_id)
    with _store.connection() as con:
        cur=con.cursor()
        reports=[report for report in _report_rows(cur,_store._link_rows(cur,project["id"],"report")) if report["state"]=="ok" and report["status"]!="final"]
        schedules,available=_schedule_count(cur,project["uid"])
    for report in reports:report["default"]=report["uid"]==project["default_report_uid"]
    if reports and not any(report["default"] for report in reports):reports[0]["default"]=True
    timer=_timer(project["id"])
    return {"project_id":project["id"],"status":project["status"],"reports":[{key:report[key] for key in ("id","uid","title","status","default")} for report in reports],"timer":timer,"schedules":schedules,"schedules_available":available,"offer":bool(reports or timer or schedules)}
def finalize_apply(project_id,payload=None):
    payload=payload if isinstance(payload,dict) else {}
    project=_store.get(project_id)
    wanted=[_text(uid) for uid in payload.get("reports") or [] if _text(uid)]
    linked={row["ref"] for row in _store.links(project["id"],"report")}
    from Cores.Services import reports_service as _reports
    finalized=[];failed=[]
    for uid in wanted:
        if uid not in linked:
            failed.append({"uid":uid,"error":"That report is not linked to this project."});continue
        try:
            report=_reports.get_report(uid)
            _reports.update_report(report["id"],{"status":"final"})
            finalized.append(uid)
        except Exception as error:failed.append({"uid":uid,"error":str(error)})
    stopped=[]
    if payload.get("stop_timer"):
        from Cores.Services.projects import time_store as _time
        stopped=_time.timer_stop(project["id"])["stopped"]
    paused=0
    if payload.get("pause_schedules"):
        from Cores.Services.projects import move as _move
        paused=_move._pause_schedules(project["uid"])
    return {"finalized":finalized,"failed":failed,"timer_stopped":bool(stopped),"schedules_paused":paused}
def _job_runs(cur,uid,limit,before):
    sql="SELECT job_key,command,state,exit_code,started_at,ended_at,profile,source,session_id,chain_name FROM TerminalJobs WHERE project_uid=?"
    params=[uid]
    if before:sql+=" AND started_at<?";params.append(before)
    sql+=" ORDER BY started_at DESC,id DESC LIMIT ?";params.append(limit)
    out=[]
    for row in cur.execute(sql,params).fetchall():
        out.append({"job_key":_text(row[0]),"command":_text(row[1]),"state":_text(row[2]),"exit_code":row[3],"started_at":_text(row[4]),"ended_at":_text(row[5]),"target_name":_text(row[6]),"source":_text(row[7]),"session_id":_text(row[8]),"chain_name":_text(row[9]),"kind":"job","run_id":""})
    return out
def _chain_runs(uid,limit,before):
    try:
        from Cores.Services import chain_history as _chain_history
        items=_chain_history.list_runs({"project_uid":uid,"limit":limit}).get("items") or []
    except Exception:return []
    out=[]
    for item in items:
        if not isinstance(item,dict) or _text(item.get("project_uid"))!=uid:continue
        started=_text(item.get("started_at"))
        if before and started>=before:continue
        out.append({"job_key":"","command":_text(item.get("chain_name")),"state":_text(item.get("state")),"exit_code":None,"started_at":started,"ended_at":_text(item.get("ended_at")),"target_name":_text(item.get("target")),"source":_text(item.get("source")),"session_id":"","chain_name":_text(item.get("chain_name")),"kind":"chain_run","run_id":_text(item.get("run_id"))})
    return out
def runs(project_id,limit=50,before=""):
    limit=_limit(limit,50,RUNS_LIMIT_MAX);before=_text(before)
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        items=_job_runs(cur,project["uid"],limit,before)
    items+=_chain_runs(project["uid"],limit,before)
    items.sort(key=lambda item:item["started_at"],reverse=True)
    return items[:limit]
def _event_items(cur,project_id,limit,before):
    sql="SELECT "+",".join(_store.EVENT_COLUMNS)+" FROM ProjectEvents WHERE project_id=?"
    params=[int(project_id)]
    if before:sql+=" AND ts<?";params.append(before)
    sql+=" ORDER BY ts DESC,id DESC LIMIT ?";params.append(limit)
    out=[]
    for row in cur.execute(sql,params).fetchall():
        event=dict(zip(_store.EVENT_COLUMNS,row));event.pop("project_id",None)
        out.append(event)
    return out
def _evidence_items(cur,uid,limit,before):
    sql="SELECT uid,title,kind,command,created_at FROM ReportEvidence WHERE project_uid=?"
    params=[uid]
    if before:sql+=" AND created_at<?";params.append(before)
    sql+=" ORDER BY created_at DESC,id DESC LIMIT ?";params.append(limit)
    return [{"ts":_text(row[4]),"kind":"evidence","title":_text(row[1]) or _text(row[3]) or "Evidence","detail":_text(row[2]),"ref_kind":"evidence","ref":_text(row[0]),"source":"terminal"} for row in cur.execute(sql,params).fetchall()]
def _run_item(run):
    detail=run["state"]+(f", exit {run['exit_code']}" if run["exit_code"] is not None else "")+(f", {run['target_name']}" if run["target_name"] else "")
    return {"ts":run["started_at"],"kind":"run","title":(run["command"] or run["chain_name"] or "Run")[:_model.EVENT_TITLE_MAX],"detail":detail,"ref_kind":"chain_run" if run["kind"]=="chain_run" else "job","ref":run["run_id"] or run["job_key"],"source":run["source"]}
def timeline(project_id,before="",limit=100,kinds=None):
    limit=_limit(limit,100,TIMELINE_LIMIT_MAX);before=_text(before)
    wanted={_text(kind).lower() for kind in kinds if _text(kind)} if isinstance(kinds,(list,tuple,set)) else ({_text(kinds).lower()} if _text(kinds) else set())
    def include(kind):return not wanted or kind in wanted
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        items=[item for item in _event_items(cur,project["id"],limit,before) if include(item["kind"])]
        if include("evidence"):items+=_evidence_items(cur,project["uid"],limit,before)
    if include("run"):items+=[_run_item(run) for run in runs(project["id"],limit,before)]
    items.sort(key=lambda item:item["ts"],reverse=True)
    return items[:limit]
