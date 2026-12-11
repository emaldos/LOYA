from Cores.Services.osint import model as _model
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import values as _values
HISTORY_MAX=20000
LIST_MAX=5000
VALUE_MAX=500
CHANGES=("added","changed","removed","stale")
BY=("operator","ai","chain","schedule","import")
COLUMNS=("id","ref","path","change","old_value","new_value","source","import_id","by","at")
def _value(entry):return _model.stored_value(entry)[:VALUE_MAX]
def _title(section_id,record):
    section=_catalog.section(section_id) or {}
    found=_model.entries((record.get("fields") or {}).get(section.get("title_field")))
    return _value(found[0]) if found else ""
def _add_field(out,owner,path,stored,record_owner=""):
    spec=_catalog.field(path)
    if not spec:return
    if _values.is_list_type(spec.get("type")):
        for entry in _model.entries(stored):
            if isinstance(entry.get("id"),str) and entry["id"]:out["v|"+entry["id"]]=(_model.value_ref(path,entry["id"]),path,_value(entry),record_owner)
        return
    found=_model.entries(stored)
    if found:out["s|"+owner+"|"+path]=(owner,path,_value(found[0]),record_owner)
def snapshot(row):
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    root=_model.target_ref(str((row or {}).get("id") or ""))
    out={}
    for path,stored in (profile.get("fields") or {}).items():
        if str(path).split(".",1)[0] in _model.SECTIONS:_add_field(out,root,path,stored)
    for section_id in _model.SECTIONS:
        for record in (profile.get("records") or {}).get(section_id) or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            ref=_model.record_ref(section_id,record["id"])
            out["r|"+ref]=(ref,section_id,_title(section_id,record),"")
            for field_id,stored in (record.get("fields") or {}).items():_add_field(out,ref,section_id+"."+str(field_id),stored,ref)
    return out
def diff(before,after):
    changes=[]
    added_records={item[0] for key,item in after.items() if key.startswith("r|") and key not in before}
    removed_records={item[0] for key,item in before.items() if key.startswith("r|") and key not in after}
    for key,item in after.items():
        if key not in before:
            if item[3] and item[3] in added_records:continue
            changes.append({"ref":item[0],"path":item[1],"change":"added","old_value":"","new_value":item[2]})
        elif before[key][2]!=item[2]:changes.append({"ref":item[0],"path":item[1],"change":"changed","old_value":before[key][2],"new_value":item[2]})
    for key,item in before.items():
        if key in after or (item[3] and item[3] in removed_records):continue
        changes.append({"ref":item[0],"path":item[1],"change":"removed","old_value":item[2],"new_value":""})
    return changes
def record(workspace_id,target_id,changes,source="",import_id="",by="operator",con=None):
    if not changes:return 0
    if con is None:
        with _model.connection() as own:return record(workspace_id,target_id,changes,source,import_id,by,own)
    stamp=_model.now()
    by=by if by in BY else "operator"
    rows=[(workspace_id,target_id,item["ref"],item["path"][:120],item["change"] if item["change"] in CHANGES else "changed",str(item.get("old_value") or "")[:VALUE_MAX],str(item.get("new_value") or "")[:VALUE_MAX],_model.text(source,40),_model.text(import_id,40),by,stamp) for item in changes]
    con.executemany("INSERT INTO OsintHistory(workspace_id,target_id,ref,path,change,old_value,new_value,source,import_id,by,at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",rows)
    total=int(con.execute("SELECT COUNT(*) FROM OsintHistory WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
    if total>HISTORY_MAX:con.execute("DELETE FROM OsintHistory WHERE id IN (SELECT id FROM OsintHistory WHERE workspace_id=? AND target_id=? ORDER BY id LIMIT ?)",(workspace_id,target_id,total-HISTORY_MAX))
    return len(rows)
def record_change(workspace_id,target_id,before_row,after_row,source="",import_id="",by="operator",con=None):
    if con is None and not _model.encryption_ready():return 0
    return record(workspace_id,target_id,diff(snapshot(before_row),snapshot(after_row)),source,import_id,by,con)
def _view(row):
    item=dict(zip(COLUMNS,row))
    item["id"]=int(item["id"])
    return item
def list_for(workspace_id,target_id,since="",until="",refs=None,limit=LIST_MAX,con=None):
    if con is None:
        if not _model.tables_ready():return []
        with _model.connection() as own:return list_for(workspace_id,target_id,since,until,refs,limit,own)
    sql="SELECT "+",".join(COLUMNS)+" FROM OsintHistory WHERE workspace_id=? AND target_id=?"
    values=[workspace_id,target_id]
    if since:
        sql+=" AND at>=?";values.append(since)
    if until:
        sql+=" AND at<=?";values.append(until if len(until)>10 else until+"T99")
    wanted=list(refs or [])
    if wanted:
        sql+=" AND ref IN ("+",".join("?"*len(wanted))+")";values.extend(wanted)
    sql+=" ORDER BY id DESC LIMIT ?";values.append(max(1,min(int(limit),LIST_MAX)))
    return [_view(row) for row in con.execute(sql,values).fetchall()]
def delete_target(workspace_id,target_id,con):return con.execute("DELETE FROM OsintHistory WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
def count(workspace_id,target_id,con):return int(con.execute("SELECT COUNT(*) FROM OsintHistory WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
