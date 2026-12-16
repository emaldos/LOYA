from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import store as _store
def enqueue(cur,devices,frame_type,ref,body,online,queue_enabled):
    queued=[];dropped=[]
    raw=_messages.encode(body) if isinstance(body,dict) else bytes(body)
    for device in devices:
        if not _store.active_peer(cur,device):
            dropped.append(device);continue
        if device not in online and not queue_enabled:
            dropped.append(device);continue
        if _store.outbox_count(cur,device)>=_messages.limit("OUTBOX_FRAMES_MAX"):
            dropped.append(device);continue
        _store.outbox_add(cur,device,frame_type,ref,raw,_messages.limit("OUTBOX_DAYS"))
        queued.append(device)
    return queued,dropped
def pending(cur,device_id,after_id=0):return _store.outbox_rows(cur,device_id,after_id)
def acknowledged(cur,device_id,refs):
    _store.outbox_done(cur,device_id,refs)
    changed=[]
    for ref in refs:
        if _messages.valid_uid(ref) and _messages.delivered(cur,ref,device_id):changed.append(ref)
    return changed
def expire(cur):
    failed=set()
    for row in _store.outbox_expired(cur):
        _store.outbox_delete(cur,row["id"])
        if row["frame_type"] in (_messages.FRAME["MSG"],_messages.FRAME["SHARE_OFFER"],_messages.FRAME["FILE_OFFER"]) and _messages.valid_uid(row["ref_uid"]):
            found=_store.message(cur,row["ref_uid"])
            if found and found["state"] in ("queued","sent"):
                _store.set_message_state(cur,row["ref_uid"],"failed")
                failed.add(row["ref_uid"])
    return sorted(failed)
def expire_states(cur):return [(uid,_messages.room_of(cur,uid)) for uid in expire(cur)]
def clear_device(cur,device_id):return _store.outbox_clear(cur,device_id)
