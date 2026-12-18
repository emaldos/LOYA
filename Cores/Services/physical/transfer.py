import base64,json,math,os,re
from Cores.Services.physical import cards as _cards
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import photos as _photos
from Cores.Services.physical import store as _store
FORMAT="loya-physical-map"
VERSION=1
FILE_MAX_BYTES=64*1024*1024
IMAGE_MAX_BYTES=10*1024*1024
PHOTOS_MAX=2000
DATA_URI_RX=re.compile(r"^data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$")
TOP_KEYS=("format","version","exported_at","masked","photos","map","floors")
MAP_KEYS=("name","notes")
FLOOR_KEYS=("uid","name","position","width_m","depth_m","height_m","outline","background","items")
ITEM_KEYS=("uid","kind","x","y","w","h","u","v","rotation","z","data","source","photo_data")
INVALID="That file is not a LOYA NG physical map."
def _masker(unmask):
    if unmask:return None
    from Cores.Services import osint_ai as _osint_ai
    return _osint_ai.Masker("never")
def _scope_names(found):
    target="";project=""
    if found["target_id"]:
        try:target=_model.text((_store._targets().get_target(found["target_id"]) or {}).get("name"),120)
        except Exception:target=""
    if found["project_uid"]:
        try:
            from Cores.Services.projects import store as _projects
            project=_model.text((_projects.by_uid(found["project_uid"]) or {}).get("name"),120)
        except Exception:project=""
    return target,project
def snapshot(uid,unmask=False,include_photos=False,with_cards=True):
    found,floors=_store.whole(uid)
    context=_cards.Context(_masker(bool(unmask)),bool(include_photos))
    for floor in floors:_cards.learn(floor["items"],context)
    target,project=_scope_names(found)
    out={"map":{"uid":found["uid"],"name":found["name"],"notes":context.scrub(found["notes"]),"target":target,"project":project,"created_at":found["created_at"],"updated_at":found["updated_at"]},"floors":[],"masked":context.masked,"photos":0,"personal":0,"items":0,"exported_at":_model.now()}
    for floor in floors:
        entry={"uid":floor["uid"],"name":floor["name"],"position":int(floor["position"]),"width_m":float(floor["width_m"]),"depth_m":float(floor["depth_m"]),"height_m":float(floor["height_m"]),"outline":[list(point) for point in _model.outline_of(floor)],"background":_photos.background_uri(floor["background_evidence"]) if include_photos else "","items":[]}
        for item in floor["items"]:
            shown=_cards.masked_item(item,context)
            if _cards.is_personal(item):out["personal"]+=1
            card=_cards.build(item,context) if with_cards else None
            photo=""
            if include_photos and not (context.masked and _cards.is_personal(item)):photo=card["photo"] if card else _cards._own_photo(context,item)
            if photo:out["photos"]+=1
            entry["items"].append({"item":shown,"card":card,"photo":photo})
            out["items"]+=1
        out["floors"].append(entry)
    return out
def document(uid,unmask=False,include_photos=False):
    shot=snapshot(uid,unmask,include_photos,False)
    floors=[]
    for floor in shot["floors"]:
        items=[]
        for entry in floor["items"]:
            item=entry["item"]
            data={key:value for key,value in item["data"].items() if key!="photo"}
            out={"uid":item["uid"],"kind":item["kind"],"data":data,"source":item["source"]}
            for key in _model.NUMBER_KEYS:out[key]=item[key]
            if entry["photo"] and DATA_URI_RX.match(entry["photo"]):out["photo_data"]=entry["photo"]
            items.append(out)
        entry={"uid":floor["uid"],"name":floor["name"],"position":floor["position"],"width_m":floor["width_m"],"depth_m":floor["depth_m"],"height_m":floor["height_m"],"items":items}
        if floor["outline"]:entry["outline"]=floor["outline"]
        if floor["background"] and DATA_URI_RX.match(floor["background"]):entry["background"]=floor["background"]
        floors.append(entry)
    return {"format":FORMAT,"version":VERSION,"exported_at":shot["exported_at"],"masked":shot["masked"],"photos":shot["photos"],"map":{"name":shot["map"]["name"],"notes":shot["map"]["notes"]},"floors":floors},shot
