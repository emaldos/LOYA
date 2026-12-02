import threading,time
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import store as _store
STATES=("online","away","busy")
class Presence:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.Lock()
        self.peers={}
        self.own="online"
        self.manual=False
        self.last_activity=clock()
    def set_own(self,state,manual=True):
        if state not in STATES:raise ValueError("Pick online, away or busy.")
        with self.lock:
            changed=state!=self.own
            self.own=state;self.manual=manual and state!="online"
            if state=="online":self.last_activity=self.clock()
        return changed
    def activity(self):
        with self.lock:
            self.last_activity=self.clock()
            back=self.own=="away" and not self.manual
            if back:self.own="online"
        return back
    def idle_check(self):
        with self.lock:
            if self.own=="online" and self.clock()-self.last_activity>=_messages.limit("AWAY_AFTER_SECONDS"):
                self.own="away";self.manual=False
                return True
        return False
    def own_state(self):
        with self.lock:return self.own
    def peer_state(self,device_id,state):
        with self.lock:
            changed=self.peers.get(device_id)!=state
            if state=="offline":self.peers.pop(device_id,None)
            else:self.peers[device_id]=state
        return changed
    def snapshot(self):
        with self.lock:return dict(self.peers)
    def clear(self):
        with self.lock:self.peers.clear()
def body(cur,identity,device_id,state):
    peer=_store.peer(cur,device_id)
    rooms=[]
    for room_uid in _store.rooms_of(cur,device_id):
        room=_store.room(cur,room_uid)
        if room and room["kind"]!="direct" and room["allow_secrets"] and _store.member(cur,room_uid,identity.device_id):rooms.append(room_uid)
    return {"state":state,"rooms_secrets":sorted(rooms),"dm_secrets":bool(peer and peer["allow_secrets"])}
def apply(cur,device_id,data):
    state=_messages.text_field(data,"state",16)
    if state not in STATES:raise _messages.Malformed("state")
    raw=data.get("rooms_secrets")
    if not isinstance(raw,list) or len(raw)>_messages.limit("ROOMS_MAX"):raise _messages.Malformed("rooms_secrets")
    rooms=[item for item in raw if isinstance(item,str) and len(item)<=64]
    dm=data.get("dm_secrets")
    if not isinstance(dm,bool):raise _messages.Malformed("dm_secrets")
    _store.set_member_secrets(cur,device_id,rooms)
    _store.update_peer(cur,device_id,peer_allows_secrets=1 if dm else 0,last_seen_at=_store.now())
    return state
