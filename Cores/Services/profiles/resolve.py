import hashlib,json,os
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores import secret_keys as _secret_keys
from Cores import target_profiles as _target_profiles
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import values as _values
EACH_MAX=64
SECRET_MASK=_model.MASK
STATES=("missing","single","default","choose")
_PROTOCOL_ORDER={"tcp":0,"udp":1,"sctp":2}
def _norm(value):return (str(value) if value is not None else "").strip()
def candidate_id(origin,path,record_id,key):return "c_"+hashlib.sha256(f"{origin}|{path}|{record_id}|{key}".encode("utf-8")).hexdigest()[:12]
def _entries(stored):
    if isinstance(stored,list):return [item for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return [stored]
    return []
def _feed_groups(feeds):
    singles=[];records=[];ports=[];loot=[]
    for feed in feeds or []:
        text=_norm(feed)
        if text=="ports":ports.append(text)
        elif text.startswith("loot:"):loot.append(text[5:])
        else:
            base,_question,condition=text.partition("?")
            spec=_catalog.field(base)
            if not spec:continue
            filter_field,_equals,option=condition.partition("=")
            (records if spec.get("repeatable") else singles).append((spec,filter_field,option))
    return singles,records,ports,loot
def _title(section,record):
    entries=_entries((record.get("fields") or {}).get(section.get("title_field")))
    return _norm(entries[0].get("value")) if entries else ""
def _base(definition,value,origin,path,record_id,key,entry=None):
    entry=entry or {}
    return {"id":candidate_id(origin,path,record_id,key),"value":value,"display":SECRET_MASK if definition.get("secret") else value,"origin":origin,"path":path,"record_id":record_id,"record_title":"","host_id":"","source":_norm(entry.get("source")),"added_at":_norm(entry.get("added_at")),"is_default":False,"secret":bool(definition.get("secret"))}
def _loot_display(item,kind):
    username=_norm(item.get("username"))
    label=_norm(item.get("kind_label")) or kind
    return f"{username} ({label.lower()})" if username else label
def _loot_matches(item,kind):
    hash_feed=_element_config.LOOT_HASH_FEEDS.get(kind)
    if not hash_feed:return item.get("kind")==kind
    mode,names=hash_feed
    if item.get("kind")!="hash":return False
    try:
        if item.get("hashcat_mode") is not None and int(item.get("hashcat_mode"))==mode:return True
    except (TypeError,ValueError):pass
    return _norm(item.get("hash_type")).lower() in names
def _element_candidates(row,definition,loot_rows):
    value_type=definition["value_type"]
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    out=[];index={}
    def push(candidate,key):
        found=index.get(key)
        if found is not None:
            found.setdefault("also_in",[]).append({"origin":candidate["origin"],"path":candidate["path"],"record_id":candidate["record_id"]})
            return
        index[key]=candidate;out.append(candidate)
    singles,records,ports,loot=_feed_groups(definition.get("feeds"))
    if row:
        for spec,_filter_field,_option in singles:
            for entry in _entries((profile.get("fields") or {}).get(spec["path"])):
                value=_norm(entry.get("value"))
                if not value:continue
                key=_values.dedupe_key(value_type,value)
                push(_base(definition,value,"field",spec["path"],"",key,entry),key)
        for spec,filter_field,option in records:
            section=_catalog.section(spec["section"])
            for record in (profile.get("records") or {}).get(spec["section"]) or []:
                if not isinstance(record,dict):continue
                fields=record.get("fields") or {}
                if filter_field:
                    chosen=_entries(fields.get(filter_field))
                    if not chosen or _norm(chosen[0].get("value"))!=option:continue
                title=_title(section,record)
                for entry in _entries(fields.get(spec["id"])):
                    value=_norm(entry.get("value"))
                    if not value:continue
                    key=_values.dedupe_key(value_type,value)
                    candidate=_base(definition,value,"record",spec["path"],record.get("id",""),key,entry)
                    candidate["record_title"]=title
                    if spec["section"]=="hosts":candidate["host_id"]=record.get("id","")
                    if title and title!=value:candidate["display"]=f"{candidate['display']} ({title})"
                    push(candidate,key)
        if ports:
            wanted=set(definition.get("port_statuses") or ["open"])
            entries=[entry for entry in profile.get("ports") or [] if isinstance(entry,dict) and entry.get("status") in wanted]
            entries.sort(key=lambda entry:(int(entry.get("port") or 0),_PROTOCOL_ORDER.get(entry.get("protocol"),9)))
            for entry in entries:
                value=str(entry.get("port"))
                key=_values.dedupe_key("port",value)
                candidate=_base(definition,value,"port","ports","",key,entry)
                candidate["id"]=_norm(entry.get("id")) or candidate["id"]
                candidate["host_id"]=_norm(entry.get("host_id"))
                display=f"{value}/{entry.get('protocol','tcp')}"
                if _norm(entry.get("service")):display+=" "+_norm(entry.get("service"))
                if _norm(entry.get("host_address")):display+=" on "+_norm(entry.get("host_address"))
                candidate["display"]=display
                push(candidate,key)
        for kind in loot:
            for item in loot_rows or []:
                if not isinstance(item,dict):continue
                if kind=="username":
                    value=_norm(item.get("username"))
                    if not value:continue
                elif not _loot_matches(item,kind) or not _norm(item.get("secret")):continue
                else:value=str(item.get("secret"))
                key=_values.dedupe_key(value_type,value)
                candidate=_base(definition,value,"loot","loot:"+kind,"",key,{"source":item.get("source"),"added_at":item.get("created_at")})
                candidate["id"]="loot:"+str(item.get("id"))
                candidate["display"]=_loot_display(item,kind) if definition.get("secret") or kind!="username" else value
                candidate["secret"]=kind!="username" or bool(definition.get("secret"))
                push(candidate,key)
        lower=definition["lower"]
        for name,stored in (profile.get("element_values") or {}).items():
            if _norm(name).lower()!=lower:continue
            for entry in _entries(stored):
                value=_norm(entry.get("value")) if value_type!="secret" else str(entry.get("value") or "")
                if not value.strip():continue
                key=_values.dedupe_key(value_type,value)
                candidate=_base(definition,value,"direct","element:"+definition["name"],"",key,entry)
                candidate["id"]=candidate_id("direct","element","",key)
                candidate["entry_id"]=entry.get("id","")
                if entry.get("unchecked"):candidate["unchecked"]=True
                push(candidate,key)
    for choice in definition.get("choices") or []:
        value=_norm(choice.get("value"))
        key=_values.dedupe_key(value_type,value)
        candidate=_base(definition,value,"choice","choice","",key)
        candidate["id"]=choice.get("id") or candidate["id"]
        if _norm(choice.get("label")):candidate["display"]=f"{candidate['display']} ({_norm(choice.get('label'))})"
        push(candidate,key)
    return out
def _state_of(definition,candidates,pin_ids):
    own=[candidate for candidate in candidates if candidate["origin"]!="choice"]
    choices=[candidate for candidate in candidates if candidate["origin"]=="choice"]
    if not own:
        if not choices:return "missing",[]
        default_choice=definition.get("default_choice")
        if default_choice and any(candidate["id"]==default_choice for candidate in choices):return "single",[default_choice]
        return "choose",[]
    if len(own)==1:return "single",[item for item in pin_ids if item==own[0]["id"]]
    if pin_ids:return "default",pin_ids
    return "choose",[]
def project_values(project_uid):
    if not _norm(project_uid):return {}
    try:
        from Cores.Services.projects import elements as _project_elements
        return _project_elements.values_for(project_uid)
    except Exception:return {}
def _project_candidate(definition,entry):
    value=str(entry.get("value") or "") if definition["value_type"]=="secret" else _norm(entry.get("value"))
    key=_values.dedupe_key(definition["value_type"],value)
    candidate=_base(definition,value,"project","project",_norm(entry.get("project_uid")),key)
    candidate["secret"]=bool(definition.get("secret") or entry.get("secret"))
    candidate["display"]=SECRET_MASK if candidate["secret"] else value
    candidate["project_uid"]=_norm(entry.get("project_uid"))
    candidate["project_name"]=_norm(entry.get("project_name"))
    return candidate,key
def _with_project(definition,candidates,entry):
    candidate,key=_project_candidate(definition,entry)
    kept=[]
    for other in candidates:
        if other["origin"]!="choice" and _values.dedupe_key(definition["value_type"],other["value"])==key:candidate.setdefault("also_in",[]).append({"origin":other["origin"],"path":other["path"],"record_id":other["record_id"]})
        else:kept.append(other)
    return [candidate]+kept,candidate
def _element_state(row,definition,loot_rows,project_entries=None):
    candidates=_element_candidates(row,definition,loot_rows)
    project_entry=(project_entries or {}).get(definition["lower"])
    project_candidate=None
    if project_entry and _norm(project_entry.get("value")):candidates,project_candidate=_with_project(definition,candidates,project_entry)
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    pin=(profile.get("defaults") or {}).get(definition["lower"])
    own_ids={candidate["id"] for candidate in candidates if candidate["origin"]!="choice"}
    pin_ids=[item for item in (pin.get("ids") if isinstance(pin,dict) else []) or [] if item in own_ids]
    if project_candidate is not None:pin_ids=[project_candidate["id"]]
    if not definition.get("multi"):pin_ids=pin_ids[:1]
    state,default_ids=_state_of(definition,candidates,pin_ids)
    for candidate in candidates:candidate["is_default"]=candidate["id"] in default_ids
    return {"name":definition["name"],"lower":definition["lower"],"builtin_id":definition.get("builtin_id",""),"value_type":definition["value_type"],"multi":bool(definition.get("multi")),"multi_mode":definition.get("multi_mode","each"),"separator":definition.get("separator"," "),"secret":bool(definition.get("secret")),"collect_choices":bool(definition.get("collect_choices")),"state":state,"default_ids":default_ids,"pin_by":pin.get("by","") if isinstance(pin,dict) and pin_ids else "","candidates":candidates}
def candidates(row,element_names,config=None,loot_rows=None,project_entries=None):
    config=config if config is not None else _element_config.load()
    out={}
    for name in element_names or []:
        definition=_element_config.element_from(config,name)
        if definition is None or definition["lower"] in out:continue
        out[definition["lower"]]=_element_state(row,definition,loot_rows,project_entries)
    return out
def default_value(state):
    candidates=state.get("candidates") or []
    own=[candidate for candidate in candidates if candidate["origin"]!="choice"]
    if state.get("state")=="single":
        if own:return str(own[0]["value"])
        chosen=[candidate for candidate in candidates if candidate["id"] in (state.get("default_ids") or [])] or candidates
        return str(chosen[0]["value"]) if chosen else None
    if state.get("state")=="default":
        by_id={candidate["id"]:candidate for candidate in own}
        chosen=[by_id[item] for item in state.get("default_ids") or [] if item in by_id]
        if not chosen:return None
        if state.get("multi") and state.get("multi_mode")=="join":return state.get("separator"," ").join(str(candidate["value"]) for candidate in chosen)
        return str(chosen[0]["value"])
    if state.get("state")=="choose":
        pool=own or candidates
        if state.get("multi") and state.get("multi_mode")=="join" and own:return state.get("separator"," ").join(str(candidate["value"]) for candidate in own)
        return str(pool[0]["value"]) if pool else None
    return None
def _all_names(row,config,extra=()):
    names=[definition["name"] for definition in (config.get("elements") or {}).values()]
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    names.extend(profile.get("element_values") or {})
    names.extend(extra or ())
    return names
def default_map(row,config,strict=True,names=None):
    config=config if config is not None else _element_config.load()
    out={}
    for lower,state in candidates(row,_all_names(row,config) if names is None else names,config).items():
        if state["state"] in ("single","default") or (not strict and state["state"]=="choose"):
            value=default_value(state)
            if value is not None and value.strip():out[lower]=value
    return out
def _selection_for(selections,lower):
    for name,value in (selections or {}).items():
        if _norm(name).lower()==lower:return value
    return None
def _choose_message(state):
    shown=[]
    hidden=bool(state.get("secret")) or _secret_keys.is_secret_key(state.get("name")) or _secret_keys.is_secret_key(state.get("lower"))
    for candidate in state.get("candidates") or []:
        if candidate.get("secret"):shown.append(f"{candidate['id']} ({candidate['display']})")
        elif hidden:shown.append(f"{candidate['id']} ({SECRET_MASK})")
        else:shown.append(str(candidate["value"]))
        if len(shown)>=10:break
    name=state["name"]
    return f"Choose a value for {{{name}}}: pass values={{\"{name}\": ...}}. Candidates: "+", ".join(shown)
def _pick(state,selection,errors,new_values):
    candidates=state.get("candidates") or []
    by_id={candidate["id"]:candidate for candidate in candidates}
    name=state["name"]
    mode=state.get("multi_mode","each")
    picked=[]
    def literal(raw):
        text=_norm(raw) if state["value_type"]!="secret" else str(raw if raw is not None else "")
        if not text.strip():return
        key=_values.dedupe_key(state["value_type"],text)
        match=next((candidate for candidate in candidates if _values.dedupe_key(state["value_type"],candidate["value"])==key),None)
        if match is not None:
            picked.append(str(match["value"]));return
        value,error=_values.normalize_element(state["value_type"],text)
        if error:
            errors.append(f"{{{name}}}: {error}.");return
        picked.append(str(value));new_values.append({"element":name,"value":str(value)})
    def reference(ref):
        candidate=by_id.get(_norm(ref))
        if candidate is None:errors.append(f"{{{name}}}: unknown value reference {_norm(ref)}.")
        else:picked.append(str(candidate["value"]))
    if isinstance(selection,dict):
        if selection.get("mode") in ("join","each"):mode=selection["mode"]
        refs=[]
        if selection.get("ref"):refs.append(selection["ref"])
        refs.extend(selection.get("refs") or [])
        refs.extend(selection.get("ids") or [])
        for ref in refs:reference(ref)
        for raw in selection.get("values") or ([] if "value" not in selection else [selection["value"]]):
            if raw in [candidate["value"] for candidate in candidates if candidate["id"] in refs]:continue
            literal(raw)
    elif isinstance(selection,(list,tuple)):
        for raw in selection:literal(raw)
    else:literal(selection)
    unique=list(dict.fromkeys(picked))
    if len(unique)>1 and not state.get("multi"):
        errors.append(f"{{{name}}} takes one value.");unique=unique[:1]
    return unique,mode
def selection_map(element_states,selections,strict=False):
    states=list(element_states.values()) if isinstance(element_states,dict) else list(element_states or [])
    out={"map":{},"each":None,"errors":[],"new_values":[]}
    for state in states:
        lower=state["lower"]
        selection=_selection_for(selections,lower)
        if selection is None:
            if state["state"] in ("single","default"):
                value=default_value(state)
                if value is not None and value.strip():out["map"][lower]=value
            elif state["state"]=="choose" and strict:out["errors"].append(_choose_message(state))
            continue
        values,mode=_pick(state,selection,out["errors"],out["new_values"])
        if not values:continue
        if len(values)>1 and mode=="each":
            if out["each"] is not None:
                out["errors"].append("Only one element can run once per value.");values=values[:1]
            else:
                if len(values)>EACH_MAX:
                    out["errors"].append(f"Run once per value takes at most {EACH_MAX} values.");values=values[:EACH_MAX]
                out["each"]={"element":lower,"values":values}
                out["map"][lower]=values[0];continue
        out["map"][lower]=state.get("separator"," ").join(values) if len(values)>1 else values[0]
    return out
def elements_in_texts(texts):
    from Cores.Services import targets_service as _targets_service
    out=[];seen=set()
    for text in texts if isinstance(texts,(list,tuple)) else [texts]:
        for name in _targets_service._extract_keys_from_text(text or ""):
            lower=name.lower()
            if lower in seen:continue
            seen.add(lower);out.append(name)
    return out
def _read_doc(path,default):
    if _doc_store.active(path):return _doc_store.read_json(path,default)
    try:
        if not os.path.isfile(path):return default
        with open(path,"r",encoding="utf-8") as handle:
            data=json.load(handle)
            return data if data is not None else default
    except Exception:return default
def registry_names(workspace_id=None):
    data=_read_doc(_target_profiles.profile_target_values_path(workspace_id),{})
    rows=list(data) if isinstance(data,dict) else [(item.get("key") or item.get("name")) if isinstance(item,dict) else item for item in data] if isinstance(data,list) else []
    return [name for name in (_norm(item) for item in rows) if name]
def workspace_rows(workspace_id=None,config=None):
    from Cores.Services.profiles import migrate as _migrate
    data=_read_doc(_target_profiles.profile_targets_json_path(workspace_id),[])
    rows=[]
    names=None
    for item in data if isinstance(data,list) else []:
        if not isinstance(item,dict) or not _norm(item.get("name")):continue
        if not _migrate.is_current(item):
            if names is None:names=registry_names(workspace_id)
            item,_changed=_migrate.upgrade_row(item,names,config if config is not None else _element_config.load())
        rows.append(item)
    return rows
def _wants_loot(states_or_definitions):
    for definition in states_or_definitions:
        if any(_norm(feed).startswith("loot:") for feed in definition.get("feeds") or []):return True
    return False
def loot_rows(workspace_id,target_id):
    if not _norm(target_id):return []
    try:
        from Cores.Services import loot_service as _loot_service
        return _loot_service.list_loot(workspace_id,target_id,reveal=True)
    except Exception:return []
def _pick_row(rows,target_id):
    if _norm(target_id):return next((row for row in rows if _norm(row.get("id"))==_norm(target_id)),None)
    return next((row for row in rows if _norm(row.get("status")).lower()=="live"),None)
def run_candidates(texts,target_id="",workspace_id=None,project_uid=""):
    workspace=workspace_id or _target_profiles.active_profile_id()
    config=_element_config.load()
    rows=workspace_rows(workspace,config)
    row=_pick_row(rows,target_id)
    if _norm(target_id) and row is None:raise ValueError("That profile is not in the active workspace.")
    text_list=[_norm(text) for text in (texts if isinstance(texts,(list,tuple)) else [texts])]
    names=elements_in_texts(text_list)
    definitions=[_element_config.element_from(config,name) for name in names]
    loot=loot_rows(workspace,row.get("id")) if row and _wants_loot(definitions) else []
    entries=project_values(project_uid)
    states=candidates(row,names,config,loot,entries)
    elements=[]
    for name in names:
        state=dict(states[name.lower()])
        state["name"]=state["name"] if state.get("builtin_id") else name
        state["steps"]=[index+1 for index,text in enumerate(text_list) if name.lower() in {item.lower() for item in elements_in_texts([text])}]
        elements.append(state)
    profiles=[{"target_id":item.get("id",""),"name":item.get("name",""),"live":_norm(item.get("status")).lower()=="live"} for item in rows if not item.get("archived_at")]
    profiles.sort(key=lambda item:(not item["live"],item["name"].lower()))
    summary={"target_id":row.get("id",""),"name":row.get("name",""),"live":_norm(row.get("status")).lower()=="live"} if row else {"target_id":"","name":"","live":False}
    out={"profile":summary,"profiles":profiles,"names":registry_names(workspace),"elements":elements,"needs_card":any(item["state"]=="choose" for item in elements)}
    if _norm(project_uid):out["project"]=next(({"uid":entry["project_uid"],"name":entry["project_name"]} for entry in entries.values()),None)
    return out
class RunContext:
    def __init__(self,target_id=None,selections=None,strict=False,workspace_id=None,project_uid=""):
        self.requested_target_id=_norm(target_id)
        self.project_uid=_norm(project_uid)
        self.selections=dict(selections or {})
        self.strict=bool(strict)
        self.workspace_id=workspace_id
        self.name="";self.target_id="";self.kind="";self.map={};self.names=[];self.choose=[];self.choices={};self.secret_values=[];self.errors=[];self.new_values=[];self.each=None
        self.path="";self.mtime=None;self.mark=None
        self.reload()
    def _workspace(self):return self.workspace_id or _target_profiles.active_profile_id()
    def _mark(self):
        workspace=self._workspace()
        targets_path=_target_profiles.profile_targets_json_path(workspace)
        values_path=_target_profiles.profile_target_values_path(workspace)
        database=_common_db.db_path() or ""
        stats=[]
        for path in (database,database+"-wal"):
            try:
                found=os.stat(path);stats.append((found.st_mtime_ns,found.st_size))
            except OSError:stats.append(None)
        return (workspace,targets_path,_doc_store.signature(targets_path),_doc_store.signature(values_path),_element_config.signature(),tuple(stats))
    def reload(self):
        self.mark=self._mark()
        workspace=self._workspace()
        self.path=_target_profiles.profile_targets_json_path(workspace)
        self.mtime=self.mark[2]
        config=_element_config.load()
        rows=workspace_rows(workspace,config)
        row=_pick_row(rows,self.requested_target_id)
        self.names=registry_names(workspace)
        self.name=_norm(row.get("name")) if row else ""
        self.target_id=_norm(row.get("id")) if row else ""
        self.kind=_norm(row.get("kind")) if row else ""
        entries=project_values(self.project_uid)
        names=_all_names(row,config,list(self.names)+[entry["name"] for entry in entries.values()])
        definitions=[_element_config.element_from(config,name) for name in names]
        loot=loot_rows(workspace,self.target_id) if row and _wants_loot(definitions) else []
        states=candidates(row,names,config,loot,entries)
        result=selection_map(states,self.selections,self.strict)
        self.map=result["map"];self.errors=result["errors"];self.new_values=result["new_values"];self.each=result["each"]
        chosen={_norm(name).lower() for name in self.selections}
        self.choose=[state["name"] for state in states.values() if state["state"]=="choose" and state["lower"] not in chosen and any(candidate["origin"]!="choice" for candidate in state["candidates"])]
        self.choices={state["lower"]:len([candidate for candidate in state["candidates"] if candidate["origin"]!="choice"]) for state in states.values() if state["state"]=="choose" and state["lower"] not in chosen and any(candidate["origin"]!="choice" for candidate in state["candidates"])}
        secrets=[]
        for lower,value in self.map.items():
            state=states.get(lower)
            if (state and state.get("secret")) or _secret_keys.is_secret_key(lower):secrets.append(value)
        for state in states.values():
            for candidate in state["candidates"]:
                if candidate.get("secret") and candidate["origin"]!="choice":secrets.append(str(candidate["value"]))
        self.secret_values=sorted({value for value in secrets if _norm(value)},key=len,reverse=True)
        return self
    def changed(self):return self._mark()!=self.mark
    def live_target_data(self):return {"name":self.name,"map":dict(self.map),"names":list(self.names),"choices":dict(self.choices),"target_id":self.target_id,"kind":self.kind}
