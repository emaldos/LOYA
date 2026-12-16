import os,threading,uuid
from Cores.Services import chain_packs as _packs
_PENDING_MAX=3
class ChainPacksAPI:
    def __init__(self):
        self._window=None
        self._pending={}
        self._lock=threading.Lock()
    def bind(self,window):
        self._window=window
    def export_file(self,spec=None):
        from Cores.Bridge import api as _api
        spec=spec if isinstance(spec,dict) else {}
        chain_ids=spec.get("chains") if isinstance(spec.get("chains"),list) else []
        if not chain_ids:raise ValueError("Pick the chains to put in the pack.")
        if self._window is None:raise ValueError("The file dialog is not available.")
        default_name=_packs.file_name({"name":spec.get("name") or "chain-pack"})
        path=_api._save_dialog(self._window,"LOYA chain pack",_packs.EXTENSION,default_name)
        if not path:return {"ok":False,"path":""}
        return _packs.export_to(path if isinstance(path,str) else path[0],chain_ids,spec.get("name") or "",spec.get("author") or "")
    def _keep(self,raw,name):
        token=uuid.uuid4().hex
        with self._lock:
            self._pending[token]=(raw,name)
            for old in list(self._pending)[:-_PENDING_MAX]:self._pending.pop(old,None)
        return token
    def import_pick(self):
        from Cores.Bridge import api as _api
        if self._window is None:raise ValueError("The file dialog is not available.")
        paths=_api._open_dialog(self._window,"LOYA chain pack",_packs.EXTENSION)
        if not paths:return {"ok":False}
        path=paths if isinstance(paths,str) else paths[0]
        raw=_packs.read_file(path)
        info=_packs.preview(raw)
        return dict(info,token=self._keep(raw,os.path.basename(path)),file=os.path.basename(path))
    def import_apply(self,token,options=None):
        with self._lock:item=self._pending.pop(str(token or ""),None)
        if item is None:raise ValueError("Pick the pack again: the import expired.")
        return _packs.apply(item[0],options if isinstance(options,dict) else {})
    def import_cancel(self,token):
        with self._lock:return self._pending.pop(str(token or ""),None) is not None
