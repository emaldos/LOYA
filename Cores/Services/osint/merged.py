import hashlib
from collections import deque
from Cores.Services.osint import complete as _complete
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import model as _model
from Cores.Services.osint import view as _view
OPTION_KEYS=("include_derived","max_nodes","services","reveal")
HOST_ORIGIN="host"
HOST_TYPES={"host":"host","service":"service","credential":"credential","finding":"finding","segment":"segment","domain":"domain"}
HOST_RELATIONS={"has_service":"runs_service","affects":"affects","found_on":"found_on","works_on":"works_on","in_segment":"in_segment","in_domain":"in_domain"}
RELATION_LABELS={"runs_service":"runs","affects":"affects","found_on":"found on","works_on":"works on","works_on_admin":"works on as admin","in_segment":"in segment","in_domain":"in domain"}
EXTRA_ORDER=("host","finding","credential","domain","segment","service")
EXTRA_SOURCES={"host":"profile","service":"scan","credential":"loot","finding":"findings","segment":"profile","domain":"profile"}
DETAIL_TEXT_MAX=200
DETAIL_LIST_MAX=20
def _short(text):return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:12]
def clean_options(options):
    options=options if isinstance(options,dict) else {}
    unknown=[key for key in options if key not in OPTION_KEYS]
    if unknown:raise ValueError("Unknown graph option "+_model.text(unknown[0],40)+".")
    raw=options.get("max_nodes")
    if isinstance(raw,bool):raise ValueError("Max nodes is a whole number.")
    try:max_nodes=int(raw or _graph.NODES_MAX)
    except (TypeError,ValueError):raise ValueError("Max nodes is a whole number.") from None
    return {"include_derived":options.get("include_derived") is not False,"max_nodes":max(1,min(max_nodes,_graph.NODES_HARD_MAX)),"services":options.get("services") is not False,"reveal":options.get("reveal") is True}
def _host_view(workspace_id,target_id,services):
    try:
        from Cores.Services import graph_service as _graph_service
        return _graph_service.build({"workspace_id":workspace_id,"target_id":target_id,"collapse":not services,"cluster":"off"}),""
    except ValueError as error:return {"nodes":[],"edges":[],"owned":[]},_model.text(error,DETAIL_TEXT_MAX)
def _lowered(values):return [str(value).strip().lower() for value in values if str(value).strip()]
def _entity_keys(entity):
    fields=entity.get("fields") if isinstance(entity.get("fields"),dict) else {}
    keys=_lowered([entity.get("label")])
    for name in ("ipv4_addresses","ipv6_addresses","hostnames","host_name","domain_name"):
        value=fields.get(name)
        keys.extend(_lowered(value if isinstance(value,(list,tuple)) else [value] if value else []))
    return keys
def _index(projection,type_name):
    index={}
    ordered=sorted(projection.entities.items(),key=lambda pair:0 if pair[0].startswith("rec:") else 1)
    for ref,entity in ordered:
        if entity["type"]!=type_name:continue
        for key in _entity_keys(entity):index.setdefault(key,ref)
    return index
def _record_ref(node,target_id,section,projection):
    reference=node.get("ref") if isinstance(node.get("ref"),dict) else {}
    if reference.get("kind")!="record" or reference.get("target_id")!=target_id or reference.get("section")!=section:return ""
    ref=_model.record_ref(section,str(reference.get("record_id") or ""))
    return ref if ref in projection.entities else ""
def _match(node,target_id,projection,hosts,domains):
    kind=node.get("kind")
    reference=node.get("ref") if isinstance(node.get("ref"),dict) else {}
    if kind=="host":
        if reference.get("kind")=="target" and reference.get("id")==target_id:return projection.root
        found=_record_ref(node,target_id,"hosts",projection)
        if found:return found
        for key in _lowered(list(node.get("ips") or [])+list(node.get("names") or [])+[node.get("label")]):
            if key in hosts:return hosts[key]
        return ""
    if kind=="domain":return _record_ref(node,target_id,"domains",projection) or domains.get(str(node.get("label") or "").strip().lower(),"")
    if kind=="finding":return _record_ref(node,target_id,"findings",projection)
    return ""
