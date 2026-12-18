from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
PRIVATE_MAIL="A private mail address is not kept on a map. Use the work address, or review it in OSINT first."
def audit(event,**fields):
    try:
        from Cores.Services import security_service as _security
        detail=" ".join(key+"="+_model.text(value,80) for key,value in fields.items() if value not in (None,""))
        _security.log_audit_event(event,detail,True)
    except Exception:pass
def _targets():
    from Cores.Services import targets_service as _targets_service
    return _targets_service.Store()
def _map_view(row,floors=0,items=0):
    out=dict(zip(_model.MAP_COLUMNS,row))
    out.pop("workspace_id",None)
    out["floors"]=int(floors);out["items"]=int(items)
    return out
def _floor_view(row,items=0):
    out=dict(zip(_model.FLOOR_COLUMNS,row))
    out["background"]=bool(out.pop("background_evidence",""))
    out["outline"]=_model.outline_of(out)
    out.pop("outline_json",None)
    out["position"]=int(out["position"]);out["items"]=int(items)
    return out
def item_view(row):
    out=dict(zip(_model.ITEM_COLUMNS,row))
    out["data"]=_model.loads(out.pop("data_json"))
    for key in _model.NUMBER_KEYS:out[key]=float(out[key] or 0)
    return out
def map_row(con,uid):
    uid=_model.map_uid(uid)
    row=con.execute("SELECT "+",".join(_model.MAP_COLUMNS)+" FROM PhysicalMaps WHERE uid=? AND workspace_id=?",(uid,_model.workspace())).fetchone()
    if not row:raise ValueError(_model.GONE_MAP)
    return dict(zip(_model.MAP_COLUMNS,row))
def floor_row(con,uid):
    uid=_model.floor_uid(uid)
    row=con.execute("SELECT "+",".join(_model.FLOOR_COLUMNS)+" FROM PhysicalFloors WHERE uid=?",(uid,)).fetchone()
    if not row:raise ValueError(_model.GONE_FLOOR)
    floor=dict(zip(_model.FLOOR_COLUMNS,row))
    try:found=map_row(con,floor["map_uid"])
    except ValueError:raise ValueError(_model.GONE_FLOOR) from None
    return floor,found
def item_row(con,uid):
    uid=_model.item_uid(uid)
    row=con.execute("SELECT "+",".join(_model.ITEM_COLUMNS)+" FROM PhysicalItems WHERE uid=?",(uid,)).fetchone()
    if not row:raise ValueError(_model.GONE_ITEM)
    item=item_view(row)
    try:floor,found=floor_row(con,item["floor_uid"])
    except ValueError:raise ValueError(_model.GONE_ITEM) from None
    return item,floor,found
def _counts(con,uid):
    floors=con.execute("SELECT COUNT(*) FROM PhysicalFloors WHERE map_uid=?",(uid,)).fetchone()[0]
    items=con.execute("SELECT COUNT(*) FROM PhysicalItems WHERE floor_uid IN (SELECT uid FROM PhysicalFloors WHERE map_uid=?)",(uid,)).fetchone()[0]
    return floors,items
def _touch(con,uid):con.execute("UPDATE PhysicalMaps SET updated_at=? WHERE uid=?",(_model.now(),uid))
def _clean_scope(target_id,project_uid):
    target_id="" if target_id in (None,"") else target_id
    project_uid="" if project_uid in (None,"") else project_uid
    if target_id:
        from Cores.Services.osint import model as _osint_model
        target_id=_osint_model.clean_target_id(target_id)
        if _targets().get_target(target_id) is None:raise ValueError("That profile is not in the active workspace.")
    if project_uid:
        from Cores.Services.projects import store as _projects
        project=_projects.by_uid(project_uid)
        if project is None or project.get("workspace_id")!=_model.workspace():raise ValueError("Choose a project of this workspace.")
        project_uid=project["uid"]
    return target_id,project_uid
