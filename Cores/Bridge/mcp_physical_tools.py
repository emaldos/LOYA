from Cores.Bridge import mcp_approval as _approval
from Cores.Services import ai_service as _ai
ENTITY="Physical maps"
READ_KEY="physical_read"
ADD_KEY="physical_add"
EDIT_KEY="physical_edit"
READ_TOOLS=("physical_maps_list","physical_map_get")
ADD_TOOLS=("physical_map_create","physical_items_add")
EDIT_TOOLS=("physical_item_update",)
_PERMISSIONS=((READ_KEY,ENTITY,"Read",READ_TOOLS),(ADD_KEY,ENTITY,"Add",ADD_TOOLS),(EDIT_KEY,ENTITY,"Edit",EDIT_TOOLS))
ITEMS_ADD_MAX=200
PAGE_MAX=300
FLOORS_CREATE_MAX=20
SHOWN_MAX=40
PATCH_KEYS=("x","y","w","h","u","v","rotation","z","data")
PRIVACY_NOTE="A physical map holds personal and physical security data of an authorized engagement. Personal values follow the operator's OSINT setting: never treat a masked or pseudonymized value as real and never ask the operator for the real one. Items you add are marked as AI suggested until the operator accepts them."
def register_permissions():
    for key,entity,action,tools in _PERMISSIONS:
        known=_ai.PERMISSION_TOOL_MAP.get(key)
        if known is None:
            if key==READ_KEY:_ai.register_permission(key,entity,action,list(tools),sensitive=True)
            else:_ai.register_permission(key,entity,action,list(tools),default="ask")
            continue
        for name in tools:
            if name not in known:known.append(name)
def all_tool_names():return [name for _key,_entity,_action,tools in _PERMISSIONS for name in tools]
register_permissions()
def _context():
    from Cores.Services import osint_ai as _osint_ai
    from Cores.Services.physical import cards as _cards
    masker=_osint_ai.side_masker()
    return _cards.Context(masker,False),masker
def _audit_read(uid,masker,count):
    from Cores.Services import osint_ai as _osint_ai
    from Cores.Services.physical import store as _store
    _store.audit("physical_ai_read",map=uid,mode=masker.mode,provider=_osint_ai.current_provider().get("provider") or "other",items=count)
def _shown(lines):
    lines=[" ".join(str(line).split())[:200] for line in lines if str(line).strip()]
    out=lines[:SHOWN_MAX]
    if len(lines)>len(out):out.append("... and "+str(len(lines)-len(out))+" more not shown")
    return "\n".join(out) or "(nothing)"
def _item_line(item):
    from Cores.Services.physical import kinds as _kinds
    data=item.get("data") if isinstance(item.get("data"),dict) else {}
    return _kinds.label(str(item.get("kind") or ""),str(data.get("type") or ""))+" "+str(data.get("name") or "")+" at "+str(item.get("x"))+", "+str(item.get("y"))
def maps_result(target_id="",project_uid=""):
    from Cores.Services.physical import store as _store
    _context_found,masker=_context()
    return {"maps":_store.maps(target_id,project_uid)["maps"],"personal":masker.notice(),"note":PRIVACY_NOTE}
def map_result(map_uid,floor_uid="",offset=0,limit=PAGE_MAX):
    from Cores.Services.physical import cards as _cards
    from Cores.Services.physical import store as _store
    context,masker=_context()
    found,floors=_store.whole(map_uid)
    for floor in floors:_cards.learn(floor["items"],context)
    try:offset=max(0,int(offset))
    except (TypeError,ValueError):offset=0
    try:limit=max(1,min(PAGE_MAX,int(limit)))
    except (TypeError,ValueError):limit=PAGE_MAX
    chosen=next((floor for floor in floors if floor["uid"]==str(floor_uid or "")),None)
    if floor_uid and chosen is None:raise ValueError("That floor is not on this map.")
    if chosen is None and floors:chosen=floors[0]
    items=[]
    for item in (chosen["items"][offset:offset+limit] if chosen else []):
        card=_cards.build(item,context)
        shown=_cards.masked_item(item,context)
        data={key:value for key,value in shown["data"].items() if key!="photo"}
        items.append({"uid":item["uid"],"kind":item["kind"],"x":item["x"],"y":item["y"],"w":item["w"],"h":item["h"],"u":item["u"],"v":item["v"],"rotation":item["rotation"],"z":item["z"],"data":data,"source":item["source"],"title":card["title"],"known":{field["label"]:field["value"] for field in card["fields"]},"missing":card["missing"],"has_photo":bool(item["data"].get("photo"))})
    _audit_read(found["uid"],masker,len(items))
    return {"map":{"uid":found["uid"],"name":found["name"],"notes":context.scrub(found["notes"]),"target_id":found["target_id"],"project_uid":found["project_uid"],"updated_at":found["updated_at"]},"floors":[{"uid":floor["uid"],"name":floor["name"],"position":int(floor["position"]),"width_m":floor["width_m"],"depth_m":floor["depth_m"],"height_m":floor["height_m"],"outline":floor["outline"],"items":len(floor["items"])} for floor in floors],"floor_uid":chosen["uid"] if chosen else "","items":items,"offset":offset,"total":len(chosen["items"]) if chosen else 0,"personal":masker.notice(),"note":PRIVACY_NOTE}
