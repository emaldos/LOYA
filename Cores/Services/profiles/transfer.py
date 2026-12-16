import copy,csv,hashlib,io,json,os,threading,time,uuid
from datetime import datetime,timezone
from Cores import recycle_bin as _recycle_bin
from Cores.Services import loot_service as _loot_service
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import migrate as _migrate
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import transfer_merge as _merge
from Cores.Services.profiles import values as _values
FORMAT="loya-profiles"
VERSION=2
FILE_MAX=32*1024*1024
PROFILES_MAX=5000
PLAN_TTL_SECONDS=1800
PLANS_MAX=8
DECISIONS=("Merge","Replace","Skip","Copy")
DECISION_ALIASES={"merge":"Merge","replace":"Replace","overwrite":"Replace","skip":"Skip","copy":"Copy"}
CONFIG_KEYS=("value_type","multi","multi_mode","separator","choices","feeds")
CSV_BASE_COLUMNS=("id","name","target","target_name","status","created","updated","values","values_json","kind","engagement_status")
_plans={}
_plans_lock=threading.Lock()
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").replace("\x00","").strip()
def _lower(value):return _norm(value).lower()
def _new_target_id(name):return hashlib.sha256((_lower(name)+_now()+uuid.uuid4().hex).encode("utf-8")).hexdigest()[:16]
def app_version():
    try:
        from Cores.Update import update_service as _update_service
        identity=_update_service.get_app_identity() or {}
        return str(identity.get("display_version") or identity.get("version") or "")
    except Exception:return ""
def encryption_on():
    from Cores import common_db as _common_db
    return bool(_common_db.encryption_configured())
def export_allowed(pin):
    if not encryption_on():return True,""
    from Cores.Services import security_service as _security
    return _security.plain_export_allowed(pin,"profiles export",log_success=False)
def audit_export(count,fmt):
    if not encryption_on():return
    from Cores.Services import security_service as _security
    _security.log_audit_event("plain_export",f"profiles export: {count} profile(s) to {fmt}, unencrypted export confirmed with the password",True)
def write_text(path,text,bom=False):
    from Cores import crypto_store as _crypto_store
    with _crypto_store.atomic_write(path) as handle:handle.write(text.encode("utf-8-sig" if bom else "utf-8"))
def _secret(config,name):
    definition=_element_config.element_from(config,name)
    return bool(definition and definition.get("secret"))
def export_profile(row,config,include_secret_values=False):
    profile=copy.deepcopy(_model.ensure_profile(copy.deepcopy(row)))
    if not include_secret_values:
        for key in [key for key in profile["element_values"] if _secret(config,key)]:profile["element_values"].pop(key,None)
    return {"id":_norm(row.get("id")),"name":_norm(row.get("name")),"kind":_catalog.normalize_kind(row.get("kind")),"engagement_status":_norm(row.get("engagement_status")) or "not_started","created":_norm(row.get("created")),"updated":_norm(row.get("updated")),"profile":profile}
def _configured_names():
    state=_element_config._read_state()
    names={_lower(key) for key in state["custom"]}
    config=_element_config.load()
    for builtin_id,override in state["builtin"].items():
        if any(key!="name" for key in override) and builtin_id in config["builtin_names"]:names.add(config["builtin_names"][builtin_id])
    return names
def _element_entry(definition,include_secret_values):
    choices=[] if definition.get("secret") and not include_secret_values else [choice["value"] for choice in definition.get("choices") or []]
    return {"name":definition["name"],"builtin_id":definition.get("builtin_id",""),"value_type":definition["value_type"],"multi":bool(definition.get("multi")),"multi_mode":definition.get("multi_mode","each"),"separator":definition.get("separator"," "),"choices":choices,"feeds":list(definition.get("feeds") or [])}
def elements_for(profiles,config,include_secret_values=False):
    used=set()
    for item in profiles:
        profile=item.get("profile") or {}
        used|={_lower(key) for key in profile.get("element_values") or {}}
        used|={_lower(key) for key in profile.get("defaults") or {}}
    used|=_configured_names()
    out=[]
    for lower in sorted(used):
        definition=_element_config.element_from(config,lower)
        if definition is None:continue
        if lower not in config["elements"]:
            name=next((key for item in profiles for key in (item.get("profile") or {}).get("element_values") or {} if _lower(key)==lower),definition["name"])
            definition["name"]=name
        out.append(_element_entry(definition,include_secret_values))
    return out
