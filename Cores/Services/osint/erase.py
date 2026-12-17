import logging
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import held as _held
from Cores.Services.osint import history as _history
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.profiles import model as _profile_model
BACKUP_NOTE="Older .loyabak backups keep this data until they are rotated."
CONFIRM_MESSAGE="Type the profile name exactly to confirm the erase."
def _osint_only(item):
    if not isinstance(item,dict):return False
    seen=[str(source) for source in item.get("seen_by") or [] if source]+[str(item.get("source") or "")]
    seen=[source for source in seen if source]
    return bool(seen) and all(source in _model.OSINT_SOURCES for source in seen)
def _prune_entries(container,counts):
    for key in list(container):
        stored=container[key]
        if isinstance(stored,dict):
            if _osint_only(stored):
                container.pop(key,None);counts["values"]+=1
            continue
        if not isinstance(stored,list):continue
        kept=[entry for entry in stored if not _osint_only(entry)]
        counts["values"]+=len(stored)-len(kept)
        if kept:container[key]=kept
        else:container.pop(key,None)
def _strip(work,counts,evidence):
    profile=_profile_model.ensure_profile(work)
    for section_id in _model.PERSONAL_SECTIONS:
        for record in profile["records"].get(section_id) or []:
            if not isinstance(record,dict):continue
            for entry in _model.entries((record.get("fields") or {}).get("evidence_uid")):evidence.add(_model.stored_value(entry))
            if _profile_model.remove_record(work,section_id,record.get("id","")):counts["records"]+=1
    for path in _model.PERSONAL_FIELDS:
        counts["values"]+=len(_model.entries(profile["fields"].pop(path,None)))
    for section_id in _model.INFRA_SECTIONS+("company",):
        section_records=profile["records"].get(section_id) or []
        for record in list(section_records):
            if not isinstance(record,dict):continue
            if record.get("source") in _model.OSINT_SOURCES:
                if _profile_model.remove_record(work,section_id,record.get("id","")):counts["records"]+=1
            elif isinstance(record.get("fields"),dict):_prune_entries(record["fields"],counts)
    fields={path:stored for path,stored in profile["fields"].items() if path.split(".",1)[0] in _model.SECTIONS}
    _prune_entries(fields,counts)
    profile["fields"]={path:stored for path,stored in profile["fields"].items() if path.split(".",1)[0] not in _model.SECTIONS}
    profile["fields"].update(fields)
    kept=[]
    for item in profile["imports"]:
        if isinstance(item,dict) and (item.get("source") in _model.OSINT_SOURCES or isinstance(item.get("osint"),dict)):
            if item.get("evidence_uid"):evidence.add(str(item["evidence_uid"]))
            counts["imports"]+=1;continue
        kept.append(item)
    profile["imports"]=kept
def _delete_evidence(uids):
    removed=0
    if not uids:return 0
    from Cores.Services import evidence_service as _evidence
    for uid in sorted(uid for uid in uids if uid):
        try:
            if _evidence.delete(uid):removed+=1
        except ValueError:pass
    with _model.connection() as con:
        for uid in uids:con.execute("DELETE FROM RecycleBin WHERE entity_type=? AND entity_key=?",(_evidence.RECYCLE_TYPE,uid))
    return removed
def erase(store,target_id,confirm_name):
    workspace_id=store.profile_id
    row=store.get_target(target_id)
    if row is None:raise ValueError("That profile is not in the active workspace.")
    if _model.text(confirm_name,300)!=_model.text(row.get("name"),300):raise ValueError(CONFIRM_MESSAGE)
    counts={"records":0,"values":0,"imports":0,"links":0,"history":0,"held":0,"evidence":0,"layout":0,"loot":0,"authorization":0,"scope_overrides":0}
    evidence=set()
    def change(work):
        _strip(work,counts,evidence)
        return dict(counts)
    ok,message,_result=store.mutate(target_id,change,"manual")
    if not ok:raise ValueError(message)
    if _model.tables_ready():
        with _model.connection() as con:
            counts["links"]=_links.delete_target(workspace_id,target_id,con)
            counts["history"]=_history.delete_target(workspace_id,target_id,con)
            counts["held"]=_held.delete_target(workspace_id,target_id,con)
            counts["authorization"]=_policy.forget_authorization(workspace_id,target_id,con)
            from Cores.Services.osint import recycle as _recycle
            _recycle.forget_target(workspace_id,target_id,con)
            for table in _model.STUDIO_TABLES:con.execute("DELETE FROM "+table+" WHERE workspace_id=? AND target_id=?",(workspace_id,target_id))
    counts["evidence"]=_delete_evidence(evidence)
    try:
        from Cores.Services import loot_service as _loot
        counts["loot"]=_loot.erase_osint(workspace_id,target_id,_model.OSINT_SOURCES)
    except Exception:counts["loot"]=0
    try:
        from Cores.Services.scope import store as _scope_store
        counts["scope_overrides"]=_scope_store.forget_target(workspace_id,target_id)
    except Exception:counts["scope_overrides"]=0
    try:
        from Cores.Services.physical import store as _physical
        counts["physical"]=int(_physical.erase_personal(target_id).get("items",0))
    except Exception as error:
        counts["physical"]=0
        logging.getLogger("loya.osint").warning("The physical maps of the erased profile were not cleaned (%s)",type(error).__name__)
    try:
        from Cores.Services.osint import library as _library
        counts["layers"]=int(_library.prune_after_erase(store,target_id))
    except Exception as error:
        counts["layers"]=0
        logging.getLogger("loya.osint").warning("The layers of the erased profile were not cleaned (%s)",type(error).__name__)
    try:counts["layout"]=1 if _graph.layout_forget(workspace_id,target_id) else 0
    except Exception:counts["layout"]=0
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event("osint_erase",True,profile=target_id,counts={"records":counts["records"],"values":counts["values"],"link":counts["links"],"history":counts["history"],"held":counts["held"],"evidence":counts["evidence"],"credential":counts["loot"]})
    except Exception:pass
    return {"target_id":target_id,"counts":counts,"note":BACKUP_NOTE}
