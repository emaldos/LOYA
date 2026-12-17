import hashlib,ipaddress,math,re,threading
from Cores.Services.osint import actions as _actions
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import library as _library
from Cores.Services.osint import merged as _merged
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import view as _view
KINDS=(("hosts","Hosts and devices"),("services","Ports and services"),("subnets","Subnets"),("domains","Domains and subdomains"),("accounts","Accounts"),("findings","Findings"),("loot","Loot, names only"),("physical","Physical Map items"),("osint","Other OSINT items"))
KIND_IDS=tuple(kind for kind,_label in KINDS)
TYPE_KIND={"host":"hosts","service":"services","segment":"subnets","domain":"domains","account":"accounts","username":"accounts","finding":"findings","credential":"loot","physical":"physical"}
PHYSICAL_KINDS=("pin","device","camera","entry","zone","room")
PHYSICAL_MAX=5000
LIMIT_DEFAULT=50
LIMIT_MAX=500
OFFSET_MAX=1000000
CACHE_MAX=6
CHILD_RADIUS=90.0
MISSING_LABEL="(no longer in the profile)"
GONE_RECORD="That record is not in this profile."
RISKS=("critical","high","medium","low","info")
RISK_RANK={name:position for position,name in enumerate(RISKS)}
HIGH_PORTS=frozenset((21,23,69,111,135,139,161,445,512,513,514,1099,2049,2375,3389,5900,5901,6379,9200,11211,27017))
MEDIUM_PORTS=frozenset((25,80,88,110,143,389,636,1433,1521,3306,5432,5985,5986,8000,8080,8888))
HIGH_SERVICES=("telnet","ftp","tftp","smb","microsoft-ds","netbios-ssn","rdp","ms-wbt-server","vnc","snmp","redis","mongodb","memcached","elasticsearch","docker","rexec","rlogin","rsh","nfs","rpcbind","msrpc")
MEDIUM_SERVICES=("http","http-alt","http-proxy","smtp","pop3","imap","ldap","kerberos","mysql","ms-sql-s","mssql","postgresql","oracle","winrm")
NETWORK_RELATIONS=("runs_service","in_segment")
NETWORK_ORDER={"subnet":0,"device":1,"port":2}
_cache={}
_cache_lock=threading.Lock()
class Catalog:
    def __init__(self,found,nodes,edges,signature):
        self.graph=found;self.nodes=nodes;self.edges=edges;self.signature=signature;self.root=found["root"]
        self.graph_ids={node["id"] for node in found["nodes"]}
def forget_cache():
    with _cache_lock:_cache.clear()
def _store_signature(workspace_id):
    try:
        from Cores.Services import targets_service as _targets_service
        return _targets_service.store_signature(workspace_id)
    except Exception:return None
def _short(text):return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:12]
def _ip(text):
    try:return ipaddress.ip_address(str(text or "").strip())
    except ValueError:return None
def physical_ref(uid):return "phys:"+uid
def physical_items(workspace_id,target_id,reveal):
    try:
        from Cores.Services.physical import kinds as _kinds
        from Cores.Services.physical import model as _physical
        with _physical.connection() as con:
            rows=con.execute("SELECT i.uid,i.kind,i.data_json,f.name,f.uid,m.name,m.uid FROM PhysicalItems i JOIN PhysicalFloors f ON f.uid=i.floor_uid JOIN PhysicalMaps m ON m.uid=f.map_uid WHERE m.workspace_id=? AND m.target_id=? ORDER BY m.name,f.position,i.rowid LIMIT ?",(workspace_id,target_id,PHYSICAL_MAX)).fetchall()
    except Exception:return {},[]
    nodes={};edges=[]
    for uid,kind,raw,floor_name,floor_uid,map_name,map_uid in rows:
        if kind not in PHYSICAL_KINDS:continue
        data=_physical.loads(raw);type_name=_model.text(data.get("type"),40)
        fields=data.get("fields") if isinstance(data.get("fields"),dict) else {}
        person=_kinds.is_person(kind,type_name)
        personal=person or bool(data.get("person_ref") or data.get("account_ref"))
        kind_label=_kinds.label(kind,type_name)
        label=_model.text(data.get("name") or fields.get("name") or fields.get("hostname"),200) or kind_label
        node_id=physical_ref(uid)
        node={"id":node_id,"type":"physical","label":label,"confidence":"unrated","review":False,"sources":["physical_map"],"loot":0,"personal":personal,"origin":"physical","detail":{"kind":"physical","item_kind":kind,"item_type":type_name,"kind_label":kind_label,"map":_model.text(map_name,120),"floor":_model.text(floor_name,60),"map_uid":map_uid,"floor_uid":floor_uid}}
        if personal and not reveal and label!=kind_label:
            node["label"]=_view.mask_name(label) if person else _view.mask_text(label);node["masked"]=True
        nodes[node_id]=node
        for key in ("host_ref","person_ref","account_ref"):
            linked=data.get(key) if isinstance(data.get(key),dict) else {}
            if linked.get("target_id")==target_id and _library.valid_ref(linked.get("ref")):edges.append({"id":"pm|"+linked["ref"]+"|"+node_id,"from":linked["ref"],"to":node_id,"relation":"located_at","origin":"physical","confidence":"unrated","label":"on the map","category":_layers.category("located_at")})
    return nodes,edges
