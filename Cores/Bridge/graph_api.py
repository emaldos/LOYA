from Cores.Services import graph_service as _graph
EXPORT_LABELS={"svg":("SVG image","svg","host-graph.svg"),"png":("PNG image","png","host-graph.png")}
class GraphAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def build(self,scope=None):return _graph.build(scope)
    def paths(self,scope=None,start="owned",end="",max_paths=_graph.PATHS_DEFAULT):return _graph.paths(scope,start,end,max_paths)
    def layout_get(self,scope=None):return _graph.layout_get(scope)
    def layout_save(self,scope=None,pins=None):return _graph.layout_save(scope,pins)
    def export_file(self,fmt,data):
        fmt=str(fmt or "").strip().lower()
        if fmt not in EXPORT_LABELS:raise ValueError("Export as svg or png.")
        raw=_graph.export_bytes(fmt,data)
        label,extension,default=EXPORT_LABELS[fmt]
        from Cores.Bridge import api as _api
        path=_api._save_dialog(self._window,label,extension,default)
        if not path:return None
        from Cores import crypto_store as _crypto_store
        with _crypto_store.atomic_write(path) as handle:handle.write(raw)
        return {"path":path,"bytes":len(raw)}