def _extra_id(node):
    kind=node.get("kind")
    reference=node.get("ref") if isinstance(node.get("ref"),dict) else {}
    if kind=="credential" and isinstance(reference.get("id"),int):return "loot:%d"%reference["id"]
    if kind=="finding" and reference.get("kind")=="finding" and isinstance(reference.get("id"),int):return "fnd:report:%d"%reference["id"]
    return "hg:"+str(kind)[:1]+":"+_short(node.get("id"))
def _texts(values,limit=DETAIL_LIST_MAX):return [_model.text(value,DETAIL_TEXT_MAX) for value in list(values or [])[:limit] if _model.text(value,DETAIL_TEXT_MAX)]
def _detail(node):
    kind=node.get("kind")
    out={"kind":kind}
    if node.get("sub"):out["sub"]=_model.text(node.get("sub"),DETAIL_TEXT_MAX)
    if kind=="host":
        out.update({"ips":_texts(node.get("ips")),"names":_texts(node.get("names")),"os":_model.text(node.get("os"),DETAIL_TEXT_MAX),"status":_model.text(node.get("status"),40),"owned":bool(node.get("owned")),"admin":bool(node.get("admin")),"service_count":int(node.get("service_count") or 0),"finding_count":int(node.get("finding_count") or 0),"severity":_model.text(node.get("severity"),20),"profiles":_texts([profile.get("name") for profile in node.get("profiles") or [] if isinstance(profile,dict)]),"services":_texts(["%s/%s %s"%(service.get("port"),service.get("protocol"),service.get("service") or "") for service in node.get("services") or [] if isinstance(service,dict)],40)})
    elif kind=="service":out.update({"port":node.get("port"),"protocol":_model.text(node.get("protocol"),8),"status":_model.text(node.get("status"),20),"stale":bool(node.get("stale"))})
    elif kind=="credential":
        reference=node.get("ref") if isinstance(node.get("ref"),dict) else {}
        out.update({"loot_kind":_model.text(node.get("kind_label"),40),"hash_type":_model.text(node.get("hash_type"),DETAIL_TEXT_MAX),"verified":bool(node.get("verified")),"profile":_model.text(node.get("profile"),DETAIL_TEXT_MAX),"loot_id":reference.get("id") if isinstance(reference.get("id"),int) else None})
    elif kind=="finding":out.update({"severity":_model.text(node.get("severity"),20),"status":_model.text(node.get("status"),40),"source":_model.text(node.get("source"),20)})
    elif kind=="segment":out.update({"cidrs":_texts(node.get("cidrs"))})
    return out
def _osint_node(entity,reveal):
    node=_graph._node(entity)
    node["origin"]="osint"
    if node["personal"] and not reveal:
        node["label"]=_view.masked_label(entity);node["masked"]=True
    return node
def _extra_node(node_id,node,reveal):
    kind=HOST_TYPES.get(node.get("kind"),"other")
    label=_model.text(node.get("label"),DETAIL_TEXT_MAX) or kind.title()
    personal=kind=="credential"
    out={"id":node_id,"type":kind,"label":label,"confidence":"unrated","review":False,"sources":[EXTRA_SOURCES.get(kind,"profile")],"loot":0,"personal":personal,"origin":HOST_ORIGIN,"detail":_detail(node)}
    if personal and not reveal:
        out["label"]=_view.mask_text(label);out["masked"]=True
    return out
def _canvas_references(workspace_id,target_id,reveal,present):
    try:
        from Cores.Services.osint import sources as _sources
        return _sources.canvas_references(workspace_id,target_id,reveal,present)
    except Exception:return {"nodes":[],"edges":[],"items":[],"missing":[]}
