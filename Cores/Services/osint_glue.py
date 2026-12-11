import html
from datetime import datetime
from Cores.Services import osint_privacy as _privacy
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import view as _view
SELECTION_MAX=200
NOTE_ROWS_MAX=100
NOTES_MAX=2000
PERSONAL_LABEL_KINDS={"person":"name","email":"email","phone":"phone","username":"handle","account":"handle"}
TYPE_LABELS={"organization":"Organization","target":"Target","person":"Person","email":"Email","username":"Username","account":"Account","phone":"Phone","domain":"Domain","host":"Host","asn":"ASN","certificate":"Certificate","document":"Document","image":"Image","breach":"Breach","finding":"Finding"}
TYPE_PLURALS={"organization":"organizations","target":"targets","person":"people","email":"emails","username":"usernames","account":"accounts","phone":"phones","domain":"domains","host":"hosts","asn":"ASNs","certificate":"certificates","document":"documents","image":"images","breach":"breaches","finding":"findings"}
MODES=("masked","full","omitted")
def _audit(event,**fields):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event(event,True,**fields)
    except Exception:pass
def type_label(type_name):return TYPE_LABELS.get(type_name,str(type_name).replace("_"," ").capitalize())
def is_personal(entity):return entity["type"] in PERSONAL_LABEL_KINDS
def mask_account(label):
    handle,joiner,platform=str(label).partition(" on ")
    return _privacy.mask_handle(handle)+joiner+platform if joiner and handle.strip() and " " not in handle.strip() else _privacy.mask_value(label,"handle")
def shown_label(entity,mode):
    if mode=="full" or not is_personal(entity):return entity["label"]
    if mode=="omitted":return _privacy.OMITTED_TEXT
    if entity["type"]=="account":return mask_account(entity["label"])
    return _privacy.mask_value(entity["label"],PERSONAL_LABEL_KINDS[entity["type"]])
def shown_detail(entity,mode):
    if mode=="omitted" and is_personal(entity):return ""
    detail=_view.key_field(entity,False) if not is_personal(entity) and entity["type"]!="breach" else _view.key_field(entity,mode!="full")
    return "" if detail==entity["label"] else detail
def note_mode():return _privacy.report_mode({})
def evidence_of(row,projection,refs):
    wanted=set()
    for ref in refs:wanted|=projection.import_ids.get(ref,set())
    out=[]
    for item in projection.profile["imports"]:
        if isinstance(item,dict) and item.get("id") in wanted and item.get("evidence_uid") and not item.get("undone_at"):
            entry={"evidence_uid":str(item["evidence_uid"]),"caption":("OSINT raw output: "+_model.text(item.get("label") or item.get("source"),160))[:500]}
            if entry["evidence_uid"] not in [found["evidence_uid"] for found in out]:out.append(entry)
    return out
def selection(store,target_id,refs,mode="masked"):
    mode=mode if mode in MODES else "masked"
    refs=_model.clean_refs(refs,SELECTION_MAX)
    if not refs:raise ValueError("Select at least one entity.")
    row=_actions.row_of(store,target_id)
    projection=_view.project(row)
    items=[]
    for ref in refs:
        entity=projection.entities.get(ref)
        if entity is None:raise ValueError("That entity is not in this profile.")
        items.append({"ref":ref,"type":entity["type"],"type_label":type_label(entity["type"]),"label":shown_label(entity,mode),"detail":shown_detail(entity,mode),"personal":is_personal(entity),"sources":list(entity["sources"]),"confidence":entity["confidence"],"first_seen":entity["first_seen"],"last_seen":entity["last_seen"]})
    return {"target":{"id":projection.target_id,"name":_model.text(row.get("name"),200)},"mode":mode,"items":items,"personal":sum(1 for item in items if item["personal"]),"evidence":evidence_of(row,projection,refs),"row":row,"projection":projection}
def _public(found):return {key:value for key,value in found.items() if key not in ("row","projection")}
def preview(store,target_id,refs):return _public(selection(store,target_id,refs,note_mode()))
def item_line(item):
    text=item["type_label"]+": "+item["label"]
    if item["detail"]:text+=" ("+item["detail"]+")"
    extra=[part for part in (", ".join(item["sources"][:4]),item["confidence"] if item["confidence"]!="unrated" else "") if part]
    if extra:text+=" ["+"; ".join(extra)+"]"
    return text
