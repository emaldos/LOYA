import hashlib,json,secrets as _secrets,threading,time
from Cores.Services.scope import check as _check
from Cores.Services.scope import extract as _extract
from Cores.Services.scope import store as _store
from Cores.Services.scope import windows as _windows
TOKEN_SECONDS=120
RECENT_SECONDS=900
RECENT_MAX=500
PATHS=("terminal","typed","picker","chain","batch","diagram","tools","mini","mcp","schedule","run")
STATUSES=("no_scope","in_scope","out_of_scope","outside_window","blocked")
MARKER="scope_check:"
AI_REFUSED="Only the operator can run out of scope hosts. The AI cannot override a scope warning."
BLOCKED_REFUSED="This scope blocks runs out of scope or outside the test window. Change the scope to run it."
UNKNOWN_REFUSED="Check the run again before you run it anyway."
_LOCK=threading.Lock()
_tokens={}
_recent={}
class ScopeCheckRequired(ValueError):
    def __init__(self,evaluation):
        self.evaluation=evaluation
        super().__init__(summary(evaluation)+" ["+MARKER+json.dumps(public(evaluation),separators=(",",":"))+"]")
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _active_workspace():
    try:
        from Cores import target_profiles
        return _text(target_profiles.active_profile_id())
    except Exception:return ""
def _project_row(project_uid):
    uid=_text(project_uid)
    if not uid:return None
    try:
        with _store.connection() as con:
            row=con.execute("SELECT id,uid,workspace_id,name,start_date,end_date,archived_at FROM Projects WHERE uid=?",(uid,)).fetchone()
            if not row:return None
            targets=[_text(item[0]) for item in con.execute("SELECT ref FROM ProjectLinks WHERE project_id=? AND kind='target' ORDER BY position",(int(row[0]),)).fetchall()]
    except Exception:return None
    return {"id":int(row[0]),"uid":row[1],"workspace_id":_text(row[2]),"name":_text(row[3]) or "Project","start_date":_text(row[4]),"end_date":_text(row[5]),"archived":bool(_text(row[6])),"target_ids":targets}
def project_for_run(project_uid,workspace_id=None):
    uid=_text(project_uid)
    if not uid:return None
    row=_project_row(uid)
    if row is None:raise ValueError("No such project.")
    if row["workspace_id"]!=(_text(workspace_id) or _active_workspace()):raise ValueError("That project is in another workspace. The operator switches workspace on the Targets page.")
    if row["archived"]:raise ValueError("That project is archived. The operator restores it before runs can use it.")
    return row
def _rows(workspace_id):
    try:
        from Cores.Services.profiles import resolve as _resolve
        return _resolve.workspace_rows(workspace_id or None)
    except Exception:return []
def _profile_row(rows,target_id):
    wanted=_text(target_id)
    if wanted:return next((row for row in rows if _text(row.get("id"))==wanted),None)
    return next((row for row in rows if _text(row.get("status")).lower()=="live"),None)
def enforcement_of(project_uid=""):
    try:
        if project_uid:
            own=_store.settings("project",project_uid).get("enforcement")
            if own in _store.ENFORCEMENTS:return own
        return _store.global_settings().get("enforcement") or "warn"
    except Exception:return "warn"
def build_scope(context,target_id=None):
    context=context if isinstance(context,dict) else {}
    workspace_id=_text(context.get("workspace_id")) or _active_workspace()
    project=_project_row(context.get("project_uid"))
    rows=_rows(workspace_id)
    if project is not None:
        scope=_check.Scope("project "+project["name"],enforcement_of(project["uid"]))
        scope.project={"uid":project["uid"],"id":project["id"],"name":project["name"]}
        try:_check.project_rules(scope,project["uid"])
        except Exception:pass
        if scope.rules or scope.windows:scope.sources.append({"kind":"project","id":project["uid"],"name":project["name"]})
        if project["workspace_id"]==workspace_id:
            for linked in project["target_ids"]:scope.add_profile(_profile_row(rows,linked))
        if project["start_date"] or project["end_date"]:
            scope.dates.append((project["start_date"],project["end_date"],"project "+project["name"]))
            if not any(source["kind"]=="project" for source in scope.sources):scope.sources.append({"kind":"project","id":project["uid"],"name":project["name"]})
        return scope
    row=_profile_row(rows,context.get("target_id") if target_id is None else target_id)
    scope=_check.Scope("profile "+(_text(row.get("name")) if row else "none"),enforcement_of(""))
    if row is not None:scope.add_profile(row)
    return scope
