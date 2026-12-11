import os
from Cores.Services import evidence_manifest as _manifest
REPORT_EXTENSIONS=("pdf","docx","html","zip","json","csv","xlsx","sarif","md")
PREVIEW_ROWS=300
def _scope(scope):
    scope=scope if isinstance(scope,dict) else {}
    report_id=scope.get("report_id")
    if report_id in (None,"",0,"0"):report_id=None
    project_uid=str(scope.get("project_uid") or "").strip() or None
    if report_id is None and project_uid is None:raise ValueError("Choose a project or a report for the manifest.")
    return project_uid,report_id
class EvidenceManifestAPI:
    def __init__(self):
        self._window=None
        self._picked={}
    def bind(self,window):self._window=window
    def key_status(self):return _manifest.key_status()
    def rotate_key(self):return _manifest.rotate_key()
    def export_public_key(self,key_id=None):
        from Cores.Bridge import api as _api
        pem=_manifest.public_key_pem(key_id)
        fingerprint=next((key["fingerprint"] for key in [_manifest.key_status()["active"]]+_manifest.key_status()["retired"] if key and (not key_id or key_id in (key["id"],key["fingerprint"]))),"")
        out=_api._save_dialog(self._window,"Public key","pem","loya-manifest-public-key-"+fingerprint[:8]+".pem")
        if not out or not pem:return None
        return _manifest.export_public_key(out,key_id)
    def preview(self,scope):
        project_uid,report_id=_scope(scope)
        manifest=_manifest.preview(project_uid,report_id)
        rows=[{"name":entry["name"],"kind":entry["kind"],"size":entry["size"],"sealed_at":entry["sealed_at"],"integrity":entry["integrity"]} for entry in manifest["evidence"][:PREVIEW_ROWS]]
        return {"scope":manifest["scope"],"counts":manifest["counts"],"evidence":rows,"key":_manifest.key_status()}
    def pick_files(self):
        import webview
        from Cores.Bridge import api as _api
        paths=self._window.create_file_dialog(webview.FileDialog.OPEN,directory=_api._dialog_dir(),allow_multiple=True,file_types=(_api._file_types("Report files",*REPORT_EXTENSIONS),))
        if not paths:return []
        paths=[paths] if isinstance(paths,str) else list(paths)
        _api._remember_dialog_dir(os.path.dirname(paths[0]))
        picked=[]
        for path in paths:
            real=os.path.realpath(str(path))
            if os.path.islink(str(path)) or not os.path.isfile(real):continue
            self._picked[real]=True
            picked.append({"path":real,"name":os.path.basename(real),"size":os.path.getsize(real)})
        return picked
    def export(self,scope,files=None,options=None):
        from Cores.Bridge import api as _api
        project_uid,report_id=_scope(scope)
        options=options if isinstance(options,dict) else {}
        chosen=[]
        for path in files if isinstance(files,(list,tuple)) else []:
            real=os.path.realpath(str(path or ""))
            if real not in self._picked or not os.path.isfile(real):raise ValueError("A chosen file is no longer available. Choose it again.")
            chosen.append(real)
        folder=_api._folder_dialog(self._window)
        if not folder:return None
        return _manifest.export_to_folder(folder,project_uid,report_id,chosen,include_evidence_files=options.get("include_evidence_files") is True)
    def history(self):return _manifest.history()
    def verify(self,manifest_uid):return _manifest.verify_stored(manifest_uid)
