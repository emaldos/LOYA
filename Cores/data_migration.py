import json,os,threading,time
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
STEP=1
STEP_NAME="Data model clean up for 4.0"
TABLES=("CREATE TABLE IF NOT EXISTS DataModelSteps(step INTEGER PRIMARY KEY,name TEXT NOT NULL,applied_at TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '{}')",)
STATE_FOLDER=".data_migration"
JOURNAL_NAME="journal.json"
HOLD_NAME="hold.json"
LAST_NAME="last.json"
MAX_ATTEMPTS=3
STAGES=("targets_file","targets_rows","notes_content")
LEGACY_TARGETS_NAME="Targes.json"
TARGETS_NAME="Targets.json"
DEFAULT_WORKSPACE="default"
_LOCK=threading.RLock()
class MigrationError(RuntimeError):pass
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def state_folder():
    folder=os.path.join(_common_db.data_dir(),STATE_FOLDER)
    os.makedirs(folder,mode=0o700,exist_ok=True)
    return folder
def _state_path(name):return os.path.join(state_folder(),name)
def _read_state(name):
    try:
        with open(_state_path(name),"r",encoding="utf-8") as handle:value=json.load(handle)
        return value if isinstance(value,dict) else None
    except (OSError,ValueError):return None
def _write_state(name,value):
    path=_state_path(name)
    temporary=f"{path}.{os.getpid()}.tmp"
    with open(temporary,"w",encoding="utf-8") as handle:
        handle.write(json.dumps(value,ensure_ascii=False,indent=1))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary,path)
def _remove_state(name):
    try:os.remove(_state_path(name))
    except FileNotFoundError:pass
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _log(tag,message):
    try:
        from Cores.Update import backup_restore as _backup
        _backup._log_update(tag,message)
    except Exception:pass
def _ensure_table(con):
    for sql in TABLES:con.execute(sql)
def _unavailable():return _common_db.is_locked() or _common_db.at_rest_locked()
def step_done(con=None):
    own=con is None
    con=con or _common_db.connect(timeout=10)
    try:
        _ensure_table(con)
        if own:con.commit()
        return con.execute("SELECT 1 FROM DataModelSteps WHERE step=?",(STEP,)).fetchone() is not None
    finally:
        if own:con.close()
def _record_step(detail):
    with _common_db.connection(timeout=10) as con:
        _ensure_table(con)
        con.execute("INSERT INTO DataModelSteps(step,name,applied_at,detail) VALUES(?,?,?,?) ON CONFLICT(step) DO UPDATE SET applied_at=excluded.applied_at,detail=excluded.detail",(STEP,STEP_NAME,_now(),json.dumps(detail,ensure_ascii=False)))
def _data_path(*parts):return os.path.join(_common_db.data_dir(),*parts)
def _workspaces():
    from Cores import target_profiles as _profiles
    found=_doc_store.read_json(_profiles._profiles_index_path(),None)
    ids=[str(row.get("id")).strip() for row in found if isinstance(row,dict) and str(row.get("id") or "").strip()] if isinstance(found,list) else []
    return ids or [DEFAULT_WORKSPACE]
def _old_values(values):
    if values is None:return False
    if not isinstance(values,dict):return True
    return any(not isinstance(value,dict) or "priority" not in value for value in values.values())
def _workspace_shape(workspace):
    from Cores import target_profiles as _profiles
    from Cores.Services.profiles import migrate as _migrate
    rows=_doc_store.read_json(_profiles.profile_targets_json_path(workspace),[])
    rows=rows if isinstance(rows,list) else []
    values=_doc_store.read_json(_profiles.profile_target_values_path(workspace),None)
    return {"old_rows":sum(1 for row in rows if isinstance(row,dict) and not _migrate.is_current(row)),"old_values":_old_values(values)}
