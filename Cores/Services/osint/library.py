import json,re,threading,uuid
from Cores import common_db as _common_db
from Cores.Services.osint import graph as _graph
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import model as _model
TABLES=(
    "CREATE TABLE IF NOT EXISTS OsintFolders(uid TEXT PRIMARY KEY,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,parent_uid TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_osint_folders_target ON OsintFolders(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS OsintLayers(uid TEXT PRIMARY KEY,workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,folder_uid TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL DEFAULT 'layer',name TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,items_json TEXT NOT NULL DEFAULT '[]',links_json TEXT NOT NULL DEFAULT 'null',extra_links_json TEXT NOT NULL DEFAULT '[]',pins_json TEXT NOT NULL DEFAULT '{}',filters_json TEXT NOT NULL DEFAULT '{}',view_mode TEXT NOT NULL DEFAULT '2d',category TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,created_by TEXT NOT NULL DEFAULT 'operator')",
    "CREATE INDEX IF NOT EXISTS idx_osint_layers_target ON OsintLayers(workspace_id,target_id)",
    "CREATE TABLE IF NOT EXISTS OsintLibraryPrefs(workspace_id TEXT NOT NULL,target_id TEXT NOT NULL,show_scan_data INTEGER NOT NULL DEFAULT 0,updated_at TEXT NOT NULL,PRIMARY KEY(workspace_id,target_id))",
)
TABLE_NAMES=("OsintFolders","OsintLayers","OsintLibraryPrefs")
FOLDER_COLUMNS=("uid","target_id","parent_uid","name","position","created_at","updated_at")
LAYER_COLUMNS=("uid","target_id","folder_uid","kind","name","position","items_json","links_json","extra_links_json","pins_json","filters_json","view_mode","category","note","created_at","updated_at","created_by")
DEPTH_MAX=6
LAYERS_MAX=500
FOLDERS_MAX=200
NAME_MAX=80
ITEMS_MAX=2000
LINK_REFS_MAX=5000
EXTRA_LINKS_MAX=2000
LINK_ID_MAX=300
PINS_MAX=4000
FILTERS_MAX=4000
QUERY_MAX=80
COORDINATE_MAX=1000000
VIEW_MODES=("2d","3d")
CREATED_BY=("operator","ai","demo")
CANVAS="canvas"
CANVAS_NAME="Canvas"
BUILTIN_FOLDER="builtin:connections"
BUILTIN_FOLDER_NAME="Connection layers"
BUILTIN_PREFIX="cat:"
BUILTIN_MESSAGE="Connection layers are built in and cannot be changed."
GONE_FOLDER="That folder is not in this profile."
GONE_LAYER="That layer is not in this profile."
NAME_MESSAGE="A name has 1 to "+str(NAME_MAX)+" characters."
FOLDER_UID_RX=re.compile(r"^of_[0-9a-f]{16}\Z")
LAYER_UID_RX=re.compile(r"^ol_[0-9a-f]{16}\Z")
PHYSICAL_REF_RX=_graph.PHYSICAL_REF_RX
LAYER_RELATIONS=tuple(_model.RELATIONS)+("runs_service","in_segment","affects","found_on","works_on","in_domain")
LAYER_RELATION_LABELS=dict(_model.RELATION_LABELS,runs_service="runs",in_segment="in segment",affects="affects",found_on="found on",works_on="works on",in_domain="in domain")
ERASABLE_PREFIXES=("rec:","val:","txt:","loot:","note:","ev:")
_ready=set()
_schema_lock=threading.Lock()
def ensure(con):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _schema_lock:
        if key in _ready:return
        for statement in TABLES:con.execute(statement)
        con.commit()
        _ready.add(key)
def forget():
    with _schema_lock:_ready.clear()
class _Connection:
    def __enter__(self):
        self.inner=_model.connection()
        con=self.inner.__enter__()
        try:ensure(con)
        except Exception:
            self.inner.__exit__(None,None,None)
            raise
        return con
    def __exit__(self,kind,value,trace):return self.inner.__exit__(kind,value,trace)
def connection():return _Connection()
def audit(action,target_id,**fields):
    try:
        from Cores.Services import security_service as _security
        parts=["action="+action,"profile="+_model.text(target_id,120)]+[key+"="+_model.text(value,60) for key,value in fields.items() if value not in (None,"")]
        _security.log_audit_event("osint_reference" if action.startswith("reference") else "osint_library"," ".join(parts),True)
    except Exception:pass
