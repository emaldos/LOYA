import bisect,math,re
GAP=1024.0
MIN_GAP=1e-6
MAX_POSITION=1e12
TREE="tree"
FLAT="flat"
SCOPES=(TREE,FLAT)
_NUMBER_RX=re.compile(r"(\d+)")
def norm(value):return " ".join(str(value if value is not None else "").split())
def name_key(name):return norm(name).lower()
def path_parts(name):return [part for part in (norm(piece) for piece in norm(name).split("/")) if part]
def path_key(name):return "/".join(path_parts(name)).lower()
def scope_of(nested):return TREE if nested else FLAT
def parent_key(name,scope=TREE):
    parts=path_parts(name)
    return "/".join(parts[:-1]).lower() if scope==TREE and len(parts)>1 else ""
def natural_key(text):
    out=[]
    for piece in _NUMBER_RX.split(norm(text).lower()):
        if not piece:continue
        if piece.isdecimal():
            digits=piece.lstrip("0")
            out.append((0,len(digits),digits))
        else:out.append((1,0,piece))
    return out
def clean_position(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)):return None
    value=float(value)
    return value if math.isfinite(value) and abs(value)<=MAX_POSITION else None
def _rising(values):
    tails=[];tail_index=[];previous=[-1]*len(values)
    for index,value in enumerate(values):
        if value is None:continue
        slot=bisect.bisect_left(tails,value)
        previous[index]=tail_index[slot-1] if slot else -1
        if slot==len(tails):tails.append(value);tail_index.append(index)
        else:tails[slot]=value;tail_index[slot]=index
    out=[];index=tail_index[-1] if tail_index else -1
    while index>=0:out.append(index);index=previous[index]
    return out[::-1]
def assign(current):
    values=[clean_position(value) for value in current]
    total=len(values);keep=_rising(values);changes={}
    edges=[-1]+keep+[total]
    for left,right in zip(edges,edges[1:]):
        count=right-left-1
        if not count:continue
        low=values[left] if left>=0 else None
        high=values[right] if right<total else None
        if low is None and high is None:step,start=GAP,0.0
        elif low is None:step,start=GAP,high-GAP*(count+1)
        elif high is None:step,start=GAP,low
        else:step,start=(high-low)/(count+1),low
        if step<MIN_GAP or abs(start)>MAX_POSITION/2 or abs(start+step*count)>MAX_POSITION/2:
            return {index:(index+1)*GAP for index in range(total) if values[index]!=(index+1)*GAP}
        for offset in range(count):changes[left+1+offset]=start+step*(offset+1)
    return changes
def move_item(items,item,anchor,after):
    if item==anchor or item not in items or anchor not in items:return list(items)
    out=[entry for entry in items if entry!=item]
    out.insert(out.index(anchor)+(1 if after else 0),item)
    return out
def rebuild(existing,wanted):
    chosen=set(wanted)
    return list(wanted)+[item for item in existing if item not in chosen]
def all_note_rows(cur):
    cur.execute("SELECT n.id,n.note_name,n.group_name,o.position FROM Notes n LEFT JOIN NoteOrder o ON o.note_id=n.id")
    return [(int(row[0]),row[1] or "",name_key(row[2]),clean_position(row[3])) for row in cur.fetchall()]
def note_rows(cur,group):
    key=name_key(group)
    return [row for row in all_note_rows(cur) if row[2]==key]
def order_note_rows(rows,rank=None):
    placed=sorted((row for row in rows if row[3] is not None),key=lambda row:(row[3],row[0]))
    loose=[row for row in rows if row[3] is None]
    if placed:loose.sort(key=lambda row:row[0])
    else:
        rank=rank or {}
        loose.sort(key=lambda row:(rank.get(row[0],len(rank)),natural_key(row[1]),row[0]))
    return placed+loose
def write_note_rows(cur,rows):
    changes={rows[index][0]:position for index,position in assign([row[3] for row in rows]).items()}
    cur.executemany("INSERT INTO NoteOrder(note_id,position) VALUES(?,?) ON CONFLICT(note_id) DO UPDATE SET position=excluded.position",list(changes.items()))
    return changes
def note_positions(cur):
    cur.execute("SELECT note_id,position FROM NoteOrder")
    return {int(row[0]):clean_position(row[1]) for row in cur.fetchall()}
def note_position(cur,note_id):
    cur.execute("SELECT position FROM NoteOrder WHERE note_id=?",(int(note_id),))
    row=cur.fetchone()
    return clean_position(row[0]) if row else None
def drop_note(cur,note_id):cur.execute("DELETE FROM NoteOrder WHERE note_id=?",(int(note_id),))
def restore_note(cur,note_id,position):
    position=clean_position(position)
    if position is not None:cur.execute("INSERT OR REPLACE INTO NoteOrder(note_id,position) VALUES(?,?)",(int(note_id),position))
