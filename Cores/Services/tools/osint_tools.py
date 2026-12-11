import os,re,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import settings_lock as _settings_lock
from Cores.Services.tools import osint_keys as _osint_keys
from Cores.Services.tools import registry as _registry
SETTINGS_KEY=_osint_keys.SETTINGS_KEY
TOUCHES=_registry.TOUCHES
TOUCH_LABELS={"local":"Local only","passive":"Public sources","contacts_target":"Contacts the target","contacts_third_parties":"Contacts third parties"}
CONFIRM_TOUCHES=("contacts_third_parties",)
ACKNOWLEDGED_MAX=2000
TARGET_RX=re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
_lock=threading.Lock()
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _settings_path():return os.path.join(_common_db.data_dir(),"settings.json")
def _section():
    data=_settings_lock.read_json(_settings_path(),{})
    section=data.get(SETTINGS_KEY) if isinstance(data,dict) else None
    return section if isinstance(section,dict) else {}
def _mutate(change):
    def mutate(data):
        section=data.get(SETTINGS_KEY) if isinstance(data.get(SETTINGS_KEY),dict) else {}
        change(section)
        data[SETTINGS_KEY]=section
    with _lock:
        if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("Could not save the OSINT tool settings.")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,str(detail)[:600],success)
    except Exception:pass
def _tool(tool_id):
    from Cores.Services.tools import store as _store
    return _store.get(str(tool_id or "").strip())
def spec_of(view):
    spec=_registry.spec_for(view)
    return spec if isinstance(spec,dict) and spec.get("touches") else None
def touches_of(view):
    spec=spec_of(view)
    if spec:return spec["touches"]
    value=str((view or {}).get("touches") or "")
    return value if value in TOUCHES else ""
def _target(target_id):
    text=str(target_id or "").strip()
    if text and not TARGET_RX.match(text):raise ValueError("The profile id is not valid.")
    return text
def _ack_key(target_id,integration_key):return target_id+"|"+integration_key
def ack_state(tool_id,target_id):
    view=_tool(tool_id)
    target=_target(target_id)
    touches=touches_of(view)
    spec=spec_of(view)
    key=spec["key"] if spec else str(view.get("id") or "")
    acknowledged=_section().get("acknowledged") if isinstance(_section().get("acknowledged"),dict) else {}
    needed=touches in CONFIRM_TOUCHES and not (target and _ack_key(target,key) in acknowledged)
    return {"tool_id":view["id"],"target_id":target,"touches":touches,"touches_label":TOUCH_LABELS.get(touches,""),"needed":needed,"remembered":bool(target),"contacts":list(spec.get("contacts") or ()) if spec else [],"sends":str(spec.get("sends") or "") if spec else ""}
def acknowledge(tool_id,target_id):
    view=_tool(tool_id)
    target=_target(target_id)
    spec=spec_of(view)
    key=spec["key"] if spec else str(view.get("id") or "")
    if touches_of(view) not in CONFIRM_TOUCHES:return {"acknowledged":False,"remembered":False}
    if target:
        def change(section):
            acknowledged=section.get("acknowledged") if isinstance(section.get("acknowledged"),dict) else {}
            acknowledged[_ack_key(target,key)]=_now()
            if len(acknowledged)>ACKNOWLEDGED_MAX:
                for old in sorted(acknowledged,key=lambda name:acknowledged[name])[:len(acknowledged)-ACKNOWLEDGED_MAX]:acknowledged.pop(old,None)
            section["acknowledged"]=acknowledged
        _mutate(change)
    _audit("osint_third_party_ack","%s confirmed for %s"%(key,"profile "+target if target else "a run without a profile"))
    return {"acknowledged":True,"remembered":bool(target)}
def forget_target(target_id):
    target=_target(target_id)
    if not target:return 0
    removed=[0]
    def change(section):
        acknowledged=section.get("acknowledged") if isinstance(section.get("acknowledged"),dict) else {}
        for name in [name for name in acknowledged if name.startswith(target+"|")]:
            acknowledged.pop(name,None);removed[0]+=1
        section["acknowledged"]=acknowledged
    _mutate(change)
    return removed[0]
def toast_settings():
    toast=_section().get("result_toast")
    return {str(key):True for key,value in toast.items() if value is True} if isinstance(toast,dict) else {}
def set_result_toast(tool_id,enabled):
    view=_tool(tool_id)
    spec=_registry.spec_for(view)
    if not spec or not callable(spec.get("parse_output")):raise ValueError("%s has no output reader, so there is nothing to review."%(view.get("name") or "This tool"))
    key=spec["key"]
    def change(section):
        toast=section.get("result_toast") if isinstance(section.get("result_toast"),dict) else {}
        if enabled:toast[key]=True
        else:toast.pop(key,None)
        section["result_toast"]=toast
    _mutate(change)
    return toast_settings()
def privacy_rows():
    rows=[]
    for summary in _registry.list_integrations():
        spec=_registry.get(summary["key"])
        if not spec or not spec.get("touches"):continue
        key_tool=spec.get("key_tool") or ""
        rows.append({"key":spec["key"],"label":spec["label"],"tool":spec.get("tool_name") or spec["label"],"touches":spec["touches"],"touches_label":TOUCH_LABELS.get(spec["touches"],""),"confirm":spec["touches"] in CONFIRM_TOUCHES,"contacts":list(spec.get("contacts") or ()),"sends":str(spec.get("sends") or ""),"inputs":list(spec.get("inputs") or ()),"providers":[{"id":name,"label":_osint_keys.PROVIDERS[name]["label"],"host":_osint_keys.PROVIDERS[name]["host"]} for name in (_osint_keys.TOOLS[key_tool]["providers"] if key_tool in _osint_keys.TOOLS else ())],"key_flag":_osint_keys.TOOLS[key_tool]["flag"] if key_tool in _osint_keys.TOOLS else "","key_note":str(spec.get("key_note") or "")})
    return sorted(rows,key=lambda row:row["tool"].lower())
def privacy_info():
    return {"rows":privacy_rows(),"never":["LOYA NG itself sends nothing for OSINT. Every request is made by a tool you start, or by a schedule you approved.","API keys never appear in a command line, the job list, logs or settings.json. A tool with a config flag gets them in a private file (0600) that is removed when the job ends, is stopped or its tab closes, and at the latest after %d minutes."%(_osint_keys.FILE_SECONDS//60)],"touches":[{"id":touch,"label":TOUCH_LABELS[touch]} for touch in TOUCHES]}
def overview():return {"providers":_osint_keys.providers(),"storage":_osint_keys.storage_options(),"privacy":privacy_info(),"result_toast":toast_settings()}
