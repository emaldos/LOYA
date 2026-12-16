import copy,json,re,secrets,threading
from datetime import datetime,timedelta,timezone
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
SCHEMA_VERSION=2
TOOL_SOURCES=("metasploit","kerberos","nmap","masscan","nuclei","ffuf","httpx","subfinder","amass","assetfinder","dnsx","naabu","theharvester","crtsh","holehe","nessus","openvas","burp","zap","nikto","testssl","sslscan","netexec","enum4linux","bloodhound","gobuster","feroxbuster","wpscan","secretsdump","potfile","responder","kerbrute","sherlock","maigret","spiderfoot","recon_ng","exiftool","metagoofil","whois","dnsrecon","asnmap","h8mail","gowitness","aquatone","eyewitness","prowler","scoutsuite","mobsf","airodump","kismet","har")
SOURCES=("manual","migrated","import")+TOOL_SOURCES+("osint","list_import","ai","chain","api")
IMPORT_BY=("operator","ai","chain","schedule")
CONFIDENCE_LEVELS=("unrated","low","medium","high","confirmed")
CONFIDENCE_DEFAULT="unrated"
LEGACY_CLEAR_SOURCES=("api","migrated")
PORT_PROTOCOLS=("tcp","udp","sctp")
BUILTIN_PORT_STATUSES=("open","filtered","closed","unknown","open|filtered","closed|filtered")
PORT_TEXT_FIELDS=(("service",120),("product",120),("version",300),("host_address",100),("note",500))
PORT_STALE_FIELDS=("stale","stale_since")
PORT_DETAIL_FIELDS=("service","product","version")
PORT_FINGERPRINT_SOURCES=("nmap",)
PORT_UNKNOWN_TEXTS=("","unknown","?")
STALE_SINCE_MAX=40
IMPORT_COUNT_KEYS=("values","records","ports","skipped")
IMPORT_OPTIONAL_COUNT_KEYS=("stale",)
POSITION_CACHE_MAX=32
PORTS_MAX=50000
EXTRA_MAX=200
IMPORTS_MAX=200
NOTE_MAX=500
EXTRA_LABEL_MAX=100
EXTRA_VALUE_MAX=2000
SERVICES_MAX=500
PROFILE_BYTES_MAX=8*1024*1024
PROFILE_KEYS=("fields","records","ports","element_values","defaults","extra","imports")
MASK="•"*6
_position_cache={}
_position_lock=threading.Lock()
_ID_RX={"v":re.compile(r"^v_[0-9a-f]{12}$"),"r":re.compile(r"^r_[0-9a-f]{12}$"),"p":re.compile(r"^p_[0-9a-f]{12}$"),"x":re.compile(r"^x_[0-9a-f]{12}$"),"i":re.compile(r"^i_[0-9a-f]{12}$")}
_clock_lock=threading.Lock()
_last_moment=[datetime.min.replace(tzinfo=timezone.utc)]
def _now():
    with _clock_lock:
        moment=max(datetime.now(timezone.utc),_last_moment[0]+timedelta(microseconds=1))
        _last_moment[0]=moment
    return moment.isoformat(timespec="microseconds")
def _norm(value):return (str(value) if value is not None else "").strip()
def new_id(prefix):return prefix+"_"+secrets.token_hex(6)
def _id_of(item):
    value=item.get("id") if isinstance(item,dict) else None
    return value if isinstance(value,str) else ""
def _by_id(items):return {_id_of(item):item for item in items if _id_of(item)}
def _valid_id(prefix,value):return bool(_ID_RX[prefix].match(_norm(value)))
def _source(source):
    text=_norm(source).lower()
    return text if text in SOURCES else "api"
def empty_profile():return {"fields":{},"records":{},"ports":[],"element_values":{},"defaults":{},"extra":[],"imports":[]}
def ensure_profile(row):
    profile=row.get("profile")
    if not isinstance(profile,dict):profile={}
    for key,default in empty_profile().items():
        if not isinstance(profile.get(key),type(default)):profile[key]=default
    row["profile"]=profile
    return profile
def new_entry(value,source,import_id="",note="",confidence=""):
    now=_now();origin=_source(source)
    entry={"id":new_id("v"),"value":value,"source":origin,"added_at":now,"last_seen_at":now,"seen_by":[origin],"import_id":_norm(import_id)}
    if _norm(note):entry["note"]=_norm(note)[:NOTE_MAX]
    set_confidence(entry,confidence)
    return entry
def clean_confidence(level):
    text=_norm(level).lower() or CONFIDENCE_DEFAULT
    if text not in CONFIDENCE_LEVELS:raise ValueError("Confidence is one of: "+", ".join(CONFIDENCE_LEVELS)+".")
    return text
def confidence_of(item):
    text=_norm(item.get("confidence")).lower() if isinstance(item,dict) else ""
    return text if text in CONFIDENCE_LEVELS else CONFIDENCE_DEFAULT
def set_confidence(item,level):
    if not isinstance(item,dict):return CONFIDENCE_DEFAULT
    text=clean_confidence(level)
    if text==CONFIDENCE_DEFAULT:item.pop("confidence",None)
    else:item["confidence"]=text
    return text
def _touch(entry,source):
    origin=_source(source)
    seen=entry.get("seen_by") if isinstance(entry.get("seen_by"),list) else []
    entry["seen_by"]=sorted(set(seen)|{origin})
    entry["last_seen_at"]=_now()
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _error(path,message,record_id="",index=-1):return {"path":path,"record_id":record_id or "","index":index,"message":message}
def _element_definition(name,config=None):
    from Cores.Services.profiles import element_config as _element_config
    return _element_config.element_from(config,name) if config is not None else _element_config.element(name)
def _element_key(profile,name):
    lower=_norm(name).lower()
    return next((key for key in profile["element_values"] if key.lower()==lower),_norm(name))
def _index_positions(records,cached):
    for position in range(cached["count"],len(records)):
        record_id=_id_of(records[position])
        if record_id:cached["positions"].setdefault(record_id,position)
    cached["count"]=len(records)
