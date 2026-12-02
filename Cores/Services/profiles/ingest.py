import copy,threading,time,uuid
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import values as _values
PLAN_TTL_SECONDS=1800
PLANS_MAX=8
ROWS_MAX=500
INVALID_MAX=500
FIELD_VALUES_MAX=20000
RECORDS_MAX=20000
PORTS_MAX=_model.PORTS_MAX
SECTION_ORDER=("locations","departments","employees","vendors","segments","hosts","domains","applications","repositories","cloud","identity")
COUNT_KEYS=("values_new","values_dup","records_new","records_updated","ports_new","ports_updated","invalid")
_plans={}
_plans_lock=threading.Lock()
def _norm(value):return (str(value) if value is not None else "").strip()
def _source(value):
    text=_norm(value).lower()
    return text if text in _model.SOURCES else "api"
def _items(raw):
    if raw is None:return []
    return list(raw) if isinstance(raw,(list,tuple)) else [raw]
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _store(workspace_id=None):
    from Cores.Services import targets_service as _targets_service
    return _targets_service.Store(workspace_id)
def normalize_batch(batch):
    if not isinstance(batch,dict):raise ValueError("The import batch must be an object.")
    fields=batch.get("fields") if isinstance(batch.get("fields"),dict) else {}
    records=batch.get("records") if isinstance(batch.get("records"),dict) else {}
    ports=batch.get("ports") if isinstance(batch.get("ports"),list) else []
    if sum(len(_items(raw)) for raw in fields.values())>FIELD_VALUES_MAX:raise ValueError(f"An import takes at most {FIELD_VALUES_MAX} field values.")
    if sum(len(_items(raw)) for raw in records.values())>RECORDS_MAX:raise ValueError(f"An import takes at most {RECORDS_MAX} records.")
    if len(ports)>PORTS_MAX:raise ValueError(f"An import takes at most {PORTS_MAX} ports.")
    return {"source":_source(batch.get("source")),"format":_norm(batch.get("format"))[:40],"label":_norm(batch.get("label"))[:200],"collected_at":_norm(batch.get("collected_at"))[:40],"fields":fields,"records":records,"ports":ports}
class _Report:
    def __init__(self):
        self.counts={key:0 for key in COUNT_KEYS}
        self.rows=[]
        self.invalid=[]
    def row(self,action,label,value,path=""):
        if len(self.rows)<ROWS_MAX:self.rows.append({"action":action,"label":label,"path":path,"value":_norm(value)[:500]})
    def bad(self,where,value,reason):
        self.counts["invalid"]+=1
        if len(self.invalid)<INVALID_MAX:self.invalid.append({"path":_norm(where),"value":_norm(value)[:300],"reason":_norm(reason)})
    def result(self):return {"counts":dict(self.counts),"rows":list(self.rows),"invalid":list(self.invalid)}
def _section_label(section_id):
    section=_catalog.section(section_id)
    return section.get("label",section_id) if section else section_id
def label_of(path):
    text=_norm(path)
    if text.lower().startswith("element:"):return "{"+text.split(":",1)[1].strip()+"}"
    spec=_catalog.field(text)
    if not spec:return text
    return _section_label(spec["section"])+", "+spec.get("label",spec["id"])
def _first_value(raw):
    for item in _items(raw):
        value=item.get("value") if isinstance(item,dict) else item
        if _norm(value):return _norm(value)
    return ""
def _scalar_conflict(row,spec,raw):
    item=_items(raw)[-1] if _items(raw) else None
    value,error,_warning=_values.normalize(spec["type"],item.get("value") if isinstance(item,dict) else item,spec)
    if error:return ""
    current=_model.ensure_profile(row)["fields"].get(spec["path"])
    if not isinstance(current,dict):return ""
    if _values.dedupe_key(spec["type"],current.get("value"))==_values.dedupe_key(spec["type"],value):return ""
    return "Already holds another value, the current one was kept"
def _apply_fields(row,batch,source,import_id,config,report):
    for path,raw in batch["fields"].items():
        text=_norm(path)
        is_element=text.lower().startswith("element:")
        spec=None if is_element else _catalog.field(text)
        if not is_element and (not spec or spec.get("repeatable")):
            report.bad(text,_first_value(raw),"Unknown field");continue
        if spec is not None and not _values.is_list_type(spec["type"]):
            conflict=_scalar_conflict(row,spec,raw)
            if conflict:
                report.bad(text,_first_value(raw),conflict);continue
        try:result=_model.add_values(row,text,_items(raw),source,import_id=import_id,config=config)
        except ValueError as error:
            report.bad(text,_first_value(raw),str(error));continue
        for entry in result["added"]:
            report.counts["values_new"]+=1
            report.row("add",label_of(text),entry.get("value"),text)
        report.counts["values_dup"]+=len(result["duplicates"])
        for item in result["invalid"]:report.bad(text,item.get("value"),item.get("error"))