def new_uid(prefix):return prefix+"_"+uuid.uuid4().hex[:16]
def valid_ref(value):return isinstance(value,str) and _graph.pin_ref(value)
def clean_any_ref(value):
    ref=str(value if value is not None else "").strip()
    if not valid_ref(ref):raise ValueError("That reference is not valid.")
    return ref
def is_builtin(uid):return isinstance(uid,str) and (uid==BUILTIN_FOLDER or uid.startswith(BUILTIN_PREFIX))
def builtin_category(uid):
    name=str(uid or "")[len(BUILTIN_PREFIX):]
    if not str(uid or "").startswith(BUILTIN_PREFIX) or name not in _layers.CATEGORIES:raise ValueError(GONE_LAYER)
    return name
def clean_name(value):
    if not isinstance(value,str):raise ValueError(NAME_MESSAGE)
    name=" ".join(value.replace("\x00","").split())
    if not 1<=len(name)<=NAME_MAX:raise ValueError(NAME_MESSAGE)
    return name
def clean_folder_uid(value,allow_top=True):
    uid=str(value if value is not None else "").strip()
    if not uid and allow_top:return ""
    if uid==BUILTIN_FOLDER:raise ValueError(BUILTIN_MESSAGE)
    if not FOLDER_UID_RX.match(uid):raise ValueError(GONE_FOLDER)
    return uid
def clean_layer_uid(value):
    uid=str(value if value is not None else "").strip()
    if is_builtin(uid):raise ValueError(BUILTIN_MESSAGE)
    if not LAYER_UID_RX.match(uid):raise ValueError(GONE_LAYER)
    return uid
def clean_items(values):
    if values is None:return []
    if not isinstance(values,(list,tuple)):raise ValueError("Items is a list of references.")
    if len(values)>ITEMS_MAX:raise ValueError("A layer holds at most "+str(ITEMS_MAX)+" items.")
    out=[]
    for value in values:
        ref=clean_any_ref(value)
        if ref not in out:out.append(ref)
    return out
def clean_links(values):
    if values is None:return None
    if not isinstance(values,(list,tuple)):raise ValueError("Links is a list of link ids, or nothing to show every link.")
    if len(values)>LINK_REFS_MAX:raise ValueError("A layer holds at most "+str(LINK_REFS_MAX)+" links.")
    out=[]
    for value in values:
        if isinstance(value,bool) or not isinstance(value,(str,int)):raise ValueError("A link id is text or a whole number.")
        text=str(value).strip()
        if not text or len(text)>LINK_ID_MAX or "\n" in text:raise ValueError("That link id is not valid.")
        if text not in out:out.append(text)
    return out
def clean_relation(value):
    relation=_model.text(value,40).lower() or "related_to"
    if relation not in LAYER_RELATIONS:raise ValueError("Choose a relation from the list.")
    return relation
def extra_link_id(link):return "ll|"+link["from"]+"|"+link["to"]+"|"+link["relation"]
def clean_extra_links(values):
    if values is None:return []
    if not isinstance(values,(list,tuple)):raise ValueError("Layer links is a list.")
    if len(values)>EXTRA_LINKS_MAX:raise ValueError("A layer holds at most "+str(EXTRA_LINKS_MAX)+" layer links.")
    out=[];seen=set()
    for value in values:
        if not isinstance(value,dict):raise ValueError("A layer link has from, to and relation.")
        link={"from":clean_any_ref(value.get("from")),"to":clean_any_ref(value.get("to")),"relation":clean_relation(value.get("relation"))}
        if link["from"]==link["to"]:raise ValueError("A link needs two different items.")
        note=_model.clean_note(value.get("note"))
        if note:link["note"]=note
        key=extra_link_id(link)
        if key in seen:continue
        seen.add(key);out.append(link)
    return out
def clean_pins(pins):
    if pins is None:return {}
    if not isinstance(pins,dict):raise ValueError("Pins is an object of reference and position.")
    out={}
    for ref,point in pins.items():
        if not valid_ref(ref) or not isinstance(point,(list,tuple)) or len(point) not in (2,3):continue
        try:numbers=[float(part) for part in point]
        except (TypeError,ValueError):continue
        if any(part!=part or abs(part)>COORDINATE_MAX for part in numbers):continue
        out[ref]=[round(part,1) for part in numbers]
        if len(out)>=PINS_MAX:break
    return out
def clean_filters(filters):
    if filters is None:return {}
    if not isinstance(filters,dict):raise ValueError("Filters is an object.")
    try:raw=json.dumps(filters,ensure_ascii=False,separators=(",",":"),sort_keys=True)
    except (TypeError,ValueError):raise ValueError("Filters hold text, numbers and lists only.") from None
    if len(raw)>FILTERS_MAX:raise ValueError("The filters are too large to store on a layer.")
    return json.loads(raw)
