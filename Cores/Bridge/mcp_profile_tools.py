import copy,json
from Cores import secret_keys as _secret_keys
from Cores.Bridge import mcp_app_tools as _app_tools
from Cores.Bridge import mcp_approval as _approval
from Cores.Services import ai_service as _ai
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import import_log as _import_log
from Cores.Services.profiles import ingest as _ingest
from Cores.Services.profiles import model as _model
from Cores.Services.profiles import resolve as _resolve
from Cores.Services.profiles import values as _values
VALUES_MAX=10000
TEXTS_MAX=200
TEXT_MAX=20000
CANDIDATES_SHOWN=100
SELECTIONS_MAX=200
KNOWN_PORTS_SHOWN=300
SHOWN_IN_APPROVAL=50
SECRET_MIN_LENGTH=3
APPROVAL_VALUE_MAX=200
SECRET_TYPE_MESSAGE="{{{name}}} is a secret element. Only the operator can change it away from secret, in the app (Targets > Elements). Nothing was changed."
EACH_MESSAGE="Run once per value is not available over MCP: call the tool once per value."
NOT_FOUND="That profile is not in the active workspace."
PERSONAL_CREATE_MESSAGE="A new profile has no OSINT authorization yet, so it cannot start with people, accounts, identities, breaches, documents or contact data. Create it without them, let the operator record the authorization in the app (Targets > the profile > OSINT), then add them."
FIELD_HELP="field is section.field (network.ipv4_addresses), a record field with record_id (hosts.ipv4_addresses) or element:<Name> for a value typed straight onto an element."
_EXTRA_TOOLS={
    "targets_read":["profile_catalog","profile_get","profile_run_candidates","profile_import_detail"],
    "targets_add":["profile_create"],
    "targets_edit":["profile_values_add","profile_record_upsert","profile_ports_set","profile_set_default","profile_ingest","profile_import_undo"],
    "targets_delete":["profile_values_remove","profile_record_remove","profile_ports_remove"],
    "parameter_read":["element_config_get"],
    "parameter_edit":["element_config_set","element_config_reset"],
}
def register_permissions():
    for key,tools in _EXTRA_TOOLS.items():
        if key not in _ai.PERMISSION_TOOL_MAP:continue
        for tool in tools:
            if _ai.permission_key(tool) is None:_ai.PERMISSION_TOOL_MAP[key].append(tool)
def all_tool_names():return [tool for tools in _EXTRA_TOOLS.values() for tool in tools]
register_permissions()
def _norm(value):return (str(value) if value is not None else "").strip()
def bare_name(name):
    text=_norm(name)
    if len(text)>=2 and text.startswith("{") and text.endswith("}"):text=text[1:-1].strip()
    return text
def _items(raw):
    if raw is None:return []
    return list(raw) if isinstance(raw,(list,tuple)) else [raw]
def _page_args(offset,limit):
    try:offset=max(0,int(offset))
    except (TypeError,ValueError):offset=0
    try:limit=max(1,min(_app_tools.MAX_PAGE,int(limit)))
    except (TypeError,ValueError):limit=_app_tools.MAX_PAGE
    return offset,limit
def _paged(items,offset,limit):
    items=list(items)
    return {"items":items[offset:offset+limit],"total":len(items),"offset":offset,"limit":limit,"more":offset+limit<len(items)}
def secret_element(definition,name=""):return bool((definition or {}).get("secret")) or _secret_keys.is_secret_key(name or (definition or {}).get("name"))
def _osint_ai():
    from Cores.Services import osint_ai as _found
    return _found
def personal_path(path):
    from Cores.Services import osint_privacy as _privacy
    from Cores.Services.osint import model as _osint_model
    text=_norm(path)
    if not text:return False
    if text.lower().startswith("element:"):return bool(_privacy.personal_kind(bare_name(text.split(":",1)[1])))
    return text in _osint_model.PERSONAL_FIELDS or text.split(".",1)[0] in _osint_model.PERSONAL_SECTIONS
def personal_write(fields=None,records=None):
    from Cores.Services.osint import model as _osint_model
    if any(personal_path(path) and _items(raw) for path,raw in (fields.items() if isinstance(fields,dict) else ())):return True
    return any(_norm(section) in _osint_model.PERSONAL_SECTIONS and _items(items) for section,items in (records.items() if isinstance(records,dict) else ()))
def require_osint_write(workspace_id,target_id):
    from Cores.Services.osint import policy as _osint_policy
    return _osint_policy.require_write(workspace_id,_norm(target_id))
def personal_scrub(value,row):
    masker=_osint_ai().side_masker(row)
    if masker.real:return value
    out=masker.scrub(value)
    if isinstance(out,dict):out["osint_personal"]=masker.notice()
    return out
def mask_candidate(masker,item,kind):
    if item.get("secret"):return item
    before=(item.get("display"),item.get("value"))
    real=item.get("value") if isinstance(item.get("value"),str) else ""
    shown=masker.replace(real,kind) if kind and real and item.get("origin")!="choice" else masker.text(real)
    if isinstance(item.get("display"),str) and item["display"]:item["display"]=masker.text(item["display"].replace(real,shown) if real else item["display"])
    if real:item["value"]=shown
    if before!=(item.get("display"),item.get("value")):item["masked"]=True
    return item
def _batch_scrub(value,clean):
    masker=_osint_ai().side_masker(None)
    if masker.real:return value
    def learn(path,raw):
        kind=_osint_ai()._path_kind(path)
        if kind:masker.learn([item.get("value") if isinstance(item,dict) else item for item in _items(raw)],kind)
    for path,raw in (clean.get("fields") or {}).items():learn(_norm(path),raw)
    for section,items in (clean.get("records") or {}).items():
        for item in _items(items):
            for part in ((item.get("fields"),item.get("match")) if isinstance(item,dict) else ()):
                for field_id,raw in (part.items() if isinstance(part,dict) else ()):learn(_norm(section)+"."+_norm(field_id),raw)
    return masker.scrub(value)
def _hidden_label(candidate,index):
    if candidate.get("origin")=="loot":return _norm(candidate.get("display")) or "loot entry"
    where=_norm(candidate.get("record_title"))
    return f"hidden value {index}"+(f" ({where})" if where else "")
