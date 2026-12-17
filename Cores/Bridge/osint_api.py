import threading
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
from Cores.Services.osint import detect as _detect
from Cores.Services.osint import images as _images
from Cores.Services.osint import studio as _studio
from Cores.Services.osint import suggest as _suggest
def _payload(first,names,rest):
    if isinstance(first,dict):
        unknown=[key for key in first if key not in names]
        if unknown:raise ValueError("Unknown argument "+_model.text(unknown[0],40)+".")
        return [first.get(name) for name in names]
    values=[first]+list(rest)
    if len(values)>len(names):raise ValueError("Too many arguments.")
    return values+[None]*(len(names)-len(values))
class OsintAPI:
    def __init__(self):
        self._window=None
        self._cached_store=None
        self._cached_signature=None
        self._store_lock=threading.Lock()
    def bind(self,window):self._window=window
    def _store(self):
        with self._store_lock:
            active=_targets_service.active_profile_id()
            signature=_targets_service.store_signature(active)
            if self._cached_store is None or self._cached_signature!=signature or self._cached_store.profile_id!=active:
                self._cached_store=_targets_service.Store(active)
                self._cached_signature=_targets_service.store_signature(active)
            return self._cached_store
    def _context(self,target_id):
        target_id=_model.clean_target_id(target_id)
        store=self._store()
        return store,target_id,_actions.row_of(store,target_id)
    def view(self,target_id,filters=None):
        store,target_id,row=self._context(target_id)
        return _view.view(store.profile_id,row,filters,True)
    def entity(self,target_id,ref):
        store,target_id,row=self._context(target_id)
        return _view.entity(store.profile_id,row,ref,True)
    def timeline(self,target_id,since="",until="",types=None,sources=None):
        store,target_id,row=self._context(target_id)
        return _view.timeline(store.profile_id,row,since,until,types,sources)
    def graph(self,target_id,options=None):
        store,target_id,row=self._context(target_id)
        return _graph.graph(store.profile_id,row,options,True)
    def target_graph(self,target_id,options=None):
        store,target_id,row=self._context(target_id)
        return _merged.target_graph(store.profile_id,row,options,True)
    def paths(self,target_id,start_ref,end_ref,max_hops=4,relations=None,include_derived=True):
        store,target_id,row=self._context(target_id)
        return _graph.paths(store.profile_id,row,start_ref,end_ref,max_hops,relations,include_derived is not False,True)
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
    def link_note(self,target_id,*rest):
        target_id,link_id,note=_payload(target_id,("target_id","link_id","note"),rest)
        store,target_id,_row=self._context(target_id)
        return _actions.link_note(store,target_id,link_id,note or "")
    def link_accept(self,target_id,*rest):
        target_id,link_id=_payload(target_id,("target_id","link_id"),rest)
        store,target_id,_row=self._context(target_id)
        return _actions.link_accept(store,target_id,link_id)
    def _export_graph(self,kind,label,payload,rest):
        from Cores.Services.osint import graph_export as _graph_export
        target_id,include_photos,unmask,positions,theme=_payload(payload,("target_id","include_photos","unmask","positions","theme"),rest)
        store,target_id,row=self._context(target_id)
        options={"include_photos":include_photos is True,"unmask":unmask is True,"positions":positions if isinstance(positions,dict) else {}}
        if theme:options["theme"]=theme
        _graph_export.clean_options(options)
        if self._window is None:raise ValueError("The save dialog is not available.")
        from Cores.Bridge import api as _api
        path=_api._save_dialog(self._window,label,kind,_graph_export.default_name(row,{"masked":unmask is not True},kind))
        if not path:return None
        return (_graph_export.export_html if kind=="html" else _graph_export.export_pdf)(store,target_id,path,options)
    def export_html(self,target_id,*rest):return self._export_graph("html","HTML",target_id,rest)
    def export_pdf(self,target_id,*rest):return self._export_graph("pdf","PDF",target_id,rest)
    def demo_status(self):
        from Cores.Services.osint import demo as _demo
        return _demo.status(self._store())
    def demo_create(self):
        from Cores.Services.osint import demo as _demo
        made=_demo.create(self._store())
        with self._store_lock:self._cached_store=None
        return made
    def demo_remove(self):
        from Cores.Services.osint import demo as _demo
        gone=_demo.remove(self._store())
        with self._store_lock:self._cached_store=None
        return gone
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
        return {"settings":dict(_settings_service.get_osint_settings(),**_model.studio_settings())}
    def settings_save(self,patch):
        from Cores.Services import settings_service as _settings_service
        patch=dict(patch) if isinstance(patch,dict) else patch
        studio={key:patch.pop(key) for key in list(patch) if key in _model.STUDIO_DEFAULTS} if isinstance(patch,dict) else {}
        if studio:_model.save_studio_settings(studio)
        saved=_settings_service.set_osint_settings(patch) if patch or not studio else _settings_service.get_osint_settings()
        return {"settings":dict(saved,**_model.studio_settings())}
    def node_create(self,target_id,*rest):
        target_id,type_name,value,fields,position,link=_payload(target_id,("target_id","type","value","fields","position","link"),rest)
        store,target_id,_row=self._context(target_id)
        return _studio.node_create(store,target_id,type_name,value,fields,position,link)
    def relations_for(self,from_type,*rest):
        from_type,to_type=_payload(from_type,("from_type","to_type"),rest)
        return _studio.relations_for(from_type,to_type)
    def linked_types(self,type_name,*rest):
        type_name,=_payload(type_name,("type",),rest)
        return _studio.linked_types(type_name)
    def image_attach(self,target_id,*rest):
        target_id,staged_id,name,ref=_payload(target_id,("target_id","staged_id","name","ref"),rest)
        store,target_id,_row=self._context(target_id)
        from Cores.Bridge import api as _api
        path=_api._staged_path(staged_id)
        import os
        if os.path.getsize(path)>_images.IMAGE_MAX_BYTES:raise ValueError("The image is larger than 10 MB.")
        with open(path,"rb") as handle:raw=handle.read()
        return _studio.image_attach(store,target_id,raw,name or os.path.basename(path),ref or "")
    def thumbnail(self,ref,*rest):
        ref,target_id=_payload(ref,("ref","target_id"),rest)
        store=self._store()
        return _images.thumbnail(store.profile_id,ref,_model.clean_target_id(target_id) if target_id else "")
    def detect(self,value,*rest):
        value,=_payload(value,("value",),rest)
        return _detect.detect(value)
    def suggestions(self,target_id,*rest):
        target_id,=_payload(target_id,("target_id",),rest)
        store,target_id,_row=self._context(target_id)
        return _suggest.suggestions(store,target_id)
    def suggestion_decide(self,suggestion_id,*rest):
        suggestion_id,action,target_id=_payload(suggestion_id,("id","action","target_id"),rest)
        store=self._store()
        _model.require_unlocked()
        found=_suggest.find(store.profile_id,_model.clean_ids([suggestion_id],1)[0])
        if target_id and _model.clean_target_id(target_id)!=found:raise ValueError(_suggest.GONE)
        _actions.row_of(store,found)
        return _suggest.decide(store,found,suggestion_id,action)
    def summary(self,target_id,*rest):
        target_id,=_payload(target_id,("target_id",),rest)
        store,target_id,_row=self._context(target_id)
        return _studio.summary(store,target_id)
    def _library_call(self,payload,names,rest):
        values=_payload(payload,names,rest)
        store,target_id,_row=self._context(values[0])
        return store,target_id,values[1:]
    def data_sources(self,target_id,*rest):
        from Cores.Services.osint import sources as _sources
        store,target_id,(kind,query,offset,limit,layer_uid,reveal)=self._library_call(target_id,("target_id","kind","query","offset","limit","layer_uid","reveal"),rest)
        return _sources.data_sources(store,target_id,kind,query,offset,limit,layer_uid,reveal is True)
    def reference_add(self,target_id,*rest):
        from Cores.Services.osint import sources as _sources
        store,target_id,(layer_uid,ref,position,with_children,link_to,relation,reveal)=self._library_call(target_id,("target_id","layer_uid","ref","position","with_children","link_to","relation","reveal"),rest)
        return _sources.reference_add(store,target_id,layer_uid,ref,position,with_children is True,link_to,relation,reveal is True)
    def reference_remove(self,target_id,*rest):
        from Cores.Services.osint import sources as _sources
        store,target_id,(layer_uid,refs)=self._library_call(target_id,("target_id","layer_uid","refs"),rest)
        return _sources.reference_remove(store,target_id,layer_uid,refs)
    def network_view(self,target_id,*rest):
        from Cores.Services.osint import sources as _sources
        store,target_id,(layer_uid,sync,reveal)=self._library_call(target_id,("target_id","layer_uid","sync","reveal"),rest)
        return _sources.network_view(store,target_id,layer_uid,sync,reveal is True)
    def library(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,_rest=self._library_call(target_id,("target_id",),rest)
        return _library.library(store.profile_id,target_id)
    def folder_save(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,name,parent_uid)=self._library_call(target_id,("target_id","uid","name","parent_uid"),rest)
        return _library.folder_save(store.profile_id,target_id,uid,name,parent_uid)
    def folder_delete(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,force)=self._library_call(target_id,("target_id","uid","force"),rest)
        return _library.folder_delete(store.profile_id,target_id,uid,force is True)
    def folder_move(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,parent_uid,position)=self._library_call(target_id,("target_id","uid","parent_uid","position"),rest)
        return _library.folder_move(store.profile_id,target_id,uid,parent_uid,position)
    def layer_save(self,request,*rest):
        from Cores.Services.osint import library as _library
        if not isinstance(request,dict) or rest:raise ValueError("Send the layer to save.")
        unknown=[key for key in request if key not in ("target_id","uid","name","folder_uid","items","links","extra_links","pins","filters","view_mode","category")]
        if unknown:raise ValueError("Unknown argument "+_model.text(unknown[0],40)+".")
        store,target_id,_row=self._context(request.get("target_id"))
        return _library.layer_save(store,target_id,request)
    def layer_get(self,layer_uid,*rest):
        from Cores.Services.osint import sources as _sources
        layer_uid,target_id,reveal=_payload(layer_uid,("layer_uid","target_id","reveal"),rest)
        return _sources.layer_get(self._store(),layer_uid,target_id,reveal is True)
    def layer_delete(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,)=self._library_call(target_id,("target_id","uid"),rest)
        return _library.layer_delete(store.profile_id,target_id,uid)
    def layer_duplicate(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,name,folder_uid)=self._library_call(target_id,("target_id","uid","name","folder_uid"),rest)
        return _library.layer_duplicate(store.profile_id,target_id,uid,name,folder_uid)
    def layer_move(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(uid,folder_uid,position)=self._library_call(target_id,("target_id","uid","folder_uid","position"),rest)
        return _library.layer_move(store.profile_id,target_id,uid,folder_uid,position)
    def library_search(self,target_id,*rest):
        from Cores.Services.osint import library as _library
        store,target_id,(query,)=self._library_call(target_id,("target_id","query"),rest)
        return _library.library_search(store.profile_id,target_id,query)
    def layer_search(self,layer_uid,*rest):
        from Cores.Services.osint import sources as _sources
        layer_uid,query,target_id,reveal=_payload(layer_uid,("layer_uid","query","target_id","reveal"),rest)
        return _sources.layer_search(self._store(),layer_uid,query,target_id,reveal is True)
    def meta(self):return {"entity_types":list(_model.ENTITY_TYPES),"relations":[{"id":relation,"label":_model.RELATION_LABELS[relation],"symmetric":relation in _model.SYMMETRIC_RELATIONS} for relation in _model.RELATIONS],"confidence":list(_model.CONFIDENCE_LEVELS),"origins":list(_model.ORIGINS),"held_reasons":list(_held.REASONS),"retype_types":list(_actions.RETYPE_TYPES),"personal_mail_domains":sorted(_policy._personal_domains()),"paste_types":list(_actions.PASTE_TYPES),"keep_reasons":list(_policy.KEEP_REASONS),"third_party_sources":list(_model.THIRD_PARTY_SOURCES),"settings":dict(_model.settings(),**_model.studio_settings()),"node_types":list(_model.NODE_TYPES),"create_types":list(_model.CREATE_TYPES),"studio":True}
