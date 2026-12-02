import threading
from Cores import common_db as _common_db
TASK_COLUMNS=(("phase","TEXT NOT NULL DEFAULT ''"),("template_uid","TEXT NOT NULL DEFAULT ''"),("template_task","TEXT NOT NULL DEFAULT ''"))
TABLES=(
    "CREATE TABLE IF NOT EXISTS ProjectTaskTemplates(id INTEGER PRIMARY KEY AUTOINCREMENT,uid TEXT NOT NULL UNIQUE,name TEXT NOT NULL,engagement TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',data TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS ProjectTime(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id INTEGER NOT NULL,started_at TEXT NOT NULL,ended_at TEXT NOT NULL DEFAULT '',seconds INTEGER NOT NULL DEFAULT 0,source TEXT NOT NULL DEFAULT 'manual',operator TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS idx_project_time_project ON ProjectTime(project_id,started_at)",
    "CREATE TABLE IF NOT EXISTS ProjectElementValues(project_id INTEGER NOT NULL,element_key TEXT NOT NULL,element_name TEXT NOT NULL,value TEXT NOT NULL,secret INTEGER NOT NULL DEFAULT 0,note TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,PRIMARY KEY(project_id,element_key))",
)
_ready=set()
_lock=threading.Lock()
def _columns(cur,table):return {row[1] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
def ensure(con,commit=True):
    key=_common_db.db_path() or ""
    if key in _ready:return
    with _lock:
        if key in _ready:return
        cur=con.cursor()
        have=_columns(cur,"ProjectTasks")
        for name,spec in TASK_COLUMNS:
            if name not in have:cur.execute(f"ALTER TABLE ProjectTasks ADD COLUMN {name} {spec}")
        for statement in TABLES:cur.execute(statement)
        if commit:
            con.commit()
            _ready.add(key)
def forget():
    with _lock:_ready.clear()