def public_candidates(state,limit=CANDIDATES_SHOWN):
    out=[];hidden_count=0
    hidden_element=secret_element(state,state.get("name"))
    for candidate in state.get("candidates") or []:
        hidden=hidden_element or bool(candidate.get("secret"))
        if hidden:hidden_count+=1
        item={"ref":candidate["id"],"display":_hidden_label(candidate,hidden_count) if hidden else _norm(candidate.get("display")),"origin":candidate.get("origin",""),"secret":hidden}
        if not hidden:item["value"]=str(candidate.get("value"))
        if candidate.get("is_default"):item["default"]=True
        out.append(item)
        if len(out)>=limit:break
    return out
def choose_message(state):
    shown=public_candidates(state,10)
    name=state["name"]
    listed=", ".join(item["ref"]+" ("+item["display"]+")" if item["secret"] else item["value"] for item in shown)
    hint=' Pass a hidden value by its ref: {"'+name+'": {"ref": "<ref>"}}.' if any(item["secret"] for item in shown) else ""
    return f'Choose a value for {{{name}}}: pass values={{"{name}": ...}}. Candidates: '+listed+"."+hint
def mcp_selections(values):
    if values is None:return None
    if not isinstance(values,dict):raise ValueError('values must be an object such as {"IPv4": "10.0.0.5"}.')
    if len(values)>SELECTIONS_MAX:raise ValueError(f"values takes at most {SELECTIONS_MAX} elements.")
    out={}
    for raw_name,value in values.items():
        name=bare_name(raw_name)
        if not name:continue
        if isinstance(value,dict):
            if _norm(value.get("mode")).lower()=="each":raise ValueError(EACH_MESSAGE)
            clean={key:value[key] for key in ("ref","refs","ids","value","values") if key in value}
            if not clean:raise ValueError(f'values for {{{name}}} needs "ref", "refs", "value" or "values".')
            out[name]=dict(clean,mode="join")
        elif isinstance(value,(list,tuple)):out[name]={"values":[str(item) for item in value if item is not None][:_resolve.EACH_MAX],"mode":"join"}
        elif isinstance(value,bool) or value is None:raise ValueError(f"values for {{{name}}} must be text, a list or a ref.")
        elif isinstance(value,(str,int,float)):out[name]=str(value)
        else:raise ValueError(f"values for {{{name}}} must be text, a list or a ref.")
    return out or None
def mask_new_values(items,config=None):
    config=config if config is not None else _element_config.load()
    out=[]
    for item in items or []:
        name=_norm(item.get("element"))
        hidden=secret_element(_element_config.element_from(config,name),name)
        out.append({"element":name,"value":_app_tools.MASK if hidden else str(item.get("value"))})
    return out
def run_context(texts,values=None,target_id="",project_uid=""):
    selections=mcp_selections(values)
    target=_norm(target_id)
    project=_norm(project_uid)
    found=_resolve.run_candidates([str(text or "") for text in texts],target,None,project)
    chosen={bare_name(name).lower() for name in selections or {}}
    waiting=[state for state in found["elements"] if state["state"]=="choose" and state["lower"] not in chosen]
    if waiting:raise ValueError(hide_secrets(" ".join(choose_message(state) for state in waiting[:5]),target))
    ctx=_resolve.RunContext(target_id=target or None,selections=selections,strict=True,project_uid=project)
    errors=[text for text in ctx.errors if not text.startswith("Choose a value for {")]
    if errors:raise ValueError(hide_secrets("Check values: "+" ".join(errors[:5]),target))
    if ctx.each:raise ValueError(EACH_MESSAGE)
    used={state["lower"] for state in found["elements"]}
    new_values=mask_new_values([item for item in ctx.new_values if _norm(item.get("element")).lower() in used])
    return ctx,found,new_values
def workspace_secrets():
    from Cores.Services import mcp_local_service as _mcp_local
    return set(_mcp_local.workspace_secret_values())
def secret_hider(target_id=""):
    from Cores.Services import mcp_local_service as _mcp_local
    try:long_values,short_values=_mcp_local.secret_value_sets()
    except Exception:long_values,short_values=[],frozenset()
    secrets=set(long_values)|set(short_values)
    if _norm(target_id):
        try:secrets.update(_norm(item) for item in _resolve.RunContext(target_id=_norm(target_id)).secret_values)
        except Exception:pass
    secrets={item for item in secrets if item}
    ordered=sorted((item for item in secrets if len(item)>=SECRET_MIN_LENGTH),key=len,reverse=True)
    short=frozenset(item for item in secrets if len(item)<SECRET_MIN_LENGTH)
    def hide(value):return _mcp_local.mask_live_secrets(value,ordered,short)
    return hide
def hide_secrets(text,target_id=""):return secret_hider(target_id)(str(text if text is not None else ""))
def guarded(function,target_id=""):
    try:return function()
    except ValueError as error:
        if type(error) is not ValueError:raise
        raise ValueError(hide_secrets(str(error),target_id)) from None
def chain_check(chain_id,selections,target_id=""):
    from Cores.Services import flow_service as _flow_service
    planned=guarded(lambda:_flow_service.plan(chain_id,None,None,selections,_norm(target_id) or None),target_id)
    if planned.get("selection_errors"):raise ValueError(hide_secrets("Check values: "+" ".join(planned["selection_errors"][:5]),target_id))
    if planned.get("choose"):
        states={state["lower"]:state for state in planned.get("elements") or []}
        raise ValueError(hide_secrets(" ".join(choose_message(states[name.lower()]) if name.lower() in states else f"Choose a value for {{{name}}}." for name in planned["choose"][:5]),target_id))
    return planned
def open_choices(target_id,lowers,names=()):
    lowers=[_norm(item).lower() for item in lowers or [] if _norm(item)]
    if not lowers:return []
    config=_element_config.load()
    proper={_norm(name).lower():_norm(name) for name in names or []}
    for lower,definition in config["elements"].items():proper[lower]=definition["name"]
    text=" ".join("{"+proper.get(lower,lower)+"}" for lower in lowers)
    found=_resolve.run_candidates([text],_norm(target_id))
    return [{"element":state["name"],"candidates":public_candidates(state,20)} for state in found["elements"] if state["state"]=="choose"]
