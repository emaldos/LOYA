import copy,json,os,re
from datetime import datetime,timezone
from Cores.Services import targets_service as _targets_svc
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import drafts as _drafts
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import import_log as _import_log
from Cores.Services.profiles import incoming as _incoming
from Cores.Services.profiles import ingest as _ingest
from Cores.Services.profiles import list_import as _list_import
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import resolve as _resolve
from Cores.Services.profiles import transfer as _transfer
from Cores.Services.profiles import values as _values
CONFLICT_MESSAGE="conflict: This profile changed in another window. Reload it."
NOT_FOUND_MESSAGE="That profile is not in the active workspace."
PARSE_TEXT_MAX=5*1024*1024
LOOT_FEED_LABELS={"username":"Usernames","password":"Passwords","hash":"Hashes","nt_hash":"NT hashes","token":"Tokens"}
RUN_TARGETS_MAX=200
LAST_USED_IDS_MAX=64
LAST_USED_ELEMENTS_MAX=200
ASSET_BUILTINS=("ipv4","ipv6","host","domain","subdomain","url","cidr")
ASSET_VALUES_MAX=300
_CANDIDATE_ID_RX=re.compile(r"^[A-Za-z0-9_:.\-]{1,80}$")
def _norm(value):return (str(value) if value is not None else "").strip()
def _lower(value):return _norm(value).lower()
def _bridge():
    from Cores.Bridge import api as _api
    return _api
def errors_message(errors,lead="Some fields need attention."):return lead+" errors: "+json.dumps(errors if isinstance(errors,list) else [],ensure_ascii=False)
def _raise_for(message):
    if message=="conflict":raise ValueError(CONFLICT_MESSAGE)
    if message=="Not found":raise ValueError(NOT_FOUND_MESSAGE)
    if isinstance(message,list):raise ValueError(errors_message(message))
    raise ValueError(_norm(message) or "The profile could not be saved.")
def _separator(value):
    text=value if isinstance(value,str) else " "
    return "\n" if text=="\\n" else text
def _overrides():
    state=_element_config._read_state()
    return {builtin_id for builtin_id,override in state["builtin"].items() if any(key!="name" for key in override)}
def _builtin_default(builtin_id):return next((item for item in _element_config.builtin_definitions() if item["id"]==builtin_id),None)
def element_view(name,config=None):
    config=config if config is not None else _element_config.load()
    definition=_element_config.element_from(config,name)
    if definition is None:raise ValueError("Enter a valid element name.")
    view=copy.deepcopy(definition)
    view["separator"]=_separator(view.get("separator"))
    view["modified"]=bool(definition.get("builtin_id")) and definition["builtin_id"] in _overrides()
    default=_builtin_default(definition.get("builtin_id")) if definition.get("builtin_id") else None
    builtin_values={_values.dedupe_key(definition["value_type"],value) for value in (default or {}).get("choices") or []}
    choices=[dict(choice,builtin=_values.dedupe_key(definition["value_type"],choice["value"]) in builtin_values,hidden=False) for choice in definition.get("choices") or []]
    shown={_values.dedupe_key(definition["value_type"],choice["value"]) for choice in choices}
    for value in (default or {}).get("choices") or []:
        if _values.dedupe_key(definition["value_type"],value) not in shown:choices.append({"id":_element_config.choice_id(definition["value_type"],value),"value":str(value),"label":"","builtin":True,"hidden":True})
    view["choices"]=choices
    return view
def set_element_config(name,patch):
    if not isinstance(patch,dict):raise ValueError("The element settings must be an object.")
    clean={}
    for key,value in patch.items():
        if key=="choices" and isinstance(value,list):
            clean["choices"]=[{"value":item.get("value"),"label":item.get("label") or ""} if isinstance(item,dict) else item for item in value if not (isinstance(item,dict) and item.get("hidden"))]
        elif key=="separator" and isinstance(value,str):clean["separator"]=_separator(value)
        else:clean[key]=value
    if _norm(clean.get("default_choice")):
        wanted=_norm(clean["default_choice"])
        original=next((item for item in patch.get("choices") or [] if isinstance(item,dict) and _norm(item.get("id"))==wanted),None)
        if original is not None:clean["default_choice"]=_norm(original.get("value"))
    _element_config.set_element(name,clean)
    return element_view(name)