def note_block(store,target_id,refs,stamp=None):
    found=selection(store,target_id,refs,note_mode())
    shown=[item for item in found["items"] if not (found["mode"]=="omitted" and item["personal"])]
    hidden=len(found["items"])-len(shown)
    when=(stamp or datetime.now()).strftime("%Y-%m-%d %H:%M")
    count=len(found["items"])
    head="OSINT: "+found["target"]["name"]+" ("+str(count)+(" entity" if count==1 else " entities")+", "+when+")"
    lines=[item_line(item) for item in shown[:NOTE_ROWS_MAX]]
    if len(shown)>NOTE_ROWS_MAX:lines.append("and "+str(len(shown)-NOTE_ROWS_MAX)+" more")
    if hidden:lines.append(str(hidden)+" personal "+("entry" if hidden==1 else "entries")+" left out: "+_privacy.OMITTED_TEXT)
    foot="Personal values are masked. Open the OSINT view of the profile for the full record." if found["personal"] and found["mode"]=="masked" else ""
    markup="<p><strong>"+html.escape(head,quote=False)+"</strong></p><ul>"+"".join("<li>"+html.escape(line,quote=False)+"</li>" for line in lines)+"</ul>"+("<p><em>"+html.escape(foot,quote=False)+"</em></p>" if foot else "")
    return {"html":markup,"text":"\n".join([head]+["- "+line for line in lines]+([foot] if foot else [])),"head":head,"lines":lines,"foot":foot,"count":count,"personal":found["personal"],"mode":found["mode"],"target":found["target"]}
def notes_list():
    from Cores.Services import notes_service as _notes
    out=[]
    for note in _notes._load_notes(_notes._db_path())[:NOTES_MAX]:
        if note.get("archived"):continue
        out.append({"id":int(note["id"]),"name":_model.text(note.get("note_name"),200),"group":_model.text(note.get("group_name"),200),"updated_at":str(note.get("updated_at") or "")})
    return out
def note_options(store,target_id,refs):
    block=note_block(store,target_id,refs)
    from Cores.Services import notes_service as _notes
    linked=[]
    try:linked=[int(note["id"]) for note in _notes.target_note_list(target_id,store.profile_id)]
    except Exception:linked=[]
    return {"block":block,"notes":notes_list(),"linked":linked}
def add_to_note(notes_api,store,target_id,refs,note_id):
    from Cores import common_db as _common_db
    from Cores import note_targets as _note_targets
    from Cores.Services import notes_service as _notes
    try:note_id=int(note_id)
    except (TypeError,ValueError):raise ValueError("Choose a note.") from None
    if isinstance(note_id,bool) or note_id<1:raise ValueError("Choose a note.")
    block=note_block(store,target_id,refs)
    database=_notes._db_path()
    note=_notes.note_by_id(note_id,database)
    if not note:raise ValueError("That note does not exist any more.")
    if note.get("archived"):raise ValueError("Unarchive the note to add to it.")
    notes_api.append(note_id,block["html"])
    linked=False
    try:
        with _common_db.connection(database,timeout=5) as con:
            _note_targets.add_link(con.cursor(),note_id,store.profile_id,block["target"]["id"])
            con.commit()
        linked=True
    except Exception:linked=False
    _audit("osint_export",mode=block["mode"],format="note",kind="note",reports=0,values=block["count"])
    return {"note":{"id":note_id,"name":_model.text(note.get("note_name"),200)},"count":block["count"],"personal":block["personal"],"mode":block["mode"],"linked":linked}
def _element_states(row):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import resolve as _resolve
    config=_element_config.load()
    names=[definition["name"] for definition in (config.get("elements") or {}).values() if isinstance(definition,dict) and definition.get("name") and not definition.get("hidden") and not definition.get("secret")]
    return _resolve.candidates(row,names,config)
def _entity_values(entity):
    values=[entity["label"]]
    for name in ("value","handle","domain_name","asn"):
        found=entity["fields"].get(name)
        if isinstance(found,str) and found:values.append(found)
    return {" ".join(str(value).lower().split()).lstrip("@") for value in values if value}
def element_options(store,target_id,ref):
    ref=_model.clean_ref(ref)
    row=_actions.row_of(store,target_id)
    entity=_view.project(row).entities.get(ref)
    if entity is None:raise ValueError("That entity is not in this profile.")
    wanted=_entity_values(entity)
    options=[]
    for state in _element_states(row).values():
        if state.get("secret"):continue
        for candidate in state.get("candidates") or []:
            if candidate.get("origin") in ("choice","loot"):continue
            if " ".join(str(candidate.get("value") or "").lower().split()).lstrip("@") in wanted:
                options.append({"element":state["name"],"candidate_id":candidate["id"],"is_default":bool(candidate.get("is_default")) and state.get("state")=="default","multi":bool(state.get("multi")),"candidates":len([item for item in state["candidates"] if item.get("origin") not in ("choice","loot")])})
                break
    options.sort(key=lambda option:option["element"].lower())
    return {"ref":ref,"type":entity["type"],"type_label":type_label(entity["type"]),"label":shown_label(entity,"masked"),"personal":is_personal(entity),"options":options}
