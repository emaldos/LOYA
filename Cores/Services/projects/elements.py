from Cores import secret_keys as _secret_keys
from Cores.Services.projects import model as _model
from Cores.Services.projects import store as _store
VALUES_MAX=500
VALUE_MAX=65536
NOTE_MAX=500
NAME_MAX=80
MASK=_secret_keys.MASK
NOT_SET="That element has no project value."
def _text(value):return _model.text(value)
def _bare(name):return _text(name).strip("{}").strip()
def _config():
    from Cores.Services.profiles import element_config as _element_config
    return _element_config.load()
def _definition(name,config=None):
    from Cores.Services.profiles import element_config as _element_config
    return _element_config.element_from(config if config is not None else _config(),name)
def valid_name(name):
    name=_bare(name)
    if not name or len(name)>NAME_MAX:raise ValueError("Name the element, for example User_Agent.")
    from Cores.Services import targets_service as _targets_service
    if not _targets_service._is_valid_key(name):raise ValueError("That is not a valid element name.")
    return name
def is_secret(name,definition=None):
    definition=definition if definition is not None else _definition(name)
    return bool(definition and definition.get("secret")) or _secret_keys.is_secret_key(name)
def _view(row,definition,reveal=False):
    secret=bool(row[3])
    return {"name":row[0],"key":row[1],"value":row[2] if reveal or not secret else MASK,"secret":secret,"note":row[4] or "","updated_at":row[5] or "","value_type":(definition or {}).get("value_type","text"),"builtin":bool((definition or {}).get("builtin_id"))}
def list_values(project_id,reveal=False):
    project=_store.get(project_id)
    config=_config()
    with _store.connection() as con:
        rows=con.execute("SELECT element_name,element_key,value,secret,note,updated_at FROM ProjectElementValues WHERE project_id=? ORDER BY element_name COLLATE NOCASE",(project["id"],)).fetchall()
    items=[_view(row,_definition(row[0],config),reveal) for row in rows]
    known=sorted({definition["name"] for definition in (config.get("elements") or {}).values() if not definition.get("hidden")},key=str.lower)
    return {"project_id":project["id"],"project_uid":project["uid"],"items":items,"known":known}
def set_value(project_id,name,value,note="",source="user"):
    name=valid_name(name)
    definition=_definition(name)
    secret=is_secret(name,definition)
    if source=="ai" and secret:raise ValueError("Secret element values are set by the operator in the Projects page.")
    raw=str(value if value is not None else "")
    if len(raw)>VALUE_MAX:raise ValueError("The value is too long.")
    from Cores.Services.profiles import values as _values
    clean,error=_values.normalize_element((definition or {}).get("value_type","text"),raw)
    if error:raise ValueError(f"{{{name}}}: {error}.")
    note=_model.multiline(note)[:NOTE_MAX]
    stamp=_store.now()
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        exists=cur.execute("SELECT 1 FROM ProjectElementValues WHERE project_id=? AND element_key=?",(project["id"],name.lower())).fetchone()
        if not exists and int(cur.execute("SELECT COUNT(*) FROM ProjectElementValues WHERE project_id=?",(project["id"],)).fetchone()[0])>=VALUES_MAX:raise ValueError(f"A project can hold up to {VALUES_MAX} element values.")
        cur.execute("INSERT OR REPLACE INTO ProjectElementValues(project_id,element_key,element_name,value,secret,note,updated_at) VALUES(?,?,?,?,?,?,?)",(project["id"],name.lower(),(definition or {}).get("name") or name,str(clean),1 if secret else 0,note,stamp))
        row=cur.execute("SELECT element_name,element_key,value,secret,note,updated_at FROM ProjectElementValues WHERE project_id=? AND element_key=?",(project["id"],name.lower())).fetchone()
    return _view(row,definition)
def delete_value(project_id,name):
    name=_bare(name)
    with _store._LOCK,_store.connection() as con:
        cur=con.cursor()
        project=_store._writable(_store._row(cur,project_id))
        cur.execute("DELETE FROM ProjectElementValues WHERE project_id=? AND element_key=?",(project["id"],name.lower()))
        if not cur.rowcount:raise ValueError(NOT_SET)
    return True
def reveal(project_id,name):
    name=_bare(name)
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row(cur,project_id)
        row=cur.execute("SELECT value FROM ProjectElementValues WHERE project_id=? AND element_key=?",(project["id"],name.lower())).fetchone()
    if not row:raise ValueError(NOT_SET)
    return row[0]
def values_for(project_uid):
    project_uid=_text(project_uid)
    if not _model.is_uid(project_uid):return {}
    with _store.connection() as con:
        cur=con.cursor()
        project=_store._row_by_uid(cur,project_uid)
        if project is None:return {}
        rows=cur.execute("SELECT element_name,element_key,value,secret FROM ProjectElementValues WHERE project_id=?",(int(project["id"]),)).fetchall()
    return {row[1]:{"name":row[0],"value":row[2],"secret":bool(row[3]),"project_uid":project_uid,"project_name":project["name"],"project_id":int(project["id"])} for row in rows if str(row[2] or "").strip()}
def secret_values(project_uid=""):
    project_uid=_text(project_uid)
    with _store.connection() as con:
        if project_uid:rows=con.execute("SELECT v.value FROM ProjectElementValues v JOIN Projects p ON p.id=v.project_id WHERE v.secret=1 AND p.uid=?",(project_uid,)).fetchall()
        else:rows=con.execute("SELECT value FROM ProjectElementValues WHERE secret=1").fetchall()
    return sorted({str(row[0]) for row in rows if str(row[0] or "").strip()},key=len,reverse=True)
def export_values(project_id,include_secrets=False):
    with _store.connection() as con:
        rows=con.execute("SELECT element_name,value,secret,note FROM ProjectElementValues WHERE project_id=? ORDER BY element_key",(int(project_id),)).fetchall()
    return [{"name":row[0],"value":row[1],"secret":bool(row[2]),"note":row[3] or ""} for row in rows if include_secrets or not row[2]]
def import_values(project_id,items):
    added=0
    for item in items if isinstance(items,list) else []:
        if not isinstance(item,dict):continue
        try:
            set_value(project_id,item.get("name"),item.get("value"),item.get("note",""))
            added+=1
        except ValueError:continue
    return added