def _plain(stored):
    if isinstance(stored,list):return [item.get("value") for item in stored if isinstance(item,dict)]
    if isinstance(stored,dict):return stored.get("value")
    return stored
def _field_view(stored,provenance):return stored if provenance else _plain(stored)
def _record_view(section,record,provenance):
    if provenance:return record
    fields=record.get("fields") if isinstance(record.get("fields"),dict) else {}
    entries=fields.get(section.get("title_field")) if section else None
    title=_plain(entries)
    out={"id":record.get("id",""),"title":title[0] if isinstance(title,list) and title else title or "","fields":{key:_plain(value) for key,value in fields.items()}}
    if record.get("extra"):out["extra"]=record["extra"]
    return out
PORT_KEYS=("id","port","protocol","service","product","version","status","host_id","host_address","note")
def _port_view(entry,provenance):return entry if provenance else {key:entry.get(key) for key in PORT_KEYS if entry.get(key) not in (None,"")}
def element_counts(row,config):
    profile=_model.ensure_profile(row)
    names=[definition["name"] for definition in config["elements"].values() if not definition.get("hidden")]+list(profile["element_values"])
    out=[]
    for state in _resolve.candidates(row,names,config).values():
        own=[candidate for candidate in state["candidates"] if candidate["origin"] not in ("choice","loot")]
        if not own:continue
        out.append({"name":state["name"],"builtin_id":state.get("builtin_id",""),"value_type":state["value_type"],"multi":state["multi"],"secret":secret_element(state,state["name"]),"state":state["state"],"count":len(own),"default_refs":list(state.get("default_ids") or [])})
    return out
def profile_view(row,config,sections=None,provenance=False,offset=0,limit=200):
    offset,limit=_page_args(offset,limit)
    wanted={_norm(item).lower() for item in _items(sections) if _norm(item)} or None
    unknown=sorted(item for item in wanted or () if item not in set(_catalog.section_ids())|{"ports","element_values","extra"})
    if unknown:raise ValueError("Unknown section: "+", ".join(unknown[:10])+". profile_catalog lists the sections.")
    def keep(section_id):return wanted is None or section_id in wanted
    masked=_app_tools.mask_profile_row(row,config)
    profile=_model.ensure_profile(masked)
    out={"summary":_model.summary(copy.deepcopy(row),config),"fields":{},"records":{}}
    truncated={}
    for path,stored in profile["fields"].items():
        if not keep(path.split(".",1)[0]):continue
        value=_field_view(stored,provenance)
        if isinstance(value,list) and len(value)>limit:
            truncated[path]=len(value);value=value[:limit]
        out["fields"][path]=value
    for section_id,records in profile["records"].items():
        if not keep(section_id):continue
        section=_catalog.section(section_id)
        page=_paged(records or [],offset,limit)
        page["items"]=[_record_view(section,record,provenance) for record in page["items"] if isinstance(record,dict)]
        out["records"][section_id]=page
    if keep("ports"):
        page=_paged([entry for entry in profile["ports"] if isinstance(entry,dict)],offset,limit)
        page["items"]=[_port_view(entry,provenance) for entry in page["items"]]
        out["ports"]=page
    if keep("element_values"):out["element_values"]={name:[{key:entry.get(key) for key in (("id","value","masked","unchecked","note") if not provenance else entry) if key in entry} for entry in (stored if isinstance(stored,list) else [stored]) if isinstance(entry,dict)][:limit] for name,stored in profile["element_values"].items()}
    if keep("extra") and profile["extra"]:out["extra"]=profile["extra"][:limit]
    out["elements"]=element_counts(copy.deepcopy(row),config)
    if provenance:out["imports"]=profile["imports"][-50:]
    if truncated:out["truncated_fields"]=truncated
    return _app_tools._cap(out)
SECTION_LIST_KEYS=("id","label","group","repeatable","title_field","match_fields","type","description")
def catalog_view(section=""):
    config=_element_config.load()
    data=_catalog.public_catalog(config)
    sections=data.get("sections") or []
    statuses=_element_config.port_statuses()
    if not _norm(section):return {"kinds":data.get("kinds") or [],"default_kind":data.get("default_kind",""),"groups":data.get("groups") or [],"sections":[{key:item[key] for key in SECTION_LIST_KEYS if key in item}|{"fields_total":len(item.get("fields") or [])} for item in sections],"port_statuses":statuses,"next":"Pass section=<id> for the fields of one section, section=ports for the known ports."}
    chosen=[item for item in sections if item.get("id")==_norm(section).lower()]
    if not chosen:raise ValueError("Unknown section. Call profile_catalog without section for the list.")
    out={"sections":chosen,"port_statuses":statuses}
    if chosen[0].get("id")=="ports":
        ports=_element_config.known_ports()
        out.update(known_ports=ports[:KNOWN_PORTS_SHOWN],known_ports_total=len(ports))
    return out
def _locate_entries(profile,field,record_id):
    text=_norm(field)
    if text.lower().startswith("element:"):
        lower=text.split(":",1)[1].strip().lower()
        key=next((name for name in profile["element_values"] if name.lower()==lower),None)
        return (profile["element_values"].get(key) if key else None),_element_config.element(text.split(":",1)[1].strip())["value_type"] if lower else "text"
    spec=_catalog.field(text)
    if not spec:raise ValueError(f"Unknown field {text}. "+FIELD_HELP)
    if spec.get("repeatable"):
        record=next((item for item in profile["records"].get(spec["section"]) or [] if isinstance(item,dict) and item.get("id")==_norm(record_id)),None)
        if record is None:raise ValueError(f"Record {_norm(record_id) or '(none)'} is not in {spec['section']}.")
        return (record.get("fields") or {}).get(spec["id"]),spec["type"]
    return profile["fields"].get(spec["path"]),spec["type"]
def _field_secret(field,config):
    text=_norm(field)
    if not text.lower().startswith("element:"):return False
    name=text.split(":",1)[1].strip()
    return secret_element(_element_config.element_from(config,name),name)