def _used_statuses(profiles,config):
    used={entry.get("status") for item in profiles for entry in (item.get("profile") or {}).get("ports") or [] if isinstance(entry,dict)}
    return [{"id":status["id"],"label":status["label"]} for status in config["port_statuses"] if not status.get("builtin") and status["id"] in used]
def build_document(rows,config=None,include_secret_values=False,include_element_config=True):
    config=config if config is not None else _element_config.load()
    profiles=[export_profile(row,config,include_secret_values) for row in rows if isinstance(row,dict) and _migrate.is_current(row)]
    return {"format":FORMAT,"version":VERSION,"exported_at":_now(),"app_version":app_version(),"catalog_schema":int(_catalog.load_catalog().get("schema") or 1),"elements":elements_for(profiles,config,include_secret_values) if include_element_config else [],"port_statuses":_used_statuses(profiles,config),"profiles":profiles}
def json_text(rows,config=None,include_secret_values=False,include_element_config=True):return json.dumps(build_document(rows,config,include_secret_values,include_element_config),ensure_ascii=False,indent=2)
def csv_text(rows,include_secret_values=False,config=None):
    config=config if config is not None else _element_config.load()
    rows=[row for row in rows if isinstance(row,dict)]
    def row_values(row):
        values=dict(row.get("values") or {})
        if include_secret_values:values.update(_model.secret_projection(row,config))
        return values
    columns=[];secret_columns=set()
    for row in rows:
        for key in row_values(row):
            name=_norm(key)
            if not name or name in columns or _lower(name) in secret_columns:continue
            if not include_secret_values and _secret(config,name):secret_columns.add(_lower(name));continue
            columns.append(name)
    buffer=io.StringIO()
    writer=csv.writer(buffer)
    writer.writerow([_loot_service.csv_cell(cell) for cell in ["name","kind","engagement_status"]+columns])
    for row in rows:
        values=row_values(row)
        writer.writerow([_loot_service.csv_cell(cell) for cell in [_norm(row.get("name")),_catalog.normalize_kind(row.get("kind")),_norm(row.get("engagement_status")) or "not_started"]+[_norm(values.get(column)) for column in columns]])
    return buffer.getvalue()
def current_rows(rows,registry_names=None,config=None):
    config=config if config is not None else _element_config.load()
    out=[]
    for row in rows or []:
        if not isinstance(row,dict) or not _norm(row.get("name")):continue
        if not _migrate.is_current(row):row,_changed=_migrate.upgrade_row(copy.deepcopy(row),list(registry_names or []),config)
        out.append(row)
    return out
def export_rows(store,target_ids=None):
    wanted=[_norm(item) for item in (target_ids or []) if _norm(item)]
    if wanted:
        by_id={_norm(row.get("id")):row for row in store.targets}
        missing=[item for item in wanted if item not in by_id]
        if missing:raise ValueError("Some of the chosen profiles are not in the active workspace.")
        return [by_id[item] for item in wanted]
    return [row for row in store.targets if not row.get("archived_at")]
def export_file(path,rows,options=None):
    options=options if isinstance(options,dict) else {}
    fmt="csv" if _lower(options.get("format"))=="csv" else "json"
    if fmt=="csv":write_text(path,csv_text(rows,bool(options.get("include_secret_values"))),True)
    else:write_text(path,json_text(rows,None,bool(options.get("include_secret_values")),options.get("include_element_config",True) is not False))
    return {"path":path,"count":len(rows),"format":fmt}
def _csv_plain(value):
    text="" if value is None else str(value)
    return text[1:] if text[:1]=="'" and _loot_service.csv_cell(text[1:])==text else text
