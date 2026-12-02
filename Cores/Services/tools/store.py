import copy,json,os,re,threading
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores.Services.tools import catalog as _catalog
from Cores.Services.tools import launch as _launch
from Cores.Services.tools import model as _model
DOC_NAME="tools.json"
EXPORT_FORMAT="loya-tools-export"
EXPORT_VERSION=1
READ_ONLY_MESSAGE="This tool library was saved by a newer LOYA NG. Update LOYA NG to change it."
CONFLICT_MESSAGE="conflict: This tool changed. Reload the page."
MISSING_MESSAGE="This tool no longer exists. Reload the page."
BUILTIN_LOCKED=("id","source","schema")
OVERRIDE_META=("favorite","hotkey","revision","updated_at","created_at","integration")
ADD_DETECTED_MAX=200
PUBLIC_KEYS=("id","name","alias","kind","category","description","favorite","installed","available","needs_root","terminal_mode","builtin")
_LOCK=threading.RLock()
def path():return os.path.join(_common_db.data_dir(),DOC_NAME)
def _read_file(file_path):
    try:
        with open(file_path,"r",encoding="utf-8") as handle:return json.load(handle)
    except Exception:return None
def _read():
    file_path=path()
    data=_doc_store.read_json(file_path,None) if _doc_store.active(file_path) else _read_file(file_path)
    return _model.migrate(data)
def load():return _read()[0]
def is_read_only():return _read()[1]
def _write(library):
    library["format"]=_model.LIBRARY_FORMAT
    library["version"]=_model.LIBRARY_VERSION
    library["catalog_version"]=_catalog.CATALOG_VERSION
    library["revision"]=int(library.get("revision") or 0)+1
    library["updated_at"]=_model.now()
    file_path=path()
    if _doc_store.active(file_path):ok=_doc_store.write_json(file_path,library)
    else:
        temporary="%s.%d.%d.tmp"%(file_path,os.getpid(),threading.get_ident())
        try:
            os.makedirs(os.path.dirname(file_path),exist_ok=True)
            with open(temporary,"w",encoding="utf-8") as handle:json.dump(library,handle,ensure_ascii=False,indent=2)
            os.replace(temporary,file_path);ok=True
        except Exception:
            ok=False
            try:
                if os.path.isfile(temporary):os.remove(temporary)
            except Exception:pass
    if not ok:raise ValueError("The tool library could not be saved.")
def _writable():
    library,read_only=_read()
    if read_only:raise ValueError(READ_ONLY_MESSAGE)
    return library
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,str(detail)[:600],success)
    except Exception:pass
def _errors_message(errors):return "Some fields need attention. errors: "+json.dumps([{"field":error["field"],"message":error["message"]} for error in errors],ensure_ascii=False)
def _entries(library):
    entries=[]
    defaults=_catalog.builtin_tools()
    builtin_ids={default["id"] for default in defaults}
    for default in defaults:
        override=library["builtin"].get(default["id"]) or {}
        record=copy.deepcopy(default)
        for key,value in override.items():
            if key not in BUILTIN_LOCKED:record[key]=copy.deepcopy(value)
        entries.append({"record":record,"override":override,"default":default})
    for record in library["tools"]:
        tool_id=record.get("id")
        if isinstance(tool_id,str) and tool_id and tool_id not in builtin_ids:entries.append({"record":record,"override":None,"default":None})
    return entries
def _find(library,tool_id):return next((entry for entry in _entries(library) if entry["record"].get("id")==tool_id),None)
def _require(library,tool_id):
    entry=_find(library,str(tool_id or "").strip())
    if entry is None:raise ValueError(MISSING_MESSAGE)
    return entry
def _installed(record,detection):
    binary=str(record.get("binary") or "")
    if record.get("target")!="kali" or record.get("distro") or not _model.BINARY_NAME_RX.match(binary) or not isinstance(detection,dict):return None
    if binary in (detection.get("binaries") or {}):return True
    if binary in (detection.get("missing") or []):return False
    return None
def _view(entry,library,environment_state,windows_shell):
    record=entry["record"]
    view=copy.deepcopy(record)
    builtin=entry["default"] is not None
    view["builtin"]=builtin
    view["modified"]=builtin and any(key not in OVERRIDE_META for key in entry["override"])
    view["hidden"]=builtin and record.get("id") in library["hidden"]
    view["installed"]=_installed(record,library["detection"])
    view["install_command"]=_launch.install_command(view)
    view["shell_id"]=_launch.kali_shell_id(record,environment_state) if record.get("target")=="kali" else windows_shell
    error=_launch.availability(view,environment_state)
    if error is not None and error.code=="needs_root_gui" and error.confirm:error=None
    view["available"]=error is None
    view["unavailable_reason"]=error.message if error else ""
    return view
