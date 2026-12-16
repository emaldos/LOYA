from Cores.Services.osint import model as _model
NODES_MAX=2000
VALUE_MAX=2000
LABEL_MAX=80
COLUMNS=("id","value","created_at","updated_at","created_by")
CREATED_BY=("operator","ai")
def clean_value(value):
    if not isinstance(value,str):raise ValueError("Type some text for the node.")
    lines=[" ".join(line.replace("\x00","").split()) for line in value.replace("\r\n","\n").replace("\r","\n").split("\n")]
    text="\n".join(line for line in lines if line).strip()
    if not text:raise ValueError("Type some text for the node.")
    if len(text)>VALUE_MAX:raise ValueError(f"A text node holds at most {VALUE_MAX} characters.")
    return text
def node_id_of(ref):
    parsed=_model.parse_ref(_model.clean_ref(ref))
    if parsed["kind"]!="txt":raise ValueError("That is not a text node.")
    return int(parsed["id"])
def label_of(value):
    first=value.split("\n",1)[0]
    return first if len(first)<=LABEL_MAX and "\n" not in value else first[:LABEL_MAX-3].rstrip()+"..."
def _view(row):
    item=dict(zip(COLUMNS,row))
    return {"id":int(item["id"]),"ref":_model.text_ref(item["id"]),"value":item["value"],"created_at":item["created_at"],"updated_at":item["updated_at"],"created_by":item["created_by"]}
def entity_of(node):
    return {"ref":node["ref"],"type":"text","label":label_of(node["value"]),"section":"","path":"","fields":{"text":node["value"]},"key":"text:"+str(node["id"]),"loot":0,"import_id":"","sources":["ai" if node["created_by"]=="ai" else "manual"],"confidence":"unrated","first_seen":node["created_at"],"last_seen":node["updated_at"],"review":False,"to_sort":True}
def list_for(workspace_id,target_id,con=None):
    if con is None:
        if not _model.tables_ready():return []
        with _model.connection() as own:return list_for(workspace_id,target_id,own)
    return [_view(row) for row in con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintNodes WHERE workspace_id=? AND target_id=? ORDER BY id",(workspace_id,target_id)).fetchall()]
def get(workspace_id,target_id,node_id,con):
    row=con.execute("SELECT "+",".join(COLUMNS)+" FROM OsintNodes WHERE workspace_id=? AND target_id=? AND id=?",(workspace_id,target_id,int(node_id))).fetchone()
    return _view(row) if row else None
def add(workspace_id,target_id,value,created_by="operator",con=None):
    value=clean_value(value)
    if con is None:
        with _model.connection() as own:return add(workspace_id,target_id,value,created_by,own)
    total=int(con.execute("SELECT COUNT(*) FROM OsintNodes WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
    if total>=NODES_MAX:raise ValueError(f"A profile holds at most {NODES_MAX} text nodes. Sort some of them first.")
    stamp=_model.now()
    cursor=con.execute("INSERT INTO OsintNodes(workspace_id,target_id,value,created_at,updated_at,created_by) VALUES(?,?,?,?,?,?)",(workspace_id,target_id,value,stamp,stamp,created_by if created_by in CREATED_BY else "operator"))
    return get(workspace_id,target_id,cursor.lastrowid,con)
def remove(workspace_id,target_id,node_ids,con):
    removed=0
    for node_id in node_ids:removed+=con.execute("DELETE FROM OsintNodes WHERE workspace_id=? AND target_id=? AND id=?",(workspace_id,target_id,int(node_id))).rowcount
    return removed
def count(workspace_id,target_id,con):return int(con.execute("SELECT COUNT(*) FROM OsintNodes WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).fetchone()[0])
def delete_target(workspace_id,target_id,con):return con.execute("DELETE FROM OsintNodes WHERE workspace_id=? AND target_id=?",(workspace_id,target_id)).rowcount
