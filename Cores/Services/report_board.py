from datetime import datetime
from Cores.Services import event_triggers as _event_triggers
from Cores.Services import reports_service as _reports
from Cores.Services import report_workflow as _workflow
CARD_LIMIT=5000
MOVE_LIMIT=500
TARGETS_PER_CARD=12
TAGS_PER_CARD=12
AUDIT_UIDS=20
UNTITLED_FINDING="Untitled finding"
UNTITLED_REPORT="Untitled report"
def _project_uid(filters):
    value=filters.get("project_uid") if isinstance(filters,dict) else ""
    if value in (None,""):return ""
    text=str(value) if isinstance(value,str) else ""
    if not _reports._UID_RX.match(text):raise ValueError("Unknown project.")
    return text
def _actor():
    try:
        from Cores.Services import settings_service as _settings
        return _workflow._text(_settings.get_operator_name(),_workflow.ACTOR_MAX) or "Operator"
    except Exception:return "Operator"
def _origin(options):
    value=options.get("source")
    if value is None:return "user"
    if not isinstance(value,str) or value.lower() not in _workflow.MOVE_SOURCES:raise ValueError("Unknown move source.")
    return value.lower()
def _target_names(cur):
    names={}
    for finding_id,name in cur.execute("SELECT ft.finding_id,t.name FROM ReportFindingTargets ft JOIN ReportFindings f ON f.id=ft.finding_id JOIN ReportTargets t ON t.report_id=f.report_id AND t.uid=ft.report_target_uid ORDER BY ft.finding_id,ft.position,ft.id"):
        if name:names.setdefault(int(finding_id),[]).append(str(name))
    return names
def _card_targets(linked,affected):
    out=[];seen=set()
    for name in list(linked)+[str(row.get("name") or row.get("value") or "") for row in affected if isinstance(row,dict)]:
        label=" ".join(name.split())[:200]
        if not label or label.lower() in seen:continue
        seen.add(label.lower());out.append(label)
        if len(out)>=TARGETS_PER_CARD:break
    return out
def _last_move(entries):
    if not entries:return None
    last=entries[-1]
    return {"at":last["at"],"by":last["by"],"from":last["from"],"to":last["to"],"action":last["action"],"count":last["count"]}
def _card(row,report,linked):
    data=_reports._json_obj(row[8])
    status=_reports._status(row[7],strict=False)
    retest=data.get("retest_status") if data.get("retest_status") in _reports.RETEST_RESULTS else ""
    evidence=data.get("evidence") if isinstance(data.get("evidence"),list) else []
    retest_evidence=data.get("retest_evidence") if isinstance(data.get("retest_evidence"),list) else []
    affected=data.get("affected") if isinstance(data.get("affected"),list) else []
    tags=[str(tag)[:80] for tag in (data.get("tags") if isinstance(data.get("tags"),list) else []) if isinstance(tag,str)][:TAGS_PER_CARD]
    entries=_workflow.history(data.get("workflow_history"))
    state={"status":status,"workflow_stage":data.get("workflow_stage"),"retest_status":retest,"retest_of":data.get("retest_of")}
    return {"id":int(row[0]),"uid":row[2] or "","report_id":report["id"],"report_title":report["title"],"report_status":report["status"],"project_uid":report["project"]["uid"] if report["project"] else "",
        "title":row[3] or UNTITLED_FINDING,"severity":_reports._sev(row[4],strict=False),"cvss_score":float(row[6]) if row[6] is not None else None,"cvss_vector":bool(row[5]),"status":status,"accepted":status=="accepted",
        "column":_workflow.column_of(state,report["status"]),"retest_status":retest,"retest_date":str(data.get("retest_date") or "")[:10] if isinstance(data.get("retest_date"),str) else "","is_retest":bool(data.get("retest_of")),
        "targets":_card_targets(linked,affected),"tags":tags,"evidence_count":len(evidence)+len(retest_evidence),"created_at":row[9] or "","updated_at":row[10] or "","last_move":_last_move(entries),"moves":len(entries),"found_by":_workflow.found_by(data.get("found_by")),"merged":len(_workflow.merged_from(data.get("merged_from")))}
def _reports_of(cur,projects,project_uid):
    out={}
    for row in cur.execute("SELECT id,uid,title,status FROM Reports WHERE archived_at IS NULL OR archived_at='' ORDER BY title COLLATE NOCASE,id"):
        chip=_reports._project_chip(projects.get(row[1]))
        if project_uid and (not chip or chip["uid"]!=project_uid):continue
        out[int(row[0])]={"id":int(row[0]),"uid":row[1],"title":row[2] or UNTITLED_REPORT,"status":row[3] if row[3] in _reports.REPORT_STATUSES else "draft","project":chip}
    return out