def _record_position(records,record_id):
    if not isinstance(record_id,str) or not record_id or not isinstance(records,list) or not records:return -1
    with _position_lock:
        cached=_position_cache.get(id(records))
        if cached is None or cached["count"]>len(records):
            if cached is None and len(_position_cache)>=POSITION_CACHE_MAX:_position_cache.pop(next(iter(_position_cache)))
            cached=_position_cache[id(records)]={"count":0,"positions":{}}
        _index_positions(records,cached)
        position=cached["positions"].get(record_id,-1)
        if 0<=position<len(records) and _id_of(records[position])==record_id:return position
        cached["count"]=0;cached["positions"]={}
        _index_positions(records,cached)
        return cached["positions"].get(record_id,-1)
def _find_record(profile,section_id,record_id):
    records=profile["records"].get(section_id) or []
    position=_record_position(records,record_id)
    return records[position] if position>=0 else None
def _record_exists(profile,section_id,value):
    if not isinstance(value,str):return value in _record_ids(profile,section_id)
    return _record_position(profile["records"].get(section_id) or [],value)>=0
def _record_ids(profile,section_id):return {_id_of(record) for record in profile["records"].get(section_id) or [] if _id_of(record)}
def _locate(profile,path,record_id=""):
    text=_norm(path)
    if text.lower().startswith("element:"):
        name=text.split(":",1)[1].strip()
        if not name:raise ValueError("Name the element after element:.")
        return profile["element_values"],_element_key(profile,name),{"type":"element","name":name}
    spec=_catalog.field(text)
    if not spec:raise ValueError(f"Unknown field {text}.")
    if spec.get("repeatable"):
        record=_find_record(profile,spec["section"],_norm(record_id))
        if record is None:raise ValueError(f"Record {_norm(record_id) or '(none)'} not found in {spec['section']}.")
        if not isinstance(record.get("fields"),dict):record["fields"]={}
        return record["fields"],spec["id"],spec
    return profile["fields"],spec["path"],spec
def _dedupe_type(spec,config=None):
    if spec.get("type")!="element":return spec["type"]
    if not spec.get("value_type"):spec["value_type"]=_element_definition(spec["name"],config)["value_type"]
    return spec["value_type"]
def _normalize_for(spec,raw,profile,config=None):
    if spec.get("type")=="element":
        value_type=_dedupe_type(spec,config)
        value,error=_values.normalize_element(value_type,raw)
        return value,error,"",value_type
    value,error,warning=_values.normalize(spec["type"],raw,spec)
    if not error and spec["type"] in ("record_ref","record_ref_list") and not _record_exists(profile,spec.get("ref",""),value):return None,"That record does not exist",warning,spec["type"]
    return value,error,warning,spec["type"]
def _raw_items(raw_values):
    if raw_values is None:return []
    if isinstance(raw_values,(list,tuple)):return list(raw_values)
    return [raw_values]
def _raw_value(item):return item.get("value") if isinstance(item,dict) else item
def _is_list_spec(spec):return spec.get("type")=="element" or _values.is_list_type(spec.get("type"))
def _list_cap(spec):
    if spec.get("type")=="element":return _values.PLAIN_LIST_MAX
    return _values.list_max(spec["type"],spec)
def add_values(row,path,raw_values,source,record_id="",import_id="",config=None):
    profile=ensure_profile(row)
    container,key,spec=_locate(profile,path,record_id)
    out={"added":[],"duplicates":[],"invalid":[],"warnings":[]}
    items=_raw_items(raw_values)
    if _is_list_spec(spec):
        current=_entries(container.get(key))
        dedupe_type=_dedupe_type(spec,config)
        index={_values.dedupe_key(dedupe_type,entry.get("value")):entry for entry in current}
        for item in items:
            value,error,warning,dedupe_type=_normalize_for(spec,_raw_value(item),profile,config)
            if error:
                out["invalid"].append({"value":_norm(_raw_value(item)),"error":error});continue
            found=index.get(_values.dedupe_key(dedupe_type,value))
            if found is not None:
                _touch(found,source);out["duplicates"].append(value);continue
            if len(current)>=_list_cap(spec):
                out["invalid"].append({"value":_norm(value),"error":f"This field holds at most {_list_cap(spec)} values"});continue
            entry=new_entry(value,source,import_id)
            current.append(entry);index[_values.dedupe_key(dedupe_type,value)]=entry
            out["added"].append(entry)
            if warning:out["warnings"].append({"value":value,"warning":warning})
        if current:container[key]=current
        else:container.pop(key,None)
        return out
    for item in items[-1:]:
        value,error,warning,dedupe_type=_normalize_for(spec,_raw_value(item),profile,config)
        if error:
            out["invalid"].append({"value":_norm(_raw_value(item)),"error":error});continue
        existing=container.get(key) if isinstance(container.get(key),dict) else None
        if existing is not None and _values.dedupe_key(dedupe_type,existing.get("value"))==_values.dedupe_key(dedupe_type,value) and existing.get("value")==value:
            _touch(existing,source);out["duplicates"].append(value);continue
        entry=new_entry(value,source,import_id)
        container[key]=entry
        out["added"].append(entry)
        if warning:out["warnings"].append({"value":value,"warning":warning})
    return out
def remove_values(row,path,value_ids,record_id=""):
    profile=ensure_profile(row)
    container,key,spec=_locate(profile,path,record_id)
    wanted={_norm(item) for item in _raw_items(value_ids) if _norm(item)}
    stored=container.get(key)
    if isinstance(stored,dict):
        if _id_of(stored) in wanted:
            container.pop(key,None);return 1
        return 0
    kept=[entry for entry in _entries(stored) if _id_of(entry) not in wanted]
    removed=len(_entries(stored))-len(kept)
    if kept:container[key]=kept
    else:container.pop(key,None)
    return removed
def set_scalar(row,path,raw,source,record_id=""):
    profile=ensure_profile(row)
    try:container,key,spec=_locate(profile,path,record_id)
    except ValueError as error:return str(error)
    if _is_list_spec(spec):return "This is a list field: add or remove values instead."
    if raw is None or (isinstance(raw,str) and not raw.strip()):
        container.pop(key,None);return ""
    result=add_values(row,path,[raw],source,record_id)
    return result["invalid"][0]["error"] if result["invalid"] else ""
def _title_of(section,record):
    title_field=section.get("title_field")
    stored=(record.get("fields") or {}).get(title_field)
    entries=_entries(stored)
    return _norm(entries[0].get("value")) if entries else ""
