import hashlib,json
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import detect as _detect
from Cores.Services.osint import images as _images
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import nodes as _nodes
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import view as _view
KINDS=("retype","link","merge")
ACTIONS=("accept","dismiss")
STATUSES=("open","accepted","dismissed")
OPEN_MAX=300
MENTIONS_MAX=5
TEXT_MAX=400
RETYPE_FROM=("username","domain","host","email","phone","account","asn","document","person")
RETYPE_RECORD_SECTIONS=("identity","domains","hosts","asns","employees","documents","social_accounts")
COLUMNS=("id","ref","kind","signature","text","confidence","proposed","status","created_at","decided_at")
GONE="That suggestion is no longer waiting."
def _audit(action,target_id,kept,skipped):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event("osint_review",True,action=action,profile=target_id,kept=kept,skipped=skipped)
    except Exception:pass
def _signature(ref,kind,key):return hashlib.sha1("|".join((ref,kind,key)).encode("utf-8")).hexdigest()
def _type_label(type_name):
    from Cores.Services.osint import studio as _studio
    return _studio.TYPE_LABELS.get(type_name,type_name.capitalize())
def _article(word):return ("an " if word[:1].lower() in "aeiou" and not word.lower().startswith(("us","ur","uni")) else "a ")+word
def _phrase(match):
    reason=match["reason"]
    if match["kind"] in ("handle","phone","asn","profile_url"):return {"handle":"a handle","phone":"a phone number","asn":"an AS number"}.get(match["kind"]) or _article(match["label"])
    if reason.startswith(("A ","An ")):return reason[0].lower()+reason[1:]
    return _article(match["label"].lower())
def match_key(match):
    kind=match["entity_type"];value=match["normalized"]
    if kind=="phone":return (kind,"".join(char for char in value if char.isdigit()))
    if kind=="username":return (kind,value.lstrip("@").lower())
    if kind=="account":return (kind,value.lower().rstrip("/"))
    return (kind,value.lower())
def entity_keys(entity):
    kind=entity["type"];label=entity["label"];fields=entity.get("fields") or {}
    keys=[]
    if kind in ("domain","asn"):keys.append((kind,label.lower().lstrip("*.")))
    elif kind=="host":
        keys.append((kind,label.lower()))
        for name in ("ipv4_addresses","ipv6_addresses","hostnames"):
            found=fields.get(name) or []
            for value in found if isinstance(found,list) else [found]:keys.append((kind,str(value).lower()))
    elif kind=="email":keys.append((kind,label.lower()))
    elif kind=="phone":keys.append((kind,"".join(char for char in label if char.isdigit())))
    elif kind=="username":keys.append((kind,label.lower().lstrip("@")))
    elif kind=="account":
        if fields.get("profile_url"):keys.append((kind,str(fields["profile_url"]).lower().rstrip("/")))
        if isinstance(fields.get("handle"),str) and fields["handle"].strip("@ "):keys.append(("username",fields["handle"].strip("@ ").lower()))
    elif kind=="person":keys.append((kind,label.lower()))
    return [key for key in dict.fromkeys(keys) if key[1]]
def _index(projection):
    index={}
    for ref,entity in projection.entities.items():
        if ref==projection.root or entity["type"]=="text":continue
        for key in entity_keys(entity):index.setdefault(key,[]).append(ref)
    return index
def _shown(entity,masked):return _view.masked_label(entity) if masked and entity["type"] in _model.PERSONAL_LABEL_TYPES else entity["label"]
def _mask_value(match,masked):
    if not masked or match["entity_type"] not in _model.PERSONAL_LABEL_TYPES:return match["normalized"]
    return _view.masked_label({"type":match["entity_type"],"label":match["normalized"]})