def _parse_csv_text(text):
    out=[]
    try:reader=list(csv.DictReader(io.StringIO(text)))
    except csv.Error as error:raise ValueError(f"The CSV file could not be read ({error}).") from None
    for raw_row in reader:
        if not isinstance(raw_row,dict):continue
        row={_norm(_csv_plain(key)):_csv_plain(value) for key,value in raw_row.items() if key is not None and not isinstance(value,list)}
        values={}
        raw=_norm(row.get("values_json") or row.get("values") or "")
        if raw:
            try:
                parsed=json.loads(raw)
                if isinstance(parsed,dict):values.update({str(key):"" if value is None else str(value) for key,value in parsed.items()})
            except ValueError:pass
        for key,value in row.items():
            name=_norm(key)
            if not name or name.lower() in CSV_BASE_COLUMNS:continue
            if _norm(value):values[name]=_norm(value)
        name=_norm(row.get("name") or row.get("target_name") or row.get("target") or "")
        if not name:continue
        out.append({"id":_norm(row.get("id")),"name":name,"kind":_norm(row.get("kind")),"engagement_status":_norm(row.get("engagement_status")),"values":values,"created":_norm(row.get("created")),"updated":_norm(row.get("updated"))})
    return out
def _read_text(path):
    if os.path.getsize(path)>FILE_MAX:raise ValueError(f"The file is larger than {FILE_MAX//(1024*1024)} MB.")
    with open(path,"rb") as handle:return handle.read().decode("utf-8-sig","replace")
def _json_depth_ok(value,limit=200):
    stack=[(value,1)]
    while stack:
        item,depth=stack.pop()
        if depth>limit:return False
        if isinstance(item,dict):stack.extend((child,depth+1) for child in item.values())
        elif isinstance(item,list):stack.extend((child,depth+1) for child in item)
    return True
def parse_text(text,is_csv=False):
    warnings=[]
    if is_csv:return {"format":"csv","version":1,"rows":_parse_csv_text(text),"elements":[],"port_statuses":[],"warnings":warnings}
    try:data=json.loads(text)
    except RecursionError:raise ValueError("The file nests too deeply to read.") from None
    except ValueError:raise ValueError("The file is not valid JSON.") from None
    if not _json_depth_ok(data):raise ValueError("The file nests too deeply to read.")
    if isinstance(data,dict) and (_lower(data.get("format"))==FORMAT or isinstance(data.get("profiles"),list)):
        try:version=int(data.get("version") or VERSION)
        except (TypeError,ValueError):version=VERSION
        if version>VERSION:warnings.append(f"The file is version {version}; this LOYA reads version {VERSION}. Unknown parts are left out.")
        rows=data.get("profiles") if isinstance(data.get("profiles"),list) else []
        elements=[item for item in data.get("elements") or [] if isinstance(item,dict)]
        statuses=[item for item in data.get("port_statuses") or [] if isinstance(item,dict)]
        return {"format":FORMAT,"version":version,"rows":rows,"elements":elements,"port_statuses":statuses,"warnings":warnings}
    if isinstance(data,list):return {"format":"targets","version":1,"rows":data,"elements":[],"port_statuses":[],"warnings":warnings}
    if isinstance(data,dict) and _norm(data.get("name")):return {"format":"targets","version":1,"rows":[data],"elements":[],"port_statuses":[],"warnings":warnings}
    raise ValueError("This file holds no profiles.")
def parse_file(path):
    text=_read_text(path)
    return parse_text(text,str(path).lower().endswith(".csv"))
def _incoming_rows(parsed,registry_names,config):
    items=[];warnings=list(parsed["warnings"])
    rows=parsed["rows"][:PROFILES_MAX]
    if len(parsed["rows"])>PROFILES_MAX:warnings.append(f"Only the first {PROFILES_MAX} profiles are read.")
    for index,raw in enumerate(rows):
        if not isinstance(raw,dict) or not _norm(raw.get("name")):
            warnings.append(f"Entry {index+1} has no name and was left out.");continue
        if isinstance(raw.get("profile"),dict):
            profile=raw["profile"];kind=raw.get("kind")
        else:
            legacy={"id":_norm(raw.get("id")),"name":_norm(raw.get("name")),"status":"not_used","values":raw.get("values") if isinstance(raw.get("values"),dict) else {},"services":raw.get("services") if isinstance(raw.get("services"),list) else []}
            upgraded,_changed=_migrate.upgrade_row(legacy,registry_names,config)
            profile=upgraded["profile"];kind=raw.get("kind") or "host"
        clean=_merge.validated_profile(raw.get("name"),kind,profile,config,warnings)
        if clean is None:
            warnings.append(f"{_norm(raw.get('name'))} was left out.");continue
        engagement=_lower(raw.get("engagement_status"))
        items.append({"index":len(items),"id":_norm(raw.get("id")),"name":_norm(raw.get("name"))[:200],"kind":_catalog.normalize_kind(kind),"engagement_status":engagement if engagement in ("not_started","in_progress","compromised","reported") else "not_started","created":_norm(raw.get("created")),"updated":_norm(raw.get("updated")),"profile":clean})
    return items,warnings