def clean_view_mode(value):
    mode=_model.text(value,4).lower() or "2d"
    if mode not in VIEW_MODES:raise ValueError("The view mode is 2d or 3d.")
    return mode
def clean_category(value):
    name=_model.text(value,40).lower()
    if name and name not in _layers.CATEGORIES:raise ValueError("Choose a connection category from the list.")
    return name
def clean_query(value):
    query=_model.text(value,200).lower()
    if not query:raise ValueError("Type something to search for.")
    if len(query)>QUERY_MAX:raise ValueError("Search for at most "+str(QUERY_MAX)+" characters.")
    return query
def _loads(raw,default):
    try:return json.loads(raw)
    except (TypeError,ValueError):return default
def _dumps(value):return json.dumps(value,ensure_ascii=False,separators=(",",":"))
def _folder_rows(con,workspace_id,target_id):return [dict(zip(FOLDER_COLUMNS,row)) for row in con.execute("SELECT "+",".join(FOLDER_COLUMNS)+" FROM OsintFolders WHERE workspace_id=? AND target_id=? ORDER BY position,name,uid",(workspace_id,target_id)).fetchall()]
def _layer_view(row):
    item=dict(zip(LAYER_COLUMNS,row))
    items=_loads(item.pop("items_json"),[]);links=_loads(item.pop("links_json"),None);extra=_loads(item.pop("extra_links_json"),[]);pins=_loads(item.pop("pins_json"),{});filters=_loads(item.pop("filters_json"),{})
    item.update({"items":[ref for ref in items if valid_ref(ref)] if isinstance(items,list) else [],"links":[str(link) for link in links] if isinstance(links,list) else None,"extra_links":[link for link in extra if isinstance(link,dict)] if isinstance(extra,list) else [],"pins":pins if isinstance(pins,dict) else {},"filters":filters if isinstance(filters,dict) else {},"position":int(item["position"] or 0),"builtin":False,"readonly":False})
    return item
def _layer_rows(con,workspace_id,target_id,kind="layer"):return [_layer_view(row) for row in con.execute("SELECT "+",".join(LAYER_COLUMNS)+" FROM OsintLayers WHERE workspace_id=? AND target_id=? AND kind=? ORDER BY position,name,uid",(workspace_id,target_id,kind)).fetchall()]
def summary(layer):
    out={key:layer[key] for key in ("uid","name","folder_uid","position","view_mode","category","note","builtin","readonly","created_at","updated_at")}
    out["items"]=len(layer["items"]);out["links"]=(len(layer["links"]) if layer["links"] is not None else 0)+len(layer["extra_links"])
    return out
def public(layer):return {key:value for key,value in layer.items() if key not in ("kind","created_by")}
def _folder_row(con,workspace_id,target_id,uid):
    row=con.execute("SELECT "+",".join(FOLDER_COLUMNS)+" FROM OsintFolders WHERE workspace_id=? AND target_id=? AND uid=?",(workspace_id,target_id,uid)).fetchone()
    if row is None:raise ValueError(GONE_FOLDER)
    return dict(zip(FOLDER_COLUMNS,row))
def _layer_row(con,workspace_id,uid,target_id=""):
    row=con.execute("SELECT "+",".join(LAYER_COLUMNS)+" FROM OsintLayers WHERE workspace_id=? AND uid=?",(workspace_id,uid)).fetchone()
    if row is None or (target_id and row[1]!=target_id):raise ValueError(GONE_LAYER)
    return _layer_view(row)
def _depths(folders):
    by_uid={folder["uid"]:folder for folder in folders}
    out={}
    def depth(uid,guard=0):
        if uid in out:return out[uid]
        parent=by_uid[uid]["parent_uid"]
        out[uid]=1 if not parent or parent not in by_uid or guard>FOLDERS_MAX else depth(parent,guard+1)+1
        return out[uid]
    for uid in by_uid:depth(uid)
    return out
def _descendants(folders,uid):
    children={}
    for folder in folders:children.setdefault(folder["parent_uid"],[]).append(folder["uid"])
    out=[];queue=[uid]
    while queue:
        current=queue.pop()
        for child in children.get(current,[]):
            if child not in out:
                out.append(child);queue.append(child)
    return out
