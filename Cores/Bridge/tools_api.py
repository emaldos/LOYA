import json,os,secrets,threading,time
from Cores.Services.tools import detect as _detect
from Cores.Services.tools import launch as _launch
from Cores.Services.tools import registry as _registry
from Cores.Services.tools import store as _store
IMPORT_MAX_BYTES=2*1024*1024
IMPORT_TOKEN_SECONDS=600
EXPORT_LABEL="LOYA tool library"
EXPORT_EXTENSION="loyatools"
EXPORT_DEFAULT_NAME="LOYA tools.loyatools"
def _text(value,limit=200):return ("" if value is None else str(value)).strip()[:limit]
def _flag(value):return value is True or (not isinstance(value,bool) and str(value).strip().lower() in ("true","1","yes","on"))
def _optional_text(value):return None if value is None else str(value)
def _revision(value):
    if value is None or value=="":return None
    if isinstance(value,bool):raise ValueError("The revision is not valid.")
    try:return int(value)
    except (TypeError,ValueError):raise ValueError("The revision is not valid.")
def _values(value):
    if not isinstance(value,dict):return {}
    return {str(key)[:64]:item for key,item in list(value.items())[:200] if isinstance(item,(str,int,float,list,tuple)) and not isinstance(item,bool)}
class ToolsAPI:
    def __init__(self):
        self._window=None
        self._imports={}
        self._imports_lock=threading.Lock()
    def bind(self,window):self._window=window
    def overview(self):return _store.overview()
    def environment(self,refresh=False):return _launch.environment(_flag(refresh))
    def get(self,tool_id):return _store.get(_text(tool_id))
    def save(self,record,revision=None):
        if not isinstance(record,dict):raise ValueError("The tool is not valid.")
        return _store.save(record,_revision(revision))
    def delete(self,tool_id):return _store.delete(_text(tool_id))
    def set_hidden(self,tool_id,hidden):return _store.set_hidden(_text(tool_id),_flag(hidden))
    def reset_builtin(self,tool_id):return _store.reset_builtin(_text(tool_id))
    def set_favorite(self,tool_id,favorite):return _store.set_favorite(_text(tool_id),_flag(favorite))
    def set_hotkey(self,tool_id,combo):return _store.set_hotkey(_text(tool_id),_text(combo,60))
    def duplicate(self,tool_id):return _store.duplicate(_text(tool_id))
    def set_settings(self,patch):
        if not isinstance(patch,dict):raise ValueError("The tool settings are not valid.")
        return _store.set_settings(patch)
    def prepare_cli(self,tool_id,arguments=None,shell_id=""):return _launch.cli_plan(_text(tool_id),_optional_text(arguments),_text(shell_id,120))
    def launch_gui(self,tool_id,values=None,arguments=None):return _launch.launch_gui(_text(tool_id),_values(values),_optional_text(arguments))
    def detect(self):return _detect.run_detect()
    def add_detected(self,items):
        if not isinstance(items,list):raise ValueError("Choose the tools to add.")
        return _store.add_detected(items)
    def export_file(self):
        from Cores import crypto_store as _crypto_store
        from Cores.Bridge import api as _api
        payload=_store.export_payload()
        path=_api._save_dialog(self._window,EXPORT_LABEL,EXPORT_EXTENSION,EXPORT_DEFAULT_NAME)
        if not path:return {"cancelled":True}
        with _crypto_store.atomic_write(path) as handle:handle.write(json.dumps(payload,ensure_ascii=False,indent=2).encode("utf-8"))
        return {"path":path,"count":len(payload["tools"])}
    def _remember(self,data):
        token=secrets.token_hex(16)
        now=time.monotonic()
        with self._imports_lock:
            for key in [key for key,(stamp,_data) in self._imports.items() if now-stamp>IMPORT_TOKEN_SECONDS]:self._imports.pop(key,None)
            self._imports[token]=(now,data)
        return token
    def _read_import(self,path):
        if not path or not os.path.isfile(path):raise ValueError("The file could not be found.")
        if os.path.getsize(path)>IMPORT_MAX_BYTES:raise ValueError("The file is larger than 2 MB.")
        try:
            with open(path,"r",encoding="utf-8-sig") as handle:return json.load(handle)
        except (OSError,UnicodeDecodeError,ValueError):raise ValueError("The file is not a LOYA tool library.")
    def import_file(self):
        from Cores.Bridge import api as _api
        paths=_api._open_dialog(self._window,EXPORT_LABEL,EXPORT_EXTENSION,("json",))
        if not paths:return {"cancelled":True}
        path=paths if isinstance(paths,str) else paths[0]
        data=self._read_import(path)
        preview=_store.import_preview(data)
        return dict(preview,token=self._remember(data),file=os.path.basename(path))
    def import_apply(self,token):
        token=_text(token,64)
        with self._imports_lock:found=self._imports.pop(token,None)
        if not found or time.monotonic()-found[0]>IMPORT_TOKEN_SECONDS:raise ValueError("This import has expired. Choose the file again.")
        return _store.import_apply(found[1])
    def integrations(self):return _registry.list_integrations()
