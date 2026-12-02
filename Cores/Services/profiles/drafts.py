import json,logging,re
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import db_driver as _db_driver
TABLE="ProfileDrafts"
TABLE_SQL="CREATE TABLE IF NOT EXISTS ProfileDrafts(workspace_id TEXT NOT NULL,draft_key TEXT NOT NULL,data TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,saved_at TEXT NOT NULL,PRIMARY KEY(workspace_id,draft_key))"
DRAFT_BYTES_MAX=9*1024*1024
DRAFTS_PER_WORKSPACE_MAX=30
_KEY_RX=re.compile(r"^(new|[A-Za-z0-9_.:\-]{1,80})$")
_LOG=logging.getLogger("Target")
_ready=set()
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(value):return (str(value) if value is not None else "").strip()
def available():
    try:
        if _common_db.db_locked():return False
        return _common_db.encryption_configured() and _db_driver.file_kind(_common_db.db_path())=="encrypted"
    except Exception:return False
def _key(value):
    text=_norm(value) or "new"
    if not _KEY_RX.match(text):raise ValueError("That draft key is not valid.")
    return text
def _workspace(workspace_id):
    if _norm(workspace_id):return _norm(workspace_id)
    from Cores import target_profiles as _target_profiles
    return _norm(_target_profiles.active_profile_id())
def _ensure(con):
    path=_common_db.db_path()
    if path in _ready:return
    con.execute(TABLE_SQL)
    _ready.add(path)
def _connection():return _common_db.connection(_common_db.db_path(),timeout=5)
def save(workspace_id,draft_key,data,revision=0):
    if not available():return {"stored":False}
    key=_key(draft_key)
    text=json.dumps(data if isinstance(data,dict) else {},ensure_ascii=False,separators=(",",":"))
    if len(text.encode("utf-8"))>DRAFT_BYTES_MAX:return {"stored":False,"reason":"too_large"}
    try:revision=int(revision or 0)
    except (TypeError,ValueError):revision=0
    workspace=_workspace(workspace_id)
    saved_at=_now()
    try:
        with _connection() as con:
            _ensure(con)
            con.execute(f"INSERT OR REPLACE INTO {TABLE}(workspace_id,draft_key,data,revision,saved_at) VALUES(?,?,?,?,?)",(workspace,key,text,revision,saved_at))
            extra=con.execute(f"SELECT draft_key FROM {TABLE} WHERE workspace_id=? ORDER BY saved_at DESC LIMIT -1 OFFSET ?",(workspace,DRAFTS_PER_WORKSPACE_MAX)).fetchall()
            for (old,) in extra:con.execute(f"DELETE FROM {TABLE} WHERE workspace_id=? AND draft_key=?",(workspace,old))
        return {"stored":True,"saved_at":saved_at}
    except Exception as error:
        _LOG.info(f"[!] Profile draft was not stored ({type(error).__name__})")
        return {"stored":False}
def get(workspace_id,draft_key):
    if not available():return None
    key=_key(draft_key)
    try:
        with _connection() as con:
            _ensure(con)
            found=con.execute(f"SELECT data,revision,saved_at FROM {TABLE} WHERE workspace_id=? AND draft_key=?",(_workspace(workspace_id),key)).fetchone()
    except Exception:return None
    if not found:return None
    try:data=json.loads(found[0])
    except ValueError:return None
    if not isinstance(data,dict):return None
    return {"key":key,"data":data,"revision":int(found[1] or 0),"saved_at":found[2] or ""}
def drop(workspace_id,draft_key):
    if not available():return False
    key=_key(draft_key)
    try:
        with _connection() as con:
            _ensure(con)
            return con.execute(f"DELETE FROM {TABLE} WHERE workspace_id=? AND draft_key=?",(_workspace(workspace_id),key)).rowcount>0
    except Exception:return False
def drop_workspace(workspace_id):
    workspace=_norm(workspace_id)
    if not workspace or not available():return 0
    try:
        with _connection() as con:
            _ensure(con)
            return con.execute(f"DELETE FROM {TABLE} WHERE workspace_id=?",(workspace,)).rowcount
    except Exception:return 0