def extra_edge(link):
    edge={"id":_library.extra_link_id(link),"from":link["from"],"to":link["to"],"relation":link["relation"],"origin":"layer","confidence":"unrated","label":_library.LAYER_RELATION_LABELS.get(link["relation"],link["relation"]),"category":_layers.category(link["relation"])}
    if link.get("note"):edge["note"]=link["note"]
    return edge
def canvas_references(workspace_id,target_id,reveal,present):
    empty={"nodes":[],"edges":[],"items":[],"missing":[]}
    try:
        if not _model.tables_ready():return empty
        found=_library.canvas(workspace_id,target_id)
    except Exception:return empty
    if not found["items"] and not found["extra_links"]:return empty
    wanted=[ref for ref in found["items"] if ref not in present]
    physical,physical_edges=physical_items(workspace_id,target_id,reveal) if any(ref.startswith("phys:") for ref in wanted) else ({},[])
    nodes=[dict(physical[ref],reference=True) for ref in wanted if ref in physical]
    shown=set(present)|{node["id"] for node in nodes}
    edges=[edge for edge in physical_edges if edge["from"] in shown and edge["to"] in shown and edge["to"] in physical and edge["to"] in wanted]
    edges+=[extra_edge(link) for link in found["extra_links"] if link.get("from") in shown and link.get("to") in shown]
    return {"nodes":nodes,"edges":edges,"items":list(found["items"]),"missing":[ref for ref in found["items"] if ref not in shown]}
def is_device(node):return node.get("type")=="host" or (node.get("detail") or {}).get("kind")=="host"
def risk_of(port,service,stale=False):
    if stale:return "info"
    name=str(service or "").strip().lower()
    try:number=int(port)
    except (TypeError,ValueError):number=-1
    if number in HIGH_PORTS or name in HIGH_SERVICES:return "high"
    if number in MEDIUM_PORTS or name in MEDIUM_SERVICES:return "medium"
    return "low"
def worse(first,second):
    if first not in RISK_RANK:return second if second in RISK_RANK else ""
    if second not in RISK_RANK:return first
    return first if RISK_RANK[first]<=RISK_RANK[second] else second
def _service_name(node):
    parts=str(node.get("label") or "").split(" ",1)
    return parts[1].strip() if len(parts)>1 else ""
def _finding_hits(port,service,titles):
    number=re.compile(r"(?<!\d)"+re.escape(str(port))+r"(?!\d)")
    word=re.compile(r"(?<![a-z0-9])"+re.escape(service.lower())+r"(?![a-z0-9])") if len(service)>=3 else None
    return [severity for title,severity in titles if number.search(title) or (word is not None and word.search(title))]
def _device_addresses(node):
    detail=node.get("detail") or {}
    ips=[str(value) for value in detail.get("ips") or [] if value];names=[str(value) for value in detail.get("names") or [] if value]
    if not ips and _ip(node.get("label")) is not None:ips=[str(node.get("label"))]
    return ips,names
