from datetime import datetime,timezone
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _model
ROWS_MAX=500
STALE_IDS_MAX=2000
BULK_FORMAT="bulk"
NO_UNDO_FORMATS=("loya-profiles",)
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").strip()
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def find(row,import_id):
    wanted=_norm(import_id)
    return next((item for item in _model.ensure_profile(row)["imports"] if isinstance(item,dict) and item.get("id")==wanted),None)
def _field_label(path):
    spec=_catalog.field(path)
    if not spec:return path
    section=_catalog.section(spec["section"]) or {}
    return section.get("label",spec["section"])+", "+spec.get("label",spec["id"])
def _section_label(section_id):return (_catalog.section(section_id) or {}).get("label",section_id)
def _record_title(section_id,record):
    section=_catalog.section(section_id) or {}
    entries=_entries((record.get("fields") or {}).get(section.get("title_field")))
    return _norm(entries[0].get("value")) if entries else "Untitled"
def _secret_names(config):
    if not isinstance(config,dict):return set()
    return {lower for lower,definition in (config.get("elements") or {}).items() if isinstance(definition,dict) and definition.get("secret")}
def _port_text(entry):
    text=f"{entry.get('port')}/{_norm(entry.get('protocol')) or 'tcp'}"
    if _norm(entry.get("service")):text+=" "+_norm(entry.get("service"))
    if _norm(entry.get("host_address")):text+=" on "+_norm(entry.get("host_address"))
    return text
def collect(row,import_id,config=None):
    profile=_model.ensure_profile(row)
    wanted=_norm(import_id)
    secret=_secret_names(config)
    items=[]
    if not wanted:return items
    for path,stored in profile["fields"].items():
        for entry in _entries(stored):
            if entry.get("import_id")==wanted:items.append({"kind":"value","label":_field_label(path),"value":_norm(entry.get("value")),"path":path,"record_id":"","id":entry.get("id","")})
    for section_id,records in profile["records"].items():
        for record in records or []:
            if not isinstance(record,dict):continue
            if record.get("import_id")==wanted:
                items.append({"kind":"record","label":_section_label(section_id),"value":_record_title(section_id,record),"path":section_id,"record_id":record.get("id",""),"id":record.get("id","")});continue
            for field_id,stored in (record.get("fields") or {}).items():
                for entry in _entries(stored):
                    if entry.get("import_id")==wanted:items.append({"kind":"value","label":_section_label(section_id)+": "+_record_title(section_id,record)+", "+_field_label(section_id+"."+field_id).split(", ",1)[-1],"value":_norm(entry.get("value")),"path":section_id+"."+field_id,"record_id":record.get("id",""),"id":entry.get("id","")})
    for name,stored in profile["element_values"].items():
        for entry in _entries(stored):
            if entry.get("import_id")==wanted:items.append({"kind":"value","label":"{"+name+"}","value":_model.MASK if name.lower() in secret else _norm(entry.get("value")),"path":"element:"+name,"record_id":"","id":entry.get("id","")})
    for entry in profile["ports"]:
        if isinstance(entry,dict) and entry.get("import_id")==wanted:items.append({"kind":"port","label":"Ports","value":_port_text(entry),"path":"ports","record_id":"","id":entry.get("id","")})
    meta=find(row,wanted) or {}
    stale_ids=set(meta.get("stale_ids") or [])
    if stale_ids:
        for entry in profile["ports"]:
            if isinstance(entry,dict) and entry.get("id") in stale_ids and entry.get("stale") and entry.get("import_id")!=wanted:items.append({"kind":"stale","label":"Ports marked stale","value":_port_text(entry),"path":"ports","record_id":"","id":entry.get("id","")})
    return items
def _counts(items):
    out={"values":0,"records":0,"ports":0,"stale":0}
    for item in items:
        key={"value":"values","record":"records","port":"ports","stale":"stale"}[item["kind"]]
        out[key]+=1
    return out
def _public_meta(meta):
    counts=meta.get("counts") if isinstance(meta.get("counts"),dict) else {}
    return {"id":meta.get("id",""),"source":meta.get("source",""),"format":meta.get("format",""),"label":meta.get("label",""),"imported_at":meta.get("imported_at",""),"by":meta.get("by",""),"counts":{key:int(value or 0) for key,value in counts.items() if isinstance(value,(int,float))},"undone_at":meta.get("undone_at",""),"undone":dict(meta.get("undone") or {}) if isinstance(meta.get("undone"),dict) else {}}
