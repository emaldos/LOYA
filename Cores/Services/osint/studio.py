import base64,copy
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import complete as _complete
from Cores.Services.osint import detect as _detect
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import images as _images
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import nodes as _nodes
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import quick as _quick
from Cores.Services.osint import view as _view
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _profile_model
NODE_LABEL="Graph node"
IMAGE_LABEL="Image"
FIELDS_MAX=40
SECRET_NOTE="OSINT graph"
SECRET_MESSAGE="That looks like a secret. It went to Loot and was not put in the graph."
GPS_MESSAGE="The image was added. Its GPS position is held for review."
HELD_MESSAGE="This item is held for review. Open the review queue to keep or skip it."
TYPE_LABELS={"text":"Text note","person":"Person","email":"Email","phone":"Phone","domain":"Domain","host":"Host","account":"Account","username":"Username","asn":"ASN","document":"Document","image":"Image","breach":"Breach","certificate":"Certificate","organization":"Organization","target":"Target","finding":"Finding"}
RECORD_SECTIONS={"person":"employees","account":"social_accounts","username":"identity","domain":"domains","host":"hosts","asn":"asns","document":"documents","image":"documents","breach":"breaches","certificate":"certificates"}
PEOPLE=("person",);ROOTS=("organization","target");ANY=_model.NODE_TYPES
RELATION_FIT={"works_for":((PEOPLE,ROOTS),),"member_of":((("person","account","username"),ROOTS),),"has_email":((("person","organization","target","account"),("email",)),),"has_phone":((("person","organization","target"),("phone",)),),"has_account":((("person","organization","target","email","username","phone"),("account",)),),"uses_username":((("person","account","email"),("username",)),),"owns_domain":((("organization","target","person"),("domain",)),),"registered_to":((("domain","asn","certificate"),("organization","target","person","email")),),"resolves_to":((("domain",),("host",)),),"announced_by":((("host",),("asn",)),),"issued_for":((("certificate",),("domain","host")),),"authored":((("person","username","account"),("document","image")),),"appears_in":((("person","email","username","account","phone"),("breach","document","image")),),"mentions":((("document","image","finding","text","breach"),ANY),),"located_at":((("person","organization","target","host","image","document"),("text",)),)}
RELATION_ORDER=("has_email","has_phone","has_account","uses_username","works_for","member_of","owns_domain","resolves_to","announced_by","issued_for","registered_to","authored","appears_in","mentions","located_at","same_as","related_to")
LINKED_TYPES={"person":("account","email","phone","image","username"),"organization":("person","domain","account","email","phone"),"target":("person","domain","account","host"),"domain":("host","email","domain"),"host":("domain","asn","certificate"),"email":("account","person","breach"),"username":("account","person","breach"),"account":("username","person","image"),"phone":("person","account"),"asn":("host","domain"),"certificate":("domain","host"),"document":("person","image"),"image":("person","document"),"breach":("email","username","person"),"finding":("host","domain"),"text":("person","domain","host")}
PLACED={("email","has_email"):"work_emails",("phone","has_phone"):"work_phones",("username","uses_username"):"work_account_names"}
LINKED_LABELS={("domain","domain"):"Subdomain",("person","image"):"Photo",("account","image"):"Profile picture"}
def _audit(event,**fields):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event(event,True,**fields)
    except Exception:pass
def clean_type(value,allowed=_model.CREATE_TYPES):
    name=_model.text(value,30).lower()
    if name not in allowed:raise ValueError("Choose a node type: "+", ".join(allowed)+".")
    return name
def _fits(relation,from_type,to_type):
    if relation=="related_to":return True
    if relation=="same_as":return from_type==to_type
    return any(from_type in sources and to_type in targets for sources,targets in RELATION_FIT.get(relation,()))
