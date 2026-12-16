import copy,hashlib,json,os,re,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
CONFIG_DOC="profile_config.json"
BUILTIN_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"builtin_elements.json")
KNOWN_PORTS_FILE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"known_ports.json")
BUILTIN_STATUSES=(("open","Open"),("filtered","Filtered"),("closed","Closed"),("unknown","Unknown"),("open|filtered","Open or filtered"),("closed|filtered","Closed or filtered"))
STATUS_ID_RX=re.compile(r"^[a-z0-9_|-]{1,24}$")
PROTOCOLS=("tcp","udp","sctp")
MULTI_MODES=("join","each")
CHOICES_MAX=500
CHOICE_LENGTH_MAX=1000
KNOWN_PORTS_MAX=5000
USER_STATUSES_MAX=50
EDITABLE_KEYS=("multi","multi_mode","separator","choices","default_choice","feeds","hidden","port_statuses","value_type","collect_choices")
FEED_FIELD_TYPES={"ipv4":("ipv4_list","ip_list"),"ipv6":("ipv6_list","ip_list"),"ip":("ipv4_list","ipv6_list","ip_list"),"cidr":("cidr_list",),"hostname":("hostname_list","domain_list"),"domain":("domain_list",),"url":("url","url_list"),"email":("email","email_list"),"text":("text","list"),"path":("text","list"),"interface":("text","list"),"port":(),"secret":()}
LOOT_FEEDS={"text":("loot:username",),"secret":("loot:password","loot:hash","loot:nt_hash","loot:token")}
LOOT_HASH_FEEDS={"nt_hash":(1000,("ntlm","nt"))}
_LOCK=threading.RLock()
_CACHE={}
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").strip()
def _lower(value):return _norm(value).lower()
def _path():return os.path.join(_common_db.data_dir(),CONFIG_DOC)
def _read_file_json(path,default):
    try:
        with open(path,"r",encoding="utf-8") as handle:return json.load(handle)
    except Exception:return default
def _builtin_defaults():
    if "builtin" not in _CACHE:
        data=_read_file_json(BUILTIN_FILE,{})
        _CACHE["builtin"]=[item for item in data.get("elements") or [] if isinstance(item,dict) and item.get("id")]
    return _CACHE["builtin"]
def _builtin_ports():
    if "ports" not in _CACHE:
        data=_read_file_json(KNOWN_PORTS_FILE,{})
        _CACHE["ports"]=[item for item in data.get("ports") or [] if isinstance(item,dict)]
    return _CACHE["ports"]
def builtin_definitions():return copy.deepcopy(_builtin_defaults())
def _empty_state():return {"schema":1,"builtin":{},"custom":{},"port_statuses":[],"known_ports":[],"updated_at":""}
def _read_state():
    path=_path()
    if _doc_store.active(path):data=_doc_store.read_json(path,None)
    else:data=_read_file_json(path,None) if os.path.isfile(path) else None
    state=_empty_state()
    if isinstance(data,dict):
        for key in ("builtin","custom"):
            if isinstance(data.get(key),dict):state[key]={str(k):v for k,v in data[key].items() if isinstance(v,dict)}
        for key in ("port_statuses","known_ports"):
            if isinstance(data.get(key),list):state[key]=[item for item in data[key] if isinstance(item,dict)]
        state["updated_at"]=_norm(data.get("updated_at"))
    return state
def _write_state(state):
    state["updated_at"]=_now()
    path=_path()
    if _doc_store.active(path):ok=_doc_store.write_json(path,state)
    else:
        temporary=path+".tmp"
        try:
            os.makedirs(os.path.dirname(path),exist_ok=True)
            with open(temporary,"w",encoding="utf-8") as handle:json.dump(state,handle,ensure_ascii=False,indent=2)
            os.replace(temporary,path);ok=True
        except Exception:
            ok=False
            try:
                if os.path.isfile(temporary):os.remove(temporary)
            except Exception:pass
    _CACHE.pop("merged",None)
    if not ok:raise ValueError("The element settings could not be saved.")
    return True
