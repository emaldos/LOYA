import json,threading,uuid
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db as _common_db
TABLES=(
    "CREATE TABLE IF NOT EXISTS SyncSpaces(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,project_uid TEXT NOT NULL,folder TEXT NOT NULL,transport TEXT NOT NULL DEFAULT 'folder',device_id TEXT NOT NULL,device_label TEXT NOT NULL DEFAULT '',kdf TEXT NOT NULL,include TEXT NOT NULL DEFAULT '{}',epoch INTEGER NOT NULL DEFAULT 1,last_export_seq INTEGER NOT NULL DEFAULT 0,last_sync_at TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS SyncPeers(space_id INTEGER NOT NULL,device_id TEXT NOT NULL,label TEXT NOT NULL DEFAULT '',public_key TEXT NOT NULL,last_seq INTEGER NOT NULL DEFAULT 0,last_seen_at TEXT NOT NULL DEFAULT '',revoked INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(space_id,device_id))",
    "CREATE TABLE IF NOT EXISTS SyncRecords(space_id INTEGER NOT NULL,kind TEXT NOT NULL,uid TEXT NOT NULL,local_ref TEXT NOT NULL DEFAULT '',local_hash TEXT NOT NULL DEFAULT '',base_hash TEXT NOT NULL DEFAULT '',remote_hash TEXT NOT NULL DEFAULT '',remote_device TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,PRIMARY KEY(space_id,kind,uid))",
    "CREATE TABLE IF NOT EXISTS SyncConflicts(id INTEGER PRIMARY KEY AUTOINCREMENT,space_id INTEGER NOT NULL,kind TEXT NOT NULL,uid TEXT NOT NULL,base TEXT NOT NULL DEFAULT '',local TEXT NOT NULL DEFAULT '',remote TEXT NOT NULL DEFAULT '',remote_device TEXT NOT NULL DEFAULT '',detected_at TEXT NOT NULL,resolved_at TEXT NOT NULL DEFAULT '',resolution TEXT NOT NULL DEFAULT '')",
    "CREATE INDEX IF NOT EXISTS idx_sync_records_ref ON SyncRecords(space_id,kind,local_ref)",
    "CREATE INDEX IF NOT EXISTS idx_sync_conflicts_space ON SyncConflicts(space_id,resolved_at)",
)
SPACE_COLUMNS=("id","uid","project_uid","folder","transport","device_id","device_label","kdf","include","epoch","last_export_seq","last_sync_at","created_at","updated_at")
PEER_COLUMNS=("space_id","device_id","label","public_key","last_seq","last_seen_at","revoked")
RECORD_COLUMNS=("space_id","kind","uid","local_ref","local_hash","base_hash","remote_hash","remote_device","updated_at")
CONFLICT_COLUMNS=("id","space_id","kind","uid","base","local","remote","remote_device","detected_at","resolved_at","resolution")
TRANSPORTS=("folder","git")
KEY_SECRET="sync:%s:key"
DEVICE_SECRET="sync:%s:device"
EPOCH_KEYS_KEPT=4
NOT_FOUND="Sync space not found."
LOCKED_MESSAGE="Team sync needs encryption at rest. Turn it on in Settings, Security, then try again."
_LOCK=threading.RLock()
class EncryptionRequired(ValueError):pass
def now():return datetime.now(timezone.utc).isoformat()
def new_space_uid():return "sp_"+uuid.uuid4().hex[:20]
def new_device_id():return "dv_"+uuid.uuid4().hex[:20]
def new_record_uid():return "sr_"+uuid.uuid4().hex
def encryption_ready():
    try:return bool(_common_db.encryption_configured()) and _common_db.session_key() is not None and not _common_db.is_locked()
    except Exception:return False
def require_encryption():
    if not encryption_ready():raise EncryptionRequired(LOCKED_MESSAGE)
def ensure_tables(cur):
    for sql in TABLES:cur.execute(sql)
@contextmanager
def connection():
    require_encryption()
    with _common_db.connection(_common_db.db_path(),timeout=10) as con:
        _common_db.ensure_schema(con)
        _common_db._create_storage_tables(con.cursor())
        ensure_tables(con.cursor())
        yield con
def lock():return _LOCK
def _loads(text,default):
    try:value=json.loads(text or "")
    except (TypeError,ValueError):return default
    return value if isinstance(value,type(default)) else default
def space_view(row):
    space=dict(zip(SPACE_COLUMNS,row))
    space["kdf"]=_loads(space["kdf"],{})
    space["include"]=_loads(space["include"],{})
    return space
