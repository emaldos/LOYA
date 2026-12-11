from Cores.Services.osint import model as _model
HISTORY_KEPT=5000
ORDER={"OsintLinks":"id","OsintHistory":"id DESC","OsintHeld":"id","OsintAuthorizations":"target_id"}
LIMITS={"OsintHistory":HISTORY_KEPT}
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
    return restored