def _derive_subnets(nodes,edges):
    placed={edge["from"] for edge in edges if edge["relation"]=="in_segment"}
    for node_id,node in list(nodes.items()):
        if not is_device(node) or node_id in placed:continue
        address=next((found for found in (_ip(text) for text in _device_addresses(node)[0]) if found is not None and found.version==4),None)
        if address is None:continue
        cidr=str(ipaddress.ip_network(str(address)+"/24",strict=False))
        group_id="hg:g:"+_short("auto:"+cidr)
        nodes.setdefault(group_id,{"id":group_id,"type":"segment","label":cidr,"confidence":"unrated","review":False,"sources":["scan"],"loot":0,"personal":False,"origin":_merged.HOST_ORIGIN,"detail":{"kind":"segment","cidrs":[cidr],"derived":True}})
        edges.append({"id":"in_segment|"+node_id+"|"+group_id,"from":node_id,"to":group_id,"relation":"in_segment","origin":"derived","confidence":"unrated","label":"in segment","category":_layers.category("in_segment")})
def _attach_network(nodes,edges):
    ports={};subnets={};members={};findings={}
    for edge in edges:
        if edge["relation"]=="runs_service":ports.setdefault(edge["from"],[]).append(edge["to"])
        elif edge["relation"]=="in_segment":
            subnets.setdefault(edge["from"],[]).append(edge["to"]);members.setdefault(edge["to"],[]).append(edge["from"])
        elif edge["relation"]=="affects" and edge["from"] in nodes:
            finding=nodes[edge["from"]]
            findings.setdefault(edge["to"],[]).append((str(finding.get("label") or "").lower(),str((finding.get("detail") or {}).get("severity") or "").lower()))
    for node_id,node in nodes.items():
        detail=node.get("detail") or {}
        if node.get("type")=="segment":
            node["network"]={"role":"subnet","cidrs":list(detail.get("cidrs") or []),"members":list(dict.fromkeys(members.get(node_id,[]))),"derived":bool(detail.get("derived"))}
            continue
        if not is_device(node):continue
        ips,names=_device_addresses(node)
        label=str(node.get("label") or "")
        titles=findings.get(node_id,[])
        risk="";flagged=0
        for port_id in ports.get(node_id,[]):
            port=nodes.get(port_id)
            if port is None:continue
            port_detail=port.get("detail") or {}
            service=_service_name(port)
            hits=_finding_hits(port_detail.get("port"),service,titles)
            level=risk_of(port_detail.get("port"),service,bool(port_detail.get("stale")))
            for severity in hits:level=worse(level,severity)
            port["network"]={"role":"port","host":node_id,"port":port_detail.get("port"),"protocol":port_detail.get("protocol") or "tcp","service":service,"version":str(port_detail.get("sub") or ""),"status":port_detail.get("status") or "open","stale":bool(port_detail.get("stale")),"risk":level,"finding":bool(hits)}
            risk=worse(risk,level);flagged+=1 if hits else 0
        severity=str(detail.get("severity") or "")
        count=len([port_id for port_id in ports.get(node_id,[]) if port_id in nodes]) or int(detail.get("service_count") or 0)
        node["network"]={"role":"device","hostname":names[0] if names else ("" if _ip(label) is not None else label),"ip":ips[0] if ips else "","ips":ips,"names":names,"os":str(detail.get("os") or ""),"status":str(detail.get("status") or ""),"owned":bool(detail.get("owned")),"ports":count,"ports_label":"+"+str(count)+(" port" if count==1 else " ports") if count else "","findings":max(int(detail.get("finding_count") or 0),len(titles)),"port_findings":flagged,"severity":severity,"risk":worse(risk,severity) or "low","subnets":list(dict.fromkeys(subnets.get(node_id,[])))}
def catalog(store,target_id,reveal=False):
    workspace_id=store.profile_id
    key=(workspace_id,target_id,bool(reveal))
    signature=_store_signature(workspace_id)
    with _cache_lock:
        hit=_cache.get(key)
        if hit is not None and signature is not None and hit.signature==signature:return hit
    row=_actions.row_of(store,target_id)
    found=_merged.target_graph(workspace_id,row,{"max_nodes":_graph.NODES_HARD_MAX,"reveal":bool(reveal)},True)
    nodes={node["id"]:dict(node) for node in found["nodes"]}
    edges=[dict(edge) for edge in found["edges"]]
    physical,physical_edges=physical_items(workspace_id,target_id,bool(reveal))
    for node_id,node in physical.items():nodes.setdefault(node_id,node)
    known={edge["id"] for edge in edges}
    edges+=[edge for edge in physical_edges if edge["id"] not in known and edge["from"] in nodes]
    _derive_subnets(nodes,edges)
    _attach_network(nodes,edges)
    built=Catalog(found,nodes,edges,_store_signature(workspace_id))
    with _cache_lock:
        if len(_cache)>=CACHE_MAX:_cache.pop(next(iter(_cache)))
        _cache[key]=built
    return built