def _path_secret(path,config):
    text=_norm(path)
    if text.lower().startswith("element:"):return _field_secret(text,config)
    spec=_catalog.field(text)
    return bool(spec and spec.get("type")=="secret")
def _approval_value(value):
    text=json.dumps(value,ensure_ascii=False,default=str) if isinstance(value,(dict,list,tuple)) else _norm(value)
    text=" ".join(text.split())
    return text if len(text)<=APPROVAL_VALUE_MAX else text[:APPROVAL_VALUE_MAX]+f"... [{len(text)-APPROVAL_VALUE_MAX} more characters]"
def approval_text(rows,config=None,total=None):
    rows=list(rows)
    config=config if config is not None else _element_config.load()
    hide=secret_hider()
    lines=[f"{_norm(path)}: "+(_app_tools.MASK if _path_secret(path,config) else hide(_approval_value(value))) for path,value in rows[:SHOWN_IN_APPROVAL]]
    count=len(rows) if total is None else max(int(total),len(rows))
    if count>len(lines):lines.append(f"... and {count-len(lines)} more not shown")
    return "\n".join(lines) or "(no values)"
def create_rows(fields,records,ports):
    rows=[]
    for path,raw in (fields.items() if isinstance(fields,dict) else ()):
        rows+=[(_norm(path),item.get("value") if isinstance(item,dict) and "value" in item else item) for item in _items(raw)]
    for section,items in (records.items() if isinstance(records,dict) else ()):
        for index,record in enumerate(_items(items),1):
            body=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else record if isinstance(record,dict) else {"value":record}
            for field_id,raw in body.items():rows+=[(f"{_norm(section)}[{index}].{_norm(field_id)}",item.get("value") if isinstance(item,dict) and "value" in item else item) for item in _items(raw)]
    for port in (ports if isinstance(ports,list) else []):
        if isinstance(port,dict):rows.append(("ports",f"{port.get('port')}/{port.get('protocol') or 'tcp'} {port.get('status') or 'open'} {_norm(port.get('service'))}".strip()))
    return rows
def create_errors(name,kind,document):
    if not _norm(name):return [{"path":"name","record_id":"","index":-1,"message":"Give the profile a name"}]
    if not document:return []
    scratch={"id":"","name":_norm(name),"kind":_catalog.normalize_kind(kind),"values":{},"schema":_model.SCHEMA_VERSION,"profile":_model.empty_profile()}
    errors=_model.apply_document(scratch,copy.deepcopy(document),"ai",_element_config.load())
    if errors:return errors
    size=_model.check_size(scratch)
    return [{"path":"","record_id":"","index":-1,"message":size}] if size else []
def record_rows(section_id,record):
    section=_catalog.section(section_id) or {}
    rows=[]
    for field_id,stored in (record.get("fields") or {}).items():
        if field_id==section.get("title_field"):continue
        plain=_plain(stored)
        rows+=[(f"{section_id}.{field_id}",value) for value in (plain if isinstance(plain,list) else [plain]) if _norm(value)]
    rows+=[(f"{section_id}.extra",f"{_norm(item.get('label'))}: {_norm(item.get('value'))}") for item in record.get("extra") or [] if isinstance(item,dict)]
    return rows
def new_records(before,after):
    old={section_id:{record.get("id") for record in records if isinstance(record,dict)} for section_id,records in _model.ensure_profile(before)["records"].items()}
    return {section_id:[record for record in records if isinstance(record,dict) and record.get("id") not in old.get(section_id,set())] for section_id,records in _model.ensure_profile(after)["records"].items()}
def ingest_rows(result,before,after):
    waiting={section_id:[record_rows(section_id,record) for record in records] for section_id,records in new_records(before,after).items() if records}
    extra=sum(len(fields) for queue in waiting.values() for fields in queue)
    rows=[]
    for row in result.get("rows") or []:
        if not isinstance(row,dict):continue
        rows.append((row.get("path") or row.get("label") or "",row.get("value")))
        if row.get("action")=="add" and waiting.get(row.get("path")):rows+=waiting[row.get("path")].pop(0)
    return rows,extra
def _shown_values(values,hidden):return [_app_tools.MASK if hidden else _norm(item.get("value") if isinstance(item,dict) else item)[:200] for item in _items(values)[:SHOWN_IN_APPROVAL]]
IMPORT_KIND_LABELS={"value":"Value","record":"Record","port":"Port","stale":"Stale mark"}
def import_detail_view(row,import_id,config=None,target_id=""):
    config=config if config is not None else _element_config.load()
    result=_import_log.detail(row,_norm(import_id),config)
    hide=secret_hider(target_id)
    rows=[]
    for item in result["rows"][:_app_tools.MAX_PAGE]:
        secret=item["kind"]=="value" and _path_secret(item["path"],config)
        rows.append(dict(item,label=hide(item["label"]),value=_app_tools.MASK if secret else hide(item["value"])))
    masker=_osint_ai().side_masker(row)
    if not masker.real:
        for item in rows:
            kind=_osint_ai()._path_kind(item.get("path"))
            if kind and isinstance(item.get("value"),str) and item["value"] and item["value"]!=_app_tools.MASK:item["value"]=masker.replace(item["value"],kind)
            if item.get("kind")=="record" and _norm(item.get("path")).split(".",1)[0] in _osint_ai().PERSONAL_SECTIONS:
                for key in ("label","value"):
                    if isinstance(item.get(key),str) and item[key]:item[key]=masker.replace(item[key],"name" if _norm(item.get("path")).split(".",1)[0]=="employees" else "handle")
    meta=dict(result["import"],label=hide(result["import"]["label"]),source=hide(result["import"]["source"]))
    return _app_tools._cap(personal_scrub(dict(result,rows=rows,rows_shown=len(rows),**{"import":meta}),row))
def import_undo_text(view):
    lines=[f"{IMPORT_KIND_LABELS.get(item['kind'],item['kind'])} {item['label']}: {_approval_value(item['value'])}" for item in view["rows"][:SHOWN_IN_APPROVAL]]
    total=int(view.get("rows_total") or len(view["rows"]))
    if total>len(lines):lines.append(f"... and {total-len(lines)} more not shown")
    return "\n".join(lines) or "(nothing)"
