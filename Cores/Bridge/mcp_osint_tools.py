from Cores.Bridge import mcp_app_tools as _app_tools
from Cores.Bridge import mcp_approval as _approval
from Cores.Services import ai_service as _ai
from Cores.Services import osint_ai as _osint_ai
READ_KEY="osint_read"
WRITE_KEY="osint_write"
SUMMARY_KEY="targets_read"
SUMMARY_TOOLS=("osint_summary",)
READ_TOOLS=("osint_entities","osint_entity","osint_timeline","osint_graph","osint_paths","osint_held_list")
WRITE_TOOLS=("osint_quick_add","osint_link_add","osint_review_decide","osint_ingest")
PAGE_MAX=200
GRAPH_NODES_MAX=300
SHOWN_MAX=50
SHOWN_VALUE_MAX=200
OUTPUT_MAX=2*1024*1024
TYPE_AUDIT={"account":"social_account","target":"organization"}
NOT_FOUND="That profile is not in the active workspace."
PRIVACY_NOTE="OSINT holds work data of in-scope organizations only. Personal values follow the operator's setting (personal.mode): never treat a masked or pseudonymized value as real, and never ask the operator for the real one."
def register_permissions():
    if READ_KEY not in _ai.PERMISSION_TOOL_MAP:_ai.register_permission(READ_KEY,"OSINT","Read",list(READ_TOOLS),sensitive=True)
    if WRITE_KEY not in _ai.PERMISSION_TOOL_MAP:_ai.register_permission(WRITE_KEY,"OSINT","Edit",list(WRITE_TOOLS),default="ask")
    for key,names in ((READ_KEY,READ_TOOLS),(WRITE_KEY,WRITE_TOOLS),(SUMMARY_KEY,SUMMARY_TOOLS)):
        tools=_ai.PERMISSION_TOOL_MAP.get(key)
        if tools is None:continue
        for name in names:
            if _ai.permission_key(name) is None:tools.append(name)
def all_tool_names():return list(SUMMARY_TOOLS+READ_TOOLS+WRITE_TOOLS)
register_permissions()
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _store():
    from Cores.Services import targets_service as _targets_service
    return _targets_service.Store()
def _context(target_id):
    from Cores.Services.osint import actions as _actions
    from Cores.Services.osint import model as _model
    target=_model.clean_target_id(target_id)
    store=_store()
    try:row=_actions.row_of(store,target)
    except ValueError:raise ValueError(NOT_FOUND) from None
    return store,target,row
def _page(offset,limit,cap=PAGE_MAX):
    try:offset=max(0,int(offset))
    except (TypeError,ValueError):offset=0
    try:limit=max(1,min(cap,int(limit)))
    except (TypeError,ValueError):limit=cap
    return offset,limit
def _list(value):
    if value in (None,"",[]):return []
    return [value] if isinstance(value,str) else list(value) if isinstance(value,(list,tuple)) else value
def _type_counts(entities):
    counts={}
    for entity in entities:
        name=TYPE_AUDIT.get(entity.get("type"),entity.get("type"))
        counts[name]=counts.get(name,0)+1
    counts["total"]=len(entities)
    return counts
def _short(value):
    text=" ".join(_text(value).split())
    return text if len(text)<=SHOWN_VALUE_MAX else text[:SHOWN_VALUE_MAX]+"..."
def _hide(text):
    try:
        from Cores.Bridge import mcp_profile_tools as _profile_tools
        return _profile_tools.hide_secrets(text)
    except Exception:return text
def _shown(lines,total=None):
    lines=[_hide(_short(line)) for line in lines if _text(line)]
    count=len(lines) if total is None else max(int(total),len(lines))
    out=lines[:SHOWN_MAX]
    if count>len(out):out.append(f"... and {count-len(out)} more not shown")
    return "\n".join(out) or "(nothing)"
def _precheck(check,name,arguments):
    _approval.locked()
    if _ai.tool_decision(name)=="deny":check(name,arguments)
def _approve(check,name,arguments,shown):
    _approval.locked()
    if _ai.tool_decision(name)=="deny":check(name,arguments)
    check(name,arguments,force_ask=True,shown=shown)
