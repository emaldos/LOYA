import copy,json,logging,os,re
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import target_profiles as _target_profiles
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import resolve as _resolve
from Cores.Services.profiles import values as _values
KEPT_KEYS=("id","name","status","engagement_status","created","updated","last_used_at","archived","archived_at","archived_reason")
BACKUP_TABLE="TargetsV1Backup"
PARITY_ROUNDS=3
_LOG=logging.getLogger("Target")
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").strip()
def is_current(row):return isinstance(row,dict) and row.get("schema")==_model.SCHEMA_VERSION and isinstance(row.get("profile"),dict)
def _old_values(row):
    out={};seen=set()
    values=row.get("values") if isinstance(row.get("values"),dict) else {}
    for key,value in values.items():
        name=_norm(key);text=_norm(value)
        if not name or not text or name.lower() in seen:continue
        seen.add(name.lower());out[name]=text
    return out
def _registry_name(name,registry_names):
    lower=name.lower()
    return next((item for item in registry_names or [] if _norm(item).lower()==lower),name)
def _pin(profile,definition,ids,now):
    if ids:profile["defaults"][definition["lower"]]={"ids":list(ids),"by":"migration","at":now}
def _direct(row,definition,name,value,now):
    profile=row["profile"]
    entry=_model.new_entry(value,"migrated")
    entry["added_at"]=entry["last_seen_at"]=now
    entry["unchecked"]=True
    stored=profile["element_values"].setdefault(name,[])
    key=_values.dedupe_key(definition["value_type"],value)
    if not any(_values.dedupe_key(definition["value_type"],item.get("value"))==key for item in stored):stored.append(entry)
    _pin(profile,definition,[_resolve.candidate_id("direct","element","",key)],now)
def _port_entry(port,now):
    return {"id":_model.new_id("p"),"port":port,"protocol":"tcp","service":"","product":"","version":"","status":"open","host_id":"","host_address":"","source":"migrated","seen_by":["migrated"],"added_at":now,"last_seen_at":now,"status_changed_at":now,"import_id":"","note":"","manual_fields":[]}
def _ports_from(row,numbers,now):
    profile=row["profile"]
    ids=[]
    for number in numbers:
        found=next((entry for entry in profile["ports"] if entry["host_id"]=="" and entry["port"]==number and entry["protocol"]=="tcp"),None)
        if found is None:
            found=_port_entry(number,now);profile["ports"].append(found)
        ids.append(found["id"])
    return ids
def _whole_ports(text,multi):
    parts=[part for part in re.split(r"[\s,]+",text) if part] if multi else [text]
    if not parts or not all(re.fullmatch(r"\d{1,5}",part) for part in parts):return None
    numbers=[int(part) for part in parts]
    if not all(0<number<=65535 for number in numbers) or len(set(numbers))!=len(numbers):return None
    return numbers
def _first_single_feed(definition):
    for feed in definition.get("feeds") or []:
        if "?" in feed or ":" in feed or feed=="ports":continue
        spec=_catalog.field(feed)
        if spec and not spec.get("repeatable"):return spec
    return None
def _place(row,definition,name,value,now,forced):
    profile=row["profile"]
    if definition["lower"] in forced or not definition.get("builtin_id") or not definition.get("feeds") or definition.get("secret"):
        _direct(row,definition,name,value,now);return
    if definition["value_type"]=="port":
        numbers=_whole_ports(value,bool(definition.get("multi")))
        if numbers is None or "ports" not in definition.get("feeds"):
            _direct(row,definition,name,value,now);return
        _pin(profile,definition,_ports_from(row,numbers,now),now);return
    spec=_first_single_feed(definition)
    if spec is None:
        _direct(row,definition,name,value,now);return
    items=_values.split_bulk(spec["type"],value) if _values.is_list_type(spec["type"]) else [value]
    if len(items)!=1:
        _direct(row,definition,name,value,now);return
    normalized,error,_warning=_values.normalize(spec["type"],items[0],spec)
    if error:
        _direct(row,definition,name,value,now);return
    entry=_model.new_entry(normalized,"migrated")
    entry["added_at"]=entry["last_seen_at"]=now
    if _values.is_list_type(spec["type"]):
        stored=profile["fields"].setdefault(spec["path"],[])
        if not any(_values.dedupe_key(spec["type"],item.get("value"))==_values.dedupe_key(spec["type"],normalized) for item in stored):stored.append(entry)
    else:profile["fields"][spec["path"]]=entry
    _pin(profile,definition,[_resolve.candidate_id("field",spec["path"],"",_values.dedupe_key(definition["value_type"],str(normalized)))],now)