def _ref_section(section_id,field_id):
    spec=_catalog.field(section_id+"."+str(field_id))
    if spec and spec.get("type") in ("record_ref","record_ref_list"):return spec
    return None
def _resolve_refs(row,section_id,fields,report):
    profile=_model.ensure_profile(row)
    out={}
    for field_id,raw in fields.items():
        spec=_ref_section(section_id,field_id)
        if spec is None:
            out[field_id]=raw;continue
        resolved=[]
        for item in _items(raw):
            if isinstance(item,dict) and isinstance(item.get("match"),dict):
                ref=_catalog.section(spec.get("ref",""))
                record=_model._match_record(profile,ref,item["match"]) if ref else None
                if record is None:report.bad(spec["path"],str(item["match"]),"No matching record to link")
                else:resolved.append(record["id"])
            elif _norm(item):resolved.append(_norm(item))
        if spec["type"]=="record_ref":out[field_id]=resolved[-1] if resolved else None
        else:out[field_id]=resolved
    return out
def _record_ids(record):
    out=set()
    for field_id,stored in ((record or {}).get("fields") or {}).items():
        for entry in _entries(stored):out.add((field_id,entry.get("id")))
    return out
def _record_title(section,record):
    entries=_entries(((record or {}).get("fields") or {}).get(section.get("title_field")))
    return _norm(entries[0].get("value")) if entries else ""
def _fill_new_record(section,fields,match):
    for field_id,raw in (match or {}).items():
        if field_id not in fields:fields[field_id]=raw
    title=section.get("title_field")
    if title and not _first_value(fields.get(title)):
        guess=next((_first_value(raw) for raw in (match or {}).values() if _first_value(raw)),"") or next((_first_value(raw) for raw in fields.values() if _first_value(raw)),"")
        if guess:fields[title]=guess
    return fields
def _upsert(row,section,fields,match,record_id,source,import_id,report):
    profile=_model.ensure_profile(row)
    existing=None
    if record_id:existing=next((record for record in profile["records"].get(section["id"]) or [] if isinstance(record,dict) and record.get("id")==record_id),None)
    elif match:existing=_model._match_record(profile,section,match)
    if existing is None:fields=_fill_new_record(section,dict(fields),match)
    before=_record_ids(existing)
    work=dict(fields)
    for _attempt in range(3):
        record,created,errors=_model.upsert_record(row,section["id"],work,source,record_id,match or None,import_id)
        if not errors:break
        dropped=False
        for error in errors:
            field_id=_norm(error.get("path")).split(".",1)[-1]
            if field_id in work and field_id!=section.get("title_field"):
                report.bad(error.get("path"),_first_value(work.pop(field_id)),error.get("message"));dropped=True
        if not dropped:
            for error in errors:report.bad(error.get("path"),_first_value(fields.get(section.get("title_field"))),error.get("message"))
            return None,False
    else:return None,False
    if record is None:return None,False
    added=[key for key in _record_ids(record) if key not in before]
    title=_record_title(section,record)
    if created:
        report.counts["records_new"]+=1
        report.row("add",_section_label(section["id"]),title,section["id"])
    elif added:
        report.counts["records_updated"]+=1
        report.row("update",_section_label(section["id"])+": "+title,", ".join(field_id for field_id,_entry in added),section["id"])
    if not created:report.counts["values_new"]+=len(added)
    return record,created
def _section_rank(section_id):return SECTION_ORDER.index(section_id) if section_id in SECTION_ORDER else len(SECTION_ORDER)
def _apply_records(row,batch,source,import_id,report):
    for section_id in sorted(batch["records"],key=_section_rank):
        section=_catalog.section(section_id)
        items=_items(batch["records"][section_id])
        if not section or not section.get("repeatable"):
            for _item in items:report.bad(section_id,"","Unknown record section")
            continue
        for item in items:
            if not isinstance(item,dict):
                report.bad(section_id,item,"Each record must be an object");continue
            fields=item.get("fields") if isinstance(item.get("fields"),dict) else {}
            match=item.get("match") if isinstance(item.get("match"),dict) else {}
            fields=_resolve_refs(row,section_id,fields,report)
            _upsert(row,section,fields,match,_norm(item.get("record_id")),source,import_id,report)
def _host_for(row,match,source,import_id,report,cache):
    key=repr(sorted((str(k),str(v)) for k,v in match.items()))
    if key in cache:return cache[key]
    section=_catalog.section("hosts")
    record=_model._match_record(_model.ensure_profile(row),section,match)
    if record is None:record,_created=_upsert(row,section,{},match,"",source,import_id,report)
    cache[key]=record["id"] if record else ""
    return cache[key]
def _port_text(item,address):
    text=f"{item.get('port')}/{_norm(item.get('protocol') or item.get('proto') or 'tcp').lower()}"
    if _norm(item.get("service")):text+=" "+_norm(item.get("service"))
    if address:text+=" on "+address
    return text