def _match_record(profile,section,match):
    records=[record for record in profile["records"].get(section["id"]) or [] if isinstance(record,dict)]
    for field_id,raw in (match or {}).items():
        spec=_catalog.field(section["id"]+"."+str(field_id))
        if not spec:continue
        for item in _raw_items(raw):
            value,error,_warning=_values.normalize(spec["type"],_raw_value(item),spec)
            if error:continue
            key=_values.dedupe_key(spec["type"],value)
            for record in records:
                for entry in _entries((record.get("fields") or {}).get(spec["id"])):
                    if _values.dedupe_key(spec["type"],entry.get("value"))==key:return record
    return None
def _item_import(item,import_id,imports):
    if _norm(import_id) or not imports or not isinstance(item,dict):return import_id
    wanted=_norm(item.get("import_id"))
    return wanted if wanted in imports else import_id
def _assign(container,key,spec,raw,source,import_id,merge,errors,path,record_id,profile,config=None,imports=()):
    items=_raw_items(raw) if _is_list_spec(spec) else ([] if raw is None else [raw])
    items=[item for item in items if not (item is None or (isinstance(item,str) and not item.strip()) or (isinstance(item,dict) and _raw_value(item) in (None,"") and not item.get("masked")))]
    stored=_entries(container.get(key))
    by_id=_by_id(stored)
    if not items:
        if not merge:container.pop(key,None)
        return
    kept=list(stored) if merge else []
    dedupe_type=_dedupe_type(spec,config)
    keys={_values.dedupe_key(dedupe_type,entry.get("value")):entry for entry in kept}
    for index,item in enumerate(items):
        item_id=_id_of(item)
        if isinstance(item,dict) and item.get("masked") and item_id in by_id:
            entry=by_id[item_id]
            if entry not in kept:kept.append(entry)
            continue
        if item_id in by_id and by_id[item_id].get("unchecked") and by_id[item_id].get("value")==_raw_value(item):
            entry=by_id[item_id]
            if entry not in kept:kept.append(entry)
            continue
        value,error,_warning,dedupe_type=_normalize_for(spec,_raw_value(item),profile,config)
        if error:
            errors.append(_error(path,error,record_id,index if _is_list_spec(spec) else -1));continue
        dedupe=_values.dedupe_key(dedupe_type,value)
        if dedupe in keys:
            if merge:_touch(keys[dedupe],source)
            continue
        existing=next((entry for entry in stored if _values.dedupe_key(dedupe_type,entry.get("value"))==dedupe and entry.get("value")==value),None)
        if existing is None and item_id in by_id and by_id[item_id].get("value")==value:existing=by_id[item_id]
        entry=existing if existing is not None else new_entry(value,source,_item_import(item,import_id,imports),item.get("note","") if isinstance(item,dict) else "")
        if existing is not None and merge:_touch(existing,source)
        if isinstance(item,dict) and "note" in item and existing is not None:
            note=_norm(item.get("note"))[:NOTE_MAX]
            if note:entry["note"]=note
            else:entry.pop("note",None)
        kept.append(entry);keys[dedupe]=entry
    if _is_list_spec(spec):
        if len(kept)>_list_cap(spec):errors.append(_error(path,f"This field holds at most {_list_cap(spec)} values",record_id))
        if kept:container[key]=kept
        else:container.pop(key,None)
    else:
        if kept:container[key]=kept[-1]
        elif not merge:container.pop(key,None)
def _clean_extra(raw,errors,path,record_id=""):
    out=[]
    for index,item in enumerate(raw if isinstance(raw,list) else []):
        if not isinstance(item,dict):
            errors.append(_error(path,"Each additional field needs a label and a value",record_id,index));continue
        label=_norm(item.get("label"));value=_norm(item.get("value"))
        if not label and not value:continue
        if not label:
            errors.append(_error(path,"Give the additional field a label",record_id,index));continue
        if len(label)>EXTRA_LABEL_MAX or len(value)>EXTRA_VALUE_MAX:
            errors.append(_error(path,f"Labels take {EXTRA_LABEL_MAX} and values {EXTRA_VALUE_MAX} characters at most",record_id,index));continue
        out.append({"id":item.get("id") if _valid_id("x",item.get("id")) else new_id("x"),"label":label,"value":value})
    if len(out)>EXTRA_MAX:errors.append(_error(path,f"Use at most {EXTRA_MAX} additional fields",record_id))
    return out
def _build_record(profile,section,record,fields,source,import_id,merge,errors,record_id,config=None,imports=()):
    work=copy.deepcopy(record)
    if not isinstance(work.get("fields"),dict):work["fields"]={}
    for field_id,raw in (fields or {}).items():
        if field_id=="extra":
            work["extra"]=_clean_extra(raw,errors,section["id"]+".extra",record_id) if not merge else work.get("extra",[])+_clean_extra(raw,errors,section["id"]+".extra",record_id)
            continue
        spec=_catalog.field(section["id"]+"."+str(field_id))
        if not spec:
            errors.append(_error(section["id"]+"."+str(field_id),"Unknown field",record_id));continue
        _assign(work["fields"],spec["id"],spec,raw,source,import_id,merge,errors,spec["path"],record_id,profile,config,imports)
    if not _title_of(section,work):errors.append(_error(section["id"]+"."+section.get("title_field",""),"This field is required",record_id))
    work["updated_at"]=_now()
    return work
def upsert_record(row,section_id,fields,source,record_id="",match=None,import_id=""):
    profile=ensure_profile(row)
    section=_catalog.section(section_id)
    if not section or not section.get("repeatable"):return None,False,[_error(_norm(section_id),"Unknown record section")]
    records=profile["records"].setdefault(section["id"],[])
    record=None;position=-1
    if _norm(record_id):
        position=_record_position(records,_norm(record_id))
        if position<0:return None,False,[_error(section["id"],"Record not found",_norm(record_id))]
        record=records[position]
    elif match:record=_match_record(profile,section,match)
    merge=bool(match) or bool(_norm(import_id))
    created=record is None
    if created:
        if len(records)>=int(section.get("max_records",2000)):return None,False,[_error(section["id"],f"This section holds at most {section.get('max_records',2000)} records")]
        now=_now()
        record={"id":new_id("r"),"fields":{},"extra":[],"source":_source(source),"import_id":_norm(import_id),"created_at":now,"updated_at":now}
    errors=[]
    work=_build_record(profile,section,record,fields,source,import_id,merge,errors,record["id"])
    if errors:return None,False,errors
    if created:records.append(work)
    else:
        if position<0 or records[position] is not record:position=_record_position(records,_id_of(record))
        if position<0 or records[position] is not record:position=records.index(record)
        records[position]=work
    return work,created,[]
