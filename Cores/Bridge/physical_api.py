import os
from Cores.Services.physical import cards as _cards
from Cores.Services.physical import demo as _demo
from Cores.Services.physical import export_html as _export_html
from Cores.Services.physical import export_pdf as _export_pdf
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import photos as _photos
from Cores.Services.physical import store as _store
from Cores.Services.physical import transfer as _transfer
CANCELLED={"ok":False,"cancelled":True}
ITEM_KEYS=("uid","kind","data","source")+_model.NUMBER_KEYS
def _payload(first,names,rest):
    if isinstance(first,dict):return [first.get(name) for name in names]
    values=[first]+list(rest)
    if len(values)>len(names):raise ValueError("Too many arguments.")
    return values+[None]*(len(names)-len(values))
def _safe_name(name):return "".join(char if char.isalnum() or char in "-_" else "_" for char in _model.text(name,60)).strip("_") or "map"
class PhysicalAPI:
    def __init__(self):self._window=None
    def bind(self,window):self._window=window
    def _save_path(self,uid,label,extension,path=None):
        if path:return os.path.abspath(str(path))
        if self._window is None:raise ValueError("The save dialog is not available.")
        from Cores.Bridge import api as _api
        name=_store.get_map(uid)["map"]["name"]
        return _api._save_dialog(self._window,label,extension,"physical_map_"+_safe_name(name)+"."+extension)
    def _staged(self,staged_id):
        from Cores.Bridge import api as _api
        return _api._staged_path(staged_id)
    def kinds(self,request=None,*rest):return {"kinds":_kinds.catalog(),"categories":[{"id":key,"label":label} for key,label in _kinds.CATEGORIES],"colors":list(_kinds.COLORS),"limits":_model.limits(),"sources":list(_model.SOURCES)}
    def maps(self,request=None,*rest):
        target_id,project_uid=_payload(request,("target_id","project_uid"),rest)
        return _store.maps(target_id or "",project_uid or "")
    def map(self,request=None,*rest):
        uid,=_payload(request,("uid",),rest)
        return _store.get_map(uid)
    def map_save(self,request=None):return _store.map_save(request)
    def map_delete(self,request=None,*rest):
        uid,=_payload(request,("uid",),rest)
        return _store.map_delete(uid)
    def floor_save(self,request=None):return _store.floor_save(request)
    def floor_delete(self,request=None,*rest):
        uid,=_payload(request,("uid",),rest)
        return _store.floor_delete(uid)
    def floors_reorder(self,request=None,*rest):
        map_uid,order=_payload(request,("map_uid","order"),rest)
        return _store.floors_reorder(map_uid,order)
    def items(self,request=None,*rest):
        floor_uid,=_payload(request,("floor_uid",),rest)
        return _store.items(floor_uid)
    def item_save(self,request=None,*rest):
        if isinstance(request,dict) and "item" not in request:request={"floor_uid":request.get("floor_uid"),"item":{key:request[key] for key in ITEM_KEYS if key in request}}
        floor_uid,item=_payload(request,("floor_uid","item"),rest)
        return _store.item_save(floor_uid,item)
    def item_delete(self,request=None,*rest):
        uid,=_payload(request,("uid",),rest)
        return _store.item_delete(uid)
    def items_batch(self,request=None,*rest):
        floor_uid,ops=_payload(request,("floor_uid","ops"),rest)
        return _store.items_batch(floor_uid,ops)
    def item_card(self,request=None,*rest):
        uid,=_payload(request,("uid",),rest)
        return _cards.card(uid)
    def photo_attach(self,request=None,*rest):
        item_uid,staged_id=_payload(request,("item_uid","staged_id"),rest)
        path=self._staged(staged_id)
        return _photos.attach(item_uid,_photos.read_staged(path),os.path.basename(path))
    def photo_remove(self,request=None,*rest):
        item_uid,=_payload(request,("item_uid",),rest)
        return _photos.remove(item_uid)
    def thumbnail(self,request=None,*rest):
        ref,target_id=_payload(request,("ref","target_id"),rest)
        return _photos.thumbnail(ref,target_id or "")
    def floor_background(self,request=None,*rest):
        floor_uid,staged_id,clear=_payload(request,("floor_uid","staged_id","clear"),rest)
        if clear is True:return _photos.background_clear(floor_uid)
        path=self._staged(staged_id)
        return _photos.background_set(floor_uid,_photos.read_staged(path),os.path.basename(path))
    def floor_background_get(self,request=None,*rest):
        floor_uid,=_payload(request,("floor_uid",),rest)
        return _photos.background_get(floor_uid)
    def export_html(self,request=None,*rest):
        map_uid,include_photos,unmask,theme=_payload(request,("map_uid","include_photos","unmask","theme"),rest)
        path=self._save_path(map_uid,"HTML","html")
        if not path:return dict(CANCELLED)
        return _export_html.export_html(map_uid,path,include_photos is True,unmask is True,theme or "dark")
    def export_pdf(self,request=None,*rest):
        map_uid,include_photos,unmask=_payload(request,("map_uid","include_photos","unmask"),rest)
        path=self._save_path(map_uid,"PDF","pdf")
        if not path:return dict(CANCELLED)
        return _export_pdf.export_pdf(map_uid,path,include_photos is True,unmask is True,"auto")
    def export_json(self,request=None,*rest):
        map_uid,include_photos,unmask=_payload(request,("map_uid","include_photos","unmask"),rest)
        path=self._save_path(map_uid,"JSON","json")
        if not path:return dict(CANCELLED)
        return _transfer.export_json(map_uid,path,unmask is True,include_photos is True)
    def import_json(self,request=None,*rest):
        staged_id,target_id,project_uid=_payload(request,("staged_id","target_id","project_uid"),rest)
        _model.require_unlocked()
        if staged_id:path=self._staged(staged_id)
        else:
            if self._window is None:raise ValueError("The file dialog is not available.")
            from Cores.Bridge import api as _api
            paths=_api._open_dialog(self._window,"JSON","json")
            if not paths:return dict(CANCELLED)
            path=paths[0]
        if os.path.getsize(path)>_transfer.FILE_MAX_BYTES:raise ValueError("That map file is larger than "+str(_transfer.FILE_MAX_BYTES//(1024*1024))+" MB.")
        with open(path,"rb") as handle:raw=handle.read()
        return _transfer.import_json(raw,target_id or "",project_uid or "")
    def data_sources(self,request=None,*rest):
        map_uid,target_id,kind,query,offset,limit,reveal=_payload(request,("map_uid","target_id","kind","query","offset","limit","reveal"),rest)
        from Cores.Services.physical import sources as _sources
        return _sources.data_sources(map_uid or "",target_id or "",kind,query,offset,limit,reveal is True)
    def demo_create(self,request=None,*rest):
        target_id,=_payload(request,("target_id",),rest)
        return _demo.create(target_id or "")
    def demo_remove(self,request=None):return _demo.remove()
    def demo_state(self,request=None):return {"maps":_demo.existing()}
