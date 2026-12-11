import copy,re,secrets
from datetime import datetime,timezone
SCHEMA=1
LIBRARY_FORMAT="loya-tools"
LIBRARY_VERSION=1
KINDS=("cli","gui")
TARGETS=("kali","windows")
TERMINAL_MODES=("line","full")
SOURCES=("builtin","user","detected","plugin")
ACCEPTED_SOURCES=("builtin","user","detected")
CATEGORIES=(("recon","Recon","crosshair"),("osint","OSINT","eye"),("web","Web","globe"),("passwords","Passwords","key"),("wireless","Wireless","wifi"),("exploitation","Exploitation","bug"),("sniffing","Sniffing","network"),("forensics","Forensics","search"),("reporting","Reporting","report"),("custom","My tools","wrench"),("other","Other","app-window"))
CATEGORY_IDS=tuple(category[0] for category in CATEGORIES)
CATEGORY_LABELS={category[0]:category[1] for category in CATEGORIES}
CATEGORY_ICONS={category[0]:category[2] for category in CATEGORIES}
TOOL_ICONS=("wrench","command-line","app-window","crosshair","globe","key","wifi","bug","network","search","report","shield","server","database","hash","lock","eye","target","scope","terminal-out")
RESERVED_ALIASES=frozenset(("echo","rem","set","call","if","for","goto","cls","exit","cd","start","help","loya","tools","all"))
ALIAS_RX=re.compile(r"^[a-z0-9][a-z0-9_.-]{0,31}$")
BINARY_NAME_RX=re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}$")
PACKAGE_RX=re.compile(r"^[a-z0-9][a-z0-9+.-]{0,63}$")
DISTRO_RX=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEFAULT_DISTRO="kali-linux"
HOTKEY_RX=re.compile(r"^(Ctrl\+)?(Alt\+)?(Shift\+)?([A-Z0-9]|F(?:[1-9]|1[0-2])|Space|Enter|Tab|Escape|Backspace|Delete|Insert|Home|End|PageUp|PageDown|ArrowUp|ArrowDown|ArrowLeft|ArrowRight)$")
FUNCTION_KEY_RX=re.compile(r"^F(?:[1-9]|1[0-2])$")
CONFIRM_MODES=("always","risky","never")
INTEGRATION_MAX_BYTES=16384
NAME_MAX=60
ARGUMENTS_MAX=2000
DESCRIPTION_MAX=500
DOCS_URL_MAX=300
PATH_MAX=255
USER_ID_RX=re.compile(r"^t_[0-9a-f]{12}$")
BUILTIN_ID_RX=re.compile(r"^b_[a-z0-9_]{1,40}$")
DOCS_URL_RX=re.compile(r"^https?://[^\s]+$",re.I)
WINDOWS_PATH_RX=re.compile(r"^[A-Za-z]:\\")
WINDOWS_SCRIPT_EXTENSIONS=(".bat",".cmd",".ps1",".vbs",".js",".lnk")
WINDOWS_PATH_FORBIDDEN=frozenset('"%<>|*?')
CONTROL_RX=re.compile(r"[\x00-\x1f\x7f]")
VIEW_KEYS=("builtin","modified","hidden","installed","available","unavailable_reason","install_command","shell_id")
PROTECTED_KEYS=("id","source","schema","revision","created_at","updated_at")
DEFAULT_SETTINGS={"hotkeys_enabled":True,"confirm_mode":"risky","show_hidden":False}
NAMED_KEYS={"space":"Space","enter":"Enter","tab":"Tab","escape":"Escape","esc":"Escape","backspace":"Backspace","delete":"Delete","insert":"Insert","home":"Home","end":"End","pageup":"PageUp","pagedown":"PageDown","arrowup":"ArrowUp","arrowdown":"ArrowDown","arrowleft":"ArrowLeft","arrowright":"ArrowRight","up":"ArrowUp","down":"ArrowDown","left":"ArrowLeft","right":"ArrowRight"}
def now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def new_id():return "t_"+secrets.token_hex(6)
def _text(value):return "" if value is None else str(value)
def _flag(value):return value is True or (isinstance(value,(int,float)) and not isinstance(value,bool) and value==1) or _text(value).strip().lower() in ("true","1","yes","on")
def _error(field,message):return {"field":field,"message":message}
def empty_library():return {"format":LIBRARY_FORMAT,"version":LIBRARY_VERSION,"catalog_version":0,"revision":0,"updated_at":"","settings":dict(DEFAULT_SETTINGS),"tools":[],"builtin":{},"hidden":[],"detection":{}}
def _whole_number(value,default=0):return value if isinstance(value,int) and not isinstance(value,bool) else default
def _clean_settings(raw):
    settings=dict(DEFAULT_SETTINGS)
    if not isinstance(raw,dict):return settings
    for key,value in raw.items():
        if key in ("hotkeys_enabled","show_hidden"):settings[key]=_flag(value)
        elif key=="confirm_mode":settings[key]=value if value in CONFIRM_MODES else DEFAULT_SETTINGS["confirm_mode"]
        elif isinstance(key,str):settings[key]=value
    return settings