def feed_option_rows(value_type):
    out=[]
    for path in _element_config.feed_options(_norm(value_type) or "text"):
        if path=="ports":out.append({"path":path,"label":"Ports","section_label":"Ports and services"});continue
        if path.startswith("loot:"):
            kind=path.split(":",1)[1]
            out.append({"path":path,"label":LOOT_FEED_LABELS.get(kind,kind.title()),"section_label":"Loot"});continue
        spec=_catalog.field(path)
        if not spec:continue
        section=_catalog.section(spec["section"]) or {}
        out.append({"path":path,"label":spec.get("label",spec["id"]),"section_label":section.get("label",spec["section"])})
    return out
def _key_row(name,value,links,last_seen,config,overrides):
    definition=_element_config.element_from(config,name)
    lower=_lower(name)
    seen=last_seen.get(lower)
    return {"key":name,"priority":_targets_svc._clamp_u16(_targets_svc._priority_from(value)),"manual":_targets_svc._manual_from(value),"links":links.get(lower,0),"last_seen":seen.isoformat() if seen else None,"builtin_id":definition.get("builtin_id",""),"value_type":definition["value_type"],"multi":bool(definition.get("multi")),"multi_mode":definition.get("multi_mode","each"),"separator":_separator(definition.get("separator")),"choices_count":len(definition.get("choices") or []),"feeds":list(definition.get("feeds") or []),"hidden":bool(definition.get("hidden")),"modified":bool(definition.get("builtin_id")) and definition["builtin_id"] in overrides,"secret":bool(definition.get("secret"))}
def key_rows(store):
    dbp=_targets_svc._db_path()
    links=_targets_svc._command_links_map(dbp,include_unlinked=True)
    store.sync_manual_flags(links,save=True)
    last_seen=_targets_svc._command_last_seen_map(dbp,include_unlinked=True)
    _targets_svc._save_last_seen_map(dbp,last_seen)
    config=_element_config.load()
    overrides=_overrides()
    items=sorted(store.values.items(),key=lambda item:(_targets_svc._clamp_u16(_targets_svc._priority_from(item[1])),item[0].lower()))
    out=[_key_row(name,value,links,last_seen,config,overrides) for name,value in items]
    registered={_lower(name) for name in store.values}
    for definition in config["elements"].values():
        if definition.get("builtin_id") and definition.get("hidden") and definition["lower"] not in registered:out.append(_key_row(definition["name"],{"priority":0,"manual":False},links,last_seen,config,overrides))
    return out
def adopt_suggestions(store):
    from Cores.Services import ai_element_rules as _element_rules
    config=_element_config.load()
    links=_targets_svc._command_links_map(_targets_svc._db_path(),include_unlinked=True)
    builtins=[definition for definition in config["elements"].values() if definition.get("builtin_id") and not definition.get("hidden")]
    out=[]
    for name in store.values:
        if _element_config.builtin_id_of(name,config):continue
        meaning=_element_rules.element_meaning(name)
        if not meaning:continue
        builtin=next((definition for definition in builtins if _lower(definition.get("meaning"))==_lower(meaning)),None)
        if builtin is None or links.get(builtin["lower"],0)>0:continue
        out.append({"name":name,"builtin_id":builtin["builtin_id"],"builtin_name":builtin["name"]})
    return out
def restore_targets_backup(target_keys=None):
    result=_targets_svc.restore_targets_backup(None,target_keys)
    count=int(result.get("restored") or 0)
    recycled=int(result.get("recycled") or 0)
    tail=f" {recycled} changed profile{' is' if recycled==1 else 's are'} in the Recycle Bin." if recycled else ""
    return {"restored":count,"recycled":recycled,"message":f"Restored {count} target{'' if count==1 else 's'} from before 3.0.0.{tail}"}
def _strip_masked(document):
    if not isinstance(document,dict) or not isinstance(document.get("element_values"),dict):return document
    out=dict(document)
    out["element_values"]={name:[item for item in (stored if isinstance(stored,list) else [stored]) if not (isinstance(item,dict) and item.get("masked"))] for name,stored in document["element_values"].items()}
    return out
def last_used_of(row):
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    used=profile.get("last_used")
    return used if isinstance(used,dict) else {}
