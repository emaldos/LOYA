import json,os,secrets,threading,time
from Cores.Services.tools import detect as _detect
from Cores.Services.tools import launch as _launch
from Cores.Services.tools import osint_keys as _osint_keys
from Cores.Services.tools import osint_tools as _osint_tools
from Cores.Services.tools import output as _output
from Cores.Services.tools import registry as _registry
from Cores.Services.tools import store as _store
IMPORT_MAX_BYTES=2*1024*1024
IMPORT_TOKEN_SECONDS=600
EXPORT_LABEL="LOYA tool library"
EXPORT_EXTENSION="loyatools"
EXPORT_DEFAULT_NAME="LOYA tools.loyatools"
OUTPUT_LABEL="Tool output"
OUTPUT_EXTENSIONS=("xml","gnmap","nmap","txt","log","json","jsonl","csv")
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
    def launch_gui(self,tool_id,values=None,arguments=None,as_root=False,scope_context=None):return _launch.launch_gui(_text(tool_id),_values(values),_optional_text(arguments),_flag(as_root),scope_context if isinstance(scope_context,dict) else None)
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
    def expand_at(self,text,shell_id=""):return _launch.expand_at_line(_optional_text(text) or "",_text(shell_id,120))
    def _output_file(self):
        from Cores.Bridge import api as _api
        from Cores.Services import scan_import as _scan_import
        paths=_api._open_dialog(self._window,OUTPUT_LABEL,OUTPUT_EXTENSIONS[0],OUTPUT_EXTENSIONS[1:])
        if not paths:return None,""
        path=paths if isinstance(paths,str) else paths[0]
        if not path or not os.path.isfile(path):raise ValueError("The file could not be found.")
        return _scan_import.read_file(path),os.path.basename(path)
    def _folder(self):
        from Cores.Bridge import api as _api
        folder=_api._folder_dialog(self._window)
        if not folder:return None
        if not os.path.isdir(folder):raise ValueError("The folder could not be found.")
        return folder
    def output_preview(self,tool_id,target_id,text="",from_file=False,options=None):
        label=""
        options=_output.clean_options(options)
        options.pop("folder",None)
        if from_file=="folder":
            folder=self._folder()
            if folder is None:return {"cancelled":True}
            options["folder"]=folder;label=os.path.basename(os.path.normpath(folder));text=""
        elif _flag(from_file):
            text,label=self._output_file()
            if text is None:return {"cancelled":True}
        result=_output.preview(_text(tool_id),_text(target_id),"" if text is None else str(text),None,label,options)
        if label:result["file"]=label
        return result
    def output_targets(self):return _output.targets()
    def output_apply(self,plan_id,choices=None,tool_id="",screenshots_token="",project_uid=""):return _output.apply(_text(plan_id,64),choices if isinstance(choices,dict) else {},None,_text(tool_id),_text(screenshots_token,64),_text(project_uid,60))
    def choose_folder(self):
        folder=self._folder()
        return {"cancelled":True} if folder is None else {"path":folder,"name":os.path.basename(os.path.normpath(folder))}
    def screenshots_stage(self,plan_id):return _output.stage_screenshots(_text(plan_id,64))
    def screenshots_attach(self,token,project_uid="",label=""):return _output.attach_screenshots(_text(token,64),_text(project_uid,60),_text(label,120))
    def osint_overview(self):return _osint_tools.overview()
    def osint_privacy(self):return _osint_tools.privacy_info()
    def osint_key_set(self,provider,values):
        if not isinstance(values,(dict,str)):raise ValueError("The key is not valid.")
        return _osint_keys.set_key(_text(provider,40),values)
    def osint_key_clear(self,provider):return _osint_keys.clear_key(_text(provider,40))
    def osint_ack_state(self,tool_id,target_id=""):return _osint_tools.ack_state(_text(tool_id),_text(target_id,120))
    def osint_acknowledge(self,tool_id,target_id=""):return _osint_tools.acknowledge(_text(tool_id),_text(target_id,120))
    def osint_set_result_toast(self,tool_id,enabled):return _osint_tools.set_result_toast(_text(tool_id),_flag(enabled))
    def osint_release(self,token):return {"released":_osint_keys.release(_text(token,32))}
class MiniToolsAPI:
    def __init__(self):self._full=ToolsAPI()
    def overview(self):return self._full.overview()
    def environment(self,refresh=False):return self._full.environment(refresh)
    def get(self,tool_id):return self._full.get(tool_id)
    def prepare_cli(self,tool_id,arguments=None,shell_id=""):return self._full.prepare_cli(tool_id,arguments,shell_id)
    def launch_gui(self,tool_id,values=None,arguments=None,as_root=False,scope_context=None):return self._full.launch_gui(tool_id,values,arguments,as_root,scope_context)
    def set_favorite(self,tool_id,favorite):return self._full.set_favorite(tool_id,favorite)
    def osint_ack_state(self,tool_id,target_id=""):return self._full.osint_ack_state(tool_id,target_id)
    def osint_acknowledge(self,tool_id,target_id=""):return self._full.osint_acknowledge(tool_id,target_id)
    def osint_release(self,token):return self._full.osint_release(token)
