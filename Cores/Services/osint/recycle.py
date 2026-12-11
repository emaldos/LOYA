import copy,re
from Cores import recycle_bin as _recycle_bin
from Cores.Services.osint import history as _history
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import view as _view
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _profile_model
ENTITY_TYPE=_recycle_bin.TYPE_OSINT_ENTITY
ITEM_ID_RX=re.compile(r"^[A-Za-z0-9_-]{1,64}$")
LINKS_MAX=200
SOURCE_PREFIX="OSINT: "
def entity_key(workspace_id,target_id):return str(workspace_id)+":"+str(target_id)
def _label(projection,ref):
    entity=projection.entities.get(ref)
    if not entity:return "OSINT entity"
    shown=_view.masked_label(entity) if entity["type"] in _model.PERSONAL_TYPES else entity["label"]
    return _model.text(shown,200) or "OSINT entity"
def _child_refs(item):
    refs=[item["ref"]]
    if item["kind"]!="rec":return refs
    for field_id,stored in (item["record"].get("fields") or {}).items():
        for entry in _model.entries(stored):
            if isinstance(entry.get("id"),str):refs.append(_model.value_ref(item["section"]+"."+str(field_id),entry["id"]))
    return refs
def capture(projection,found,ref):
    parsed=_model.parse_ref(ref)
    entity=projection.entities.get(ref) or {}
    item={"ref":ref,"type":entity.get("type",""),"label":_label(projection,ref)}
    if parsed["kind"]=="rec":
        item.update(kind="rec",section=parsed["section"],record=copy.deepcopy(found["record"]))
        return item
    stored=found["container"].get(found["key"])
    item.update(kind="val",path=parsed["path"],record_id=str((found["record"] or {}).get("id") or ""),scalar=isinstance(stored,dict),entry=copy.deepcopy(found["entry"]))
    return item
def put(workspace_id,target_id,target_name,items,stored_links):
    saved=0
    for item in items:
        refs=set(_child_refs(item))
        links=[{key:link[key] for key in ("from","to","relation","confidence","note","source","import_id","created_by")} for link in stored_links if link["from"] in refs or link["to"] in refs][:LINKS_MAX]
        payload={"workspace_id":workspace_id,"target_id":target_id,"target_name":_model.text(target_name,200),"item":item,"links":links}
        ok,_entry_id=_recycle_bin.put_entry(ENTITY_TYPE,item["label"],payload,source=SOURCE_PREFIX+_model.text(target_name,120),entity_key=entity_key(workspace_id,target_id))
        if ok:saved+=1
    return saved
def forget_target(workspace_id,target_id,con):return con.execute("DELETE FROM RecycleBin WHERE entity_type=? AND entity_key=?",(ENTITY_TYPE,entity_key(workspace_id,target_id))).rowcount
def _clean_item(item):
    if not isinstance(item,dict) or item.get("kind") not in ("rec","val"):raise ValueError("Recycle Bin OSINT payload is invalid.")
    if item["kind"]=="rec":
        record=item.get("record")
        if item.get("section") not in _model.SECTIONS or not isinstance(record,dict) or not ITEM_ID_RX.match(str(record.get("id") or "")) or not isinstance(record.get("fields") or {},dict):raise ValueError("Recycle Bin OSINT payload is invalid.")
        return item
    entry=item.get("entry")
    spec=_catalog.field(str(item.get("path") or ""))
    if not spec or spec["section"] not in _model.SECTIONS or not isinstance(entry,dict) or not ITEM_ID_RX.match(str(entry.get("id") or "")):raise ValueError("Recycle Bin OSINT payload is invalid.")
    return item
def _put_back(work,item):
    profile=_profile_model.ensure_profile(work)
    if item["kind"]=="rec":
        record=copy.deepcopy(item["record"])
        if _profile_model._find_record(profile,item["section"],record["id"]) is not None:raise ValueError("This entity is already in the profile.")
        profile["records"].setdefault(item["section"],[]).append(record)
        return
    spec=_catalog.field(item["path"])
    entry=copy.deepcopy(item["entry"])
    if spec.get("repeatable"):
        record=_profile_model._find_record(profile,spec["section"],str(item.get("record_id") or ""))
        if record is None:raise ValueError("The record this value belonged to is no longer in the profile.")
        if not isinstance(record.get("fields"),dict):record["fields"]={}
        container=record["fields"];key=spec["id"]
    else:
        container=profile["fields"];key=spec["path"]
    stored=container.get(key)
    present=_model.entries(stored)
    if item.get("scalar"):
        if present:raise ValueError("That field holds another value now. Clear it first.")
        container[key]=entry
        return
    if any(known.get("id")==entry["id"] or _model.stored_value(known)==_model.stored_value(entry) for known in present):raise ValueError("This value is already in the profile.")
    container[key]=present+[entry]
def _restore_links(workspace_id,target_id,store,links):
    row=store.get_target(target_id)
    known=set(_view.project(row).entities) if row else set()
    restored=0
    with _model.connection() as con:
        for link in links if isinstance(links,list) else []:
            if not isinstance(link,dict):continue
            try:
                ends=[_model.clean_ref(link.get("from")),_model.clean_ref(link.get("to"))]
                if any(ref not in known and not (ref.startswith("tgt:") and store.get_target(ref[4:]) is not None) for ref in ends):continue
                _links.add(workspace_id,target_id,ends[0],ends[1],link.get("relation"),link.get("confidence") or "",link.get("note") or "",link.get("source") or "manual",link.get("import_id") or "",link.get("created_by") or "operator",con)
                restored+=1
            except ValueError:continue
    return restored
def restore_from_bin(payload):
    from Cores import target_profiles as _target_profiles
    from Cores.Services import targets_service as _targets_service
    from Cores.Services.osint import actions as _actions
    payload=payload if isinstance(payload,dict) else {}
    item=_clean_item(payload.get("item"))
    workspace_id=_model.text(payload.get("workspace_id"),120);target_id=_model.clean_target_id(payload.get("target_id"))
    if not workspace_id or not any(str(profile.get("id") or "")==workspace_id for profile in _target_profiles.list_profiles()):raise ValueError("The workspace of this entity no longer exists.")
    _model.require_encryption()
    store=_targets_service.Store(workspace_id)
    row=store.get_target(target_id)
    if row is None:raise ValueError("The profile of this entity is no longer in its workspace. Restore the profile first.")
    if row.get("archived_at"):raise ValueError("The profile of this entity is archived. Unarchive it first.")
    _result,changes=_actions._mutate(store,target_id,lambda work:_put_back(work,item))
    with _model.connection() as con:_history.record(workspace_id,target_id,changes,"manual","","operator",con)
    links=_restore_links(workspace_id,target_id,store,payload.get("links"))
    _actions._audit("osint_review",action="add",profile=target_id,kept=1,skipped=0)
    return {"target_id":target_id,"ref":item.get("ref",""),"links":links}