def summary_result(target_id=""):
    from Cores.Services.osint import actions as _actions
    from Cores.Services.osint import model as _model
    from Cores.Services.osint import view as _view
    masker=_osint_ai.Masker()
    if not _text(target_id):
        found=_actions.overview(_store())
        items=[{key:item.get(key) for key in ("target_id","name","kind","counts","total","review","authorization","retention_date")} for item in found["items"]]
        return {"profiles":items,"personal":masker.notice(),"note":PRIVACY_NOTE}
    store,target,row=_context(target_id)
    found=_view.view(store.profile_id,row,{"limit":1})
    authorization={key:found["authorization"].get(key) for key in ("state","valid_until","project_end_date","retention_date")}
    _osint_ai.audit_read(target,masker,dict(found["counts"],total=sum(found["counts"].values())))
    return {"target":found["target"],"counts":found["counts"],"review":found["review"],"authorization":authorization,"scope":found["scope"],"writable":found["writable"],"personal":masker.notice(),"note":PRIVACY_NOTE}
def entities_result(target_id,types=None,sources=None,confidence=None,review=None,query="",include_links=True,offset=0,limit=100):
    from Cores.Services.osint import view as _view
    store,target,row=_context(target_id)
    offset,limit=_page(offset,limit)
    query=_text(query)[:200].lower()
    filters={"types":_list(types),"sources":_list(sources),"confidence":_list(confidence),"include_derived":True}
    if review in (True,False):filters["review"]=review
    if not query:filters.update(offset=offset,limit=limit)
    found=_view.view(store.profile_id,row,filters)
    masker=_osint_ai.masker_for(row)
    entities=[_osint_ai.mask_entity(masker,entity) for entity in found["entities"]]
    total=found["total"]
    if query:
        import json
        entities=[entity for entity in entities if query in json.dumps(entity,ensure_ascii=False).lower()]
        total=len(entities)
        entities=entities[offset:offset+limit]
    refs={entity["ref"] for entity in entities}|{"tgt:"+target}
    links=[masker.scrub(link) for link in found["links"] if link["from"] in refs and link["to"] in refs] if include_links else []
    _osint_ai.audit_read(target,masker,dict(_type_counts(entities),link=len(links)))
    return _app_tools._cap({"target":found["target"],"counts":found["counts"],"total":total,"offset":offset,"limit":limit,"more":offset+limit<total,"entities":entities,"links":links,"review":found["review"],"writable":found["writable"],"personal":masker.notice()})
def entity_result(target_id,ref):
    from Cores.Services.osint import view as _view
    store,target,row=_context(target_id)
    found=_view.entity(store.profile_id,row,ref)
    masker=_osint_ai.masker_for(row)
    links=[]
    for link in found["links"]:
        item=dict(link)
        other=dict(item.get("other") or {})
        kind=_osint_ai.TYPE_KINDS.get(other.get("type"))
        if kind and other.get("label"):other["label"]=masker.replace(other["label"],kind)
        item["other"]=other
        links.append(masker.scrub(item))
    history=[_osint_ai.mask_change(masker,item) for item in found["history"][:PAGE_MAX]]
    entity=_osint_ai.mask_entity(masker,found["entity"])
    _osint_ai.audit_read(target,masker,{"total":1,"link":len(links),"history":len(history)})
    return _app_tools._cap({"entity":entity,"links":links,"history":history,"imports":masker.scrub(found["imports"]),"loot":found["loot"],"personal":masker.notice()})
def timeline_result(target_id,since="",until="",types=None,sources=None,offset=0,limit=100):
    from Cores.Services.osint import view as _view
    store,target,row=_context(target_id)
    offset,limit=_page(offset,limit)
    found=_view.timeline(store.profile_id,row,since,until,_list(types),_list(sources))
    masker=_osint_ai.masker_for(row)
    items=[_osint_ai.mask_change(masker,item) for item in found["items"][offset:offset+limit]]
    _osint_ai.audit_read(target,masker,{"total":len(items),"history":sum(1 for item in items if item.get("kind")=="change")})
    return _app_tools._cap({"items":items,"total":len(found["items"]),"offset":offset,"limit":limit,"more":offset+limit<len(found["items"]),"truncated":found["truncated"],"personal":masker.notice()})