def _secret_values(context):
    found=[_text(value) for value in (context.get("secrets") or []) if _text(value)] if isinstance(context.get("secrets"),(list,tuple)) else []
    try:
        from Cores.Services import terminal_service as _terminal
        found+=[value for value in _terminal.known_secret_values() if value]
    except Exception:pass
    return found
def _commands(commands):
    if isinstance(commands,str):commands=[commands]
    return [_text(command) for command in commands or [] if _text(command)] if isinstance(commands,(list,tuple)) else []
def fingerprint(commands,context):
    context=context if isinstance(context,dict) else {}
    target_ids=context.get("target_ids") if isinstance(context.get("target_ids"),(list,tuple)) else []
    payload={"commands":_commands(commands),"project_uid":_text(context.get("project_uid")),"target_id":_text(context.get("target_id")),"target_ids":[_text(item) for item in target_ids],"workspace_id":_text(context.get("workspace_id")) or _active_workspace()}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode("utf-8")).hexdigest()
def _status(items,window,scope,enforcement):
    if enforcement=="off" or scope.empty():return "no_scope"
    out=any(item["verdict"] in _check.OUT_VERDICTS for item in items)
    status="out_of_scope" if out else ("outside_window" if not window["ok"] else "in_scope")
    if status in ("out_of_scope","outside_window") and enforcement=="block":return "blocked"
    return status
def evaluate(commands,context=None):
    context=dict(context) if isinstance(context,dict) else {}
    context["workspace_id"]=_text(context.get("workspace_id")) or _active_workspace()
    texts=_commands(commands)
    secrets=_secret_values(context)
    scope=build_scope(context)
    enforcement=scope.enforcement if scope.enforcement in _store.ENFORCEMENTS else "warn"
    target_ids=context.get("target_ids") if isinstance(context.get("target_ids"),(list,tuple)) else None
    items=[];capped=False;sources=list(scope.sources);warnings=list(scope.warnings)
    if enforcement!="off":
        if target_ids and scope.project is None and len(target_ids)==len(texts):
            scopes={}
            for text,target in zip(texts,target_ids):
                key=_text(target)
                if key not in scopes:
                    scopes[key]=build_scope(context,key)
                    sources+=[source for source in scopes[key].sources if source not in sources]
                found=_extract.extract([text],secrets,inputs=context.get("inputs"))
                capped=capped or found["capped"]
                items+=_check.check_items(found["items"],scopes[key])
            if any(not part.empty() for part in scopes.values()) and scope.empty():scope=next(part for part in scopes.values() if not part.empty())
        else:
            found=_extract.extract(texts,secrets,inputs=context.get("inputs"))
            capped=found["capped"]
            items=_check.check_items(found["items"],scope)
    window=_windows.check(scope.windows,scope.dates,context.get("when")) if enforcement!="off" else {"ok":True,"message":"","windows":0}
    status=_status(items,window,scope,enforcement)
    if status=="no_scope":items=[] if enforcement=="off" else items
    evaluation={"status":status,"enforcement":enforcement,"items":items[:_extract.HOSTS_MAX],"window":window,"fingerprint":fingerprint(texts,context),"scope_label":scope.label,"sources":sources,"capped":capped,"warnings":warnings[:10],"project":scope.project,"path":_text(context.get("path"))[:40]}
    _remember(evaluation,context)
    return evaluation
def _remember(evaluation,context):
    stamp=time.time()
    with _LOCK:
        for key in [key for key,value in _recent.items() if stamp-value["at"]>RECENT_SECONDS]:_recent.pop(key,None)
        if len(_recent)>=RECENT_MAX:_recent.pop(next(iter(_recent)),None)
        _recent[evaluation["fingerprint"]]={"at":stamp,"evaluation":evaluation,"context":{"workspace_id":context.get("workspace_id"),"project_uid":_text(context.get("project_uid")),"target_id":_text(context.get("target_id")),"secrets":_secret_values(context)}}