def with_last_ids(result,row):
    used=last_used_of(row)
    for element in result.get("elements") or []:
        entry=used.get(element.get("lower"))
        known={candidate["id"] for candidate in element.get("candidates") or []}
        element["last_ids"]=[item for item in (entry.get("ids") if isinstance(entry,dict) else None) or [] if item in known]
    return result
def _text_list(texts):return [_norm(text) for text in (texts if isinstance(texts,(list,tuple)) else [texts])]
def _target_id_list(target_ids):
    ids=list(dict.fromkeys(_norm(item) for item in (target_ids if isinstance(target_ids,(list,tuple)) else [target_ids]) if _norm(item)))
    if len(ids)>RUN_TARGETS_MAX:raise ValueError(f"Pick at most {RUN_TARGETS_MAX} profiles.")
    return ids
def run_candidates_many(texts,target_ids,workspace_id=None):
    ids=_target_id_list(target_ids)
    text_list=_text_list(texts)
    workspace=workspace_id or _targets_svc.active_profile_id()
    config=_element_config.load()
    rows=_resolve.workspace_rows(workspace,config)
    by_id={_norm(row.get("id")):row for row in rows}
    names=_resolve.elements_in_texts(text_list)
    definitions=[definition for definition in (_element_config.element_from(config,name) for name in names) if definition]
    wants_loot=_resolve._wants_loot(definitions)
    per_text=[{item.lower() for item in _resolve.elements_in_texts([text])} for text in text_list]
    steps={name.lower():[index+1 for index,used in enumerate(per_text) if name.lower() in used] for name in names}
    registry=_resolve.registry_names(workspace)
    profiles=[{"target_id":item.get("id",""),"name":item.get("name",""),"live":_lower(item.get("status"))=="live"} for item in rows if not item.get("archived_at")]
    profiles.sort(key=lambda item:(not item["live"],item["name"].lower()))
    out={}
    for target_id in ids:
        row=by_id.get(target_id)
        if row is None:continue
        loot=_resolve.loot_rows(workspace,target_id) if wants_loot else []
        states=_resolve.candidates(row,names,config,loot)
        elements=[]
        for name in names:
            state=states.get(name.lower())
            if state is None:continue
            state=dict(state)
            state["name"]=state["name"] if state.get("builtin_id") else name
            state["steps"]=list(steps[name.lower()])
            elements.append(state)
        result={"profile":{"target_id":target_id,"name":row.get("name",""),"live":_lower(row.get("status"))=="live"},"profiles":profiles,"names":list(registry),"elements":elements,"needs_card":any(item["state"]=="choose" for item in elements)}
        out[target_id]=with_last_ids(result,row)
    return out
def set_last_used_on(work,lower,ids,at):
    profile=_model.ensure_profile(work)
    used=dict(last_used_of(work))
    used.pop(lower,None)
    if ids:used[lower]={"ids":list(ids),"at":at}
    if len(used)>LAST_USED_ELEMENTS_MAX:
        for key in sorted(used,key=lambda key:_norm((used[key] or {}).get("at") if isinstance(used[key],dict) else ""))[:len(used)-LAST_USED_ELEMENTS_MAX]:used.pop(key,None)
    profile["last_used"]=used
    return dict(used.get(lower) or {"ids":[],"at":at})
def asset_candidates(workspace_id="",target_ids=None):
    config=_element_config.load()
    from Cores import target_profiles as _target_profiles
    workspace=_norm(workspace_id)
    if workspace and workspace not in {_norm(item.get("id")) for item in _target_profiles.list_profiles()}:raise ValueError("That workspace does not exist.")
    rows=_resolve.workspace_rows(workspace or _targets_svc.active_profile_id(),config)
    wanted=set(_target_id_list(target_ids)) if target_ids else None
    builtin_names=config.get("builtin_names") or {}
    names=[config["elements"][builtin_names[key]]["name"] for key in ASSET_BUILTINS if key in builtin_names and builtin_names[key] in config.get("elements",{})]
    out={}
    for row in rows:
        target_id=_norm(row.get("id"))
        if row.get("archived_at") or (wanted is not None and target_id not in wanted):continue
        states=_resolve.candidates(row,names,config)
        items=[];seen=set()
        for state in states.values():
            if state.get("secret"):continue
            for candidate in state["candidates"]:
                if candidate["origin"] in ("choice","loot") or candidate.get("secret"):continue
                value=_norm(candidate["value"])
                if not value or value.lower() in seen:continue
                seen.add(value.lower());items.append({"key":state["name"],"value":value,"record_title":candidate.get("record_title","")})
                if len(items)>=ASSET_VALUES_MAX:break
            if len(items)>=ASSET_VALUES_MAX:break
        out[target_id]=items
    return out