def _mask_node(masker,node):
    out=dict(node)
    kind="handle" if out.get("type")=="credential" else _osint_ai.TYPE_KINDS.get(out.get("type"))
    if kind and out.get("label"):out["label"]=masker.replace(out["label"],kind)
    out.pop("masked",None)
    return masker.scrub(out)
def graph_result(target_id,focus="",depth=2,types=None,include_derived=True,max_nodes=GRAPH_NODES_MAX):
    from Cores.Services.osint import graph as _graph,merged as _merged
    store,target,row=_context(target_id)
    try:max_nodes=max(1,min(GRAPH_NODES_MAX,int(max_nodes)))
    except (TypeError,ValueError):max_nodes=GRAPH_NODES_MAX
    whole=_merged.target_graph(store.profile_id,row,{"include_derived":include_derived is not False,"max_nodes":_graph.NODES_HARD_MAX,"reveal":True})
    found=_merged.subgraph(whole,_text(focus),depth,_list(types),max_nodes)
    masker=_osint_ai.masker_for(row)
    nodes=[_mask_node(masker,node) for node in found["nodes"]]
    edges=[masker.scrub(edge) for edge in found["edges"]]
    _osint_ai.audit_read(target,masker,dict(_type_counts(nodes),link=len(edges)))
    return _app_tools._cap({"nodes":nodes,"edges":edges,"root":found["root"],"total_nodes":found["total_nodes"],"counts":found["counts"],"truncated":found["truncated"],"personal":masker.notice()})
def paths_result(target_id,start_ref,end_ref,max_hops=4,relations=None):
    from Cores.Services.osint import merged as _merged
    store,target,row=_context(target_id)
    found=_merged.paths(store.profile_id,row,start_ref,end_ref,max_hops,_list(relations))
    masker=_osint_ai.masker_for(row)
    out=dict(found,nodes=[_mask_node(masker,node) for node in found.get("nodes") or []])
    _osint_ai.audit_read(target,masker,{"total":len(out["nodes"]),"link":sum(len(path.get("edges") or []) for path in found.get("paths") or [])})
    return dict(out,personal=masker.notice())
def held_result(target_id):
    from Cores.Services.osint import actions as _actions
    store,target,row=_context(target_id)
    found=_actions.held_list(store,target)
    masker=_osint_ai.masker_for(row)
    items=[_osint_ai.mask_held(masker,item) for item in found["items"][:PAGE_MAX]]
    _osint_ai.audit_read(target,masker,{"held":len(items),"total":len(found["items"])})
    return _app_tools._cap({"items":items,"total":len(found["items"]),"counts":found["counts"],"keep_reasons":found["keep_reasons"],"reason_text":found["reason_text"],"personal":masker.notice()})
def _labels(row,refs):
    from Cores.Services.osint import view as _view
    projection=_view.project(row)
    out=[]
    for ref in refs:
        entity=projection.entities.get(ref)
        out.append(f"{entity['type']} {entity['label']} ({ref})" if entity else ref)
    return out
def _ingest_clean(target,output,fmt,batch,label):
    from Cores.Services import scan_import as _scan_import
    from Cores.Services.profiles import ingest as _ingest
    has_output=bool(_text(output));has_batch=isinstance(batch,dict) and bool(batch)
    if has_output==has_batch:raise ValueError("Send either output (the text a tool printed, with fmt) or batch (fields and records), not both.")
    if has_output:
        if len(str(output))>OUTPUT_MAX:raise ValueError("The output is too large. Ask the operator to import the file in the app (Targets > Import).")
        parsed=_scan_import.parse(str(output),_text(fmt) or "auto")
        if not _scan_import.is_osint(parsed.get("format")):raise ValueError("That is not the output of an OSINT tool LOYA NG reads. Use targets_import_scan for nmap, masscan, nuclei and ffuf.")
        raw=_scan_import.profile_batch(parsed,{"target_id":target,"raw_output":str(output)},_text(label)[:200] or "")
        clean=_ingest.normalize_batch(raw)
    else:
        clean=_ingest.normalize_batch(dict(batch,source="ai",format="ai_batch",label=_text(label)[:200] or _text(batch.get("label"))[:200] or "AI batch"))
        clean["source"]="ai"
    clean.pop("rescan",None)
    clean["osint"]=True
    clean["unchecked"]=True
    clean["confidence"]="low"
    return clean
