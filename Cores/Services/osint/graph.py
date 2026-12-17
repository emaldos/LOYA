import os,re
from collections import deque
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
from Cores.Services.osint import complete as _complete
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import model as _model
from Cores.Services.osint import view as _view
NODES_MAX=600
NODES_HARD_MAX=5000
EXPAND_MAX=50
CLUSTER_THRESHOLD=600
DEPTH_MAX=6
HOPS_MAX=6
PATHS_MAX=10
VISIT_MAX=20000
LAYOUT_NAME="graph_layouts.json"
LAYOUT_KEYS_MAX=200
LAYOUT_PINS_MAX=2000
LAYOUT_COORDINATE_MAX=1000000
OPTION_KEYS=("include_derived","focus","depth","expand","expand_offset","types","max_nodes","origins")
EXPAND_OFFSET_MAX=100000
HOST_REF_RX=re.compile(r"^hg:[a-z]:[0-9a-f]{12}\Z")
PHYSICAL_REF_RX=re.compile(r"^phys:pi_[0-9a-f]{16}\Z")
def pin_ref(value):return isinstance(value,str) and len(value)<=_model.REF_MAX and "\n" not in value and bool(_model.REF_RX.match(value) or HOST_REF_RX.match(value) or PHYSICAL_REF_RX.match(value))
def _layout_path():return os.path.join(_common_db.data_dir(),LAYOUT_NAME)
def layout_key(workspace_id,target_id):return "osint:"+workspace_id+":"+target_id
def layout_storable():return _doc_store.is_doc_path(_layout_path()) or not _common_db.encryption_configured()
def _layout_doc():
    data=_doc_store.read_json(_layout_path(),{}) if layout_storable() else {}
    layouts=data.get("layouts") if isinstance(data,dict) and isinstance(data.get("layouts"),dict) else {}
    return {"version":data.get("version",1) if isinstance(data,dict) else 1,"layouts":layouts}
def _clean_pins(pins):
    out={}
    for node_id,point in (pins.items() if isinstance(pins,dict) else []):
        if not pin_ref(node_id) or not isinstance(point,(list,tuple)) or len(point)!=2:continue
        try:x,y=float(point[0]),float(point[1])
        except (TypeError,ValueError):continue
        if x!=x or y!=y or abs(x)>LAYOUT_COORDINATE_MAX or abs(y)>LAYOUT_COORDINATE_MAX:continue
        out[node_id]=[round(x,1),round(y,1)]
        if len(out)>=LAYOUT_PINS_MAX:break
    return out
def layout_get(workspace_id,target_id):
    key=layout_key(workspace_id,target_id)
    entry=_layout_doc()["layouts"].get(key)
    return {"key":key,"pins":_clean_pins(entry.get("pins")) if isinstance(entry,dict) else {},"storable":layout_storable()}
def layout_save(workspace_id,target_id,pins):
    key=layout_key(workspace_id,target_id)
    clean=_clean_pins(pins)
    if not layout_storable():return {"key":key,"saved":False,"pins":clean}
    document=_layout_doc()
    layouts=document["layouts"]
    if clean:layouts[key]={"pins":clean,"updated_at":datetime.now(timezone.utc).isoformat()}
    else:layouts.pop(key,None)
    if len(layouts)>LAYOUT_KEYS_MAX:
        for old in sorted(layouts,key=lambda name:str((layouts[name] or {}).get("updated_at") or ""))[:len(layouts)-LAYOUT_KEYS_MAX]:layouts.pop(old,None)
    _doc_store.write_json(_layout_path(),document)
    return {"key":key,"saved":True,"pins":clean}
def layout_forget(workspace_id,target_id):
    if not layout_storable():return False
    document=_layout_doc()
    if document["layouts"].pop(layout_key(workspace_id,target_id),None) is None:return False
    _doc_store.write_json(_layout_path(),document)
    return True
def clean_options(options):
    options=options if isinstance(options,dict) else {}
    unknown=[key for key in options if key not in OPTION_KEYS]
    if unknown:raise ValueError("Unknown graph option "+_model.text(unknown[0],40)+".")
    try:depth=int(options.get("depth") or 2);max_nodes=int(options.get("max_nodes") or NODES_MAX);offset=int(options.get("expand_offset") or 0)
    except (TypeError,ValueError):raise ValueError("Depth, max_nodes and expand_offset are whole numbers.") from None
    if isinstance(options.get("expand_offset"),bool) or not 0<=offset<=EXPAND_OFFSET_MAX:raise ValueError("The expand offset is a whole number from 0 to "+str(EXPAND_OFFSET_MAX)+".")
    focus=_model.clean_ref(options["focus"]) if options.get("focus") else ""
    expand=_model.clean_ref(options["expand"]) if options.get("expand") else ""
    return {"include_derived":options.get("include_derived") is not False,"focus":focus,"depth":max(1,min(depth,DEPTH_MAX)),"expand":expand,"expand_offset":offset if expand else 0,"types":_view._list_filter(options.get("types"),_model.NODE_TYPES),"origins":_view._list_filter(options.get("origins"),_model.ORIGINS),"max_nodes":max(1,min(max_nodes,NODES_HARD_MAX))}
def _adjacency(edges):
    out={}
    for edge in edges:
        out.setdefault(edge["from"],[]).append((edge["to"],edge))
        out.setdefault(edge["to"],[]).append((edge["from"],edge))
    return out