def register(server,check):
    from Cores.Bridge.profiles_api import ProfilesAPI,element_view,set_element_config
    profiles=ProfilesAPI()
    def store():return profiles._get_store()
    def precheck(tool_name,arguments):
        _approval.locked()
        if _ai.tool_decision(tool_name)=="deny":check(tool_name,arguments)
    def gate(tool_name,arguments,target_id):
        precheck(tool_name,arguments)
        try:row=store().get_target(_norm(target_id))
        except Exception:row=None
        check(tool_name,dict({"target":row.get("name","") if row else _norm(target_id)},**arguments))
        if row is None:raise ValueError(NOT_FOUND)
        return row
    def mutate(target_id,change):
        ok,message,result=store().mutate(_norm(target_id),change,"ai")
        if not ok:
            if message=="Not found":raise ValueError(NOT_FOUND)
            raise ValueError(_norm(message) or "The profile could not be saved.")
        _app_tools.notify_ui("targets")
        return result
    def read_row(tool_name,arguments,target_id):
        check(tool_name,arguments)
        row=store().get_target(_norm(target_id))
        if row is None:raise ValueError(NOT_FOUND)
        return row
    @server.tool(description="The profile field catalog. Without section: kinds (which sections a kind of profile shows), groups, the list of sections with fields_total each, and the port statuses. With section (an id such as hosts): that section in full, its fields with id, label, type, options and the elements each field feeds (badges such as {IPv4}); section=ports adds the known ports. Use the field ids it lists with profile_values_add, profile_record_upsert, profile_create and profile_ingest.")
    def profile_catalog(section: str="") -> dict:
        check("profile_catalog",{"section":section})
        return catalog_view(section)
    @server.tool(description="Read one profile (a target of the active workspace) by target_id from targets_list: summary and counts, single section fields, records of repeatable sections (paged per section with offset and limit), ports (paged), values typed straight onto elements and, per element, how many values it has and which is the default. sections narrows it to some section ids (plus ports, element_values, extra). include_provenance=true adds source, dates and seen_by of every value and the import log. Values of secret elements are always hidden: use their refs from profile_run_candidates.")
    def profile_get(target_id: str,sections: list|None=None,include_provenance: bool=False,offset: int=0,limit: int=200) -> dict:
        row=read_row("profile_get",{"target_id":target_id,"sections":sections,"include_provenance":include_provenance},target_id)
        from Cores.Services import osint_ai as _osint_ai
        return _osint_ai.mask_profile_view(profile_view(row,_element_config.load(),sections,include_provenance,offset,limit),row)
    @server.tool(description='Which values the elements of some command texts would take on a profile (target_id, empty for the live one): per element its state (missing, single, default or choose) and its candidates with a ref, what to show and the value. Secret values are hidden and shown only by ref and label. Pass a ref in values= of quickrun_run, chains_run, chain_run or chain_dry_run, e.g. values={"Password": {"ref": "loot:12"}}.')
    def profile_run_candidates(texts: list,target_id: str="") -> dict:
        check("profile_run_candidates",{"texts":len(texts or []) if isinstance(texts,list) else 1,"target_id":target_id})
        items=[str(text or "")[:TEXT_MAX] for text in (_items(texts) if not isinstance(texts,str) else [texts])][:TEXTS_MAX]
        found=_resolve.run_candidates(items,_norm(target_id))
        elements=[]
        for state in found["elements"]:
            candidates=state.get("candidates") or []
            elements.append({"name":state["name"],"builtin_id":state.get("builtin_id",""),"value_type":state["value_type"],"multi":state["multi"],"multi_mode":"join" if state["multi"] else "single","secret":secret_element(state,state["name"]),"state":state["state"],"default_refs":list(state.get("default_ids") or []),"steps":state.get("steps") or [],"candidates":public_candidates(state),"candidates_total":len(candidates)})
        try:row=store().get_target(_norm(target_id) or _norm((found.get("profile") or {}).get("target_id")))
        except Exception:row=None
        masker=_osint_ai().side_masker(row)
        if not masker.real:
            from Cores.Services import osint_privacy as _privacy
            for item in elements:
                kind=_privacy.personal_kind(item["name"])
                for candidate in item["candidates"]:mask_candidate(masker,candidate,kind)
        out={"profile":found["profile"],"profiles":found["profiles"][:_app_tools.MAX_PAGE],"elements":elements,"needs_values":[item["name"] for item in elements if item["state"]=="choose"]}
        if not masker.real:out["osint_personal"]=dict(masker.notice(),note=masker.notice()["note"]+" Pass a masked candidate by its ref.")
        return out
    @server.tool(description='Create a new profile in the active workspace. kind is host (default), organization, web_application, network or custom. fields maps single section paths to values, e.g. {"network.ipv4_addresses": ["10.0.0.5"], "online.domains": ["acme.example"]}; records maps a repeatable section to a list of records, e.g. {"hosts": [{"fields": {"host_name": "web01", "ipv4_addresses": ["10.0.0.5"]}}]}; ports is a list like [{"port": 443, "protocol": "tcp", "status": "open", "service": "https"}]. profile_catalog lists every field. Nothing is created when a value is not valid: errors lists what to fix. Work contact data only, HR data as categories, never secrets (credentials go to loot_add).')
    def profile_create(name: str,kind: str="host",fields: dict|None=None,records: dict|None=None,ports: list|None=None) -> dict:
        precheck("profile_create",{"name":name})
        document={}
        if isinstance(fields,dict) and fields:document["fields"]=fields
        if isinstance(records,dict) and records:document["records"]={section:[item if isinstance(item,dict) and "fields" in item else {"fields":item} for item in _items(items)] for section,items in records.items()}
        if isinstance(ports,list) and ports:document["ports"]=ports
        if personal_write(document.get("fields"),document.get("records")):return {"created":False,"errors":[{"path":"","record_id":"","index":-1,"message":PERSONAL_CREATE_MESSAGE}]}
        errors=create_errors(name,kind or "host",document)
        if errors:return {"created":False,"errors":errors[:50]}
        rows=create_rows(fields,records,ports)
        check("profile_create",{"name":name,"kind":kind,"fields":sorted(str(path) for path in (fields or {}))[:30] if isinstance(fields,dict) else [],"records":{str(section):len(_items(items)) for section,items in (records or {}).items()} if isinstance(records,dict) else {},"ports":len(ports or []) if isinstance(ports,list) else 0},shown=[("Values",approval_text(rows))])
        ok,message,row=store().create_profile_target(name,kind or "host",document or None,None,"ai")
        if not ok:return {"created":False,"errors":message[:50] if isinstance(message,list) else [{"path":"","record_id":"","index":-1,"message":_norm(message)}]}
        _app_tools.notify_ui("targets")
        return {"created":True,"profile":_model.summary(row,_element_config.load()),"errors":[]}
    @server.tool(description="Add values to one field of a profile. "+FIELD_HELP+" values is a list; each is checked by the field type and a value already there is not added twice (it is listed in duplicates). Returns added, duplicates and invalid with the reason. Credentials go to loot_add, not here.")
    def profile_values_add(target_id: str,field: str,values: list,record_id: str="") -> dict:
        precheck("profile_values_add",{"target_id":target_id,"field":field})
        config=_element_config.load()
        hidden=_field_secret(field,config)
        items=_items(values)
        if len(items)>VALUES_MAX:raise ValueError(f"Add at most {VALUES_MAX} values at once.")
        personal=personal_path(field)
        if personal:require_osint_write(store().profile_id,target_id)
        gate("profile_values_add",{"field":field,"record_id":record_id,"values":_shown_values(items,hidden)},target_id)
        result=mutate(target_id,lambda work:_model.add_values(work,_norm(field),items,"ai",_norm(record_id),config=config))
        if personal and not hidden:return personal_scrub({"added":[entry.get("value") for entry in result["added"]],"duplicates":result["duplicates"],"invalid":result["invalid"],"warnings":result.get("warnings",[])},store().get_target(_norm(target_id)))
        if hidden:return {"added":len(result["added"]),"duplicates":len(result["duplicates"]),"invalid":[{"value":_app_tools.MASK,"error":item.get("error","")} for item in result["invalid"]]}
        return {"added":[entry.get("value") for entry in result["added"]],"duplicates":result["duplicates"],"invalid":result["invalid"],"warnings":result.get("warnings",[])}
    @server.tool(description='Add or update one record of a repeatable section (hosts, employees, domains, applications ...). fields maps field ids to values, e.g. {"host_name": "web01", "ipv4_addresses": ["10.0.0.5"], "host_type": "Server"}. record_id updates that record; match (e.g. {"ipv4_addresses": "10.0.0.5"}) updates the record that already holds that value and merges the values; without both a new record is made. The title field of the section is required.')
    def profile_record_upsert(target_id: str,section: str,fields: dict,record_id: str="",match: dict|None=None) -> dict:
        precheck("profile_record_upsert",{"target_id":target_id,"section":section})
        if not isinstance(fields,dict):raise ValueError("fields must be an object of field ids and values.")
        personal=personal_write(None,{section:[fields]})
        if personal:require_osint_write(store().profile_id,target_id)
        gate("profile_record_upsert",{"section":section,"record_id":record_id,"fields":{str(key):value for key,value in list(fields.items())[:30]},"match":match or {}},target_id)
        def change(work):
            record,created,errors=_model.upsert_record(work,_norm(section),fields,"ai",_norm(record_id),match if isinstance(match,dict) and match else None)
            if errors:raise ValueError("Some fields need attention: "+json.dumps(errors[:20],ensure_ascii=False))
            return {"record":record,"created":created}
        result=mutate(target_id,change)
        out={"created":result["created"],"record":_record_view(_catalog.section(_norm(section)),result["record"],False)}
        if not personal:return out
        row=store().get_target(_norm(target_id))
        masked=_osint_ai().mask_profile_view({"fields":{},"records":{_norm(section):{"items":[out["record"]]}}},row,_osint_ai().side_mode())
        return {"created":out["created"],"record":masked["records"][_norm(section)]["items"][0],"osint_personal":masked.get("osint_personal")} if "osint_personal" in masked else out
    @server.tool(description='Add ports to a profile or update them (matched by host, port and protocol). ports is a list like [{"port": 22, "protocol": "tcp", "status": "open", "service": "ssh", "product": "OpenSSH", "version": "9.6"}]; status is one of the port statuses of profile_catalog (default open). host_id is a hosts record id for every port that has none (empty: the profile itself). Returns added and updated ports as {port, protocol, id} and invalid entries.')
    def profile_ports_set(target_id: str,ports: list,host_id: str="") -> dict:
        precheck("profile_ports_set",{"target_id":target_id})
        items=[dict(item) for item in _items(ports) if isinstance(item,dict)]
        if len(items)>_model.PORTS_MAX:raise ValueError(f"Send at most {_model.PORTS_MAX} ports at once.")
        statuses={item["id"] for item in _element_config.port_statuses()}
        invalid=[{"index":index,"error":f"Unknown port status {_norm(item.get('status'))}"} for index,item in enumerate(items) if "status" in item and _norm(item.get("status")).lower() not in statuses]
        if invalid:raise ValueError("Use a port status of profile_catalog: "+json.dumps(invalid[:20]))
        for item in items:
            if _norm(host_id) and not _norm(item.get("host_id")):item["host_id"]=_norm(host_id)
        gate("profile_ports_set",{"ports":[f"{item.get('port')}/{item.get('protocol') or 'tcp'} {item.get('status') or 'open'}" for item in items[:SHOWN_IN_APPROVAL]],"host_id":host_id},target_id)
        def change(work):
            result=_model.merge_ports(work,items,"ai")
            by_id={entry.get("id"):entry for entry in _model.ensure_profile(work)["ports"] if isinstance(entry,dict)}
            def listed(port_ids):return [{"port":by_id.get(port_id,{}).get("port"),"protocol":by_id.get(port_id,{}).get("protocol"),"id":port_id} for port_id in port_ids]
            return {"added":listed(result["added"]),"updated":listed(result["updated"]),"invalid":result["invalid"]}
        return mutate(target_id,change)
    @server.tool(description="Pin the default value of an element on a profile, so runs use it without asking. Give the value as text or its ref from profile_run_candidates or profile_get; the value must already be on the profile (add it with profile_values_add first). value and ref both empty clear the pin.")
    def profile_set_default(target_id: str,element: str,value: str="",ref: str="") -> dict:
        precheck("profile_set_default",{"target_id":target_id,"element":element})
        name=bare_name(element)
        if not name:raise ValueError("Name the element.")
        config=_element_config.load()
        definition=_element_config.element_from(config,name)
        hidden=secret_element(definition,name)
        row=gate("profile_set_default",{"element":name,"value":_app_tools.MASK if hidden and value else value,"ref":ref},target_id)
        state=_resolve.candidates(row,[name],config).get(definition["lower"]) or {"candidates":[],"name":name}
        own=[candidate for candidate in state["candidates"] if candidate["origin"] not in ("choice","loot")]
        chosen=[]
        if _norm(ref):
            chosen=[candidate for candidate in own if candidate["id"]==_norm(ref)]
            if not chosen:raise ValueError(f"{{{name}}} has no value with that ref on this profile.")
        elif _norm(value):
            key=_values.dedupe_key(definition["value_type"],_norm(value))
            chosen=[candidate for candidate in own if _values.dedupe_key(definition["value_type"],candidate["value"])==key]
            if not chosen:raise ValueError(f"That value is not on this profile for {{{name}}}. Add it with profile_values_add first.")
        mutate(target_id,lambda work:_model.set_default(work,definition["name"],[chosen[0]["id"]] if chosen else [],"user"))
        after=_resolve.candidates(store().get_target(_norm(target_id)),[name],config).get(definition["lower"]) or {"candidates":[],"name":name}
        from Cores.Services import osint_privacy as _privacy
        out={"element":definition["name"],"state":after.get("state","missing"),"default":[item for item in public_candidates(after) if item.get("default")]}
        masker=_osint_ai().side_masker(store().get_target(_norm(target_id)))
        kind=_privacy.personal_kind(definition["name"])
        if not masker.real:
            for item in out["default"]:mask_candidate(masker,item,kind)
        return out
    @server.tool(description='Put structured findings into a profile in one validated step: batch is {"source":"osint","label":"what it came from","fields":{"network.subdomains":["a.acme.example"]},"records":{"employees":[{"match":{"work_emails":"a@acme.example"},"fields":{"full_name":"A B","job_title":"CFO"}}]},"ports":[{"host_match":{"ipv4_addresses":"10.0.0.5"},"port":22,"protocol":"tcp","status":"open","service":"ssh"}]}. Records are matched by their match values and merged, duplicates are skipped, every value is recorded as coming from the AI. preview_only=true returns the plan (counts, changes, invalid values) without saving.')
    def profile_ingest(target_id: str,batch: dict,preview_only: bool=False) -> dict:
        precheck("profile_ingest",{"target_id":target_id})
        if not isinstance(batch,dict):raise ValueError("batch must be an object with fields, records and ports.")
        clean=dict(_ingest.normalize_batch(batch),source="ai")
        personal=personal_write(clean.get("fields"),clean.get("records")) or bool(clean.get("credentials") or clean.get("held"))
        if personal:
            clean["osint"]=True
            require_osint_write(store().profile_id,target_id)
        if preview_only:
            before=read_row("profile_ingest",{"target_id":target_id,"preview_only":True},target_id)
            planned=_ingest.preview(_norm(target_id),clean,"ai",store())
            _ingest.forget(planned.pop("plan_id",""))
            return _app_tools._cap(personal_scrub(dict(planned,rows=planned["rows"][:_app_tools.MAX_PAGE],rows_total=len(planned["rows"])),before),20_000)
        row=_ingest._row_of(store(),_norm(target_id))
        work=copy.deepcopy(row)
        config=_element_config.load()
        planned=_ingest.run(work,clean,"",config)
        size=_model.check_size(work)
        if size:raise ValueError(size)
        counts=planned.get("counts",{}) or {}
        changes=sum(int(counts.get(key) or 0) for key in ("values_new","records_new","records_updated","ports_new","ports_updated"))
        rows,record_fields=ingest_rows(planned,row,work)
        check("profile_ingest",{"target":row.get("name",""),"label":clean.get("label",""),"counts":counts},shown=[("Changes",approval_text(rows,config,total=max(changes+record_fields,len(rows))))])
        summary=_ingest.apply_batch(_norm(target_id),clean,"ai",store())
        _app_tools.notify_ui("targets")
        return personal_scrub(_batch_scrub(summary,clean),store().get_target(_norm(target_id)))
    @server.tool(description="What one import (by import_id from profile_get with include_provenance=true, under imports) added to a profile and still holds: the import (source, format, label, date, who, counts), remaining counts, and its rows (kind value, record, port or stale, a label, the value, the path and record_id). can_undo says whether profile_import_undo can take it out, undo_note says why not. Secret values are hidden.")
    def profile_import_detail(target_id: str,import_id: str) -> dict:
        row=read_row("profile_import_detail",{"target_id":target_id,"import_id":import_id},target_id)
        return import_detail_view(row,import_id,_element_config.load(),target_id)
    @server.tool(description="Undo one import (by import_id) on a profile: removes the values, records and ports it added that are still there and clears the stale marks it set. Values the operator or another import also holds stay. The approval lists what will be removed. profile_import_detail shows it first. Needs Targets > Edit.")
    def profile_import_undo(target_id: str,import_id: str) -> dict:
        precheck("profile_import_undo",{"target_id":target_id,"import_id":import_id})
        row=store().get_target(_norm(target_id))
        if row is None:
            check("profile_import_undo",{"target":_norm(target_id),"import_id":import_id})
            raise ValueError(NOT_FOUND)
        config=_element_config.load()
        view=import_detail_view(row,import_id,config,target_id)
        if not view["can_undo"]:raise ValueError(view["undo_note"])
        check("profile_import_undo",{"target":row.get("name",""),"import_id":_norm(import_id),"label":view["import"]["label"],"remaining":view["remaining"]},shown=[("Removes",import_undo_text(view))])
        undone=mutate(target_id,lambda work:_import_log.undo(work,_norm(import_id)))
        return {"undone":undone,"import_id":_norm(import_id),"target_id":_norm(target_id)}
    @server.tool(description="Remove values from one field of a profile. "+FIELD_HELP+" values lists the values to remove, as text or as their value ids from profile_get. Returns removed and not_found. Needs Targets > Delete.")
    def profile_values_remove(target_id: str,field: str,values: list,record_id: str="") -> dict:
        precheck("profile_values_remove",{"target_id":target_id,"field":field})
        config=_element_config.load()
        hidden=_field_secret(field,config)
        wanted=[_norm(item) for item in _items(values) if _norm(item)][:VALUES_MAX]
        row=gate("profile_values_remove",{"field":field,"record_id":record_id,"values":_shown_values(wanted,hidden)},target_id)
        stored,value_type=_locate_entries(_model.ensure_profile(row),field,record_id)
        entries=[entry for entry in (stored if isinstance(stored,list) else [stored]) if isinstance(entry,dict)]
        ids=[];missing=[]
        for item in wanted:
            found=next((entry for entry in entries if entry.get("id")==item or _values.dedupe_key(value_type,entry.get("value"))==_values.dedupe_key(value_type,item)),None)
            if found is None:missing.append(item)
            elif found.get("id") not in ids:ids.append(found.get("id"))
        removed=mutate(target_id,lambda work:_model.remove_values(work,_norm(field),ids,_norm(record_id))) if ids else 0
        return {"removed":removed,"not_found":[_app_tools.MASK for _item in missing] if hidden else missing}
    @server.tool(description="Remove one record (by section and record_id from profile_get) from a profile. References to it are cleared and its ports stay on the profile without a host. Needs Targets > Delete.")
    def profile_record_remove(target_id: str,section: str,record_id: str) -> bool:
        gate("profile_record_remove",{"section":section,"record_id":record_id},target_id)
        def change(work):
            if not _model.remove_record(work,_norm(section),_norm(record_id)):raise ValueError("That record is not in this profile.")
            return True
        return mutate(target_id,change)
    @server.tool(description="Remove ports (by their ids from profile_get) from a profile. Needs Targets > Delete.")
    def profile_ports_remove(target_id: str,port_ids: list) -> dict:
        ids=[_norm(item) for item in _items(port_ids) if _norm(item)][:_model.PORTS_MAX]
        gate("profile_ports_remove",{"port_ids":ids[:SHOWN_IN_APPROVAL]},target_id)
        return {"removed":mutate(target_id,lambda work:_model.remove_ports(work,ids))}
    def registered(name):
        text=bare_name(name)
        lower=text.lower()
        if not lower:raise ValueError("Name the element.")
        if lower in _element_config.load()["elements"] or any(str(key).lower()==lower for key in store().values):return text
        raise ValueError(f"There is no element {{{text}}}. parameter_list lists them.")
    def masked_view(name):
        view=element_view(name)
        if secret_element(view,view.get("name")):view["choices"]=[dict(choice,value=_app_tools.MASK) for choice in view.get("choices") or []]
        return view
    @server.tool(description="The settings of one element (a {Name} placeholder): value type, multi (several values at once) with join or each and the separator, global choices offered for every profile, feeds (the profile fields it reads its values from), hidden, port statuses for port elements, and whether it is built in. Choices of secret elements are hidden.")
    def element_config_get(name: str) -> dict:
        check("element_config_get",{"name":name})
        return masked_view(registered(name))
    @server.tool(description='Change the settings of one element. Only what you pass changes: multi (true lets a run take several values), multi_mode (join or each), separator (1 to 8 characters, \\n for a new line), choices (the full new list of global choices, e.g. ["/usr/share/wordlists/rockyou.txt"]), feeds (the full new list of catalog paths such as network.ipv4_addresses, or ports, that the element reads), value_type (user elements only; a secret element stays secret, only the operator can change that in the app), hidden (built-in elements only) and port_statuses (port elements). element_config_get shows the current settings.')
    def element_config_set(name: str,multi: bool|None=None,multi_mode: str="",separator: str|None=None,choices: list|None=None,feeds: list|None=None,value_type: str="",hidden: bool|None=None,port_statuses: list|None=None) -> dict:
        precheck("element_config_set",{"name":name})
        text=bare_name(name)
        patch={}
        if multi is not None:patch["multi"]=bool(multi)
        if _norm(multi_mode):patch["multi_mode"]=_norm(multi_mode).lower()
        if separator is not None:patch["separator"]=separator
        if choices is not None:patch["choices"]=list(choices)
        if feeds is not None:patch["feeds"]=[_norm(item) for item in feeds]
        if _norm(value_type):patch["value_type"]=_norm(value_type).lower()
        if hidden is not None:patch["hidden"]=bool(hidden)
        if port_statuses is not None:patch["port_statuses"]=[_norm(item) for item in port_statuses]
        if not patch:raise ValueError("Nothing to change: pass at least one setting.")
        current=_element_config.element(text) if text else None
        if current and current.get("secret") and "value_type" in patch and patch["value_type"]!="secret":raise ValueError(SECRET_TYPE_MESSAGE.format(name=current.get("name") or text))
        secret=secret_element(current,text) if text else False
        check("element_config_set",{"name":text,"changes":{key:(len(value) if key=="choices" and secret else value) for key,value in patch.items()}})
        set_element_config(registered(text),patch)
        _app_tools.notify_ui("targets")
        return masked_view(text)
    @server.tool(description="Reset the settings of one element: a built-in element gets its default settings back (its name stays), a user element loses its type, choices and feeds. A user element of the secret type cannot be reset here: the operator does that in the app.")
    def element_config_reset(name: str) -> dict:
        precheck("element_config_reset",{"name":name})
        text=registered(name)
        current=_element_config.element(text)
        if current and current.get("secret") and not current.get("builtin_id"):raise ValueError(SECRET_TYPE_MESSAGE.format(name=current.get("name") or text))
        check("element_config_reset",{"name":name})
        _element_config.reset_element(text)
        _app_tools.notify_ui("targets")
        return masked_view(text)
    return server