def set_note_order(cur,group,note_ids):
    rows={row[0]:row for row in order_note_rows(note_rows(cur,group))}
    wanted=[];seen=set()
    for value in note_ids if isinstance(note_ids,(list,tuple)) else []:
        try:note_id=int(value) if not isinstance(value,bool) else None
        except (TypeError,ValueError):note_id=None
        if note_id is None:raise ValueError("Invalid note id.")
        if note_id not in rows:raise ValueError(f"Note {note_id} is not in that group.")
        if note_id in seen:raise ValueError(f"Note {note_id} is listed twice.")
        seen.add(note_id);wanted.append(note_id)
    return write_note_rows(cur,[rows[note_id] for note_id in rebuild(list(rows),wanted)])
def place_note(cur,note_id,anchor_id,after):
    cur.execute("SELECT group_name FROM Notes WHERE id=?",(int(note_id),))
    found=cur.fetchone()
    if not found:raise ValueError("Note not found.")
    rows={row[0]:row for row in order_note_rows(note_rows(cur,found[0]))}
    if int(anchor_id) not in rows:raise ValueError("That note is not in the same group.")
    return write_note_rows(cur,[rows[item] for item in move_item(list(rows),int(note_id),int(anchor_id),after)])
def append_notes(cur,note_ids):
    moved={int(note_id) for note_id in note_ids};groups={}
    for row in all_note_rows(cur):groups.setdefault(row[2],[]).append(row)
    for rows in groups.values():
        mine=[row for row in rows if row[0] in moved]
        if not mine or all(row[3] is None for row in mine):continue
        write_note_rows(cur,order_note_rows([row for row in rows if row[0] not in moved])+order_note_rows(mine))
def sync_notes(cur,rank=None):
    groups={}
    for row in all_note_rows(cur):groups.setdefault(row[2],[]).append(row)
    for rows in groups.values():
        if any(row[3] is None for row in rows):write_note_rows(cur,order_note_rows(rows,rank))
def tree_nodes(names,nested):
    nodes={}
    for raw in names:
        name=norm(raw);parts=path_parts(name)
        if not name:continue
        if not nested or len(parts)<2:
            nodes.setdefault(name.lower(),{"key":name.lower(),"name":name,"label":name,"parent":"","real":False})["real"]=True
            continue
        path=""
        for index,part in enumerate(parts):
            parent=path.lower();path=path+"/"+part if path else part
            last=index==len(parts)-1
            key=name.lower() if last else path.lower()
            node=nodes.setdefault(key,{"key":key,"name":name if last else path,"label":part,"parent":parent,"real":False})
            if last:node["real"]=True
    return nodes
def group_positions(cur,scope):
    cur.execute("SELECT group_key,position FROM NoteGroupOrder WHERE scope=?",(scope,))
    return {row[0]:clean_position(row[1]) for row in cur.fetchall()}
def group_order_rows(cur):
    cur.execute("SELECT scope,group_key,position FROM NoteGroupOrder ORDER BY scope,position,id")
    return [[row[0],row[1],row[2]] for row in cur.fetchall()]
def order_group_keys(nodes,positions,rank=None):
    placed=sorted((node for node in nodes if positions.get(node["key"]) is not None),key=lambda node:(positions[node["key"]],node["key"]))
    loose=[node for node in nodes if positions.get(node["key"]) is None]
    rank=rank if rank and not placed else {}
    loose.sort(key=lambda node:(rank.get(node["key"],len(rank)),natural_key(node["label"]),node["key"]))
    return [node["key"] for node in placed+loose]
def write_group_keys(cur,scope,keys,positions):
    changes={keys[index]:position for index,position in assign([positions.get(key) for key in keys]).items()}
    cur.executemany("INSERT INTO NoteGroupOrder(scope,group_key,position) VALUES(?,?,?) ON CONFLICT(scope,group_key) DO UPDATE SET position=excluded.position",[(scope,key,position) for key,position in changes.items()])
    return changes
def siblings_of(nodes,parent):return [node for node in nodes.values() if node["parent"]==parent]
def resolve_group(siblings,name):
    key=name_key(name);path=path_key(name)
    for matches in (lambda node:node["key"]==key,lambda node:path_key(node["name"])==path,lambda node:name_key(node["label"])==key):
        for node in siblings:
            if key and matches(node):return node["key"]
    raise ValueError(f"There is no group named {norm(name) or 'that'} at that level.")