def create_result(name,target_id="",project_uid="",notes="",floors=None):
    from Cores.Services.physical import store as _store
    floors=floors if isinstance(floors,list) else []
    if len(floors)>FLOORS_CREATE_MAX:raise ValueError("Create at most "+str(FLOORS_CREATE_MAX)+" floors in one call.")
    made=_store.map_save({"name":name,"target_id":target_id,"project_uid":project_uid,"notes":notes,"floor":floors[0] if floors else None},"ai")
    try:
        for floor in floors[1:]:_store.floor_save(dict(floor if isinstance(floor,dict) else {},map_uid=made["map"]["uid"],uid=None))
    except ValueError:
        _store.map_delete(made["map"]["uid"])
        raise
    return _store.get_map(made["map"]["uid"])
def add_result(floor_uid,items):
    from Cores.Services.physical import store as _store
    out=_store.items_batch(floor_uid,[{"op":"add","item":dict(item,uid=None,source="ai") if isinstance(item,dict) else item} for item in items],"ai")
    return {"ok":True,"added":[{"uid":item["uid"],"kind":item["kind"],"source":item["source"]} for item in out["items"]],"count":out["count"],"note":"The items are drawn as AI suggested until the operator accepts them."}
def merged_patch(before,patch):
    if not isinstance(patch,dict) or not patch:raise ValueError("Send the keys to change.")
    unknown=[key for key in patch if key not in PATCH_KEYS]
    if unknown:raise ValueError("Unknown key "+str(unknown[0])[:40]+". Use: "+", ".join(PATCH_KEYS)+".")
    item={"uid":before["uid"]}
    for key in PATCH_KEYS[:-1]:
        if key in patch:item[key]=patch[key]
    if "data" in patch:
        if not isinstance(patch["data"],dict):raise ValueError("data is an object.")
        if "photo" in patch["data"]:raise ValueError("A photo is attached by the operator in the app.")
        data=dict(before["data"])
        for key,value in patch["data"].items():
            if key=="fields" and isinstance(value,dict):
                fields=dict(data.get("fields") or {})
                for name,text in value.items():
                    if text in (None,""):fields.pop(name,None)
                    else:fields[name]=text
                data["fields"]=fields
            elif value is None:data.pop(key,None)
            else:data[key]=value
        item["data"]=data
    return item
def update_result(item_uid,patch):
    from Cores.Services.physical import store as _store
    before,floor,_owner=_store.item(item_uid)
    out=_store.items_batch(floor["uid"],[{"op":"update","item":merged_patch(before,patch)}],"ai")
    saved=out["items"][0]
    return {"ok":True,"item":{"uid":saved["uid"],"kind":saved["kind"],"source":saved["source"],"updated_at":saved["updated_at"]}}