def _candidate(ref,kind,key,confidence,proposed,text,masked_text):return {"ref":ref,"kind":kind,"signature":_signature(ref,kind,key),"confidence":confidence,"proposed":dict(proposed,masked_text=masked_text[:TEXT_MAX]),"text":text[:TEXT_MAX]}
def _linked(pairs,first,second):return (first,second) in pairs or (second,first) in pairs
def _text_candidates(projection,index,pairs,entity,out):
    ref=entity["ref"];value=str((entity.get("fields") or {}).get("text") or "")
    whole=_detect.best(value,True) if "\n" not in value and len(value)<=_detect.VALUE_MAX else None
    if whole is not None and whole["confidence"]=="sure":
        key=match_key(whole)
        found=[other for other in index.get(key,[])+(index.get(("host",key[1]),[]) if key[0]=="domain" else []) if other!=ref]
        if found:
            other=projection.entities[found[0]]
            sentence=lambda masked:"This matches "+_type_label(other["type"]).lower()+" "+_shown(other,masked)+". Merge the note into it?"
            out.append(_candidate(ref,"merge","into:"+found[0],"sure",{"into_ref":found[0],"type":other["type"]},sentence(False),sentence(True)))
            return
        target=whole["entity_type"]
        sentence=lambda masked:_mask_value(whole,masked)+" looks like "+_phrase(whole)+". Make it "+_article(_type_label(target))+"?"
        out.append(_candidate(ref,"retype",target+":"+key[1],"sure",{"type":target,"value":value.strip() if target=="account" else whole["normalized"].lstrip("@") if whole["kind"]=="handle" else whole["normalized"],"detected":whole["kind"],"label":whole["label"]},sentence(False),sentence(True)))
        return
    try:items=_detect.scan(value,50)["items"]
    except ValueError:return
    made=0
    for item in items:
        if not item["entity_type"] or item["confidence"]!="sure" or made>=MENTIONS_MAX:continue
        for other_ref in index.get(match_key(item),[])[:1]:
            if _linked(pairs,ref,other_ref):continue
            other=projection.entities[other_ref]
            sentence=lambda masked,other=other:"This note mentions "+_type_label(other["type"]).lower()+" "+_shown(other,masked)+". Link them?"
            out.append(_candidate(ref,"link","to:"+other_ref,"sure",{"to_ref":other_ref,"relation":"mentions","type":other["type"]},sentence(False),sentence(True)))
            made+=1
def _retypable(entity):
    parsed=_model.parse_ref(entity["ref"])
    if entity["type"] not in RETYPE_FROM:return False
    if parsed["kind"]=="val":return True
    return parsed["kind"]=="rec" and parsed["section"] in RETYPE_RECORD_SECTIONS
def _same_shape(first,second):
    one=_model.parse_ref(first);two=_model.parse_ref(second)
    return one["kind"]==two["kind"] and one["kind"] in ("rec","val") and (one["kind"]=="val" or one["section"]==two["section"])
def _entity_candidates(projection,index,pairs,entity,out):
    ref=entity["ref"]
    found=_detect.best(entity["label"],True)
    if found is not None and found["confidence"]=="sure" and found["entity_type"]!=entity["type"] and _retypable(entity) and not (entity["type"]=="domain" and found["entity_type"]=="host"):
        target=found["entity_type"]
        if not (entity["type"]=="host" and target=="domain"):
            sentence=lambda masked:_shown(entity,masked)+" is filed as "+_article(_type_label(entity["type"]).lower())+" but looks like "+_phrase(found)+". Make it "+_article(_type_label(target))+"?"
            out.append(_candidate(ref,"retype",target+":"+match_key(found)[1],"sure",{"type":target,"value":entity["label"] if target=="account" else found["normalized"],"detected":found["kind"],"label":found["label"],"from_type":entity["type"]},sentence(False),sentence(True)))
            return
    for key in entity_keys(entity):
        if key[0]!=entity["type"]:continue
        for other_ref in index.get(key,[]):
            other=projection.entities[other_ref]
            if other_ref==ref or other["type"]!=entity["type"] or _linked(pairs,ref,other_ref):continue
            if other.get("review") and other_ref<ref:continue
            merge=_same_shape(ref,other_ref)
            sentence=lambda masked,other=other,merge=merge:"This matches "+_type_label(other["type"]).lower()+" "+_shown(other,masked)+". "+("Merge them?" if merge else "Link them?")
            if merge:out.append(_candidate(ref,"merge","into:"+other_ref,"sure",{"into_ref":other_ref,"type":other["type"]},sentence(False),sentence(True)))
            else:out.append(_candidate(ref,"link","to:"+other_ref,"sure",{"to_ref":other_ref,"relation":"same_as","type":other["type"]},sentence(False),sentence(True)))
            return
