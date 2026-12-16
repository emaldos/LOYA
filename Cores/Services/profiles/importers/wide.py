from Cores.Services.parsers import common as _common
from Cores.Services.profiles.importers import cloud as _cloud
from Cores.Services.profiles.importers import har as _har
from Cores.Services.profiles.importers import mobsf as _mobsf
from Cores.Services.profiles.importers import wireless as _wireless
FORMATS=("prowler","scoutsuite","mobsf","airodump","kismet","har")
LABELS={"prowler":"Prowler OCSF JSON","scoutsuite":"ScoutSuite results (scoutsuite_results .js or JSON)","mobsf":"MobSF JSON report","airodump":"airodump-ng CSV","kismet":"Kismet (netxml or device JSON)","har":"HAR file (browser or proxy export)"}
API_FAMILIES=("ffuf","httpx","burp","zap","har")
EVIDENCE_MAX=_har.EVIDENCE_MAX
def detect(head,text):
    stripped=head.lstrip("﻿ \t\r\n")
    if _wireless.looks_like_airodump(stripped):return "airodump"
    if _wireless.looks_like_kismet(stripped):return "kismet"
    if _cloud.looks_like_scoutsuite(stripped):return "scoutsuite"
    if stripped[:1] in ("[","{"):
        if _har.looks_like(stripped):return "har"
        if _cloud.looks_like_prowler(stripped):return "prowler"
        if _mobsf.looks_like_text(stripped):return "mobsf"
    return ""
def parse(fmt,text,collector,options=None):
    if fmt=="prowler":return _cloud.parse_prowler(text,collector,options)
    if fmt=="scoutsuite":return _cloud.parse_scoutsuite(text,collector,options)
    if fmt=="mobsf":return _mobsf.parse(text,collector,options)
    if fmt=="airodump":return _wireless.parse_airodump(text,collector,options)
    if fmt=="kismet":return _wireless.parse_kismet(text,collector,options)
    return _har.parse(text,collector,options)
PARSERS={fmt:fmt for fmt in FORMATS}
def _statuses(fields):
    found={}
    for item in fields.get("extra") or []:
        if isinstance(item,dict) and item.get("label")=="HTTP status":
            status,_space,url=str(item.get("value") or "").partition(" ")
            if url:found[url]=status
    return found
def add_api_inventory(batch,family):
    if family not in API_FAMILIES or family=="har":return
    method="GET" if family in ("ffuf","httpx") else ""
    for record in (batch.get("records") or {}).get("applications") or []:
        fields=record.get("fields") if isinstance(record,dict) else None
        if not isinstance(fields,dict) or fields.get("api_endpoints"):continue
        statuses=_statuses(fields)
        lines=[]
        for url in fields.get("urls") or []:
            parts=_common.url_parts(url)
            if not parts or _har.endpoint_path(url) in ("","/"):continue
            line=_har.endpoint_line(method,url,statuses.get(url))
            if line and line not in lines and len(lines)<_har.ENDPOINTS_MAX:lines.append(line)
        if lines:fields["api_endpoints"]=sorted(lines)
def without_secrets(items):return [dict(item,content=str(item.get("content") or "")[:2000]) for item in items or [] if isinstance(item,dict)]
def store_evidence(items,project_uid=""):
    items=[item for item in items or [] if isinstance(item,dict) and str(item.get("content") or "").strip()][:EVIDENCE_MAX]
    if not items:return {"saved":0,"uids":[],"problems":[]}
    from Cores.Services import evidence_service as _evidence
    saved=[];problems=[]
    for item in items:
        try:
            content,count=_har._redact_all(str(item.get("content") or ""))
            row=_evidence.save_text({"title":item.get("title"),"content":content,"source":item.get("source") or "har","redacted":int(item.get("redacted") or 0)+count,"started_at":item.get("started_at"),"tags":["har"],"project_uid":project_uid})
            saved.append(str(row.get("uid") or ""))
        except (OSError,ValueError) as error:
            if len(problems)<20:problems.append(str(error)[:200])
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("har_evidence","%d HAR request%s saved as evidence with secrets removed, %d skipped"%(len(saved),"" if len(saved)==1 else "s",len(items)-len(saved)),True)
    except Exception:pass
    return {"saved":len(saved),"uids":saved,"problems":problems}