def register(server,check):
    @server.tool(description="List the physical maps (floor plans of a building with people pins, devices, cameras, entries) of the active workspace: uid, name, target_id, project_uid, number of floors and items, updated_at. target_id or project_uid narrow the list. Read only.")
    def physical_maps_list(target_id: str="",project_uid: str="") -> dict:
        _approval.locked()
        check("physical_maps_list",{"target_id":target_id,"project_uid":project_uid})
        return maps_result(target_id,project_uid)
    @server.tool(description="Read one physical map: its floors (uid, name, width_m, depth_m, height_m, outline, item count; outline is the free shape of the floor as a list of [x, y] corners, empty for a plain rectangle) and the items of one floor (floor_uid, default the first floor). Positions are in meters from the top left of the floor, x to the right and y down; angles in degrees, clockwise, 0 points to +x. Each item has kind (room, wall, door, window, zone, label, measure, note, pin, device, camera, furniture, entry), geometry (box: x,y,w,h; line: x,y to u,v; point: x,y), data (type, name, notes, color, fields, links, and for a door swing), known (the merged values from the map, OSINT and the target profile) and missing (the fields nobody filled yet). Personal values are masked under the operator's OSINT setting and photos are never sent. offset and limit page the items (limit at most 300). Read only.")
    def physical_map_get(map_uid: str,floor_uid: str="",offset: int=0,limit: int=300) -> dict:
        _approval.locked()
        check("physical_map_get",{"map_uid":map_uid,"floor_uid":floor_uid,"offset":offset,"limit":limit})
        return map_result(map_uid,floor_uid,offset,limit)
    @server.tool(description="Create a physical map. name is required; target_id ties it to a target profile and project_uid to a project of the active workspace. floors is a list of {name, width_m, depth_m, height_m, outline} (3 to 200 m wide and deep, height 2 to 20 m, default 3; at most 20 floors per call). outline is optional, for a floor that is not a rectangle: a list of 3 to 64 [x, y] corners in meters inside the width and depth, in order around the floor, that must not cross itself. Returns the map and its floors with their uids for physical_items_add.")
    def physical_map_create(name: str,target_id: str="",project_uid: str="",notes: str="",floors: list=None) -> dict:
        _approval.locked()
        arguments={"name":str(name)[:120],"target_id":target_id,"project_uid":project_uid,"floors":len(floors) if isinstance(floors,list) else 0}
        check("physical_map_create",arguments,shown=[("New physical map",_shown([str(name)]+[str((floor or {}).get("name") if isinstance(floor,dict) else floor) for floor in (floors if isinstance(floors,list) else [])]))])
        return create_result(name,target_id,project_uid,notes,floors)
    @server.tool(description="Add up to 200 items to one floor of a physical map in one transaction (all or nothing). Each item: kind plus geometry in meters inside the floor. Box kinds (room, zone, device, furniture, entry) take x, y (top left), w, h and rotation. Line kinds (wall, door, window, measure) take x, y and u, v (the two ends) and w as thickness. Point kinds (pin, camera, label, note) take x, y; a camera also takes rotation (view direction) and data.fov and data.range; a door takes data.swing (start_right, start_left, end_right, end_left, sliding or none: the hinge end of the line and the side it opens to, seen from the first end to the second). data holds type (device: computer, laptop, server, rack, router, switch, firewall, access_point, printer, phone, iot, badge_reader, door_controller, nvr; furniture: desk, meeting_table, sofa, chair, cabinet, plant, kitchen; entry: door, double_door, secure_door, emergency_exit, turnstile, gate, stairs, elevator; pin: person or point; zone: public, staff, restricted, secure; camera: fixed, dome, ptz, doorbell), name, notes, color, fields (device: hostname, ip, mac, os, owner, model, last_seen, open_ports, serial, vlan; person pin: name, role, email, phone, desk, department, badge, schedule; camera: model, recording, network, vendor, mount_height, blind_spots) and the links person_ref, host_ref or account_ref as {target_id, ref} with an OSINT entity ref from osint_entities (prefer a person_ref over typing a name). Personal data needs a valid OSINT authorization for the target of the map. Every item is saved as AI suggested (source ai) until the operator accepts it.")
    def physical_items_add(floor_uid: str,items: list) -> dict:
        _approval.locked()
        check("physical_items_add",{"floor_uid":floor_uid,"count":len(items) if isinstance(items,list) else 0},shown=[("Adds "+str(len(items) if isinstance(items,list) else 0)+" items to the floor",_shown([_item_line(item) if isinstance(item,dict) else str(item) for item in (items if isinstance(items,list) else [])]))])
        if not isinstance(items,list) or not items:raise ValueError("Send a list of items.")
        if len(items)>ITEMS_ADD_MAX:raise ValueError("Add at most "+str(ITEMS_ADD_MAX)+" items in one call.")
        return add_result(floor_uid,items)
    @server.tool(description="Change one item of a physical map by its uid. patch is a merge patch with any of x, y, w, h, u, v, rotation, z and data; inside data only the keys you send change, data.fields is merged field by field (an empty value removes a field) and a null removes a key. The kind cannot change and a photo cannot be set. Returns the item uid and its new updated_at.")
    def physical_item_update(item_uid: str,patch: dict) -> dict:
        _approval.locked()
        keys=sorted(str(key) for key in patch)[:20] if isinstance(patch,dict) else []
        check("physical_item_update",{"item_uid":item_uid,"keys":keys},shown=[("Changes one map item",_shown(["Item "+str(item_uid),"Keys: "+", ".join(keys)]))])
        return update_result(item_uid,patch)
