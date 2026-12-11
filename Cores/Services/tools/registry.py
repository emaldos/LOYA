import importlib,inspect,json,logging,re,threading
from Cores.Services.tools import model as _model
CONTRACT_VERSION=1
PACKAGE="Cores.Services.tools.integrations"
SHIPPED_MODULES=("nmap","theharvester","amass","subfinder","dnsx","sherlock","maigret","holehe","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","gowitness","aquatone","eyewitness")
KEY_RX=re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
MODULE_RX=re.compile(r"^[a-z][a-z0-9_]{0,40}$")
HOOKS=("before_launch","parse_output")
LABEL_MAX=60
DESCRIPTION_MAX=300
TOUCHES=("local","passive","contacts_target","contacts_third_parties")
INPUT_KINDS=("username","email","domain","url","file")
CONTACTS_MAX=8
TEXT_MAX=300
_INTEGRATIONS={}
_SHIPPED={"loaded":False,"errors":[]}
_LOCK=threading.RLock()
_LOG=logging.getLogger("loya.tools.integrations")
def _import_formats():
    from Cores.Services import scan_import as _scan_import
    return _scan_import.FORMATS
def _whole(value,default):return value if isinstance(value,int) and not isinstance(value,bool) else default
def validate_spec(key,spec):
    key=str(key or "")
    if not KEY_RX.match(key):raise ValueError("An integration key has 1 to 64 characters: a to z, 0 to 9, _, . and -.")
    if not isinstance(spec,dict):raise ValueError("An integration spec must be a dict.")
    contract=_whole(spec.get("contract",CONTRACT_VERSION),0)
    if contract!=CONTRACT_VERSION:raise ValueError("The integration %s was written for contract %r, this LOYA NG reads contract %d."%(key,spec.get("contract"),CONTRACT_VERSION))
    version=_whole(spec.get("version",1),0)
    if version<1:raise ValueError("The integration %s needs a version of 1 or more."%key)
    for hook in HOOKS:
        if hook in spec and not callable(spec[hook]):raise ValueError("The %s hook of %s is not a function."%(hook,key))
    formats=spec.get("formats",())
    if not isinstance(formats,(list,tuple)) or not all(isinstance(item,str) for item in formats):raise ValueError("The formats of %s must be a list of import format ids."%key)
    if formats:
        known=_import_formats()
        unknown=[item for item in formats if item not in known]
        if unknown:raise ValueError("The integration %s lists formats the importer does not read: %s."%(key,", ".join(unknown)))
    if callable(spec.get("parse_output")) and not formats:raise ValueError("The integration %s parses output, so it must list its formats."%key)
    touches=spec.get("touches","")
    if touches and touches not in TOUCHES:raise ValueError("The integration %s has an unknown touches value."%key)
    inputs=spec.get("inputs",())
    if not isinstance(inputs,(list,tuple)) or not all(item in INPUT_KINDS for item in inputs):raise ValueError("The inputs of %s must be a list of %s."%(key,", ".join(INPUT_KINDS)))
    contacts=spec.get("contacts",())
    if not isinstance(contacts,(list,tuple)) or not all(isinstance(item,str) for item in contacts):raise ValueError("The contacts of %s must be a list of text."%key)
    clean=dict(spec)
    clean.update(key=key,contract=CONTRACT_VERSION,version=version,label=str(spec.get("label") or key)[:LABEL_MAX],description=str(spec.get("description") or "")[:DESCRIPTION_MAX],formats=tuple(formats),touches=touches,inputs=tuple(inputs),contacts=tuple(item[:TEXT_MAX] for item in contacts[:CONTACTS_MAX]),sends=str(spec.get("sends") or "")[:TEXT_MAX],key_note=str(spec.get("key_note") or "")[:TEXT_MAX],key_tool=str(spec.get("key_tool") or ""),reads_folder=bool(spec.get("reads_folder")))
    return clean
def register(key,spec):
    clean=validate_spec(key,spec)
    with _LOCK:_INTEGRATIONS[clean["key"]]=clean
    return clean["key"]
def unregister(key):
    with _LOCK:return _INTEGRATIONS.pop(str(key or ""),None) is not None
