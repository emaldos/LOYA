import asyncio,concurrent.futures,json,queue,threading
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from Cores import common_db as _common_db
from Cores.Services.teamchat import audit as _audit
TABLES=(
    "CREATE TABLE IF NOT EXISTS TeamChatSettings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS TeamChatPeers(device_id TEXT PRIMARY KEY,label TEXT NOT NULL DEFAULT '',public_key TEXT NOT NULL,spki_sha256 TEXT NOT NULL UNIQUE,cert_pem TEXT NOT NULL,beacon_key TEXT NOT NULL DEFAULT '',address TEXT NOT NULL DEFAULT '',port INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL DEFAULT 'active',allow_secrets INTEGER NOT NULL DEFAULT 0,peer_allows_secrets INTEGER NOT NULL DEFAULT 0,paired_at TEXT NOT NULL,paired_method TEXT NOT NULL DEFAULT 'sas',revoked_at TEXT NOT NULL DEFAULT '',last_seen_at TEXT NOT NULL DEFAULT '')",
    "CREATE TABLE IF NOT EXISTS TeamChatRooms(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,name TEXT NOT NULL,project_uid TEXT NOT NULL DEFAULT '',owner_device TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,state_sig TEXT NOT NULL DEFAULT '',allow_secrets INTEGER NOT NULL DEFAULT 0,muted INTEGER NOT NULL DEFAULT 0,left_at TEXT NOT NULL DEFAULT '',last_read_id INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_teamchat_rooms_project ON TeamChatRooms(project_uid)",
    "CREATE TABLE IF NOT EXISTS TeamChatMembers(room_uid TEXT NOT NULL,device_id TEXT NOT NULL,role TEXT NOT NULL DEFAULT 'member',allows_secrets INTEGER NOT NULL DEFAULT 0,joined_at TEXT NOT NULL,removed_at TEXT NOT NULL DEFAULT '',PRIMARY KEY(room_uid,device_id))",
    "CREATE TABLE IF NOT EXISTS TeamChatMessages(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,room_uid TEXT NOT NULL,sender_device TEXT NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL DEFAULT '',ref_uid TEXT NOT NULL DEFAULT '',reply_to TEXT NOT NULL DEFAULT '',sent_at TEXT NOT NULL,received_at TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'received')",
    "CREATE INDEX IF NOT EXISTS idx_teamchat_messages_room ON TeamChatMessages(room_uid,id)",
    "CREATE TABLE IF NOT EXISTS TeamChatReceipts(message_uid TEXT NOT NULL,device_id TEXT NOT NULL,delivered_at TEXT NOT NULL DEFAULT '',read_at TEXT NOT NULL DEFAULT '',PRIMARY KEY(message_uid,device_id))",
    "CREATE TABLE IF NOT EXISTS TeamChatShares(uid TEXT PRIMARY KEY,message_uid TEXT NOT NULL,direction TEXT NOT NULL,kind TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',counts TEXT NOT NULL DEFAULT '{}',secret INTEGER NOT NULL DEFAULT 0,size INTEGER NOT NULL DEFAULT 0,sha256 TEXT NOT NULL DEFAULT '',payload BLOB,state TEXT NOT NULL DEFAULT 'offered',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS TeamChatFiles(uid TEXT PRIMARY KEY,message_uid TEXT NOT NULL,direction TEXT NOT NULL,name TEXT NOT NULL,size INTEGER NOT NULL,sha256 TEXT NOT NULL,mime TEXT NOT NULL DEFAULT '',chunk_size INTEGER NOT NULL,chunks_total INTEGER NOT NULL,chunks_done INTEGER NOT NULL DEFAULT 0,state TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS TeamChatFileChunks(file_uid TEXT NOT NULL,idx INTEGER NOT NULL,data BLOB NOT NULL,PRIMARY KEY(file_uid,idx))",
    "CREATE TABLE IF NOT EXISTS TeamChatOutbox(id INTEGER PRIMARY KEY AUTOINCREMENT,device_id TEXT NOT NULL,frame_type INTEGER NOT NULL,ref_uid TEXT NOT NULL DEFAULT '',body BLOB NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,expires_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_teamchat_outbox_device ON TeamChatOutbox(device_id,id)",
)
TABLE_NAMES=("TeamChatSettings","TeamChatPeers","TeamChatRooms","TeamChatMembers","TeamChatMessages","TeamChatReceipts","TeamChatShares","TeamChatFiles","TeamChatFileChunks","TeamChatOutbox")
SECRET_DEVICE_KEY="teamchat:device_key"
SECRET_BEACON_KEY="teamchat:beacon_key"
SECRET_NAMES=(SECRET_DEVICE_KEY,SECRET_BEACON_KEY)
SETTINGS_DEFAULTS={"enabled":"0","bind_address":"","bind_interface":"","port":"47820","pair_port":"47821","same_subnet":"1","discovery":"off","notify_text":"0","read_receipts":"0","outbox":"1","resume":"1","retention_hours":"2160","retention_unit":"days","view_mode":"sidebar","file_max_mb":"50","label":"","presence":"online"}
PRIVATE_SETTINGS=("cert_pem","install_marker","past_device_ids","personal_rooms")
PERSONAL_ROOMS_KEY="personal_rooms"
PAST_DEVICES_KEY="past_device_ids"
PAST_DEVICES_MAX=50
LEGACY_RETENTION_KEY="retention_days"
RETENTION_UNITS=("hours","days")
RETENTION_HOURS_MAX=3650*24
VIEW_MODES=("sidebar","tab")
PEER_COLUMNS=("device_id","label","public_key","spki_sha256","cert_pem","beacon_key","address","port","state","allow_secrets","peer_allows_secrets","paired_at","paired_method","revoked_at","last_seen_at")
ROOM_COLUMNS=("id","uid","kind","name","project_uid","owner_device","version","state_sig","allow_secrets","muted","left_at","last_read_id","created_at","updated_at")
MEMBER_COLUMNS=("room_uid","device_id","role","allows_secrets","joined_at","removed_at")
MESSAGE_COLUMNS=("id","uid","room_uid","sender_device","kind","body","ref_uid","reply_to","sent_at","received_at","state")
SHARE_COLUMNS=("uid","message_uid","direction","kind","label","counts","secret","size","sha256","state","created_at","updated_at")
FILE_COLUMNS=("uid","message_uid","direction","name","size","sha256","mime","chunk_size","chunks_total","chunks_done","state","created_at","updated_at")
OUTBOX_COLUMNS=("id","device_id","frame_type","ref_uid","body","attempts","created_at","expires_at")
LOCKED_MESSAGE="Team chat needs encryption at rest. Turn it on in Settings, Security, then try again."
WORKER_QUEUE_MAX=1000
_ENSURED=set()
_ENSURE_LOCK=threading.Lock()
class EncryptionRequired(ValueError):pass
def now():return datetime.now(timezone.utc).isoformat()
def later(days=0,seconds=0):return (datetime.now(timezone.utc)+timedelta(days=days,seconds=seconds)).isoformat()
def before(days):return (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
def hours_before(hours,moment=None):return ((moment or datetime.now(timezone.utc))-timedelta(hours=hours)).isoformat()
def encryption_ready():
    try:return bool(_common_db.encryption_configured()) and _common_db.session_key() is not None and not _common_db.is_locked()
    except Exception:return False
def require_encryption():
    if not encryption_ready():raise EncryptionRequired(LOCKED_MESSAGE)
def ensure_tables(cur):
    for sql in TABLES:cur.execute(sql)
class Database:
    def __init__(self,path=None):self.path=path
    def file(self):return self.path or _common_db.db_path()
    @contextmanager
    def connection(self):
        require_encryption()
        path=self.file()
        with _common_db.connection(path,timeout=10) as con:
            with _ENSURE_LOCK:
                if path not in _ENSURED:
                    _common_db.ensure_schema(con)
                    _ENSURED.add(path)
            ensure_tables(con.cursor())
            yield con
    def run(self,function,*arguments):
        with _audit.held():
            with self.connection() as con:return function(con.cursor(),*arguments)
class StorageWorker:
    def __init__(self,database,size=WORKER_QUEUE_MAX):
        self.database=database
        self.queue=queue.Queue(maxsize=size)
        self.thread=None
    def start(self):
        if self.thread is not None and self.thread.is_alive():return
        self.thread=threading.Thread(target=self._run,name="loya-teamchat-store",daemon=True)
        self.thread.start()
    def submit(self,function,*arguments):
        future=concurrent.futures.Future()
        self.queue.put_nowait((future,function,arguments))
        return future
    async def call(self,function,*arguments):
        while True:
            try:
                future=self.submit(function,*arguments)
                break
            except queue.Full:await asyncio.sleep(0.05)
        return await asyncio.wrap_future(future)
    def _run(self):
        while True:
            item=self.queue.get()
            if item is None:return
            future,function,arguments=item
            if not future.set_running_or_notify_cancel():continue
            try:future.set_result(self.database.run(function,*arguments))
            except BaseException as error:future.set_exception(error)
    def stop(self,timeout=2.0):
        if self.thread is None:return
        try:self.queue.put(None,timeout=timeout)
        except queue.Full:pass
        self.thread.join(timeout)
        self.thread=None
def loads(text,default):
    try:value=json.loads(text or "")
    except (TypeError,ValueError):return default
    return value if isinstance(value,type(default)) else default
def settings(cur):
    out=dict(SETTINGS_DEFAULTS)
    stored=dict(cur.execute("SELECT key,value FROM TeamChatSettings").fetchall())
    out.update(stored)
    legacy=out.pop(LEGACY_RETENTION_KEY,None)
    if "retention_hours" not in stored and legacy is not None:
        out["retention_hours"]=str(migrated_retention_hours(legacy))
        out["retention_unit"]="days"
    return out
def migrated_retention_hours(days):
    try:number=int(str(days).strip())
    except (TypeError,ValueError):return int(SETTINGS_DEFAULTS["retention_hours"])
    return min(RETENTION_HOURS_MAX,number*24) if number>0 else 0
def retention_hours(values):
    try:hours=int(str((values or {}).get("retention_hours",SETTINGS_DEFAULTS["retention_hours"])).strip())
    except (TypeError,ValueError):return int(SETTINGS_DEFAULTS["retention_hours"])
    return min(RETENTION_HOURS_MAX,hours) if hours>0 else 0
def setting(cur,key):
    row=cur.execute("SELECT value FROM TeamChatSettings WHERE key=?",(key,)).fetchone()
    return row[0] if row else SETTINGS_DEFAULTS.get(key,"")
def put_setting(cur,key,value):cur.execute("INSERT INTO TeamChatSettings(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at",(str(key),str(value if value is not None else ""),now()))
def delete_setting(cur,key):cur.execute("DELETE FROM TeamChatSettings WHERE key=?",(str(key),))
def past_devices(cur):return [str(item) for item in loads(setting(cur,PAST_DEVICES_KEY),[]) if isinstance(item,str) and item]
def remember_device(cur,device_id):
    device_id=str(device_id or "")
    known=past_devices(cur)
    if not device_id or device_id in known:return known
    known=(known+[device_id])[-PAST_DEVICES_MAX:]
    put_setting(cur,PAST_DEVICES_KEY,json.dumps(known))
    return known
def get_secret(cur,name):
    row=cur.execute("SELECT value FROM Secrets WHERE name=?",(name,)).fetchone()
    return row[0] if row else None
def put_secret(cur,name,value):cur.execute("INSERT INTO Secrets(name,value,hint,updated_at) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value,hint=excluded.hint,updated_at=excluded.updated_at",(name,value,"team chat",now()))
def delete_secrets(cur):
    for name in SECRET_NAMES:cur.execute("DELETE FROM Secrets WHERE name=?",(name,))
def _peer(row):
    item=dict(zip(PEER_COLUMNS,row))
    item["allow_secrets"]=bool(item["allow_secrets"]);item["peer_allows_secrets"]=bool(item["peer_allows_secrets"])
    return item
def peers(cur,state=None):
    if state:rows=cur.execute("SELECT "+",".join(PEER_COLUMNS)+" FROM TeamChatPeers WHERE state=? ORDER BY label,device_id",(state,)).fetchall()
    else:rows=cur.execute("SELECT "+",".join(PEER_COLUMNS)+" FROM TeamChatPeers ORDER BY label,device_id").fetchall()
    return [_peer(row) for row in rows]
def peer(cur,device_id):
    row=cur.execute("SELECT "+",".join(PEER_COLUMNS)+" FROM TeamChatPeers WHERE device_id=?",(str(device_id or ""),)).fetchone()
    return _peer(row) if row else None
def active_peer(cur,device_id):
    found=peer(cur,device_id)
    return found if found and found["state"]=="active" else None
def upsert_peer(cur,record):
    stamp=now()
    cur.execute("DELETE FROM TeamChatPeers WHERE spki_sha256=? AND device_id<>?",(record["spki_sha256"],record["device_id"]))
    cur.execute("INSERT INTO TeamChatPeers(device_id,label,public_key,spki_sha256,cert_pem,beacon_key,address,port,state,allow_secrets,peer_allows_secrets,paired_at,paired_method,revoked_at,last_seen_at) VALUES(?,?,?,?,?,?,?,?,'active',0,0,?,?,'','') ON CONFLICT(device_id) DO UPDATE SET label=excluded.label,public_key=excluded.public_key,spki_sha256=excluded.spki_sha256,cert_pem=excluded.cert_pem,beacon_key=excluded.beacon_key,address=excluded.address,port=excluded.port,state='active',paired_at=excluded.paired_at,paired_method=excluded.paired_method,revoked_at=''",(record["device_id"],record.get("label",""),record["public_key"],record["spki_sha256"],record["cert_pem"],record.get("beacon_key",""),record.get("address",""),int(record.get("port") or 0),stamp,record.get("paired_method") or "sas"))
def update_peer(cur,device_id,**fields):
    if not fields:return
    cur.execute("UPDATE TeamChatPeers SET "+",".join(key+"=?" for key in fields)+" WHERE device_id=?",list(fields.values())+[str(device_id)])
def count_peers(cur,state="active"):return int(cur.execute("SELECT COUNT(*) FROM TeamChatPeers WHERE state=?",(state,)).fetchone()[0])
def _room(row):
    item=dict(zip(ROOM_COLUMNS,row))
    item["allow_secrets"]=bool(item["allow_secrets"]);item["muted"]=bool(item["muted"])
    return item
def rooms(cur,include_left=True):
    sql="SELECT "+",".join(ROOM_COLUMNS)+" FROM TeamChatRooms"+("" if include_left else " WHERE left_at=''")+" ORDER BY kind,name COLLATE NOCASE,id"
    return [_room(row) for row in cur.execute(sql).fetchall()]
def room(cur,uid):
    row=cur.execute("SELECT "+",".join(ROOM_COLUMNS)+" FROM TeamChatRooms WHERE uid=?",(str(uid or ""),)).fetchone()
    return _room(row) if row else None
def room_by_project(cur,project_uid):
    row=cur.execute("SELECT "+",".join(ROOM_COLUMNS)+" FROM TeamChatRooms WHERE project_uid=? AND kind='project' ORDER BY left_at='' DESC,id LIMIT 1",(str(project_uid or ""),)).fetchone()
    return _room(row) if row else None
def insert_room(cur,uid,kind,name,project_uid,owner_device,version=1,state_sig=""):
    stamp=now()
    cur.execute("INSERT INTO TeamChatRooms(uid,kind,name,project_uid,owner_device,version,state_sig,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(uid,kind,name,project_uid,owner_device,int(version),state_sig,stamp,stamp))
def update_room(cur,uid,**fields):
    if not fields:return
    cur.execute("UPDATE TeamChatRooms SET "+",".join(key+"=?" for key in fields)+",updated_at=? WHERE uid=?",list(fields.values())+[now(),str(uid)])
def count_rooms(cur):return int(cur.execute("SELECT COUNT(*) FROM TeamChatRooms WHERE left_at=''").fetchone()[0])
def members(cur,room_uid,current=True):
    sql="SELECT "+",".join(MEMBER_COLUMNS)+" FROM TeamChatMembers WHERE room_uid=?"+(" AND removed_at=''" if current else "")+" ORDER BY joined_at,device_id"
    return [dict(zip(MEMBER_COLUMNS,row)) for row in cur.execute(sql,(str(room_uid),)).fetchall()]
def member(cur,room_uid,device_id):
    row=cur.execute("SELECT "+",".join(MEMBER_COLUMNS)+" FROM TeamChatMembers WHERE room_uid=? AND device_id=? AND removed_at=''",(str(room_uid),str(device_id))).fetchone()
    return dict(zip(MEMBER_COLUMNS,row)) if row else None
def put_member(cur,room_uid,device_id,role="member"):cur.execute("INSERT INTO TeamChatMembers(room_uid,device_id,role,joined_at,removed_at) VALUES(?,?,?,?,'') ON CONFLICT(room_uid,device_id) DO UPDATE SET role=excluded.role,removed_at=''",(room_uid,device_id,role,now()))
def remove_member(cur,room_uid,device_id):cur.execute("UPDATE TeamChatMembers SET removed_at=? WHERE room_uid=? AND device_id=? AND removed_at=''",(now(),room_uid,device_id))
def set_member_secrets(cur,device_id,room_uids):
    wanted=set(room_uids)
    for (room_uid,) in cur.execute("SELECT room_uid FROM TeamChatMembers WHERE device_id=?",(device_id,)).fetchall():cur.execute("UPDATE TeamChatMembers SET allows_secrets=? WHERE room_uid=? AND device_id=?",(1 if room_uid in wanted else 0,room_uid,device_id))
def rooms_of(cur,device_id):return [row[0] for row in cur.execute("SELECT m.room_uid FROM TeamChatMembers m JOIN TeamChatRooms r ON r.uid=m.room_uid WHERE m.device_id=? AND m.removed_at='' AND r.left_at=''",(device_id,)).fetchall()]
def message_view(row):return dict(zip(MESSAGE_COLUMNS,row))
def insert_message(cur,uid,room_uid,sender_device,kind,body,ref_uid,reply_to,sent_at,state):
    cur.execute("INSERT OR IGNORE INTO TeamChatMessages(uid,room_uid,sender_device,kind,body,ref_uid,reply_to,sent_at,received_at,state) VALUES(?,?,?,?,?,?,?,?,?,?)",(uid,room_uid,sender_device,kind,body,ref_uid,reply_to,sent_at,now(),state))
    return cur.rowcount==1
def message(cur,uid):
    row=cur.execute("SELECT "+",".join(MESSAGE_COLUMNS)+" FROM TeamChatMessages WHERE uid=?",(str(uid or ""),)).fetchone()
    return message_view(row) if row else None
def messages(cur,room_uid,before_id=None,limit=50):
    if before_id:rows=cur.execute("SELECT "+",".join(MESSAGE_COLUMNS)+" FROM TeamChatMessages WHERE room_uid=? AND id<? ORDER BY id DESC LIMIT ?",(room_uid,int(before_id),int(limit))).fetchall()
    else:rows=cur.execute("SELECT "+",".join(MESSAGE_COLUMNS)+" FROM TeamChatMessages WHERE room_uid=? ORDER BY id DESC LIMIT ?",(room_uid,int(limit))).fetchall()
    return [message_view(row) for row in reversed(rows)]
def search_messages(cur,room_uid,query,limit):
    pattern="%"+query.replace("\\","\\\\").replace("%","\\%").replace("_","\\_")+"%"
    rows=cur.execute("SELECT "+",".join(MESSAGE_COLUMNS)+" FROM TeamChatMessages WHERE room_uid=? AND kind='text' AND body LIKE ? ESCAPE '\\' ORDER BY id DESC LIMIT ?",(room_uid,pattern,int(limit))).fetchall()
    return [message_view(row) for row in rows]
def set_message_state(cur,uid,state,only_from=None):
    if only_from:cur.execute("UPDATE TeamChatMessages SET state=? WHERE uid=? AND state IN ("+",".join("?"*len(only_from))+")",[state,uid]+list(only_from))
    else:cur.execute("UPDATE TeamChatMessages SET state=? WHERE uid=?",(state,uid))
def delete_message(cur,uid):
    cur.execute("DELETE FROM TeamChatMessages WHERE uid=?",(uid,))
    cur.execute("DELETE FROM TeamChatReceipts WHERE message_uid=?",(uid,))
def unread(cur,own_device):
    out={}
    own=[own_device]+[item for item in past_devices(cur) if item!=own_device]
    for room_uid,count in cur.execute("SELECT m.room_uid,COUNT(*) FROM TeamChatMessages m JOIN TeamChatRooms r ON r.uid=m.room_uid WHERE m.id>r.last_read_id AND m.sender_device NOT IN ("+",".join("?"*len(own))+") AND r.muted=0 GROUP BY m.room_uid",own).fetchall():out[room_uid]=int(count)
    return out
def last_activity(cur):return {room_uid:stamp for room_uid,stamp in cur.execute("SELECT room_uid,MAX(received_at) FROM TeamChatMessages GROUP BY room_uid").fetchall()}
def put_receipt(cur,message_uid,device_id):cur.execute("INSERT OR IGNORE INTO TeamChatReceipts(message_uid,device_id) VALUES(?,?)",(message_uid,device_id))
def mark_delivered(cur,message_uid,device_id):
    cur.execute("UPDATE TeamChatReceipts SET delivered_at=? WHERE message_uid=? AND device_id=? AND delivered_at=''",(now(),message_uid,device_id))
    return cur.rowcount==1
def receipts(cur,message_uid):return [{"device_id":row[0],"delivered_at":row[1],"read_at":row[2]} for row in cur.execute("SELECT device_id,delivered_at,read_at FROM TeamChatReceipts WHERE message_uid=?",(message_uid,)).fetchall()]
def unread_by(cur,room_uid,device_id,up_to_id,limit):return [row[0] for row in cur.execute("SELECT m.uid FROM TeamChatMessages m JOIN TeamChatReceipts r ON r.message_uid=m.uid WHERE r.device_id=? AND r.read_at='' AND m.room_uid=? AND m.id<=? ORDER BY m.id DESC LIMIT ?",(device_id,room_uid,int(up_to_id),int(limit))).fetchall()]
def receipt_counts(cur,message_uid):
    found=receipts(cur,message_uid)
    return {"total":len(found),"delivered":sum(1 for entry in found if entry["delivered_at"]),"read":sum(1 for entry in found if entry["read_at"])}
def mark_read_by(cur,room_uid,device_id,up_to_id):
    stamp=now()
    cur.execute("UPDATE TeamChatReceipts SET read_at=? WHERE device_id=? AND read_at='' AND message_uid IN (SELECT uid FROM TeamChatMessages WHERE room_uid=? AND id<=?)",(stamp,device_id,room_uid,int(up_to_id)))
    return cur.rowcount
def share_view(row):
    item=dict(zip(SHARE_COLUMNS,row))
    item["counts"]=loads(item["counts"],{})
    item["secret"]=bool(item["secret"])
    return item
def insert_share(cur,uid,message_uid,direction,kind,label,counts,secret,size,sha256,payload,state):
    stamp=now()
    cur.execute("INSERT OR IGNORE INTO TeamChatShares(uid,message_uid,direction,kind,label,counts,secret,size,sha256,payload,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(uid,message_uid,direction,kind,label,json.dumps(counts,sort_keys=True),1 if secret else 0,int(size),sha256,payload,state,stamp,stamp))
    return cur.rowcount==1
def share(cur,uid):
    row=cur.execute("SELECT "+",".join(SHARE_COLUMNS)+" FROM TeamChatShares WHERE uid=?",(str(uid or ""),)).fetchone()
    return share_view(row) if row else None
def share_payload(cur,uid):
    row=cur.execute("SELECT payload FROM TeamChatShares WHERE uid=?",(str(uid or ""),)).fetchone()
    return bytes(row[0]) if row and row[0] is not None else None
def update_share(cur,uid,**fields):
    if not fields:return
    cur.execute("UPDATE TeamChatShares SET "+",".join(key+"=?" for key in fields)+",updated_at=? WHERE uid=?",list(fields.values())+[now(),str(uid)])
def pending_share_counts(cur):return {kind:int(count) for kind,count in cur.execute("SELECT kind,COUNT(*) FROM TeamChatShares WHERE direction='in' AND state IN ('offered','requested','ready') GROUP BY kind").fetchall()}
def file_view(row):return dict(zip(FILE_COLUMNS,row))
def insert_file(cur,uid,message_uid,direction,name,size,sha256,mime,chunk_size,chunks_total,chunks_done,state):
    stamp=now()
    cur.execute("INSERT OR IGNORE INTO TeamChatFiles(uid,message_uid,direction,name,size,sha256,mime,chunk_size,chunks_total,chunks_done,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(uid,message_uid,direction,name,int(size),sha256,mime,int(chunk_size),int(chunks_total),int(chunks_done),state,stamp,stamp))
    return cur.rowcount==1
def file(cur,uid):
    row=cur.execute("SELECT "+",".join(FILE_COLUMNS)+" FROM TeamChatFiles WHERE uid=?",(str(uid or ""),)).fetchone()
    return file_view(row) if row else None
def files_by_state(cur,direction,state):return [file_view(row) for row in cur.execute("SELECT "+",".join(FILE_COLUMNS)+" FROM TeamChatFiles WHERE direction=? AND state=? ORDER BY created_at",(direction,state)).fetchall()]
def update_file(cur,uid,**fields):
    if not fields:return
    cur.execute("UPDATE TeamChatFiles SET "+",".join(key+"=?" for key in fields)+",updated_at=? WHERE uid=?",list(fields.values())+[now(),str(uid)])
def put_chunk(cur,file_uid,index,data):cur.execute("INSERT OR REPLACE INTO TeamChatFileChunks(file_uid,idx,data) VALUES(?,?,?)",(file_uid,int(index),bytes(data)))
def chunk(cur,file_uid,index):
    row=cur.execute("SELECT data FROM TeamChatFileChunks WHERE file_uid=? AND idx=?",(file_uid,int(index))).fetchone()
    return bytes(row[0]) if row else None
def chunks(cur,file_uid):return [bytes(row[0]) for row in cur.execute("SELECT data FROM TeamChatFileChunks WHERE file_uid=? ORDER BY idx",(file_uid,)).fetchall()]
def delete_chunks(cur,file_uid):cur.execute("DELETE FROM TeamChatFileChunks WHERE file_uid=?",(file_uid,))
def stored_file_bytes(cur):return int(cur.execute("SELECT COALESCE(SUM(LENGTH(data)),0) FROM TeamChatFileChunks").fetchone()[0])
def outbox_add(cur,device_id,frame_type,ref_uid,body,days):
    stamp=now()
    cur.execute("INSERT INTO TeamChatOutbox(device_id,frame_type,ref_uid,body,attempts,created_at,expires_at) VALUES(?,?,?,?,0,?,?)",(device_id,int(frame_type),ref_uid,bytes(body),stamp,later(days=days)))
    return int(cur.lastrowid)
def outbox_rows(cur,device_id,after_id=0,limit=500):return [dict(zip(OUTBOX_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(OUTBOX_COLUMNS)+" FROM TeamChatOutbox WHERE device_id=? AND id>? ORDER BY id LIMIT ?",(device_id,int(after_id),int(limit))).fetchall()]
def outbox_count(cur,device_id):return int(cur.execute("SELECT COUNT(*) FROM TeamChatOutbox WHERE device_id=?",(device_id,)).fetchone()[0])
def outbox_attempt(cur,row_id):cur.execute("UPDATE TeamChatOutbox SET attempts=attempts+1 WHERE id=?",(int(row_id),))
def outbox_done(cur,device_id,refs):
    removed=0
    for ref in refs:
        cur.execute("DELETE FROM TeamChatOutbox WHERE device_id=? AND ref_uid=?",(device_id,ref))
        removed+=cur.rowcount
    return removed
def outbox_expired(cur):return [dict(zip(OUTBOX_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(OUTBOX_COLUMNS)+" FROM TeamChatOutbox WHERE expires_at<?",(now(),)).fetchall()]
def outbox_delete(cur,row_id):cur.execute("DELETE FROM TeamChatOutbox WHERE id=?",(int(row_id),))
def outbox_clear(cur,device_id):
    cur.execute("DELETE FROM TeamChatOutbox WHERE device_id=?",(device_id,))
    return cur.rowcount
def prune(cur,retention_hours,moment=None):
    removed={"messages":0,"shares":0,"files":0}
    if not retention_hours or int(retention_hours)<=0:return removed
    cutoff=hours_before(int(retention_hours),moment)
    old=[row[0] for row in cur.execute("SELECT uid FROM TeamChatMessages WHERE received_at<?",(cutoff,)).fetchall()]
    for uid in old:
        cur.execute("DELETE FROM TeamChatReceipts WHERE message_uid=?",(uid,))
        for (file_uid,) in cur.execute("SELECT uid FROM TeamChatFiles WHERE message_uid=?",(uid,)).fetchall():
            delete_chunks(cur,file_uid);cur.execute("DELETE FROM TeamChatFiles WHERE uid=?",(file_uid,));removed["files"]+=1
        cur.execute("DELETE FROM TeamChatShares WHERE message_uid=?",(uid,));removed["shares"]+=cur.rowcount
    cur.execute("DELETE FROM TeamChatMessages WHERE received_at<?",(cutoff,));removed["messages"]=cur.rowcount
    return removed
def delete_history(cur):
    for table in ("TeamChatMessages","TeamChatReceipts","TeamChatShares","TeamChatFiles","TeamChatFileChunks","TeamChatOutbox"):cur.execute(f"DELETE FROM {table}")
    cur.execute("UPDATE TeamChatRooms SET last_read_id=0")