def signature():return _doc_store.signature(_path())
def choice_id(value_type,value):return "c_"+hashlib.sha256(("choice|"+_values.dedupe_key(value_type,value)).encode("utf-8")).hexdigest()[:12]
def _choice_list(raw,value_type,strict=False):
    out=[];seen=set()
    for item in raw or []:
        if isinstance(item,dict):value,label=item.get("value"),_norm(item.get("label"))[:200]
        else:value,label=item,""
        text=_norm(value)
        if len(text)>CHOICE_LENGTH_MAX:
            if strict:raise ValueError(f"A choice is longer than {CHOICE_LENGTH_MAX} characters.")
            continue
        normalized,error=_values.normalize_element(value_type,text)
        if error:
            if strict:raise ValueError(f"The choice {text[:60]} is not valid: {error}.")
            continue
        key=_values.dedupe_key(value_type,normalized)
        if key in seen:continue
        seen.add(key)
        out.append({"id":choice_id(value_type,normalized),"value":normalized,"label":label})
    if len(out)>CHOICES_MAX:
        if strict:raise ValueError(f"An element can have at most {CHOICES_MAX} choices.")
        out=out[:CHOICES_MAX]
    return out
def _definition(name,builtin_id,settings,meaning="",description=""):
    value_type=settings.get("value_type") if settings.get("value_type") in _values.ELEMENT_VALUE_TYPES else "text"
    choices=_choice_list(settings.get("choices"),value_type)
    default_choice=_norm(settings.get("default_choice"))
    if default_choice and not any(choice["id"]==default_choice for choice in choices):default_choice=""
    mode=settings.get("multi_mode") if settings.get("multi_mode") in MULTI_MODES else ("join" if settings.get("multi") else "each")
    separator=settings.get("separator").replace("\\n","\n").replace("\\t","\t") if isinstance(settings.get("separator"),str) else " "
    if not 1<=len(separator)<=8:separator=" "
    return {"name":name,"lower":name.lower(),"builtin_id":builtin_id,"value_type":value_type,"multi":bool(settings.get("multi")),"multi_mode":mode,"separator":separator,"choices":choices,"default_choice":default_choice,"feeds":[str(feed) for feed in settings.get("feeds") or [] if _norm(feed)],"port_statuses":[str(status) for status in settings.get("port_statuses") or [] if _norm(status)],"collect_choices":bool(settings.get("collect_choices")),"hidden":bool(settings.get("hidden")) if builtin_id else False,"secret":value_type=="secret","meaning":meaning,"description":description}
def default_user_settings():return {"value_type":"text","multi":False,"multi_mode":"each","separator":" ","choices":[],"default_choice":"","feeds":[],"port_statuses":[],"collect_choices":False}
def _builtin_settings(default,override):
    settings={key:copy.deepcopy(default.get(key)) for key in ("value_type","multi","multi_mode","separator","choices","feeds","port_statuses","collect_choices")}
    settings["default_choice"]="";settings["hidden"]=False
    for key in EDITABLE_KEYS:
        if key=="value_type" or key=="collect_choices":continue
        if key in override:settings[key]=copy.deepcopy(override[key])
    return settings
def _merged():
    sig=(_path(),signature())
    cached=_CACHE.get("merged")
    if cached and cached[0]==sig:return cached[1]
    state=_read_state()
    elements={};builtin_names={}
    for default in _builtin_defaults():
        override=state["builtin"].get(default["id"]) or {}
        name=_norm(override.get("name")) or default["name"]
        definition=_definition(name,default["id"],_builtin_settings(default,override),default.get("meaning",""),default.get("description",""))
        elements[definition["lower"]]=definition
        builtin_names[default["id"]]=definition["lower"]
    for lower,settings in state["custom"].items():
        name=_norm(settings.get("name")) or lower
        if name.lower() in elements:continue
        merged=default_user_settings();merged.update({key:settings[key] for key in EDITABLE_KEYS if key in settings and key!="hidden"})
        elements[name.lower()]=_definition(name,"",merged)
    statuses=[{"id":status_id,"label":label,"builtin":True} for status_id,label in BUILTIN_STATUSES]
    builtin_ids={status_id for status_id,_label in BUILTIN_STATUSES}
    for item in state["port_statuses"]:
        status_id=_lower(item.get("id"))
        if STATUS_ID_RX.match(status_id) and status_id not in builtin_ids and not any(entry["id"]==status_id for entry in statuses):statuses.append({"id":status_id,"label":_norm(item.get("label"))[:60] or status_id,"builtin":False})
    merged={"elements":elements,"builtin_names":builtin_names,"port_statuses":statuses,"known_ports":_merge_known_ports(state["known_ports"])}
    _CACHE["merged"]=(sig,merged)
    return merged
