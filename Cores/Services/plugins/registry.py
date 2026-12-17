import os,threading,time
from Cores import common_db
from Cores.Services.plugins import content as _content
from Cores.Services.plugins import manifest as _manifest
from Cores.Services.plugins import store as _store
CACHE_SECONDS=60
LIVE_KINDS=("report_theme","checklist")
_cache={"key":None,"at":0.0,"value":None}
_lock=threading.RLock()
def _state_stamp():
    try:return os.stat(_store.state_path()).st_mtime_ns
    except OSError:return 0
def _items(plugin_id,checked,kind):
    payload=_manifest.load_json(checked["files"],_manifest.KIND_FILES[kind])
    if kind=="report_theme":return _content._themes(plugin_id,payload)
    return [{"id":_content.checklist_id(plugin_id,item["id"]),"uid":"builtin:"+_content.checklist_id(plugin_id,item["id"]),"name":item["name"],"engagement":item["engagement"],"description":item["description"],"report_templates":[],"tasks":item["tasks"],"builtin":True,"plugin":plugin_id} for item in _content._checklists(plugin_id,payload)]
def _load():
    state=_store.load_state()
    trusted={key["fingerprint"] for key in state["trusted_keys"]}
    out={kind:[] for kind in LIVE_KINDS}
    for plugin_id,entry in sorted(state["plugins"].items()):
        if not entry["enabled"]:continue
        try:
            checked=_manifest.verify(_store.read_installed(plugin_id),trusted)
            manifest=checked["manifest"]
            if not checked["key"]["trusted"] or manifest["id"]!=plugin_id or checked["key"]["fingerprint"]!=entry["fingerprint"]:continue
            found={kind:_items(plugin_id,checked,kind) for kind in LIVE_KINDS if kind in manifest["kinds"]}
        except (ValueError,OSError):continue
        for kind,items in found.items():out[kind].extend(items)
    return out
def _current():
    key=(common_db.data_dir(),_state_stamp(),_store.generation())
    with _lock:
        if _cache["key"]==key and time.monotonic()-_cache["at"]<CACHE_SECONDS and _cache["value"] is not None:return _cache["value"]
        value=_load()
        _cache.update(key=key,at=time.monotonic(),value=value)
        return value
def forget():
    with _lock:_cache.update(key=None,at=0.0,value=None)
def report_themes():
    try:return {theme["id"]:dict(theme) for theme in _current()["report_theme"]}
    except Exception:return {}
def checklists():
    try:return [dict(item) for item in _current()["checklist"]]
    except Exception:return []