def target_graph(workspace_id,row,options=None,studio=False):
    clean=clean_options(options)
    projection=_view.project(row,workspace_id if studio else "")
    _view._attach_loot(workspace_id,projection)
    target_id=projection.target_id
    osint_edges=_graph._edges(workspace_id,projection,{"include_derived":clean["include_derived"],"origins":[]})
    host,warning=_host_view(workspace_id,target_id,clean["services"])
    hosts=_index(projection,"host");domains=_index(projection,"domain")
    mapped={};shared={};extras={}
    for node in host["nodes"]:
        if node.get("kind") not in HOST_TYPES:continue
        found=_match(node,target_id,projection,hosts,domains)
        if found:
            mapped[node["id"]]=found
            shared.setdefault(found,node)
            continue
        node_id=_extra_id(node)
        mapped[node["id"]]=node_id
        extras.setdefault(node_id,node)
    counts={}
    for entity in projection.entities.values():counts[entity["type"]]=counts.get(entity["type"],0)+1
    for node in extras.values():
        kind=HOST_TYPES[node["kind"]];counts[kind]=counts.get(kind,0)+1
    total=len(projection.entities)+len(extras)
    chosen=[projection.root]+[ref for ref in projection.entities if ref!=projection.root]
    ranked=sorted(extras,key=lambda node_id:EXTRA_ORDER.index(extras[node_id]["kind"]))
    truncated=len(chosen)+len(ranked)>clean["max_nodes"]
    keep_osint=chosen[:clean["max_nodes"]]
    keep_extra=ranked[:max(0,clean["max_nodes"]-len(keep_osint))]
    nodes=[]
    for ref in keep_osint:
        node=_osint_node(projection.entities[ref],clean["reveal"])
        if ref in shared:
            node["origin"]="both";node["detail"]=_detail(shared[ref])
        nodes.append(node)
    for node_id in keep_extra:nodes.append(_extra_node(node_id,extras[node_id],clean["reveal"]))
    references=_canvas_references(workspace_id,target_id,clean["reveal"],{node["id"] for node in nodes})
    nodes.extend(references["nodes"])
    if studio:_complete.decorate_nodes(workspace_id,projection,nodes)
    kept={node["id"] for node in nodes}
    edges=[edge for edge in osint_edges if edge["from"] in kept and edge["to"] in kept]
    pairs={frozenset((edge["from"],edge["to"])) for edge in edges}
    seen=set()
    for edge in host["edges"]:
        source=mapped.get(edge.get("source"));target=mapped.get(edge.get("target"));kind=edge.get("kind")
        if not source or not target or source==target or kind not in HOST_RELATIONS or source not in kept or target not in kept:continue
        if kind=="in_domain" and frozenset((source,target)) in pairs:continue
        key=(source,target,kind)
        if key in seen:continue
        seen.add(key)
        admin=bool(edge.get("admin"))
        item={"id":kind+"|"+source+"|"+target,"from":source,"to":target,"relation":HOST_RELATIONS[kind],"origin":HOST_ORIGIN,"confidence":"unrated","label":RELATION_LABELS["works_on_admin" if kind=="works_on" and admin else HOST_RELATIONS[kind]],"category":_layers.category(HOST_RELATIONS[kind])}
        if admin:item["admin"]=True
        services=_texts(edge.get("services"),5)
        if services:item["note"]=", ".join(services)
        edges.append(item)
    edges.extend(edge for edge in references["edges"] if edge["from"] in kept and edge["to"] in kept)
    owned=sorted({mapped[node_id] for node_id in host.get("owned") or [] if mapped.get(node_id) in kept})
    out={"nodes":nodes,"edges":edges,"root":projection.root,"total_nodes":total,"counts":counts,"truncated":truncated,"cluster":total>_graph.CLUSTER_THRESHOLD,"owned":owned,"parts":{"osint":len(projection.entities),"host":len(extras),"shared":len(shared)},"masked":not clean["reveal"],"layers":_layers.counts(edges),"layout":_graph.layout_get(workspace_id,target_id)}
    if references["items"]:out["references"]={"items":references["items"],"missing":references["missing"]}
    if warning:out["warning"]=warning
    return out
def clean_node_ref(value):
    ref=_model.text(value,_model.REF_MAX)
    if not _graph.pin_ref(ref):raise ValueError("That is not a valid reference.")
    return ref
def clean_relations(relations):
    known=tuple(_model.RELATIONS)+tuple(HOST_RELATIONS.values())
    return _view._list_filter(relations,known,len(known))