def load():
    with _LOCK:return copy.deepcopy(_merged())
def _clean_port(item):
    if not isinstance(item,dict):return None
    try:port=int(item.get("port"))
    except (TypeError,ValueError):return None
    if not 0<=port<=65535:return None
    protocol=_lower(item.get("protocol") or item.get("proto") or "tcp")
    if protocol not in PROTOCOLS:return None
    service=_norm(item.get("service"))[:120]
    category=_norm(item.get("category"))[:60]
    return {"port":port,"protocol":protocol,"service":service,"category":category}
PORT_NOTE_FIELDS=("label","notes","c2")
def _port_notes(item):
    notes={}
    for name in ("label","notes"):
        text=_norm(item.get(name))[:600 if name=="notes" else 120]
        if text:notes[name]=text
    if item.get("c2") is True:notes["c2"]=True
    return notes
def _merge_known_ports(user_ports):
    table={}
    for item in _builtin_ports():
        clean=_clean_port(item)
        if clean:table[(clean["port"],clean["protocol"])]=dict(clean,builtin=True,**_port_notes(item))
    for item in user_ports or []:
        clean=_clean_port(item)
        if clean and clean["service"]:
            key=(clean["port"],clean["protocol"])
            notes={name:table[key][name] for name in PORT_NOTE_FIELDS if key in table and name in table[key]}
            table[key]=dict(clean,category=clean["category"] or (table[key]["category"] if key in table else ""),builtin=False,**notes)
    return [table[key] for key in sorted(table)]
def default_definition(name):
    text=_norm(name)
    return _definition(text,"",default_user_settings()) if text else None
def element(name):
    lower=_lower(name)
    if not lower:return None
    found=load()["elements"].get(lower)
    return found if found else default_definition(name)
def _copy_definition(found):return dict(found,choices=[dict(choice) for choice in found.get("choices") or []],feeds=list(found.get("feeds") or []),port_statuses=list(found.get("port_statuses") or []))
def element_from(config,name):
    lower=_lower(name)
    if not lower:return None
    found=(config or {}).get("elements",{}).get(lower)
    return _copy_definition(found) if found else default_definition(name)
def builtin_id_of(name,config=None):
    found=((config or load()).get("elements") or {}).get(_lower(name))
    return found.get("builtin_id","") if found else ""
def visible_builtin_names(config=None):
    elements=(config or load()).get("elements") or {}
    return [definition["name"] for definition in elements.values() if definition.get("builtin_id") and not definition.get("hidden")]
def _feed_ok(feed,value_type):
    text=_norm(feed)
    if not text:return False
    if text in feed_options(value_type):return True
    if "?" not in text:return False
    base,_question,condition=text.partition("?")
    if base not in feed_options(value_type):return False
    filter_field,equals,option=condition.partition("=")
    section=_catalog.section(base.split(".",1)[0])
    if not equals or not section or not section.get("repeatable"):return False
    target=_catalog.field(section["id"]+"."+filter_field)
    return bool(target) and target.get("type")=="select" and option in (target.get("options") or [])
def feed_options(value_type):
    wanted=FEED_FIELD_TYPES.get(value_type,("text","list"))
    out=[]
    for item in _catalog.fields():
        if item.get("type") in wanted:
            out.append(item["path"])
        elif value_type=="domain" and item.get("type")=="text" and item.get("format")=="domain":out.append(item["path"])
    if value_type=="port":out.append("ports")
    out.extend(LOOT_FEEDS.get(value_type,()))
    return out
def _parse_separator(value):
    text=str(value if value is not None else "")
    text=text.replace("\\n","\n").replace("\\t","\t")
    if not 1<=len(text)<=8:raise ValueError("The separator needs 1 to 8 characters.")
    return text