def _clear_refs(profile,section_id,record_ids):
    gone=set(record_ids)
    if not gone:return
    for spec in _catalog.fields():
        if spec.get("ref")!=section_id:continue
        containers=[profile["fields"]] if not spec.get("repeatable") else [record.get("fields") or {} for record in profile["records"].get(spec["section"]) or [] if isinstance(record,dict)]
        key_of=spec["path"] if not spec.get("repeatable") else spec["id"]
        for container in containers:
            stored=container.get(key_of)
            if isinstance(stored,dict) and isinstance(stored.get("value"),str) and stored.get("value") in gone:container.pop(key_of,None)
            elif isinstance(stored,list):
                kept=[entry for entry in stored if not (isinstance(entry,dict) and isinstance(entry.get("value"),str) and entry.get("value") in gone)]
                if kept:container[key_of]=kept
                else:container.pop(key_of,None)
    if section_id=="hosts":
        for port in profile["ports"]:
            if isinstance(port,dict) and isinstance(port.get("host_id"),str) and port.get("host_id") in gone:port["host_id"]=""
def remove_record(row,section_id,record_id):
    profile=ensure_profile(row)
    records=profile["records"].get(_norm(section_id)) or []
    kept=[record for record in records if not (isinstance(record,dict) and record.get("id")==_norm(record_id))]
    if len(kept)==len(records):return False
    if kept:profile["records"][_norm(section_id)]=kept
    else:profile["records"].pop(_norm(section_id),None)
    _clear_refs(profile,_norm(section_id),[_norm(record_id)])
    return True
def _status_ids():
    try:
        from Cores.Services.profiles import element_config as _element_config
        return {item["id"] for item in _element_config.port_statuses()}
    except Exception:return set(BUILTIN_PORT_STATUSES)
def _clean_port_input(item,statuses,host_ids,manual):
    if not isinstance(item,dict):return None,"Each port needs a number and a protocol"
    try:port=int(item.get("port"))
    except (TypeError,ValueError):return None,"The port must be a number from 0 to 65535"
    if isinstance(item.get("port"),bool) or not 0<=port<=65535:return None,"The port must be a number from 0 to 65535"
    protocol=_norm(item.get("protocol") or item.get("proto") or "tcp").lower()
    if protocol not in PORT_PROTOCOLS:return None,"The protocol must be tcp, udp or sctp"
    clean={"port":port,"protocol":protocol}
    if "status" in item or not manual:
        status=_norm(item.get("status") or "open").lower()
        if status not in statuses:
            if manual:return None,f"Unknown port status {status}"
            status="unknown"
        clean["status"]=status
    if "host_id" in item:
        host_id=_norm(item.get("host_id"))
        if host_id and host_id not in host_ids:return None,"That host record does not exist"
        clean["host_id"]=host_id
    for name,limit in PORT_TEXT_FIELDS:
        if name in item and item.get(name) is not None:clean[name]=" ".join(_norm(item.get(name)).split())[:limit]
    return clean,""
def merge_ports(row,ports,source,import_id="",manual=False):
    profile=ensure_profile(row)
    statuses=_status_ids()
    host_ids=_record_ids(profile,"hosts")
    out={"added":[],"updated":[],"invalid":[]}
    entries=profile["ports"]
    by_key={(entry.get("host_id",""),entry.get("port"),entry.get("protocol")):entry for entry in entries if isinstance(entry,dict)}
    by_id=_by_id(entries)
    origin=_source(source)
    for index,item in enumerate(_raw_items(ports)):
        clean,error=_clean_port_input(item,statuses,host_ids,manual)
        if error:
            out["invalid"].append({"index":index,"error":error});continue
        now=_now()
        host_id=clean.get("host_id","")
        existing=by_id.get(_id_of(item))
        if existing is None:existing=by_key.get((host_id,clean["port"],clean["protocol"]))
        if existing is not None:
            new_key=(clean.get("host_id",existing.get("host_id","")),clean["port"],clean["protocol"])
            old_key=(existing.get("host_id",""),existing.get("port"),existing.get("protocol"))
            if new_key!=old_key:
                if new_key in by_key:
                    out["invalid"].append({"index":index,"error":"That port is already listed for this host"});continue
                by_key.pop(old_key,None);existing["port"],existing["protocol"],existing["host_id"]=new_key[1],new_key[2],new_key[0];by_key[new_key]=existing
            if clean.get("status") and clean["status"]!=existing.get("status"):
                existing["status"]=clean["status"];existing["status_changed_at"]=now
            manual_fields=set(existing.get("manual_fields") or [])
            for name,_limit in PORT_TEXT_FIELDS:
                if name not in clean:continue
                if manual:
                    existing[name]=clean[name]
                    if name!="host_address":manual_fields.add(name)
                elif clean[name] and name not in manual_fields and name!="note" and _port_text_wins(existing,name,clean[name],origin):existing[name]=clean[name]
            existing["manual_fields"]=sorted(manual_fields)
            for name in PORT_STALE_FIELDS:existing.pop(name,None)
            existing["seen_by"]=sorted(set(existing.get("seen_by") or [])|{origin})
            existing["last_seen_at"]=now
            out["updated"].append(existing["id"])
            continue
        if len(entries)>=PORTS_MAX:
            out["invalid"].append({"index":index,"error":f"A profile holds at most {PORTS_MAX} ports"});continue
        entry={"id":new_id("p"),"port":clean["port"],"protocol":clean["protocol"],"service":clean.get("service",""),"product":clean.get("product",""),"version":clean.get("version",""),"status":clean.get("status","open"),"host_id":host_id,"host_address":clean.get("host_address",""),"source":origin,"seen_by":[origin],"added_at":now,"last_seen_at":now,"status_changed_at":now,"import_id":_norm(import_id),"note":clean.get("note",""),"manual_fields":sorted(name for name,_limit in PORT_TEXT_FIELDS if manual and name in clean and name!="host_address")}
        entries.append(entry);by_key[(host_id,entry["port"],entry["protocol"])]=entry;by_id[entry["id"]]=entry
        out["added"].append(entry["id"])
    return out