def require_personal_allowed(store,target_id,refs):
    found=catalog(store,target_id,False)
    if any((found.nodes.get(ref) or {}).get("personal") for ref in refs):_policy.require_write(store.profile_id,target_id)
def sub_text(node,nodes):
    detail=node.get("detail") or {};network=node.get("network") or {}
    role=network.get("role")
    if role=="device":return " · ".join(part for part in (", ".join(network["ips"][:3]) if network["ips"] and network["ips"][0]!=node.get("label") else (network["hostname"] if network["hostname"]!=node.get("label") else ""),network["os"],network["ports_label"].lstrip("+")) if part)
    if role=="port":
        host=nodes.get(network["host"]) or {}
        return " · ".join(part for part in (str(host.get("label") or ""),network["version"]) if part)
    if role=="subnet":return ", ".join(network["cidrs"][:4])
    if node.get("type")=="physical":return " · ".join(part for part in (detail.get("kind_label"),detail.get("map"),detail.get("floor")) if part)
    if node.get("type")=="credential":return " · ".join(part for part in (str(detail.get("loot_kind") or ""),str(detail.get("hash_type") or "")) if part)
    if node.get("type")=="finding":return " · ".join(part for part in (str(detail.get("severity") or ""),str(detail.get("status") or "")) if part)
    return str(detail.get("sub") or node.get("handle") or "")
def kind_of(node):return TYPE_KIND.get(node.get("type"),"osint")
def _record(node,nodes,on_layer):
    network=node.get("network") or {}
    out={"ref":node["id"],"kind":kind_of(node),"type":node.get("type",""),"label":node.get("label",""),"sub":sub_text(node,nodes),"personal":bool(node.get("personal")),"masked":bool(node.get("masked")),"on_layer":node["id"] in on_layer,"origin":node.get("origin",""),"parent":network.get("host","") if network.get("role")=="port" else "","children":int(network.get("ports") or 0) if network.get("role")=="device" else 0,"detail":dict(node.get("detail") or {})}
    if network:out["network"]=dict(network)
    return out
def _device_order(node):
    address=_ip(((node or {}).get("network") or {}).get("ip"))
    return "0:%d:%040d"%(address.version,int(address)) if address is not None else "1:"+str((node or {}).get("label") or "").lower()
def _sort_key(record,nodes):
    network=record.get("network") or {}
    if network.get("role")=="port":return (0,_device_order(nodes.get(record["parent"])),int(network.get("port") or 0),record["label"].lower())
    if network.get("role")=="device":return (0,_device_order(nodes.get(record["ref"])),0,record["label"].lower())
    return (1,record["label"].lower(),0,record["ref"])
def clean_paging(offset,limit):
    if isinstance(offset,bool) or isinstance(limit,bool):raise ValueError("Offset and limit are whole numbers.")
    try:offset=int(offset or 0);limit=int(limit or LIMIT_DEFAULT)
    except (TypeError,ValueError):raise ValueError("Offset and limit are whole numbers.") from None
    if not 0<=offset<=OFFSET_MAX:raise ValueError("Offset is a whole number from 0 up.")
    return offset,max(1,min(limit,LIMIT_MAX))
def clean_kind(value):
    kind=_model.text(value,20).lower()
    if kind and kind not in KIND_IDS:raise ValueError("Choose a kind: "+", ".join(KIND_IDS)+".")
    return kind
def _on_layer(found,layer):
    on=set(layer["items"])
    return on|found.graph_ids if layer.get("kind")==_library.CANVAS else on
