import bisect,copy,threading,time,uuid
from datetime import datetime,timezone
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import import_log as _import_log
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import values as _values
PLAN_TTL_SECONDS=1800
PLANS_MAX=8
ROWS_MAX=500
INVALID_MAX=500
WARNINGS_MAX=500
FIELD_VALUES_MAX=20000
RECORDS_MAX=20000
PORTS_MAX=_model.PORTS_MAX
RESCAN_HOSTS_MAX=5000
RESCAN_RANGES_MAX=2000
SECTION_ORDER=("locations","departments","employees","vendors","segments","hosts","domains","applications","repositories","cloud","identity","asns","breaches")
OSINT_LIST_MAX=5000
RAW_OUTPUT_MAX=8*1024*1024
COUNT_KEYS=("values_new","values_dup","records_new","records_updated","ports_new","ports_updated","ports_stale","invalid","warnings")
_plans={}
_plans_lock=threading.Lock()
def _norm(value):return (str(value) if value is not None else "").strip()
def _now():return datetime.now(timezone.utc).isoformat()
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
def _clean_ranges(raw):
    out=[]
    for item in raw if isinstance(raw,list) else []:
        try:low,high=int(item[0]),int(item[1])
        except (TypeError,ValueError,IndexError,KeyError):continue
        if 0<=low<=high<=65535:out.append((low,high))
        if len(out)>=RESCAN_RANGES_MAX:break
    merged=[]
    for low,high in sorted(out):
        if merged and low<=merged[-1][1]+1:merged[-1]=(merged[-1][0],max(merged[-1][1],high))
        else:merged.append((low,high))
    return merged
def _clean_rescan(raw):
    if not isinstance(raw,dict):return None
    hosts=[item for item in (raw.get("hosts") if isinstance(raw.get("hosts"),list) else []) if isinstance(item,dict) and item][:RESCAN_HOSTS_MAX]
    scanned={}
    for protocol,ranges in (raw.get("scanned") if isinstance(raw.get("scanned"),dict) else {}).items():
        protocol=_norm(protocol).lower()
        if protocol in _model.PORT_PROTOCOLS:scanned[protocol]=_clean_ranges(ranges)
    return {"hosts":hosts,"scanned":scanned}
def _clean_warnings(raw):
    out=[]
    for item in raw if isinstance(raw,list) else []:
        if isinstance(item,dict):out.append({"path":_norm(item.get("path"))[:200],"value":_norm(item.get("value"))[:300],"reason":_norm(item.get("reason"))[:300]})
        if len(out)>=WARNINGS_MAX:break
    return out
def normalize_batch(batch):
    if not isinstance(batch,dict):raise ValueError("The import batch must be an object.")
    fields=batch.get("fields") if isinstance(batch.get("fields"),dict) else {}
    records=batch.get("records") if isinstance(batch.get("records"),dict) else {}
    ports=batch.get("ports") if isinstance(batch.get("ports"),list) else []
    if sum(len(_items(raw)) for raw in fields.values())>FIELD_VALUES_MAX:raise ValueError(f"An import takes at most {FIELD_VALUES_MAX} field values.")
    if sum(len(_items(raw)) for raw in records.values())>RECORDS_MAX:raise ValueError(f"An import takes at most {RECORDS_MAX} records.")
    if len(ports)>PORTS_MAX:raise ValueError(f"An import takes at most {PORTS_MAX} ports.")
    out={"source":_source(batch.get("source")),"format":_norm(batch.get("format"))[:40],"label":_norm(batch.get("label"))[:200],"collected_at":_norm(batch.get("collected_at"))[:40],"fields":fields,"records":records,"ports":ports,"warnings":_clean_warnings(batch.get("warnings"))}
    rescan=_clean_rescan(batch.get("rescan"))
    if rescan is not None:out["rescan"]=rescan
    for key in ("credentials","held"):
        if isinstance(batch.get(key),list) and batch[key]:out[key]=[item for item in batch[key][:OSINT_LIST_MAX] if isinstance(item,dict)]
    if isinstance(batch.get("raw_output"),str) and batch["raw_output"].strip():out["raw_output"]=batch["raw_output"][:RAW_OUTPUT_MAX]
    if _norm(batch.get("confidence")).lower() in _model.CONFIDENCE_LEVELS:out["confidence"]=_norm(batch.get("confidence")).lower()
    if batch.get("osint") is True:out["osint"]=True
    if batch.get("unchecked") is True:out["unchecked"]=True
    return out
