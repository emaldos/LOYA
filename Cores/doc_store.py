import json
import os
import re
import threading
import time
from Cores import common_db as _common_db
DOC_PATTERNS = (
    "profiles.json",
    "Targets.json",
    "Targes.json",
    "target_values.json",
    "Profiles/*/Targets.json",
    "Profiles/*/targets/*.json",
    "Profiles/*/target_values.json",
    "notes_meta.json",
    "notes_templates.json",
    "note_draft_recovery.json",
    "terminal_sessions.json",
    "knowledge_user.json",
    "QuicSpace.json",
    "ai_sessions/*.json",
    "search_index/index.json",
    "saved_searches.json",
    "recent_searches.json",
    "palette_recent.json",
    "tag_colors.json",
    "graph_layouts.json",
    "external_agents/usage.json",
    "external_agents/sessions.json",
    "ai_command_review.json",
    "profile_config.json",
    "tools.json",
)
_LOCK = threading.RLock()
_TABLE_OK = set()
_TARGETS_RX = re.compile(r"^Profiles/([^/]+)/Targets\.json$")
def rel_name(path):
    if not path:
        return None
    try:
        base = os.path.normcase(os.path.abspath(_common_db.data_dir()))
        full = os.path.normcase(os.path.abspath(path))
    except Exception:
        return None
    if not full.startswith(base + os.sep):
        return None
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(_common_db.data_dir())).replace("\\", "/")
    if rel.startswith("../"):
        return None
    return rel if _match(rel) else None
def is_doc_path(path):
    return rel_name(path) is not None
def workspace_of(rel):
    if rel == "Targets.json":
        return "default"
    found = _TARGETS_RX.match(rel or "")
    return found.group(1) if found and found.group(1) not in (".", "..", "default") else None
def is_targets_path(path):
    return workspace_of(rel_name(path)) is not None
def in_database(path=None):
    if not _common_db.encryption_configured():
        return False
    return path is None or is_doc_path(path)
def active(path=None):
    if in_database(path):
        return True
    return path is not None and is_targets_path(path)
def available():
    return _common_db.session_key() is not None and not _common_db.is_locked()
def _shards():
    from Cores.Services.profiles import shards
    return shards
def is_sharded(path):
    return is_targets_path(path) and _shards().is_sharded(path)
def _con():
    con = _common_db.connect(timeout=10)
    key = _common_db.db_path()
    if key not in _TABLE_OK:
        try:
            _common_db._create_storage_tables(con.cursor())
            con.commit()
            _TABLE_OK.add(key)
        except Exception:
            pass
    return con
def _dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)
def _file_read(path, default):
    try:
        if not os.path.isfile(path):
            return default
        with open(path, "r", encoding="utf-8") as f:
            v = json.load(f)
        return v if v is not None else default
    except Exception:
        return default
def _file_write(path, obj):
    t = "%s.%d.%d.tmp" % (path, os.getpid(), threading.get_ident())
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(t, "w", encoding="utf-8") as f:
            f.write(_dumps(obj))
        os.replace(t, path)
        return True
    except Exception:
        try:
            if os.path.isfile(t):
                os.remove(t)
        except Exception:
            pass
        return False
def _row(rel, con=None):
    own = con is None
    con = con or _con()
    try:
        row = con.execute("SELECT data,mtime FROM AppDocs WHERE name=?", (rel,)).fetchone()
        return (row[0], row[1]) if row else None
    finally:
        if own:
            con.close()
def get_raw(rel):
    if workspace_of(rel):
        return _shards().raw(rel)
    return _row(rel)
def put_raw(rel, text, mtime=None, con=None):
    mtime = time.time() if mtime is None else float(mtime)
    own = con is None
    con = con or _con()
    try:
        con.execute("INSERT INTO AppDocs(name,data,mtime,size) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET data=excluded.data,mtime=excluded.mtime,size=excluded.size",
                    (rel, text, mtime, len(text.encode("utf-8"))))
        if own:
            con.commit()
    finally:
        if own:
            con.close()
def list_names(prefix=""):
    con = _con()
    try:
        rows = con.execute("SELECT name FROM AppDocs ORDER BY name").fetchall()
    finally:
        con.close()
    return [r[0] for r in rows if r[0].startswith(prefix)]
def read_json(path, default=None):
    if is_targets_path(path):
        return _shards().read(path, default)
    if not in_database(path):
        return _file_read(path, default)
    try:
        with _LOCK:
            row = _row(rel_name(path))
        if not row:
            return default
        v = json.loads(row[0])
        return v if v is not None else default
    except Exception:
        return default
def write_json(path, obj):
    if is_targets_path(path):
        return _shards().write(path, obj)
    if not in_database(path):
        return _file_write(path, obj)
    try:
        text = _dumps(obj)
        with _LOCK:
            put_raw(rel_name(path), text)
        return True
    except Exception:
        return False
def exists(path):
    if not in_database(path):
        return os.path.isfile(path)
    try:
        with _LOCK:
            return _row(rel_name(path)) is not None
    except Exception:
        return False
def mtime(path):
    if not in_database(path):
        try:
            return os.path.getmtime(path)
        except OSError:
            return None
    try:
        with _LOCK:
            row = _row(rel_name(path))
        return float(row[1]) if row else None
    except Exception:
        return None
def signature(path):
    if not in_database(path):
        try:
            st = os.stat(path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None
    try:
        con = _con()
        try:
            row = con.execute("SELECT mtime,size FROM AppDocs WHERE name=?", (rel_name(path),)).fetchone()
        finally:
            con.close()
        return (int(float(row[0]) * 1e9), int(row[1] or 0)) if row else None
    except Exception:
        return None
def profile_rows_signature(path):
    return signature(path)
def remove(path):
    if is_targets_path(path):
        return _shards().remove(path)
    if not in_database(path):
        try:
            if os.path.isfile(path):
                os.remove(path)
            return True
        except OSError:
            return False
    try:
        with _LOCK:
            con = _con()
            try:
                con.execute("DELETE FROM AppDocs WHERE name=?", (rel_name(path),))
                con.commit()
            finally:
                con.close()
        return True
    except Exception:
        return False
def remove_dir(dirpath):
    if not _common_db.encryption_configured():
        return
    try:
        rel = os.path.relpath(os.path.abspath(dirpath), os.path.abspath(_common_db.data_dir())).replace("\\", "/").rstrip("/") + "/"
    except Exception:
        return
    if rel.startswith("../"):
        return
    try:
        with _LOCK:
            con = _con()
            try:
                con.execute("DELETE FROM AppDocs WHERE substr(name,1,?)=?", (len(rel), rel))
                con.commit()
            finally:
                con.close()
    except Exception:
        pass
def iter_files(data_dir=None):
    root = os.path.abspath(data_dir or _common_db.data_dir())
    for d, dirs, files in os.walk(root):
        for n in files:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, root).replace("\\", "/")
            if _match(rel):
                yield rel, p
def _segment(part, piece):
    if part in ("", ".", ".."):
        return False
    if "*" not in piece:
        return part == piece
    head, tail = piece.split("*", 1)
    return len(part) > len(head) + len(tail) and part.startswith(head) and part.endswith(tail)
def _match(rel):
    parts = rel.split("/")
    for pat in DOC_PATTERNS:
        pieces = pat.split("/")
        if len(pieces) == len(parts) and all(_segment(part, piece) for part, piece in zip(parts, pieces)):
            return True
    return False