def _port_text_known(value):return _norm(value).lower() not in PORT_UNKNOWN_TEXTS
def _port_text_wins(existing,name,value,origin):
    if name not in PORT_DETAIL_FIELDS or not _port_text_known(existing.get(name)):return True
    if not _port_text_known(value):return False
    if origin in PORT_FINGERPRINT_SOURCES or origin not in TOOL_SOURCES:return True
    return not any(source in PORT_FINGERPRINT_SOURCES for source in existing.get("seen_by") or [existing.get("source")])
def remove_ports(row,port_ids):
    profile=ensure_profile(row)
    wanted={_norm(item) for item in _raw_items(port_ids)}
    kept=[entry for entry in profile["ports"] if not (isinstance(entry,dict) and _id_of(entry) in wanted)]
    removed=len(profile["ports"])-len(kept)
    profile["ports"]=kept
    return removed
def set_default(row,element_name,candidate_ids,by="user"):
    profile=ensure_profile(row)
    lower=_norm(element_name).lower()
    if not lower:return None
    ids=[]
    for item in _raw_items(candidate_ids):
        text=_norm(item)
        if text and text not in ids:ids.append(text)
    if not ids:
        profile["defaults"].pop(lower,None);return None
    profile["defaults"][lower]={"ids":ids,"by":by if by in ("user","migration","legacy_api") else "user","at":_now()}
    return None
def _first_single_feed(definition):
    for feed in definition.get("feeds") or []:
        if "?" in feed or ":" in feed or feed=="ports":continue
        spec=_catalog.field(feed)
        if spec and not spec.get("repeatable"):return spec
    return None
def _candidate_for(row,definition,value,config):
    from Cores.Services.profiles import resolve as _resolve
    state=_resolve.candidates(row,[definition["name"]],config).get(definition["lower"]) or {}
    key=_values.dedupe_key(definition["value_type"],value)
    for candidate in state.get("candidates") or []:
        if candidate["origin"]!="choice" and _values.dedupe_key(definition["value_type"],candidate["value"])==key:return candidate
    return None
def _add_direct(row,definition,value,source,unchecked=False,import_id=""):
    profile=ensure_profile(row)
    key=_element_key(profile,definition["name"])
    current=_entries(profile["element_values"].get(key))
    dedupe=_values.dedupe_key(definition["value_type"],value)
    for entry in current:
        if _values.dedupe_key(definition["value_type"],entry.get("value"))==dedupe:
            _touch(entry,source);return entry
    entry=new_entry(value,source,import_id)
    if unchecked:entry["unchecked"]=True
    current.append(entry)
    profile["element_values"][key]=current
    return entry
def add_element_value(row,element_name,raw,source,config):
    from Cores.Services.profiles import element_config as _element_config
    definition=_element_config.element_from(config,element_name)
    if definition is None:raise ValueError("Name the element.")
    spec=_first_single_feed(definition)
    if spec is not None:
        value,error,_warning=_values.normalize(spec["type"],raw,spec)
        if not error:
            result=add_values(row,spec["path"],[value],source,config=config)
            entry=(result["added"] or [None])[0]
            candidate=_candidate_for(row,definition,value,config)
            if entry is None:entry=next((item for item in _entries(ensure_profile(row)["fields"].get(spec["path"])) if _values.dedupe_key(spec["type"],item.get("value"))==_values.dedupe_key(spec["type"],value)),{})
            return {"path":spec["path"],"entry_id":entry.get("id",""),"candidate_id":candidate["id"] if candidate else ""}
    value,error=_values.normalize_element(definition["value_type"],raw)
    if error:raise ValueError(f"{{{definition['name']}}}: {error}.")
    entry=_add_direct(row,definition,value,source)
    candidate=_candidate_for(row,definition,value,config)
    return {"path":"element:"+definition["name"],"entry_id":entry["id"],"candidate_id":candidate["id"] if candidate else ""}
def _projected_candidates(row,definition,config):
    from Cores.Services.profiles import resolve as _resolve
    state=_resolve.candidates(row,[definition["name"]],config).get(definition["lower"]) or {}
    own=_own(state.get("candidates") or [])
    pin=ensure_profile(row)["defaults"].get(definition["lower"])
    pin=pin if isinstance(pin,dict) else {}
    by_id={candidate["id"]:candidate for candidate in own}
    chosen=[by_id[item] for item in pin.get("ids") or [] if isinstance(item,str) and item in by_id] or own
    if not (state.get("multi") and state.get("multi_mode")=="join"):chosen=chosen[:1]
    legacy={candidate["id"] for candidate in chosen if pin.get("by")=="legacy_api" and candidate["id"] in (pin.get("ids") or [])}
    return chosen,legacy
def _drop_matching(container,key,value_type,dedupe,removable):
    kept=[entry for entry in _entries(container.get(key)) if not (_values.dedupe_key(value_type,entry.get("value"))==dedupe and removable(entry))]
    if len(kept)==len(_entries(container.get(key))):return
    if not kept:container.pop(key,None)
    elif isinstance(container.get(key),dict):container[key]=kept[0]
    else:container[key]=kept
def _legacy_clear(row,definition,config):
    profile=ensure_profile(row)
    chosen,legacy=_projected_candidates(row,definition,config)
    value_type=definition["value_type"]
    for candidate in chosen:
        dedupe=_values.dedupe_key(value_type,candidate["value"])
        forced=candidate["id"] in legacy
        removable=lambda entry,forced=forced:forced or _norm(entry.get("source")) in LEGACY_CLEAR_SOURCES
        for place in [candidate]+list(candidate.get("also_in") or []):
            if place["origin"]=="direct":_drop_matching(profile["element_values"],_element_key(profile,definition["name"]),value_type,dedupe,lambda entry:True)
            elif place["origin"]=="field":_drop_matching(profile["fields"],place["path"],value_type,dedupe,removable)
    return None
def legacy_set_value(row,element_name,value,source,config):
    from Cores.Services.profiles import element_config as _element_config
    profile=ensure_profile(row)
    definition=_element_config.element_from(config,element_name)
    if definition is None:return None
    text=_norm(value)
    if not text:
        _legacy_clear(row,definition,config)
        profile["defaults"].pop(definition["lower"],None);return None
    candidate=_candidate_for(row,definition,text,config)
    if candidate is None:
        spec=_first_single_feed(definition)
        placed=False
        if spec is not None and len(_values.split_bulk(spec["type"],text))==1:
            normalized,error,_warning=_values.normalize(spec["type"],text,spec)
            if not error and str(normalized)==text:
                add_values(row,spec["path"],[normalized],source,config=config);placed=True
        if not placed:
            normalized,error=_values.normalize_element(definition["value_type"],text)
            _add_direct(row,definition,text,source,bool(error) or normalized!=text)
        candidate=_candidate_for(row,definition,text,config)
    if candidate is not None:set_default(row,definition["name"],[candidate["id"]],"legacy_api")
    return None