def out_hosts(evaluation):return [item["host"] for item in (evaluation or {}).get("items") or [] if item.get("verdict") in _check.OUT_VERDICTS]
def _out_parts(evaluation):
    items=[item for item in (evaluation or {}).get("items") or [] if item.get("verdict") in _check.OUT_VERDICTS]
    return [item["host"] for item in items if item.get("kind") not in _extract.IDENTITY_KINDS],[item for item in items if item.get("kind") in _extract.IDENTITY_KINDS]
def _masked_identity(item):
    try:
        from Cores.Services import osint_privacy as _privacy
        return _privacy.mask_value(item.get("host"),"email" if item.get("kind")=="email" else "handle")
    except Exception:return item.get("kind") or "identity"
def needs_override(evaluation):return (evaluation or {}).get("status") in ("out_of_scope","outside_window","blocked")
def summary(evaluation):
    evaluation=evaluation if isinstance(evaluation,dict) else {}
    hosts,identities=_out_parts(evaluation)
    label=evaluation.get("scope_label") or "the scope"
    parts=[]
    if hosts:parts.append(("1 host is" if len(hosts)==1 else str(len(hosts))+" hosts are")+" out of scope of "+label+": "+", ".join(hosts[:8])+(" and more" if len(hosts)>8 else "")+".")
    if identities:parts.append(("1 email or username is" if len(identities)==1 else str(len(identities))+" emails or usernames are")+" not in the scope of "+label+": "+", ".join(item["host"] for item in identities[:8])+(" and more" if len(identities)>8 else "")+". Add an email or username rule to the project scope.")
    window=evaluation.get("window") or {}
    if window.get("ok") is False:parts.append(window.get("message") or "Now is outside the test window.")
    if evaluation.get("status")=="blocked":parts.append("Runs out of scope are blocked for "+label+".")
    return " ".join(parts) or "The run is in scope."
def public(evaluation):
    evaluation=evaluation if isinstance(evaluation,dict) else {}
    return {key:evaluation.get(key) for key in ("status","enforcement","items","window","fingerprint","scope_label","sources","capped","warnings","project","path")}
def _consume(fingerprint_value,token=None):
    stamp=time.time()
    with _LOCK:
        for key in [key for key,value in _tokens.items() if value["expires"]<stamp]:_tokens.pop(key,None)
        if token:
            found=_tokens.get(_text(token))
            if found and not found["used"] and found["fingerprint"]==fingerprint_value:
                found["used"]=True
                return True
        for value in _tokens.values():
            if value["fingerprint"]==fingerprint_value and not value["used"]:
                value["used"]=True
                return True
    return False
def _scrub(text,secrets):
    text=_text(text)[:_store.NOTE_MAX]
    try:
        from Cores.Services import terminal_service as _terminal
        text=_terminal.scrub_known_secrets(text)
        return _terminal.scrub_known_secrets(text,[value for value in secrets if value])
    except Exception:return text
def _audit(detail):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("scope_override",detail[:600],True)
    except Exception:pass
def _project_event(project,hosts,window,path,identities=()):
    if not project or not project.get("id"):return
    hosts=list(hosts)+[_masked_identity(item) for item in identities]
    try:
        from Cores.Services.projects import store as _projects
        title=("Ran "+str(len(hosts))+" host"+("" if len(hosts)==1 else "s")+" out of scope" if hosts else "Ran outside the test window")+" ("+path+")"
        _projects.add_event(project["id"],"scope_override",title[:300],(", ".join(hosts[:40])+(". " if hosts else "")+((window.get("message") or "") if window.get("ok") is False else ""))[:4000],"","","system")
    except Exception:pass