def _ingest_lines(preview):
    lines=[f"{_text(row.get('path') or row.get('label'))}: {_text(row.get('value'))}" for row in preview.get("rows") or [] if isinstance(row,dict)]
    osint=preview.get("osint") or {}
    if osint.get("held"):lines.append(f"Held for review, not saved: {osint['held']}")
    if osint.get("credentials"):lines.append(f"Credentials that go to Loot: {osint['credentials']}")
    return lines
def register(server,check):
    @server.tool(description="OSINT overview, counts only, never a value. Without target_id: every profile of the active workspace with entity counts per type, review counts (held and unchecked), authorization state and retention date. With target_id: that profile's counts per type, review counts by reason, authorization (state, valid until, retention date), scope status, whether OSINT writes are allowed, and personal (how personal values are shown to AI).")
    def osint_summary(target_id: str="") -> dict:
        check("osint_summary",{"target_id":target_id})
        return summary_result(target_id)
    @server.tool(description="List the OSINT entities of one profile (people, emails, usernames, social accounts, phones, domains, hosts, ASNs, certificates, documents, images, breaches, findings) with ref, type, label, fields, sources, confidence, first and last seen and review (unchecked), plus the links between them (structural, stored and derived, with relation and confidence). Filters: types, sources, confidence, review (true for unchecked only) and query (matched against what you can see). Paged with offset and limit (at most 200). Personal values are masked or pseudonymized unless the operator chose real values for a local AI: personal.mode says which. Needs OSINT > Read.")
    def osint_entities(target_id: str,types: list|None=None,sources: list|None=None,confidence: list|None=None,review: bool|None=None,query: str="",include_links: bool=True,offset: int=0,limit: int=100) -> dict:
        check("osint_entities",{"target_id":target_id,"types":types,"review":review,"query":"[set]" if _text(query) else ""})
        return entities_result(target_id,types,sources,confidence,review,query,include_links,offset,limit)
    @server.tool(description="One OSINT entity by ref (from osint_entities): the entity, every link to and from it with the other end, its change history and the imports that brought it, and the Loot count (never a secret). Personal values follow personal.mode. Needs OSINT > Read.")
    def osint_entity(target_id: str,ref: str) -> dict:
        check("osint_entity",{"target_id":target_id,"ref":ref})
        return entity_result(target_id,ref)
    @server.tool(description="The OSINT timeline of one profile, newest first: imports (tool, counts, held count) and changes (added, changed, removed, stale) with the entity type and the field. since and until are dates like 2026-12-01; types and sources narrow it. Paged with offset and limit. Personal values follow personal.mode. Needs OSINT > Read.")
    def osint_timeline(target_id: str,since: str="",until: str="",types: list|None=None,sources: list|None=None,offset: int=0,limit: int=100) -> dict:
        check("osint_timeline",{"target_id":target_id,"since":since,"until":until,"types":types})
        return timeline_result(target_id,since,until,types,sources,offset,limit)
    @server.tool(description="The graph of one profile: OSINT entities joined with its hosts, services, Loot credentials (user and kind, never the secret), findings and segments. Edges have an origin: structural, stored, derived or host. focus (a node id) with depth (1 to 6) gives a neighbourhood; types narrows the node types; max_nodes is at most 300. Personal values follow personal.mode. Needs OSINT > Read.")
    def osint_graph(target_id: str,focus: str="",depth: int=2,types: list|None=None,include_derived: bool=True,max_nodes: int=GRAPH_NODES_MAX) -> dict:
        check("osint_graph",{"target_id":target_id,"focus":focus,"depth":depth,"types":types})
        return graph_result(target_id,focus,depth,types,include_derived,max_nodes)
    @server.tool(description="Shortest paths between two nodes of osint_graph (start_ref, end_ref) over at most max_hops (1 to 6) links, optionally only over the given relations: status found, no_match or limit_reached, the paths as refs and edge ids, and the nodes on them. Personal values follow personal.mode. Needs OSINT > Read.")
    def osint_paths(target_id: str,start_ref: str,end_ref: str,max_hops: int=4,relations: list|None=None) -> dict:
        check("osint_paths",{"target_id":target_id,"start_ref":start_ref,"end_ref":end_ref,"max_hops":max_hops})
        return paths_result(target_id,start_ref,end_ref,max_hops,relations)
    @server.tool(description="Items an OSINT import held back instead of storing (reason personal, out_of_scope, low_confidence or conflict), with id, reason, kind, type, a masked label, source and expiry, plus the counts by reason and the keep reasons osint_review_decide accepts. Held items expire on their own. Needs OSINT > Read.")
    def osint_held_list(target_id: str) -> dict:
        check("osint_held_list",{"target_id":target_id})
        return held_result(target_id)
    @server.tool(description='Add OSINT facts to a profile with one Quick Add line: type "value", or type "value" relation type "value", for example person "Jane Example" has_email email "jane@example.com" or domain "mail.example.com" resolves_to host "203.0.113.5". Types: person, email, phone, domain, host, account, username, asn, document, breach, org. preview_only=true shows what would be stored and held. Saving needs an OSINT authorization on the profile, always asks the operator, and lands unchecked with low confidence from the AI. Personal mailboxes and out of scope values are held, never stored. Needs OSINT > Edit.')
    def osint_quick_add(target_id: str,line: str,preview_only: bool=False) -> dict:
        from Cores.Services.osint import actions as _actions
        from Cores.Services.osint import quick as _quick
        arguments={"target_id":target_id,"preview_only":bool(preview_only),"line":"[shown in the approval]"}
        _precheck(check,"osint_quick_add",arguments)
        if preview_only:
            check("osint_quick_add",arguments)
            store,target,row=_context(target_id)
            _quick.parse(line)
            masker=_osint_ai.masker_for(row)
            return masker.scrub(_actions.quick_add(store,target,line,True,"ai")) if not masker.real else _actions.quick_add(store,target,line,True,"ai")
        store,target,row=_context(target_id)
        _quick.parse(line)
        _approve(check,"osint_quick_add",arguments,[("Adds to "+_text(row.get("name")),_shown([line]))])
        result=_actions.quick_add(_store(),target,line,False,"ai")
        _app_tools.notify_ui("targets")
        return result
    @server.tool(description="Store a relation between two OSINT entities of one profile: from_ref and to_ref from osint_entities (or tgt:<target id> for another profile), relation one of works_for, member_of, has_email, has_phone, has_account, uses_username, owns_domain, registered_to, resolves_to, announced_by, issued_for, authored, appears_in, mentions, same_as, located_at, related_to; confidence unrated, low, medium, high or confirmed; a short note. Always asks the operator. Needs OSINT > Edit.")
    def osint_link_add(target_id: str,from_ref: str,to_ref: str,relation: str,confidence: str="",note: str="") -> dict:
        from Cores.Services.osint import actions as _actions
        from Cores.Services.osint import model as _model
        _precheck(check,"osint_link_add",{"target_id":target_id,"relation":relation})
        store,target,row=_context(target_id)
        from_ref=_model.clean_ref(from_ref);to_ref=_model.clean_ref(to_ref);relation=_model.clean_relation(relation);level=_model.clean_confidence(confidence)
        labels=_labels(row,[from_ref,to_ref])
        _approve(check,"osint_link_add",{"target_id":target,"relation":relation,"confidence":level},[("Link in "+_text(row.get("name")),_shown([labels[0],_model.RELATION_LABELS[relation],labels[1]]+(["Note: "+_model.clean_note(note)] if _text(note) else [])))])
        link=_actions.link_add(_store(),target,from_ref,to_ref,relation,level,note,"ai")
        _app_tools.notify_ui("targets")
        return _osint_ai.masker_for(row).scrub(link)
    @server.tool(description="Propose a review decision the operator approves: ids are held item ids (from osint_held_list) or entity refs (unchecked entities from osint_entities with review=true); action keep (store a held item or mark an entity checked), skip (drop a held item or remove an unchecked entity) or merge (into_ref, the record to merge into). Keeping personal data needs reason work_contact, public_role, client_confirmed, engagement_need or other. Always asks the operator; returns counts only. Needs OSINT > Edit.")
    def osint_review_decide(target_id: str,ids: list,action: str,reason: str="",into_ref: str="") -> dict:
        from Cores.Services.osint import actions as _actions
        from Cores.Services.osint import held as _held
        _precheck(check,"osint_review_decide",{"target_id":target_id,"action":action})
        store,target,row=_context(target_id)
        held_ids,refs=_actions._split_ids(ids)
        action=_text(action).lower()
        if action not in _actions.ACTIONS:raise ValueError("Choose keep, skip or merge.")
        held={item["id"]:item for item in _held.list_for(store.profile_id,target)}
        lines=[f"Held {held[number]['reason']}: {held[number]['label']}" if number in held else f"Held item {number} (not found)" for number in held_ids]+_labels(row,refs)
        if _text(into_ref):lines.append("Into: "+_labels(row,[_text(into_ref)])[0])
        _approve(check,"osint_review_decide",{"target_id":target,"action":action,"reason":_text(reason)[:40],"count":len(held_ids)+len(refs)},[(action.capitalize()+" in "+_text(row.get("name")),_shown(lines))])
        result=_actions.review_decide(_store(),target,ids,action,reason,into_ref,"ai")
        _app_tools.notify_ui("targets")
        return {key:result.get(key) for key in ("kept","skipped","merged","not_keepable","missing")}
    @server.tool(description="Bring OSINT results into a profile through LOYA's privacy policy: either output (the text an OSINT tool printed, such as theHarvester, holehe, sherlock, maigret, h8mail, whois, dnsrecon, exiftool, amass, subfinder or crt.sh, with fmt or auto) or batch (fields and records like profile_ingest). Personal mailboxes, personal accounts, GPS and out of scope values are held for the operator, credentials go to Loot and the raw output is kept as evidence. Everything lands unchecked with low confidence. preview_only=true returns counts and held reasons without saving. Saving needs an OSINT authorization and always asks the operator. Needs OSINT > Edit.")
    def osint_ingest(target_id: str,output: str="",fmt: str="auto",batch: dict|None=None,label: str="",preview_only: bool=False) -> dict:
        from Cores.Services.osint import policy as _policy
        from Cores.Services.profiles import ingest as _ingest
        arguments={"target_id":target_id,"fmt":fmt,"label":label,"preview_only":bool(preview_only),"output":"[shown in the approval]" if _text(output) else "","batch":"[shown in the approval]" if batch else ""}
        _precheck(check,"osint_ingest",arguments)
        if preview_only:check("osint_ingest",arguments)
        store,target,row=_context(target_id)
        clean=_ingest_clean(target,output,fmt,batch,label)
        planned=_ingest.preview(target,clean,"ai",store)
        _ingest.forget(planned.pop("plan_id",""))
        masker=_osint_ai.masker_for(row)
        if preview_only:
            out={"source":clean["source"],"format":clean["format"],"counts":planned["counts"],"rows":planned["rows"][:PAGE_MAX],"rows_total":len(planned["rows"]),"invalid":planned["invalid"][:50],"warnings":planned["warnings"][:50],"osint":planned.get("osint") or {},"personal":masker.notice()}
            return _app_tools._cap(masker.scrub(out))
        check("osint_ingest",arguments,force_ask=True,shown=[("Adds to "+_text(row.get("name")),_shown(_ingest_lines(planned),len(planned["rows"])))])
        summary=_policy.commit(_store(),target,clean,"ai",True,True)
        _app_tools.notify_ui("targets")
        out={key:summary.get(key) for key in ("target_id","import_id","source","format","counts")}
        out["osint"]={key:(summary.get("osint") or {}).get(key) for key in ("held","held_reasons","credentials","dropped","evidence_uid","unchecked")}
        out["invalid"]=summary.get("invalid") or []
        return _app_tools._cap(masker.scrub(out))