def _status_ids():return {item["id"] for item in _merged()["port_statuses"]}
def _validated_patch(current,patch,is_builtin):
    if not isinstance(patch,dict):raise ValueError("The element settings must be an object.")
    unknown=[key for key in patch if key not in EDITABLE_KEYS and key not in ("name","lower","builtin_id","secret","meaning","description")]
    if unknown:raise ValueError("Unknown element settings: "+", ".join(sorted(unknown))+".")
    settings={key:copy.deepcopy(current.get(key)) for key in EDITABLE_KEYS}
    if "value_type" in patch and patch["value_type"] not in (None,"") and patch["value_type"]!=current["value_type"]:
        if is_builtin:raise ValueError("The value type of a built-in element is fixed.")
        if patch["value_type"] not in _values.ELEMENT_VALUE_TYPES:raise ValueError("Unknown value type.")
        settings["value_type"]=patch["value_type"]
    value_type=settings["value_type"]
    if "multi" in patch and patch["multi"] is not None:settings["multi"]=bool(patch["multi"])
    if "multi_mode" in patch and patch["multi_mode"] not in (None,""):
        if patch["multi_mode"] not in MULTI_MODES:raise ValueError("The mode must be join or each.")
        settings["multi_mode"]=patch["multi_mode"]
    if "separator" in patch and patch["separator"] is not None:settings["separator"]=_parse_separator(patch["separator"])
    if "choices" in patch and patch["choices"] is not None:
        if not isinstance(patch["choices"],list):raise ValueError("Choices must be a list.")
        settings["choices"]=_choice_list(patch["choices"],value_type,True)
    elif settings["value_type"]!=current["value_type"]:settings["choices"]=_choice_list(settings["choices"],value_type,True)
    if "default_choice" in patch and patch["default_choice"] is not None:
        wanted=_norm(patch["default_choice"])
        if wanted:
            found=next((choice for choice in settings["choices"] if choice["id"]==wanted or choice["value"]==wanted),None)
            if not found:raise ValueError("The default choice must be one of the choices.")
            wanted=found["id"]
        settings["default_choice"]=wanted
    if settings.get("default_choice") and not any(choice["id"]==settings["default_choice"] for choice in settings["choices"]):settings["default_choice"]=""
    if "feeds" in patch and patch["feeds"] is not None:
        if not isinstance(patch["feeds"],list):raise ValueError("Feeds must be a list.")
        feeds=[]
        for feed in patch["feeds"]:
            text=_norm(feed)
            if not _feed_ok(text,value_type):raise ValueError(f"The field {text} cannot feed a {value_type} element.")
            if text not in feeds:feeds.append(text)
        settings["feeds"]=feeds
    elif settings["value_type"]!=current["value_type"]:settings["feeds"]=[feed for feed in settings["feeds"] if _feed_ok(feed,value_type)]
    if "port_statuses" in patch and patch["port_statuses"] is not None:
        if not isinstance(patch["port_statuses"],list):raise ValueError("Port statuses must be a list.")
        known=_status_ids()
        statuses=[]
        for status in patch["port_statuses"]:
            text=_lower(status)
            if text not in known:raise ValueError(f"Unknown port status {text}.")
            if text not in statuses:statuses.append(text)
        settings["port_statuses"]=statuses
    if "hidden" in patch and patch["hidden"] is not None:
        if not is_builtin and patch["hidden"]:raise ValueError("Only built-in elements can be hidden.")
        settings["hidden"]=bool(patch["hidden"]) if is_builtin else False
    if "collect_choices" in patch and patch["collect_choices"] is not None:
        if is_builtin and bool(patch["collect_choices"])!=bool(current.get("collect_choices")):raise ValueError("Collecting choices is fixed for a built-in element.")
        settings["collect_choices"]=bool(patch["collect_choices"])
    if settings["multi_mode"] not in MULTI_MODES:settings["multi_mode"]="each"
    return settings