def _osint_policy():
    from Cores.Services.osint import policy as _policy
    return _policy
class _Report:
    def __init__(self):
        self.counts={key:0 for key in COUNT_KEYS}
        self.rows=[]
        self.invalid=[]
        self.warnings=[]
        self.stale_ids=[]
    def row(self,action,label,value,path=""):
        if len(self.rows)<ROWS_MAX:self.rows.append({"action":action,"label":label,"path":path,"value":_norm(value)[:500]})
    def bad(self,where,value,reason):
        self.counts["invalid"]+=1
        if len(self.invalid)<INVALID_MAX:self.invalid.append({"path":_norm(where),"value":_norm(value)[:300],"reason":_norm(reason)})
    def warn(self,where,value,reason):
        self.counts["warnings"]+=1
        if len(self.warnings)<WARNINGS_MAX:self.warnings.append({"path":_norm(where),"value":_norm(value)[:300],"reason":_norm(reason)})
    def result(self):return {"counts":dict(self.counts),"rows":list(self.rows),"invalid":list(self.invalid),"warnings":list(self.warnings),"stale_ids":list(self.stale_ids)}
class _RecordIndex:
    def __init__(self,profile):
        self.profile=profile
        self.keys={}
        self.records={}
    def _build(self,section_id):
        if section_id in self.keys:return
        self.keys[section_id]={};self.records[section_id]={}
        for record in self.profile["records"].get(section_id) or []:
            if isinstance(record,dict):self._add(section_id,record)
    def _add(self,section_id,record):
        record_id=record.get("id")
        if not isinstance(record_id,str) or not record_id:return
        self.records[section_id][record_id]=record
        keys=self.keys[section_id]
        for field_id,stored in (record.get("fields") or {}).items():
            spec=_catalog.field(section_id+"."+str(field_id))
            if not spec:continue
            for entry in _entries(stored):keys.setdefault((spec["id"],_values.dedupe_key(spec["type"],entry.get("value"))),record_id)
    def remember(self,section_id,record):
        self._build(section_id)
        self._add(section_id,record)
    def by_id(self,section_id,record_id):
        self._build(section_id)
        return self.records[section_id].get(record_id)
    def find(self,section,match):
        self._build(section["id"])
        keys=self.keys[section["id"]]
        for field_id,raw in (match or {}).items():
            spec=_catalog.field(section["id"]+"."+str(field_id))
            if not spec:continue
            for item in _items(raw):
                value,error,_warning=_values.normalize(spec["type"],item.get("value") if isinstance(item,dict) else item,spec)
                if error:continue
                record_id=keys.get((spec["id"],_values.dedupe_key(spec["type"],value)))
                if record_id:return self.records[section["id"]].get(record_id)
        return None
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
def _resolve_refs(section_id,fields,report,index):
    out={}
    for field_id,raw in fields.items():
        spec=_ref_section(section_id,field_id)
        if spec is None:
            out[field_id]=raw;continue
        resolved=[]
        for item in _items(raw):
            if isinstance(item,dict) and isinstance(item.get("match"),dict):
                ref=_catalog.section(spec.get("ref",""))
                record=index.find(ref,item["match"]) if ref else None
                if record is None:report.bad(spec["path"],", ".join(str(value) for value in item["match"].values()),"No matching record to link")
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
def _new_extra(existing,fields):
    if not isinstance(fields.get("extra"),list):return fields
    known={(_norm(item.get("label")).lower(),_norm(item.get("value"))) for item in existing.get("extra") or [] if isinstance(item,dict)}
    fields["extra"]=[item for item in fields["extra"] if not (isinstance(item,dict) and (_norm(item.get("label")).lower(),_norm(item.get("value"))) in known)]
    return fields
