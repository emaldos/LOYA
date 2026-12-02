import os
from Cores.Services.projects import binding as _binding
from Cores.Services.projects import model as _model
from Cores.Services.projects import overview as _overview
from Cores.Services.projects import store as _store
from Cores.Services.projects import transfer as _transfer
def _bridge():
    from Cores.Bridge import api as _api
    return _api
def _text(value):return _model.text(value)
def _dict(value):return value if isinstance(value,dict) else {}
def _user_payload(value):
    payload=dict(_dict(value))
    payload.pop("source",None)
    return payload
def _items(value):
    if isinstance(value,dict):return [value]
    return [item for item in value if isinstance(item,dict)] if isinstance(value,list) else []
def _kinds(value):
    if isinstance(value,(list,tuple)):return [_text(item) for item in value if _text(item)]
    return [_text(value)] if _text(value) else None
class ProjectsAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def list(self,include_archived=False,all_workspaces=False):return _store.list_projects(bool(include_archived),bool(all_workspaces))
    def get(self,project_id):return _store.get(project_id)
    def create(self,payload):return _store.create(_user_payload(payload))
    def update(self,project_id,patch,revision=None):return _store.update(project_id,_user_payload(patch),revision)
    def set_status(self,project_id,status):return _store.set_status(project_id,_text(status))
    def delete(self,project_id):return _store.delete(project_id)
    def link(self,project_id,items):return _store.link(project_id,_items(items),"user")
    def unlink(self,project_id,kind,ref):return _store.unlink(project_id,_text(kind),_text(ref))
    def set_default_target(self,project_id,target_id):return _store.set_default_target(project_id,_text(target_id))
    def set_default_report(self,project_id,report_uid):return _store.set_default_report(project_id,_text(report_uid))
    def links(self,project_id,kind=None):return _store.links(project_id,_text(kind) or None)
    def overview(self,project_id):return _overview.overview(project_id)
    def timeline(self,project_id,before="",limit=100,kinds=None):return _overview.timeline(project_id,_text(before),limit,_kinds(kinds))
    def runs(self,project_id,limit=50,before=""):return _overview.runs(project_id,limit,_text(before))
    def of_item(self,kind,ref):return _store.projects_of(_text(kind),_text(ref))
    def task_add(self,project_id,title,due=""):return _store.task_add(project_id,_text(title),_text(due))
    def task_update(self,task_id,patch):return _store.task_update(task_id,_dict(patch))
    def task_delete(self,task_id):return _store.task_delete(task_id)
    def tasks_reorder(self,project_id,task_ids):return _store.tasks_reorder(project_id,task_ids if isinstance(task_ids,list) else [])
    def event_add(self,project_id,payload):
        payload=_dict(payload)
        kind=_text(payload.get("kind")).lower() or "entry"
        if kind not in _model.USER_EVENT_KINDS:raise ValueError("Add a milestone or an entry.")
        return _store.add_event(project_id,kind,payload.get("title"),payload.get("detail") or "","","","user",_text(payload.get("ts") or payload.get("date")))
    def event_delete(self,event_id):return _store.delete_event(event_id)
    def binding_options(self):return _binding.binding_options()
    def binding_state(self,project_uid,target_id=""):return _binding.binding_state(_text(project_uid),_text(target_id))
    def export_file(self,project_id,options=None):
        options=_dict(options)
        _store.get(project_id)
        ok,message=_transfer.export_allowed(options.get("pin"))
        if not ok:raise ValueError(message)
        path=_bridge()._save_dialog(self._window,"LOYA project",_transfer.FILE_EXTENSION,_transfer.default_filename(project_id))
        if not path:return None
        return _transfer.export_file(path,project_id,options)
    def import_file(self,staged_path=""):
        api=_bridge()
        if staged_path:path=api._staged_path(staged_path)
        else:
            paths=api._open_dialog(self._window,"LOYA project",_transfer.FILE_EXTENSION)
            if not paths:return None
            path=paths if isinstance(paths,str) else paths[0]
        return _transfer.import_preview(_transfer.read_file(path),os.path.basename(path))
    def import_apply(self,token,decisions=None):return _transfer.import_apply(_text(token),_dict(decisions))
class MiniProjectsAPI:
    def binding_state(self,project_uid,target_id=""):return _binding.binding_state(_text(project_uid),_text(target_id))
