from Cores.Services import targets_service as _targets_service
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import erase as _erase
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import held as _held
from Cores.Services.osint import merged as _merged
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import quick as _quick
from Cores.Services.osint import view as _view
class OsintAPI:
    def __init__(self):self._window=None
    def bind(self,window):self._window=window
    def _store(self):return _targets_service.Store()
    def _context(self,target_id):
        target_id=_model.clean_target_id(target_id)
        store=self._store()
        return store,target_id,_actions.row_of(store,target_id)
    def view(self,target_id,filters=None):
        store,target_id,row=self._context(target_id)
        return _view.view(store.profile_id,row,filters)
    def entity(self,target_id,ref):
        store,target_id,row=self._context(target_id)
        return _view.entity(store.profile_id,row,ref)
    def timeline(self,target_id,since="",until="",types=None,sources=None):
        store,target_id,row=self._context(target_id)
        return _view.timeline(store.profile_id,row,since,until,types,sources)
    def graph(self,target_id,options=None):
        store,target_id,row=self._context(target_id)
        return _graph.graph(store.profile_id,row,options)
    def target_graph(self,target_id,options=None):
        store,target_id,row=self._context(target_id)
        return _merged.target_graph(store.profile_id,row,options)
    def paths(self,target_id,start_ref,end_ref,max_hops=4,relations=None,include_derived=True):
        store,target_id,row=self._context(target_id)
        return _graph.paths(store.profile_id,row,start_ref,end_ref,max_hops,relations,include_derived is not False)
    def layout_get(self,target_id):
        store,target_id,_row=self._context(target_id)
        return _graph.layout_get(store.profile_id,target_id)
    def layout_save(self,target_id,pins):
        store,target_id,_row=self._context(target_id)
        return _graph.layout_save(store.profile_id,target_id,pins)
    def link_add(self,target_id,from_ref,to_ref,relation,confidence="unrated",note=""):
        store,target_id,_row=self._context(target_id)
        return _actions.link_add(store,target_id,from_ref,to_ref,relation,confidence,note)
    def link_remove(self,target_id,link_id):
        store,target_id,_row=self._context(target_id)
        return _actions.link_remove(store,target_id,link_id)
    def set_confidence(self,target_id,refs,level):
        store,target_id,_row=self._context(target_id)
        return _actions.set_confidence(store,target_id,refs,level)
    def merge(self,target_id,keep_ref,drop_ref):
        store,target_id,_row=self._context(target_id)
        return _actions.merge(store,target_id,keep_ref,drop_ref)
    def held_list(self,target_id):
        store,target_id,_row=self._context(target_id)
        return _actions.held_list(store,target_id)
    def review_decide(self,target_id,ids,action,reason="",into_ref=""):
        store,target_id,_row=self._context(target_id)
        return _actions.review_decide(store,target_id,ids,action,reason,into_ref)
    def quick_add(self,target_id,line,preview_only=False):
        store,target_id,_row=self._context(target_id)
        return _actions.quick_add(store,target_id,line,bool(preview_only))
    def extract(self,text):return _quick.extract(text)
    def paste_commit(self,target_id,lines,preview_only=False):
        store,target_id,_row=self._context(target_id)
        return _actions.paste_commit(store,target_id,lines,bool(preview_only))
    def review_retype(self,target_id,held_id,new_type):
        store,target_id,_row=self._context(target_id)
        return _actions.review_retype(store,target_id,held_id,new_type)
    def monitors(self,target_id):
        store,target_id,_row=self._context(target_id)
        return _actions.monitors(store,target_id)
    def authorization(self,target_id):
        store,target_id,_row=self._context(target_id)
        return _policy.authorization(store.profile_id,target_id)
    def authorize(self,target_id,project_uid,reference,valid_until):
        store,target_id,_row=self._context(target_id)
        return _policy.authorize(store.profile_id,target_id,project_uid,reference,valid_until,"operator")
    def erase(self,target_id,confirm_name):
        store,target_id,_row=self._context(target_id)
        return _erase.erase(store,target_id,confirm_name)
    def export_csv(self,target_id,mode="masked"):
        store,target_id,_row=self._context(target_id)
        return _actions.export_csv(store,target_id,mode)
    def overview(self):return _actions.overview(self._store())
    def notice_ack(self,workspace_id=""):
        store=self._store()
        workspace=_model.text(workspace_id,120) or store.profile_id
        if workspace!=store.profile_id:raise ValueError("Open that workspace first.")
        return _policy.acknowledge_notice(workspace)
    def delete(self,target_id,refs,revision=None):
        store,target_id,_row=self._context(target_id)
        return _actions.delete(store,target_id,refs,revision)
    def export_csv_file(self,target_id,mode="masked"):
        store,target_id,row=self._context(target_id)
        mode=_model.text(mode,10).lower() or "masked"
        if mode not in ("masked","full"):raise ValueError("Choose masked or full.")
        if self._window is None:raise ValueError("The save dialog is not available.")
        from Cores.Bridge import api as _api
        safe="".join(char if char.isalnum() or char in "-_" else "_" for char in _model.text(row.get("name"),60)) or "profile"
        path=_api._save_dialog(self._window,"CSV","csv","osint_"+safe+("_full" if mode=="full" else "_masked")+".csv")
        if not path:return None
        return _actions.export_csv_file(store,target_id,path,mode)
    def settings_get(self):
        from Cores.Services import settings_service as _settings_service
        return {"settings":_settings_service.get_osint_settings()}
    def settings_save(self,patch):
        from Cores.Services import settings_service as _settings_service
        return {"settings":_settings_service.set_osint_settings(patch)}
    def meta(self):return {"entity_types":list(_model.ENTITY_TYPES),"relations":[{"id":relation,"label":_model.RELATION_LABELS[relation],"symmetric":relation in _model.SYMMETRIC_RELATIONS} for relation in _model.RELATIONS],"confidence":list(_model.CONFIDENCE_LEVELS),"origins":list(_model.ORIGINS),"held_reasons":list(_held.REASONS),"retype_types":list(_actions.RETYPE_TYPES),"personal_mail_domains":sorted(_policy._personal_domains()),"paste_types":list(_actions.PASTE_TYPES),"keep_reasons":list(_policy.KEEP_REASONS),"third_party_sources":list(_model.THIRD_PARTY_SOURCES),"settings":_model.settings()}