def _upsert(row,section,fields,match,record_id,source,import_id,report,index):
    existing=None
    if record_id:existing=index.by_id(section["id"],record_id)
    elif match:existing=index.find(section,match)
    if existing is None:fields=_fill_new_record(section,dict(fields),match)
    else:fields=_new_extra(existing,dict(fields))
    before=_record_ids(existing)
    work=dict(fields)
    target_id=existing["id"] if existing is not None else record_id
    target_match=(match or None) if existing is not None else None
    for _attempt in range(3):
        record,created,errors=_model.upsert_record(row,section["id"],work,source,target_id,target_match,import_id)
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
    index.remember(section["id"],record)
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
def _apply_records(row,batch,source,import_id,report,index):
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
            fields=_resolve_refs(section_id,fields,report,index)
            _upsert(row,section,fields,match,_norm(item.get("record_id")),source,import_id,report,index)
def _host_for(row,match,source,import_id,report,cache,index):
    key=repr(sorted((str(name),str(value)) for name,value in match.items()))
    if key in cache:return cache[key]
    section=_catalog.section("hosts")
    record=index.find(section,match)
    if record is None:record,_created=_upsert(row,section,{},match,"",source,import_id,report,index)
    cache[key]=record["id"] if record else ""
    return cache[key]
def _port_text(item,address):
    text=f"{item.get('port')}/{_norm(item.get('protocol') or item.get('proto') or 'tcp').lower()}"
    if _norm(item.get("service")):text+=" "+_norm(item.get("service"))
    if address:text+=" on "+address
    return text
def _in_ranges(port,ranges,lows):
    if not ranges:return True
    position=bisect.bisect_right(lows,port)-1
    return position>=0 and ranges[position][0]<=port<=ranges[position][1]
def _mark_stale(row,rescan,prepared,seen,context,report):
    protocols={}
    for item in prepared:
        if item.get("host_id"):protocols.setdefault(item["host_id"],set()).add(_norm(item.get("protocol") or item.get("proto") or "tcp").lower())
    for match in rescan["hosts"]:
        host_id=_host_for(row,match,*context)
        if host_id:protocols.setdefault(host_id,set())
    scanned=rescan["scanned"]
    lows={protocol:[low for low,_high in ranges] for protocol,ranges in scanned.items()}
    now=_now()
    for entry in _model.ensure_profile(row)["ports"]:
        if not isinstance(entry,dict) or entry.get("host_id") not in protocols:continue
        if entry.get("id") in seen:
            entry.pop("stale",None);entry.pop("stale_since",None);continue
        protocol=entry.get("protocol")
        if scanned:
            if protocol not in scanned or not _in_ranges(entry.get("port",-1),scanned[protocol],lows[protocol]):continue
        elif protocol not in protocols[entry["host_id"]]:continue
        if not entry.get("stale"):
            entry["stale"]=True;entry["stale_since"]=now
            if len(report.stale_ids)<_import_log.STALE_IDS_MAX:report.stale_ids.append(entry.get("id"))
        report.counts["ports_stale"]+=1
        report.row("stale","Ports",_port_text(entry,_norm(entry.get("host_address"))),"ports")
def _apply_ports(row,batch,source,import_id,report,index):
    prepared=[];cache={}
    context=(source,import_id,report,cache,index)
    for item in batch["ports"]:
        if not isinstance(item,dict):
            report.bad("ports",item,"Each port must be an object");continue
        clean={key:item[key] for key in ("port","protocol","proto","status","service","product","version","note","host_address") if key in item}
        match=item.get("host_match") if isinstance(item.get("host_match"),dict) else {}
        host_id=_host_for(row,match,*context) if match else _norm(item.get("host_id"))
        if match and not host_id:
            report.bad("ports",_port_text(item,""),"The host of this port could not be added");continue
        clean["host_id"]=host_id
        if not _norm(clean.get("host_address")) and match:clean["host_address"]=_first_value(next(iter(match.values()),""))
        prepared.append(clean)
    seen=set()
    if prepared:
        result=_model.merge_ports(row,prepared,source,import_id)
        seen=set(result["added"])|set(result["updated"])
        by_id={entry.get("id"):entry for entry in _model.ensure_profile(row)["ports"] if isinstance(entry,dict)}
        for port_id in result["added"]:
            report.counts["ports_new"]+=1
            entry=by_id.get(port_id) or {}
            report.row("add","Ports",_port_text(entry,_norm(entry.get("host_address"))),"ports")
        report.counts["ports_updated"]+=len(result["updated"])
        for item in result["invalid"]:
            position=item.get("index",-1)
            report.bad("ports",_port_text(prepared[position],"") if 0<=position<len(prepared) else "",item.get("error"))
    if batch.get("rescan"):_mark_stale(row,batch["rescan"],prepared,seen,context,report)