def add_import(row,source,fmt,label,by):
    profile=ensure_profile(row)
    import_id=new_id("i")
    profile["imports"].append({"id":import_id,"source":_source(source),"format":_norm(fmt)[:40],"label":_norm(label)[:200],"imported_at":_now(),"by":by if by in IMPORT_BY else "operator","counts":{key:0 for key in IMPORT_COUNT_KEYS}})
    if len(profile["imports"])>IMPORTS_MAX:profile["imports"]=profile["imports"][-IMPORTS_MAX:]
    return import_id
def set_import_counts(row,import_id,counts):
    for item in ensure_profile(row)["imports"]:
        if isinstance(item,dict) and item.get("id")==import_id:
            item["counts"]={key:int((counts or {}).get(key,0) or 0) for key in IMPORT_COUNT_KEYS}
            item["counts"].update({key:int(counts[key] or 0) for key in IMPORT_OPTIONAL_COUNT_KEYS if key in (counts or {})})
            return True
    return False
def _apply_fields(work,document_fields,source,errors,config,imports=()):
    if not isinstance(document_fields,dict):
        errors.append(_error("fields","Fields must be an object"));return
    new_fields={}
    for path,raw in document_fields.items():
        spec=_catalog.field(path)
        if not spec or spec.get("repeatable"):
            errors.append(_error(_norm(path),"Unknown field"));continue
        holder={spec["path"]:work["fields"].get(spec["path"])} if spec["path"] in work["fields"] else {}
        _assign(holder,spec["path"],spec,raw,source,"",False,errors,spec["path"],"",work,config,imports)
        if spec["path"] in holder:new_fields[spec["path"]]=holder[spec["path"]]
    work["fields"]=new_fields
def _apply_records(work,document_records,source,errors,config,imports=()):
    if not isinstance(document_records,dict):
        errors.append(_error("records","Records must be an object"));return
    removed={}
    planned={}
    known_ids={section_id:_record_ids(work,section_id) for section_id in work["records"]}
    for section_id,items in document_records.items():
        section=_catalog.section(section_id)
        if not section or not section.get("repeatable"):
            errors.append(_error(_norm(section_id),"Unknown record section"));continue
        if not isinstance(items,list):
            errors.append(_error(section["id"],"Records must be a list"));continue
        existing=_by_id(work["records"].get(section["id"]) or [])
        taken=set()
        ids=[]
        for item in items:
            record_id=_norm(item.get("id")) if isinstance(item,dict) else ""
            if record_id in taken or not (record_id in existing or (_valid_id("r",record_id) and not any(record_id in ids for other,ids in known_ids.items() if other!=section["id"]))):record_id=new_id("r")
            taken.add(record_id);ids.append(record_id)
        planned[section["id"]]=(section,items,ids,existing)
        if len(items)>int(section.get("max_records",2000)):errors.append(_error(section["id"],f"This section holds at most {section.get('max_records',2000)} records"))
    for section_id,(section,items,ids,existing) in planned.items():
        work["records"][section_id]=[existing.get(record_id) or {"id":record_id} for record_id in ids]
    for section_id,(section,items,ids,existing) in planned.items():
        built=[]
        for item,record_id in zip(items,ids):
            if not isinstance(item,dict):
                errors.append(_error(section_id,"Each record must be an object",record_id));continue
            base=existing.get(record_id)
            if base is None:
                now=_now()
                base={"id":record_id,"fields":{},"extra":[],"source":_source(source),"import_id":_item_import(item,"",imports),"created_at":now,"updated_at":now}
            fields=dict(item.get("fields") or {}) if isinstance(item.get("fields"),dict) else {}
            fields_given=set(fields)
            for spec in section.get("fields") or []:
                if spec["id"] not in fields_given:fields[spec["id"]]=None
            fields["extra"]=item.get("extra") if isinstance(item.get("extra"),list) else []
            built.append(_build_record(work,section,base,fields,source,"",False,errors,record_id,config,imports))
        work["records"][section_id]=built
        if not built:work["records"].pop(section_id,None)
        removed[section_id]=[record_id for record_id in existing if record_id not in ids]
    for section_id,record_ids in removed.items():_clear_refs(work,section_id,record_ids)
def _apply_ports(work,document_ports,source,errors,imports=()):
    if not isinstance(document_ports,list):
        errors.append(_error("ports","Ports must be a list"));return
    statuses=_status_ids()
    host_ids=_record_ids(work,"hosts")
    existing=_by_id(work["ports"])
    built=[];keys=set()
    for index,item in enumerate(document_ports):
        clean,error=_clean_port_input(item,statuses,host_ids,True)
        if error:
            errors.append(_error("ports",error,"",index));continue
        base=existing.get(_id_of(item))
        now=_now()
        if base is None:
            entry={"id":new_id("p"),"port":clean["port"],"protocol":clean["protocol"],"service":"","product":"","version":"","status":"open","host_id":"","host_address":"","source":_source(source),"seen_by":[_source(source)],"added_at":now,"last_seen_at":now,"status_changed_at":now,"import_id":_item_import(item,"",imports),"note":"","manual_fields":[]}
        else:entry=copy.deepcopy(base)
        entry["port"],entry["protocol"]=clean["port"],clean["protocol"]
        if "host_id" in clean:entry["host_id"]=clean["host_id"]
        if entry.get("host_id") and entry["host_id"] not in host_ids:entry["host_id"]=""
        if clean.get("status") and clean["status"]!=entry.get("status"):entry["status"]=clean["status"];entry["status_changed_at"]=now
        manual_fields=set(entry.get("manual_fields") or [])
        for name,_limit in PORT_TEXT_FIELDS:
            if name in clean and clean[name]!=entry.get(name,""):
                entry[name]=clean[name]
                if base is not None and name not in ("host_address","note"):manual_fields.add(name)
        entry["manual_fields"]=sorted(manual_fields)
        _apply_stale(entry,item)
        key=(entry.get("host_id",""),entry["port"],entry["protocol"])
        if key in keys:
            errors.append(_error("ports","That port is listed twice for the same host","",index));continue
        keys.add(key);built.append(entry)
    if len(built)>PORTS_MAX:errors.append(_error("ports",f"A profile holds at most {PORTS_MAX} ports"))
    work["ports"]=built
