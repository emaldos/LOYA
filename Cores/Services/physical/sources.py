from Cores.Services.physical import model as _model
from Cores.Services.physical import store as _store
UNLINKED_NOTE="This map is not linked to a profile, so there is no data to drag in."
def _link_key(record):
    for key,types in _model.REF_TYPES.items():
        if record["type"] in types:return key
    return ""
def data_sources(map_uid="",target_id="",kind=None,query=None,offset=0,limit=None,reveal=False):
    from Cores.Services.osint import actions as _actions
    from Cores.Services.osint import model as _osint_model
    from Cores.Services.osint import sources as _sources
    _model.require_unlocked()
    if map_uid:target_id=_store.get_map(map_uid)["map"]["target_id"]
    if not target_id:return {"target_id":"","masked":reveal is not True,"total":0,"kinds":[],"note":UNLINKED_NOTE}
    target_id=_osint_model.clean_target_id(target_id)
    store=_store._targets()
    _actions.row_of(store,target_id)
    found=_sources.data_sources(store,target_id,kind,query,offset,limit,None,reveal,False)
    for group in found["kinds"]:
        for record in group["records"]:
            key=_link_key(record) if _osint_model.REF_RX.match(record["ref"]) else ""
            record.pop("on_layer",None)
            for name in _model.REF_KEYS:record[name]={"target_id":target_id,"ref":record["ref"]} if name==key else None
    return found