def filled_sections(profile):
    sections={(_catalog.field(path) or {}).get("section") for path,stored in (profile.get("fields") or {}).items() if _model._entries(stored)}
    sections|={section_id for section_id,records in (profile.get("records") or {}).items() if records}
    if profile.get("ports"):sections.add("ports")
    sections.discard(None)
    return len(sections)
def profile_counts(profile):
    records=profile.get("records") or {}
    return {"sections":filled_sections(profile),"values":_model._count_values(_model.ensure_profile({"profile":profile})),"hosts":len(records.get("hosts") or []),"ports":len(profile.get("ports") or []),"employees":len(records.get("employees") or []),"records":sum(len(items or []) for items in records.values())}
def _match(store,item):
    if item["id"]:
        found=next((row for row in store.targets if _norm(row.get("id"))==item["id"]),None)
        if found is not None:return found,"id"
    found=next((row for row in store.targets if _lower(row.get("name"))==_lower(item["name"])),None)
    return (found,"name") if found is not None else (None,"")
def _element_choices(entry):
    out=[]
    for item in entry.get("choices") or []:
        value=item.get("value") if isinstance(item,dict) else item
        if _norm(value):out.append(_norm(value) if not isinstance(value,str) else value.strip("\r\n"))
    return out
def _current_element(config,entry):
    builtin_id=_norm(entry.get("builtin_id"))
    if builtin_id and builtin_id in config["builtin_names"]:return config["elements"][config["builtin_names"][builtin_id]]
    return config["elements"].get(_lower(entry.get("name")))
def _missing_choices(current,entry):
    have={_values.dedupe_key(current["value_type"],choice["value"]) for choice in current.get("choices") or []}
    out=[]
    for value in _element_choices(entry):
        normalized,error=_values.normalize_element(current["value_type"],value)
        if not error and _values.dedupe_key(current["value_type"],normalized) not in have:out.append(normalized)
    return out
def element_changes(entries,store,config):
    registry={_lower(key) for key in store.values}
    out={"new":[],"changed":[]}
    for entry in entries:
        name=_norm(entry.get("name"))
        if not name:continue
        current=_current_element(config,entry)
        if current is None and _lower(name) not in registry:out["new"].append(name)
        elif current is not None and _missing_choices(current,entry):out["changed"].append(current["name"])
    return out
def _remember(item,plan_id=None):
    now=time.time()
    with _plans_lock:
        for old in [key for key,value in _plans.items() if now-value["at"]>PLAN_TTL_SECONDS]:_plans.pop(old,None)
        while len(_plans)>=PLANS_MAX:_plans.pop(min(_plans,key=lambda key:_plans[key]["at"]),None)
        plan_id=plan_id or uuid.uuid4().hex
        item["at"]=now
        _plans[plan_id]=item
    return plan_id
def _recall(plan_id):
    with _plans_lock:
        item=_plans.get(_norm(plan_id))
        if item is None or time.time()-item["at"]>PLAN_TTL_SECONDS:raise ValueError("This import preview has expired. Choose the file again.")
        item["at"]=time.time()
        return item
def forget(plan_id):
    with _plans_lock:return _plans.pop(_norm(plan_id),None) is not None
