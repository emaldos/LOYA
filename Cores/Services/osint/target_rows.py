import base64
from Cores import db_driver as _db_driver
from Cores.Services.osint import model as _model
HISTORY_KEPT=5000
ORDER={"OsintLinks":"id","OsintHistory":"id DESC","OsintHeld":"id","OsintAuthorizations":"target_id"}
LIMITS={"OsintHistory":HISTORY_KEPT}
THUMBS_KEPT=200
NODE_COLUMNS=("id","value","created_at","updated_at","created_by")
THUMB_COLUMNS=("ref","mime","evidence_uid","created_at")
def _columns(con,table):return [row[1] for row in con.execute("PRAGMA table_info("+table+")").fetchall()]
def take(workspace_id,target_id):
    if not _model.tables_ready():return {}
    out={}
    with _model.connection() as con:
        for table in _model.TABLES:
            columns=[name for name in _columns(con,table) if name not in ("id","workspace_id","target_id")]
            sql="SELECT "+",".join('"'+name+'"' for name in columns)+" FROM "+table+" WHERE workspace_id=? AND target_id=? ORDER BY "+ORDER[table]
            if table in LIMITS:sql+=" LIMIT "+str(LIMITS[table])
            rows=[dict(zip(columns,row)) for row in con.execute(sql,(workspace_id,target_id)).fetchall()]
            if table=="OsintHistory":rows.reverse()
            if rows:out[table]=rows
            con.execute("DELETE FROM "+table+" WHERE workspace_id=? AND target_id=?",(workspace_id,target_id))
        nodes=[dict(zip(NODE_COLUMNS,row)) for row in con.execute("SELECT "+",".join(NODE_COLUMNS)+" FROM OsintNodes WHERE workspace_id=? AND target_id=? ORDER BY id",(workspace_id,target_id)).fetchall()]
        if nodes:out["OsintNodes"]=nodes
        thumbs=[dict(zip(THUMB_COLUMNS,row[:-1]),data=base64.b64encode(bytes(row[-1])).decode("ascii")) for row in con.execute("SELECT "+",".join(THUMB_COLUMNS)+",data FROM OsintThumbs WHERE workspace_id=? AND target_id=? ORDER BY ref LIMIT "+str(THUMBS_KEPT),(workspace_id,target_id)).fetchall()]
        if thumbs:out["OsintThumbs"]=thumbs
        for table in _model.STUDIO_TABLES:con.execute("DELETE FROM "+table+" WHERE workspace_id=? AND target_id=?",(workspace_id,target_id))
    return out
def put_back(workspace_id,target_id,data):
    if not isinstance(data,dict) or not data or not _model.tables_ready():return 0
    restored=0
    with _model.connection() as con:
        for table in _model.TABLES:
            known=[name for name in _columns(con,table) if name not in ("id","workspace_id","target_id")]
            for row in data.get(table) if isinstance(data.get(table),list) else []:
                if not isinstance(row,dict):continue
                names=[name for name in known if name in row]
                if not names:continue
                cursor=con.execute("INSERT OR IGNORE INTO "+table+"(workspace_id,target_id,"+",".join('"'+name+'"' for name in names)+") VALUES("+",".join("?"*(len(names)+2))+")",[workspace_id,target_id]+[row[name] for name in names])
                restored+=max(0,cursor.rowcount)
        for row in data.get("OsintNodes") if isinstance(data.get("OsintNodes"),list) else []:
            if not isinstance(row,dict) or not isinstance(row.get("id"),int) or not isinstance(row.get("value"),str):continue
            cursor=con.execute("INSERT OR IGNORE INTO OsintNodes(workspace_id,target_id,"+",".join(NODE_COLUMNS)+") VALUES(?,?,?,?,?,?,?)",[workspace_id,target_id]+[row.get(name) or ("operator" if name=="created_by" else "") for name in NODE_COLUMNS])
            restored+=max(0,cursor.rowcount)
        for row in data.get("OsintThumbs") if isinstance(data.get("OsintThumbs"),list) else []:
            if not isinstance(row,dict) or row.get("mime") not in ("image/png","image/jpeg") or not isinstance(row.get("ref"),str):continue
            try:raw=base64.b64decode(str(row.get("data") or ""),validate=True)
            except ValueError:continue
            if not raw:continue
            cursor=con.execute("INSERT OR IGNORE INTO OsintThumbs(workspace_id,target_id,ref,mime,data,evidence_uid,created_at) VALUES(?,?,?,?,?,?,?)",(workspace_id,target_id,row["ref"],row["mime"],_db_driver.Binary(raw),str(row.get("evidence_uid") or ""),str(row.get("created_at") or _model.now())))
            restored+=max(0,cursor.rowcount)
    return restored