def export_json(uid,path,unmask=False,include_photos=False):
    _model.require_unlocked()
    found,shot=document(uid,unmask,include_photos)
    _write(path,json.dumps(found,ensure_ascii=False,indent=1).encode("utf-8"))
    _store.audit("physical_export",map=shot["map"]["uid"],format="json",personal="full" if not shot["masked"] else "masked",photos=shot["photos"],items=shot["items"])
    return {"ok":True,"path":path,"masked":shot["masked"],"photos":shot["photos"]}
def _write(path,data):
    path=os.path.abspath(path)
    part=path+".part"
    try:
        with open(part,"wb") as handle:handle.write(data)
        os.replace(part,path)
    finally:
        if os.path.exists(part):
            try:os.remove(part)
            except OSError:pass
def _fail(message=INVALID):raise ValueError(message)
def _keys(value,allowed,what):
    if not isinstance(value,dict):_fail("The "+what+" in that file is not valid.")
    unknown=[key for key in value if key not in allowed]
    if unknown:_fail("The "+what+" in that file has an unknown key "+_model.text(unknown[0],40)+".")
def _real(value,what):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):_fail("A number of the "+what+" in that file is not valid.")
def _image(value,what):
    if not isinstance(value,str) or len(value)>IMAGE_MAX_BYTES*4//3+200 or not DATA_URI_RX.match(value):_fail("A "+what+" in that file is not an embedded JPEG, PNG or WebP image.")
    try:raw=base64.b64decode(value.split(",",1)[1],validate=True)
    except Exception:_fail("A "+what+" in that file is not an embedded JPEG, PNG or WebP image.")
    if not raw or len(raw)>IMAGE_MAX_BYTES:_fail("A "+what+" in that file is larger than 10 MB.")
    return raw
def validate(found):
    _keys(found,TOP_KEYS,"map file")
    if found.get("format")!=FORMAT:_fail()
    if isinstance(found.get("version"),bool) or found.get("version")!=VERSION:_fail("That map file was made by a newer LOYA NG.")
    _keys(found.get("map"),MAP_KEYS,"map")
    name=found["map"].get("name")
    if not isinstance(name,str) or not name.strip() or len(name)>_model.NAME_MAX:_fail("The map name in that file is not valid.")
    notes=found["map"].get("notes","")
    if not isinstance(notes,str) or len(notes)>_model.MAP_NOTES_MAX:_fail("The map notes in that file are not valid.")
    floors=found.get("floors")
    if not isinstance(floors,list) or not floors:_fail("That map file has no floors.")
    if len(floors)>_model.FLOORS_MAX:_fail("That map file has more than "+str(_model.FLOORS_MAX)+" floors.")
    photos=0;plan=[]
    for floor in floors:
        _keys(floor,FLOOR_KEYS,"floor")
        if not isinstance(floor.get("name"),str):_fail("A floor name in that file is not valid.")
        for key in ("width_m","depth_m"):_real(floor.get(key),"floor")
        if floor.get("height_m") is not None:_real(floor.get("height_m"),"floor")
        if floor.get("outline") is not None and not isinstance(floor.get("outline"),list):_fail("A floor outline in that file is not valid.")
        clean=_model.clean_floor({key:floor.get(key) for key in ("name","width_m","depth_m","height_m","outline")})
        items=floor.get("items")
        if not isinstance(items,list):_fail("A floor in that file has no item list.")
        if len(items)>_model.ITEMS_MAX:_fail("A floor in that file has more than "+str(_model.ITEMS_MAX)+" items.")
        background=_image(floor["background"],"floor plan") if floor.get("background") not in (None,"") else None
        entries=[]
        for item in items:
            _keys(item,ITEM_KEYS,"item")
            for key in _model.NUMBER_KEYS:
                if item.get(key) is not None:_real(item.get(key),"item")
            if item.get("data") is not None and not isinstance(item.get("data"),dict):_fail("The data of an item in that file is not valid.")
            if item.get("source") not in (None,)+_model.SOURCES:_fail("The source of an item in that file is not valid.")
            raw={key:item[key] for key in ("kind",)+_model.NUMBER_KEYS if item.get(key) is not None}
            raw["data"]={key:value for key,value in (item.get("data") or {}).items() if key!="photo"}
            cleaned=_model.clean_item(raw,clean)
            photo=None
            if item.get("photo_data") not in (None,""):
                photos+=1
                if photos>PHOTOS_MAX:_fail("That map file has more than "+str(PHOTOS_MAX)+" photos.")
                photo=_image(item["photo_data"],"photo")
            entries.append((cleaned,photo))
        plan.append((clean,background,entries))
    return {"name":_model.clean_name(name),"notes":_model.multiline(notes,_model.MAP_NOTES_MAX),"floors":plan}
