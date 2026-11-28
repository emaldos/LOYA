import json,os,re,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import review as _review
HISTORY_TABLE="AiExportHistory"
RECORDS_TABLE="AiExportRecords"
SPLITS_TABLE="AiSplitAssignments"
HISTORY_COLUMNS=("export_id","profile_uid","dataset_key","dataset_name","dataset_version","base_version","profiles","settings","state","counts","changes","manifest_sha256","output_name","output_path","output_mode","encrypted","message","started_at","finished_at")
JSON_COLUMNS=("profiles","settings","counts","changes")
STATE_DONE="done"
STATES=("done","cancelled","locked","failed")
HISTORY_LIMIT=100
PAGE_LIMIT=200
INSERT_BATCH=1000
GROUP_KEY_LIMIT=1024
UNSAVED_LIMIT=20
EXPORT_ID_PATTERN=re.compile(r"^aif-[0-9a-f]{16}$")
_unsaved=[]
_unsaved_lock=threading.Lock()
def now():return datetime.now(timezone.utc).isoformat()
def iso_time(value):
    if value in (None,""):return None
    try:return datetime.fromtimestamp(float(value),timezone.utc).isoformat()
    except (TypeError,ValueError,OverflowError,OSError):return None
def version_key(version):
    text=str(version or "").strip()
    if not re.match(_layout.DATASET_VERSION_PATTERN,text):raise ValueError("A dataset version looks like 1.0.0.")
    return tuple(int(part) for part in text.split("."))
def bump_version(version):
    major,minor,patch=version_key(version)
    return f"{major}.{minor}.{patch+1}"
def clean_export_id(value):
    text=str(value or "").strip()
    if not EXPORT_ID_PATTERN.match(text):raise ValueError("That is not an AI Futures export id.")
    return text
def config_from_settings(settings):
    output=settings.get("output") or {}
    return {"dataset_key":settings["dataset_key"],"dataset_name":settings["dataset_name"],"dataset_version":settings["dataset_version"],"base_version":settings["base_version"],"profiles":list(settings["profiles"]),"sources":list(settings["sources"]),"include_review":bool(settings["include_review"]),"options":json.loads(json.dumps(settings["options"])),"split":{"seed":settings["split_seed"],"ratios":list(settings["split_ratios"])},"chunk":{"tokens":settings["chunk_tokens"],"overlap":settings["chunk_overlap"]},"include_utilities":bool(settings["include_utilities"]),"output":{"mode":output.get("mode") or "folder","folder":output.get("folder") or ""},"limits":dict(settings["limits"])}
def _read(sql,parameters=()):
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        cursor=connection.execute(sql,parameters)
        names=[item[0] for item in cursor.description or ()]
        return [dict(zip(names,row)) for row in cursor.fetchall()]
def _decode(row):
    out=dict(row)
    for name in JSON_COLUMNS:
        try:out[name]=json.loads(out.get(name) or ("[]" if name=="profiles" else "{}"))
        except ValueError:out[name]=[] if name=="profiles" else {}
    out["encrypted"]=bool(out.get("encrypted"))
    return out
def _entry_rows(where="",parameters=(),order="id DESC",limit=None,offset=0):
    sql="SELECT "+",".join(HISTORY_COLUMNS)+" FROM "+HISTORY_TABLE+(" WHERE "+where if where else "")+" ORDER BY "+order
    if limit is not None:sql+=f" LIMIT {int(limit)} OFFSET {int(offset)}"
    return [_decode(row) for row in _read(sql,parameters)]
def _encoded(entry):
    values=[]
    for name in HISTORY_COLUMNS:
        value=entry.get(name)
        if name in JSON_COLUMNS:value=json.dumps(value if value is not None else ([] if name=="profiles" else {}),sort_keys=True,separators=(",",":"))
        elif name=="encrypted":value=1 if value else 0
        elif value is None and name not in ("base_version","started_at","finished_at"):value=""
        values.append(value)
    return tuple(values)
def _batches(rows,size=INSERT_BATCH):
    batch=[]
    for row in rows:
        batch.append(row)
        if len(batch)>=size:
            yield batch;batch=[]
    if batch:yield batch
def _delete_entries(cursor,export_ids):
    for export_id in export_ids:
        cursor.execute("DELETE FROM "+RECORDS_TABLE+" WHERE export_id=?",(export_id,))
        cursor.execute("DELETE FROM "+HISTORY_TABLE+" WHERE export_id=?",(export_id,))
