import json,re,uuid
from datetime import datetime
STATUSES=("planned","active","on_hold","done")
STATUS_LABELS={"planned":"Planned","active":"Active","on_hold":"On hold","done":"Done"}
COLORS=("blue","green","amber","red","violet","teal","grey")
LINK_KINDS=("target","report","note","chain","session","evidence")
USER_EVENT_KINDS=("milestone","entry")
SYSTEM_EVENT_KINDS=("created","status","link","unlink","report_status","scope_override","time","moved","schedule_run","sync","template_applied","closeout","osint_import","osint_review")
EVENT_KINDS=USER_EVENT_KINDS+SYSTEM_EVENT_KINDS
EVENT_SOURCES=("user","ai","system","import")
LINKED_BY=("user","auto","ai","import")
NAME_MAX=120
CLIENT_MAX=200
CODE_MAX=60
SCOPE_NOTE_MAX=2000
DESCRIPTION_MAX=20000
CONTACTS_MAX=50
CONTACT_LIMITS={"name":120,"role":120,"email":200,"phone":60,"note":500}
LINKS_MAX=2000
TASKS_MAX=500
TASK_TITLE_MAX=300
PHASES=("pre_engagement","recon","scanning","exploitation","post_exploitation","reporting","clean_up")
PHASE_LABELS={"pre_engagement":"Pre engagement","recon":"Recon","scanning":"Scanning","exploitation":"Exploitation","post_exploitation":"Post exploitation","reporting":"Reporting","clean_up":"Clean up"}
PHASE_MAX=40
EVENT_TITLE_MAX=300
EVENT_DETAIL_MAX=4000
LABEL_MAX=300
REF_MAX=200
UID_PREFIX="pj_"
UID_PATTERN=re.compile(r"^pj_[0-9a-f]{16}$")
DATE_PATTERN=re.compile(r"^\d{4}-\d{2}-\d{2}$")
TEXT_FIELDS={"name":NAME_MAX,"client":CLIENT_MAX,"code":CODE_MAX,"scope_note":SCOPE_NOTE_MAX,"description":DESCRIPTION_MAX}
FIELD_LABELS={"name":"Name","client":"Client","code":"Code","scope_note":"Scope reminder","description":"Description"}
PATCH_FIELDS=("name","client","code","status","color","start_date","end_date","scope_note","description","contacts","default_target_id","default_report_uid")
def new_uid():return UID_PREFIX+uuid.uuid4().hex[:16]
def is_uid(value):return bool(UID_PATTERN.match(str(value or "")))
def text(value):return str(value if value is not None else "").replace("\x00","").strip()
def multiline(value):return str(value if value is not None else "").replace("\x00","").replace("\r\n","\n").replace("\r","\n").strip()
def valid_date(value):
    value=text(value)
    if not value:return True
    if not DATE_PATTERN.match(value):return False
    try:
        datetime.strptime(value,"%Y-%m-%d")
        return True
    except ValueError:return False
def normalize_contacts(items):
    if items is None:return []
    if isinstance(items,str):
        try:items=json.loads(items)
        except ValueError:items=[]
    if not isinstance(items,list):raise ValueError("Contacts must be a list.")
    if len(items)>CONTACTS_MAX:raise ValueError(f"A project can hold up to {CONTACTS_MAX} contacts.")
    out=[];primary_seen=False
    for item in items:
        if not isinstance(item,dict):continue
        contact={key:(multiline(item.get(key)) if key=="note" else text(item.get(key)))[:limit] for key,limit in CONTACT_LIMITS.items()}
        if not any(contact.values()):continue
        primary=bool(item.get("primary")) and not primary_seen
        primary_seen=primary_seen or primary
        contact["primary"]=primary
        out.append(contact)
    return out
def normalize_link(item):
    if not isinstance(item,dict):raise ValueError("Invalid link.")
    kind=text(item.get("kind")).lower()
    if kind not in LINK_KINDS:raise ValueError("Unknown link kind. Use target, report, note, chain, session or evidence.")
    ref=text(item.get("ref") if item.get("ref") is not None else item.get("id"))
    if not ref or len(ref)>REF_MAX:raise ValueError("Invalid link reference.")
    if kind in ("note","chain"):
        try:ref=str(int(ref))
        except ValueError:raise ValueError(f"Invalid {kind} id.") from None
    return {"kind":kind,"ref":ref,"label":text(item.get("label"))[:LABEL_MAX],"move":bool(item.get("move"))}
