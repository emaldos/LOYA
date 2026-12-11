import hashlib,json,secrets
from Cores.Services.sync import crypto as _crypto
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import store as _store
KINDS=("project","adhoc","direct")
SIGNED_KINDS=("project","adhoc")
ROLES=("owner","member")
STATE_CONTEXT=b"LOYA-CHAT/1 room"
LEAVE_CONTEXT=b"LOYA-CHAT/1 leave"
DIRECT_CONTEXT=b"loya-chat/1 direct"
DEVICE_MAX=64
class Refused(ValueError):pass
def new_room_uid():return "rm_"+secrets.token_hex(16)
def direct_uid(device_a,device_b):
    first,second=sorted((str(device_a),str(device_b)))
    return "dm_"+hashlib.sha256(DIRECT_CONTEXT+b"\x00"+first.encode("utf-8")+b"\x00"+second.encode("utf-8")).hexdigest()[:32]
def clean_name(value):
    name=" ".join(str(value if value is not None else "").replace("\x00","").split())[:_messages.limit("ROOM_NAME_MAX")]
    if not name:raise ValueError("Give the room a name.")
    return name
def sign(identity,data):return identity.sign(bytes(data))
def own_public_key(identity):return getattr(identity,"public_key_b64","")
def public_key_of(cur,identity,device_id):
    if device_id==identity.device_id:return own_public_key(identity)
    found=_store.active_peer(cur,device_id)
    return found["public_key"] if found else ""
def signed_part(data):return {key:data[key] for key in ("room","kind","name","project_uid","owner","version","members")}
def state_body(identity,room,member_list):
    body={"room":room["uid"],"kind":room["kind"],"name":room["name"],"project_uid":room["project_uid"],"owner":room["owner_device"],"version":int(room["version"]),"members":[{"device":item["device_id"],"role":item["role"]} for item in member_list]}
    body["sig"]=_crypto.b64(sign(identity,STATE_CONTEXT+_crypto.canonical(signed_part(body))))
    return body
def check_state(data):
    room=_messages.text_field(data,"room",64)
    if not room.startswith("rm_"):raise _messages.Malformed("room")
    kind=_messages.text_field(data,"kind",16)
    if kind not in SIGNED_KINDS:raise _messages.Malformed("kind")
    name=clean_name(_messages.text_field(data,"name",400))
    project_uid=_messages.text_field(data,"project_uid",80,False)
    owner=_messages.text_field(data,"owner",DEVICE_MAX)
    version=_messages.int_field(data,"version",1)
    raw=data.get("members")
    if not isinstance(raw,list) or not raw or len(raw)>_messages.limit("MEMBERS_MAX"):raise _messages.Malformed("members")
    member_list=[];seen=set()
    for item in raw:
        if not isinstance(item,dict):raise _messages.Malformed("members")
        device=_messages.text_field(item,"device",DEVICE_MAX)
        role=_messages.text_field(item,"role",16)
        if role not in ROLES or device in seen:raise _messages.Malformed("members")
        seen.add(device);member_list.append({"device":device,"role":role})
    if not any(item["device"]==owner and item["role"]=="owner" for item in member_list):raise _messages.Malformed("owner")
    sig=_messages.text_field(data,"sig",200)
    return {"room":room,"kind":kind,"name":name,"project_uid":project_uid,"owner":owner,"version":version,"members":member_list,"sig":sig}
def apply_state(cur,identity,data,sender):
    state=check_state(data)
    key=public_key_of(cur,identity,state["owner"])
    if not key:raise Refused("owner not paired")
    try:_crypto.verify(key,STATE_CONTEXT+_crypto.canonical(signed_part(state)),_crypto.unb64(state["sig"]))
    except _crypto.SyncCryptoError:raise Refused("signature") from None
    existing=_store.room(cur,state["room"])
    new_devices={item["device"] for item in state["members"]}
    if existing:
        if existing["kind"]=="direct" or existing["owner_device"]!=state["owner"]:raise Refused("owner")
        if state["version"]<=int(existing["version"]):raise Refused("version")
        if not _store.member(cur,existing["uid"],sender) and sender!=state["owner"]:raise Refused("sender")
    else:
        if sender not in new_devices:raise Refused("sender")
        if identity.device_id not in new_devices:raise Refused("not a member")
        if _store.count_rooms(cur)>=_messages.limit("ROOMS_MAX"):raise Refused("rooms")
        _store.insert_room(cur,state["room"],state["kind"],state["name"],state["project_uid"],state["owner"],state["version"],state["sig"])
    if existing:_store.update_room(cur,state["room"],name=state["name"],version=state["version"],state_sig=state["sig"],project_uid=state["project_uid"])
    old_devices={item["device_id"] for item in _store.members(cur,state["room"])}
    for item in state["members"]:_store.put_member(cur,state["room"],item["device"],item["role"])
    for device in old_devices-new_devices:_store.remove_member(cur,state["room"],device)
    action="created" if not existing else "updated"
    if identity.device_id not in new_devices:
        _store.update_room(cur,state["room"],left_at=_store.now())
        action="removed"
    elif existing and existing["left_at"]:_store.update_room(cur,state["room"],left_at="")
    return state["room"],action
def leave_body(identity,room_uid):return {"room":room_uid,"sig":_crypto.b64(sign(identity,LEAVE_CONTEXT+_crypto.canonical({"room":room_uid,"device":identity.device_id})))}
def apply_leave(cur,identity,data,sender):
    room_uid=_messages.text_field(data,"room",64)
    sig=_messages.text_field(data,"sig",200)
    room=_store.room(cur,room_uid)
    if not room or room["kind"]=="direct" or not _store.member(cur,room_uid,sender):raise Refused("member")
    key=public_key_of(cur,identity,sender)
    try:_crypto.verify(key,LEAVE_CONTEXT+_crypto.canonical({"room":room_uid,"device":sender}),_crypto.unb64(sig))
    except _crypto.SyncCryptoError:raise Refused("signature") from None
    _store.remove_member(cur,room_uid,sender)
    return room
