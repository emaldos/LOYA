from datetime import datetime,timezone
from Cores.Services.profiles import import_log as _import_log
from Cores.Services.profiles import model as _model
LIMIT_DEFAULT=6
LIMIT_MAX=20
JOBS_SCANNED=200
JOB_WINDOW_SECONDS=300
JOB_EARLY_SECONDS=5
CAST_PREFIX="Live cast: "
SKIPPED_FORMATS=(_import_log.BULK_FORMAT,)
def _norm(value):return (str(value) if value is not None else "").strip()
def _limit(raw):
    try:return max(1,min(int(raw or LIMIT_DEFAULT),LIMIT_MAX))
    except (TypeError,ValueError):return LIMIT_DEFAULT
def _stamp(raw):
    try:
        stamp=datetime.fromisoformat(_norm(raw).replace("Z","+00:00"))
        return (stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:return None
def cast_tool(meta):
    label=_norm(meta.get("label"))
    if not label.startswith(CAST_PREFIX):return ""
    from Cores.Services import terminal_cast as _terminal_cast
    name=label[len(CAST_PREFIX):].split(" (",1)[0].strip().lower()
    return next((tool for tool,spec in _terminal_cast.TOOLS.items() if spec["label"].lower()==name),"")
def unchecked_counts(row):
    profile=_model.ensure_profile(row)
    out={}
    def note(item):
        if isinstance(item,dict) and item.get("unchecked") and item.get("import_id"):out[item["import_id"]]=out.get(item["import_id"],0)+1
    for stored in list(profile["fields"].values())+list(profile["element_values"].values()):
        for entry in _import_log._entries(stored):note(entry)
    for records in profile["records"].values():
        for record in records or []:
            if not isinstance(record,dict):continue
            note(record)
            for stored in (record.get("fields") or {}).values():
                for entry in _import_log._entries(stored):note(entry)
    for entry in profile["ports"]:note(entry)
    return out
def _load_jobs():
    try:
        from Cores.Services import terminal_service as _terminal
        return _terminal.list_jobs(None,JOBS_SCANNED)
    except Exception:return []
def job_for(meta,tool,target_id,jobs):
    if not tool:return None
    from Cores.Services import terminal_cast as _terminal_cast
    landed=_stamp(meta.get("imported_at"))
    if landed is None:return None
    best=None
    for job in jobs or []:
        if not isinstance(job,dict) or job.get("state")!="done":continue
        bound=_norm((job.get("profile") or {}).get("target_id"))
        if bound and bound!=target_id:continue
        ended=_stamp(job.get("ended_at"))
        if ended is None or not -JOB_EARLY_SECONDS<=landed-ended<=JOB_WINDOW_SECONDS:continue
        if _terminal_cast.tool_of(job.get("command"))!=tool:continue
        gap=abs(landed-ended)
        if best is None or gap<best[0]:best=(gap,job)
    if best is None:return None
    job=best[1]
    return {"job_key":_norm(job.get("job_key")),"session_id":_norm(job.get("session_id")),"label":_norm(job.get("label"))[:120],"ended_at":_norm(job.get("ended_at"))}
def _state(meta,remaining,unchecked):
    if meta.get("undone_at"):return "undone"
    if not sum(remaining.values()):return "gone"
    return "review" if unchecked else "applied"
def recent(row,limit=LIMIT_DEFAULT,config=None,jobs=None):
    target_id=_norm(row.get("id"))
    metas=[meta for meta in _model.ensure_profile(row)["imports"] if isinstance(meta,dict) and meta.get("id") and _norm(meta.get("format")) not in SKIPPED_FORMATS]
    shown=list(reversed(metas))[:_limit(limit)]
    unchecked=unchecked_counts(row) if shown else {}
    casts=[cast_tool(meta) for meta in shown]
    if any(casts) and jobs is None:jobs=_load_jobs()
    items=[]
    for meta,tool in zip(shown,casts):
        rows=_import_log.collect(row,meta["id"],config)
        remaining=_import_log._counts(rows)
        blocked=_import_log.undo_block(meta,rows)
        waiting=int(unchecked.get(meta["id"],0))
        entry=_import_log._public_meta(meta)
        entry.update({"cast":bool(tool),"tool":tool,"remaining":remaining,"unchecked":waiting,"state":_state(meta,remaining,waiting),"can_undo":not blocked,"undo_note":blocked,"job":job_for(meta,tool,target_id,jobs)})
        items.append(entry)
    return {"target_id":target_id,"revision":row.get("revision") or 1,"items":items,"total":len(metas)}