def board(filters=None):
    if filters is not None and not isinstance(filters,dict):raise ValueError("Invalid board filter.")
    project_uid=_project_uid(filters or {})
    projects=_reports._report_projects()
    with _reports._db() as con:
        cur=con.cursor()
        reports=_reports_of(cur,projects,project_uid)
        names=_target_names(cur) if reports else {}
        cards=[]
        for row in cur.execute("SELECT f.id,f.report_id,f.uid,f.title,f.severity,f.cvss_vector,f.cvss_score,f.status,f.data,f.created_at,f.updated_at FROM ReportFindings f JOIN Reports r ON r.id=f.report_id WHERE r.archived_at IS NULL OR r.archived_at='' ORDER BY f.updated_at DESC,f.id DESC"):
            report=reports.get(int(row[1]))
            if not report:continue
            cards.append(_card(row,report,names.get(int(row[0]),[])))
    total=len(cards)
    chips={}
    for report in reports.values():
        if report["project"]:chips[report["project"]["uid"]]=report["project"]
    counts={key:0 for key in _workflow.COLUMNS}
    for card in cards:counts[card["column"]]+=1
    return {"columns":[{"id":key,"label":_workflow.COLUMN_LABELS[key]} for key in _workflow.COLUMNS],"transitions":{key:list(value) for key,value in _workflow.TRANSITIONS.items()},"reopen_results":list(_workflow.REOPEN_RESULTS),
        "cards":cards[:CARD_LIMIT],"total":total,"truncated":total>CARD_LIMIT,"counts":counts,"reports":sorted(reports.values(),key=lambda report:(report["title"].lower(),report["id"])),
        "projects":sorted(chips.values(),key=lambda chip:(chip["name"].lower(),chip["uid"])),"project_uid":project_uid}
def _move_ids(finding_ids):
    if isinstance(finding_ids,bool) or not isinstance(finding_ids,(list,tuple,int)):raise ValueError("Choose the findings to move.")
    out=[]
    for value in finding_ids if isinstance(finding_ids,(list,tuple)) else [finding_ids]:
        if isinstance(value,bool) or not isinstance(value,int) or value<=0:raise ValueError("Invalid finding.")
        if value not in out:out.append(value)
    if not out:raise ValueError("Choose the findings to move.")
    if len(out)>MOVE_LIMIT:raise ValueError(f"Move at most {MOVE_LIMIT} findings at once.")
    return out
def _report_heads(cur,report_ids):
    heads={}
    for report_id in report_ids:
        row=cur.execute("SELECT uid,status,archived_at FROM Reports WHERE id=?",(report_id,)).fetchone()
        if row:heads[report_id]={"uid":row[0] or "","status":row[1] if row[1] in _reports.REPORT_STATUSES else "draft","archived":bool(row[2])}
    return heads
def _audit(moved,target):
    if not moved:return
    try:
        from Cores.Services import security_service as _security
        uids=[item["uid"] for item in moved]
        extra=len(uids)-AUDIT_UIDS
        reports=sorted({item["report_uid"] for item in moved})
        detail=f"{len(moved)} finding{'' if len(moved)==1 else 's'} to {target}; findings {', '.join(uids[:AUDIT_UIDS])}{f' and {extra} more' if extra>0 else ''}; reports {', '.join(reports[:AUDIT_UIDS])}"
        _security.log_audit_event("finding_board_move",detail,True)
    except Exception:pass
def move(finding_ids,column,options=None):
    if options is not None and not isinstance(options,dict):raise ValueError("Invalid move options.")
    options=options or {}
    ids=_move_ids(finding_ids)
    target=_workflow.column(column)
    origin=_origin(options)
    wanted=options.get("result")
    if wanted not in (None,"") and not isinstance(wanted,str):raise ValueError("Invalid retest result.")
    stamp=_reports._now();today=datetime.now().strftime("%Y-%m-%d");actor=_actor()
    moved=[];skipped=[]
    with _reports._db() as con:
        cur=con.cursor()
        findings=[]
        for finding_id in ids:
            try:findings.append(_reports._finding_by_id(cur,finding_id))
            except ValueError:skipped.append({"id":finding_id,"reason":"Finding not found."})
        heads=_report_heads(cur,{finding["report_id"] for finding in findings})
        touched=set()
        for finding in findings:
            head=heads.get(finding["report_id"])
            if not head or head["archived"]:
                skipped.append({"id":finding["id"],"reason":"The report is archived."});continue
            source=_workflow.column_of(finding,head["status"])
            if not _workflow.allowed(source,target):
                skipped.append({"id":finding["id"],"reason":_workflow.refusal(source,target)});continue
            try:result=_workflow.reopen_result(wanted,source,target)
            except ValueError as error:
                skipped.append({"id":finding["id"],"reason":str(error)});continue
            _reports._apply_finding_patch(finding,_workflow.move_patch(source,target,result,today))
            _workflow.record(finding,source,target,actor,origin,stamp,result if target=="reported" else "")
            cur.execute("UPDATE ReportFindings SET status=?,data=?,updated_at=? WHERE id=?",(finding["status"],_reports._finding_data(finding),stamp,finding["id"]))
            touched.add(finding["report_id"])
            moved.append({"id":finding["id"],"uid":finding["uid"],"report_id":finding["report_id"],"report_uid":head["uid"],"from":source,"to":target,"status":finding["status"],"retest_status":finding["retest_status"],"retest_date":finding["retest_date"],"updated_at":stamp,"last_move":_last_move(finding["workflow_history"]),"moves":len(finding["workflow_history"])})
        if not moved and skipped:raise ValueError(skipped[0]["reason"] if len(skipped)==1 else f"None of the {len(skipped)} findings can move to {_workflow.COLUMN_LABELS[target]}. {skipped[0]['reason']}")
        for report_id in touched:_reports._touch(cur,report_id,stamp)
    _audit(moved,target)
    _event_triggers.findings_moved(moved)
    return {"column":target,"moved":moved,"skipped":skipped}
def history(finding_id):
    with _reports._db() as con:finding=_reports._finding_by_id(con.cursor(),finding_id)
    return {"id":finding["id"],"entries":finding["workflow_history"]}
