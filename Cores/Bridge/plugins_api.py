import os,threading,uuid
from Cores.Services.plugins import manifest as _manifest
from Cores.Services.plugins import service as _plugins
_PENDING_MAX=3
def _field(request,key,default=None):return request.get(key,default) if isinstance(request,dict) else default
class PluginsAPI:
    def __init__(self):
        self._window=None
        self._pending={}
        self._lock=threading.Lock()
    def bind(self,window):
        self._window=window
    def _dialog_window(self):
        if self._window is not None:return self._window
        try:
            import webview
            return webview.windows[0] if webview.windows else None
        except Exception:return None
    def overview(self):return _plugins.overview()
    def _keep(self,files,name):
        token=uuid.uuid4().hex
        with self._lock:
            self._pending[token]=(files,name)
            for old in list(self._pending)[:-_PENDING_MAX]:self._pending.pop(old,None)
        return token
    def _preview(self,path):
        view,files=_plugins.preview_path(path)
        name=os.path.basename(os.path.normpath(path))
        return dict(view,token=self._keep(files,name),file=name)
    def pick_file(self):
        from Cores.Bridge import api as _api
        window=self._dialog_window()
        if window is None:raise ValueError("The file dialog is not available.")
        paths=_api._open_dialog(window,"LOYA plugin",_manifest.EXTENSION,("zip",))
        if not paths:return {"ok":False}
        return self._preview(paths if isinstance(paths,str) else paths[0])
    def pick_folder(self):
        from Cores.Bridge import api as _api
        window=self._dialog_window()
        if window is None:raise ValueError("The folder dialog is not available.")
        folder=_api._folder_dialog(window)
        if not folder:return {"ok":False}
        return self._preview(folder)
    def install(self,request=None):
        token=str(_field(request,"token","") or "")
        with self._lock:item=self._pending.get(token)
        if item is None:raise ValueError("Pick the plugin again: the preview expired.")
        result=_plugins.install(item[0],{"digest":_field(request,"digest","")})
        with self._lock:self._pending.pop(token,None)
        return result
    def trust_key(self,request=None):return _plugins.trust_key(_field(request,"public_key",""),_field(request,"fingerprint",""),_field(request,"label",""))
    def trust_and_preview(self,request=None):
        token=str(_field(request,"token","") or "")
        with self._lock:item=self._pending.get(token)
        if item is None:raise ValueError("Pick the plugin again: the preview expired.")
        trusted=_plugins.trust_key(_field(request,"public_key",""),_field(request,"fingerprint",""),_field(request,"label",""))
        view=_plugins.inspect(item[0])
        return dict(view,token=token,file=item[1],trusted=trusted)
    def untrust_key(self,request=None):return _plugins.untrust_key(_field(request,"fingerprint","") if isinstance(request,dict) else request)
    def cancel(self,request=None):
        token=str(_field(request,"token","") if isinstance(request,dict) else request or "")
        with self._lock:return self._pending.pop(token,None) is not None
    def enable(self,request=None):return _plugins.enable(_field(request,"id",""),_field(request,"permissions"))
    def disable(self,request=None):return _plugins.disable(_field(request,"id","") if isinstance(request,dict) else request)
    def remove(self,request=None):return _plugins.remove(_field(request,"id","") if isinstance(request,dict) else request)
