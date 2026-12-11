import json,threading,time,uuid
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
TOKEN_TTL_SECONDS=1800
TOKENS_MAX=8
NAMES_SHOWN=50
CONFLICT="conflict: This project was changed since the preview. Open the move dialog again."
_tokens={}
_tokens_lock=threading.Lock()
def _text(value):return _model.text(value)
def _remember(item):
    stamp=time.time()
    with _tokens_lock:
        for old in [key for key,value in _tokens.items() if stamp-value["at"]>TOKEN_TTL_SECONDS]:_tokens.pop(old,None)
        while len(_tokens)>=TOKENS_MAX:_tokens.pop(min(_tokens,key=lambda key:_tokens[key]["at"]),None)
        token=uuid.uuid4().hex
        item["at"]=stamp
        _tokens[token]=item
    return token
def _recall(token):
    with _tokens_lock:
        item=_tokens.get(_text(token))
        if item is None or time.time()-item["at"]>TOKEN_TTL_SECONDS:raise ValueError("This move preview has expired. Open the move dialog again.")
        return item
def _forget(token):
    with _tokens_lock:_tokens.pop(_text(token),None)
def _table_exists(cur,name):return cur.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None
def _names(items):return [item for item in items[:NAMES_SHOWN]]
def _plan(project_id,workspace_id,options):
    options=options if isinstance(options,dict) else {}
    copy_profiles=bool(options.get("copy_profiles"))
    workspace_id=_text(workspace_id)
    names=_store.workspace_names()
    if workspace_id not in names:raise ValueError("Pick a workspace that exists.")
    project=_store.get(project_id)
    if project["archived"]:raise ValueError(_store.ARCHIVED)
    if project["workspace_id"]==workspace_id:raise ValueError("The project is already in that workspace.")
    old=project["workspace_id"]
    with _store.connection() as con:
        cur=con.cursor()
        resolver=_store.Resolver(cur,old)
        target_links=_store._link_rows(cur,project["id"],"target")
        targets=[]
        for link in target_links:
            found=resolver.lookup("target",link["ref"])
            targets.append({"target_id":link["ref"],"name":(found or {}).get("label") or link["label"] or link["ref"],"missing":found is None})
        target_ids=[target["target_id"] for target in targets]
        direct_notes={row["ref"] for row in _store._link_rows(cur,project["id"],"note")}
        via_notes=[]
        if target_ids:
            marks=",".join("?"*len(target_ids))
            for note_id,name in cur.execute(f"SELECT DISTINCT n.id,n.note_name FROM NoteTargets t JOIN Notes n ON n.id=t.note_id WHERE t.profile_id=? AND t.target_id IN ({marks}) ORDER BY n.note_name COLLATE NOCASE",[old]+target_ids).fetchall():
                if str(note_id) not in direct_notes:via_notes.append(_text(name) or f"Note {note_id}")
        loot=0
        if target_ids and _table_exists(cur,"TargetLoot"):loot=int(cur.execute(f"SELECT COUNT(*) FROM TargetLoot WHERE profile_id=? AND target_id IN ({','.join('?'*len(target_ids))})",[old]+target_ids).fetchone()[0])
        report_rows=0;report_names=[]
        for link in _store._link_rows(cur,project["id"],"report"):
            row=cur.execute("SELECT id,title FROM Reports WHERE uid=?",(link["ref"],)).fetchone()
            if not row or not _table_exists(cur,"ReportTargets"):continue
            count=int(cur.execute("SELECT COUNT(*) FROM ReportTargets WHERE report_id=? AND profile_id=?",(int(row[0]),old)).fetchone()[0])
            if count:report_rows+=count;report_names.append(_text(row[1]) or "Untitled report")
        schedules=0
        if _table_exists(cur,"RunSchedules"):
            try:schedules=int(cur.execute("SELECT COUNT(*) FROM RunSchedules WHERE project_uid=? AND enabled=1",(project["uid"],)).fetchone()[0])
            except Exception:schedules=0
        final_name=_store._free_name(cur,workspace_id,project["name"],"moved")
    sessions=[_text(item.get("name")) or "Session" for item in _store.saved_sessions() if _text(item.get("project_uid"))==project["uid"] and _text(item.get("project_target_id"))]
    live=[target for target in targets if not target["missing"]]
    dropped_targets=[] if copy_profiles else [target["name"] for target in targets]
    if copy_profiles:dropped_targets=[target["name"] for target in targets if target["missing"]]
    default_cleared=bool(project["default_target_id"]) and not copy_profiles
    preview={"project":{"id":project["id"],"uid":project["uid"],"name":project["name"],"revision":project["revision"],"final_name":final_name,"renamed":final_name!=project["name"]},"from":{"id":old,"name":names.get(old,"")},"to":{"id":workspace_id,"name":names.get(workspace_id,"")},"copy_profiles":copy_profiles,"targets":{"count":len(targets),"names":_names([target["name"] for target in targets]),"copied":len(live) if copy_profiles else 0},"dropped_targets":{"count":len(dropped_targets),"names":_names(dropped_targets)},"default_target_cleared":default_cleared,"default_target":next((target["name"] for target in targets if target["target_id"]==project["default_target_id"]),""),"sessions":{"count":len(sessions),"names":_names(sessions)},"notes_via_targets":{"count":len(via_notes),"names":_names(via_notes)},"report_target_rows":{"count":report_rows,"reports":_names(report_names)},"loot_left":loot,"schedules_paused":schedules,"moves_with":["scope rules","tasks","time entries","element values","tags","timeline","reports, notes, chains and evidence links"]}
    preview["drops_anything"]=bool(dropped_targets or default_cleared or sessions or via_notes or report_rows or loot or schedules)
    return project,preview,live