def parse(raw):
    if not isinstance(raw,(bytes,bytearray)) or not raw:_fail("That file is empty.")
    if len(raw)>FILE_MAX_BYTES:_fail("That map file is larger than "+str(FILE_MAX_BYTES//(1024*1024))+" MB.")
    try:found=json.loads(bytes(raw).decode("utf-8-sig"))
    except (UnicodeDecodeError,ValueError,RecursionError):_fail()
    return validate(found)
def _resolve(gate,data):
    dropped=0
    for key in _model.REF_KEYS:
        ref=data.get(key)
        if not ref:continue
        try:entity=gate.projection(ref["target_id"]).entities.get(ref["ref"])
        except Exception:entity=None
        if entity is None or entity.get("type") not in _model.REF_TYPES[key]:
            data.pop(key);dropped+=1
    if data.get("finding_refs"):
        dropped+=len(data.pop("finding_refs"))
    if data.get("evidence_refs"):
        from Cores.Services import evidence_service as _evidence
        kept=[]
        for uid in data["evidence_refs"]:
            try:
                _evidence.get(uid);kept.append(uid)
            except Exception:dropped+=1
        if kept:data["evidence_refs"]=kept
        else:data.pop("evidence_refs")
    return dropped
def import_json(raw,target_id="",project_uid=""):
    _model.require_unlocked()
    plan=parse(raw)
    prepared=[]
    for _clean,background,entries in plan["floors"]:
        ready_background=_photos._prepare(background) if background else None
        prepared.append((ready_background,[_photos._prepare(photo) if photo else None for _item,photo in entries]))
    target_id,project_uid=_store._clean_scope(target_id,project_uid)
    stamp=_model.now();dropped=0;count=0;photo_jobs=[];background_jobs=[]
    with _model.connection() as con:
        if con.execute("SELECT COUNT(*) FROM PhysicalMaps WHERE workspace_id=?",(_model.workspace(),)).fetchone()[0]>=_model.MAPS_MAX:raise ValueError("This workspace holds at most "+str(_model.MAPS_MAX)+" maps.")
        uid=_model.new_uid("pm")
        con.execute("INSERT INTO PhysicalMaps(uid,workspace_id,target_id,project_uid,name,notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(uid,_model.workspace(),target_id,project_uid,plan["name"],plan["notes"],stamp,stamp))
        owner=_store.map_row(con,uid)
        gate=_store.Gate(owner)
        for position,((clean,_background,entries),(ready_background,ready_photos)) in enumerate(zip(plan["floors"],prepared)):
            floor_uid=_store._insert_floor(con,uid,clean,position)
            floor=dict(clean,uid=floor_uid)
            if ready_background:background_jobs.append((floor_uid,clean["name"],ready_background))
            for (item,_photo),ready in zip(entries,ready_photos):
                dropped+=_resolve(gate,item["data"])
                item_uid=_store._add(con,floor,gate,dict(item),stamp,"import")
                count+=1
                if ready:photo_jobs.append((item_uid,ready))
    try:
        for floor_uid,name,ready in background_jobs:
            evidence_uid=_photos._save_evidence(ready,"floor plan","Physical map floor plan: "+_model.text(plan["name"],80)+" / "+_model.text(name,60),project_uid)
            with _model.connection() as con:con.execute("UPDATE PhysicalFloors SET background_evidence=? WHERE uid=?",(evidence_uid,floor_uid))
        for item_uid,ready in photo_jobs:
            evidence_uid=_photos._save_evidence(ready,"photo","Physical map photo: "+_model.text(plan["name"],80),project_uid)
            with _model.connection() as con:
                current,_floor,owner=_store.item_row(con,item_uid)
                _photos._write(con,current,owner,ready,evidence_uid)
    except Exception:
        try:_store.map_delete(uid)
        except Exception:pass
        raise
    _store.audit("physical_import",map=uid,target=target_id,floors=len(plan["floors"]),items=count,photos=len(photo_jobs),dropped_refs=dropped)
    found=_store.get_map(uid)
    return {"ok":True,"map":found["map"],"floors":found["floors"],"items":count,"dropped_refs":dropped}