def override(fingerprint_value,path,reason="",by="user"):
    if _text(by).lower()=="ai":raise ValueError(AI_REFUSED)
    path=_text(path).lower()
    if path not in PATHS:path="run"
    with _LOCK:found=_recent.get(_text(fingerprint_value))
    if not found:raise ValueError(UNKNOWN_REFUSED)
    evaluation=found["evaluation"];context=found["context"]
    if evaluation["enforcement"]=="block" or evaluation["status"]=="blocked":raise ValueError(BLOCKED_REFUSED)
    token=_secrets.token_urlsafe(18)
    with _LOCK:_tokens[token]={"fingerprint":evaluation["fingerprint"],"expires":time.time()+TOKEN_SECONDS,"used":False}
    if not needs_override(evaluation):return {"token":token,"logged":False}
    hosts=out_hosts(evaluation)
    reasons=sorted({item["verdict"] for item in evaluation["items"] if item["verdict"] in _check.OUT_VERDICTS})+(["outside_window"] if evaluation["window"].get("ok") is False else [])
    clean_reason=_scrub(reason,context.get("secrets") or [])
    project=evaluation.get("project") or {}
    _store.log_override({"workspace_id":context.get("workspace_id"),"project_uid":context.get("project_uid") or project.get("uid") or "","target_id":context.get("target_id"),"path":path,"hosts":hosts,"reasons":reasons,"fingerprint":evaluation["fingerprint"],"reason":clean_reason,"by":"user"})
    _audit("Scope override on "+path+" for "+(evaluation.get("scope_label") or "a run")+": "+str(len(hosts))+" host(s) out of scope"+(", outside the test window" if "outside_window" in reasons else "")+(". Reason: "+clean_reason if clean_reason else ""))
    _project_event(project,_out_parts(evaluation)[0],evaluation["window"],path,_out_parts(evaluation)[1])
    return {"token":token,"logged":True}
def require(commands,context=None,token=None):
    evaluation=evaluate(commands,context)
    if evaluation["status"] in ("no_scope","in_scope"):return evaluation
    if evaluation["status"]!="blocked" and _consume(evaluation["fingerprint"],token):return evaluation
    raise ScopeCheckRequired(evaluation)
def unattended(commands,context=None):
    context=dict(context) if isinstance(context,dict) else {}
    context["path"]="schedule"
    return evaluate(commands,context)
def operator_override(evaluation,path,reason,context=None):
    if not needs_override(evaluation):return None
    context=dict(context) if isinstance(context,dict) else {}
    context.setdefault("project_uid",(evaluation.get("project") or {}).get("uid") or "")
    context["workspace_id"]=_text(context.get("workspace_id")) or _active_workspace()
    with _LOCK:
        if evaluation["fingerprint"] not in _recent:_recent[evaluation["fingerprint"]]={"at":time.time(),"evaluation":evaluation,"context":{"workspace_id":context["workspace_id"],"project_uid":_text(context.get("project_uid")),"target_id":_text(context.get("target_id")),"secrets":[]}}
    return override(evaluation["fingerprint"],path,reason,"user")["token"]
def check_values(values,context=None):
    context=dict(context) if isinstance(context,dict) else {}
    context["workspace_id"]=_text(context.get("workspace_id")) or _active_workspace()
    items=[]
    for entry in values if isinstance(values,(list,tuple)) else []:
        kind=_text(entry.get("kind")).lower() if isinstance(entry,dict) else ""
        value=_text(entry.get("value")) if isinstance(entry,dict) else _text(entry)
        item=_extract.identity_item(value,kind) if kind in _extract.IDENTITY_KINDS else _extract.parse_token(value)
        if item and not item.get("ignored"):items.append(item)
    scope=build_scope(context)
    enforcement=scope.enforcement if scope.enforcement in _store.ENFORCEMENTS else "warn"
    if enforcement=="off" or scope.empty():return {"status":"no_scope","enforcement":enforcement,"items":[_check.public_item(item,"in",None) for item in items]}
    checked=_check.check_items(items,scope)
    return {"status":"out_of_scope" if any(item["verdict"] in _check.OUT_VERDICTS for item in checked) else "in_scope","enforcement":enforcement,"items":checked}
def reset():
    with _LOCK:
        _tokens.clear();_recent.clear()