def _service_protocol(item):
    protocol=_norm(item.get("proto") or item.get("protocol") or "tcp").lower()
    return protocol if protocol in _model.PORT_PROTOCOLS else "tcp"
def _merge_services(row,services,now):
    profile=row["profile"]
    services=[item for item in services if isinstance(item,dict)] if isinstance(services,list) else []
    tcp_listed={_norm(item.get("port")) for item in services if _service_protocol(item)=="tcp"}
    for item in services:
        try:port=int(item.get("port"))
        except (TypeError,ValueError):continue
        if not 0<=port<=65535:continue
        protocol=_service_protocol(item)
        found=next((entry for entry in profile["ports"] if entry["host_id"]=="" and entry["port"]==port and entry["protocol"]==protocol),None)
        if found is None and protocol!="tcp" and str(port) not in tcp_listed:
            found=next((entry for entry in profile["ports"] if entry["host_id"]=="" and entry["port"]==port and entry["protocol"]=="tcp" and entry["source"]=="migrated" and not entry["service"]),None)
            if found is not None:found["protocol"]=protocol
        if found is None:
            found=_port_entry(port,now);found["protocol"]=protocol;profile["ports"].append(found)
        if not found["service"]:found["service"]=_norm(item.get("service"))[:120]
        if not found["version"]:found["version"]=" ".join(_norm(item.get("version")).split())[:300]
def _build(row,old_values,registry_names,config,forced,now):
    new={key:copy.deepcopy(row[key]) for key in KEPT_KEYS if key in row}
    new["schema"]=_model.SCHEMA_VERSION
    new["kind"]=_catalog.normalize_kind(row.get("kind")) if row.get("kind") else "host"
    new["revision"]=1
    new["profile"]=_model.empty_profile()
    for key,value in old_values.items():
        name=_registry_name(key,registry_names)
        definition=_element_config.element_from(config,name)
        _place(new,definition,name if not definition.get("builtin_id") else definition["name"],value,now,forced)
    _merge_services(new,row.get("services"),now)
    return new
def _mismatches(new,old_values,config):
    current=_resolve.default_map(new,config,strict=True,names=list(old_values))
    return {key.lower() for key,value in old_values.items() if current.get(key.lower())!=value}
def upgrade_row(row,registry_names,config):
    if is_current(row):return row,False
    if not isinstance(row,dict):return row,False
    config=config if config is not None else _element_config.load()
    old_values=_old_values(row)
    now=_now()
    forced=set()
    new=_build(row,old_values,registry_names,config,forced,now)
    for _round in range(PARITY_ROUNDS):
        bad=_mismatches(new,old_values,config)
        if not bad:break
        if bad<=forced:
            _LOG.info(f"[!] Migration parity check could not match {sorted(bad)} on {_norm(row.get('name'))}")
            break
        forced|=bad
        new=_build(row,old_values,registry_names,config,forced,now)
    _model.project(new,config)
    return new,True
def parity_report(old_row,new_row,config=None):
    config=config if config is not None else _element_config.load()
    old_values=_old_values(old_row)
    current=_resolve.default_map(new_row,config,strict=True,names=list(old_values))
    return {key:{"before":value,"after":current.get(key.lower())} for key,value in old_values.items() if current.get(key.lower())!=value}
def raw_text(path):
    try:return _raw_text(path)
    except Exception:return None
def _raw_text(path):
    if _doc_store.active(path):
        found=_doc_store.get_raw(_doc_store.rel_name(path))
        return found[0] if found else None
    if not os.path.isfile(path):return None
    with open(path,"r",encoding="utf-8") as handle:return handle.read()