def spaces(cur):return [space_view(row) for row in cur.execute("SELECT "+",".join(SPACE_COLUMNS)+" FROM SyncSpaces ORDER BY id").fetchall()]
def space(cur,space_id):
    try:space_id=int(space_id)
    except (TypeError,ValueError):raise ValueError(NOT_FOUND) from None
    row=cur.execute("SELECT "+",".join(SPACE_COLUMNS)+" FROM SyncSpaces WHERE id=?",(space_id,)).fetchone()
    if not row:raise ValueError(NOT_FOUND)
    return space_view(row)
def space_by_uid(cur,uid):
    row=cur.execute("SELECT "+",".join(SPACE_COLUMNS)+" FROM SyncSpaces WHERE uid=?",(str(uid or ""),)).fetchone()
    return space_view(row) if row else None
def space_by_project(cur,project_uid):
    row=cur.execute("SELECT "+",".join(SPACE_COLUMNS)+" FROM SyncSpaces WHERE project_uid=? ORDER BY id LIMIT 1",(str(project_uid or ""),)).fetchone()
    return space_view(row) if row else None
def insert_space(cur,uid,project_uid,folder,transport,device_id,device_label,kdf,include,epoch):
    stamp=now()
    cur.execute("INSERT INTO SyncSpaces(uid,project_uid,folder,transport,device_id,device_label,kdf,include,epoch,last_export_seq,last_sync_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,0,'',?,?)",(uid,project_uid,folder,transport,device_id,device_label,json.dumps(kdf,sort_keys=True),json.dumps(include,sort_keys=True),int(epoch),stamp,stamp))
    return int(cur.lastrowid)
def update_space(cur,space_id,**fields):
    if not fields:return
    values=[json.dumps(value,sort_keys=True) if key in ("kdf","include") else value for key,value in fields.items()]
    cur.execute("UPDATE SyncSpaces SET "+",".join(key+"=?" for key in fields)+",updated_at=? WHERE id=?",values+[now(),int(space_id)])
def delete_space(cur,space):
    for table in ("SyncPeers","SyncRecords","SyncConflicts"):cur.execute(f"DELETE FROM {table} WHERE space_id=?",(int(space["id"]),))
    cur.execute("DELETE FROM SyncSpaces WHERE id=?",(int(space["id"]),))
    for name in (KEY_SECRET%space["uid"],DEVICE_SECRET%space["uid"]):cur.execute("DELETE FROM Secrets WHERE name=?",(name,))
def put_secret(cur,name,value,hint="team sync"):cur.execute("INSERT INTO Secrets(name,value,hint,updated_at) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value,hint=excluded.hint,updated_at=excluded.updated_at",(name,value,hint,now()))
def get_secret(cur,name):
    row=cur.execute("SELECT value FROM Secrets WHERE name=?",(name,)).fetchone()
    return row[0] if row else None
def epoch_keys(cur,space_uid):
    from Cores.Services.sync import crypto as _crypto
    data=_loads(get_secret(cur,KEY_SECRET%space_uid),{})
    out={}
    for epoch,value in data.items():
        try:out[int(epoch)]=_crypto.unb64(value,_crypto.KEY_LENGTH)
        except (ValueError,TypeError):continue
    return out
def set_epoch_key(cur,space_uid,epoch,key):
    from Cores.Services.sync import crypto as _crypto
    data=_loads(get_secret(cur,KEY_SECRET%space_uid),{})
    data[str(int(epoch))]=_crypto.b64(key)
    kept=sorted(data,key=int)[-EPOCH_KEYS_KEPT:]
    put_secret(cur,KEY_SECRET%space_uid,json.dumps({name:data[name] for name in kept},sort_keys=True))
def device_key(cur,space_uid):return get_secret(cur,DEVICE_SECRET%space_uid)
def set_device_key(cur,space_uid,private_b64):put_secret(cur,DEVICE_SECRET%space_uid,private_b64)
def peers(cur,space_id):return [dict(zip(PEER_COLUMNS,row)) for row in cur.execute("SELECT "+",".join(PEER_COLUMNS)+" FROM SyncPeers WHERE space_id=? ORDER BY label,device_id",(int(space_id),)).fetchall()]
def peer(cur,space_id,device_id):
    row=cur.execute("SELECT "+",".join(PEER_COLUMNS)+" FROM SyncPeers WHERE space_id=? AND device_id=?",(int(space_id),str(device_id))).fetchone()
    return dict(zip(PEER_COLUMNS,row)) if row else None
def upsert_peer(cur,space_id,device_id,label,public_key,revoked):
    cur.execute("INSERT INTO SyncPeers(space_id,device_id,label,public_key,last_seq,last_seen_at,revoked) VALUES(?,?,?,?,0,'',?) ON CONFLICT(space_id,device_id) DO UPDATE SET label=excluded.label,public_key=excluded.public_key,revoked=MAX(SyncPeers.revoked,excluded.revoked)",(int(space_id),device_id,label,public_key,1 if revoked else 0))