def _apply_stale(entry,item):
    if "stale" in item and not item.get("stale"):
        for name in PORT_STALE_FIELDS:entry.pop(name,None)
        return
    if not (item.get("stale") or entry.get("stale")):return
    since=_norm(entry.get("stale_since")) if entry.get("stale") else ""
    entry["stale"]=True
    entry["stale_since"]=since or _norm(item.get("stale_since"))[:STALE_SINCE_MAX] or _now()
def _apply_element_values(work,document_values,source,errors,config,imports=()):
    if not isinstance(document_values,dict):
        errors.append(_error("element_values","Element values must be an object"));return
    new_values={}
    for name,items in document_values.items():
        text=_norm(name)
        if not text:continue
        holder={}
        stored_key=_element_key(work,text)
        if stored_key in work["element_values"]:holder[stored_key]=work["element_values"][stored_key]
        _assign(holder,stored_key,{"type":"element","name":text},items,source,"",False,errors,"element:"+text,"",work,config,imports)
        if holder.get(stored_key):new_values[stored_key]=holder[stored_key]
    work["element_values"]=new_values
def _apply_defaults(work,document_defaults,errors):
    if not isinstance(document_defaults,dict):
        errors.append(_error("defaults","Defaults must be an object"));return
    new_defaults={}
    for name,pin in document_defaults.items():
        lower=_norm(name).lower()
        ids=pin.get("ids") if isinstance(pin,dict) else pin
        ids=[_norm(item) for item in _raw_items(ids) if _norm(item)]
        if not lower or not ids:continue
        old=work["defaults"].get(lower)
        if isinstance(old,dict) and old.get("ids")==ids:new_defaults[lower]=old
        else:new_defaults[lower]={"ids":list(dict.fromkeys(ids)),"by":"user","at":_now()}
    work["defaults"]=new_defaults
def apply_document(row,document,source="manual",config=None):
    if not isinstance(document,dict):return [_error("document","The profile document must be an object")]
    work=copy.deepcopy(ensure_profile(row))
    errors=[]
    added=_add_bulk_imports(work,document.get("imports"))
    imports=frozenset(item["id"] for item in work["imports"] if isinstance(item,dict) and item.get("format")=="bulk")
    if "records" in document:_apply_records(work,document["records"],source,errors,config,imports)
    if "fields" in document:_apply_fields(work,document["fields"],source,errors,config,imports)
    if "ports" in document:_apply_ports(work,document["ports"],source,errors,imports)
    if "element_values" in document:_apply_element_values(work,document["element_values"],source,errors,config,imports)
    if "defaults" in document:_apply_defaults(work,document["defaults"],errors)
    if "extra" in document:work["extra"]=_clean_extra(document["extra"],errors,"extra")
    errors.extend(_cross_field_errors(work))
    if errors:return errors
    _settle_bulk_imports(work,added)
    row["profile"]=work
    return []
def _add_bulk_imports(work,raw):
    from Cores.Services.profiles import import_log as _import_log
    known={_id_of(item) for item in work["imports"]}
    added=[]
    for item in raw if isinstance(raw,list) else []:
        entry=_import_log.bulk_entry(item)
        if entry is None or entry["id"] in known:continue
        known.add(entry["id"]);work["imports"].append(entry);added.append(entry["id"])
    return added
def _settle_bulk_imports(work,added):
    if not added:return
    from Cores.Services.profiles import import_log as _import_log
    empty=set()
    for import_id in added:
        found=_import_log.collect({"profile":work},import_id)
        if not found:
            empty.add(import_id);continue
        counts={"values":0,"records":0,"ports":0,"skipped":0}
        for item in found:counts[{"value":"values","record":"records","port":"ports"}.get(item["kind"],"skipped")]+=1
        set_import_counts({"profile":work},import_id,counts)
    work["imports"]=[item for item in work["imports"] if _id_of(item) not in empty][-IMPORTS_MAX:]
def _cross_field_errors(profile):
    out=[]
    for spec in _catalog.fields():
        before=spec.get("not_before")
        if not before or spec.get("repeatable"):continue
        later=profile["fields"].get(spec["path"]);earlier=profile["fields"].get(spec["section"]+"."+before)
        if isinstance(later,dict) and isinstance(earlier,dict) and str(later.get("value"))<str(earlier.get("value")):out.append(_error(spec["path"],"This date is before the start date"))
    return out
def _own(candidates):return [candidate for candidate in candidates if candidate["origin"] not in ("choice","loot")]
def _projection_names(row,config):
    profile=ensure_profile(row)
    names={}
    for lower,definition in (config.get("elements") or {}).items():
        if definition.get("feeds"):names[lower]=definition["name"]
    for key in profile["element_values"]:names.setdefault(key.lower(),key)
    for lower in profile["defaults"]:
        if lower not in names:names[lower]=next((key for key in profile["element_values"] if key.lower()==lower),lower)
    return names
def _prune_pins(profile,states):
    for lower in list(profile["defaults"]):
        pin=profile["defaults"][lower]
        state=states.get(lower)
        if not isinstance(pin,dict) or state is None:
            profile["defaults"].pop(lower,None);continue
        own=_own(state["candidates"])
        own_ids={candidate["id"] for candidate in own}
        ids=[item for item in pin.get("ids") or [] if item in own_ids]
        if not state.get("multi"):ids=ids[:1]
        if ids and pin.get("by") in ("migration","legacy_api"):
            pinned_at=_norm(pin.get("at"))
            fresh=any(candidate["id"] not in ids and candidate.get("source")!="migrated" and _norm(candidate.get("added_at"))>pinned_at for candidate in own)
            if fresh:ids=[]
        if ids:pin["ids"]=ids
        else:profile["defaults"].pop(lower,None)
