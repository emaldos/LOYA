import json,re,secrets
from Cores.Services.teamchat import frames as _frames
from Cores.Services.teamchat import limits as _limits
from Cores.Services.teamchat import store as _store
FRAME={name:code for code,name in _frames.NAMES.items()}
FRAME_NAMES={code:name for name,code in FRAME.items()}
BINARY_FRAMES=(FRAME["SHARE_CHUNK"],FRAME["FILE_CHUNK"])
QUEUED_FRAMES=(FRAME["MSG"],FRAME["ROOM_STATE"],FRAME["ROOM_LEAVE"],FRAME["SHARE_OFFER"],FRAME["FILE_OFFER"])
DEFAULT_LIMITS={"MESSAGE_CHARS_MAX":16000,"JSON_BODY_MAX":64*1024,"MSG_BODY_MAX":48*1024,"ACK_UIDS_MAX":500,"CHUNK_BYTES":256*1024,"SHARE_BYTES_MAX":8*1024*1024,"FILE_DEFAULT_MB":50,"FILE_MAX_MB":200,"FILE_STORE_BYTES":1024*1024*1024,"TRANSFERS_PER_PEER":4,"TRANSFERS_TOTAL":16,"OUTBOX_FRAMES_MAX":5000,"OUTBOX_DAYS":7,"ROOMS_MAX":200,"MEMBERS_MAX":32,"PEERS_MAX":64,"SESSIONS_MAX":32,"LABEL_MAX":80,"ROOM_NAME_MAX":80,"SEARCH_RESULTS_MAX":200,"PAGE_MAX":100,"DROPPED_FRAMES_PER_MINUTE":20,"IDLE_PING_SECONDS":30,"IDLE_CLOSE_SECONDS":90,"HANDSHAKE_SECONDS":10,"UNAUTHENTICATED_MAX":8,"PAIR_WINDOW_SECONDS":120,"PAIR_ATTEMPTS":3,"BEACON_SECONDS":10,"BEACON_BYTES_MAX":256,"BEACONS_PER_SECOND":50,"RECONNECT_MIN_SECONDS":2,"RECONNECT_MAX_SECONDS":60,"AWAY_AFTER_SECONDS":600,"PRUNE_EVERY_SECONDS":3600,"LISTEN_BACKLOG":16}
UID_RX=re.compile(r"^[0-9a-f]{32}$")
REF_RX=re.compile(r"^[A-Za-z0-9_:.-]{1,120}$")
LIMIT_ALIASES={"MESSAGE_CHARS_MAX":"MESSAGE_CHARACTERS","CHUNK_BYTES":"CHUNK_MAX","SHARE_BYTES_MAX":"SHARE_MAX","FILE_STORE_BYTES":"FILE_STORE_TOTAL","OUTBOX_FRAMES_MAX":"OUTBOX_FRAMES","IDLE_PING_SECONDS":"PING_IDLE_SECONDS","PAIR_WINDOW_SECONDS":"PAIRING_WINDOW_SECONDS","PAIR_ATTEMPTS":"PAIRING_ATTEMPTS","BEACON_BYTES_MAX":"BEACON_MAX_BYTES","BEACONS_PER_SECOND":"BEACON_PER_SECOND","BEACON_SECONDS":"BEACON_INTERVAL_SECONDS","RECONNECT_MIN_SECONDS":"RECONNECT_INITIAL_SECONDS"}
class Malformed(ValueError):pass
def limit(name):
    value=getattr(_limits,LIMIT_ALIASES.get(name,name),None)
    if isinstance(value,int) and not isinstance(value,bool):return value
    return DEFAULT_LIMITS[name]
def new_uid():return secrets.token_hex(16)
def valid_uid(value):return isinstance(value,str) and bool(UID_RX.match(value))
def encode(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def decode(frame_type,body):
    if isinstance(body,dict):return body
    raw=bytes(body or b"")
    cap=limit("MSG_BODY_MAX") if frame_type==FRAME["MSG"] else limit("JSON_BODY_MAX")
    if len(raw)>cap:raise Malformed("frame body too large")
    try:value=json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError,ValueError,RecursionError):raise Malformed("frame body is not JSON") from None
    if not isinstance(value,dict):raise Malformed("frame body is not an object")
    return value