def move_preview(project_id,workspace_id,options=None):
    project,preview,_live=_plan(project_id,workspace_id,options)
    preview["token"]=_remember({"project_id":project["id"],"workspace_id":preview["to"]["id"],"options":dict(options or {}),"revision":project["revision"]})
    return preview
def _copy_profiles(old,new,targets):
    if not targets:return {}
    from Cores.Services import targets_service as _targets
    from Cores.Services.profiles import transfer as _profile_transfer
    source=_targets.Store(old)
    wanted={target["target_id"] for target in targets}
    rows=[row for row in source.targets if _text(row.get("id")) in wanted]
    if not rows:return {}
    document=_profile_transfer.build_document(rows,None,include_secret_values=True)
    destination=_targets.Store(new)
    preview=_profile_transfer.preview_parsed(_profile_transfer.parse_text(json.dumps(document,ensure_ascii=False)),destination,"Project move")
    _profile_transfer.apply(preview["plan_id"],{str(item["index"]):"Merge" for item in preview["dups"]},destination)
    fresh=_targets.Store(new)
    by_name={}
    for row in fresh.targets:by_name.setdefault(_text(row.get("name")).lower(),_text(row.get("id")))
    names={_text(row.get("id")):_text(row.get("name")).lower() for row in rows}
    return {target_id:by_name[name] for target_id,name in names.items() if name in by_name}
def _pause_schedules(uid):
    try:
        from Cores.Services import run_schedules as _schedules
        pause=getattr(_schedules,"pause_project",None)
        if not callable(pause):return 0
        result=pause(uid)
        return int(result.get("paused") or 0) if isinstance(result,dict) else int(result or 0)
    except Exception:return 0
def move_apply(token,revision=None,confirm=""):
    plan=_recall(token)
    project,preview,live=_plan(plan["project_id"],plan["workspace_id"],plan["options"])
    expected=plan["revision"] if revision in (None,"") else revision
    try:expected=int(expected)
    except (TypeError,ValueError):raise ValueError("Invalid revision.") from None
    if expected!=int(project["revision"]) or int(plan["revision"])!=int(project["revision"]):raise ValueError(CONFLICT)
    if preview["drops_anything"] and _text(confirm).lower()!=project["name"].lower():raise ValueError("Type the project name to confirm the move.")
    old=project["workspace_id"];new=plan["workspace_id"]
    mapping=_copy_profiles(old,new,live) if preview["copy_profiles"] else {}
    stamp=_store.now()
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        current=_store._row(cur,project["id"])
        if int(current["revision"] or 1)!=int(project["revision"]):raise ValueError(CONFLICT)
        final_name=_store._free_name(cur,new,current["name"],"moved")
        links=_store._link_rows(cur,project["id"],"target")
        cur.execute("DELETE FROM ProjectLinks WHERE project_id=? AND kind='target'",(project["id"],))
        kept=0
        for link in links:
            ref=mapping.get(link["ref"])
            if not ref:continue
            cur.execute("INSERT OR IGNORE INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,?,?,?,?,?,?)",(project["id"],"target",ref,link["label"],link["position"],link["linked_at"],link["linked_by"]))
            kept+=cur.rowcount
        default_target=mapping.get(current["default_target_id"],"")
        _store._bump(cur,project["id"],["workspace_id=?","name=?","default_target_id=?","last_used_at=?"],[new,final_name,default_target,stamp])
        detail=f"{kept} target link(s) kept, {len(links)-kept} dropped, {preview['loot_left']} Loot item(s) left in {preview['from']['name'] or old}"
        _store._event(cur,project["id"],"moved",f"Moved from workspace {preview['from']['name'] or old} to {preview['to']['name'] or new}"[:_model.EVENT_TITLE_MAX],detail,"workspace",new,"user")
    paused=_pause_schedules(project["uid"]) if preview["schedules_paused"] else 0
    _forget(token)
    return {"project":_store.get(project["id"]),"kept_targets":kept,"dropped_targets":len(links)-kept,"copied_profiles":len(mapping),"schedules_paused":paused,"workspace_id":new}