def preview_parsed(parsed,store,label=""):
    config=_element_config.load()
    items,warnings=_incoming_rows(parsed,list(store.values),config)
    new=[];dups=[]
    for item in items:
        summary={"name":item["name"],"kind":item["kind"],"counts":profile_counts(item["profile"])}
        found,how=_match(store,item)
        if found is None:new.append(dict(summary,index=item["index"],match=""))
        else:dups.append({"index":item["index"],"key":item["name"],"incoming":summary,"existing":{"id":found.get("id"),"name":found.get("name"),"kind":found.get("kind"),"archived":bool(found.get("archived_at")),"counts":profile_counts(found.get("profile") if isinstance(found.get("profile"),dict) else {})},"match":how})
    plan_id=_remember({"items":items,"elements":parsed["elements"],"port_statuses":parsed["port_statuses"],"workspace_id":store.profile_id,"label":_norm(label)[:200],"format":parsed["format"]})
    return {"plan_id":plan_id,"format":parsed["format"],"version":parsed["version"],"new":new,"dups":dups,"elements":element_changes(parsed["elements"],store,config),"warnings":warnings,"invalid":len(parsed["rows"])-len(items)}
def preview_file(path,store,label=""):return preview_parsed(parse_file(path),store,label or os.path.basename(str(path)))
def _decision(value):
    text=_norm(value)
    if text in DECISIONS:return text
    return DECISION_ALIASES.get(text.lower(),"Merge")
def _apply_elements(entries,store,result):
    config=_element_config.load()
    registry={_lower(key) for key in store.values}
    for entry in entries:
        name=_norm(entry.get("name"))
        if not name:continue
        current=_current_element(config,entry)
        try:
            if current is None:
                patch={key:copy.deepcopy(entry[key]) for key in CONFIG_KEYS if key in entry and entry[key] is not None and key!="choices"}
                patch["choices"]=_element_choices(entry)
                try:_element_config.set_element(name,patch)
                except ValueError:
                    patch.pop("feeds",None);patch["choices"]=[]
                    _element_config.set_element(name,patch)
                    result["warnings"].append(f"Some settings of {{{name}}} were not valid and were left out.")
                result["elements_added"].append(name)
            else:
                missing=_missing_choices(current,entry)
                if missing:_element_config.add_choices(current["name"],missing)
                name=current["name"]
        except ValueError as error:
            result["warnings"].append(f"{{{name}}}: {error}");continue
        if _lower(name) not in registry and not (current or {}).get("hidden"):
            ok,message=store.add_key(name,0,True)
            if ok:registry.add(_lower(name))
def _apply_statuses(statuses):
    if not statuses:return
    current=[{"id":item["id"],"label":item["label"]} for item in _element_config.port_statuses() if not item.get("builtin")]
    have={item["id"] for item in _element_config.port_statuses()}
    added=[{"id":_lower(item.get("id")),"label":_norm(item.get("label"))} for item in statuses if _lower(item.get("id")) and _lower(item.get("id")) not in have]
    if added:
        try:_element_config.set_port_statuses(current+added)
        except ValueError:pass
def _unique_name(store,name,taken=None,suffix="imported"):
    names={_lower(row.get("name")) for row in store.targets}|set(taken or ())
    base=f"{name} ({suffix})";candidate=base;number=2
    while _lower(candidate) in names:
        candidate=f"{base[:-1]} {number})";number+=1
    return candidate
def _log_import(row,label,counts):
    import_id=_model.add_import(row,"import",FORMAT,label,"operator")
    _model.set_import_counts(row,import_id,{"values":counts.get("values",0),"records":counts.get("records",0),"ports":counts.get("ports",0),"skipped":0})
def _new_row(store,item,name,force_new_id=False):
    now=_now()
    target_id=item["id"]
    if force_new_id or not target_id or len(target_id)>64 or any(_norm(row.get("id"))==target_id for row in store.targets):target_id=_new_target_id(name)
    return {"id":target_id,"name":name,"status":"not_used","engagement_status":item["engagement_status"],"values":{},"created":item["created"] or now,"updated":now,"schema":_model.SCHEMA_VERSION,"kind":item["kind"],"revision":1,"profile":copy.deepcopy(item["profile"])}
def _rollback(store,state,snapshots):
    store.targets=[row for row in store.targets if not any(row is added for added in state["new_rows"])]
    for row,before in reversed(state["touched"]):
        row.clear();row.update(before)
    store._snapshots=snapshots
    for entry_id in state["recycled"]:_recycle_bin.delete_entry(entry_id)