def migrate(data):
    if not isinstance(data,dict):return empty_library(),False
    library=copy.deepcopy(data)
    version=_whole_number(library.get("version"))
    read_only=version>LIBRARY_VERSION
    library["format"]=LIBRARY_FORMAT
    if not read_only:library["version"]=LIBRARY_VERSION
    library["catalog_version"]=_whole_number(library.get("catalog_version"))
    library["revision"]=max(0,_whole_number(library.get("revision")))
    library["updated_at"]=_text(library.get("updated_at"))
    library["settings"]=_clean_settings(library.get("settings"))
    tools=[]
    for record in library.get("tools") if isinstance(library.get("tools"),list) else []:
        if not isinstance(record,dict):continue
        record=dict(record)
        if not isinstance(record.get("schema"),int):record["schema"]=SCHEMA
        tools.append(record)
    library["tools"]=tools
    builtin=library.get("builtin") if isinstance(library.get("builtin"),dict) else {}
    library["builtin"]={str(key):dict(value) for key,value in builtin.items() if isinstance(value,dict)}
    hidden=[]
    for tool_id in library.get("hidden") if isinstance(library.get("hidden"),list) else []:
        if isinstance(tool_id,str) and tool_id not in hidden:hidden.append(tool_id)
    library["hidden"]=hidden
    library["detection"]=library.get("detection") if isinstance(library.get("detection"),dict) else {}
    return library,read_only
def normalize_settings(patch,current):
    settings=_clean_settings(current)
    if not isinstance(patch,dict):raise ValueError("The tool settings are not valid.")
    for key,value in patch.items():
        if key in ("hotkeys_enabled","show_hidden"):settings[key]=bool(value) if isinstance(value,bool) else _flag(value)
        elif key=="confirm_mode":
            if value not in CONFIRM_MODES:raise ValueError("Choose Always, Only risky commands or Never.")
            settings[key]=value
    return settings
def normalize_hotkey(text):
    value=re.sub(r"\s+","",_text(text))
    if not value:return ""
    modifiers=set();key=None
    for part in [part for part in value.split("+") if part]:
        lower=part.lower()
        if lower in ("ctrl","control"):modifiers.add("Ctrl")
        elif lower=="alt":modifiers.add("Alt")
        elif lower=="shift":modifiers.add("Shift")
        elif key is not None:raise ValueError("A hot key has one key besides Ctrl, Alt and Shift.")
        elif lower in NAMED_KEYS:key=NAMED_KEYS[lower]
        elif re.fullmatch(r"f(?:[1-9]|1[0-2])",lower):key=lower.upper()
        elif len(part)==1:key=part.upper()
        else:raise ValueError("Use Ctrl, Alt or Shift with a letter, a digit, F1 to F12 or a named key.")
    if key is None:raise ValueError("A hot key needs a key besides Ctrl, Alt and Shift.")
    combo="+".join([name for name in ("Ctrl","Alt","Shift") if name in modifiers]+[key])
    if not HOTKEY_RX.match(combo):raise ValueError("Use Ctrl, Alt or Shift with a letter, a digit, F1 to F12 or a named key.")
    if "Ctrl" not in modifiers and "Alt" not in modifiers and not FUNCTION_KEY_RX.match(key):raise ValueError("A hot key needs Ctrl or Alt, unless it is F1 to F12.")
    return combo
