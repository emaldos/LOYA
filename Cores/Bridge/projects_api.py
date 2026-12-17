import os
from Cores.Services.projects import activity as _activity
from Cores.Services.projects import assignments as _assignments
from Cores.Services.projects import binding as _binding
from Cores.Services.projects import blueprints as _blueprints
from Cores.Services.projects import closeout as _closeout
from Cores.Services.projects import elements as _elements
from Cores.Services.projects import engagement_calendar as _calendar
from Cores.Services.projects import lessons as _lessons
from Cores.Services.projects import model as _model
from Cores.Services.projects import move as _move
from Cores.Services.projects import overview as _overview
from Cores.Services.projects import purple as _purple
from Cores.Services.projects import store as _store
from Cores.Services.projects import templates as _templates
from Cores.Services.projects import time_store as _time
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
    def task_add(self,project_id,title,due="",phase=""):return _store.task_add(project_id,_text(title),_text(due),_text(phase))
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
    def chips_for(self,kind,refs):return _store.chips_for(_text(kind),refs if isinstance(refs,list) else [refs])
    def task_templates(self):return _templates.list_templates()
    def task_template_get(self,template_id):return _templates.get_template(_text(template_id))
    def task_template_preview(self,project_id,template_id):return _templates.preview(project_id,_text(template_id))
    def task_template_apply(self,project_id,template_id,task_ids=None):return _templates.apply(project_id,_text(template_id),task_ids if isinstance(task_ids,list) else None)
    def task_template_save(self,project_id,name,description="",engagement=""):return _templates.save_from_project(project_id,_text(name),description or "",_text(engagement))
    def task_template_update(self,template_id,patch):return _templates.update(_text(template_id),_dict(patch))
    def task_template_delete(self,template_id):return _templates.delete(_text(template_id))
    def task_template_suggestion(self,project_id):return _templates.suggestion(project_id)
    def move_preview(self,project_id,workspace_id,options=None):return _move.move_preview(project_id,_text(workspace_id),_dict(options))
    def move_apply(self,token,revision=None,confirm=""):return _move.move_apply(_text(token),revision,_text(confirm))
    def finalize_offer(self,project_id):return _overview.finalize_offer(project_id)
    def finalize_apply(self,project_id,payload=None):return _overview.finalize_apply(project_id,_dict(payload))
    def closeout_status(self,project_id):return _closeout.status(project_id)
    def closeout_open(self,project_id):return _closeout.open_wizard(project_id)
    def closeout_rescan(self,project_id):return _closeout.rescan(project_id)
    def closeout_set_step(self,project_id,step):return _closeout.set_step(project_id,_text(step))
    def closeout_step(self,project_id,step,status,acknowledge=False):return _closeout.step_set(project_id,_text(step),_text(status),acknowledge is True)
    def closeout_item_add(self,project_id,payload):return _closeout.item_add(project_id,_dict(payload))
    def closeout_item_update(self,item_id,patch):return _closeout.item_update(item_id,_dict(patch))
    def closeout_item_delete(self,item_id):return _closeout.item_delete(item_id)
    def closeout_pause_schedules(self,project_id):return _closeout.pause_schedules(project_id)
    def closeout_finalize_reports(self,project_id,report_uids=None):return _closeout.finalize_reports(project_id,report_uids if isinstance(report_uids,list) else [])
    def closeout_manifest_build(self,project_id):return _closeout.manifest_build(project_id)
    def closeout_osint_plan(self,project_id,target_id,erase_on=""):return _closeout.osint_plan(project_id,_text(target_id),_text(erase_on))
    def closeout_osint_erase(self,project_id,target_id,confirm_name=""):return _closeout.osint_erase(project_id,_text(target_id),confirm_name)
    def closeout_archive(self,project_id,confirm=False):return _closeout.archive(project_id,confirm is True)
    def closeout_record_export(self,project_id):return self._save_text(_closeout.record(project_id),"Markdown","md")
    def timer_state(self):return _time.running()
    def timer_start(self,project_id,note=""):return _time.timer_start(project_id,note or "")
    def timer_stop(self,project_id=None):return _time.timer_stop(project_id)
    def time_list(self,project_id,filters=None):return _time.time_list(project_id,_dict(filters))
    def time_add(self,project_id,payload):return _time.time_add(project_id,_dict(payload))
    def time_update(self,entry_id,patch):return _time.time_update(entry_id,_dict(patch))
    def time_delete(self,entry_id):return _time.time_delete(entry_id)
    def time_suggest(self,project_id,filters=None):return _time.suggest(project_id,_dict(filters))
    def time_suggest_apply(self,project_id,sessions):return _time.apply_suggestions(project_id,sessions if isinstance(sessions,list) else [])
    def time_summary(self,project_id,tz_offset=0):return _time.summary(project_id,tz_offset)
    def time_export(self,project_id):return self._save_text(_time.export_csv(project_id),"CSV","csv")
    def activity(self,project_id,filters=None):return _activity.activity(project_id,_dict(filters))
    def activity_export(self,project_id,export_format="csv",filters=None):
        data=_activity.export(project_id,_text(export_format) or "csv",_dict(filters))
        return self._save_text(data,"CSV" if data["format"]=="csv" else "Markdown","csv" if data["format"]=="csv" else "md")
    def activity_table(self,project_id,limit=200):return _time.activity_table(project_id,limit)
    def elements(self,project_id):return _elements.list_values(project_id)
    def element_set(self,project_id,name,value,note=""):return _elements.set_value(project_id,_text(name),value,note or "")
    def element_delete(self,project_id,name):return _elements.delete_value(project_id,_text(name))
    def element_reveal(self,project_id,name):return _elements.reveal(project_id,_text(name))
    def lessons_get(self,project_id):return _lessons.get(project_id)
    def lessons_save(self,project_id,payload):return _lessons.save(project_id,_dict(payload))
    def lessons_delete(self,project_id):return _lessons.delete(project_id)
    def lessons_list(self,query="",all_workspaces=False):return _lessons.list_all(_text(query),all_workspaces is True)
    def calendar(self,start="",end="",all_workspaces=False,tz_offset=0):return _calendar.items(_text(start),_text(end),all_workspaces is True,tz_offset)
    def project_templates(self):return _blueprints.list_blueprints()
    def project_template_get(self,template_id):return _blueprints.get(_text(template_id))
    def project_template_save(self,project_id,name,description="",options=None):return _blueprints.save_from_project(project_id,_text(name),description or "",_dict(options))
    def project_template_update(self,template_id,patch):return _blueprints.update(_text(template_id),_dict(patch))
    def project_template_delete(self,template_id):return _blueprints.delete(_text(template_id))
    def project_template_create(self,template_id,payload):return _blueprints.create_project(_text(template_id),_user_payload(payload))
    def project_template_report(self,project_id):return _blueprints.report_choice(project_id)
    def assignments(self,project_id):return _assignments.project_view(project_id)
    def assignments_list(self,scope="mine",state="open"):return _assignments.list_all(_text(scope),_text(state))
    def assignment_assign(self,project_id,payload):return _assignments.assign(project_id,_dict(payload))
    def assignment_unassign(self,uid):return _assignments.unassign(_text(uid))
    def assignment_state(self,uid,state):return _assignments.set_state(_text(uid),_text(state))
    def assignment_send(self,uid):return _assignments.send(_text(uid))
    def assignment_remove(self,uid):return _assignments.remove(_text(uid))
    def purple(self,project_id):return _purple.list_runs(project_id)
    def purple_techniques(self,query="",limit=20):return _purple.techniques(_text(query),limit)
    def purple_history(self,project_id,query="",limit=50):return _purple.history(project_id,_text(query),limit)
    def purple_save(self,project_id,payload):return _purple.save(project_id,_user_payload(payload),"user")
    def purple_delete(self,uid):return _purple.delete(_text(uid))
    def purple_export(self,project_id,export_format="csv"):
        export_format=_text(export_format).lower() or "csv"
        if export_format=="pdf":
            name=_purple.filename(_store.get(project_id)["name"],"pdf")
            _purple.report_sections(project_id)
            path=_bridge()._save_dialog(self._window,"PDF","pdf",name)
            return _purple.export_pdf(project_id,path) if path else None
        data=_purple.export(project_id,export_format)
        return self._save_text(data,{"csv":"CSV","json":"JSON","html":"HTML"}[data["format"]],data["format"])
    def purple_add_to_report(self,project_id,report_uid):return _purple.add_to_report(project_id,_text(report_uid))
    def _save_text(self,data,label,extension):
        path=_bridge()._save_dialog(self._window,label,extension,data["filename"])
        if not path:return None
        from Cores import crypto_store as _crypto_store
        with _crypto_store.atomic_write(path) as handle:handle.write(data["content"].encode("utf-8-sig" if extension=="csv" else "utf-8"))
        return {"path":path,"count":data["count"]}
class MiniProjectsAPI:
    def binding_state(self,project_uid,target_id=""):return _binding.binding_state(_text(project_uid),_text(target_id))
