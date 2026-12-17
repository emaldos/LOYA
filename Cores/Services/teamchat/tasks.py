import re
from Cores.Services.teamchat import audit as _audit
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import outbox as _outbox
from Cores.Services.teamchat import rooms as _rooms
from Cores.Services.teamchat import store as _store
VERSION=1
FIELD="task"
ACTIONS=("assign","unassign","status")
KINDS=("finding","task","host")
KIND_LABELS={"finding":"Finding","task":"Checklist task","host":"Host"}
STATES=("open","done")
LIMITS={"project_uid":80,"project_name":200,"ref":200,"title":300,"detail":120,"note":2000}
DEVICE_RX=re.compile(r"^[A-Za-z0-9_:.-]{1,64}$")
DATE_RX=re.compile(r"^\d{4}-\d{2}-\d{2}$")
def _flat(value,cap):return " ".join(str(value if value is not None else "").replace("\x00","").split())[:cap]
def _lines(value,cap):return str(value if value is not None else "").replace("\x00","").replace("\r\n","\n").replace("\r","\n").strip()[:cap]
def body(action,row,state="open"):
    if action not in ACTIONS:raise ValueError("Unknown task action.")
    return {"v":VERSION,"action":action,"uid":row["uid"],"project_uid":_flat(row.get("project_uid"),LIMITS["project_uid"]),"project_name":_flat(row.get("project_name"),LIMITS["project_name"]),"kind":row["kind"],"ref":_flat(row.get("ref"),LIMITS["ref"]),"title":_flat(row.get("title"),LIMITS["title"]),"detail":_flat(row.get("detail"),LIMITS["detail"]),"note":_lines(row.get("note"),LIMITS["note"]),"due":_flat(row.get("due"),10),"assignee":row["assignee_device"],"state":state if state in STATES else "open"}
def check(data):
    if not isinstance(data,dict) or data.get("v")!=VERSION:raise _messages.Malformed("task")
    action=_messages.text_field(data,"action",16)
    kind=_messages.text_field(data,"kind",16)
    state=_messages.text_field(data,"state",16)
    assignee=_messages.text_field(data,"assignee",64)
    due=_messages.text_field(data,"due",10,False)
    if action not in ACTIONS or kind not in KINDS or state not in STATES or not DEVICE_RX.match(assignee) or (due and not DATE_RX.match(due)):raise _messages.Malformed("task")
    out={"action":action,"kind":kind,"state":state,"assignee":assignee,"due":due,"uid":_messages.uid_field(data,"uid")}
    for key,cap in LIMITS.items():
        value=_messages.text_field(data,key,cap,False)
        out[key]=_lines(value,cap) if key=="note" else _flat(value,cap)
    if not out["title"]:raise _messages.Malformed("task")
    return out
def line(task,assignee_label):
    what=f"{KIND_LABELS[task['kind']]} \"{task['title']}\""+(f" in {task['project_name']}" if task["project_name"] else "")
    if task["action"]=="unassign":return "Task withdrawn: "+what
    if task["action"]=="status":return ("Task done: " if task["state"]=="done" else "Task reopened: ")+what
    text=f"Task for {assignee_label}: {what}"
    if task["due"]:text+="\nDue "+task["due"]
    if task["note"]:text+="\n"+task["note"]
    return text
def masked(task,allow_personal):
    if allow_personal:return task
    from Cores.Services.teamchat import shares as _shares
    masker=_shares._personal_masker()
    return dict(task,**{key:masker.plain(task[key]) for key in ("project_name","title","detail","note")})
def ready(chat):
    try:return bool(_store.encryption_ready() and chat.status().get("enabled") and (chat.identity is not None or chat.load_identity() is not None))
    except Exception:return False
def _room_for(cur,identity,peer,project_uid):
    found=_store.room_by_project(cur,project_uid) if project_uid else None
    if found and not found["left_at"] and _store.member(cur,found["uid"],peer["device_id"]) and _store.member(cur,found["uid"],identity.device_id):return found
    return _rooms.ensure_direct(cur,identity,peer)
def send(chat,device_id,project_uid,build,record=None):
    identity=chat.require_identity()
    def write(cur):
        peer=_store.active_peer(cur,device_id)
        if peer is None:raise ValueError("Pick a paired device.")
        room=_room_for(cur,identity,peer,project_uid)
        label=peer["label"] or str(device_id)[:16]
        task=masked(build(label),_rooms.allows_personal(cur,room["uid"]))
        others=_rooms.recipients(cur,identity,room["uid"])
        uid,frame=_messages.send_text(cur,identity.device_id,room,line(task,label),"",others)
        frame[FIELD]=task
        queued,_dropped=_outbox.enqueue(cur,others,_messages.FRAME["MSG"],uid,frame,chat.online(),_store.setting(cur,"outbox") in (True,1,"1","true","yes","on"))
        if others and not queued:_store.set_message_state(cur,uid,"failed")
        reached=device_id in queued
        if record is not None:record(cur,room["uid"],reached,label)
        return uid,room["uid"],queued,reached,label
    uid,room_uid,queued,reached,label=chat.db(write)
    chat.kick(queued)
    chat.push("message",room=room_uid,uid=uid,own=True,message=chat.db(chat.message_row,uid))
    chat.push("task",own=True)
    return {"room":room_uid,"message":uid,"reached":reached,"label":label}
def incoming(chat,cur,identity,sender,room,data):
    raw=data.get(FIELD) if isinstance(data,dict) else None
    if raw is None:return None
    try:task=check(raw)
    except _messages.Malformed:return None
    from Cores.Services.projects import assignments as _assignments
    members={item["device_id"] for item in _store.members(cur,room["uid"])}|{identity.device_id,sender}
    labels=chat.labels(cur)
    try:result=_assignments.receive(cur,chat.own_devices(cur,identity),sender,labels,room["uid"],members,task)
    except Exception:return None
    if result is None:return None
    _audit.log("teamchat_task",True,action=task["action"],kind=task["kind"],project=task["project_uid"],state=task["state"],peer=labels.get(sender,""),device=_audit.short_hash(sender))
    return result