def _builtin_default(builtin_id):return next((item for item in _builtin_defaults() if item["id"]==builtin_id),None)
def _store_builtin(state,builtin_id,settings,name):
    default=_builtin_default(builtin_id)
    base=_definition(default["name"],builtin_id,_builtin_settings(default,{}))
    override={}
    if name and name!=default["name"]:override["name"]=name
    for key in ("multi","multi_mode","separator","choices","default_choice","feeds","hidden","port_statuses"):
        if settings.get(key)!=base.get(key):override[key]=copy.deepcopy(settings.get(key))
    if override:state["builtin"][builtin_id]=override
    else:state["builtin"].pop(builtin_id,None)
def _store_custom(state,name,settings):
    record={"name":name}
    for key in ("value_type","multi","multi_mode","separator","choices","default_choice","feeds","port_statuses","collect_choices"):record[key]=copy.deepcopy(settings.get(key))
    state["custom"][name.lower()]=record
def _check_name(name):
    text=_norm(name)
    if len(text)>=2 and text.startswith("{") and text.endswith("}"):text=text[1:-1].strip()
    if not text or "{" in text or "}" in text or "\n" in text or "\r" in text:raise ValueError("Enter a valid element name.")
    return text
def set_element(name,patch):
    text=_check_name(name)
    with _LOCK:
        current=element(text)
        settings=_validated_patch(current,patch,bool(current["builtin_id"]))
        state=_read_state()
        if current["builtin_id"]:_store_builtin(state,current["builtin_id"],settings,current["name"])
        else:_store_custom(state,current["name"] if current["lower"] in state["custom"] else text,settings)
        _write_state(state)
        return element(text)
def reset_element(name):
    text=_check_name(name)
    with _LOCK:
        current=element(text)
        state=_read_state()
        if current["builtin_id"]:
            default=_builtin_default(current["builtin_id"])
            if current["name"]!=default["name"]:state["builtin"][current["builtin_id"]]={"name":current["name"]}
            else:state["builtin"].pop(current["builtin_id"],None)
        else:state["custom"].pop(current["lower"],None)
        _write_state(state)
        return element(text)
def _merge_choice_lists(first,second,value_type):return _choice_list(list(first or [])+list(second or []),value_type)
def adopt_builtin(builtin_id,name):
    text=_check_name(name)
    default=_builtin_default(_norm(builtin_id))
    if not default:raise ValueError("Unknown built-in element.")
    with _LOCK:
        config=load()
        builtin_lower=config["builtin_names"][default["id"]]
        builtin=config["elements"][builtin_lower]
        if text.lower() in config["elements"] and config["elements"][text.lower()].get("builtin_id") not in ("",default["id"]):raise ValueError("That name belongs to another built-in element.")
        state=_read_state()
        custom=state["custom"].pop(text.lower(),None) or {}
        settings={key:copy.deepcopy(builtin.get(key)) for key in EDITABLE_KEYS}
        settings["choices"]=_merge_choice_lists(builtin.get("choices"),custom.get("choices"),builtin["value_type"])
        _store_builtin(state,default["id"],settings,text)
        _write_state(state)
    old_name=builtin["name"]
    if old_name.lower()!=text.lower():
        try:
            from Cores.Services import targets_service as _targets_service
            _targets_service.unregister_element_everywhere(old_name)
        except Exception:pass
    return element(text)
def rename_element(old_name,new_name):
    old_text=_norm(old_name);new_text=_check_name(new_name)
    if not old_text:return None
    with _LOCK:
        config=load()
        current=config["elements"].get(old_text.lower())
        state=_read_state()
        target=config["elements"].get(new_text.lower())
        if current and current.get("builtin_id"):
            if target and target.get("builtin_id") and target["builtin_id"]!=current["builtin_id"]:raise ValueError("That name belongs to another built-in element.")
            custom=state["custom"].pop(new_text.lower(),None) if new_text.lower()!=old_text.lower() else None
            settings={key:copy.deepcopy(current.get(key)) for key in EDITABLE_KEYS}
            if custom:settings["choices"]=_merge_choice_lists(current.get("choices"),custom.get("choices"),current["value_type"])
            _store_builtin(state,current["builtin_id"],settings,new_text)
        else:
            record=state["custom"].pop(old_text.lower(),None)
            if record is None:return None
            if target and target.get("builtin_id"):
                settings={key:copy.deepcopy(target.get(key)) for key in EDITABLE_KEYS}
                settings["choices"]=_merge_choice_lists(target.get("choices"),record.get("choices"),target["value_type"])
                _store_builtin(state,target["builtin_id"],settings,target["name"])
            elif new_text.lower() in state["custom"] and new_text.lower()!=old_text.lower():
                existing=state["custom"][new_text.lower()]
                existing["choices"]=_merge_choice_lists(existing.get("choices"),record.get("choices"),existing.get("value_type") or "text")
            else:
                record["name"]=new_text
                state["custom"][new_text.lower()]=record
        _write_state(state)
    return None
