import base64,os,shutil,threading,uuid
from datetime import datetime,timezone
from Cores import common_db
from Cores import settings_lock as _settings_lock
from Cores.Services.plugins import manifest as _manifest
from Cores.Services.plugins.manifest import PluginError,clean,text
FOLDER_NAME="Plugins"
STATE_NAME="state.json"
FOLDER_PREFIX="p_"
KEY_LABEL_MAX=80
KEYS_MAX=50
_generation={"value":0}
_lock=threading.RLock()
def now():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def plugins_dir():return os.path.join(common_db.data_dir(),FOLDER_NAME)
def state_path():return os.path.join(plugins_dir(),STATE_NAME)
def plugin_dir(plugin_id):
    if not _manifest.ID_RE.match(text(plugin_id)) or ".." in text(plugin_id):raise PluginError("Plugin not found.")
    return os.path.join(plugins_dir(),FOLDER_PREFIX+text(plugin_id))
def generation():return _generation["value"]
def _bump():_generation["value"]+=1
def _clean_key(entry):
    if not isinstance(entry,dict):return None
    public=text(entry.get("public_key"))
    try:raw=base64.b64decode(public,validate=True)
    except Exception:return None
    if len(raw)!=32 or _manifest.fingerprint_of(raw)!=text(entry.get("fingerprint")).lower():return None
    return {"public_key":public,"fingerprint":text(entry.get("fingerprint")).lower(),"label":clean(entry.get("label"),KEY_LABEL_MAX),"added_at":text(entry.get("added_at"))[:40]}
def _clean_plugin(plugin_id,entry):
    if not isinstance(entry,dict) or not _manifest.ID_RE.match(text(plugin_id)):return None
    applied=entry.get("applied") if isinstance(entry.get("applied"),dict) else {}
    return {"enabled":entry.get("enabled") is True,"version":text(entry.get("version"))[:20],"fingerprint":text(entry.get("fingerprint")).lower()[:64],"installed_at":text(entry.get("installed_at"))[:40],"enabled_at":text(entry.get("enabled_at"))[:40],"permissions":[text(item) for item in entry.get("permissions") or [] if text(item) in _manifest.PERMISSIONS],"applied":{"findings":[text(item)[:80] for item in applied.get("findings") or [] if text(item)],"chains":[{"playbook_id":int(item["playbook_id"]),"name":text(item.get("name"))[:200]} for item in applied.get("chains") or [] if isinstance(item,dict) and isinstance(item.get("playbook_id"),int) and not isinstance(item.get("playbook_id"),bool)]}}
def _clean_state(data):
    data=data if isinstance(data,dict) else {}
    keys=[];seen=set()
    for entry in data.get("trusted_keys") or []:
        key=_clean_key(entry)
        if key and key["fingerprint"] not in seen:keys.append(key);seen.add(key["fingerprint"])
    plugins={}
    for plugin_id,entry in (data.get("plugins") if isinstance(data.get("plugins"),dict) else {}).items():
        clean_entry=_clean_plugin(plugin_id,entry)
        if clean_entry is not None:plugins[plugin_id]=clean_entry
    return {"plugins":plugins,"trusted_keys":keys[:KEYS_MAX]}
def load_state():return _clean_state(_settings_lock.read_json(state_path(),{}))
def change_state(mutate):
    outcome={}
    def apply(data):
        state=_clean_state(data)
        outcome["value"]=mutate(state)
        data.clear();data.update(state)
    with _lock:
        os.makedirs(plugins_dir(),exist_ok=True)
        if not _settings_lock.update_json(state_path(),apply):raise PluginError("The plugin settings could not be saved.")
        _bump()
    return outcome.get("value")
def trusted_fingerprints():return {key["fingerprint"] for key in load_state()["trusted_keys"]}
def read_installed(plugin_id):
    folder=plugin_dir(plugin_id)
    if not os.path.isdir(folder):raise PluginError("The files of plugin %s are missing."%plugin_id)
    return _manifest.read_folder(folder)
def write_installed(plugin_id,files):
    folder=plugin_dir(plugin_id)
    staging=os.path.join(plugins_dir(),".staging-"+uuid.uuid4().hex)
    os.makedirs(staging)
    try:
        for name,data in files.items():
            if name not in _manifest.ALLOWED_NAMES:raise PluginError("A plugin may not hold "+name)
            with open(os.path.join(staging,name),"wb") as handle:handle.write(bytes(data))
        old=None
        if os.path.isdir(folder):
            old=os.path.join(plugins_dir(),".old-"+uuid.uuid4().hex)
            os.replace(folder,old)
        os.replace(staging,folder)
        if old:shutil.rmtree(old,ignore_errors=True)
    finally:
        if os.path.isdir(staging):shutil.rmtree(staging,ignore_errors=True)
    return folder
def delete_installed(plugin_id):
    folder=plugin_dir(plugin_id)
    if os.path.isdir(folder):shutil.rmtree(folder)
