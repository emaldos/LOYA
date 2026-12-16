import re,json
from Cores import settings_lock as _settings_lock
from Cores.Update import health_check as _health_check
SECTION="ui_prefs"
VALUE_MAX_BYTES=96*1024
TEXT_MAX=200
RECENT_MAX=20
HARDENING_MAX=2000
RECIPE_MAX=50
DRAWER_WIDTH_RANGE=(320,560)
IDENTIFIER_RX=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/+-]{0,119}$")
CONTROL_RX=re.compile(r"[\x00-\x1f\x7f]+")
RECENT_TEXT_FIELDS=("title","preview")
RECENT_NAME_FIELDS=("action","kind")
RECENT_IDENTITY_FIELDS=("id","report_id","src","section")
def _settings_path():return _health_check.settings_path()
def _boolean(value):
    if not isinstance(value,bool):raise ValueError("This preference is on or off.")
    return value
def _identifier(value):
    if not isinstance(value,str) or not IDENTIFIER_RX.match(value):raise ValueError("This preference holds a short name of letters, digits and . _ : / + -.")
    return value
def _drawer_width(value):
    low,high=DRAWER_WIDTH_RANGE
    if isinstance(value,bool) or not isinstance(value,(int,float)) or value!=value or value in (float("inf"),float("-inf")):raise ValueError(f"The width is a number from {low} to {high}.")
    number=int(round(value))
    if not low<=number<=high:raise ValueError(f"The width is a number from {low} to {high}.")
    return number
def _identifier_list(limit,unique):
    def check(value):
        if not isinstance(value,list):raise ValueError("This preference is a list.")
        out=[];seen=set()
        for item in value:
            if not isinstance(item,str) or not IDENTIFIER_RX.match(item) or unique and item in seen:continue
            seen.add(item);out.append(item)
            if len(out)>=limit:break
        return out
    return check
def _panic_lock(value):
    if not isinstance(value,dict):raise ValueError("The panic lock choice is an object.")
    out={}
    combo=value.get("combo")
    if isinstance(combo,str) and len(combo)<=40 and re.fullmatch(r"[A-Za-z0-9+]*",combo):out["combo"]=combo
    clipboard=value.get("clipboard")
    if clipboard in ("always","recent","never"):out["clipboard"]=clipboard
    return out
def _command_builder(value):
    if not isinstance(value,dict):raise ValueError("The command builder choice is an object.")
    out={}
    shell=value.get("shell")
    if shell in ("bash","powershell"):out["shell"]=shell
    tool=value.get("tool")
    if isinstance(tool,str) and IDENTIFIER_RX.match(tool):out["tool"]=tool
    return out
def has_secret(text):
    text=str(text or "")
    if not text:return False
    from Cores.Services import terminal_service as _terminal
    _safe,found=_terminal.redact_secrets(text)
    if found:return True
    if any(secret and len(str(secret))>=4 and str(secret) in text for secret in _terminal.known_secret_values()):return True
    from Cores.Services.osint import detect as _detect
    return any(pattern.match(word) for word in text.split() for _kind,_label,pattern,_loot in _detect.SECRET_PATTERNS)
def _short_text(value):
    return CONTROL_RX.sub(" ",value).strip()[:TEXT_MAX] if isinstance(value,str) else None
def _recent_entry(entry):
    if not isinstance(entry,dict):return None
    out={}
    for name in RECENT_NAME_FIELDS:
        if entry.get(name) not in (None,""):
            if not isinstance(entry[name],str) or not IDENTIFIER_RX.match(entry[name]):return None
            out[name]=entry[name]
    for name in RECENT_IDENTITY_FIELDS:
        value=entry.get(name)
        if value is None or value=="":continue
        if isinstance(value,bool):return None
        if isinstance(value,int):out[name]=value
        elif isinstance(value,str) and 0<len(value)<=TEXT_MAX and not CONTROL_RX.search(value):out[name]=value
        else:return None
    for name in RECENT_TEXT_FIELDS:
        text=_short_text(entry.get(name))
        if text:out[name]=text
    if not out.get("action") and not (out.get("kind") and "id" in out):return None
    if any(has_secret(out.get(name)) for name in RECENT_TEXT_FIELDS+RECENT_IDENTITY_FIELDS if isinstance(out.get(name),str)):return None
    return out
def _palette_recent(value):
    if not isinstance(value,list):raise ValueError("The recent list is a list.")
    out=[]
    for entry in value:
        clean=_recent_entry(entry)
        if clean is not None:out.append(clean)
        if len(out)>=RECENT_MAX:break
    return out
SPECS={
    "loya.pageTint":{"check":_boolean,"private":False,"portable":True},
    "loya.notes.glossary":{"check":_boolean,"private":False,"portable":True},
    "loya.palette.recent":{"check":_palette_recent,"private":True,"portable":False},
    "loya.intel.hardening":{"check":_identifier_list(HARDENING_MAX,True),"private":False,"portable":False},
    "loya.intel.utility":{"check":_identifier,"private":False,"portable":False},
    "loya.intel.utility.recipe":{"check":_identifier_list(RECIPE_MAX,False),"private":False,"portable":False},
    "loya.commandBuilder":{"check":_command_builder,"private":False,"portable":False},
    "loya.panicLock":{"check":_panic_lock,"private":False,"portable":False},
    "loya.teamchat.drawerWidth":{"check":_drawer_width,"private":False,"portable":False},
}
PORTABLE_KEYS=tuple(key for key,spec in SPECS.items() if spec["portable"])
def _spec(key):
    spec=SPECS.get(key) if isinstance(key,str) else None
    if spec is None:raise ValueError("Unknown preference: "+CONTROL_RX.sub("",str(key))[:60]+".")
    return spec
def clean(key,value):
    spec=_spec(key)
    try:size=len(json.dumps(value,ensure_ascii=False))
    except (TypeError,ValueError,RecursionError):raise ValueError("This preference value cannot be saved.") from None
    if size>VALUE_MAX_BYTES:raise ValueError("This preference value is too large.")
    return spec["check"](value)
def _stored():
    data=_settings_lock.read_settings(_settings_path())
    section=data.get(SECTION) if isinstance(data,dict) else None
    return section if isinstance(section,dict) else {}
def read(keys=None,locked=False):
    if isinstance(keys,str):keys=[keys]
    wanted=list(SPECS) if keys is None else [key for key in keys if isinstance(key,str) and key in SPECS] if isinstance(keys,(list,tuple)) else []
    stored=_stored();values={};withheld=[]
    for key in wanted:
        if locked and SPECS[key]["private"]:
            withheld.append(key);continue
        if key not in stored:continue
        try:values[key]=clean(key,stored[key])
        except ValueError:continue
    return {"values":values,"withheld":withheld}
def write(key,value):
    _spec(key)
    stored_value=None if value is None else clean(key,value)
    def mutate(data):
        section=data.get(SECTION)
        if not isinstance(section,dict):
            section={};data[SECTION]=section
        if stored_value is None:section.pop(key,None)
        else:section[key]=stored_value
    if not _settings_lock.update_json(_settings_path(),mutate):raise ValueError("The preference could not be saved to settings.json.")
    return stored_value
