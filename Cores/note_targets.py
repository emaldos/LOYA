from Cores import db_dialect
def _norm(value):return str(value if value is not None else "").strip()
def _link_order(cur):return "position" if db_dialect.is_postgres(cur) else "rowid"
def links_of_note(cur,note_id):
    cur.execute("SELECT profile_id,target_id FROM NoteTargets WHERE note_id=? ORDER BY "+_link_order(cur),(int(note_id),))
    return [{"profile_id":row[0],"target_id":row[1]} for row in cur.fetchall()]
def note_ids_of_target(cur,profile_id,target_id):
    cur.execute("SELECT note_id FROM NoteTargets WHERE profile_id=? AND target_id=? ORDER BY "+_link_order(cur),(_norm(profile_id),_norm(target_id)))
    return [int(row[0]) for row in cur.fetchall()]
def target_ids_by_note(cur,profile_id):
    cur.execute("SELECT note_id,target_id FROM NoteTargets WHERE profile_id=? ORDER BY "+_link_order(cur),(_norm(profile_id),))
    out={}
    for note_id,target_id in cur.fetchall():out.setdefault(int(note_id),[]).append(target_id)
    return out
def add_link(cur,note_id,profile_id,target_id):
    profile_id=_norm(profile_id);target_id=_norm(target_id)
    if not profile_id or not target_id:return
    cur.execute("INSERT OR IGNORE INTO NoteTargets(note_id,profile_id,target_id) VALUES(?,?,?)",(int(note_id),profile_id,target_id))
def replace_note_links(cur,note_id,profile_id,target_ids):
    cur.execute("DELETE FROM NoteTargets WHERE note_id=? AND profile_id=?",(int(note_id),_norm(profile_id)))
    for target_id in target_ids:add_link(cur,note_id,profile_id,target_id)
def remove_note(cur,note_id):
    cur.execute("DELETE FROM NoteTargets WHERE note_id=?",(int(note_id),))
def remove_target(cur,profile_id,target_id):
    cur.execute("DELETE FROM NoteTargets WHERE profile_id=? AND target_id=?",(_norm(profile_id),_norm(target_id)))
def remove_profile(cur,profile_id):
    cur.execute("DELETE FROM NoteTargets WHERE profile_id=?",(_norm(profile_id),))
def restore_note_links(cur,note_id,links):
    for link in links if isinstance(links,list) else []:
        if not isinstance(link,dict):continue
        try:add_link(cur,note_id,link.get("profile_id"),link.get("target_id"))
        except db_dialect.IntegrityError:continue
def restore_target_links(cur,profile_id,target_id,note_ids):
    for note_id in note_ids if isinstance(note_ids,list) else []:
        try:note_id=int(note_id)
        except Exception:continue
        cur.execute("SELECT 1 FROM Notes WHERE id=?",(note_id,))
        if cur.fetchone():add_link(cur,note_id,profile_id,target_id)