def _legacy_note_ids(con):
    from Cores.Services import notes_service as _notes
    found=[]
    for note_id,name,content in con.execute("SELECT id,note_name,content FROM Notes").fetchall():
        text=content or ""
        if _notes.upgrade_legacy_content(text,name or "")!=text:found.append(int(note_id))
    return found
def old_shapes():
    out={"targets_file":False,"targets_rows":{},"notes_content":0}
    out["targets_file"]=_doc_store.exists(_data_path(LEGACY_TARGETS_NAME))
    for workspace in _workspaces():
        shape=_workspace_shape(workspace)
        if shape["old_rows"] or shape["old_values"]:out["targets_rows"][workspace]=shape
    with _common_db.connection(timeout=10) as con:
        _common_db.ensure_schema(con)
        out["notes_content"]=len(_legacy_note_ids(con))
    return out
def _has_work(shapes):return bool(shapes["targets_file"] or shapes["targets_rows"] or shapes["notes_content"])
def _stage_targets_file():
    legacy=_data_path(LEGACY_TARGETS_NAME)
    current=_data_path(TARGETS_NAME)
    if not _doc_store.exists(legacy):return {"moved":0,"dropped":0}
    if _doc_store.exists(current):
        if not _doc_store.remove(legacy):raise MigrationError("Data/Targes.json could not be removed.")
        return {"moved":0,"dropped":1}
    rows=_doc_store.read_json(legacy,None)
    if not isinstance(rows,list):raise MigrationError("Data/Targes.json is not a readable list of targets, so it was left as it is.")
    if not _doc_store.write_json(current,rows):raise MigrationError("Data/Targets.json could not be written.")
    if len(_doc_store.read_json(current,[]) or [])!=len(rows):raise MigrationError("Data/Targets.json does not read back with every target.")
    if not _doc_store.remove(legacy):raise MigrationError("Data/Targes.json could not be removed after the copy.")
    return {"moved":len(rows),"dropped":0}
def _stage_targets_rows():
    from Cores.Services import targets_service as _targets
    result={"workspaces":0,"rows":0,"values":0}
    for workspace in _workspaces():
        before=_workspace_shape(workspace)
        if not before["old_rows"] and not before["old_values"]:continue
        _targets.Store(workspace)
        after=_workspace_shape(workspace)
        if after["old_rows"] or after["old_values"]:raise MigrationError(f"The targets of workspace {workspace} are still in the old shape: their backup could not be written.")
        result["workspaces"]+=1;result["rows"]+=before["old_rows"];result["values"]+=1 if before["old_values"] else 0
    return result
def _stage_notes_content():
    from Cores.Services import notes_service as _notes
    changed=0
    with _common_db.connection(timeout=30) as con:
        _common_db.ensure_schema(con)
        for note_id,name,content in con.execute("SELECT id,note_name,content FROM Notes").fetchall():
            text=content or ""
            upgraded=_notes.upgrade_legacy_content(text,name or "")
            if upgraded==text:continue
            con.execute("UPDATE Notes SET content=? WHERE id=?",(upgraded,int(note_id)))
            changed+=1
    return {"notes":changed}
_STAGE_FUNCTIONS={"targets_file":_stage_targets_file,"targets_rows":_stage_targets_rows,"notes_content":_stage_notes_content}
def hold_state():return _read_state(HOLD_NAME)
def set_hold(reason):
    _write_state(HOLD_NAME,{"reason":str(reason or ""),"at":_now()})
def clear_hold():_remove_state(HOLD_NAME)
def last_result():return _read_state(LAST_NAME)
def status():
    journal=_read_state(JOURNAL_NAME)
    if journal:journal=dict(journal,rollback=os.path.basename(journal.get("rollback") or ""))
    out={"step":STEP,"name":STEP_NAME,"state":"locked","applied_at":"","hold":hold_state(),"journal":journal,"last":last_result(),"pending":{}}
    if _unavailable():return out
    try:
        with _common_db.connection(timeout=10) as con:
            _common_db.ensure_schema(con)
            _ensure_table(con)
            row=con.execute("SELECT applied_at FROM DataModelSteps WHERE step=?",(STEP,)).fetchone()
        if row:
            out.update(state="done",applied_at=row[0])
            return out
        out["pending"]=old_shapes()
        out["state"]="held" if out["hold"] else "interrupted" if out["journal"] else "pending"
    except Exception as error:out.update(state="error",error=str(error) or type(error).__name__)
    return out