def relations_for(from_type,to_type):
    from_type=clean_type(from_type,_model.NODE_TYPES);to_type=clean_type(to_type,_model.NODE_TYPES)
    forward=[];backward=[];rest=[]
    for relation in RELATION_ORDER:
        if relation in ("same_as","related_to"):continue
        if _fits(relation,from_type,to_type):forward.append(relation)
        elif _fits(relation,to_type,from_type):backward.append(relation)
        else:rest.append(relation)
    tail=(["same_as"] if from_type==to_type else [])+["related_to"]
    late=[] if from_type==to_type else ["same_as"]
    ordered=[(relation,True,False) for relation in forward]+[(relation,True,True) for relation in backward]+[(relation,True,False) for relation in tail]+[(relation,False,False) for relation in rest+late]
    return {"relations":[{"key":relation,"label":_model.RELATION_LABELS[relation],"fit":fit,"reverse":reverse,"symmetric":relation in _model.SYMMETRIC_RELATIONS} for relation,fit,reverse in ordered],"suggested":ordered[0][0]}
def linked_types(type_name):
    type_name=clean_type(type_name,_model.NODE_TYPES)
    keys=list(LINKED_TYPES.get(type_name,()))+["text"]
    return {"types":[{"key":key,"label":LINKED_LABELS.get((type_name,key),TYPE_LABELS[key])} for key in dict.fromkeys(keys)]}
def _record_fields(type_name,fields):
    section_id=RECORD_SECTIONS.get(type_name)
    if not fields:return {}
    if not isinstance(fields,dict) or len(fields)>FIELDS_MAX:raise ValueError("Send the fields as a short list of names and values.")
    if not section_id:raise ValueError("A "+TYPE_LABELS[type_name].lower()+" node has no fields.")
    out={}
    for name,value in fields.items():
        name=_model.text(name,60)
        spec=_catalog.field(section_id+"."+name)
        if spec is None:raise ValueError("Unknown field "+name+" for a "+TYPE_LABELS[type_name].lower()+".")
        if name.lower() in _policy.CREDENTIAL_KEYS or isinstance(value,dict):raise ValueError("That field cannot be set here.")
        if value in (None,"",[]):continue
        out[name]=value
    return out
def typed_batch(type_name,value,fields=None):
    if type_name=="image":batch={"records":{"documents":[{"match":{"title":value},"fields":{"title":value,"document_type":"Image"}}]}}
    elif type_name=="certificate":batch={"records":{"certificates":[{"match":{"common_name":value},"fields":{"common_name":value}}]}}
    else:batch=_quick.entity_batch({"type":type_name,"value":value})
    if not batch:raise ValueError("A "+type_name+" cannot be made here.")
    extra=_record_fields(type_name,fields)
    if extra:
        record=batch["records"][RECORD_SECTIONS[type_name]][0]
        for name,item in extra.items():record["fields"].setdefault(name,item)
    return batch
def _find(projection,type_name,value,import_id):
    ref=_quick.find_ref(projection,{"type":type_name,"value":value})
    if ref:return ref
    for found,entity in projection.entities.items():
        if entity["type"]==type_name and import_id and import_id in projection.import_ids.get(found,()):return found
    return ""
def create_typed(store,target_id,type_name,value,fields=None,by="operator",label=NODE_LABEL,placed=None):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import ingest as _ingest
    value=_model.text(value,300)
    if not value:raise ValueError("Give the node a value.")
    row=_actions.row_of(store,target_id)
    source="ai" if by=="ai" else "manual"
    batch={"records":{"employees":[{"record_id":placed["record_id"],"fields":{placed["field"]:[value]}}]}} if placed else typed_batch(type_name,value,fields)
    clean=_ingest.normalize_batch(dict(batch,source=source,format="quick_add",label=label))
    work=copy.deepcopy(row)
    trial=_ingest.run(work,clean,_profile_model.add_import(work,source,"quick_add",label,"operator"),_element_config.load())
    if trial["invalid"]:raise ValueError("That value is not a valid "+TYPE_LABELS[type_name].lower()+".")
    summary=_policy.commit(store,target_id,clean,"ai" if by=="ai" else "operator",True,by=="ai",{"names_ok":True})
    projection=_view.project(_actions.row_of(store,target_id),store.profile_id)
    ref=_find(projection,type_name,value,summary["import_id"])
    held=int(summary["osint"]["held"])
    return {"ref":ref,"held":held>0 and not ref,"held_count":held,"held_reasons":summary["osint"]["held_reasons"],"import_id":summary["import_id"],"projection":projection}