def _projected_values(profile,names,states,secret):
    projected={}
    for lower,name in names.items():
        state=states.get(lower)
        if not state or bool(state.get("secret"))!=secret:continue
        own=_own(state["candidates"])
        if not own:continue
        pin=profile["defaults"].get(lower) or {}
        by_id={candidate["id"]:candidate for candidate in own}
        pinned=[by_id[item] for item in pin.get("ids") or [] if item in by_id]
        chosen=pinned or own
        if state.get("multi") and state.get("multi_mode")=="join":value=state.get("separator"," ").join(str(candidate["value"]) for candidate in chosen)
        else:value=str(chosen[0]["value"])
        if value.strip():projected[state["name"] if state.get("builtin_id") else name]=value
    return projected
def secret_projection(row,config=None):
    from Cores.Services.profiles import resolve as _resolve
    if config is None:
        from Cores.Services.profiles import element_config as _element_config
        config=_element_config.load()
    profile=ensure_profile(row)
    names=_projection_names(row,config)
    return _projected_values(profile,names,_resolve.candidates(row,list(names.values()),config),True)
def project(row,config):
    from Cores.Services.profiles import resolve as _resolve
    if config is None:
        from Cores.Services.profiles import element_config as _element_config
        config=_element_config.load()
    profile=ensure_profile(row)
    names=_projection_names(row,config)
    states=_resolve.candidates(row,list(names.values()),config)
    _prune_pins(profile,states)
    row["values"]=_projected_values(profile,names,states,False)
    services=[]
    for entry in profile["ports"]:
        if not isinstance(entry,dict) or entry.get("status")!="open":continue
        services.append({"port":entry.get("port"),"proto":entry.get("protocol","tcp"),"service":_norm(entry.get("service"))[:120],"version":" ".join((_norm(entry.get("product"))+" "+_norm(entry.get("version"))).split())[:300]})
        if len(services)>=SERVICES_MAX:break
    if services:row["services"]=services
    else:row.pop("services",None)
    return None
def _size_of(value):return len(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode("utf-8"))
def check_size(row):
    profile=ensure_profile(row)
    total=_size_of(profile)
    if total<=PROFILE_BYTES_MAX:return ""
    parts={"fields":_size_of(profile["fields"]),"ports":_size_of(profile["ports"]),"element_values":_size_of(profile["element_values"])}
    for section_id,records in profile["records"].items():parts["records."+section_id]=_size_of(records)
    biggest=max(parts,key=parts.get)
    return f"This profile would pass 8 MB. The biggest part is {biggest} ({parts[biggest]//1024} KB)."
def validate_row(row):
    errors=[]
    if not isinstance(row,dict):return ["The row is not an object"]
    if not _norm(row.get("id")):errors.append("The row has no id")
    if not _norm(row.get("name")):errors.append("The row has no name")
    if row.get("schema")!=SCHEMA_VERSION:errors.append("The row is not schema 2")
    if row.get("kind") not in _catalog.kind_ids():errors.append("Unknown kind")
    if not isinstance(row.get("revision"),int) or row.get("revision")<1:errors.append("The revision must be a whole number from 1")
    profile=row.get("profile")
    if not isinstance(profile,dict):return errors+["The row has no profile"]
    for key,default in empty_profile().items():
        if not isinstance(profile.get(key),type(default)):errors.append(f"profile.{key} has the wrong shape")
    for path,stored in (profile.get("fields") or {}).items():
        spec=_catalog.field(path)
        if not spec or spec.get("repeatable"):errors.append(f"Unknown field {path}")
        elif _values.is_list_type(spec["type"]) and len(_entries(stored))>_values.list_max(spec["type"],spec):errors.append(f"{path} holds too many values")
    for section_id,records in (profile.get("records") or {}).items():
        section=_catalog.section(section_id)
        if not section or not section.get("repeatable"):errors.append(f"Unknown record section {section_id}")
        elif len(records or [])>int(section.get("max_records",2000)):errors.append(f"{section_id} holds too many records")
    if len(profile.get("ports") or [])>PORTS_MAX:errors.append("Too many ports")
    if len(profile.get("extra") or [])>EXTRA_MAX:errors.append("Too many additional fields")
    size=check_size(dict(row))
    if size:errors.append(size)
    return errors
def _count_values(profile):
    total=0
    for stored in profile["fields"].values():total+=len(_entries(stored))
    for records in profile["records"].values():
        for record in records or []:
            for stored in ((record or {}).get("fields") or {}).values():total+=len(_entries(stored))
    for stored in profile["element_values"].values():total+=len(_entries(stored))
    return total
def summary(row,config):
    profile=ensure_profile(row)
    if config is None:
        from Cores.Services.profiles import element_config as _element_config
        config=_element_config.load()
    from Cores.Services.profiles import resolve as _resolve
    names=config.get("builtin_names") or {}
    headline={}
    states=_resolve.candidates(row,[config["elements"][names[key]]["name"] for key in ("ipv4","domain","url") if key in names],config)
    for key in ("ipv4","domain","url"):
        state=states.get(names.get(key,""))
        own=_own(state["candidates"]) if state else []
        pin=profile["defaults"].get(names.get(key,"")) or {}
        pinned=[candidate for candidate in own if candidate["id"] in (pin.get("ids") or [])]
        headline[key]=str((pinned or own)[0]["value"]) if (pinned or own) else ""
    records=profile["records"]
    domains=len(records.get("domains") or [])+len(_entries(profile["fields"].get("online.domains")))
    counts={"hosts":len(records.get("hosts") or []),"ports_open":sum(1 for entry in profile["ports"] if isinstance(entry,dict) and entry.get("status")=="open" and not entry.get("stale")),"employees":len(records.get("employees") or []),"domains":domains,"applications":len(records.get("applications") or []),"findings":len(records.get("findings") or []),"values":_count_values(profile)}
    return {"id":row.get("id",""),"name":row.get("name",""),"kind":row.get("kind") or _catalog.default_kind(),"status":row.get("status","not_used"),"engagement_status":row.get("engagement_status","not_started"),"archived":bool(row.get("archived_at")),"created":row.get("created",""),"updated":row.get("updated",""),"revision":int(row.get("revision") or 1),"headline":headline,"counts":counts}
def mask_secret_values(row,config):
    profile=ensure_profile(row)
    for key,stored in profile["element_values"].items():
        definition=_element_definition(key,config)
        if definition and definition.get("secret"):
            profile["element_values"][key]=[dict(entry,value=MASK,masked=True) for entry in _entries(stored)]
    return row