def set_peer_seq(cur,space_id,device_id,sequence):cur.execute("UPDATE SyncPeers SET last_seq=?,last_seen_at=? WHERE space_id=? AND device_id=?",(int(sequence),now(),int(space_id),device_id))
def records(cur,space_id,kind=None):
    if kind:rows=cur.execute("SELECT "+",".join(RECORD_COLUMNS)+" FROM SyncRecords WHERE space_id=? AND kind=?",(int(space_id),kind)).fetchall()
    else:rows=cur.execute("SELECT "+",".join(RECORD_COLUMNS)+" FROM SyncRecords WHERE space_id=?",(int(space_id),)).fetchall()
    return {(row[1],row[2]):dict(zip(RECORD_COLUMNS,row)) for row in rows}
def record(cur,space_id,kind,uid):
    row=cur.execute("SELECT "+",".join(RECORD_COLUMNS)+" FROM SyncRecords WHERE space_id=? AND kind=? AND uid=?",(int(space_id),kind,uid)).fetchone()
    return dict(zip(RECORD_COLUMNS,row)) if row else None
def save_record(cur,space_id,kind,uid,**fields):
    current=record(cur,space_id,kind,uid) or {"local_ref":"","local_hash":"","base_hash":"","remote_hash":"","remote_device":""}
    merged={key:str(fields.get(key,current.get(key)) or "") for key in ("local_ref","local_hash","base_hash","remote_hash","remote_device")}
    cur.execute("INSERT INTO SyncRecords(space_id,kind,uid,local_ref,local_hash,base_hash,remote_hash,remote_device,updated_at) VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(space_id,kind,uid) DO UPDATE SET local_ref=excluded.local_ref,local_hash=excluded.local_hash,base_hash=excluded.base_hash,remote_hash=excluded.remote_hash,remote_device=excluded.remote_device,updated_at=excluded.updated_at",(int(space_id),kind,uid,merged["local_ref"],merged["local_hash"],merged["base_hash"],merged["remote_hash"],merged["remote_device"],now()))
def uid_for_ref(cur,space_id,kind,local_ref):
    row=cur.execute("SELECT uid FROM SyncRecords WHERE space_id=? AND kind=? AND local_ref=? ORDER BY updated_at DESC LIMIT 1",(int(space_id),kind,str(local_ref))).fetchone()
    return row[0] if row else None
def conflict_view(row):
    item=dict(zip(CONFLICT_COLUMNS,row))
    for key in ("local","remote"):item[key]=_loads(item[key],{})
    return item
def open_conflicts(cur,space_id):return [conflict_view(row) for row in cur.execute("SELECT "+",".join(CONFLICT_COLUMNS)+" FROM SyncConflicts WHERE space_id=? AND resolved_at='' ORDER BY id",(int(space_id),)).fetchall()]
def open_conflict(cur,space_id,kind,uid):
    row=cur.execute("SELECT "+",".join(CONFLICT_COLUMNS)+" FROM SyncConflicts WHERE space_id=? AND kind=? AND uid=? AND resolved_at='' ORDER BY id DESC LIMIT 1",(int(space_id),kind,uid)).fetchone()
    return conflict_view(row) if row else None
def conflict(cur,conflict_id):
    try:conflict_id=int(conflict_id)
    except (TypeError,ValueError):raise ValueError("Conflict not found.") from None
    row=cur.execute("SELECT "+",".join(CONFLICT_COLUMNS)+" FROM SyncConflicts WHERE id=?",(conflict_id,)).fetchone()
    if not row:raise ValueError("Conflict not found.")
    return conflict_view(row)
def put_conflict(cur,space_id,kind,uid,base_hash,local,remote,remote_device):
    found=open_conflict(cur,space_id,kind,uid)
    if found:
        cur.execute("UPDATE SyncConflicts SET local=?,remote=?,remote_device=?,detected_at=? WHERE id=?",(json.dumps(local,ensure_ascii=False),json.dumps(remote,ensure_ascii=False),remote_device,now(),found["id"]))
        return found["id"]
    cur.execute("INSERT INTO SyncConflicts(space_id,kind,uid,base,local,remote,remote_device,detected_at) VALUES(?,?,?,?,?,?,?,?)",(int(space_id),kind,uid,base_hash,json.dumps(local,ensure_ascii=False),json.dumps(remote,ensure_ascii=False),remote_device,now()))
    return int(cur.lastrowid)
def close_conflict(cur,conflict_id,resolution):cur.execute("UPDATE SyncConflicts SET resolved_at=?,resolution=? WHERE id=?",(now(),str(resolution)[:40],int(conflict_id)))
def conflict_counts(cur):
    return {int(row[0]):int(row[1]) for row in cur.execute("SELECT space_id,COUNT(*) FROM SyncConflicts WHERE resolved_at='' GROUP BY space_id").fetchall()}