def maps(target_id="",project_uid=""):
    _model.require_unlocked()
    sql="SELECT "+",".join(_model.MAP_COLUMNS)+" FROM PhysicalMaps WHERE workspace_id=?";values=[_model.workspace()]
    if target_id not in (None,""):
        from Cores.Services.osint import model as _osint_model
        sql+=" AND target_id=?";values.append(_osint_model.clean_target_id(target_id))
    if project_uid not in (None,""):
        sql+=" AND project_uid=?";values.append(_model.text(project_uid,40))
    out=[]
    with _model.connection() as con:
        for row in con.execute(sql+" ORDER BY updated_at DESC,name LIMIT ?",values+[_model.MAPS_MAX]).fetchall():out.append(_map_view(row,*_counts(con,row[0])))
    return {"maps":out}
def _floors(con,uid):
    counts=dict(con.execute("SELECT floor_uid,COUNT(*) FROM PhysicalItems WHERE floor_uid IN (SELECT uid FROM PhysicalFloors WHERE map_uid=?) GROUP BY floor_uid",(uid,)).fetchall())
    return [_floor_view(row,counts.get(row[0],0)) for row in con.execute("SELECT "+",".join(_model.FLOOR_COLUMNS)+" FROM PhysicalFloors WHERE map_uid=? ORDER BY position,name",(uid,)).fetchall()]