def _path(folders,uid):
    by_uid={folder["uid"]:folder for folder in folders}
    names=[];guard=0
    while uid in by_uid and guard<=FOLDERS_MAX:
        names.insert(0,by_uid[uid]["name"]);uid=by_uid[uid]["parent_uid"];guard+=1
    return names
def _name_taken(rows,name,skip=""):return any(row["name"].lower()==name.lower() and row["uid"]!=skip for row in rows)
def _next_position(rows):return max([int(row["position"] or 0) for row in rows],default=-1)+1
def _folder_out(folder,folders,layers,depths):
    inside=_descendants(folders,folder["uid"])
    return dict(folder,depth=depths.get(folder["uid"],1),position=int(folder["position"] or 0),folders=sum(1 for other in folders if other["parent_uid"]==folder["uid"]),layers=sum(1 for layer in layers if layer["folder_uid"]==folder["uid"]),layers_total=sum(1 for layer in layers if layer["folder_uid"]==folder["uid"] or layer["folder_uid"] in inside),builtin=False,readonly=False)
def builtin_folder():return {"uid":BUILTIN_FOLDER,"target_id":"","parent_uid":"","name":BUILTIN_FOLDER_NAME,"position":-1,"created_at":"","updated_at":"","depth":1,"folders":0,"layers":len(_layers.CATEGORIES),"layers_total":len(_layers.CATEGORIES),"builtin":True,"readonly":True}
def builtin_layer(category,target_id=""):return {"uid":BUILTIN_PREFIX+category,"target_id":target_id,"name":_layers.CATEGORY_LABELS[category],"folder_uid":BUILTIN_FOLDER,"position":_layers.CATEGORIES.index(category),"items":[],"links":None,"extra_links":[],"pins":{},"filters":{},"view_mode":"2d","category":category,"note":"","hint":_layers.CATEGORY_HINTS[category],"builtin":True,"readonly":True,"created_at":"","updated_at":""}
def builtin_layers(target_id=""):return [builtin_layer(category,target_id) for category in _layers.CATEGORIES]
def limits():return {"depth":DEPTH_MAX,"layers":LAYERS_MAX,"folders":FOLDERS_MAX,"name":NAME_MAX,"items":ITEMS_MAX,"links":LINK_REFS_MAX,"extra_links":EXTRA_LINKS_MAX}
def show_scan_data(workspace_id,target_id,con=None):
    if con is None:
        with connection() as own:return show_scan_data(workspace_id,target_id,own)
    row=con.execute("SELECT show_scan_data FROM OsintLibraryPrefs WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()
    return bool(row and row[0])
def set_show_scan_data(workspace_id,target_id,value):
    if not isinstance(value,bool):raise ValueError("Show scan data is on or off.")
    _model.require_unlocked()
    with connection() as con:
        before=show_scan_data(workspace_id,target_id,con)
        con.execute("INSERT INTO OsintLibraryPrefs(workspace_id,target_id,show_scan_data,updated_at) VALUES(?,?,?,?) ON CONFLICT(workspace_id,target_id) DO UPDATE SET show_scan_data=excluded.show_scan_data,updated_at=excluded.updated_at",(workspace_id,target_id,1 if value else 0,_model.now()))
    if before!=value:audit("scan_data_on" if value else "scan_data_off",target_id)
    return value
def library(workspace_id,target_id):
    _model.require_unlocked()
    with connection() as con:
        folders=_folder_rows(con,workspace_id,target_id);layers=_layer_rows(con,workspace_id,target_id);scan=show_scan_data(workspace_id,target_id,con)
    depths=_depths(folders)
    return {"target_id":target_id,"folders":[builtin_folder()]+[_folder_out(folder,folders,layers,depths) for folder in folders],"layers":[summary(layer) for layer in builtin_layers(target_id)]+[summary(layer) for layer in layers],"counts":{"folders":len(folders),"layers":len(layers)},"limits":limits(),"show_scan_data":scan}
def _check_parent(folders,parent_uid,moving=""):
    if not parent_uid:return 0
    by_uid={folder["uid"]:folder for folder in folders}
    if parent_uid not in by_uid:raise ValueError(GONE_FOLDER)
    if moving and (parent_uid==moving or parent_uid in _descendants(folders,moving)):raise ValueError("A folder cannot be moved into itself.")
    return _depths(folders)[parent_uid]
def _subtree_height(folders,uid):
    depths=_depths(folders);inside=_descendants(folders,uid)
    return max([depths[child] for child in inside],default=depths[uid])-depths[uid]+1
def folder_save(workspace_id,target_id,uid,name,parent_uid="",by="operator"):
    _model.require_unlocked()
    name=clean_name(name)
    with connection() as con:
        folders=_folder_rows(con,workspace_id,target_id)
        stamp=_model.now()
        if uid:
            uid=clean_folder_uid(uid,False)
            found=_folder_row(con,workspace_id,target_id,uid)
            if _name_taken([folder for folder in folders if folder["parent_uid"]==found["parent_uid"]],name,uid):raise ValueError("A folder with that name is already here.")
            con.execute("UPDATE OsintFolders SET name=?,updated_at=? WHERE uid=?",(name,stamp,uid))
            created=False
        else:
            parent_uid=clean_folder_uid(parent_uid)
            if len(folders)>=FOLDERS_MAX:raise ValueError("A profile holds at most "+str(FOLDERS_MAX)+" folders.")
            if _check_parent(folders,parent_uid)+1>DEPTH_MAX:raise ValueError("Folders go at most "+str(DEPTH_MAX)+" levels deep.")
            siblings=[folder for folder in folders if folder["parent_uid"]==parent_uid]
            if _name_taken(siblings,name):raise ValueError("A folder with that name is already here.")
            uid=new_uid("of")
            con.execute("INSERT INTO OsintFolders(uid,workspace_id,target_id,parent_uid,name,position,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(uid,workspace_id,target_id,parent_uid,name,_next_position(siblings),stamp,stamp))
            created=True
        folders=_folder_rows(con,workspace_id,target_id);layers=_layer_rows(con,workspace_id,target_id)
        out=_folder_out(_folder_row(con,workspace_id,target_id,uid),folders,layers,_depths(folders))
    audit("folder_create" if created else "folder_rename",target_id,folder=uid,by=by)
    return {"ok":True,"created":created,"folder":out}
def _reorder(con,table,rows,uid,position):
    order=[row["uid"] for row in rows if row["uid"]!=uid]
    if isinstance(position,bool) or not isinstance(position,int):position=len(order)
    order.insert(max(0,min(position,len(order))),uid)
    for index,item in enumerate(order):con.execute("UPDATE "+table+" SET position=? WHERE uid=?",(index,item))
def folder_move(workspace_id,target_id,uid,parent_uid,position=None):
    _model.require_unlocked()
    uid=clean_folder_uid(uid,False);parent_uid=clean_folder_uid(parent_uid)
    with connection() as con:
        folders=_folder_rows(con,workspace_id,target_id)
        found=_folder_row(con,workspace_id,target_id,uid)
        if _check_parent(folders,parent_uid,uid)+_subtree_height(folders,uid)>DEPTH_MAX:raise ValueError("Folders go at most "+str(DEPTH_MAX)+" levels deep.")
        siblings=[folder for folder in folders if folder["parent_uid"]==parent_uid]
        if _name_taken(siblings,found["name"],uid):raise ValueError("A folder with that name is already here.")
        con.execute("UPDATE OsintFolders SET parent_uid=?,updated_at=? WHERE uid=?",(parent_uid,_model.now(),uid))
        _reorder(con,"OsintFolders",siblings,uid,position)
        folders=_folder_rows(con,workspace_id,target_id);layers=_layer_rows(con,workspace_id,target_id)
        out=_folder_out(_folder_row(con,workspace_id,target_id,uid),folders,layers,_depths(folders))
    audit("folder_move",target_id,folder=uid,parent=parent_uid or "top")
    return {"ok":True,"folder":out}
def folder_delete(workspace_id,target_id,uid,force=False):
    _model.require_unlocked()
    uid=clean_folder_uid(uid,False)
    with connection() as con:
        folders=_folder_rows(con,workspace_id,target_id)
        _folder_row(con,workspace_id,target_id,uid)
        inside=_descendants(folders,uid);doomed=[uid]+inside
        layers=[layer for layer in _layer_rows(con,workspace_id,target_id) if layer["folder_uid"] in doomed]
        if (inside or layers) and force is not True:raise ValueError("That folder is not empty. It holds "+str(len(inside))+" folders and "+str(len(layers))+" layers.")
        for layer in layers:con.execute("DELETE FROM OsintLayers WHERE uid=? AND workspace_id=?",(layer["uid"],workspace_id))
        for folder_uid in doomed:con.execute("DELETE FROM OsintFolders WHERE uid=? AND workspace_id=?",(folder_uid,workspace_id))
    audit("folder_delete",target_id,folder=uid,folders=len(doomed),layers=len(layers))
    return {"ok":True,"removed":{"folders":len(doomed),"layers":len(layers)}}
def _gate(store,target_id,refs):
    if not refs:return
    from Cores.Services.osint import sources as _sources
    _sources.require_personal_allowed(store,target_id,refs)
def _free_name(rows,name):
    if not _name_taken(rows,name):return name
    base=name[:NAME_MAX-8].rstrip()
    for number in range(2,LAYERS_MAX+3):
        candidate=base+" "+str(number)
        if not _name_taken(rows,candidate):return candidate
    raise ValueError("A layer with that name is already in this folder.")
def _write_layer(con,workspace_id,layer,insert):
    values=(layer["target_id"],layer["folder_uid"],layer.get("kind","layer"),layer["name"],int(layer["position"]),_dumps(layer["items"]),_dumps(layer["links"]),_dumps(layer["extra_links"]),_dumps(layer["pins"]),_dumps(layer["filters"]),layer["view_mode"],layer["category"],layer.get("note",""),layer["created_at"],layer["updated_at"],layer.get("created_by","operator"))
    if insert:con.execute("INSERT INTO OsintLayers(uid,workspace_id,target_id,folder_uid,kind,name,position,items_json,links_json,extra_links_json,pins_json,filters_json,view_mode,category,note,created_at,updated_at,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(layer["uid"],workspace_id)+values)
    else:con.execute("UPDATE OsintLayers SET target_id=?,folder_uid=?,kind=?,name=?,position=?,items_json=?,links_json=?,extra_links_json=?,pins_json=?,filters_json=?,view_mode=?,category=?,note=?,created_at=?,updated_at=?,created_by=? WHERE uid=? AND workspace_id=?",values+(layer["uid"],workspace_id))
def layer_save(store,target_id,request,by="operator"):
    _model.require_unlocked()
    if not isinstance(request,dict):raise ValueError("Send the layer to save.")
    workspace_id=store.profile_id
    uid=request.get("uid")
    if uid and is_builtin(str(uid)):raise ValueError(BUILTIN_MESSAGE)
    clean={}
    for key,cleaner in (("name",clean_name),("folder_uid",clean_folder_uid),("items",clean_items),("links",clean_links),("extra_links",clean_extra_links),("pins",clean_pins),("filters",clean_filters),("view_mode",clean_view_mode),("category",clean_category)):
        if key in request and (request[key] is not None or key in ("links","folder_uid")):clean[key]=cleaner(request[key])
    with connection() as con:
        before=_layer_row(con,workspace_id,clean_layer_uid(uid),target_id) if uid else None
        if before is not None and before.get("kind")!="layer":raise ValueError(GONE_LAYER)
    known=set(before["items"]) if before else set()
    fresh=[ref for ref in clean.get("items",[]) if ref not in known]
    for link in clean.get("extra_links",[]):fresh.extend(ref for ref in (link["from"],link["to"]) if ref not in known)
    _gate(store,target_id,fresh)
    stamp=_model.now()
    with connection() as con:
        layers=_layer_rows(con,workspace_id,target_id)
        if before is None:
            if "name" not in clean:raise ValueError(NAME_MESSAGE)
            if len(layers)>=LAYERS_MAX:raise ValueError("A profile holds at most "+str(LAYERS_MAX)+" layers.")
            layer={"uid":new_uid("ol"),"target_id":target_id,"folder_uid":"","kind":"layer","name":"","position":0,"items":[],"links":None,"extra_links":[],"pins":{},"filters":{},"view_mode":"2d","category":"","note":"","created_at":stamp,"updated_at":stamp,"created_by":by if by in CREATED_BY else "operator"}
        else:layer=_layer_row(con,workspace_id,before["uid"],target_id)
        moved="folder_uid" in clean and clean["folder_uid"]!=layer["folder_uid"]
        renamed="name" in clean and clean["name"]!=layer["name"]
        layer.update(clean);layer["updated_at"]=stamp
        if layer["folder_uid"]:_folder_row(con,workspace_id,target_id,layer["folder_uid"])
        siblings=[other for other in layers if other["folder_uid"]==layer["folder_uid"]]
        if _name_taken(siblings,layer["name"],layer["uid"]):raise ValueError("A layer with that name is already in this folder.")
        if before is None or moved:layer["position"]=_next_position([other for other in siblings if other["uid"]!=layer["uid"]])
        if "items" in clean or "pins" in clean:layer["pins"]={ref:point for ref,point in layer["pins"].items() if ref in layer["items"]}
        if "items" in clean:layer["extra_links"]=[link for link in layer["extra_links"] if link["from"] in layer["items"] and link["to"] in layer["items"]]
        _write_layer(con,workspace_id,layer,before is None)
        out=_layer_row(con,workspace_id,layer["uid"],target_id)
    if before is None:audit("layer_create",target_id,layer=out["uid"],items=len(out["items"]),by=by)
    else:
        if renamed:audit("layer_rename",target_id,layer=out["uid"],by=by)
        if moved:audit("layer_move",target_id,layer=out["uid"],folder=out["folder_uid"] or "top")
        if fresh:audit("reference_add",target_id,layer=out["uid"],count=len(set(fresh)),by=by)
    return {"ok":True,"created":before is None,"layer":public(out)}
def layer(workspace_id,uid,target_id=""):
    _model.require_unlocked()
    with connection() as con:return _layer_row(con,workspace_id,clean_layer_uid(uid),target_id)
def layer_target(workspace_id,uid):
    _model.require_unlocked()
    uid=str(uid if uid is not None else "").strip()
    if not LAYER_UID_RX.match(uid):return ""
    with connection() as con:row=con.execute("SELECT target_id FROM OsintLayers WHERE workspace_id=? AND uid=?",(workspace_id,uid)).fetchone()
    if row is None:raise ValueError(GONE_LAYER)
    return row[0]
def canvas(workspace_id,target_id,create=False,con=None):
    if con is None:
        with connection() as own:return canvas(workspace_id,target_id,create,own)
    found=_layer_rows(con,workspace_id,target_id,CANVAS)
    if found:return found[0]
    stamp=_model.now()
    blank={"uid":new_uid("ol"),"target_id":target_id,"folder_uid":"","kind":CANVAS,"name":CANVAS_NAME,"position":0,"items":[],"links":None,"extra_links":[],"pins":{},"filters":{},"view_mode":"2d","category":"","note":"","created_at":stamp,"updated_at":stamp,"created_by":"operator","builtin":False,"readonly":False}
    if create:_write_layer(con,workspace_id,blank,True)
    return blank
def resolve(workspace_id,target_id,layer_uid,create=False):
    uid=str(layer_uid if layer_uid is not None else "").strip()
    if not uid or uid==CANVAS:return canvas(workspace_id,target_id,create)
    found=layer(workspace_id,uid,target_id)
    if found.get("kind")!="layer":raise ValueError(GONE_LAYER)
    return found
def update_refs(workspace_id,found,items,pins,extra_links):
    _model.require_unlocked()
    with connection() as con:
        current=canvas(workspace_id,found["target_id"],True,con) if found.get("kind")==CANVAS else _layer_row(con,workspace_id,found["uid"],found["target_id"])
        if len(items)>ITEMS_MAX:raise ValueError("A layer holds at most "+str(ITEMS_MAX)+" items.")
        current.update({"items":list(items),"pins":clean_pins(pins),"extra_links":list(extra_links)[:EXTRA_LINKS_MAX],"updated_at":_model.now()})
        _write_layer(con,workspace_id,current,False)
        return _layer_row(con,workspace_id,current["uid"])
def layer_delete(workspace_id,target_id,uid):
    _model.require_unlocked()
    uid=clean_layer_uid(uid)
    with connection() as con:
        found=_layer_row(con,workspace_id,uid,target_id)
        if found.get("kind")!="layer":raise ValueError(GONE_LAYER)
        removed=con.execute("DELETE FROM OsintLayers WHERE uid=? AND workspace_id=?",(uid,workspace_id)).rowcount>0
    audit("layer_delete",target_id,layer=uid,items=len(found["items"]))
    return {"ok":True,"removed":removed,"uid":uid}
def layer_duplicate(workspace_id,target_id,uid,name=None,folder_uid=None,by="operator"):
    _model.require_unlocked()
    uid=clean_layer_uid(uid)
    with connection() as con:
        found=_layer_row(con,workspace_id,uid,target_id)
        if found.get("kind")!="layer":raise ValueError(GONE_LAYER)
        layers=_layer_rows(con,workspace_id,target_id)
        if len(layers)>=LAYERS_MAX:raise ValueError("A profile holds at most "+str(LAYERS_MAX)+" layers.")
        folder=found["folder_uid"] if folder_uid is None else clean_folder_uid(folder_uid)
        if folder:_folder_row(con,workspace_id,target_id,folder)
        siblings=[other for other in layers if other["folder_uid"]==folder]
        if name is not None:
            wanted=clean_name(name)
            if _name_taken(siblings,wanted):raise ValueError("A layer with that name is already in this folder.")
        else:wanted=_free_name(siblings,found["name"][:NAME_MAX-5].rstrip()+" copy")
        stamp=_model.now()
        copy=dict(found,uid=new_uid("ol"),name=wanted,folder_uid=folder,position=_next_position(siblings),created_at=stamp,updated_at=stamp,created_by=by if by in CREATED_BY else "operator",note="")
        _write_layer(con,workspace_id,copy,True)
        out=_layer_row(con,workspace_id,copy["uid"],target_id)
    audit("layer_create",target_id,layer=out["uid"],source=uid,items=len(out["items"]),by=by)
    return {"ok":True,"layer":public(out)}
def layer_move(workspace_id,target_id,uid,folder_uid,position=None):
    _model.require_unlocked()
    uid=clean_layer_uid(uid);folder_uid=clean_folder_uid(folder_uid)
    with connection() as con:
        found=_layer_row(con,workspace_id,uid,target_id)
        if found.get("kind")!="layer":raise ValueError(GONE_LAYER)
        if folder_uid:_folder_row(con,workspace_id,target_id,folder_uid)
        siblings=[other for other in _layer_rows(con,workspace_id,target_id) if other["folder_uid"]==folder_uid]
        if _name_taken(siblings,found["name"],uid):raise ValueError("A layer with that name is already in this folder.")
        con.execute("UPDATE OsintLayers SET folder_uid=?,updated_at=? WHERE uid=? AND workspace_id=?",(folder_uid,_model.now(),uid,workspace_id))
        _reorder(con,"OsintLayers",siblings,uid,position)
        out=_layer_row(con,workspace_id,uid,target_id)
    audit("layer_move",target_id,layer=uid,folder=folder_uid or "top")
    return {"ok":True,"layer":public(out)}
def library_search(workspace_id,target_id,query):
    _model.require_unlocked()
    query=clean_query(query)
    with connection() as con:
        folders=_folder_rows(con,workspace_id,target_id);layers=_layer_rows(con,workspace_id,target_id)
    depths=_depths(folders)
    found_folders=[dict(builtin_folder(),path=[])] if query in BUILTIN_FOLDER_NAME.lower() else []
    found_folders+=[dict(_folder_out(folder,folders,layers,depths),path=_path(folders,folder["parent_uid"])) for folder in folders if query in folder["name"].lower()]
    found_layers=[dict(summary(item),path=[BUILTIN_FOLDER_NAME],hint=item["hint"]) for item in builtin_layers(target_id) if query in item["name"].lower()]
    found_layers+=[dict(summary(item),path=_path(folders,item["folder_uid"])) for item in layers if query in item["name"].lower()]
    return {"query":query,"folders":found_folders,"layers":found_layers}
def prune(workspace_id,target_id,known,con=None):
    if con is None:
        with connection() as own:return prune(workspace_id,target_id,known,own)
    known=set(known);dropped=0;stamp=_model.now()
    for kind in ("layer",CANVAS):
        for found in _layer_rows(con,workspace_id,target_id,kind):
            gone={ref for ref in found["items"] if ref.startswith(ERASABLE_PREFIXES) and ref not in known}
            if not gone:continue
            found["items"]=[ref for ref in found["items"] if ref not in gone]
            found["pins"]={ref:point for ref,point in found["pins"].items() if ref not in gone}
            found["extra_links"]=[link for link in found["extra_links"] if link.get("from") not in gone and link.get("to") not in gone]
            found["note"]=str(len(gone))+(" item was" if len(gone)==1 else " items were")+" erased from the profile and left this layer on "+stamp[:10]+"."
            found["updated_at"]=stamp
            _write_layer(con,workspace_id,found,False)
            dropped+=len(gone)
    return dropped
def prune_after_erase(store,target_id):
    from Cores.Services.osint import view as _view
    workspace_id=store.profile_id
    row=store.get_target(target_id)
    known=set(_view.project(row,workspace_id).entities) if row is not None else set()
    try:
        from Cores.Services import loot_service as _loot
        known.update("loot:%d"%int(item["id"]) for item in _loot.list_loot(workspace_id,target_id) if isinstance(item,dict) and item.get("id") is not None)
    except Exception:pass
    dropped=prune(workspace_id,target_id,known)
    if dropped:audit("reference_erase",target_id,count=dropped)
    try:
        from Cores.Services.osint import sources as _sources
        _sources.forget_cache()
    except Exception:pass
    return dropped
def delete_target(workspace_id,target_id,con=None):
    if con is None:
        with connection() as own:return delete_target(workspace_id,target_id,own)
    removed=0
    for table in TABLE_NAMES:removed+=con.execute("DELETE FROM "+table+" WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
    return removed