def _finish(journal,shapes):
    detail={"rollback":os.path.basename(journal.get("rollback") or ""),"found":shapes,"results":journal.get("results") or {}}
    _record_step(detail)
    _write_state(LAST_NAME,dict(detail,finished_at=_now(),started_at=journal.get("started_at") or _now(),state="done"))
    _remove_state(JOURNAL_NAME)
def run_pending(trigger="startup",rollback_factory=None,force=False):
    with _LOCK:
        if _unavailable():return {"state":"locked"}
        if hold_state() and not force:return {"state":"held","hold":hold_state()}
        if force:clear_hold()
        with _common_db.connection(timeout=10) as con:
            _common_db.ensure_schema(con)
            done=step_done(con)
        journal=_read_state(JOURNAL_NAME)
        if done:
            if journal:_remove_state(JOURNAL_NAME)
            return {"state":"done"}
        shapes=old_shapes()
        if not journal and not _has_work(shapes):
            _finish({"started_at":_now(),"results":{}},shapes)
            return {"state":"done","changed":False}
        journal=journal or {"step":STEP,"started_at":_now(),"trigger":trigger,"attempts":0,"rollback":"","done":[],"results":{}}
        journal["attempts"]=1 if force else int(journal.get("attempts") or 0)+1
        journal.pop("error",None)
        _write_state(JOURNAL_NAME,journal)
        started=time.time()
        try:
            if not journal.get("rollback") or not os.path.isfile(journal["rollback"]):
                if rollback_factory is None:
                    from Cores.Update import backup_restore as _backup
                    rollback_factory=_backup.create_rollback_copy
                journal["rollback"]=rollback_factory()
                _write_state(JOURNAL_NAME,journal)
            for stage in STAGES:
                if stage in journal["done"]:continue
                journal["results"][stage]=_STAGE_FUNCTIONS[stage]()
                journal["done"].append(stage)
                _write_state(JOURNAL_NAME,journal)
            _finish(journal,shapes)
        except Exception as error:
            message=str(error) or type(error).__name__
            journal["error"]=message
            _write_state(JOURNAL_NAME,journal)
            if journal["attempts"]>=MAX_ATTEMPTS:set_hold(f"The clean up failed {journal['attempts']} times: {message}")
            _log("[!]",f"Data model clean up failed (attempt {journal['attempts']}): {message}")
            _audit("data_model_migration",f"step {STEP} failed (attempt {journal['attempts']}): {message}",False)
            return {"state":"failed","error":message,"attempts":journal["attempts"],"rollback":os.path.basename(journal.get("rollback") or "")}
        seconds=round(time.time()-started,1)
        _log("[+]",f"Data model clean up done in {seconds} s: "+json.dumps(journal["results"],ensure_ascii=False))
        _audit("data_model_migration",f"step {STEP} done in {seconds} s, rollback copy {os.path.basename(journal['rollback'])}: "+json.dumps(journal["results"],ensure_ascii=False))
        return {"state":"done","changed":True,"results":journal["results"],"rollback":os.path.basename(journal["rollback"]),"seconds":seconds}
def restore_rollback(name,password=None):
    from Cores.Update import backup_restore as _backup
    with _LOCK:
        ok,message=_backup.restore_rollback_copy(name,password)
        if ok:
            set_hold("A rollback copy was restored. The clean up waits until you run it again.")
            _remove_state(JOURNAL_NAME)
        return ok,message