def _entity_out(workspace_id,projection,ref):
    entity=projection.entities.get(ref)
    if entity is None:return None
    return _complete.enrich(dict(entity),_complete.thumb_refs(workspace_id,projection.target_id),_complete.owned_refs(workspace_id,projection))
def _pin(workspace_id,target_id,ref,position):
    if not isinstance(position,dict):return False
    try:x,y=float(position.get("x")),float(position.get("y"))
    except (TypeError,ValueError):return False
    pins=dict(_graph.layout_get(workspace_id,target_id)["pins"])
    pins[ref]=[x,y]
    try:return bool(_graph.layout_save(workspace_id,target_id,pins)["saved"])
    except Exception:return False
def move_pin(workspace_id,target_id,old_ref,new_ref):
    try:
        pins=dict(_graph.layout_get(workspace_id,target_id)["pins"])
        if old_ref not in pins:return False
        point=pins.pop(old_ref)
        if new_ref:pins.setdefault(new_ref,point)
        return bool(_graph.layout_save(workspace_id,target_id,pins)["saved"])
    except Exception:return False
def _clean_link(link):
    if link in (None,"",{}):return None
    if not isinstance(link,dict):raise ValueError("Send the link as the other entity and a relation.")
    direction=_model.text(link.get("direction"),10).lower()
    if not direction and isinstance(link.get("reversed"),bool):direction="out" if link["reversed"] else "in"
    if direction not in ("","out","in"):raise ValueError("The link direction is out or in.")
    return {"to_ref":_model.clean_ref(link.get("to_ref")),"relation":_model.clean_relation(link.get("relation") or "related_to"),"direction":direction,"confidence":_model.clean_confidence(link.get("confidence") or ""),"note":_model.clean_note(link.get("note"))}
def _link_new(store,target_id,projection,new_ref,link,by):
    other=projection.entities.get(link["to_ref"])
    new_type=projection.entities[new_ref]["type"];other_type=other["type"] if other else ""
    reverse=link["direction"]=="in" or (not link["direction"] and other_type and not _fits(link["relation"],new_type,other_type) and _fits(link["relation"],other_type,new_type))
    from_ref,to_ref=(link["to_ref"],new_ref) if reverse else (new_ref,link["to_ref"])
    return _actions.link_add(store,target_id,from_ref,to_ref,link["relation"],link["confidence"],link["note"],by)
def _store_secrets(workspace_id,target_id,secrets):
    wanted=[{"secret":item["value"],"kind":item["loot_kind"],"source":"manual"} for item in secrets if item["loot_kind"]]
    if not wanted:return []
    from Cores.Services import loot_service as _loot
    result=_loot.add_bulk([dict(item,username="",hash_type="",note=SECRET_NOTE) for item in wanted],target_id,"manual",workspace_id,"")
    return [str(loot_id) for loot_id in result.get("ids") or [] if loot_id is not None]