def _views(library,include_hidden,environment_state=None,entries=None):
    environment_state=environment_state or _launch.environment()
    entries=_entries(library) if entries is None else entries
    windows_shell=_launch.default_windows_shell() if any(entry["record"].get("target")=="windows" for entry in entries) else ""
    views_out=[]
    for entry in entries:
        view=_view(entry,library,environment_state,windows_shell)
        if view["hidden"] and not include_hidden:continue
        views_out.append(view)
    return views_out
def views(include_hidden=False):return _views(load(),include_hidden)
def overview():
    library,read_only=_read()
    environment_state=_launch.environment()
    return {"version":library.get("version"),"read_only":read_only,"settings":dict(library["settings"]),"categories":[{"id":category[0],"label":category[1],"icon":category[2]} for category in _model.CATEGORIES],"icons":list(_model.TOOL_ICONS),"tools":_views(library,True,environment_state),"environment":environment_state}
def get(tool_id):
    library=load()
    entry=_require(library,tool_id)
    return _views(library,True,entries=[entry])[0]
def by_alias(alias):
    wanted=str(alias or "").strip().lower().lstrip("@")
    if not wanted:return None
    library=load()
    entry=next((entry for entry in _entries(library) if str(entry["record"].get("alias") or "").lower()==wanted and entry["record"].get("id") not in library["hidden"]),None)
    return _views(library,True,entries=[entry])[0] if entry else None
def _unique_errors(library,record):
    others=[entry["record"] for entry in _entries(library) if entry["record"].get("id")!=record.get("id")]
    return [{"field":problem["field"],"message":problem["message"]} for problem in _model.check_unique(others+[record]) if problem["id"]==record.get("id")]
def _override_of(default,record):
    override={}
    for key,value in record.items():
        if key in BUILTIN_LOCKED or key=="created_at":continue
        if key in ("revision","updated_at") or key not in default or default[key]!=value:override[key]=copy.deepcopy(value)
    return override
def _put(library,entry,record):
    previous=entry["record"].get("revision") if entry else 0
    record["revision"]=(previous if isinstance(previous,int) and not isinstance(previous,bool) else 0)+1
    record["updated_at"]=_model.now()
    if entry and entry["default"] is not None:
        library["builtin"][record["id"]]=_override_of(entry["default"],record)
        return
    if entry:library["tools"]=[record if item.get("id")==record["id"] else item for item in library["tools"]]
    else:library["tools"].append(record)
def _revision(value):
    if isinstance(value,bool):raise ValueError("The revision is not valid.")
    try:return int(value)
    except (TypeError,ValueError):raise ValueError("The revision is not valid.")
def save(raw,revision=None):
    if not isinstance(raw,dict):raise ValueError("The tool is not valid.")
    with _LOCK:
        library=_writable()
        tool_id=str(raw.get("id") or "").strip()
        platform=_launch.platform()
        if tool_id:
            entry=_require(library,tool_id)
            if revision is not None and _revision(revision)!=entry["record"].get("revision"):raise ValueError(CONFLICT_MESSAGE)
            record,errors=_model.normalize_record(raw,entry["record"],platform)
        else:
            entry=None
            incoming={key:value for key,value in raw.items() if key not in _model.PROTECTED_KEYS}
            incoming["source"]="user"
            record,errors=_model.normalize_record(incoming,None,platform)
        errors=errors+_unique_errors(library,record)
        if errors:raise ValueError(_errors_message(errors))
        _put(library,entry,record)
        _write(library)
    _audit("tool_saved","%s: %s"%(record["alias"],record["name"]))
    return get(record["id"])
def _mutate(tool_id,change,event="tool_saved"):
    with _LOCK:
        library=_writable()
        entry=_require(library,tool_id)
        record=copy.deepcopy(entry["record"])
        change(record,entry)
        errors=_unique_errors(library,record)
        if errors:raise ValueError(_errors_message(errors))
        _put(library,entry,record)
        _write(library)
    _audit(event,"%s: %s"%(record.get("alias"),record.get("name")))
    return get(record["id"])