def save_export(entry,record_rows=(),split_assignments=None):
    entry=dict(entry)
    entry["export_id"]=clean_export_id(entry.get("export_id"))
    entry["dataset_key"]=_review.clean_dataset_key(entry.get("dataset_key"))
    if entry.get("state") not in STATES:raise ValueError("An export history entry needs a finished state.")
    stamp=now()
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        cursor=connection.cursor()
        _delete_entries(cursor,[entry["export_id"]])
        cursor.execute("INSERT INTO "+HISTORY_TABLE+"("+",".join(HISTORY_COLUMNS)+") VALUES("+",".join("?"*len(HISTORY_COLUMNS))+")",_encoded(entry))
        stored=0
        if entry["state"]==STATE_DONE:
            clean=((entry["export_id"],record_id,content_hash,split if split in _layout.SPLITS else "") for record_id,content_hash,split in record_rows if _models.is_record_id(record_id) and isinstance(content_hash,str) and re.match(_models.HASH_PATTERN,content_hash))
            for batch in _batches(clean):
                cursor.executemany("INSERT INTO "+RECORDS_TABLE+"(export_id,record_id,content_hash,split) VALUES(?,?,?,?) ON CONFLICT(export_id,record_id) DO UPDATE SET content_hash=excluded.content_hash,split=excluded.split",batch)
                stored+=len(batch)
            assignments=((entry["dataset_key"],str(group_key),split,stamp) for group_key,split in (split_assignments or {}).items() if split in _layout.SPLITS and isinstance(group_key,str) and 0<len(group_key)<=GROUP_KEY_LIMIT)
            for batch in _batches(assignments):cursor.executemany("INSERT INTO "+SPLITS_TABLE+"(dataset_key,group_key,split,assigned_at) VALUES(?,?,?,?) ON CONFLICT(dataset_key,group_key) DO UPDATE SET split=excluded.split,assigned_at=excluded.assigned_at WHERE "+SPLITS_TABLE+".split<>excluded.split",batch)
        cursor.execute("SELECT export_id FROM "+HISTORY_TABLE+" WHERE dataset_key=? ORDER BY id DESC",(entry["dataset_key"],))
        _delete_entries(cursor,[row[0] for row in cursor.fetchall()][HISTORY_LIMIT:])
    return stored
def keep_unsaved(entry,record_rows=(),split_assignments=None):
    with _unsaved_lock:
        _unsaved.append((dict(entry),list(record_rows),dict(split_assignments or {})))
        del _unsaved[:-UNSAVED_LIMIT]
def flush_unsaved():
    if _common_db.is_locked():return 0
    with _unsaved_lock:
        pending=list(_unsaved);_unsaved.clear()
    saved=0
    for position,(entry,record_rows,split_assignments) in enumerate(pending):
        try:save_export(entry,record_rows,split_assignments)
        except _common_db.DatabaseLocked:
            with _unsaved_lock:_unsaved[:0]=pending[position:]
            break
        except Exception:continue
        saved+=1
    return saved
def forget_unsaved():
    with _unsaved_lock:_unsaved.clear()
def get_entry(export_id):
    rows=_entry_rows("export_id=?",(clean_export_id(export_id),))
    return rows[0] if rows else None
def latest_done(dataset_key):
    rows=_entry_rows("dataset_key=? AND state=?",(_review.clean_dataset_key(dataset_key),STATE_DONE),limit=1)
    return rows[0] if rows else None
def done_version(dataset_key,version):
    rows=_entry_rows("dataset_key=? AND state=? AND dataset_version=?",(_review.clean_dataset_key(dataset_key),STATE_DONE,str(version)),limit=1)
    return rows[0] if rows else None
def done_versions(dataset_key):
    rows=_read("SELECT DISTINCT dataset_version FROM "+HISTORY_TABLE+" WHERE dataset_key=? AND state=?",(_review.clean_dataset_key(dataset_key),STATE_DONE))
    out=[]
    for row in rows:
        try:version_key(row["dataset_version"])
        except ValueError:continue
        out.append(row["dataset_version"])
    return sorted(out,key=version_key)
def next_version(dataset_key,start_version=None):
    start=str(start_version or _layout.DEFAULT_DATASET_VERSION)
    versions=done_versions(dataset_key)
    if not versions:return start
    bumped=bump_version(versions[-1])
    return max(bumped,start,key=version_key) if re.match(_layout.DATASET_VERSION_PATTERN,start) else bumped
def base_records(export_id):
    rows=_read("SELECT record_id,content_hash FROM "+RECORDS_TABLE+" WHERE export_id=?",(clean_export_id(export_id),))
    return {row["record_id"]:row["content_hash"] for row in rows}