def undo_block(meta,items):
    if meta.get("undone_at"):return "This import was undone already."
    if _norm(meta.get("format")) in NO_UNDO_FORMATS and not items:return "A profile import keeps no undo here. A Replace put the old profile in the Recycle Bin."
    if not items:return "Nothing from this import is left in the profile."
    return ""
def detail(row,import_id,config=None):
    meta=find(row,import_id)
    if meta is None:raise ValueError("That import is not in the log of this profile.")
    items=collect(row,import_id,config)
    blocked=undo_block(meta,items)
    return {"import":_public_meta(meta),"remaining":_counts(items),"rows":items[:ROWS_MAX],"rows_total":len(items),"can_undo":not blocked,"undo_note":blocked}
def _drop_entries(container,key,wanted):
    stored=container.get(key)
    if isinstance(stored,dict):
        if stored.get("import_id")==wanted:
            container.pop(key,None);return 1
        return 0
    kept=[entry for entry in _entries(stored) if entry.get("import_id")!=wanted]
    removed=len(_entries(stored))-len(kept)
    if removed:
        if kept:container[key]=kept
        else:container.pop(key,None)
    return removed
def undo(row,import_id):
    meta=find(row,import_id)
    if meta is None:raise ValueError("That import is not in the log of this profile.")
    items=collect(row,import_id)
    blocked=undo_block(meta,items)
    if blocked:raise ValueError(blocked)
    profile=_model.ensure_profile(row)
    wanted=_norm(import_id)
    out={"values":0,"records":0,"ports":0,"stale":0}
    for section_id in list(profile["records"]):
        records=profile["records"][section_id] or []
        gone=[record.get("id") for record in records if isinstance(record,dict) and record.get("import_id")==wanted]
        for record in records:
            if isinstance(record,dict) and record.get("import_id")!=wanted:
                fields=record.get("fields") if isinstance(record.get("fields"),dict) else {}
                for key in list(fields):out["values"]+=_drop_entries(fields,key,wanted)
        if gone:
            for record_id in gone:_model.remove_record(row,section_id,record_id)
            out["records"]+=len(gone)
    for key in list(profile["fields"]):out["values"]+=_drop_entries(profile["fields"],key,wanted)
    for key in list(profile["element_values"]):out["values"]+=_drop_entries(profile["element_values"],key,wanted)
    stale_ids=set(meta.get("stale_ids") or [])
    kept=[]
    for entry in profile["ports"]:
        if isinstance(entry,dict) and entry.get("import_id")==wanted:
            out["ports"]+=1;continue
        if isinstance(entry,dict) and entry.get("id") in stale_ids and entry.get("stale"):
            entry.pop("stale",None);entry.pop("stale_since",None);out["stale"]+=1
        kept.append(entry)
    profile["ports"]=kept
    meta=find(row,import_id)
    meta["undone_at"]=_now()
    meta["undone"]=dict(out)
    meta.pop("stale_ids",None)
    return out
def remember_stale(row,import_id,port_ids):
    meta=find(row,import_id)
    if meta is None:return False
    ids=[item for item in dict.fromkeys(_norm(value) for value in port_ids or []) if item][:STALE_IDS_MAX]
    if ids:meta["stale_ids"]=ids
    else:meta.pop("stale_ids",None)
    return True
def bulk_entry(raw):
    if not isinstance(raw,dict) or not _model._valid_id("i",raw.get("id")) or _norm(raw.get("format"))!=BULK_FORMAT:return None
    counts=raw.get("counts") if isinstance(raw.get("counts"),dict) else {}
    clean={key:0 for key in _model.IMPORT_COUNT_KEYS}
    for key in _model.IMPORT_COUNT_KEYS:
        try:clean[key]=max(0,int(counts.get(key) or 0))
        except (TypeError,ValueError):clean[key]=0
    return {"id":raw["id"],"source":_model._source(raw.get("source") or "manual"),"format":BULK_FORMAT,"label":_norm(raw.get("label"))[:200],"imported_at":_norm(raw.get("imported_at"))[:40] or _now(),"by":"operator","counts":clean}