def data_sources(store,target_id,kind=None,query=None,offset=0,limit=None,layer_uid=None,reveal=False,hide_placed=True):
    _model.require_unlocked()
    kind=clean_kind(kind);offset,limit=clean_paging(offset,limit)
    query=_model.text(query,200).lower()
    if len(query)>_library.QUERY_MAX:raise ValueError("Search for at most "+str(_library.QUERY_MAX)+" characters.")
    found=catalog(store,target_id,reveal is True)
    layer=_library.resolve(store.profile_id,target_id,layer_uid)
    on=_on_layer(found,layer)
    groups={name:[] for name in KIND_IDS}
    for node in found.nodes.values():
        record=_record(node,found.nodes,on)
        if hide_placed and record["kind"]=="osint" and record["on_layer"]:continue
        if query and query not in (record["label"]+" "+record["sub"]).lower():continue
        groups[record["kind"]].append(record)
    out=[];total=0
    for name,label in KINDS:
        records=sorted(groups[name],key=lambda record:_sort_key(record,found.nodes));total+=len(records)
        if kind and name!=kind:continue
        start=offset if kind else 0
        page=records[start:start+limit]
        out.append({"id":name,"label":label,"total":len(records),"offset":start,"count":len(page),"next_offset":start+len(page) if start+len(page)<len(records) else None,"records":page})
    return {"target_id":target_id,"masked":reveal is not True,"total":total,"kinds":out}
def _clean_position(position):
    if position is None:return None
    if not isinstance(position,dict):raise ValueError("A position has x and y.")
    try:x,y=float(position.get("x")),float(position.get("y"))
    except (TypeError,ValueError):raise ValueError("A position has x and y.") from None
    if x!=x or y!=y or abs(x)>_library.COORDINATE_MAX or abs(y)>_library.COORDINATE_MAX:raise ValueError("That position is outside the canvas.")
    return [round(x,1),round(y,1)]
def _live_edges(found,layer,shown,touching=None):
    edges=[edge for edge in found.edges if edge["from"] in shown and edge["to"] in shown and (touching is None or edge["from"] in touching or edge["to"] in touching)]
    known={edge["id"] for edge in edges}
    for link in layer["extra_links"]:
        if link.get("from") in shown and link.get("to") in shown and (touching is None or link["from"] in touching or link["to"] in touching):
            edge=extra_edge(link)
            if edge["id"] not in known:
                known.add(edge["id"]);edges.append(edge)
    return edges
def reference_add(store,target_id,layer_uid,ref,position=None,with_children=False,link_to=None,relation=None,reveal=False,by="operator"):
    _model.require_unlocked()
    workspace_id=store.profile_id
    _actions.row_of(store,target_id)
    ref=_library.clean_any_ref(ref)
    link_to=_library.clean_any_ref(link_to) if link_to else ""
    relation=_library.clean_relation(relation)
    point=_clean_position(position)
    found=catalog(store,target_id,reveal is True)
    node=found.nodes.get(ref)
    if node is None:raise ValueError(GONE_RECORD)
    if link_to and link_to not in found.nodes:raise ValueError("That item is not in this graph.")
    if link_to==ref:raise ValueError("A link needs two different items.")
    children=[edge["to"] for edge in found.edges if edge["relation"]=="runs_service" and edge["from"]==ref and edge["to"] in found.nodes] if with_children is True else []
    children=list(dict.fromkeys(children))
    wanted=[ref]+children+([link_to] if link_to else [])
    if any(found.nodes[item].get("personal") for item in wanted):_policy.require_write(workspace_id,target_id)
    layer=_library.resolve(workspace_id,target_id,layer_uid,True)
    items=list(layer["items"]);on=_on_layer(found,layer)
    added=[item for item in wanted if item not in items]
    already=[item for item in [ref]+children if item in on and item not in added]
    if len(items)+len(added)>_library.ITEMS_MAX:raise ValueError("A layer holds at most "+str(_library.ITEMS_MAX)+" items.")
    items+=added
    pins=dict(layer["pins"])
    if point is not None:
        pins[ref]=point
        fresh=[child for child in children if child not in pins]
        for index,child in enumerate(fresh):
            angle=2*math.pi*index/max(1,len(fresh))
            pins[child]=[round(point[0]+CHILD_RADIUS*math.cos(angle),1),round(point[1]+CHILD_RADIUS*math.sin(angle),1)]
    extra=list(layer["extra_links"]);link=None
    if link_to:
        made={"from":link_to,"to":ref,"relation":relation}
        link=extra_edge(made)
        if not any(_library.extra_link_id(other)==link["id"] for other in extra):
            if len(extra)>=_library.EXTRA_LINKS_MAX:raise ValueError("A layer holds at most "+str(_library.EXTRA_LINKS_MAX)+" layer links.")
            extra.append(made)
    saved=_library.update_refs(workspace_id,layer,items,pins,extra)
    if layer.get("kind")==_library.CANVAS and point is not None:
        try:_graph.layout_save(workspace_id,target_id,dict(_graph.layout_get(workspace_id,target_id)["pins"],**{item:pins[item][:2] for item in [ref]+children if item in pins}))
        except Exception:pass
    forget_cache()
    _library.audit("reference_add",target_id,layer=saved["uid"],count=len(added),children=len(children),linked="yes" if link else "",by=by)
    shown=_on_layer(found,saved)
    touched=set([ref]+children)
    return {"ok":True,"layer_uid":_library.CANVAS if saved.get("kind")==_library.CANVAS else saved["uid"],"added":added,"already":already,"children":children,"link":link,"nodes":[dict(found.nodes[item],reference=True) for item in [ref]+children],"edges":_live_edges(found,saved,shown,touched),"pins":{item:saved["pins"][item] for item in [ref]+children if item in saved["pins"]}}
