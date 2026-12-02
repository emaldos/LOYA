import copy
from datetime import datetime,timezone
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import values as _values
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").replace("\x00","").strip()
def _lower(value):return _norm(value).lower()
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _strip_masked(profile):
    for key in list(profile["element_values"]):
        kept=[entry for entry in _entries(profile["element_values"][key]) if not entry.get("masked")]
        if kept:profile["element_values"][key]=kept
        else:profile["element_values"].pop(key,None)
def _fix_record_ids(profile):
    seen=set()
    for section_id,records in list(profile["records"].items()):
        if not isinstance(records,list):
            profile["records"].pop(section_id,None);continue
        clean=[]
        for record in records:
            if not isinstance(record,dict):continue
            record_id=_norm(record.get("id"))
            if not _model._valid_id("r",record_id) or record_id in seen:record["id"]=_model.new_id("r")
            seen.add(record["id"]);clean.append(record)
        profile["records"][section_id]=clean
def _drop_list_index(container,key,index):
    stored=container.get(key)
    if isinstance(stored,list) and 0<=index<len(stored):
        stored.pop(index)
        if not stored:container.pop(key,None)
    else:container.pop(key,None)
def _find_record(document,section_id,record_id):
    for record in document["records"].get(section_id) or []:
        if isinstance(record,dict) and record.get("id")==record_id:return record
    return None
def _drop_errors(document,errors):
    removals=[]
    for error in errors:
        path=_norm(error.get("path"));record_id=_norm(error.get("record_id"))
        try:index=int(error.get("index",-1))
        except (TypeError,ValueError):index=-1
        removals.append((path,record_id,index))
    removals.sort(key=lambda item:-item[2])
    for path,record_id,index in removals:
        if path=="ports":
            if 0<=index<len(document["ports"]):document["ports"].pop(index)
            elif index<0:document["ports"]=[]
            continue
        if path.lower().startswith("element:"):
            name=path.split(":",1)[1]
            key=next((item for item in document["element_values"] if _lower(item)==_lower(name)),name)
            _drop_list_index(document["element_values"],key,index);continue
        if path in ("extra","fields","records","element_values","defaults"):
            document[path]=[] if path=="extra" else {};continue
        section_id,_dot,field_id=path.partition(".")
        if record_id:
            record=_find_record(document,section_id,record_id)
            if record is None:continue
            section=_catalog.section(section_id) or {}
            if not field_id or field_id==section.get("title_field"):
                document["records"][section_id]=[item for item in document["records"][section_id] if item is not record];continue
            if field_id=="extra":record["extra"]=[];continue
            _drop_list_index(record.setdefault("fields",{}),field_id,index);continue
        if field_id and path in document["fields"]:
            _drop_list_index(document["fields"],path,index);continue
        if path in document["records"]:
            document["records"].pop(path,None);continue
        document["fields"].pop(path,None)
def validated_profile(name,kind,profile,config,warnings):
    raw=profile if isinstance(profile,dict) else {}
    row={"id":"import","name":_norm(name) or "import","schema":_model.SCHEMA_VERSION,"kind":_catalog.normalize_kind(kind),"revision":1,"profile":copy.deepcopy(raw)}
    work=_model.ensure_profile(row)
    _strip_masked(work)
    _fix_record_ids(work)
    document={key:copy.deepcopy(work[key]) for key in ("fields","records","ports","element_values","defaults","extra")}
    for _attempt in range(5):
        errors=_model.apply_document(row,document,"import",config)
        if not errors:break
        warnings.append(f"{_norm(name)}: {len(errors)} value(s) were not valid and were left out ({_norm(errors[0].get('message'))}).")
        _drop_errors(document,errors)
    else:return None
    clean=row["profile"]
    clean["imports"]=[dict(item) for item in raw.get("imports") or [] if isinstance(item,dict) and _model._valid_id("i",item.get("id"))][-_model.IMPORTS_MAX:]
    if _model.check_size(row):
        warnings.append(f"{_norm(name)}: the profile is larger than 8 MB and was left out.");return None
    return clean
def _touch_import(entry):
    entry["seen_by"]=sorted(set(entry.get("seen_by") or [])|{"import"})
    entry["last_seen_at"]=_now()