def run(row,batch,import_id="",config=None):
    clean=normalize_batch(batch)
    config=config if config is not None else _element_config.load()
    report=_Report()
    for item in clean["warnings"]:report.warn(item["path"],item["value"],item["reason"])
    index=_RecordIndex(_model.ensure_profile(row))
    _apply_records(row,clean,clean["source"],import_id,report,index)
    _apply_fields(row,clean,clean["source"],import_id,config,report)
    _apply_ports(row,clean,clean["source"],import_id,report,index)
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
    policy=_osint_policy()
    screened=policy.prepare(store.profile_id,row,clean) if policy.applies(clean) else None
    work=copy.deepcopy(row)
    result=run(work,screened["batch"] if screened is not None else clean,"",_element_config.load())
    size=_model.check_size(work)
    if size:raise ValueError(size)
    plan_id=_remember({"target_id":row["id"],"workspace_id":store.profile_id,"batch":clean,"by":by if by in _model.IMPORT_BY else "operator"},plan_id)
    out={"plan_id":plan_id,"target_id":row["id"],"target_name":row.get("name",""),"source":clean["source"],"format":clean["format"],"label":clean["label"],"counts":result["counts"],"rows":result["rows"],"invalid":result["invalid"],"warnings":result["warnings"]}
    if screened is not None:out["osint"]=policy.preview_summary(screened,store.profile_id,row["id"])
    return out
def _import_counts(counts):return {"values":counts["values_new"],"records":counts["records_new"]+counts["records_updated"],"ports":counts["ports_new"]+counts["ports_updated"],"skipped":counts["invalid"]}
def _keep_raw_output(policy,store,target_id,clean):
    if not isinstance(clean.get("raw_output"),str) or not clean["raw_output"].strip():return ""
    try:state=policy.authorization(store.profile_id,target_id)
    except Exception:state={}
    try:return policy._store_raw(clean,state if isinstance(state,dict) else {},policy.batch_secrets(clean))
    except Exception:return ""
def commit(store,target_id,batch,by="operator"):
    clean=normalize_batch(batch)
    policy=_osint_policy()
    if policy.applies(clean):return policy.commit(store,target_id,clean,by)
    config=_element_config.load()
    _row_of(store,target_id)
    evidence_uid=_keep_raw_output(policy,store,target_id,clean)
    def change(work):
        import_id=_model.add_import(work,clean["source"],clean["format"],clean["label"],by)
        result=run(work,clean,import_id,config)
        meta=_import_log.find(work,import_id)
        if evidence_uid and meta is not None:meta["evidence_uid"]=evidence_uid
        if clean.get("confidence") or clean.get("unchecked"):policy.decorate(work,import_id,clean.get("confidence") or _model.CONFIDENCE_DEFAULT,policy.review_wanted(clean))
        _model.set_import_counts(work,import_id,_import_counts(result["counts"]))
        _import_log.remember_stale(work,import_id,result["stale_ids"])
        result["import_id"]=import_id
        return result
    ok,message,result=store.mutate(target_id,change,clean["source"])
    if not ok:
        policy._undo_side_stores([],evidence_uid)
        raise ValueError(message)
    return {"target_id":target_id,"import_id":result["import_id"],"source":clean["source"],"format":clean["format"],"counts":result["counts"],"invalid":result["invalid"][:50],"warnings":result["warnings"][:50],"evidence_uid":evidence_uid}
def apply(plan_id,choices=None,store=None):
    item=_recall(plan_id)
    if store is None or store.profile_id!=item["workspace_id"]:store=_store(item["workspace_id"])
    summary=commit(store,item["target_id"],item["batch"],item["by"])
    forget(plan_id)
    return summary
def apply_batch(target_id,batch,by="ai",store=None):return commit(store or _store(),target_id,batch,by)
