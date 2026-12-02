import json,re,threading
from Cores.Services.tools import model as _model
KEY_RX=re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
_INTEGRATIONS={}
_LOCK=threading.Lock()
def register(key,spec):
    key=str(key or "")
    if not KEY_RX.match(key):raise ValueError("An integration key has 1 to 64 characters: a to z, 0 to 9, _, . and -.")
    if not isinstance(spec,dict):raise ValueError("An integration spec must be a dict.")
    with _LOCK:_INTEGRATIONS[key]=dict(spec)
    return key
def unregister(key):
    with _LOCK:return _INTEGRATIONS.pop(str(key or ""),None) is not None
def get(key):
    with _LOCK:return _INTEGRATIONS.get(str(key or ""))
def list_integrations():
    with _LOCK:items=sorted(_INTEGRATIONS.items())
    return [{"key":key,"label":str(spec.get("label") or key),"version":spec.get("version") if isinstance(spec.get("version"),int) else 1} for key,spec in items]
def validate_slot(value):
    if value is None:return None
    if not isinstance(value,dict):raise ValueError("The integration must be empty or an object.")
    try:size=len(json.dumps(value,ensure_ascii=False).encode("utf-8"))
    except (TypeError,ValueError):raise ValueError("The integration is not valid JSON.")
    if size>_model.INTEGRATION_MAX_BYTES:raise ValueError("The integration is larger than %d bytes."%_model.INTEGRATION_MAX_BYTES)
    key=value.get("key")
    if not isinstance(key,str) or not KEY_RX.match(key):raise ValueError("The integration needs a key.")
    version=value.get("version")
    if not isinstance(version,int) or isinstance(version,bool) or version<1:raise ValueError("The integration needs a version of 1 or more.")
    if not isinstance(value.get("config",{}),dict):raise ValueError("The integration config must be an object.")
    return json.loads(json.dumps(value,ensure_ascii=False))
def before_launch(view,plan):
    slot=view.get("integration") if isinstance(view,dict) else None
    if not isinstance(slot,dict):return plan
    spec=get(slot.get("key"))
    hook=spec.get("before_launch") if isinstance(spec,dict) else None
    if not callable(hook):return plan
    result=hook(view,dict(plan))
    return result if isinstance(result,dict) else plan