def bump(cur,room_uid):
    room=_store.room(cur,room_uid)
    _store.update_room(cur,room_uid,version=int(room["version"])+1)
    return _store.room(cur,room_uid)
def ensure_direct(cur,identity,peer):
    uid=direct_uid(identity.device_id,peer["device_id"])
    room=_store.room(cur,uid)
    if room is None:
        _store.insert_room(cur,uid,"direct",peer.get("label") or peer["device_id"],"",min(identity.device_id,peer["device_id"]))
        _store.put_member(cur,uid,identity.device_id,"member");_store.put_member(cur,uid,peer["device_id"],"member")
        room=_store.room(cur,uid)
    elif room["left_at"]:_store.update_room(cur,uid,left_at="")
    return _store.room(cur,uid)
def open_direct(cur,identity,device_id):
    room=_store.room(cur,direct_uid(identity.device_id,device_id))
    return room if room and not room["left_at"] else None
def member_lines(cur,identity,room,added,removed,labels):
    title="# "+room["name"]
    lines=[]
    if added:lines.append((room["uid"],"You added "+", ".join(labels.get(device,device) for device in added)+" to "+title))
    if removed:lines.append((room["uid"],"You removed "+", ".join(labels.get(device,device) for device in removed)+" from "+title))
    for device in added:
        direct=open_direct(cur,identity,device)
        if direct:lines.append((direct["uid"],"You added "+labels.get(device,device)+" to "+title))
    return [(room_uid,_messages.system_line(cur,identity.device_id,room_uid,text)) for room_uid,text in lines]
def direct_peer(room,own_device,cur):
    for item in _store.members(cur,room["uid"]):
        if item["device_id"]!=own_device:return item["device_id"]
    return ""
def accepts_from(cur,identity,room_uid,sender):
    room=_store.room(cur,room_uid)
    if room is None and room_uid.startswith("dm_"):
        peer=_store.active_peer(cur,sender)
        if peer and direct_uid(identity.device_id,sender)==room_uid:return ensure_direct(cur,identity,peer)
        return None
    if room is None or room["left_at"]:return None
    if room["kind"]=="direct":
        return room if direct_uid(identity.device_id,sender)==room_uid else None
    return room if _store.member(cur,room_uid,sender) and _store.member(cur,room_uid,identity.device_id) else None
def recipients(cur,identity,room_uid):return [item["device_id"] for item in _store.members(cur,room_uid) if item["device_id"]!=identity.device_id]
def own_secret_flag(cur,identity,room):
    if room["kind"]=="direct":
        peer=_store.peer(cur,direct_peer(room,identity.device_id,cur))
        return bool(peer and peer["allow_secrets"])
    return bool(room["allow_secrets"])
def everyone_allows_secrets(cur,identity,room):
    others=recipients(cur,identity,room["uid"])
    if not others:return False
    if room["kind"]=="direct":
        peer=_store.peer(cur,others[0])
        return bool(peer and peer["peer_allows_secrets"])
    flags={item["device_id"]:int(item["allows_secrets"]) for item in _store.members(cur,room["uid"])}
    return all(flags.get(device) for device in others)
def personal_rooms(cur):return [str(item) for item in _store.loads(_store.setting(cur,_store.PERSONAL_ROOMS_KEY),[]) if isinstance(item,str) and item]
def allows_personal(cur,room_uid):return bool(room_uid) and str(room_uid) in personal_rooms(cur)
def set_allows_personal(cur,room_uid,wanted):
    found=[item for item in personal_rooms(cur) if item!=str(room_uid)]
    if wanted:found.append(str(room_uid))
    _store.put_setting(cur,_store.PERSONAL_ROOMS_KEY,json.dumps(found))
def view(cur,identity,room,unread,presence,labels,activity):
    member_list=_store.members(cur,room["uid"])
    others=[item["device_id"] for item in member_list if item["device_id"]!=identity.device_id]
    peer_device=others[0] if room["kind"]=="direct" and others else ""
    return {"uid":room["uid"],"kind":room["kind"],"name":room["name"],"project_uid":room["project_uid"],"owner":room["owner_device"]==identity.device_id,"is_owner":room["owner_device"]==identity.device_id,"peer_device":peer_device,"peer_label":labels.get(peer_device,peer_device) if peer_device else "","last_activity_at":activity.get(room["uid"]) or room["updated_at"],"owner_label":"You" if room["owner_device"]==identity.device_id else labels.get(room["owner_device"],room["owner_device"]),"members":[{"device_id":item["device_id"],"label":"You" if item["device_id"]==identity.device_id else labels.get(item["device_id"],item["device_id"]),"role":item["role"],"presence":"online" if item["device_id"]==identity.device_id else presence.get(item["device_id"],"offline"),"allows_secrets":bool(item["allows_secrets"])} for item in member_list],"member_count":len(member_list),"online":sum(1 for device in others if presence.get(device,"offline")!="offline"),"allow_secrets":own_secret_flag(cur,identity,room),"everyone_allows_secrets":everyone_allows_secrets(cur,identity,room),"allow_personal":allows_personal(cur,room["uid"]),"muted":room["muted"],"left":bool(room["left_at"]),"unread":int(unread.get(room["uid"],0)),"last_activity":activity.get(room["uid"]) or room["updated_at"],"version":room["version"]}