def set_group_order(cur,names,parent,wanted_names,nested=True):
    scope=scope_of(nested);positions=group_positions(cur,scope)
    siblings=siblings_of(tree_nodes(names,nested),path_key(parent) if nested else "")
    wanted=[]
    for name in wanted_names if isinstance(wanted_names,(list,tuple)) else []:
        key=resolve_group(siblings,name)
        if key in wanted:raise ValueError(f"{norm(name)} is listed twice.")
        wanted.append(key)
    return write_group_keys(cur,scope,rebuild(order_group_keys(siblings,positions),wanted),positions)
def place_group(cur,names,name,anchor,after,nested=True):
    scope=scope_of(nested);positions=group_positions(cur,scope);nodes=tree_nodes(names,nested)
    node=nodes.get(name_key(name));target=nodes.get(name_key(anchor))
    if not node or not target or node["parent"]!=target["parent"]:raise ValueError("Those groups are not at the same level.")
    keys=order_group_keys(siblings_of(nodes,node["parent"]),positions)
    return write_group_keys(cur,scope,move_item(keys,node["key"],target["key"],after),positions)
def sync_groups(cur,names,nested,rank=None):
    scope=scope_of(nested);positions=group_positions(cur,scope);nodes=tree_nodes(names,nested);levels={}
    for node in nodes.values():levels.setdefault(node["parent"],[]).append(node)
    for siblings in levels.values():
        if any(positions.get(node["key"]) is None for node in siblings):write_group_keys(cur,scope,order_group_keys(siblings,positions,rank),positions)
def needs_sync(cur,names,nested):
    cur.execute("SELECT 1 FROM Notes WHERE id NOT IN (SELECT note_id FROM NoteOrder) LIMIT 1")
    if cur.fetchone():return True
    positions=group_positions(cur,scope_of(nested))
    return any(positions.get(key) is None for key in tree_nodes(names,nested))
def drop_groups(cur,keys):
    cur.executemany("DELETE FROM NoteGroupOrder WHERE group_key=?",[(key,) for key in keys])
def rename_groups(cur,pairs):
    rows=group_order_rows(cur)
    for old,new in pairs:
        if old==new:continue
        for scope,key,position in rows:
            if key==old:cur.execute("INSERT OR IGNORE INTO NoteGroupOrder(scope,group_key,position) VALUES(?,?,?)",(scope,new,position))
        drop_groups(cur,[old])
def rename_path(cur,names,old,new):
    old_parts=path_parts(old);new_parts=path_parts(new)
    pairs=[(name_key(old),name_key(new))]
    if len(old_parts)==len(new_parts):pairs+=[("/".join(old_parts[:size]).lower(),"/".join(new_parts[:size]).lower()) for size in range(1,len(old_parts))]
    live=set(tree_nodes(names,True))
    rows=group_order_rows(cur)
    for before,after in pairs:
        if before==after:continue
        for scope,key,position in rows:
            if key==before:cur.execute("INSERT OR IGNORE INTO NoteGroupOrder(scope,group_key,position) VALUES(?,?,?)",(scope,after,position))
        if before not in live:drop_groups(cur,[before])
def chain_keys(name):
    parts=path_parts(name)
    return list(dict.fromkeys(["/".join(parts[:index+1]).lower() for index in range(len(parts)-1)]+[name_key(name)]))
def chain_rows(cur,name):
    wanted=set(chain_keys(name)) if norm(name) else set()
    return [row for row in group_order_rows(cur) if row[1] in wanted] if wanted else []
def restore_group_rows(cur,rows):
    for row in rows if isinstance(rows,list) else []:
        if not isinstance(row,list) or len(row)!=3:continue
        scope,key,position=row[0],name_key(row[1]),clean_position(row[2])
        if scope in SCOPES and key and position is not None:cur.execute("INSERT OR IGNORE INTO NoteGroupOrder(scope,group_key,position) VALUES(?,?,?)",(scope,key,position))
def import_notes(cur,positions,note_map):
    found=False
    for old,position in positions:
        new=note_map.get(old)
        if new is None or clean_position(position) is None:continue
        restore_note(cur,new,position);found=True
    if found:append_notes(cur,list(note_map.values()))
def import_groups(cur,names,rows):
    for scope in SCOPES:
        incoming={}
        for row in rows:
            key=name_key(row[1])
            if row[0]==scope and key and clean_position(row[2]) is not None:incoming[key]=clean_position(row[2])
        if not incoming:continue
        positions=group_positions(cur,scope);nodes=tree_nodes(names,scope==TREE);levels={}
        for key in sorted(incoming,key=lambda item:(incoming[item],item)):levels.setdefault(parent_key(key,scope),[]).append(key)
        for parent,keys in levels.items():
            existing=order_group_keys(siblings_of(nodes,parent),positions)
            write_group_keys(cur,scope,existing+[key for key in keys if key not in existing],positions)