def _mask_entries(entries,secret):return [dict(entry,value=_model.MASK,masked=True) if secret else entry for entry in entries]
class ProfilesAPI:
    def __init__(self):
        self._window=None
        self._store=None
        self._sig=None
    def bind(self,window):self._window=window
    def _get_store(self):
        active=_targets_svc.active_profile_id()
        sig=_targets_svc.store_signature(active)
        if self._store is None or self._sig!=sig:
            self._store=_targets_svc.Store(active)
            self._sig=_targets_svc.store_signature(active)
        return self._store
    def _row(self,target_id):
        row=self._get_store().get_target(_norm(target_id))
        if row is None:raise ValueError(NOT_FOUND_MESSAGE)
        return row
    def _summaries(self,include_archived=False):
        config=_element_config.load()
        return [_model.summary(row,config) for row in _targets_svc.visible_targets(self._get_store().targets,bool(include_archived))]
    def _view(self,row,config=None):
        config=config if config is not None else _element_config.load()
        store=self._get_store()
        masked=_model.mask_secret_values(copy.deepcopy(row),config)
        profile=_model.ensure_profile(masked)
        names=list(store.values)+[name for name in profile["element_values"] if _lower(name) not in {_lower(item) for item in store.values}]
        states=_resolve.candidates(row,names,config)
        elements=[]
        for state in states.values():
            definition=config["elements"].get(state["lower"])
            if definition and definition.get("hidden"):continue
            own=[candidate for candidate in state["candidates"] if candidate["origin"] not in ("choice","loot")]
            pin=profile["defaults"].get(state["lower"]) or {}
            elements.append({"name":state["name"],"lower":state["lower"],"builtin_id":state.get("builtin_id",""),"value_type":state["value_type"],"multi":state["multi"],"secret":state["secret"],"candidate_count":len(own),"default_ids":[item for item in pin.get("ids") or [] if item in {candidate["id"] for candidate in own}]})
        summary=_model.summary(row,config)
        return {"id":row.get("id",""),"name":row.get("name",""),"kind":summary["kind"],"status":summary["status"],"engagement_status":summary["engagement_status"],"archived":summary["archived"],"created":summary["created"],"updated":summary["updated"],"revision":summary["revision"],"workspace_id":store.profile_id,"document":profile,"elements":elements,"counts":summary["counts"],"headline":summary["headline"]}
    def _mutate(self,target_id,change,source="manual",bump=True):
        store=self._get_store()
        before=self._osint_before(target_id)
        ok,message,result=store.mutate(_norm(target_id),change,source,bump)
        if not ok:_raise_for(message)
        self._osint_after(target_id,before)
        return result
    def _osint_before(self,target_id):
        try:
            row=self._get_store().get_target(_norm(target_id))
            return copy.deepcopy(row) if row is not None else None
        except Exception:return None
    def _osint_after(self,target_id,before):
        if before is None:return 0
        try:
            from Cores.Services.osint import history as _osint_history
            from Cores.Services.osint import links as _osint_links
            from Cores.Services.osint import model as _osint_model
            from Cores.Services.osint import view as _osint_view
            if not _osint_model.tables_ready():return 0
            store=self._get_store()
            after=store.get_target(_norm(target_id))
            if after is None:return 0
            changes=_osint_history.diff(_osint_history.snapshot(before),_osint_history.snapshot(after))
            if not changes:return 0
            with _osint_model.connection() as con:
                recorded=_osint_history.record(store.profile_id,_norm(target_id),changes,"manual","","operator",con)
                if any(change["change"]=="removed" for change in changes):_osint_links.prune(store.profile_id,_norm(target_id),set(_osint_view.project(copy.deepcopy(after)).entities),con)
            return recorded
        except Exception:return 0
    def catalog(self):return _catalog.public_catalog(_element_config.load())
    def list(self,include_archived=False):return self._summaries(include_archived)
    def get(self,target_id):return self._view(self._row(target_id))
    def create(self,payload):
        payload=payload if isinstance(payload,dict) else {}
        document=_strip_masked(payload.get("document")) if isinstance(payload.get("document"),dict) else None
        ok,message,row=self._get_store().create_profile_target(payload.get("name"),payload.get("kind") or _catalog.default_kind(),document,payload.get("engagement_status"),"manual")
        if not ok:_raise_for(message)
        return self._view(row)
    def save(self,target_id,payload,revision):
        before=self._osint_before(target_id)
        ok,message,row=self._get_store().save_profile_document(_norm(target_id),payload if isinstance(payload,dict) else {},revision)
        if not ok:_raise_for(message)
        self._osint_after(target_id,before)
        return self._view(row)
    def delete(self,target_id):
        ok,message=self._get_store().delete_target(_norm(target_id))
        if not ok:_raise_for(message)
        return True
    def set_live(self,target_id):
        ok,message=self._get_store().set_live_target(_norm(target_id))
        if not ok:_raise_for(message)
        return self._summaries()
    def clear_live(self):
        ok,message=self._get_store().clear_live_target()
        if not ok:_raise_for(message)
        return self._summaries()
    def set_engagement_status(self,target_id,status):
        ok,message=self._get_store().set_target_engagement_status(_norm(target_id),status)
        if not ok:_raise_for(message)
        return self._summaries()
    def add_values(self,target_id,path,values,record_id=""):
        config=_element_config.load()
        trial=copy.deepcopy(self._row(target_id))
        result=_model.add_values(trial,path,values,"manual",_norm(record_id),config=config)
        if result["added"] or result["duplicates"]:result=self._mutate(target_id,lambda work:_model.add_values(work,path,values,"manual",_norm(record_id),config=config))
        secret=_norm(path).lower().startswith("element:") and bool((_element_config.element_from(config,_norm(path).split(":",1)[1]) or {}).get("secret"))
        return {"added":_mask_entries(result["added"],secret),"duplicates":[] if secret else result["duplicates"],"invalid":[dict(item,value=_model.MASK) for item in result["invalid"]] if secret else result["invalid"],"warnings":result.get("warnings",[]),"profile":self.get(target_id)}
    def remove_values(self,target_id,path,value_ids,record_id=""):
        self._mutate(target_id,lambda work:_model.remove_values(work,path,value_ids,_norm(record_id)))
        return self.get(target_id)
    def upsert_record(self,target_id,section,fields,record_id=""):
        def change(work):
            record,created,errors=_model.upsert_record(work,_norm(section),fields if isinstance(fields,dict) else {},"manual",_norm(record_id))
            if errors:raise ValueError(errors_message(errors))
            return record
        self._mutate(target_id,change)
        return self.get(target_id)
    def remove_record(self,target_id,section,record_id):
        def change(work):
            if not _model.remove_record(work,section,record_id):raise ValueError("That record is not in this profile.")
        self._mutate(target_id,change)
        return self.get(target_id)
    def merge_ports(self,target_id,ports):
        def change(work):
            result=_model.merge_ports(work,ports if isinstance(ports,list) else [],"manual",manual=True)
            if result["invalid"]:raise ValueError(errors_message([{"path":"ports","record_id":"","index":item.get("index",-1),"message":item.get("error","")} for item in result["invalid"]],result["invalid"][0].get("error","A port is not valid.")))
            return result
        self._mutate(target_id,change)
        return self.get(target_id)
    def remove_ports(self,target_id,port_ids):
        self._mutate(target_id,lambda work:_model.remove_ports(work,port_ids))
        return self.get(target_id)
    def set_default(self,target_id,element,candidate_ids):
        if not _norm(element):raise ValueError("Name the element.")
        self._mutate(target_id,lambda work:_model.set_default(work,element,candidate_ids if isinstance(candidate_ids,list) else [candidate_ids] if candidate_ids else [],"user"))
        return self.get(target_id)
    def reveal_value(self,target_id,element,value_id):
        profile=_model.ensure_profile(self._row(target_id))
        for name,stored in profile["element_values"].items():
            if _lower(name)!=_lower(element):continue
            for entry in stored if isinstance(stored,list) else [stored]:
                if isinstance(entry,dict) and entry.get("id")==_norm(value_id):return str(entry.get("value") or "")
        raise ValueError("That value is not in this profile.")
    def parse_list(self,field_type,text="",staged_path=""):
        kind=_norm(field_type)
        spec=_catalog.field(kind) if "." in kind else None
        if spec:kind=spec["type"]
        if kind not in _values.FIELD_TYPES and kind not in _values.ELEMENT_VALUE_TYPES:raise ValueError("Unknown field type.")
        if staged_path:
            text,is_csv=_list_import.read_file(_bridge()._staged_path(staged_path))
            if is_csv:text=_list_import.first_column(text,kind)
        text=str(text or "")
        if len(text)>PARSE_TEXT_MAX:raise ValueError("The text is larger than 5 MB.")
        return _values.parse_bulk(kind,text,(),spec)
    def run_candidates(self,texts,target_id="",project_uid=""):
        result=_resolve.run_candidates(texts if isinstance(texts,(list,tuple)) else [texts],_norm(target_id),None,_norm(project_uid))
        found=_norm((result.get("profile") or {}).get("target_id"))
        return with_last_ids(result,self._get_store().get_target(found) if found else None)
    def run_candidates_many(self,texts,target_ids):return run_candidates_many(texts,target_ids)
    def set_last_used(self,target_id,element,candidate_ids):
        config=_element_config.load()
        definition=_element_config.element_from(config,element)
        if definition is None:raise ValueError("Name the element.")
        raw=candidate_ids if isinstance(candidate_ids,(list,tuple)) else [candidate_ids] if candidate_ids else []
        ids=list(dict.fromkeys(_norm(item) for item in raw if _CANDIDATE_ID_RX.match(_norm(item))))[:LAST_USED_IDS_MAX]
        at=datetime.now(timezone.utc).isoformat()
        entry=self._mutate(target_id,lambda work:set_last_used_on(work,definition["lower"],ids,at),"manual",False)
        return {"element":definition["name"],"lower":definition["lower"],"ids":entry.get("ids") or [],"at":entry.get("at") or at}
    def asset_candidates(self,workspace_id="",target_ids=None):return asset_candidates(workspace_id,target_ids)
    def add_element_value(self,target_id,element,value,remember_choice=False):
        config=_element_config.load()
        definition=_element_config.element_from(config,element)
        if definition is None:raise ValueError("Name the element.")
        if remember_choice and definition.get("collect_choices"):
            normalized,error=_values.normalize_element(definition["value_type"],value)
            if error:raise ValueError(f"{{{definition['name']}}}: {error}.")
            _element_config.add_choices(definition["name"],[normalized])
            if not _norm(target_id):return {"path":"choice","candidate_id":_element_config.choice_id(definition["value_type"],normalized)}
        if not _norm(target_id):raise ValueError("Choose a profile first.")
        result=self._mutate(target_id,lambda work:_model.add_element_value(work,element,value,"manual",_element_config.load()))
        return {"path":result["path"],"candidate_id":result["candidate_id"]}
    def known_ports(self):return _element_config.known_ports()
    def add_known_ports(self,ports):return _element_config.add_known_ports(ports if isinstance(ports,list) else [ports])
    def port_statuses(self):
        used=_targets_svc.port_status_usage()
        return [dict(item,in_use=item["id"] in used) for item in _element_config.port_statuses()]
    def set_port_statuses(self,statuses):
        _element_config.set_port_statuses(statuses if isinstance(statuses,list) else [])
        return self.port_statuses()
    def ingest_preview(self,target_id,batch):return _ingest.preview(_norm(target_id),batch,"operator",self._get_store())
    def _list_text(self,text,staged_path):
        label="";is_csv=False
        if staged_path:
            path=_bridge()._staged_path(staged_path)
            text,is_csv=_list_import.read_file(path)
            label=os.path.basename(path)
        if len(str(text or ""))>PARSE_TEXT_MAX:raise ValueError("The list is larger than 5 MB.")
        return str(text or ""),label,is_csv
    def list_import_preview(self,target_id,kind,text="",staged_path="",mapping=None,section=""):
        text,label,is_csv=self._list_text(text,staged_path)
        return _ingest.preview(_norm(target_id),_list_import.batch(kind,text,label,"list_import",is_csv,mapping if isinstance(mapping,dict) else None,_norm(section)),"operator",self._get_store())
    def csv_columns(self,text="",staged_path=""):return _list_import.csv_columns(self._list_text(text,staged_path)[0])
    def mapping_fields(self,section):return _list_import.mapping_fields(_norm(section))
    def ingest_apply(self,plan_id,choices=None):return _ingest.apply(plan_id,choices,self._get_store())
    def import_detail(self,target_id,import_id):return _import_log.detail(self._row(target_id),_norm(import_id),_element_config.load())
    def import_log(self,target_id,limit=None):return _incoming.recent(self._row(target_id),limit,_element_config.load())
    def import_undo(self,target_id,import_id,revision=None):
        def change(work):
            if revision is not None and str(revision).strip() and str(work.get("revision") or 1)!=str(revision).strip():raise ValueError("conflict")
            return _import_log.undo(work,_norm(import_id))
        undone=self._mutate(target_id,change)
        return {"undone":undone,"profile":self.get(target_id)}
    def draft_get(self,draft_key):return _drafts.get(self._get_store().profile_id,draft_key)
    def draft_save(self,draft_key,data,revision=0):return _drafts.save(self._get_store().profile_id,draft_key,data,revision)
    def draft_drop(self,draft_key):return _drafts.drop(self._get_store().profile_id,draft_key)
    def drafts_available(self):return _drafts.available()
    def upgrade_notice(self):return _targets_svc.upgrade_notice()
    def dismiss_upgrade_notice(self):return _targets_svc.dismiss_upgrade_notice()
    def restore_preview(self):return _targets_svc.restore_targets_preview()
    def restore_apply(self,target_keys=None):
        keys=None if target_keys in (None,"all") else [_norm(item) for item in (target_keys if isinstance(target_keys,list) else [target_keys]) if _norm(item)]
        if keys is not None and not keys:raise ValueError("Pick at least one profile to restore.")
        result=restore_targets_backup(keys)
        self._store=None
        return result
    def export(self,target_ids,options=None):
        options=options if isinstance(options,dict) else {}
        store=self._get_store()
        rows=_transfer.export_rows(store,target_ids if isinstance(target_ids,list) else [])
        if not rows:raise ValueError("There are no profiles to export.")
        ok,message=_transfer.export_allowed(options.get("pin"))
        if not ok:raise ValueError(message)
        fmt="csv" if _lower(options.get("format"))=="csv" else "json"
        stem="profiles" if len(rows)!=1 else "".join(char if char.isalnum() or char in "-_" else "_" for char in str(rows[0].get("name") or ""))[:60].strip("_") or "profile"
        default=stem+"."+fmt
        path=_bridge()._save_dialog(self._window,"CSV" if fmt=="csv" else "JSON",fmt,default)
        if not path:return None
        result=_transfer.export_file(path,rows,dict(options,format=fmt))
        _transfer.audit_export(result["count"],fmt)
        return {"path":result["path"],"count":result["count"]}
    def import_preview(self,staged_path=""):
        api=_bridge()
        if staged_path:path=api._staged_path(staged_path)
        else:
            paths=api._open_dialog(self._window,"Profiles","json",("csv",))
            if not paths:return None
            path=paths if isinstance(paths,str) else paths[0]
        return _transfer.preview_file(path,self._get_store(),os.path.basename(path))
    def import_apply(self,plan_id,decisions=None):
        result=_transfer.apply(plan_id,decisions if isinstance(decisions,dict) else {},self._get_store())
        return {key:result[key] for key in ("added","merged","replaced","copied","skipped","elements_added","secrets_kept","warnings","profiles")}
MINI_PROFILE_METHODS=("run_candidates","run_candidates_many","set_last_used","set_default","set_live","add_element_value")
class MiniProfilesAPI:
    def __init__(self):self._profiles=ProfilesAPI()
    def run_candidates(self,texts,target_id="",project_uid=""):return self._profiles.run_candidates(texts,target_id,project_uid)
    def run_candidates_many(self,texts,target_ids):return self._profiles.run_candidates_many(texts,target_ids)
    def set_last_used(self,target_id,element,candidate_ids):return self._profiles.set_last_used(target_id,element,candidate_ids)
    def set_default(self,target_id,element,candidate_ids):return self._profiles.set_default(target_id,element,candidate_ids)
    def set_live(self,target_id):return self._profiles.set_live(target_id)
    def add_element_value(self,target_id,element,value,remember_choice=False):return self._profiles.add_element_value(target_id,element,value,remember_choice)