def _apply_ports(row,batch,source,import_id,report):
    prepared=[];cache={}
    for item in batch["ports"]:
        if not isinstance(item,dict):
            report.bad("ports",item,"Each port must be an object");continue
        clean={key:item[key] for key in ("port","protocol","proto","status","service","product","version","note","host_address") if key in item}
        match=item.get("host_match") if isinstance(item.get("host_match"),dict) else {}
        host_id=_host_for(row,match,source,import_id,report,cache) if match else _norm(item.get("host_id"))
        if match and not host_id:
            report.bad("ports",_port_text(item,""),"The host of this port could not be added");continue
        clean["host_id"]=host_id
        if not _norm(clean.get("host_address")) and match:clean["host_address"]=_first_value(next(iter(match.values()),""))
        prepared.append(clean)
    if not prepared:return
    result=_model.merge_ports(row,prepared,source,import_id)
    by_id={entry.get("id"):entry for entry in _model.ensure_profile(row)["ports"] if isinstance(entry,dict)}
    for port_id in result["added"]:
        report.counts["ports_new"]+=1
        entry=by_id.get(port_id) or {}
        report.row("add","Ports",_port_text(entry,_norm(entry.get("host_address"))),"ports")
    report.counts["ports_updated"]+=len(result["updated"])
    for item in result["invalid"]:
        index=item.get("index",-1)
        report.bad("ports",_port_text(prepared[index],"") if 0<=index<len(prepared) else "",item.get("error"))
def run(row,batch,import_id="",config=None):
    clean=normalize_batch(batch)
    config=config if config is not None else _element_config.load()
    report=_Report()
    _apply_records(row,clean,clean["source"],import_id,report)
    _apply_fields(row,clean,clean["source"],import_id,config,report)
    _apply_ports(row,clean,clean["source"],import_id,report)
    return report.result()
def _remember(item,plan_id=None):
    now=time.time()
    with _plans_lock:
        for old in [key for key,value in _plans.items() if now-value["at"]>PLAN_TTL_SECONDS]:_plans.pop(old,None)
        while len(_plans)>=PLANS_MAX and (plan_id or "") not in _plans:_plans.pop(min(_plans,key=lambda key:_plans[key]["at"]),None)
        plan_id=plan_id or uuid.uuid4().hex
        item["at"]=now
        _plans[plan_id]=item
    return plan_id
def _recall(plan_id):
    with _plans_lock:
        item=_plans.get(_norm(plan_id))
        if item is None or time.time()-item["at"]>PLAN_TTL_SECONDS:raise ValueError("This import preview has expired. Load it again.")
        item["at"]=time.time()
        return item
def forget(plan_id):
    with _plans_lock:return _plans.pop(_norm(plan_id),None) is not None
def _row_of(store,target_id):
    row=store.get_target(target_id)
    if row is None:raise ValueError("That profile is not in the active workspace.")
    if row.get("archived_at"):raise ValueError("This profile is archived. Unarchive it before you import into it.")
    return row
def preview(target_id,batch,by="operator",store=None,plan_id=None):
    store=store or _store()
    row=_row_of(store,target_id)
    clean=normalize_batch(batch)
    work=copy.deepcopy(row)
    result=run(work,clean,"",_element_config.load())
    size=_model.check_size(work)
    if size:raise ValueError(size)
    plan_id=_remember({"target_id":row["id"],"workspace_id":store.profile_id,"batch":clean,"by":by if by in _model.IMPORT_BY else "operator"},plan_id)
    return {"plan_id":plan_id,"target_id":row["id"],"target_name":row.get("name",""),"source":clean["source"],"format":clean["format"],"label":clean["label"],"counts":result["counts"],"rows":result["rows"],"invalid":result["invalid"]}
def _import_counts(counts):return {"values":counts["values_new"],"records":counts["records_new"]+counts["records_updated"],"ports":counts["ports_new"]+counts["ports_updated"],"skipped":counts["invalid"]}
def commit(store,target_id,batch,by="operator"):
    clean=normalize_batch(batch)
    config=_element_config.load()
    _row_of(store,target_id)
    def change(work):
        import_id=_model.add_import(work,clean["source"],clean["format"],clean["label"],by)
        result=run(work,clean,import_id,config)
        _model.set_import_counts(work,import_id,_import_counts(result["counts"]))
        result["import_id"]=import_id
        return result
    ok,message,result=store.mutate(target_id,change,clean["source"])
    if not ok:raise ValueError(message)
    return {"target_id":target_id,"import_id":result["import_id"],"source":clean["source"],"format":clean["format"],"counts":result["counts"],"invalid":result["invalid"][:50]}
def apply(plan_id,choices=None,store=None):
    item=_recall(plan_id)
    if store is None or store.profile_id!=item["workspace_id"]:store=_store(item["workspace_id"])
    summary=commit(store,item["target_id"],item["batch"],item["by"])
    forget(plan_id)
    return summary
def apply_batch(target_id,batch,by="ai",store=None):return commit(store or _store(),target_id,batch,by)