def _merge_entries(current,incoming,field_type,taken_ids):
    keys={_values.dedupe_key(field_type,entry.get("value")):entry for entry in current}
    for entry in incoming:
        key=_values.dedupe_key(field_type,entry.get("value"))
        if key in keys:
            _touch_import(keys[key]);continue
        copied=copy.deepcopy(entry)
        if copied.get("id") in taken_ids or not _model._valid_id("v",copied.get("id")):copied["id"]=_model.new_id("v")
        _touch_import(copied)
        taken_ids.add(copied["id"]);current.append(copied);keys[key]=copied
    return current
def _merge_container(container,incoming,type_of,taken_ids):
    for key,stored in incoming.items():
        field_type=type_of(key)
        if not field_type:continue
        if _values.is_list_type(field_type):
            merged=_merge_entries(_entries(container.get(key)),_entries(stored),field_type,taken_ids)
            if merged:container[key]=merged
        elif not isinstance(container.get(key),dict) and isinstance(stored,dict):container[key]=copy.deepcopy(stored)
        elif isinstance(container.get(key),dict) and isinstance(stored,dict) and container[key].get("value")==stored.get("value"):_touch_import(container[key])
def _value_ids(profile):
    out=set()
    for stored in profile["fields"].values():out|={entry.get("id") for entry in _entries(stored)}
    for records in profile["records"].values():
        for record in records or []:
            for stored in ((record or {}).get("fields") or {}).values():out|={entry.get("id") for entry in _entries(stored)}
    for stored in profile["element_values"].values():out|={entry.get("id") for entry in _entries(stored)}
    return out
def _remap_refs(profile,id_map):
    for spec in _catalog.fields():
        if spec.get("type") not in ("record_ref","record_ref_list"):continue
        containers=[profile["fields"]] if not spec.get("repeatable") else [record.get("fields") or {} for record in profile["records"].get(spec["section"]) or [] if isinstance(record,dict)]
        key=spec["path"] if not spec.get("repeatable") else spec["id"]
        for container in containers:
            for entry in _entries(container.get(key)):
                if entry.get("value") in id_map:entry["value"]=id_map[entry["value"]]
    for port in profile["ports"]:
        if isinstance(port,dict) and port.get("host_id") in id_map:port["host_id"]=id_map[port["host_id"]]
def _record_match(section,record):
    fields=record.get("fields") or {}
    return {field_id:[entry.get("value") for entry in _entries(fields.get(field_id))] for field_id in section.get("match_fields") or [] if _entries(fields.get(field_id))}
def _pin_names(profile):return [lower for lower,pin in (profile.get("defaults") or {}).items() if isinstance(pin,dict) and pin.get("ids")]
def pin_keys(profile,config,names=None):
    from Cores.Services.profiles import resolve as _resolve
    names=_pin_names(profile) if names is None else names
    if not names:return {}
    states=_resolve.candidates({"profile":profile},names,config)
    return {lower:{candidate["id"]:_values.dedupe_key(state["value_type"],candidate["value"]) for candidate in state["candidates"] if candidate["origin"]!="choice"} for lower,state in states.items()}
def remap_pins(target_row,pins,incoming_keys,config):
    target=_model.ensure_profile(target_row)
    if not pins:return
    from Cores.Services.profiles import resolve as _resolve
    states=_resolve.candidates(target_row,list(pins),config)
    for lower,pin in pins.items():
        state=states.get(lower)
        if state is None:continue
        by_key={}
        for candidate in state["candidates"]:
            if candidate["origin"]!="choice":by_key.setdefault(_values.dedupe_key(state["value_type"],candidate["value"]),candidate["id"])
        keys=incoming_keys.get(lower) or {}
        ids=[by_key.get(keys.get(item)) for item in pin.get("ids") or []]
        ids=[item for item in dict.fromkeys(ids) if item]
        if ids:target["defaults"][lower]=dict(copy.deepcopy(pin),ids=ids)
