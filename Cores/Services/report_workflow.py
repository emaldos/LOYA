COLUMNS=("new","confirmed","reported","retest","fixed")
COLUMN_LABELS={"new":"New","confirmed":"Confirmed","reported":"Reported","retest":"Retest","fixed":"Fixed"}
OPEN_STAGES=("new","confirmed","reported")
TRANSITIONS={"new":("confirmed","reported"),"confirmed":("new","reported"),"reported":("confirmed","retest","fixed"),"retest":("reported","fixed"),"fixed":("reported","retest")}
REOPEN_RESULTS=("not_fixed","partially_fixed")
MOVE_SOURCES=("user","ai","mcp")
HISTORY_MAX=50
ACTOR_MAX=80
STAMP_MAX=40
DATA_KEYS=("workflow_stage","workflow_history","found_by","merged_from")
ACTIONS=("move","merge")
FOUND_BY_MAX=30
MERGED_FROM_MAX=100
NAME_MAX=40
TITLE_MAX=300
UID_MAX=64
def _text(value,limit):return " ".join(str(value if isinstance(value,(str,int,float)) and not isinstance(value,bool) else "").split())[:limit]
def stage(value):
    key=_text(value,20).lower()
    return key if key in OPEN_STAGES else ""
def column(value):
    key=_text(value,20).lower()
    if key not in COLUMNS:raise ValueError("Unknown board column.")
    return key
def history(value):
    out=[]
    for entry in value if isinstance(value,(list,tuple)) else []:
        if not isinstance(entry,dict):continue
        source=_text(entry.get("from"),20).lower();target=_text(entry.get("to"),20).lower()
        if source not in COLUMNS or target not in COLUMNS:continue
        result=_text(entry.get("result"),20).lower()
        origin=_text(entry.get("source"),10).lower()
        action=_text(entry.get("action"),10).lower()
        count=entry.get("count") if isinstance(entry.get("count"),int) and not isinstance(entry.get("count"),bool) and 0<entry.get("count")<=MERGED_FROM_MAX else 0
        out.append({"at":_text(entry.get("at"),STAMP_MAX),"by":_text(entry.get("by"),ACTOR_MAX),"source":origin if origin in MOVE_SOURCES else "user","from":source,"to":target,"result":result if result in REOPEN_RESULTS else "","action":action if action in ACTIONS else "move","count":count})
    return out[-HISTORY_MAX:]
def found_by(value):
    out=[];seen=set()
    for name in value if isinstance(value,(list,tuple)) else []:
        label=_text(name,NAME_MAX) if isinstance(name,str) else ""
        if not label or label.lower() in seen:continue
        seen.add(label.lower());out.append(label)
    return out[:FOUND_BY_MAX]
def merged_from(value):
    out=[]
    for entry in value if isinstance(value,(list,tuple)) else []:
        if not isinstance(entry,dict):continue
        uid=_text(entry.get("uid"),UID_MAX)
        if not uid:continue
        out.append({"uid":uid,"report_uid":_text(entry.get("report_uid"),UID_MAX),"title":_text(entry.get("title"),TITLE_MAX),"found_by":found_by(entry.get("found_by")),"at":_text(entry.get("at"),STAMP_MAX),"by":_text(entry.get("by"),ACTOR_MAX)})
    return out[-MERGED_FROM_MAX:]
def blank():return {"workflow_stage":"","workflow_history":[],"found_by":[],"merged_from":[]}
def column_of(finding,report_status=""):
    status=finding.get("status")
    if status=="fixed":return "fixed"
    if status=="retest":return "retest"
    if status=="accepted":return "reported"
    kept=stage(finding.get("workflow_stage"))
    if kept:return kept
    if finding.get("retest_status") in REOPEN_RESULTS or finding.get("retest_of") or report_status=="final":return "reported"
    return "new"
def allowed(source,target):return target in TRANSITIONS.get(source,())
def refusal(source,target):
    if source==target:return f"Already in {COLUMN_LABELS[target]}."
    return f"A finding in {COLUMN_LABELS[source]} cannot move to {COLUMN_LABELS[target]}. Allowed: {', '.join(COLUMN_LABELS[key] for key in TRANSITIONS[source])}."
def reopen_result(value,source,target):
    key=_text(value,20).lower()
    if not key:return "not_fixed" if source in ("retest","fixed") and target=="reported" else ""
    if key not in REOPEN_RESULTS:raise ValueError("Invalid retest result.")
    if source!="retest" or target!="reported":raise ValueError("A retest result only goes with a move from Retest to Reported.")
    return key
def move_patch(source,target,result,today):
    if target in ("new","confirmed"):return {"status":"open"}
    if target=="retest":return {"status":"retest","retest_status":"not_tested","retest_date":""}
    if target=="fixed":return {"retest_status":"fixed","retest_date":today}
    if source in ("retest","fixed"):return {"retest_status":result or "not_fixed","retest_date":today}
    return {"status":"open"}
def apply_patch(finding,patch,before,creating=False):
    if creating:
        finding["workflow_stage"]=stage(patch.get("workflow_stage"))
        finding["workflow_history"]=history(patch.get("workflow_history"))
        finding["found_by"]=found_by(patch.get("found_by"))
        finding["merged_from"]=merged_from(patch.get("merged_from"))
    if finding.get("status")!="open" or before!="open":finding["workflow_stage"]="reported"
    return finding
def start(finding):
    if finding.get("status")=="open" and not stage(finding.get("workflow_stage")):finding["workflow_stage"]="new"
    return finding
def record(finding,source,target,actor,origin,stamp,result=""):
    entry={"at":stamp,"by":actor,"source":origin,"from":source,"to":target,"result":result,"action":"move","count":0}
    finding["workflow_history"]=history(list(finding.get("workflow_history") or [])+[entry])
    finding["workflow_stage"]=target if target in OPEN_STAGES else "reported"
    return finding
def record_merge(finding,column_now,count,actor,origin,stamp):
    entry={"at":stamp,"by":actor,"source":origin,"from":column_now,"to":column_now,"result":"","action":"merge","count":count}
    finding["workflow_history"]=history(list(finding.get("workflow_history") or [])+[entry])
    return finding