def _status(value,errors):
    status=text(value).lower().replace(" ","_").replace("-","_")
    if status not in STATUSES:
        errors.append({"field":"status","message":"Use planned, active, on hold or done."})
        return "active"
    return status
def _color(value,errors):
    color=text(value).lower()
    if color=="gray":color="grey"
    if color not in COLORS:
        errors.append({"field":"color","message":"Pick one of the project colours."})
        return "blue"
    return color
def normalize_project(raw,current=None):
    raw=raw if isinstance(raw,dict) else {}
    base=dict(current) if isinstance(current,dict) else {"name":"","client":"","code":"","status":"active","color":"blue","start_date":"","end_date":"","scope_note":"","description":"","contacts":[],"default_target_id":"","default_report_uid":""}
    errors=[]
    out={key:base.get(key) for key in PATCH_FIELDS}
    for field,limit in TEXT_FIELDS.items():
        if field not in raw:
            out[field]=text(out.get(field)) if field not in ("scope_note","description") else multiline(out.get(field))
            continue
        value=multiline(raw.get(field)) if field in ("scope_note","description") else " ".join(text(raw.get(field)).split())
        if len(value)>limit:errors.append({"field":field,"message":f"{FIELD_LABELS[field]} can be up to {limit} characters."})
        out[field]=value[:limit]
    if not out["name"]:errors.append({"field":"name","message":"A project needs a name."})
    out["status"]=_status(raw["status"],errors) if "status" in raw else (text(out.get("status")) or "active")
    out["color"]=_color(raw["color"],errors) if "color" in raw else (text(out.get("color")) or "blue")
    for field in ("start_date","end_date"):
        value=text(raw.get(field)) if field in raw else text(out.get(field))
        if not valid_date(value):
            errors.append({"field":field,"message":"Use a date like 2026-12-01."})
            value=""
        out[field]=value
    if out["start_date"] and out["end_date"] and out["end_date"]<out["start_date"]:errors.append({"field":"end_date","message":"The end date is before the start date."})
    if "contacts" in raw:
        try:out["contacts"]=normalize_contacts(raw.get("contacts"))
        except ValueError as error:
            errors.append({"field":"contacts","message":str(error)})
            out["contacts"]=normalize_contacts((raw.get("contacts") or [])[:CONTACTS_MAX]) if isinstance(raw.get("contacts"),list) else []
    else:out["contacts"]=normalize_contacts(out.get("contacts") or [])
    for field in ("default_target_id","default_report_uid"):out[field]=text(raw.get(field) if field in raw else out.get(field))[:REF_MAX]
    return out,errors
def normalize_task_title(value):
    title=" ".join(text(value).split())
    if not title:raise ValueError("A task needs a title.")
    if len(title)>TASK_TITLE_MAX:raise ValueError(f"A task title can be up to {TASK_TITLE_MAX} characters.")
    return title
def normalize_phase(value):
    phase=text(value).lower().replace(" ","_").replace("-","_")
    if not phase:return ""
    if phase in PHASES:return phase
    for key,label in PHASE_LABELS.items():
        if label.lower()==text(value).lower():return key
    return phase[:PHASE_MAX] if re.match(r"^[a-z0-9_]+$",phase) else ""
def normalize_due(value):
    due=text(value)
    if not valid_date(due):raise ValueError("Use a due date like 2026-12-01.")
    return due
def normalize_event(kind,title,detail="",ref_kind="",ref="",source="user"):
    kind=text(kind).lower()
    if kind not in EVENT_KINDS:raise ValueError("Unknown timeline entry kind.")
    title=" ".join(text(title).split())
    if not title:raise ValueError("A timeline entry needs a title.")
    if len(title)>EVENT_TITLE_MAX:raise ValueError(f"A timeline title can be up to {EVENT_TITLE_MAX} characters.")
    detail=multiline(detail)
    if len(detail)>EVENT_DETAIL_MAX:raise ValueError(f"A timeline detail can be up to {EVENT_DETAIL_MAX} characters.")
    ref_kind=text(ref_kind).lower()[:40]
    source=text(source).lower()
    if source not in EVENT_SOURCES:source="user"
    return {"kind":kind,"title":title,"detail":detail,"ref_kind":ref_kind,"ref":text(ref)[:REF_MAX],"source":source}
def errors_message(errors):
    errors=errors if isinstance(errors,list) else []
    return errors[0]["message"] if len(errors)==1 else "Some fields need attention: "+" ".join(error["message"] for error in errors)