def use_as_element(store,target_id,ref,element):
    from Cores.Services.profiles import model as _profile_model
    element=_model.text(element,120)
    if not element:raise ValueError("Choose an element.")
    found=element_options(store,target_id,ref)
    option=next((item for item in found["options"] if item["element"].lower()==element.lower()),None)
    if option is None:raise ValueError("That element does not take this value.")
    def change(work):
        ids=[option["candidate_id"]]
        if option["multi"]:
            pin=_profile_model.ensure_profile(work)["defaults"].get(option["element"].lower())
            ids=[item for item in (pin.get("ids") if isinstance(pin,dict) else []) or [] if item!=option["candidate_id"]]+[option["candidate_id"]]
        return _profile_model.set_default(work,option["element"],ids,"user")
    _actions._mutate(store,target_id,change)
    return {"element":option["element"],"label":found["label"],"multi":option["multi"],"type":found["type"]}
def _project_for(workspace_id,target_id):
    from Cores.Services.projects import store as _projects
    try:state=_policy.authorization(workspace_id,target_id)
    except Exception:return None
    uid=state.get("project_uid") if isinstance(state,dict) else ""
    project=_projects.by_uid(uid) if uid else None
    if not project or project.get("workspace_id")!=workspace_id or project.get("archived"):return None
    return project
def _target_name(workspace_id,target_id):
    try:
        from Cores.Services import targets_service as _targets_service
        row=_targets_service.Store(workspace_id).get_target(target_id)
        return _model.text((row or {}).get("name"),120) or "profile"
    except Exception:return "profile"
def _count_text(count,singular,plural=None):return str(count)+" "+(singular if count==1 else plural or singular+"s")
def project_event(workspace_id,target_id,kind,title,detail=""):
    from Cores.Services.projects import model as _project_model
    from Cores.Services.projects import store as _projects
    try:
        project=_project_for(workspace_id,target_id)
        if project is None:return None
        return _projects.add_event(project["id"],kind,title[:_project_model.EVENT_TITLE_MAX],detail[:_project_model.EVENT_DETAIL_MAX],"target",target_id,"system")
    except Exception:return None
def project_event_import(workspace_id,target_id,result):
    result=result if isinstance(result,dict) else {}
    counts=result.get("counts") if isinstance(result.get("counts"),dict) else {}
    osint=result.get("osint") if isinstance(result.get("osint"),dict) else {}
    def number(source,key):
        try:return max(0,int(source.get(key) or 0))
        except (TypeError,ValueError):return 0
    parts=[_count_text(number(counts,"values_new"),"new value"),_count_text(number(counts,"records_new"),"new record"),_count_text(number(counts,"records_updated"),"updated record")]
    if number(osint,"held"):parts.append(_count_text(number(osint,"held"),"item")+" held for review")
    if number(osint,"credentials"):parts.append(_count_text(number(osint,"credentials"),"credential")+" sent to Loot")
    if number(osint,"history"):parts.append(_count_text(number(osint,"history"),"change")+" in the history")
    source=_model.text(str(result.get("source") or "osint").replace("_"," "),40)
    return project_event(workspace_id,target_id,"osint_import","Imported OSINT results ("+source+") into "+_target_name(workspace_id,target_id),", ".join(parts))
def project_event_review(workspace_id,target_id,action,outcome):
    outcome=outcome if isinstance(outcome,dict) else {}
    def number(key):
        try:return max(0,int(outcome.get(key) or 0))
        except (TypeError,ValueError):return 0
    kept=number("kept");merged=number("merged");skipped=number("skipped")
    if not kept+merged+skipped:return None
    parts=[text for text in ((str(kept)+" kept") if kept else "",(str(merged)+" merged") if merged else "",(str(skipped)+" skipped") if skipped else "",(str(number("not_keepable"))+" could not be kept") if number("not_keepable") else "") if text]
    return project_event(workspace_id,target_id,"osint_review","Reviewed OSINT results ("+_model.text(action,20)+") in "+_target_name(workspace_id,target_id),", ".join(parts))