def delete(tool_id):
    with _LOCK:
        library=_writable()
        entry=_require(library,tool_id)
        record=entry["record"]
        if entry["default"] is not None:
            if record["id"] not in library["hidden"]:
                library["hidden"].append(record["id"])
                _write(library)
            result={"deleted":False,"recycled":False,"hidden":True}
        else:
            from Cores import recycle_bin as _recycle_bin
            ok,detail=_recycle_bin.put_entry(_recycle_bin.TYPE_TOOL,record.get("name") or record["id"],{"tool":record},source="Tools",entity_key=record["id"])
            if not ok:raise ValueError("The tool could not be moved to the Recycle Bin: %s"%detail)
            library["tools"]=[item for item in library["tools"] if item.get("id")!=record["id"]]
            _write(library)
            result={"deleted":True,"recycled":True,"hidden":False}
    _audit("tool_deleted","%s: %s%s"%(record.get("alias"),record.get("name")," (hidden)" if result["hidden"] else ""))
    return result
def set_hidden(tool_id,hidden):
    with _LOCK:
        library=_writable()
        entry=_require(library,tool_id)
        if entry["default"] is None:raise ValueError("Only built-in tools can be hidden. Delete your own tools instead.")
        tool_id=entry["record"]["id"]
        if hidden and tool_id not in library["hidden"]:library["hidden"].append(tool_id)
        elif not hidden and tool_id in library["hidden"]:library["hidden"].remove(tool_id)
        else:return get(tool_id)
        _write(library)
    return get(tool_id)
def reset_builtin(tool_id):
    def change(record,entry):
        if entry["default"] is None:raise ValueError("Only built-in tools can be reset to their default.")
        kept={key:record.get(key) for key in ("favorite","hotkey","integration")}
        record.clear();record.update(copy.deepcopy(entry["default"]));record.update(kept)
    return _mutate(tool_id,change)
def set_favorite(tool_id,favorite):
    def change(record,_entry):record["favorite"]=bool(favorite)
    return _mutate(tool_id,change)
def set_hotkey(tool_id,combo):
    try:hotkey=_model.normalize_hotkey(combo)
    except ValueError as error:raise ValueError(_errors_message([{"field":"hotkey","message":str(error)}]))
    def change(record,_entry):record["hotkey"]=hotkey
    return _mutate(tool_id,change)
def _taken_aliases(library):return {str(entry["record"].get("alias") or "").lower() for entry in _entries(library)}
def _next_alias(base,taken):
    base=base if _model.ALIAS_RX.match(base) else "tool"
    if base not in taken and base not in _model.RESERVED_ALIASES:return base
    number=2
    while True:
        suffix="-%d"%number
        candidate=base[:32-len(suffix)]+suffix
        if candidate not in taken:return candidate
        number+=1
def _alias_from_binary(binary):
    alias=re.sub(r"[^a-z0-9_.-]","-",str(binary or "").lower())
    alias=re.sub(r"^[^a-z0-9]+","",alias)[:32]
    return alias or "tool"
def duplicate(tool_id):
    with _LOCK:
        library=_writable()
        entry=_require(library,tool_id)
        raw={key:copy.deepcopy(value) for key,value in entry["record"].items() if key not in _model.PROTECTED_KEYS}
        raw.update({"source":"user","hotkey":"","favorite":False,"integration":None,"name":(str(entry["record"].get("name") or "Tool")[:53]+" (copy)").strip(),"alias":_next_alias(str(entry["record"].get("alias") or ""),_taken_aliases(library))})
        record,errors=_model.normalize_record(raw,None,_launch.platform())
        errors=errors+_unique_errors(library,record)
        if errors:raise ValueError(_errors_message(errors))
        _put(library,None,record)
        _write(library)
    _audit("tool_saved","%s: %s (duplicate)"%(record["alias"],record["name"]))
    return get(record["id"])
def set_settings(patch):
    with _LOCK:
        library=_writable()
        library["settings"]=_model.normalize_settings(patch,library["settings"])
        _write(library)
        return dict(library["settings"])
def detect_binaries():
    library=load()
    names=[]
    for entry in _entries(library):
        record=entry["record"]
        binary=str(record.get("binary") or "")
        if record.get("target")!="kali" or not _model.BINARY_NAME_RX.match(binary) or binary in names:continue
        if entry["default"] is not None or record.get("source") in ("user","detected"):names.append(binary)
    return names