def _has_parent_segment(path):return ".." in re.split(r"[\\/]",path)
def _windows_path_error(path):
    if len(path)>PATH_MAX:return "The path is longer than %d characters."%PATH_MAX
    if CONTROL_RX.search(path) or any(character in WINDOWS_PATH_FORBIDDEN for character in path[2:]):return "The path has characters that are not allowed."
    if _has_parent_segment(path):return "The path cannot hold a .. folder."
    return ""
def binary_error(binary,target,kind):
    if not binary:return "Enter the program to start."
    if target=="kali":
        if BINARY_NAME_RX.match(binary):return ""
        if binary.startswith("/") and len(binary)<=PATH_MAX and not CONTROL_RX.search(binary) and not _has_parent_segment(binary) and binary.rstrip("/")!="":return ""
        return "Use a program name such as nmap or an absolute path such as /usr/bin/nmap."
    lower=binary.lower()
    if kind=="gui" and lower.endswith(WINDOWS_SCRIPT_EXTENSIONS):return "Windows GUI programs must be .exe files. Batch files, scripts and shortcuts are refused."
    if BINARY_NAME_RX.match(binary):return ""
    if WINDOWS_PATH_RX.match(binary):
        problem=_windows_path_error(binary)
        if problem:return problem
        if kind=="gui" and not lower.endswith(".exe"):return "Windows GUI programs must be .exe files."
        return ""
    return "Use a program name such as putty or an absolute path such as C:\\Tools\\putty.exe."
def working_dir_error(path,target):
    if path in ("","~"):return ""
    if target=="kali":
        if len(path)>PATH_MAX or CONTROL_RX.search(path):return "The folder is not valid."
        if path.startswith("/") or path.startswith("~/"):return ""
        return "Use an absolute Linux folder such as /home/kali/work or ~/work."
    if WINDOWS_PATH_RX.match(path):return _windows_path_error(path)
    return "Use an absolute Windows folder such as C:\\Work, or ~."
def _record_source(record,errors):
    source=_text(record.get("source") or "user")
    if source=="plugin":errors.append(_error("source","Plugin tools are not supported in this version."))
    elif source not in ACCEPTED_SOURCES:errors.append(_error("source","The tool source is not valid."))
    return source
def _record_id(record,source,errors):
    tool_id=_text(record.get("id"))
    if source=="builtin":
        if not BUILTIN_ID_RX.match(tool_id):errors.append(_error("id","The built-in tool id is not valid."))
        return tool_id
    return tool_id if USER_ID_RX.match(tool_id) else new_id()
def _check_text(record,field,maximum,errors,label,required=False):
    value=_text(record.get(field)).strip()
    if required and not value:errors.append(_error(field,"Enter the %s."%label))
    elif len(value)>maximum:errors.append(_error(field,"The %s is longer than %d characters."%(label,maximum)))
    return value