def reference_remove(store,target_id,layer_uid,refs):
    _model.require_unlocked()
    workspace_id=store.profile_id
    _actions.row_of(store,target_id)
    if isinstance(refs,str):refs=[refs]
    if not isinstance(refs,(list,tuple)) or len(refs)>_library.ITEMS_MAX:raise ValueError("Send a list of references.")
    wanted={_library.clean_any_ref(ref) for ref in refs}
    layer=_library.resolve(workspace_id,target_id,layer_uid)
    removed=[ref for ref in layer["items"] if ref in wanted]
    if removed:
        saved=_library.update_refs(workspace_id,layer,[ref for ref in layer["items"] if ref not in wanted],{ref:point for ref,point in layer["pins"].items() if ref not in wanted},[link for link in layer["extra_links"] if link.get("from") not in wanted and link.get("to") not in wanted])
        forget_cache()
        _library.audit("reference_remove",target_id,layer=saved["uid"],count=len(removed))
    return {"ok":True,"layer_uid":_library.CANVAS if layer.get("kind")==_library.CANVAS else layer["uid"],"removed":removed}
def missing_node(ref):return {"id":ref,"type":"missing","label":MISSING_LABEL,"confidence":"unrated","review":False,"sources":[],"loot":0,"personal":False,"origin":"reference","reference":True,"missing":True}
def _count_note(count,one,many):return str(count)+" "+(one if count==1 else many)
def project_layer(found,layer,reveal):
    nodes=[];missing=[]
    for ref in layer["items"]:
        node=found.nodes.get(ref)
        if node is None:
            missing.append(ref);nodes.append(missing_node(ref))
        else:nodes.append(dict(node,reference=True))
    shown={ref for ref in layer["items"] if ref in found.nodes}
    edges=_live_edges(found,layer,shown)
    notes=[layer["note"]] if layer.get("note") else []
    if layer["links"] is not None:
        wanted=set(layer["links"])
        kept=[edge for edge in edges if str(edge["id"]) in wanted or edge["origin"]=="layer"]
        gone=len(wanted-{str(edge["id"]) for edge in kept})
        if gone:notes.append(_count_note(gone,"link is","links are")+" no longer in the profile and "+("was" if gone==1 else "were")+" left out.")
        edges=kept
    if missing:notes.append(_count_note(len(missing),"item is","items are")+" no longer in the profile.")
    return {"layer":_library.public(layer),"nodes":nodes,"edges":edges,"missing":missing,"notes":notes,"root":found.root,"masked":not reveal}
def _network_parts(store,found,target_id,layer_uid=None):
    workspace_id=store.profile_id
    everything=[node for node in found.nodes.values() if node.get("network")]
    enabled=_library.show_scan_data(workspace_id,target_id)
    if enabled:nodes=everything
    else:
        layer=_library.resolve(workspace_id,target_id,layer_uid)
        on=set(layer["items"])
        nodes=[node for node in everything if node["id"] in on]
    shown={node["id"] for node in nodes}
    edges=[edge for edge in found.edges if edge["relation"] in NETWORK_RELATIONS and edge["from"] in shown and edge["to"] in shown]
    nodes=sorted(nodes,key=lambda node:(NETWORK_ORDER[node["network"]["role"]],)+_sort_key(_record(node,found.nodes,()),found.nodes))
    return enabled,everything,nodes,edges