def _apply_item(store,plan,item,choice,config,result,state):
    found,_how=_match(store,item)
    decision="New" if found is None else choice
    counts=profile_counts(item["profile"])
    if decision=="Skip":
        result["skipped"]+=1;return
    if decision=="New" or decision=="Copy":
        name=item["name"]
        if decision=="Copy" or _lower(name) in state["taken_names"] or any(_lower(row.get("name"))==_lower(name) for row in store.targets):name=_unique_name(store,item["name"],state["taken_names"])
        row=_new_row(store,item,name,decision=="Copy")
        _log_import(row,plan["label"],counts)
        if _model.check_size(row):
            result["warnings"].append(f"{name} would pass 8 MB and was left out.");return
        _model.project(row,config)
        store.targets.append(row);state["new_rows"].append(row);state["taken_names"].add(_lower(name))
        result["added" if decision=="New" else "copied"]+=1;result["profiles"].append(name)
        return
    if found.get("archived_at"):
        result["warnings"].append(f"{found.get('name')} is archived and was skipped.");result["skipped"]+=1;return
    work=copy.deepcopy(found);kept=[]
    if decision=="Replace":
        work["profile"]=copy.deepcopy(item["profile"])
        kept=_merge.keep_secret_values(work["profile"],found.get("profile") or {},config)
        work["kind"]=item["kind"];work["engagement_status"]=item["engagement_status"]
        if not any(_lower(row.get("name"))==_lower(item["name"]) and row is not found for row in store.targets):work["name"]=item["name"]
    else:_merge.merge_profile(work,item["profile"],config)
    _log_import(work,plan["label"],counts)
    if _model.check_size(work):
        result["warnings"].append(f"{found.get('name')} would pass 8 MB and was left as it was.");return
    if decision=="Replace":
        recycle_name=_unique_name(store,_norm(found.get("name")),None,"before import")
        ok,entry_id=_recycle_bin.put_entry(_recycle_bin.TYPE_TARGET,recycle_name,{"target":dict(copy.deepcopy(found),name=recycle_name),"profile_id":store.profile_id,"notes":[]},source="Profiles import",entity_key=_norm(found.get("id")))
        if not ok:raise ValueError(f"Recycle Bin failed: {entry_id}")
        state["recycled"].append(entry_id)
        if kept:
            result["secrets_kept"].append(work["name"])
            result["warnings"].append(f"{work['name']}: the file has no values for the secret element(s) {', '.join(kept)}, so the current values were kept.")
    work["revision"]=int(found.get("revision") or 1)+1;work["updated"]=_now()
    _model.project(work,config)
    state["touched"].append((found,copy.deepcopy(found)))
    found.clear();found.update(work)
    store._remember(found)
    result["replaced" if decision=="Replace" else "merged"]+=1;result["profiles"].append(found["name"])
def apply(plan_id,decisions=None,store=None):
    from Cores.Services import targets_service as _targets_service
    plan=_recall(plan_id)
    if store is None or store.profile_id!=plan["workspace_id"]:store=_targets_service.Store(plan["workspace_id"])
    choices={}
    for key,value in (decisions or {}).items():
        try:choices[int(key)]=_decision(value)
        except (TypeError,ValueError):continue
    result={"added":0,"merged":0,"replaced":0,"copied":0,"skipped":0,"overwritten":0,"elements_added":[],"secrets_kept":[],"warnings":[],"profiles":[]}
    _apply_elements(plan["elements"],store,result)
    _apply_statuses(plan["port_statuses"])
    store._reload_if_stale()
    config=_element_config.load()
    state={"recycled":[],"new_rows":[],"touched":[],"taken_names":set()}
    snapshots=dict(store._snapshots)
    try:
        for item in plan["items"]:_apply_item(store,plan,item,choices.get(item["index"],"Merge"),config,result,state)
        if (state["new_rows"] or state["touched"]) and not store.save_targets():raise ValueError("The profiles could not be saved.")
    except Exception:
        _rollback(store,state,snapshots)
        raise
    forget(plan_id)
    return result
