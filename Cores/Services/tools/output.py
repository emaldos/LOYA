import base64,hashlib,os,secrets,threading,time
from Cores.Services.tools import registry as _registry
from Cores.Services.tools import store as _store
LABEL_MAX=120
OPTION_KEYS=("email","username","base_url","folder")
OPTION_MAX=500
SCREENSHOT_TTL_SECONDS=1800
SCREENSHOT_STASH_MAX=8
TOKEN_LENGTH=32
_shots={}
_shots_lock=threading.Lock()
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
def clean_options(options):
    options=options if isinstance(options,dict) else {}
    out={}
    for key in OPTION_KEYS:
        value=options.get(key)
        if isinstance(value,str) and value.strip() and "\x00" not in value:out[key]=value.strip()[:OPTION_MAX]
    return out
def stash_screenshots(items):
    items=[dict(item) for item in items or [] if isinstance(item,dict) and item.get("path") and item.get("sha256")]
    if not items:return ""
    now=time.time()
    token=secrets.token_hex(TOKEN_LENGTH//2)
    with _shots_lock:
        for old in [key for key,entry in _shots.items() if now-entry["at"]>SCREENSHOT_TTL_SECONDS]:_shots.pop(old,None)
        while len(_shots)>=SCREENSHOT_STASH_MAX:_shots.pop(min(_shots,key=lambda key:_shots[key]["at"]),None)
        _shots[token]={"at":now,"items":items}
    return token
def stage_screenshots(plan_id):
    from Cores.Services import scan_import as _scan_import
    items=_scan_import.plan_screenshots(str(plan_id or ""))
    token=stash_screenshots(items)
    return {"token":token,"count":len(items) if token else 0}
def _read_shot(item):
    path=str(item.get("path") or "")
    if not path or os.path.islink(path) or not os.path.isfile(path):return None,"The screenshot file is gone."
    with open(path,"rb") as handle:raw=handle.read()
    if hashlib.sha256(raw).hexdigest()!=str(item.get("sha256") or ""):return None,"The screenshot changed after the preview."
    return raw,""
def attach_screenshots(token,project_uid="",label=""):
    token=str(token or "")
    with _shots_lock:entry=_shots.pop(token,None)
    if not entry or time.time()-entry["at"]>SCREENSHOT_TTL_SECONDS:return {"saved":0,"skipped":0,"uids":[],"problems":["The screenshots expired. Import the report again to attach them."] if token else []}
    from Cores.Services import evidence_service as _evidence
    from Cores.Services import screenshot_compare as _compare
    saved=[];problems=[];skipped=0;changed=0
    for item in entry["items"]:
        try:
            raw,problem=_read_shot(item)
            if raw is None:
                skipped+=1
                if len(problems)<20:problems.append(problem)
                continue
            name=os.path.basename(str(item.get("path")))
            title=("%s: %s"%(label,item.get("url")) if label else str(item.get("url") or name))[:200]
            evidence=_evidence.save_image(name,base64.b64encode(raw).decode("ascii"),title,str(project_uid or ""))
            saved.append(str(evidence.get("uid") or ""))
            found=_compare.record_safely(evidence,str(item.get("url") or ""),raw)
            if found and found.get("flagged"):changed+=1
        except (OSError,ValueError) as error:
            skipped+=1
            if len(problems)<20:problems.append(str(error)[:200])
    _audit("osint_screenshots","%d screenshot%s attached as evidence, %d skipped"%(len(saved),"" if len(saved)==1 else "s",skipped),True)
    return {"saved":len(saved),"skipped":skipped,"uids":saved,"problems":problems,"changed":changed}
def preview(tool_id,target_id,text,store=None,label="",options=None):
    from Cores.Services import scan_import as _scan_import
    from Cores.Services.profiles import ingest as _ingest
    view=_store.get(tool_id)
    target_id=str(target_id or "").strip()
    if not target_id:raise ValueError("Choose the profile the output goes into.")
    options=clean_options(options)
    label=str(label or "").strip()
    if label:options.setdefault("file_name",label)
    parsed=_registry.parse_output(view,text,options)
    shown=_scan_import.without_secrets(parsed)
    fmt=parsed["format"]
    osint=_scan_import.is_osint(fmt)
    batch_options={"raw_output":str(text or "")} if osint and str(text or "").strip() else {}
    batch=_scan_import.profile_batch(parsed,batch_options,(label or "%s output"%view["name"])[:LABEL_MAX])
    result=_ingest.preview(target_id,batch,"operator",store or _targets_store())
    screenshots=shown.get("screenshots") or []
    result.update(destination="profile",format_label=_scan_import.FORMAT_LABELS.get(fmt,fmt),host_count=shown.get("host_count",len(shown["hosts"])),port_count=shown.get("port_count",0),finding_count=shown.get("finding_count",0),record_count=shown.get("record_count",0),held_count=len(shown.get("held") or []),credential_count=len(shown.get("credentials") or []),screenshot_count=len(screenshots),osint_review=osint,raw_kept=bool(batch_options),tool_id=view["id"],tool_name=view["name"],integration=_registry.spec_for(view)["key"])
    token=stash_screenshots(parsed.get("screenshots"))
    if token:result["screenshots_token"]=token
    return result
def apply(plan_id,choices=None,store=None,tool_id="",screenshots_token="",project_uid=""):
    from Cores.Services import scan_import as _scan_import
    choices=dict(choices) if isinstance(choices,dict) else {}
    choices["destination"]="profile"
    try:summary=_scan_import.apply(str(plan_id or ""),choices,store or _targets_store())
    except ValueError as error:
        _audit("tool_output_import","%s: %s"%(tool_id or "tool",error),False)
        raise
    counts=summary.get("counts") if isinstance(summary,dict) else None
    _audit("tool_output_import","%s into %s: %s"%(tool_id or "tool",summary.get("target_id","") if isinstance(summary,dict) else "",counts if isinstance(counts,dict) else ""),True)
    if screenshots_token and isinstance(summary,dict):summary["screenshots"]=attach_screenshots(screenshots_token,project_uid,tool_id or "Screenshot")
    return summary