def _node(entity):return {"id":entity["ref"],"type":entity["type"],"label":entity["label"],"confidence":entity["confidence"],"review":entity["review"],"sources":entity["sources"],"loot":entity.get("loot",0),"personal":entity["type"] in _model.PERSONAL_LABEL_TYPES}
def _edges(workspace_id,projection,clean):
    edges=_view.all_links(workspace_id,projection,None,clean["include_derived"])
    if clean["origins"]:edges=[edge for edge in edges if edge["origin"] in clean["origins"]]
    return [_layers.decorate(dict(edge,label=_model.RELATION_LABELS.get(edge["relation"],edge["relation"]))) for edge in edges if edge["from"] in projection.entities and edge["to"] in projection.entities]
def graph(workspace_id,row,options=None,studio=False):
    clean=clean_options(options)
    projection=_view.project(row,workspace_id if studio else "")
    edges=_edges(workspace_id,projection,clean)
    allowed={ref for ref,entity in projection.entities.items() if not clean["types"] or entity["type"] in clean["types"] or ref==projection.root}
    edges=[edge for edge in edges if edge["from"] in allowed and edge["to"] in allowed]
    adjacency=_adjacency(edges)
    truncated=False;paging=None
    if clean["expand"]:
        if clean["expand"] not in projection.entities:raise ValueError("That entity is not in this profile.")
        neighbours=[other for other,_edge in adjacency.get(clean["expand"],[])]
        unique=list(dict.fromkeys(neighbours))
        offset=clean["expand_offset"];page=unique[offset:offset+EXPAND_MAX]
        chosen=[clean["expand"]]+page
        truncated=len(unique)>offset+EXPAND_MAX
        paging={"ref":clean["expand"],"offset":offset,"count":len(page),"total":len(unique),"next_offset":offset+len(page) if truncated else None}
    elif clean["focus"]:
        if clean["focus"] not in projection.entities:raise ValueError("That entity is not in this profile.")
        seen={clean["focus"]:0};queue=deque([clean["focus"]]);chosen=[clean["focus"]]
        while queue:
            current=queue.popleft()
            if seen[current]>=clean["depth"]:continue
            for other,_edge in adjacency.get(current,[]):
                if other in seen:continue
                if len(chosen)>=clean["max_nodes"]:
                    truncated=True;break
                seen[other]=seen[current]+1;chosen.append(other);queue.append(other)
    else:
        chosen=[ref for ref in projection.entities if ref in allowed]
        if len(chosen)>clean["max_nodes"]:
            truncated=True;chosen=chosen[:clean["max_nodes"]]
    keep=set(chosen)
    nodes=[_node(projection.entities[ref]) for ref in chosen]
    if studio:_complete.decorate_nodes(workspace_id,projection,nodes)
    shown=[edge for edge in edges if edge["from"] in keep and edge["to"] in keep]
    counts={}
    for entity in projection.entities.values():counts[entity["type"]]=counts.get(entity["type"],0)+1
    out={"nodes":nodes,"edges":shown,"root":projection.root,"total_nodes":len(projection.entities),"counts":counts,"truncated":truncated,"cluster":len(projection.entities)>CLUSTER_THRESHOLD,"layout":layout_get(workspace_id,projection.target_id)}
    if paging:out["expand"]=paging
    return out
def paths(workspace_id,row,start_ref,end_ref,max_hops=4,relations=None,include_derived=True,studio=False):
    start_ref=_model.clean_ref(start_ref);end_ref=_model.clean_ref(end_ref)
    try:max_hops=int(max_hops)
    except (TypeError,ValueError):raise ValueError("Max hops is a whole number from 1 to 6.") from None
    if not 1<=max_hops<=HOPS_MAX:raise ValueError("Max hops is a whole number from 1 to 6.")
    wanted=_view._list_filter(relations,_model.RELATIONS,len(_model.RELATIONS))
    projection=_view.project(row,workspace_id if studio else "")
    for ref in (start_ref,end_ref):
        if ref not in projection.entities:raise ValueError("That entity is not in this profile.")
    edges=[edge for edge in _edges(workspace_id,projection,{"include_derived":include_derived is not False,"origins":[]}) if not wanted or edge["relation"] in wanted]
    if start_ref==end_ref:return {"status":"found","paths":[{"refs":[start_ref],"edges":[]}],"hops":0,"visited":1}
    adjacency=_adjacency(edges)
    depth={start_ref:0};parents={start_ref:[]};queue=deque([start_ref]);visited=1;limit=False
    while queue:
        current=queue.popleft()
        if depth[current]>=max_hops or (end_ref in depth and depth[current]>=depth[end_ref]):continue
        for other,edge in adjacency.get(current,[]):
            if other not in depth:
                if visited>=VISIT_MAX:
                    limit=True;break
                depth[other]=depth[current]+1;parents[other]=[(current,edge["id"])];queue.append(other);visited+=1
            elif depth[other]==depth[current]+1 and len(parents[other])<PATHS_MAX:parents[other].append((current,edge["id"]))
        if limit:break
    if end_ref not in depth:return {"status":"limit_reached" if limit else "no_match","paths":[],"hops":0,"visited":visited}
    found=[]
    def walk(ref,refs,edge_ids):
        if len(found)>=PATHS_MAX:return
        if ref==start_ref:
            found.append({"refs":[start_ref]+refs,"edges":edge_ids});return
        for parent,edge_id in parents[ref]:walk(parent,[ref]+refs,[edge_id]+edge_ids)
    walk(end_ref,[],[])
    nodes={ref for path in found for ref in path["refs"]}
    return {"status":"limit_reached" if limit and not found else "found","paths":found,"hops":depth[end_ref],"visited":visited,"nodes":[_node(projection.entities[ref]) for ref in nodes if ref in projection.entities]}
