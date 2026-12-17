from Cores.Services.osint import model as _model
LINKS_MAX=20000
COLUMNS=("id","from_ref","to_ref","relation","confidence","source","import_id","note","first_seen","last_seen","created_by")
CREATED_BY=("operator","ai","chain","schedule","import")
def _view(row):
    item=dict(zip(COLUMNS,row))
    return {"id":int(item["id"]),"from":item["from_ref"],"to":item["to_ref"],"relation":item["relation"],"origin":"stored","confidence":item["confidence"],"source":item["source"],"import_id":item["import_id"],"note":item["note"],"first_seen":item["first_seen"],"last_seen":item["last_seen"],"created_by":item["created_by"]}
def _select(con,workspace_id,target_id,link_id=None):
    sql="SELECT "+",".join(COLUMNS)+" FROM OsintLinks WHERE workspace_id=? AND target_id=?"
    values=[workspace_id,target_id]
    if link_id is not None:
        sql+=" AND id=?";values.append(int(link_id))
    return [_view(row) for row in con.execute(sql+" ORDER BY id",values).fetchall()]
def list_for(workspace_id,target_id,con=None):
    if con is not None:return _select(con,workspace_id,target_id)
    if not _model.tables_ready():return []
    with _model.connection() as own:return _select(own,workspace_id,target_id)
def add(workspace_id,target_id,from_ref,to_ref,relation,confidence="",note="",source="manual",import_id="",created_by="operator",con=None):
    from_ref=_model.clean_ref(from_ref);to_ref=_model.clean_ref(to_ref);relation=_model.clean_relation(relation)
    if from_ref==to_ref:raise ValueError("A link needs two different entities.")
    level=_model.clean_confidence(confidence)
    note=_model.clean_note(note);source=_model.clean_source(source);import_id=_model.text(import_id,40)
    created_by=created_by if created_by in CREATED_BY else "operator"
    from_ref,to_ref=_model.ordered(from_ref,to_ref,relation)
    if con is None:
        with _model.connection() as own:return add(workspace_id,target_id,from_ref,to_ref,relation,level,note,source,import_id,created_by,own)
    stamp=_model.now()
    found=con.execute("SELECT id FROM OsintLinks WHERE workspace_id=? AND target_id=? AND from_ref=? AND to_ref=? AND relation=?",(workspace_id,target_id,from_ref,to_ref,relation)).fetchone()
    if found:
        con.execute("UPDATE OsintLinks SET last_seen=?,confidence=CASE WHEN ?<>'unrated' THEN ? ELSE confidence END,note=CASE WHEN ?<>'' THEN ? ELSE note END WHERE id=?",(stamp,level,level,note,note,int(found[0])))
        return _select(con,workspace_id,target_id,int(found[0]))[0]
    total=con.execute("SELECT COUNT(*) FROM OsintLinks WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0]
    if int(total)>=LINKS_MAX:raise ValueError(f"A profile holds at most {LINKS_MAX} links.")
    cursor=con.execute("INSERT INTO OsintLinks(workspace_id,target_id,from_ref,to_ref,relation,confidence,source,import_id,note,first_seen,last_seen,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(workspace_id,target_id,from_ref,to_ref,relation,level,source,import_id,note,stamp,stamp,created_by))
    return _select(con,workspace_id,target_id,int(cursor.lastrowid))[0]
def get(workspace_id,target_id,link_id,con=None):
    if con is None:
        with _model.connection() as own:return get(workspace_id,target_id,link_id,own)
    found=_select(con,workspace_id,target_id,link_id)
    return found[0] if found else None
def remove(workspace_id,target_id,link_id,con=None):
    if con is None:
        with _model.connection() as own:return remove(workspace_id,target_id,link_id,own)
    return con.execute("DELETE FROM OsintLinks WHERE workspace_id=? AND target_id=? AND id=?",(workspace_id,target_id,int(link_id))).rowcount>0
def set_confidence(workspace_id,target_id,link_ids,level,con=None):
    level=_model.clean_confidence(level)
    if con is None:
        with _model.connection() as own:return set_confidence(workspace_id,target_id,link_ids,level,own)
    changed=0
    for link_id in link_ids:changed+=con.execute("UPDATE OsintLinks SET confidence=? WHERE workspace_id=? AND target_id=? AND id=?",(level,workspace_id,target_id,int(link_id))).rowcount
    return changed
def set_note(workspace_id,target_id,link_id,note,con=None):
    note=_model.clean_note(note)
    if con is None:
        with _model.connection() as own:return set_note(workspace_id,target_id,link_id,note,own)
    if con.execute("UPDATE OsintLinks SET note=? WHERE workspace_id=? AND target_id=? AND id=?",(note,workspace_id,target_id,int(link_id))).rowcount<1:return None
    return _select(con,workspace_id,target_id,int(link_id))[0]
def accept(workspace_id,target_id,link_id,con=None):
    if con is None:
        with _model.connection() as own:return accept(workspace_id,target_id,link_id,own)
    if con.execute("UPDATE OsintLinks SET created_by='operator' WHERE workspace_id=? AND target_id=? AND id=? AND created_by='ai'",(workspace_id,target_id,int(link_id))).rowcount<1:return None
    return _select(con,workspace_id,target_id,int(link_id))[0]
def drop_refs(workspace_id,target_id,refs,con):
    removed=0
    for ref in refs:removed+=con.execute("DELETE FROM OsintLinks WHERE workspace_id=? AND target_id=? AND (from_ref=? OR to_ref=?)",(workspace_id,target_id,ref,ref)).rowcount
    return removed
def replace_ref(workspace_id,target_id,old_ref,new_ref,con):
    moved=0
    for link in _select(con,workspace_id,target_id):
        if old_ref not in (link["from"],link["to"]):continue
        from_ref=new_ref if link["from"]==old_ref else link["from"]
        to_ref=new_ref if link["to"]==old_ref else link["to"]
        con.execute("DELETE FROM OsintLinks WHERE id=?",(link["id"],))
        if from_ref==to_ref:continue
        from_ref,to_ref=_model.ordered(from_ref,to_ref,link["relation"])
        cursor=con.execute("INSERT OR IGNORE INTO OsintLinks(workspace_id,target_id,from_ref,to_ref,relation,confidence,source,import_id,note,first_seen,last_seen,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(workspace_id,target_id,from_ref,to_ref,link["relation"],link["confidence"],link["source"],link["import_id"],link["note"],link["first_seen"],link["last_seen"],link["created_by"]))
        moved+=cursor.rowcount
    return moved
def prune(workspace_id,target_id,known_refs,con):
    known=set(known_refs)
    gone=set()
    for link in _select(con,workspace_id,target_id):
        for ref in (link["from"],link["to"]):
            if ref.startswith(("rec:","val:")) and ref not in known:gone.add(ref)
    return drop_refs(workspace_id,target_id,sorted(gone),con) if gone else 0
def delete_target(workspace_id,target_id,con):return con.execute("DELETE FROM OsintLinks WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
def count(workspace_id,target_id,con):return int(con.execute("SELECT COUNT(*) FROM OsintLinks WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