def load_shipped(refresh=False):
    with _LOCK:
        if _SHIPPED["loaded"] and not refresh:return list(_SHIPPED["errors"])
        _SHIPPED["loaded"]=True
        _SHIPPED["errors"]=[]
        for name in SHIPPED_MODULES:
            try:
                if not MODULE_RX.match(name):raise ValueError("The module name is not valid.")
                module=importlib.import_module(PACKAGE+"."+name)
                spec=getattr(module,"INTEGRATION",None)
                if not isinstance(spec,dict):raise ValueError("The module has no INTEGRATION dict.")
                register(spec.get("key"),spec)
            except Exception as error:
                _SHIPPED["errors"].append({"module":name,"error":str(error)[:300]})
                _LOG.warning("tool integration %s was not loaded: %s",name,error)
        return list(_SHIPPED["errors"])
def get(key):
    load_shipped()
    with _LOCK:return _INTEGRATIONS.get(str(key or ""))
def _summary(spec):
    from Cores.Services.tools import osint_keys as _osint_keys
    key_tool=spec.get("key_tool") or ""
    return {"key":spec["key"],"label":spec["label"],"version":spec["version"],"contract":spec["contract"],"description":spec["description"],"formats":list(spec["formats"]),"parses_output":callable(spec.get("parse_output")),"changes_launch":callable(spec.get("before_launch")),"touches":spec.get("touches") or "","inputs":list(spec.get("inputs") or ()),"contacts":list(spec.get("contacts") or ()),"sends":spec.get("sends") or "","key_note":spec.get("key_note") or "","providers":list(_osint_keys.TOOLS[key_tool]["providers"]) if key_tool in _osint_keys.TOOLS else [],"key_flag":_osint_keys.TOOLS[key_tool]["flag"] if key_tool in _osint_keys.TOOLS else "","reads_folder":bool(spec.get("reads_folder"))}
def list_integrations():
    load_shipped()
    with _LOCK:items=sorted(_INTEGRATIONS.items())
    return [_summary(spec) for _key,spec in items]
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
def spec_for(view):
    slot=view.get("integration") if isinstance(view,dict) else None
    if not isinstance(slot,dict):return None
    spec=get(slot.get("key"))
    if not isinstance(spec,dict):return None
    if _whole(slot.get("version"),1)>spec["version"]:return None
    return spec
def slot_config(view):
    slot=view.get("integration") if isinstance(view,dict) else None
    config=slot.get("config") if isinstance(slot,dict) else None
    return json.loads(json.dumps(config,ensure_ascii=False)) if isinstance(config,dict) else {}
def before_launch(view,plan):
    spec=spec_for(view)
    hook=spec.get("before_launch") if spec else None
    if not callable(hook):return plan
    result=hook(view,dict(plan))
    return result if isinstance(result,dict) else plan
def _takes_options(hook):
    try:parameters=list(inspect.signature(hook).parameters.values())
    except (TypeError,ValueError):return False
    return len(parameters)>=3 or any(parameter.kind==parameter.VAR_POSITIONAL for parameter in parameters)
def parse_output(view,text,options=None):
    spec=spec_for(view)
    hook=spec.get("parse_output") if spec else None
    name=(view or {}).get("name") or "This tool"
    if not callable(hook):raise ValueError("%s has no output parser."%name)
    text=str(text or "")
    options=dict(options) if isinstance(options,dict) else {}
    folder=bool(options.get("folder")) and spec.get("reads_folder")
    if not text.strip() and not folder:raise ValueError("Paste the output of %s or choose its output file."%name)
    from Cores.Services import scan_import as _scan_import
    if len(text)>_scan_import.SCAN_MAX:raise ValueError("The output is larger than %d MB."%(_scan_import.SCAN_MAX//(1024*1024)))
    parsed=hook(text,slot_config(view),options) if _takes_options(hook) else hook(text,slot_config(view))
    if not isinstance(parsed,dict) or not isinstance(parsed.get("hosts"),list):raise ValueError("The %s parser returned no hosts list."%spec["key"])
    if parsed.get("format") not in spec["formats"]:raise ValueError("The %s parser returned the format %r, which it does not list."%(spec["key"],parsed.get("format")))
    return parsed