def chunk_body(uid,index,data):
    if not valid_uid(uid):raise ValueError("Invalid transfer.")
    return bytes.fromhex(uid)+int(index).to_bytes(4,"big")+bytes(data)
def parse_chunk(body):
    if isinstance(body,dict):
        data=body.get("data")
        if not valid_uid(body.get("uid")) or not isinstance(body.get("index"),int) or not isinstance(data,(bytes,bytearray)) or len(data)>limit("CHUNK_BYTES"):raise Malformed("chunk size")
        return body["uid"],body["index"],bytes(data)
    raw=bytes(body or b"")
    if len(raw)<20 or len(raw)>20+limit("CHUNK_BYTES"):raise Malformed("chunk size")
    return raw[:16].hex(),int.from_bytes(raw[16:20],"big"),raw[20:]
def text_field(data,key,cap,required=True):
    value=data.get(key)
    if value is None and not required:return ""
    if not isinstance(value,str):raise Malformed(key)
    if len(value)>cap:raise Malformed(key)
    return value.replace("\x00","")
def int_field(data,key,low=0,high=2**53):
    value=data.get(key)
    if isinstance(value,bool) or not isinstance(value,int) or value<low or value>high:raise Malformed(key)
    return value
def uid_field(data,key,required=True):
    value=data.get(key)
    if (value in (None,"")) and not required:return ""
    if not valid_uid(value):raise Malformed(key)
    return value
def clean_text(text):
    if not isinstance(text,str):raise ValueError("Type a message.")
    text=text.replace("\x00","").replace("\r\n","\n")
    if not text.strip():raise ValueError("Type a message.")
    if len(text)>limit("MESSAGE_CHARS_MAX"):raise ValueError(f"A message can hold at most {limit('MESSAGE_CHARS_MAX')} characters.")
    return text
def msg_body(uid,room_uid,body,reply_to,sent_at):return {"uid":uid,"room":room_uid,"body":body,"reply_to":reply_to or "","sent_at":sent_at}
def check_msg(data):
    return {"uid":uid_field(data,"uid"),"room":text_field(data,"room",64),"body":clean_text(text_field(data,"body",limit("MESSAGE_CHARS_MAX"))),"reply_to":uid_field(data,"reply_to",False),"sent_at":text_field(data,"sent_at",40)}
def check_ack(data):
    uids=data.get("uids")
    if not isinstance(uids,list) or len(uids)>limit("ACK_UIDS_MAX"):raise Malformed("uids")
    out=[]
    for item in uids:
        if not isinstance(item,str) or not REF_RX.match(item):raise Malformed("uids")
        out.append(item)
    return out
def check_read(data):return {"room":text_field(data,"room",64),"up_to":uid_field(data,"up_to")}
def view(row,own_device,labels):
    item=dict(row)
    item["own"]=row["sender_device"]==own_device if isinstance(own_device,str) else row["sender_device"] in own_device
    item["sender_label"]="You" if item["own"] else labels.get(row["sender_device"],row["sender_device"])
    return item
def send_text(cur,own_device,room,text,reply_to,recipients):
    uid=new_uid()
    sent_at=_store.now()
    body=clean_text(text)
    if reply_to and not (valid_uid(reply_to) and _store.message(cur,reply_to)):reply_to=""
    _store.insert_message(cur,uid,room["uid"],own_device,"text",body,"",reply_to,sent_at,"queued")
    for device in recipients:_store.put_receipt(cur,uid,device)
    return uid,msg_body(uid,room["uid"],body,reply_to,sent_at)
def system_line(cur,own_device,room_uid,text):
    uid=new_uid()
    _store.insert_message(cur,uid,room_uid,own_device,"system",str(text or "")[:limit("MESSAGE_CHARS_MAX")],"","",_store.now(),"local")
    return uid
def room_of(cur,message_uid):
    row=_store.message(cur,message_uid)
    return row["room_uid"] if row else ""
def delivered(cur,message_uid,device_id):
    if not _store.mark_delivered(cur,message_uid,device_id):return False
    pending=[item for item in _store.receipts(cur,message_uid) if not item["delivered_at"]]
    if not pending:_store.set_message_state(cur,message_uid,"delivered",("queued","sent","failed"))
    return True