def remove_element(name):
    text=_norm(name)
    with _LOCK:
        current=load()["elements"].get(text.lower())
        if current and current.get("builtin_id"):raise ValueError("Built-in elements cannot be removed. Hide it in the element editor.")
        state=_read_state()
        if state["custom"].pop(text.lower(),None) is not None:_write_state(state)
    return None
def add_choices(name,values):
    text=_check_name(name)
    with _LOCK:
        current=element(text)
        incoming=[value for value in (values if isinstance(values,(list,tuple)) else [values]) if _norm(value)]
        merged=_merge_choice_lists(current.get("choices"),incoming,current["value_type"])
        if len(merged)==len(current.get("choices") or []):return current
        settings={key:copy.deepcopy(current.get(key)) for key in EDITABLE_KEYS}
        settings["choices"]=merged
        state=_read_state()
        if current["builtin_id"]:_store_builtin(state,current["builtin_id"],settings,current["name"])
        else:_store_custom(state,current["name"],settings)
        _write_state(state)
        return element(text)
def port_statuses():return [dict(item) for item in load()["port_statuses"]]
def set_port_statuses(statuses):
    builtin_ids={status_id for status_id,_label in BUILTIN_STATUSES}
    wanted=[];seen=set()
    for item in statuses or []:
        if isinstance(item,str):item={"id":item,"label":item}
        if not isinstance(item,dict):raise ValueError("Each status needs an id and a label.")
        status_id=_lower(item.get("id"))
        if status_id in builtin_ids:continue
        if not STATUS_ID_RX.match(status_id):raise ValueError(f"The status id {status_id or '(empty)'} may use a-z, 0-9, _, | and - only, up to 24 characters.")
        if status_id in seen:raise ValueError(f"The status {status_id} is listed twice.")
        seen.add(status_id)
        wanted.append({"id":status_id,"label":_norm(item.get("label"))[:60] or status_id})
    if len(wanted)>USER_STATUSES_MAX:raise ValueError(f"Use at most {USER_STATUSES_MAX} custom statuses.")
    with _LOCK:
        state=_read_state()
        removed={_lower(item.get("id")) for item in state["port_statuses"]}-seen
        if removed:
            try:
                from Cores.Services import targets_service as _targets_service
                used=_targets_service.port_status_usage()
            except Exception:used=set()
            busy=sorted(removed&set(used))
            if busy:raise ValueError(f"The status {busy[0]} is used by ports. Move those ports to another status first.")
        state["port_statuses"]=wanted
        _write_state(state)
    return port_statuses()
def known_ports():return [dict(item) for item in load()["known_ports"]]
def add_known_ports(ports):
    with _LOCK:
        state=_read_state()
        table={}
        for item in state["known_ports"]:
            clean=_clean_port(item)
            if clean:table[(clean["port"],clean["protocol"])]=clean
        for item in ports or []:
            clean=_clean_port(item)
            if not clean:raise ValueError("Each known port needs a port from 0 to 65535 and the protocol tcp, udp or sctp.")
            if not clean["service"]:raise ValueError(f"Port {clean['port']}/{clean['protocol']} needs a service name.")
            table[(clean["port"],clean["protocol"])]=clean
        if len(table)>KNOWN_PORTS_MAX:raise ValueError(f"Use at most {KNOWN_PORTS_MAX} known ports of your own.")
        state["known_ports"]=[table[key] for key in sorted(table)]
        _write_state(state)
    return known_ports()