def node_create(store,target_id,type_name,value,fields=None,position=None,link=None,by="operator"):
    from Cores.Services.osint import suggest as _suggest
    workspace_id=store.profile_id
    type_name=clean_type(type_name or "text")
    link=_clean_link(link)
    if not isinstance(value,str):raise ValueError("Give the node a value.")
    _actions.row_of(store,target_id)
    _policy.require_write(workspace_id,target_id)
    placed=None
    if link:
        known,projection=_actions._known_refs(store,target_id)
        _actions._check_ref(store,link["to_ref"],known,projection.root)
        owner=_model.parse_ref(link["to_ref"])
        if owner["kind"]=="rec" and owner["section"]=="employees" and (type_name,link["relation"]) in PLACED and not fields:placed={"record_id":owner["id"],"field":PLACED[(type_name,link["relation"])]}
    raw=value.replace("\x00","")
    if not raw.strip():raise ValueError("Give the node a value.")
    if type_name=="text":_nodes.clean_value(raw)
    elif len(raw.strip())>_model.TEXT_MAX:raise ValueError(f"Keep the value to {_model.TEXT_MAX} characters.")
    secrets=_detect.secrets_in(raw)
    secret_out=None
    if secrets:
        loot_ids=_store_secrets(workspace_id,target_id,secrets)
        secret_out={"count":len(secrets),"loot_ids":loot_ids,"labels":sorted({item["label"] for item in secrets}),"message":SECRET_MESSAGE}
        _audit("osint_import",tool="manual",profile=target_id,source="manual",counts={"credential":len(loot_ids)})
        raw=_detect.redact(raw,secrets)
        if not raw.replace("[redacted]","").strip(" \n\t:=,;.-") or type_name!="text":return {"ok":True,"entity":None,"link":None,"held":False,"suggestions":[],"secret":secret_out,"message":SECRET_MESSAGE}
    out={"ok":True,"entity":None,"link":None,"held":False,"suggestions":[],"applied":[]}
    if secret_out:out["secret"]=secret_out
    if type_name=="text":
        node=_nodes.add(workspace_id,target_id,raw,by)
        ref=node["ref"]
        _audit("osint_review",action="add",profile=target_id,kept=1,skipped=0)
        projection=_view.project(_actions.row_of(store,target_id),workspace_id)
    else:
        made=create_typed(store,target_id,type_name,raw,fields,by,NODE_LABEL,placed)
        ref=made["ref"];projection=made["projection"]
        if not ref:
            out.update(held=bool(made["held"]),held_reasons=made["held_reasons"],message=HELD_MESSAGE if made["held"] else "Nothing new was added.")
            return out
    if position is not None:out["pinned"]=_pin(workspace_id,target_id,ref,position)
    if link and placed:out["link"]=next((dict(found) for found in projection.links if {found["from"],found["to"]}=={ref,link["to_ref"]}),None)
    if link and not out["link"]:out["link"]=_link_new(store,target_id,projection,ref,link,by)
    items=_suggest.refresh(store,target_id,[ref])
    if type_name=="text" and _model.studio_settings()["apply_sure_suggestions"] and by!="ai":
        for item in [item for item in items if item["kind"]=="retype" and item["confidence"]=="sure"][:1]:
            try:decided=_suggest.decide(store,target_id,item["id"],"accept")
            except ValueError:continue
            out["applied"].append({"id":item["id"],"kind":item["kind"],"text":item["text"],"held":decided.get("held",False)})
            if decided.get("entity"):
                ref=decided["entity"]["ref"]
            elif decided.get("held"):out.update(held=True,message=HELD_MESSAGE)
        if out["applied"]:
            projection=_view.project(_actions.row_of(store,target_id),workspace_id)
            items=_suggest.list_open(workspace_id,target_id,[ref])
    out["entity"]=_entity_out(workspace_id,projection,ref)
    out["suggestions"]=items
    return out
def _unique_title(projection,name):
    taken={entity["label"].lower() for entity in projection.entities.values() if entity["type"] in ("image","document")}
    if name.lower() not in taken:return name
    for number in range(2,1000):
        candidate=name+" ("+str(number)+")"
        if candidate.lower() not in taken:return candidate
    raise ValueError("Rename the image first: too many share this name.")
