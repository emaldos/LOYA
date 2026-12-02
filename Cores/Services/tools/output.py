from Cores.Services.tools import registry as _registry
from Cores.Services.tools import store as _store
LABEL_MAX=120
def _targets_store():
    from Cores.Services import targets_service as _targets
    return _targets.Store()
def targets(store=None):
    from Cores.Services import targets_service as _targets
    return [{"id":target.get("id"),"name":target.get("name") or "","status":target.get("status") or ""} for target in _targets.visible_targets((store or _targets_store()).targets) if target.get("id")]
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,str(detail)[:600],success)
    except Exception:pass
def preview(tool_id,target_id,text,store=None,label=""):
    from Cores.Services import scan_import as _scan_import
    from Cores.Services.profiles import ingest as _ingest
    view=_store.get(tool_id)
    target_id=str(target_id or "").strip()
    if not target_id:raise ValueError("Choose the profile the output goes into.")
    parsed=_registry.parse_output(view,text)
    batch=_scan_import.profile_batch(parsed,{},(str(label or "").strip() or "%s output"%view["name"])[:LABEL_MAX])
    result=_ingest.preview(target_id,batch,"operator",store or _targets_store())
    result.update(destination="profile",format_label=_scan_import.FORMAT_LABELS.get(parsed["format"],parsed["format"]),host_count=parsed.get("host_count",len(parsed["hosts"])),port_count=parsed.get("port_count",0),finding_count=parsed.get("finding_count",0),tool_id=view["id"],tool_name=view["name"],integration=_registry.spec_for(view)["key"])
    return result
def apply(plan_id,choices=None,store=None,tool_id=""):
    from Cores.Services import scan_import as _scan_import
    choices=dict(choices) if isinstance(choices,dict) else {}
    choices["destination"]="profile"
    try:summary=_scan_import.apply(str(plan_id or ""),choices,store or _targets_store())
    except ValueError as error:
        _audit("tool_output_import","%s: %s"%(tool_id or "tool",error),False)
        raise
    counts=summary.get("counts") if isinstance(summary,dict) else None
    _audit("tool_output_import","%s into %s: %s"%(tool_id or "tool",summary.get("target_id","") if isinstance(summary,dict) else "",counts if isinstance(counts,dict) else ""),True)
    return summary