def record_counts(export_id):
    rows=_read("SELECT split,COUNT(*) AS total FROM "+RECORDS_TABLE+" WHERE export_id=? GROUP BY split",(clean_export_id(export_id),))
    by_split={row["split"] or "none":row["total"] for row in rows}
    return {"total":sum(by_split.values()),"by_split":by_split}
def split_assignments(dataset_key):
    rows=_read("SELECT group_key,split FROM "+SPLITS_TABLE+" WHERE dataset_key=?",(_review.clean_dataset_key(dataset_key),))
    return {row["group_key"]:row["split"] for row in rows if row["split"] in _layout.SPLITS}
def output_paths(limit=PAGE_LIMIT):
    rows=_read("SELECT output_path FROM "+HISTORY_TABLE+" WHERE state=? AND encrypted=0 AND output_path<>'' ORDER BY id DESC LIMIT ?",(STATE_DONE,int(limit)))
    return [os.path.realpath(row["output_path"]) for row in rows]
def brief(entry):
    if not entry:return None
    return {"export_id":entry["export_id"],"dataset_version":entry["dataset_version"],"base_version":entry["base_version"],"state":entry["state"],"finished_at":entry["finished_at"]}
def view(entry,detail=False):
    counts=entry.get("counts") or {}
    out={"export_id":entry["export_id"],"profile_id":entry["profile_uid"] or None,"dataset_key":entry["dataset_key"],"dataset_name":entry["dataset_name"],"dataset_version":entry["dataset_version"],"base_version":entry["base_version"],"profiles":entry["profiles"],"state":entry["state"],"counts":counts.get("records") or {},"splits":counts.get("splits") or {},"files":counts.get("files") or 0,"token_estimate":counts.get("token_estimate") or 0,"deletions":counts.get("deletions") or 0,"changes":entry.get("changes") or None,"manifest_sha256":entry["manifest_sha256"] or None,"output_name":entry["output_name"] or None,"output_path":entry["output_path"] or None,"output_mode":entry["output_mode"] or None,"encrypted":entry["encrypted"],"message":entry["message"],"started_at":entry["started_at"],"finished_at":entry["finished_at"]}
    if detail:
        out["settings"]=entry.get("settings") or {}
        out["records"]=record_counts(entry["export_id"]) if entry["state"]==STATE_DONE else {"total":0,"by_split":{}}
    return out
def list_history(dataset_key=None,profile_uid=None,state=None,limit=50,offset=0):
    flush_unsaved()
    clauses=[];parameters=[]
    if dataset_key not in (None,""):
        clauses.append("dataset_key=?");parameters.append(_review.clean_dataset_key(dataset_key))
    if profile_uid not in (None,""):
        clauses.append("profile_uid=?");parameters.append(str(profile_uid))
    if state not in (None,""):
        if state not in STATES:raise ValueError("Show done, cancelled, locked or failed exports.")
        clauses.append("state=?");parameters.append(state)
    try:limit=int(limit);offset=int(offset or 0)
    except (TypeError,ValueError):raise ValueError("The page size and start must be whole numbers.") from None
    if not 1<=limit<=PAGE_LIMIT or offset<0:raise ValueError(f"The page size is 1 to {PAGE_LIMIT} and the start is zero or more.")
    where=" AND ".join(clauses)
    total=_read("SELECT COUNT(*) AS total FROM "+HISTORY_TABLE+(" WHERE "+where if where else ""),tuple(parameters))[0]["total"]
    items=[view(entry) for entry in _entry_rows(where,tuple(parameters),limit=limit,offset=offset)]
    return {"items":items,"total":total,"offset":offset,"limit":limit}
def history_entry(export_id):
    flush_unsaved()
    entry=get_entry(export_id)
    if entry is None:raise ValueError("That export is not in the history any more.")
    return view(entry,detail=True)
def forget(export_id):
    export_id=clean_export_id(export_id)
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        cursor=connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM "+HISTORY_TABLE+" WHERE export_id=?",(export_id,))
        found=cursor.fetchone()[0]
        _delete_entries(cursor,[export_id])
    return found
def forget_dataset(dataset_key):
    dataset_key=_review.clean_dataset_key(dataset_key)
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        cursor=connection.cursor()
        cursor.execute("SELECT export_id FROM "+HISTORY_TABLE+" WHERE dataset_key=?",(dataset_key,))
        export_ids=[row[0] for row in cursor.fetchall()]
        _delete_entries(cursor,export_ids)
        cursor.execute("DELETE FROM "+SPLITS_TABLE+" WHERE dataset_key=?",(dataset_key,))
        splits=max(cursor.rowcount,0)
    return {"forgotten":len(export_ids),"split_assignments":splits}