def candidates(projection,stored_links):
    index=_index(projection)
    pairs={(link["from"],link["to"]) for link in stored_links}|{(link["from"],link["to"]) for link in projection.links}
    out=[]
    for ref,entity in projection.entities.items():
        if len(out)>=OPEN_MAX:break
        if ref==projection.root:continue
        if entity["type"]=="text":_text_candidates(projection,index,pairs,entity,out)
        elif entity.get("review") and ref.startswith(("rec:","val:")):_entity_candidates(projection,index,pairs,entity,out)
    return out[:OPEN_MAX]
def _view_row(row):
    item=dict(zip(COLUMNS,row))
    try:proposed=json.loads(item["proposed"])
    except (TypeError,ValueError):proposed={}
    proposed=proposed if isinstance(proposed,dict) else {}
    masked=str(proposed.pop("masked_text","") or item["text"])
    return {"id":int(item["id"]),"ref":item["ref"],"kind":item["kind"],"text":item["text"],"masked_text":masked,"confidence":item["confidence"],"proposed":proposed,"status":item["status"],"created_at":item["created_at"]}
def _select(con,workspace_id,target_id,status="open"):
    return [_view_row(row) for row in con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintSuggestions WHERE workspace_id=? AND target_id=? AND status=? ORDER BY id",(workspace_id,target_id,status)).fetchall()]
def list_open(workspace_id,target_id,refs=None,con=None):
    if con is None:
        if not _model.tables_ready():return []
        with _model.connection() as own:return list_open(workspace_id,target_id,refs,own)
    items=_select(con,workspace_id,target_id)
    return [item for item in items if item["ref"] in refs] if refs is not None else items
def count_open(workspace_id,target_id):
    if not _model.tables_ready():return 0
    with _model.connection() as con:return int(con.execute("SELECT COUNT(*) FROM OsintSuggestions WHERE workspace_id=? AND target_id=? AND status='open'",(workspace_id,target_id)).fetchone()[0])
def sync(workspace_id,target_id,found,known_refs,con):
    rows=con.execute("SELECT id,signature,status,ref FROM OsintSuggestions WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchall()
    wanted={item["signature"]:item for item in found}
    seen=set()
    for row_id,signature,status,ref in rows:
        seen.add(signature)
        if (status=="open" and signature not in wanted) or (status!="open" and ref not in known_refs):con.execute("DELETE FROM OsintSuggestions WHERE id=?",(int(row_id),))
    stamp=_model.now()
    for signature,item in wanted.items():
        if signature in seen:continue
        con.execute("INSERT OR IGNORE INTO OsintSuggestions(workspace_id,target_id,ref,kind,signature,text,confidence,proposed,status,created_at) VALUES(?,?,?,?,?,?,?,?,'open',?)",(workspace_id,target_id,item["ref"],item["kind"],signature,item["text"],item["confidence"],json.dumps(item["proposed"],ensure_ascii=False,separators=(",",":")),stamp))
def refresh(store,target_id,refs=None):
    workspace_id=store.profile_id
    if not _model.tables_ready():return []
    return sync_projection(workspace_id,_view.project(_actions.row_of(store,target_id),workspace_id),refs)
def sync_projection(workspace_id,projection,refs=None):
    if not _model.tables_ready():return []
    target_id=projection.target_id
    with _model.connection() as con:
        found=candidates(projection,_links.list_for(workspace_id,target_id,con))
        sync(workspace_id,target_id,found,set(projection.entities),con)
        return list_open(workspace_id,target_id,refs,con)
def suggestions(store,target_id):
    items=refresh(store,target_id)
    return {"items":items,"total":len(items),"settings":_model.studio_settings(),"writable":_model.tables_ready() and _policy.authorization(store.profile_id,target_id)["state"]=="authorized"}
def _mark(workspace_id,target_id,suggestion_id,status):
    with _model.connection() as con:con.execute("UPDATE OsintSuggestions SET status=?,decided_at=? WHERE workspace_id=? AND target_id=? AND id=?",(status,_model.now(),workspace_id,target_id,int(suggestion_id)))
def _take(workspace_id,target_id,suggestion_id):
    with _model.connection() as con:row=con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintSuggestions WHERE workspace_id=? AND target_id=? AND id=? AND status='open'",(workspace_id,target_id,int(suggestion_id))).fetchone()
    if not row:raise ValueError(GONE)
    return _view_row(row)
def find(workspace_id,suggestion_id):
    with _model.connection() as con:row=con.execute("SELECT target_id FROM OsintSuggestions WHERE workspace_id=? AND id=?",(workspace_id,int(suggestion_id))).fetchone()
    if not row:raise ValueError(GONE)
    return str(row[0])
def _move_refs(workspace_id,target_id,old_ref,new_ref):
    from Cores.Services.osint import studio as _studio
    with _model.connection() as con:
        _links.replace_ref(workspace_id,target_id,old_ref,new_ref,con)
        _images.move_ref(workspace_id,target_id,old_ref,new_ref,con)
    _studio.move_pin(workspace_id,target_id,old_ref,new_ref)
def _drop_node(workspace_id,target_id,ref):
    with _model.connection() as con:
        _nodes.remove(workspace_id,target_id,[_nodes.node_id_of(ref)],con)
        _links.drop_refs(workspace_id,target_id,[ref],con)
def _accept_retype(store,target_id,item,projection):
    from Cores.Services.osint import studio as _studio
    workspace_id=store.profile_id;ref=item["ref"];proposed=item["proposed"]
    type_name=_studio.clean_type(proposed.get("type"),tuple(name for name in _model.CREATE_TYPES if name!="text"))
    made=_studio.create_typed(store,target_id,type_name,str(proposed.get("value") or ""),None,"operator","Accepted suggestion")
    if not made["ref"]:return {"held":bool(made["held"]),"entity":None,"message":_studio.HELD_MESSAGE if made["held"] else "Nothing new was added."}
    if made["ref"]!=ref:
        _move_refs(workspace_id,target_id,ref,made["ref"])
        if ref.startswith("txt:"):_drop_node(workspace_id,target_id,ref)
        else:_actions.delete(store,target_id,[ref])
    fresh=_view.project(_actions.row_of(store,target_id),workspace_id)
    return {"held":False,"entity":_studio._entity_out(workspace_id,fresh,made["ref"])}
def _accept_merge(store,target_id,item,projection):
    from Cores.Services.osint import studio as _studio
    workspace_id=store.profile_id;ref=item["ref"];into_ref=_model.clean_ref(item["proposed"].get("into_ref"))
    if into_ref not in projection.entities:raise ValueError("That entity is not in this profile.")
    if ref.startswith("txt:"):
        _move_refs(workspace_id,target_id,ref,into_ref)
        _drop_node(workspace_id,target_id,ref)
    else:_actions.merge(store,target_id,into_ref,ref)
    fresh=_view.project(_actions.row_of(store,target_id),workspace_id)
    return {"held":False,"entity":_studio._entity_out(workspace_id,fresh,into_ref)}
def _accept_link(store,target_id,item,projection):
    proposed=item["proposed"]
    link=_actions.link_add(store,target_id,item["ref"],proposed.get("to_ref"),proposed.get("relation") or "related_to")
    return {"held":False,"entity":None,"link":link}
def decide(store,target_id,suggestion_id,action):
    workspace_id=store.profile_id
    action=_model.text(action,20).lower()
    if action not in ACTIONS:raise ValueError("Choose accept or dismiss.")
    suggestion_id=_model.clean_ids([suggestion_id],1)[0]
    _model.require_unlocked()
    _actions.row_of(store,target_id)
    item=_take(workspace_id,target_id,suggestion_id)
    if action=="dismiss":
        _mark(workspace_id,target_id,suggestion_id,"dismissed")
        _audit("skip",target_id,0,1)
        return {"ok":True,"id":suggestion_id,"action":action,"status":"dismissed","held":False,"entity":None}
    _policy.require_write(workspace_id,target_id)
    projection=_view.project(_actions.row_of(store,target_id),workspace_id)
    if item["ref"] not in projection.entities:
        _mark(workspace_id,target_id,suggestion_id,"dismissed")
        raise ValueError(GONE)
    result={"retype":_accept_retype,"merge":_accept_merge,"link":_accept_link}[item["kind"]](store,target_id,item,projection)
    _mark(workspace_id,target_id,suggestion_id,"accepted")
    _audit("accept",target_id,1,0)
    return dict({"ok":True,"id":suggestion_id,"action":action,"status":"accepted","kind":item["kind"]},**result)