def _role_counts(nodes):
    out={"devices":0,"ports":0,"subnets":0}
    for node in nodes:out[{"device":"devices","port":"ports","subnet":"subnets"}[node["network"]["role"]]]+=1
    return out
def network_view(store,target_id,layer_uid=None,sync=None,reveal=False):
    _model.require_unlocked()
    _actions.row_of(store,target_id)
    if sync is not None:
        _library.set_show_scan_data(store.profile_id,target_id,sync)
        forget_cache()
    found=catalog(store,target_id,reveal is True)
    enabled,everything,nodes,edges=_network_parts(store,found,target_id,layer_uid)
    counts=_role_counts(nodes)
    counts["findings"]=sum(1 for node in nodes if node["network"].get("finding"))
    signature=hashlib.sha1(repr([(node["id"],node["label"],sorted(node["network"].items(),key=lambda pair:pair[0])) for node in nodes]+[edge["id"] for edge in edges]).encode("utf-8")).hexdigest()[:16]
    return {"target_id":target_id,"show_scan_data":enabled,"folded":True,"nodes":[dict(node) for node in nodes],"edges":edges,"counts":counts,"available":_role_counts(everything),"signature":signature}
def project_category(store,found,target_id,category,reveal):
    workspace_id=store.profile_id
    layer=_library.builtin_layer(category,target_id)
    if category=="network":_enabled,_everything,nodes,edges=_network_parts(store,found,target_id)
    else:
        edges=[edge for edge in found.edges if edge.get("category")==category]
        ends=[]
        for edge in edges:ends.extend((edge["from"],edge["to"]))
        nodes=[found.nodes[ref] for ref in dict.fromkeys(ends) if ref in found.nodes]
    shown={node["id"] for node in nodes}
    layer["items"]=[node["id"] for node in nodes]
    try:layer["pins"]={ref:point for ref,point in _graph.layout_get(workspace_id,target_id)["pins"].items() if ref in shown}
    except Exception:layer["pins"]={}
    return {"layer":layer,"nodes":[dict(node) for node in nodes],"edges":[edge for edge in edges if edge["from"] in shown and edge["to"] in shown],"missing":[],"notes":[],"root":found.root,"masked":not reveal}
def layer_get(store,layer_uid,target_id=None,reveal=False):
    _model.require_unlocked()
    workspace_id=store.profile_id
    uid=str(layer_uid if layer_uid is not None else "").strip()
    virtual=not uid or uid==_library.CANVAS or uid.startswith(_library.BUILTIN_PREFIX)
    if virtual:
        if not target_id:raise ValueError("Choose a profile.")
        target_id=_model.clean_target_id(target_id)
    else:
        owner=_library.layer_target(workspace_id,_library.clean_layer_uid(uid))
        if target_id and _model.clean_target_id(target_id)!=owner:raise ValueError(_library.GONE_LAYER)
        target_id=owner
    _actions.row_of(store,target_id)
    found=catalog(store,target_id,reveal is True)
    if uid.startswith(_library.BUILTIN_PREFIX):return project_category(store,found,target_id,_library.builtin_category(uid),reveal is True)
    out=project_layer(found,_library.resolve(workspace_id,target_id,uid),reveal is True)
    if virtual:out["layer"]["uid"]=_library.CANVAS
    return out
def layer_search(store,layer_uid,query,target_id=None,reveal=False):
    query=_library.clean_query(query)
    found=layer_get(store,layer_uid,target_id,reveal)
    by_id={node["id"]:node for node in found["nodes"]}
    items=[]
    for node in found["nodes"]:
        sub=sub_text(node,by_id)
        if query in (str(node.get("label") or "")+" "+sub+" "+str(node.get("type") or "")).lower():items.append({"ref":node["id"],"type":node.get("type",""),"label":node.get("label",""),"sub":sub})
    links=[{"id":edge["id"],"from":edge["from"],"to":edge["to"],"relation":edge["relation"],"label":edge.get("label",""),"note":edge.get("note","")} for edge in found["edges"] if query in (str(edge.get("label") or "")+" "+str(edge.get("relation") or "").replace("_"," ")+" "+str(edge.get("note") or "")).lower()]
    return {"query":query,"layer_uid":found["layer"]["uid"],"items":items,"links":links,"total":len(items)+len(links)}
