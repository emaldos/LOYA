from Cores.Services.scope import gate as _gate
from Cores.Services.scope import store as _store
from Cores.Services.scope import windows as _windows
TEXTS_MAX=500
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _texts(texts):
    if isinstance(texts,str):texts=[texts]
    return [str(text) for text in texts[:TEXTS_MAX] if isinstance(text,(str,int,float))] if isinstance(texts,(list,tuple)) else []
def _context(context):
    context=context if isinstance(context,dict) else {}
    out={"project_uid":_text(context.get("project_uid"))[:60],"target_id":_text(context.get("target_id"))[:120],"path":_text(context.get("path"))[:40]}
    if isinstance(context.get("target_ids"),(list,tuple)):out["target_ids"]=[_text(item)[:120] for item in context["target_ids"][:TEXTS_MAX]]
    secrets=[str(value) for value in context.get("secrets") or [] if isinstance(value,(str,int,float)) and str(value).strip()] if isinstance(context.get("secrets"),(list,tuple)) else []
    if out["target_id"]:
        try:
            from Cores.Services.profiles import resolve as _resolve
            secrets+=list(_resolve.RunContext(target_id=out["target_id"]).secret_values)
        except Exception:pass
    out["secrets"]=secrets
    inputs=context.get("inputs")
    if isinstance(inputs,(list,tuple)):out["inputs"]=[_text(item)[:20] for item in inputs[:10]]
    elif isinstance(inputs,dict):out["inputs"]={"kinds":[_text(item)[:20] for item in (inputs.get("kinds") if isinstance(inputs.get("kinds"),(list,tuple)) else [])[:10]],"program":_text(inputs.get("program"))[:80]}
    return out
def check(texts,context=None):return _gate.public(_gate.evaluate(_texts(texts),_context(context)))
def override(fingerprint,path="run",reason=""):return _gate.override(_text(fingerprint),_text(path),str(reason or ""),"user")
class ScopeAPI:
    def check(self,texts,context=None):return check(texts,context)
    def override(self,fingerprint,path="run",reason=""):return override(fingerprint,path,reason)
    def get(self,owner_kind,owner_ref=""):
        out=_store.get(owner_kind,owner_ref)
        if out["owner_kind"]=="project":
            scope=_gate.build_scope({"project_uid":out["owner_ref"]})
            out["effective"]={"label":scope.label,"enforcement":scope.enforcement,"sources":scope.sources,"dates":[{"start":start,"end":end,"label":label} for start,end,label in scope.dates],"rules":len(scope.rules),"windows":len(scope.windows),"warnings":scope.warnings[:10]}
            out["overrides"]=_store.overrides(out["owner_ref"],20)
        out["defaults"]=_store.global_settings()
        return out
    def save(self,owner_kind,owner_ref,payload,revision=None):return _store.save(owner_kind,owner_ref,payload,revision)
    def defaults(self):return _store.global_settings()
    def set_defaults(self,patch):return _store.set_settings("global","",patch if isinstance(patch,dict) else {})
    def overrides(self,project_uid="",limit=50):return _store.overrides(project_uid,limit)
    def parse_window(self,text):
        window,errors,warnings=_windows.parse_text(text)
        return {"window":window,"errors":errors,"warnings":warnings}
class MiniScopeAPI:
    def check(self,texts,context=None):return check(texts,context)
    def override(self,fingerprint,path="mini",reason=""):return override(fingerprint,path,reason)