def _workspace(workspace_id):return _norm(workspace_id) or _target_profiles.active_profile_id()
def _documents(workspace_id):
    targets_path=_target_profiles.profile_targets_json_path(workspace_id)
    values_path=_target_profiles.profile_target_values_path(workspace_id)
    return (("Targets.json",targets_path),("target_values.json",values_path))
def ensure_backup(workspace_id,documents=None):
    workspace=_workspace(workspace_id)
    supplied=documents if isinstance(documents,dict) else {}
    try:
        documents=[(name,supplied[name] if supplied.get(name) is not None else _raw_text(path)) for name,path in _documents(workspace)]
        with _common_db.connection(_common_db.db_path(),timeout=5) as con:
            _common_db.ensure_schema(con)
            for name,text in documents:
                if text is None:continue
                con.execute(f"INSERT OR IGNORE INTO {BACKUP_TABLE}(workspace_id,doc_name,data,created_at) VALUES(?,?,?,?)",(workspace,name,text,_now()))
            con.commit()
            stored=con.execute(f"SELECT doc_name FROM {BACKUP_TABLE} WHERE workspace_id=?",(workspace,)).fetchall()
        return any(row[0]=="Targets.json" for row in stored) or all(text is None for name,text in documents if name=="Targets.json")
    except Exception as error:
        _LOG.info(f"[!] Targets backup before the 2.0.2 upgrade failed for {workspace} ({error})")
        return False
def drop_backup(workspace_id):
    workspace=_norm(workspace_id)
    if not workspace:return 0
    try:
        with _common_db.connection(_common_db.db_path(),timeout=5) as con:
            _common_db.ensure_schema(con)
            removed=con.execute(f"DELETE FROM {BACKUP_TABLE} WHERE workspace_id=?",(workspace,)).rowcount
            con.commit()
            return removed
    except Exception as error:
        _LOG.info(f"[!] Targets backup of the deleted workspace {workspace} was not removed ({error})")
        return 0
def has_backup(workspace_id):
    try:
        with _common_db.connection(_common_db.db_path(),timeout=5) as con:
            _common_db.ensure_schema(con)
            return con.execute(f"SELECT 1 FROM {BACKUP_TABLE} WHERE workspace_id=? AND doc_name='Targets.json'",(_workspace(workspace_id),)).fetchone() is not None
    except Exception:return False
def restore_backup(workspace_id):
    from Cores import recycle_bin as _recycle_bin
    from Cores.Services import targets_service as _targets_service
    workspace=_workspace(workspace_id)
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        stored={row[0]:row[1] for row in con.execute(f"SELECT doc_name,data FROM {BACKUP_TABLE} WHERE workspace_id=?",(workspace,)).fetchall()}
    if "Targets.json" not in stored:raise ValueError("There is no copy of this workspace from before 2.0.2.")
    try:old_rows=json.loads(stored["Targets.json"])
    except ValueError:raise ValueError("The copy from before 2.0.2 cannot be read.") from None
    if not isinstance(old_rows,list):raise ValueError("The copy from before 2.0.2 cannot be read.")
    old_values=None
    if "target_values.json" in stored:
        try:old_values=json.loads(stored["target_values.json"])
        except ValueError:old_values=None
    documents=dict(_documents(workspace))
    with _targets_service.workspace_lock(workspace):
        current=_resolve._read_doc(documents["Targets.json"],[])
        recycled=0
        for item in current if isinstance(current,list) else []:
            if not isinstance(item,dict) or not _norm(item.get("name")):continue
            ok,message=_recycle_bin.put_entry(_recycle_bin.TYPE_TARGET,_norm(item.get("name")),{"target":item,"profile_id":workspace,"notes":[]},source="Targets restore",entity_key=_norm(item.get("id")))
            if not ok:raise ValueError(f"Recycle Bin failed: {message}")
            recycled+=1
        if not _targets_service._write_json(documents["Targets.json"],old_rows):raise ValueError("The targets could not be written.")
        if old_values is not None and not _targets_service._write_json(documents["target_values.json"],old_values):raise ValueError("The elements could not be written.")
    return {"restored":len([item for item in old_rows if isinstance(item,dict)]),"recycled":recycled,"workspace_id":workspace}