def normalize_record(raw,existing=None,platform=None):
    if not isinstance(raw,dict):return None,[_error("record","The tool is not valid.")]
    errors=[]
    base=copy.deepcopy(existing) if isinstance(existing,dict) else {}
    record={key:value for key,value in base.items() if key not in VIEW_KEYS}
    for key,value in raw.items():
        if not isinstance(key,str) or key in VIEW_KEYS or (base and key in PROTECTED_KEYS):continue
        record[key]=copy.deepcopy(value)
    record["schema"]=SCHEMA
    source=_record_source(record,errors)
    record["source"]=source
    record["id"]=_record_id(record,source,errors)
    name=_check_text(record,"name",NAME_MAX,errors,"name",True)
    if CONTROL_RX.search(name):errors.append(_error("name","The name cannot hold control characters."))
    record["name"]=name
    alias=_text(record.get("alias")).strip().lower()
    if alias.startswith("@"):alias=alias[1:]
    if not ALIAS_RX.match(alias):errors.append(_error("alias","An alias has 1 to 32 characters (a to z, 0 to 9, _, . and -) and starts with a letter or a digit."))
    elif alias in RESERVED_ALIASES:errors.append(_error("alias","@%s is reserved. Choose another alias."%alias))
    record["alias"]=alias
    kind=_text(record.get("kind") or "cli").strip().lower()
    if kind not in KINDS:errors.append(_error("kind","Choose CLI or GUI."))
    record["kind"]=kind
    target=_text(record.get("target") or "kali").strip().lower()
    if target not in TARGETS:errors.append(_error("target","Choose Kali or Windows."))
    elif target=="windows" and platform=="linux":errors.append(_error("target","Windows programs cannot run on Linux."))
    record["target"]=target
    binary=_text(record.get("binary")).strip()
    problem=binary_error(binary,target,kind)
    if problem:errors.append(_error("binary",problem))
    record["binary"]=binary
    package=_text(record.get("package")).strip()
    if package and not PACKAGE_RX.match(package):errors.append(_error("package","Use an apt package name such as nmap, or leave it empty."))
    record["package"]=package
    arguments=_text(record.get("arguments"))
    if len(arguments)>ARGUMENTS_MAX:errors.append(_error("arguments","The arguments are longer than %d characters."%ARGUMENTS_MAX))
    if any(character in arguments for character in "\x00\r\n"):errors.append(_error("arguments","The arguments must fit on one line."))
    record["arguments"]=arguments.strip()
    mode=_text(record.get("terminal_mode") or "line").strip().lower()
    if mode not in TERMINAL_MODES:errors.append(_error("terminal_mode","Choose Line mode or Full terminal."))
    record["terminal_mode"]=mode
    record["needs_root"]=_flag(record.get("needs_root"))
    working_dir=_text(record.get("working_dir")).strip()
    problem=working_dir_error(working_dir,target)
    if problem:errors.append(_error("working_dir",problem))
    record["working_dir"]=working_dir
    distro=_text(record.get("distro")).strip()
    if distro==DEFAULT_DISTRO or target!="kali":distro=""
    if distro and not DISTRO_RX.match(distro):errors.append(_error("distro","Use a WSL distro name such as kali-linux or Ubuntu-24.04."))
    record["distro"]=distro
    try:record["hotkey"]=normalize_hotkey(record.get("hotkey"))
    except ValueError as error:
        errors.append(_error("hotkey",str(error)));record["hotkey"]=_text(record.get("hotkey"))
    category=_text(record.get("category") or "custom").strip().lower()
    if category not in CATEGORY_IDS:errors.append(_error("category","Choose a category from the list."))
    record["category"]=category
    icon=_text(record.get("icon") or CATEGORY_ICONS.get(category,"wrench")).strip()
    if icon not in TOOL_ICONS:errors.append(_error("icon","Choose an icon from the list."))
    record["icon"]=icon
    record["favorite"]=_flag(record.get("favorite"))
    description=re.sub(r"[\r\n\t]+"," ",_check_text(record,"description",DESCRIPTION_MAX,errors,"description"))
    if CONTROL_RX.search(description):errors.append(_error("description","The description cannot hold control characters."))
    record["description"]=description
    docs_url=_check_text(record,"docs_url",DOCS_URL_MAX,errors,"docs link")
    if docs_url and not DOCS_URL_RX.match(docs_url):errors.append(_error("docs_url","Use a link that starts with http:// or https://."))
    record["docs_url"]=docs_url
    from Cores.Services.tools import registry as _registry
    try:record["integration"]=_registry.validate_slot(record.get("integration"))
    except ValueError as error:
        errors.append(_error("integration",str(error)));record["integration"]=None
    stamp=now()
    record["created_at"]=_text(record.get("created_at")) or stamp
    record["updated_at"]=_text(record.get("updated_at")) or record["created_at"]
    record["revision"]=max(0,_whole_number(record.get("revision")))
    return record,errors
def check_unique(records):
    problems=[]
    for field in ("alias","hotkey"):
        seen={}
        for record in records:
            value=_text(record.get(field)).strip()
            value=value.lower() if field=="alias" else value
            if not value:continue
            first=seen.get(value)
            if first is None:
                seen[value]=record;continue
            for this,other in ((record,first),(first,record)):
                message="The alias @%s is already used by %s."%(value,other.get("name")) if field=="alias" else "Already used by %s."%other.get("name")
                problems.append({"field":field,"id":this.get("id"),"other_id":other.get("id"),"message":message})
    return problems