def _known_binaries(library):
    known=set()
    for entry in _entries(library):
        binary=str(entry["record"].get("binary") or "")
        if binary:known.update((binary,binary.rsplit("/",1)[-1]))
    return known
def record_detection(result):
    checked=[name for name in result.get("checked") or [] if isinstance(name,str) and _model.BINARY_NAME_RX.match(name)]
    found={name:found_path for name,found_path in (result.get("binaries") or {}).items() if isinstance(name,str) and _model.BINARY_NAME_RX.match(name) and isinstance(found_path,str)}
    detection={"checked_at":str(result.get("checked_at") or _model.now()),"platform":str(result.get("platform") or _launch.platform()),"binaries":found,"missing":[name for name in checked if name not in found]}
    with _LOCK:
        library,read_only=_read()
        library["detection"]=detection
        if not read_only:_write(library)
        all_views=_views(library,True)
        known=_known_binaries(library)
    menu=[item for item in result.get("menu") or [] if isinstance(item,dict) and item.get("binary") not in known]
    return {"platform":detection["platform"],"available":True,"reason":"","checked_at":detection["checked_at"],"installed":[view["id"] for view in all_views if view["installed"] is True],"missing":[view["id"] for view in all_views if view["installed"] is False],"menu":menu}
def add_detected(items):
    if not isinstance(items,list):raise ValueError("Choose the tools to add.")
    added=[]
    with _LOCK:
        library=_writable()
        known=_known_binaries(library)
        taken=_taken_aliases(library)
        platform=_launch.platform()
        for item in items[:ADD_DETECTED_MAX]:
            if not isinstance(item,dict):continue
            binary=str(item.get("binary") or "").strip()
            if not _model.BINARY_NAME_RX.match(binary) or binary in known:continue
            kind=item.get("kind") if item.get("kind") in _model.KINDS else "cli"
            category=item.get("category") if item.get("category") in _model.CATEGORY_IDS else "other"
            name=_model.CONTROL_RX.sub("",str(item.get("name") or "")).strip()[:_model.NAME_MAX] or binary[:_model.NAME_MAX]
            raw={"source":"detected","name":name,"alias":_next_alias(_alias_from_binary(binary),taken),"kind":kind,"target":"kali","binary":binary,"package":"","arguments":"","terminal_mode":"line","category":category,"icon":_model.CATEGORY_ICONS[category],"description":"Found in the Kali menu."}
            record,errors=_model.normalize_record(raw,None,platform)
            if errors:continue
            _put(library,None,record)
            known.add(binary);taken.add(record["alias"]);added.append(record["id"])
        if added:_write(library)
    if added:_audit("tool_saved","%d detected tools added"%len(added))
    library=load()
    wanted=[entry for entry in _entries(library) if entry["record"].get("id") in added]
    return {"added":len(added),"tools":_views(library,True,entries=wanted) if wanted else []}
def export_payload():
    library=load()
    builtin_ids=_catalog.builtin_ids()
    return {"format":EXPORT_FORMAT,"version":EXPORT_VERSION,"exported_at":_model.now(),"tools":[copy.deepcopy(record) for record in library["tools"] if record.get("source") in ("user","detected")],"builtin":{tool_id:copy.deepcopy(override) for tool_id,override in library["builtin"].items() if tool_id in builtin_ids},"hidden":[tool_id for tool_id in library["hidden"] if tool_id in builtin_ids]}