def subgraph(found,focus="",depth=2,types=None,max_nodes=None):
    known=tuple(_model.ENTITY_TYPES)+tuple(kind for kind in HOST_TYPES.values() if kind not in _model.ENTITY_TYPES)
    wanted=_view._list_filter(types,known,len(known))
    try:depth=max(1,min(int(depth or 2),_graph.DEPTH_MAX));limit=max(1,min(int(max_nodes or _graph.NODES_MAX),_graph.NODES_HARD_MAX))
    except (TypeError,ValueError):raise ValueError("Depth and max_nodes are whole numbers.") from None
    root=found["root"]
    nodes=[node for node in found["nodes"] if not wanted or node["type"] in wanted or node["id"]==root]
    allowed={node["id"] for node in nodes}
    edges=[edge for edge in found["edges"] if edge["from"] in allowed and edge["to"] in allowed]
    truncated=bool(found.get("truncated"))
    if focus:
        focus=clean_node_ref(focus)
        if focus not in allowed:raise ValueError("That item is not in this graph.")
        adjacency=_graph._adjacency(edges)
        seen={focus:0};queue=deque([focus]);order=[focus]
        while queue:
            current=queue.popleft()
            if seen[current]>=depth:continue
            for other,_edge in adjacency.get(current,[]):
                if other in seen:continue
                if len(order)>=limit:
                    truncated=True;break
                seen[other]=seen[current]+1;order.append(other);queue.append(other)
        by_id={node["id"]:node for node in nodes}
        nodes=[by_id[node_id] for node_id in order]
    elif len(nodes)>limit:
        truncated=True;nodes=nodes[:limit]
    keep={node["id"] for node in nodes}
    return {"nodes":nodes,"edges":[edge for edge in edges if edge["from"] in keep and edge["to"] in keep],"root":root,"total_nodes":found["total_nodes"],"counts":found["counts"],"truncated":truncated}
def paths(workspace_id,row,start_ref,end_ref,max_hops=4,relations=None,include_derived=True):
    start_ref=clean_node_ref(start_ref);end_ref=clean_node_ref(end_ref)
    if isinstance(max_hops,bool):raise ValueError("Max hops is a whole number from 1 to 6.")
    try:max_hops=int(max_hops)
    except (TypeError,ValueError):raise ValueError("Max hops is a whole number from 1 to 6.") from None
    if not 1<=max_hops<=_graph.HOPS_MAX:raise ValueError("Max hops is a whole number from 1 to 6.")
    wanted=clean_relations(relations)
    found=target_graph(workspace_id,row,{"include_derived":include_derived is not False,"max_nodes":_graph.NODES_HARD_MAX,"reveal":True})
    by_id={node["id"]:node for node in found["nodes"]}
    for ref in (start_ref,end_ref):
        if ref not in by_id:raise ValueError("That item is not in this graph.")
    if start_ref==end_ref:return {"status":"found","paths":[{"refs":[start_ref],"edges":[]}],"hops":0,"visited":1,"nodes":[by_id[start_ref]]}
    adjacency=_graph._adjacency([edge for edge in found["edges"] if not wanted or edge["relation"] in wanted])
    depth={start_ref:0};parents={start_ref:[]};queue=deque([start_ref]);visited=1;limit=False
    while queue:
        current=queue.popleft()
        if depth[current]>=max_hops or (end_ref in depth and depth[current]>=depth[end_ref]):continue
        for other,edge in adjacency.get(current,[]):
            if other not in depth:
                if visited>=_graph.VISIT_MAX:
                    limit=True;break
                depth[other]=depth[current]+1;parents[other]=[(current,edge["id"])];queue.append(other);visited+=1
            elif depth[other]==depth[current]+1 and len(parents[other])<_graph.PATHS_MAX:parents[other].append((current,edge["id"]))
        if limit:break
    if end_ref not in depth:return {"status":"limit_reached" if limit else "no_match","paths":[],"hops":0,"visited":visited,"nodes":[]}
    routes=[]
    def walk(ref,refs,edge_ids):
        if len(routes)>=_graph.PATHS_MAX:return
        if ref==start_ref:
            routes.append({"refs":[start_ref]+refs,"edges":edge_ids});return
        for parent,edge_id in parents[ref]:walk(parent,[ref]+refs,[edge_id]+edge_ids)
    walk(end_ref,[],[])
    on_path=[]
    for route in routes:
        for ref in route["refs"]:
            if ref not in on_path:on_path.append(ref)
    return {"status":"found","paths":routes,"hops":depth[end_ref],"visited":visited,"nodes":[by_id[ref] for ref in on_path]}