def merge_profile(target_row,incoming_profile,config):
    target=_model.ensure_profile(target_row)
    incoming=copy.deepcopy(incoming_profile)
    incoming_keys=pin_keys(_model.ensure_profile({"profile":copy.deepcopy(incoming_profile)}),config)
    taken=_value_ids(target)
    id_map={};matched={}
    target_record_ids={record.get("id") for records in target["records"].values() for record in records or [] if isinstance(record,dict)}
    for section_id,records in incoming["records"].items():
        section=_catalog.section(section_id)
        if not section:continue
        for record in records:
            match=_record_match(section,record)
            found=_model._match_record(target,section,match) if match else None
            if found is not None:
                id_map[record["id"]]=found["id"];matched[record["id"]]=found
            elif record["id"] in target_record_ids:
                new_id=_model.new_id("r");id_map[record["id"]]=new_id;record["id"]=new_id
    _remap_refs(incoming,id_map)
    _merge_container(target["fields"],incoming["fields"],lambda path:(_catalog.field(path) or {}).get("type") if not (_catalog.field(path) or {}).get("repeatable") else "",taken)
    for section_id,records in incoming["records"].items():
        section=_catalog.section(section_id)
        if not section:continue
        current=target["records"].setdefault(section_id,[])
        for record in records:
            found=matched.get(record["id"])
            if found is not None:
                _merge_container(found.setdefault("fields",{}),record.get("fields") or {},lambda field_id,section_id=section_id:(_catalog.field(section_id+"."+field_id) or {}).get("type"),taken)
                labels={_lower(item.get("label")) for item in found.get("extra") or []}
                found["extra"]=list(found.get("extra") or [])+[copy.deepcopy(item) for item in record.get("extra") or [] if _lower(item.get("label")) not in labels]
                found["updated_at"]=_now()
            elif len(current)<int(section.get("max_records",2000)):current.append(record)
        if not current:target["records"].pop(section_id,None)
    keys={(entry.get("host_id",""),entry.get("port"),entry.get("protocol")):entry for entry in target["ports"] if isinstance(entry,dict)}
    port_ids={entry.get("id") for entry in target["ports"] if isinstance(entry,dict)}
    for entry in incoming["ports"]:
        key=(entry.get("host_id",""),entry.get("port"),entry.get("protocol"))
        found=keys.get(key)
        if found is not None:
            _touch_import(found)
            for name in ("service","product","version"):
                if not _norm(found.get(name)) and _norm(entry.get(name)):found[name]=entry[name]
            continue
        if len(target["ports"])>=_model.PORTS_MAX:break
        copied=copy.deepcopy(entry)
        if copied.get("id") in port_ids:copied["id"]=_model.new_id("p")
        _touch_import(copied)
        port_ids.add(copied["id"]);keys[key]=copied;target["ports"].append(copied)
    for name,stored in incoming["element_values"].items():
        key=next((item for item in target["element_values"] if _lower(item)==_lower(name)),name)
        definition=_element_config.element_from(config,name)
        merged=_merge_entries(_entries(target["element_values"].get(key)),_entries(stored),definition["value_type"] if definition else "text",taken)
        if merged:target["element_values"][key]=merged
    remap_pins(target_row,{lower:pin for lower,pin in incoming["defaults"].items() if lower not in target["defaults"] and isinstance(pin,dict)},incoming_keys,config)
    labels={_lower(item.get("label")) for item in target["extra"]}
    extra_ids={item.get("id") for item in target["extra"]}
    for item in incoming["extra"]:
        if _lower(item.get("label")) in labels or len(target["extra"])>=_model.EXTRA_MAX:continue
        copied=dict(item)
        if copied.get("id") in extra_ids:copied["id"]=_model.new_id("x")
        target["extra"].append(copied);labels.add(_lower(item.get("label")))
    known={item.get("id") for item in target["imports"]}
    target["imports"]=(target["imports"]+[item for item in incoming.get("imports") or [] if item.get("id") not in known])[-_model.IMPORTS_MAX:]
    return target_row
def keep_secret_values(profile,old_profile,config):
    incoming={_lower(key) for key in profile["element_values"]}
    taken=_value_ids(profile)
    kept=[]
    for key,stored in (old_profile.get("element_values") or {}).items():
        lower=_lower(key)
        if lower in incoming or not (_element_config.element_from(config,key) or {}).get("secret"):continue
        entries=copy.deepcopy(_entries(stored))
        if not entries:continue
        id_map={}
        for entry in entries:
            if entry.get("id") in taken:
                new_id=_model.new_id("v");id_map[entry.get("id")]=new_id;entry["id"]=new_id
            taken.add(entry.get("id"))
        profile["element_values"][key]=entries if isinstance(stored,list) else entries[0]
        pin=(old_profile.get("defaults") or {}).get(lower)
        current=profile["defaults"].get(lower)
        ids={entry.get("id") for entry in entries}
        if isinstance(pin,dict) and not (isinstance(current,dict) and ids&set(current.get("ids") or [])):profile["defaults"][lower]=dict(copy.deepcopy(pin),ids=[id_map.get(item,item) for item in pin.get("ids") or []])
        kept.append(key)
    return kept