def _import_plan(library,data):
    if not isinstance(data,dict) or data.get("format") not in (EXPORT_FORMAT,_model.LIBRARY_FORMAT):raise ValueError("This is not a LOYA tool library file.")
    version=data.get("version")
    if not isinstance(version,int) or isinstance(version,bool) or version<1:raise ValueError("This tool library file has no valid version.")
    if version>EXPORT_VERSION:raise ValueError("This file was saved by a newer LOYA NG. Update LOYA NG to import it.")
    platform=_launch.platform()
    entries=_entries(library)
    ids={entry["record"].get("id") for entry in entries}
    aliases={entry["record"].get("id"):str(entry["record"].get("alias") or "").lower() for entry in entries}
    hotkeys={entry["record"].get("id"):str(entry["record"].get("hotkey") or "") for entry in entries}
    added=[];overrides={};skipped=[];counts={"alias_changes":0,"hotkeys_dropped":0}
    def settle(record):
        taken={alias for tool_id,alias in aliases.items() if tool_id!=record["id"]}
        if record["alias"] in taken:
            record["alias"]=_next_alias(record["alias"],taken);counts["alias_changes"]+=1
        used={hotkey for tool_id,hotkey in hotkeys.items() if tool_id!=record["id"] and hotkey}
        if record["hotkey"] and record["hotkey"] in used:
            record["hotkey"]="";counts["hotkeys_dropped"]+=1
        aliases[record["id"]]=record["alias"];hotkeys[record["id"]]=record["hotkey"]
    tools=data.get("tools") if isinstance(data.get("tools"),list) else []
    for raw in tools:
        if not isinstance(raw,dict):
            skipped.append({"name":"","reason":"This entry is not a tool."});continue
        name=str(raw.get("name") or "")[:_model.NAME_MAX]
        if raw.get("source","user") not in ("user","detected"):
            skipped.append({"name":name,"reason":"Only your own and detected tools can be imported."});continue
        record,errors=_model.normalize_record(raw,None,platform)
        if errors:
            skipped.append({"name":name,"reason":errors[0]["message"]});continue
        if record["id"] in ids:
            skipped.append({"name":name,"reason":"This tool is already in your library."});continue
        ids.add(record["id"])
        settle(record)
        added.append(record)
    by_id={entry["record"].get("id"):entry for entry in entries if entry["default"] is not None}
    builtin=data.get("builtin") if isinstance(data.get("builtin"),dict) else {}
    for tool_id,override in builtin.items():
        entry=by_id.get(tool_id)
        if entry is None or not isinstance(override,dict):continue
        changes={key:value for key,value in override.items() if key not in _model.PROTECTED_KEYS}
        record,errors=_model.normalize_record(changes,entry["record"],platform)
        if errors:
            skipped.append({"name":entry["record"].get("name"),"reason":errors[0]["message"]});continue
        settle(record)
        overrides[tool_id]=record
    hidden=[tool_id for tool_id in (data.get("hidden") if isinstance(data.get("hidden"),list) else []) if tool_id in by_id]
    return {"added":added,"overrides":overrides,"hidden":hidden,"skipped":skipped,"alias_changes":counts["alias_changes"],"hotkeys_dropped":counts["hotkeys_dropped"]}
def import_preview(data):
    plan=_import_plan(load(),data)
    return {"count":len(plan["added"]),"builtin_changes":len(plan["overrides"]),"hidden":len(plan["hidden"]),"skipped":plan["skipped"],"alias_changes":plan["alias_changes"],"hotkeys_dropped":plan["hotkeys_dropped"]}
def import_apply(data):
    with _LOCK:
        library=_writable()
        plan=_import_plan(library,data)
        for record in plan["added"]:_put(library,None,record)
        for tool_id,record in plan["overrides"].items():_put(library,_find(library,tool_id),record)
        new_hidden=[tool_id for tool_id in plan["hidden"] if tool_id not in library["hidden"]]
        library["hidden"].extend(new_hidden)
        if plan["added"] or plan["overrides"] or new_hidden:_write(library)
    _audit("tool_import","%d tools added, %d built-in tools changed"%(len(plan["added"]),len(plan["overrides"])))
    return {"added":len(plan["added"])}
def restore_from_bin(payload):
    raw=payload.get("tool") if isinstance(payload,dict) else None
    if not isinstance(raw,dict) or raw.get("source") not in ("user","detected"):raise ValueError("Recycle Bin tool payload is invalid.")
    with _LOCK:
        library=_writable()
        record,errors=_model.normalize_record(raw,None,None)
        if errors:raise ValueError("Recycle Bin tool payload is invalid: %s"%errors[0]["message"])
        entries=_entries(library)
        if record["id"] in {entry["record"].get("id") for entry in entries}:record["id"]=_model.new_id()
        record["alias"]=_next_alias(record["alias"],{str(entry["record"].get("alias") or "").lower() for entry in entries})
        if record["hotkey"] and record["hotkey"] in {entry["record"].get("hotkey") for entry in entries}:record["hotkey"]=""
        stored_revision=record["revision"]
        _put(library,None,record)
        record["revision"]=stored_revision+1
        _write(library)
    _audit("tool_saved","%s: %s (restored)"%(record["alias"],record["name"]))
    return get(record["id"])
def public_list():
    return [{key:view.get(key) for key in PUBLIC_KEYS} for view in views(False)]
