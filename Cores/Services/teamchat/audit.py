import threading,time
EVENT_FIELDS={
    "teamchat_enabled":("address","port","discovery"),
    "teamchat_disabled":("address","port","discovery"),
    "teamchat_listen":("address","port"),
    "teamchat_paused":("address","port","reason"),
    "teamchat_connect":("peer","device","address","direction","result"),
    "teamchat_handshake_refused":("address","reason","count"),
    "teamchat_pair_started":("role","address","port"),
    "teamchat_paired":("peer","fingerprint","method"),
    "teamchat_pair_failed":("reason",),
    "teamchat_revoked":("peer","device","notified_rooms"),
    "teamchat_identity_rotated":("device","peers_reset"),
    "teamchat_room":("action","room","labels"),
    "teamchat_secrets_optin":("scope","name","state"),
    "teamchat_share_sent":("kind","label","counts","secret"),
    "teamchat_share_received":("kind","label","counts","secret"),
    "teamchat_share_imported":("kind","label","counts","secret"),
    "teamchat_share_refused":("kind","label","counts","secret","reason"),
    "teamchat_file_sent":("name","size","sha256"),
    "teamchat_file_received":("name","size","sha256"),
    "teamchat_file_saved":("name","size","sha256"),
    "teamchat_override":("what","address","interface"),
    "teamchat_panic":("options","sessions","transfers"),
}
EVENTS=tuple(EVENT_FIELDS)
VALUE_MAX=120
REFUSAL_WINDOW_SECONDS=60
_lock=threading.Lock()
_refusals={}
def _sink(event,detail,success):
    from Cores.Services import security_service as _security
    _security.log_audit_event(event,detail,success)
def _value(value):
    if isinstance(value,bool):return "yes" if value else "no"
    if isinstance(value,dict):return ", ".join(f"{_value(key)} {_value(item)}" for key,item in sorted(value.items()))
    if isinstance(value,(list,tuple,set)):return ", ".join(_value(item) for item in value)
    return " ".join(str(value if value is not None else "").split())[:VALUE_MAX]
def detail(event,fields):
    allowed=EVENT_FIELDS.get(event,())
    return "; ".join(f"{key} {_value(fields[key])}" for key in allowed if key in fields and fields[key] not in (None,""))
def log(event,success=True,**fields):
    if event not in EVENT_FIELDS:raise ValueError("Unknown team chat audit event.")
    try:_sink(event,detail(event,fields),success)
    except Exception:pass
def short_hash(value):return str(value or "")[:16]
def refused(address,reason,clock=time.monotonic):
    stamp=clock()
    with _lock:
        window=_refusals.get(address)
        if window and stamp-window["start"]<REFUSAL_WINDOW_SECONDS:
            window["count"]+=1;window["reasons"].add(reason)
            return False
        previous=window
        _refusals[address]={"start":stamp,"count":1,"reasons":{reason}}
        for key in [key for key,item in _refusals.items() if stamp-item["start"]>=REFUSAL_WINDOW_SECONDS*5]:_refusals.pop(key,None)
    if previous and previous["count"]>1:log("teamchat_handshake_refused",False,address=address,reason=sorted(previous["reasons"]),count=previous["count"]-1)
    log("teamchat_handshake_refused",False,address=address,reason=reason,count=1)
    return True
def flush_refusals():
    with _lock:
        pending=[(address,item) for address,item in _refusals.items() if item["count"]>1]
        _refusals.clear()
    for address,item in pending:log("teamchat_handshake_refused",False,address=address,reason=sorted(item["reasons"]),count=item["count"]-1)