def image_attach(store,target_id,raw,name,ref="",by="operator"):
    from Cores.Services import evidence_service as _evidence
    from Cores.Services.profiles import ingest as _ingest
    workspace_id=store.profile_id
    row=_actions.row_of(store,target_id)
    state=_policy.require_write(workspace_id,target_id)
    ref=_model.clean_ref(ref) if ref else ""
    projection=_view.project(row,workspace_id)
    if ref and (ref not in projection.entities or ref.startswith("txt:")):raise ValueError("That entity is not in this profile.")
    keep_gps=bool(_model.settings()["keep_gps"])
    ready=_images.prepare(raw,keep_gps)
    title=_unique_title(projection,_images.clean_name(name))
    saved=_evidence.save_image(title,base64.b64encode(ready["stored"]).decode("ascii"),"OSINT image: "+title,state.get("project_uid",""))
    evidence_uid=str(saved.get("uid") or "")
    meta=ready["meta"]
    lines=[label+": "+value for label,value in meta["fields"].items()]+["Size: "+str(ready["width"])+" x "+str(ready["height"])+" px"]
    fields={"title":title,"document_type":"Image","file_hash":ready["sha256"],"evidence_uid":evidence_uid,"metadata_summary":"\n".join(lines)}
    if meta["fields"].get("Software"):fields["software"]=[meta["fields"]["Software"]]
    if meta["fields"].get("Artist"):fields["authors"]=[meta["fields"]["Artist"]]
    if meta["gps"]:fields["extra"]=[{"label":"GPS position","value":meta["gps"]}]
    clean=_ingest.normalize_batch({"source":"manual","format":"image","label":IMAGE_LABEL+" "+title,"records":{"documents":[{"match":{"title":title},"fields":fields}]}})
    try:summary=_policy.commit(store,target_id,clean,"ai" if by=="ai" else "operator",True,False,{})
    except ValueError:
        _policy._undo_side_stores([],evidence_uid)
        raise
    projection=_view.project(_actions.row_of(store,target_id),workspace_id)
    image_ref=_find(projection,"image",title,summary["import_id"])
    if not image_ref:
        _policy._undo_side_stores([],evidence_uid)
        raise ValueError("The image could not be added to the profile.")
    link=None
    with _model.connection() as con:
        _images.save_thumb(workspace_id,target_id,image_ref,ready["thumb_mime"],ready["thumb"],evidence_uid,con)
        if ref and ref!=projection.root:_images.save_thumb(workspace_id,target_id,ref,ready["thumb_mime"],ready["thumb"],evidence_uid,con)
    if ref:
        owner=projection.entities[ref]["type"]
        relation="appears_in" if _fits("appears_in",owner,"image") else "related_to"
        link=_links.add(workspace_id,target_id,ref,image_ref,relation,"","","manual",summary["import_id"],"ai" if by=="ai" else "operator")
        _audit("osint_link",action="add",profile=target_id,relation=relation,count=1)
    return {"ok":True,"entity":_entity_out(workspace_id,projection,image_ref),"thumbnail":_images.data_uri(ready["thumb_mime"],ready["thumb"]),"link":link,"attached_to":ref,"evidence_uid":evidence_uid,"gps":{"found":meta["has_gps"],"kept":meta["has_gps"] and keep_gps,"held":int(summary["osint"]["held"])},"held":False,"message":GPS_MESSAGE if int(summary["osint"]["held"]) else ""}
def summary(store,target_id):
    from Cores.Services.osint import held as _held
    from Cores.Services.osint import suggest as _suggest
    workspace_id=store.profile_id
    row=_actions.row_of(store,target_id)
    projection=_view.project(row,workspace_id)
    waiting=len(_suggest.refresh(store,target_id)) if _model.tables_ready() else 0
    out=_complete.summary(workspace_id,projection,_held.counts(workspace_id,target_id)["total"],waiting)
    out["settings"]=_model.studio_settings()
    out["writable"]=_model.tables_ready() and _policy.authorization(workspace_id,target_id)["state"]=="authorized"
    return out