def get_map(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        found=map_row(con,uid)
        return {"map":_map_view([found[key] for key in _model.MAP_COLUMNS],*_counts(con,found["uid"])),"floors":_floors(con,found["uid"])}
def _outline_text(clean):return _model.dumps(clean["outline"]) if clean.get("outline") else ""
def _insert_floor(con,uid,clean,position=None):
    count=con.execute("SELECT COUNT(*) FROM PhysicalFloors WHERE map_uid=?",(uid,)).fetchone()[0]
    if count>=_model.FLOORS_MAX:raise ValueError("A map holds at most "+str(_model.FLOORS_MAX)+" floors.")
    if position is None:position=con.execute("SELECT COALESCE(MAX(position),-1)+1 FROM PhysicalFloors WHERE map_uid=?",(uid,)).fetchone()[0]
    floor=_model.new_uid("pf")
    con.execute("INSERT INTO PhysicalFloors(uid,map_uid,position,name,width_m,depth_m,height_m,background_evidence,outline_json) VALUES(?,?,?,?,?,?,?,'',?)",(floor,uid,int(position),clean["name"],clean["width_m"],clean["depth_m"],clean["height_m"],_outline_text(clean)))
    return floor
def map_save(request,by="operator"):
    _model.require_unlocked()
    if not isinstance(request,dict):raise ValueError("Send the map as an object.")
    stamp=_model.now()
    with _model.connection() as con:
        if request.get("uid"):
            found=map_row(con,request.get("uid"))
            name=_model.clean_name(request.get("name",found["name"]),_model.NAME_MAX,"Give the map a name.")
            notes=_model.multiline(request["notes"],_model.MAP_NOTES_MAX) if isinstance(request.get("notes"),str) else found["notes"]
            target_id,project_uid=_clean_scope(request.get("target_id",found["target_id"]),request.get("project_uid",found["project_uid"]))
            con.execute("UPDATE PhysicalMaps SET name=?,notes=?,target_id=?,project_uid=?,updated_at=? WHERE uid=?",(name,notes,target_id,project_uid,stamp,found["uid"]))
            uid=found["uid"];created=False
        else:
            name=_model.clean_name(request.get("name"),_model.NAME_MAX,"Give the map a name.")
            notes=_model.multiline(request.get("notes"),_model.MAP_NOTES_MAX) if isinstance(request.get("notes"),(str,type(None))) else ""
            target_id,project_uid=_clean_scope(request.get("target_id"),request.get("project_uid"))
            first=_model.clean_floor(request["floor"]) if request.get("floor") is not None else None
            if con.execute("SELECT COUNT(*) FROM PhysicalMaps WHERE workspace_id=?",(_model.workspace(),)).fetchone()[0]>=_model.MAPS_MAX:raise ValueError("This workspace holds at most "+str(_model.MAPS_MAX)+" maps.")
            uid=_model.new_uid("pm")
            con.execute("INSERT INTO PhysicalMaps(uid,workspace_id,target_id,project_uid,name,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(uid,_model.workspace(),target_id,project_uid,name,notes,stamp,stamp))
            if first:_insert_floor(con,uid,first)
            created=True
        found=map_row(con,uid)
        out={"ok":True,"map":_map_view([found[key] for key in _model.MAP_COLUMNS],*_counts(con,uid)),"floors":_floors(con,uid)}
    if created:audit("physical_map_create",map=uid,target=target_id,project=project_uid,by=by)
    return out
def map_delete(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        found=map_row(con,uid)
        floors,items=_counts(con,found["uid"])
        con.execute("DELETE FROM PhysicalItems WHERE floor_uid IN (SELECT uid FROM PhysicalFloors WHERE map_uid=?)",(found["uid"],))
        con.execute("DELETE FROM PhysicalFloors WHERE map_uid=?",(found["uid"],))
        con.execute("DELETE FROM PhysicalThumbs WHERE map_uid=?",(found["uid"],))
        con.execute("DELETE FROM PhysicalMaps WHERE uid=?",(found["uid"],))
    audit("physical_map_delete",map=found["uid"],target=found["target_id"],floors=floors,items=items)
    return {"ok":True,"floors":int(floors),"items":int(items)}
def floor_save(request):
    _model.require_unlocked()
    if not isinstance(request,dict):raise ValueError("Send the floor as an object.")
    with _model.connection() as con:
        if request.get("uid"):
            floor,found=floor_row(con,request.get("uid"))
            clean=_model.clean_floor(request,floor)
            for row in con.execute("SELECT "+",".join(_model.ITEM_COLUMNS)+" FROM PhysicalItems WHERE floor_uid=?",(floor["uid"],)).fetchall():
                item=item_view(row)
                if not _model.within(item,clean) or item["z"]>clean["height_m"]+_model.EDGE:raise ValueError("The new size would put objects outside this floor.")
            con.execute("UPDATE PhysicalFloors SET name=?,width_m=?,depth_m=?,height_m=?,outline_json=? WHERE uid=?",(clean["name"],clean["width_m"],clean["depth_m"],clean["height_m"],_outline_text(clean),floor["uid"]))
            uid=floor["uid"]
            if request.get("position") not in (None,""):_move(con,found["uid"],uid,request.get("position"))
        else:
            found=map_row(con,request.get("map_uid"))
            clean=_model.clean_floor(request)
            uid=_insert_floor(con,found["uid"],clean)
            if request.get("position") not in (None,""):_move(con,found["uid"],uid,request.get("position"))
        _touch(con,found["uid"])
        return {"ok":True,"floor":next(item for item in _floors(con,found["uid"]) if item["uid"]==uid)}
def _order(con,uid):return [row[0] for row in con.execute("SELECT uid FROM PhysicalFloors WHERE map_uid=? ORDER BY position,name",(uid,)).fetchall()]
def _write_order(con,order):
    for position,uid in enumerate(order):con.execute("UPDATE PhysicalFloors SET position=? WHERE uid=?",(position,uid))
def _move(con,map_uid,uid,position):
    if isinstance(position,bool) or not isinstance(position,(int,float)):raise ValueError("The floor position is a whole number.")
    order=[item for item in _order(con,map_uid) if item!=uid]
    order.insert(max(0,min(len(order),int(position))),uid)
    _write_order(con,order)
def floors_reorder(uid,order):
    _model.require_unlocked()
    if not isinstance(order,list):raise ValueError("Send the floors in their new order.")
    with _model.connection() as con:
        found=map_row(con,uid)
        current=_order(con,found["uid"])
        if sorted(current)!=sorted(str(item) for item in order):raise ValueError("Send every floor of the map once.")
        _write_order(con,[str(item) for item in order])
        _touch(con,found["uid"])
        return {"ok":True,"floors":_floors(con,found["uid"])}
def floor_delete(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        floor,found=floor_row(con,uid)
        items=con.execute("SELECT COUNT(*) FROM PhysicalItems WHERE floor_uid=?",(floor["uid"],)).fetchone()[0]
        con.execute("DELETE FROM PhysicalThumbs WHERE item_uid IN (SELECT uid FROM PhysicalItems WHERE floor_uid=?)",(floor["uid"],))
        con.execute("DELETE FROM PhysicalItems WHERE floor_uid=?",(floor["uid"],))
        con.execute("DELETE FROM PhysicalFloors WHERE uid=?",(floor["uid"],))
        _write_order(con,_order(con,found["uid"]))
        _touch(con,found["uid"])
    audit("physical_floor_delete",map=found["uid"],floor=floor["uid"],items=items)
    return {"ok":True,"items":int(items)}
def items(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        floor,_found=floor_row(con,uid)
        return {"items":[item_view(row) for row in con.execute("SELECT "+",".join(_model.ITEM_COLUMNS)+" FROM PhysicalItems WHERE floor_uid=? ORDER BY rowid",(floor["uid"],)).fetchall()]}
class Gate:
    def __init__(self,found):
        self.map=found
        self.workspace=_model.workspace()
        self.authorized=set()
        self.projections={}
        self.private=None
    def authorize(self,target_id):
        if not target_id or target_id in self.authorized:return
        from Cores.Services.osint import policy as _policy
        _policy.require_write(self.workspace,target_id)
        self.authorized.add(target_id)
    def projection(self,target_id):
        if target_id not in self.projections:
            from Cores.Services.osint import view as _view
            row=_targets().get_target(target_id)
            if row is None:raise ValueError("That profile is not in the active workspace.")
            self.projections[target_id]=_view.project(row,self.workspace)
        return self.projections[target_id]
    def private_domain(self,value):
        found=_model.EMAIL_RX.match(value.strip())
        if not found:return False
        if self.private is None:
            try:
                from Cores.Services.osint import policy as _policy
                self.private={str(name).lower() for name in _policy._personal_domains()}
            except Exception:self.private=set()
        return found.group(1).lower() in self.private
    def check(self,clean,before=None):
        data=clean["data"]
        for key in _model.REF_KEYS:
            ref=data.get(key)
            if not ref or (before and (before.get("data") or {}).get(key)==ref):continue
            entity=self.projection(ref["target_id"]).entities.get(ref["ref"])
            if entity is None or entity.get("type") not in _model.REF_TYPES[key]:raise ValueError("That entity is not in this profile.")
            if key!="host_ref":self.authorize(ref["target_id"])
        signature=_model.personal_signature(clean)
        if not signature or (before and _model.personal_signature(before)==signature):return
        email=(data.get("fields") or {}).get("email","")
        if email and self.private_domain(email):raise ValueError(PRIVATE_MAIL)
        self.authorize(self.map["target_id"])
def _photo_kept(con,uid,data,before=None):
    ref=data.get("photo")
    if ref is None:
        if before and (before.get("data") or {}).get("photo"):data["photo"]=before["data"]["photo"]
        return
    if ref!="phys:"+uid or not con.execute("SELECT 1 FROM PhysicalThumbs WHERE workspace_id=? AND ref=?",(_model.workspace(),ref)).fetchone():data.pop("photo",None)
def _add(con,floor,gate,raw,stamp,by):
    uid=raw.get("uid") if isinstance(raw,dict) else None
    if uid not in (None,""):
        uid=_model.item_uid(uid)
        if con.execute("SELECT 1 FROM PhysicalItems WHERE uid=?",(uid,)).fetchone():raise ValueError("An item with that id already exists.")
    else:uid=_model.new_uid("pi")
    clean=_model.clean_item(raw,floor)
    if by in ("ai","import","demo"):clean["source"]=by
    elif clean["source"]=="demo":clean["source"]="operator"
    gate.check(clean)
    _photo_kept(con,uid,clean["data"])
    con.execute("INSERT INTO PhysicalItems(uid,floor_uid,kind,x,y,w,h,u,v,rotation,z,data_json,created_at,updated_at,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(uid,floor["uid"],clean["kind"],clean["x"],clean["y"],clean["w"],clean["h"],clean["u"],clean["v"],clean["rotation"],clean["z"],_model.dumps(clean["data"]),stamp,stamp,clean["source"]))
    return uid
def _update(con,floor,gate,raw,stamp,by):
    if not isinstance(raw,dict):raise ValueError("Send the item as an object.")
    before,owner,_found=item_row(con,raw.get("uid"))
    if owner["uid"]!=floor["uid"]:raise ValueError("That item is on another floor.")
    clean=_model.clean_item(raw,floor,before)
    if (by=="ai" and before["source"]!="ai") or (clean["source"]=="demo" and before["source"]!="demo"):clean["source"]=before["source"]
    gate.check(clean,before)
    _photo_kept(con,before["uid"],clean["data"],before if "data" not in raw or "photo" not in (raw.get("data") or {}) else None)
    con.execute("UPDATE PhysicalItems SET x=?,y=?,w=?,h=?,u=?,v=?,rotation=?,z=?,data_json=?,updated_at=?,source=? WHERE uid=?",(clean["x"],clean["y"],clean["w"],clean["h"],clean["u"],clean["v"],clean["rotation"],clean["z"],_model.dumps(clean["data"]),stamp,clean["source"],before["uid"]))
    return before["uid"]
def _delete(con,floor,raw):
    uid=raw.get("uid") if isinstance(raw,dict) else raw
    before,owner,_found=item_row(con,uid)
    if owner["uid"]!=floor["uid"]:raise ValueError("That item is on another floor.")
    con.execute("DELETE FROM PhysicalItems WHERE uid=?",(before["uid"],))
    return before["uid"]
def _read(con,uid):return item_view(con.execute("SELECT "+",".join(_model.ITEM_COLUMNS)+" FROM PhysicalItems WHERE uid=?",(uid,)).fetchone())
def items_batch(uid,ops,by="operator"):
    _model.require_unlocked()
    if not isinstance(ops,list):raise ValueError("Send the changes as a list.")
    if len(ops)>_model.BATCH_MAX:raise ValueError("Send at most "+str(_model.BATCH_MAX)+" changes at a time.")
    stamp=_model.now()
    with _model.connection() as con:
        floor,found=floor_row(con,uid)
        gate=Gate(found)
        saved=[];deleted=[]
        for entry in ops:
            if not isinstance(entry,dict) or entry.get("op") not in ("add","update","delete"):raise ValueError("Each change is an add, an update or a delete.")
            item=entry.get("item")
            if entry["op"]=="add":saved.append(_add(con,floor,gate,item,stamp,by))
            elif entry["op"]=="update":saved.append(_update(con,floor,gate,item,stamp,by))
            else:
                gone=_delete(con,floor,item)
                deleted.append(gone)
                saved=[item_id for item_id in saved if item_id!=gone]
        count=con.execute("SELECT COUNT(*) FROM PhysicalItems WHERE floor_uid=?",(floor["uid"],)).fetchone()[0]
        if count>_model.ITEMS_MAX:raise ValueError("A floor holds at most "+str(_model.ITEMS_MAX)+" items.")
        _touch(con,found["uid"])
        return {"ok":True,"items":[_read(con,item_id) for item_id in saved],"deleted":deleted,"count":int(count)}
def item_save(uid,item,by="operator"):
    if not isinstance(item,dict):raise ValueError("Send the item as an object.")
    _model.require_unlocked()
    if uid in (None,"") and item.get("uid"):
        with _model.connection() as con:uid=item_row(con,item.get("uid"))[1]["uid"]
    exists=False
    if item.get("uid"):
        with _model.connection() as con:exists=bool(con.execute("SELECT 1 FROM PhysicalItems WHERE uid=?",(_model.item_uid(item.get("uid")),)).fetchone())
    out=items_batch(uid,[{"op":"update" if exists else "add","item":item}],by)
    return {"ok":True,"item":out["items"][0]}
def item_delete(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        before,floor,found=item_row(con,uid)
        con.execute("DELETE FROM PhysicalItems WHERE uid=?",(before["uid"],))
        _touch(con,found["uid"])
    return {"ok":True}
def item(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        found,floor,owner=item_row(con,uid)
        return found,floor,owner
def whole(uid):
    _model.require_unlocked()
    with _model.connection() as con:
        found=map_row(con,uid)
        floors=[]
        for row in con.execute("SELECT "+",".join(_model.FLOOR_COLUMNS)+" FROM PhysicalFloors WHERE map_uid=? ORDER BY position,name",(found["uid"],)).fetchall():
            floor=dict(zip(_model.FLOOR_COLUMNS,row))
            floor["outline"]=_model.outline_of(floor)
            floor.pop("outline_json",None)
            floor["items"]=[item_view(item) for item in con.execute("SELECT "+",".join(_model.ITEM_COLUMNS)+" FROM PhysicalItems WHERE floor_uid=? ORDER BY rowid",(floor["uid"],)).fetchall()]
            floors.append(floor)
        return found,floors
def erase_personal(target_id):
    _model.require_unlocked()
    target_id=_model.text(target_id,200)
    if not target_id:return {"ok":True,"items":0,"photos":0}
    changed=0;photos=0;stamp=_model.now()
    with _model.connection() as con:
        owned={row[0] for row in con.execute("SELECT uid FROM PhysicalMaps WHERE workspace_id=? AND target_id=?",(_model.workspace(),target_id)).fetchall()}
        rows=con.execute("SELECT i.uid,i.kind,i.data_json,f.map_uid FROM PhysicalItems i JOIN PhysicalFloors f ON f.uid=i.floor_uid JOIN PhysicalMaps m ON m.uid=f.map_uid WHERE m.workspace_id=?",(_model.workspace(),)).fetchall()
        for uid,kind,raw,map_uid in rows:
            data=_model.loads(raw);before=_model.dumps(data)
            person=_kinds.is_person(kind,data.get("type",""))
            linked=any((data.get(key) or {}).get("target_id")==target_id for key in ("person_ref","account_ref"))
            for key in _model.REF_KEYS:
                if (data.get(key) or {}).get("target_id")==target_id and key!="host_ref":data.pop(key)
            if map_uid in owned:
                fields=dict(data.get("fields") or {})
                for spec in _kinds.fields_for(kind,data.get("type","")):
                    if spec["personal"]:fields.pop(spec["key"],None)
                if fields:data["fields"]=fields
                else:data.pop("fields",None)
                if person:
                    data.pop("name",None);data.pop("notes",None)
            if (linked or (person and map_uid in owned)) and data.get("photo"):
                photos+=con.execute("DELETE FROM PhysicalThumbs WHERE workspace_id=? AND ref=?",(_model.workspace(),data.pop("photo"))).rowcount
            if _model.dumps(data)!=before:
                con.execute("UPDATE PhysicalItems SET data_json=?,updated_at=? WHERE uid=?",(_model.dumps(data),stamp,uid))
                changed+=1
    if changed or photos:audit("physical_personal_erase",target=target_id,items=changed,photos=photos)
    return {"ok":True,"items":changed,"photos":photos}
