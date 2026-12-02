import json,re,threading
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db as _common_db
KINDS=("note","command","finding","profile","project","report","chain","loot")
LINKED_KINDS=("project","report","chain","loot")
NATIVE_KINDS=("note","command","finding","profile")
WORKSPACE_KINDS=("profile","project","loot")
KIND_LABELS={"note":"Notes","command":"Commands","finding":"Findings","profile":"Profiles","project":"Projects","report":"Reports","chain":"Chains","loot":"Loot"}
MATCHES=("any","all")
ALL_WORKSPACES="*"
LABEL_MAX=60
TAGS_PER_ITEM=50
DESCRIPTION_MAX=300
ITEMS_MAX=2000
REFS_MAX=20000
PROFILE_TAG_PATH="overview.tags"
NOTE_COMMAND_PREFIX="note:"
COLOR_PATTERN=re.compile(r"^#[0-9a-fA-F]{6}$")
TAGS_TABLE_SQL="CREATE TABLE IF NOT EXISTS Tags(id INTEGER PRIMARY KEY AUTOINCREMENT,key TEXT NOT NULL UNIQUE,label TEXT NOT NULL,color TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL)"
LINKS_TABLE_SQL="CREATE TABLE IF NOT EXISTS TagLinks(tag_id INTEGER NOT NULL,kind TEXT NOT NULL,ref TEXT NOT NULL,workspace_id TEXT NOT NULL DEFAULT '',linked_at TEXT NOT NULL,PRIMARY KEY(tag_id,kind,ref))"
LINKS_INDEX_SQL="CREATE INDEX IF NOT EXISTS idx_taglinks_ref ON TagLinks(kind,ref)"
SCHEMA_STATEMENTS=(TAGS_TABLE_SQL,LINKS_TABLE_SQL,LINKS_INDEX_SQL)
NOTE_COMMAND_READ_ONLY="This command lives in a note: change its tags in the note."
_LOCK=threading.RLock()
_COLORS_DONE=set()
def _now():return datetime.now(timezone.utc).isoformat()
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def label(value):
    text=re.sub(r"[,;\r\n\t\x00-\x1f\x7f]+"," ",str(value if value is not None else ""))
    text=re.sub(r"\s+"," ",text).strip().lstrip("#").strip()
    return text[:LABEL_MAX].strip()
def key_of(value):return label(value).lower()
def clean_list(values,limit=TAGS_PER_ITEM):
    if values is None:return []
    if isinstance(values,str):values=re.split(r"[,;\r\n]+",values)
    if not isinstance(values,(list,tuple,set)):values=[values]
    out=[];seen=set()
    for value in values:
        text=label(value)
        if not text or text.lower() in seen:continue
        seen.add(text.lower());out.append(text)
        if len(out)>=limit:break
    return out
def _kind(kind):
    value=_text(kind).lower()
    if value not in KINDS:raise ValueError("Unknown kind. Use "+", ".join(KINDS)+".")
    return value
def _kinds(kinds):
    if kinds in (None,"",[]):return list(KINDS)
    if isinstance(kinds,str):kinds=[part for part in re.split(r"[,\s]+",kinds) if part]
    out=[]
    for kind in kinds:
        value=_kind(kind)
        if value not in out:out.append(value)
    return out
def _match(match):
    value=_text(match).lower() or "any"
    if value not in MATCHES:raise ValueError("match must be any or all.")
    return value
def _refs(refs):
    if refs is None:return []
    if not isinstance(refs,(list,tuple,set)):refs=[refs]
    out=[];seen=set()
    for ref in refs:
        text=_text(ref)
        if not text or text in seen:continue
        seen.add(text);out.append(text)
        if len(out)>=REFS_MAX:break
    return out
def _workspaces():
    from Cores import target_profiles as _target_profiles
    return _target_profiles
def active_workspace():
    try:return _text(_workspaces().active_profile_id())
    except Exception:return ""
def workspace_ids():
    try:return [_text(item.get("id")) for item in _workspaces().list_profiles() if isinstance(item,dict) and _text(item.get("id"))]
    except Exception:return []
def _workspace(workspace_id):
    if workspace_id==ALL_WORKSPACES:return ALL_WORKSPACES
    return _text(workspace_id) or active_workspace()
@contextmanager
def _connection(immediate=False):
    with _common_db.connection(_common_db.db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        for statement in SCHEMA_STATEMENTS:con.execute(statement)
        if immediate:
            con.commit()
            con.execute("BEGIN IMMEDIATE")
        yield con
def _settings():
    from Cores.Services import settings_service as _settings_service
    return _settings_service
def _ensure_colors():
    marker=_common_db.db_path()
    if marker in _COLORS_DONE:return
    settings=_settings()
    if settings.tags_colors_imported():
        _COLORS_DONE.add(marker);return
    legacy=settings.legacy_tag_colors()
    with _LOCK,_connection() as con:
        cur=con.cursor()
        for entry in legacy.values():
            row=_ensure_tag(cur,entry["tag"])
            if row and not row["color"]:cur.execute("UPDATE Tags SET color=?,updated_at=? WHERE id=?",(entry["color"],_now(),row["id"]))
    settings.mark_tags_colors_imported()
    _COLORS_DONE.add(marker)
def _vocabulary(cur):
    out={}
    for row in cur.execute("SELECT id,key,label,color,description FROM Tags").fetchall():
        out[row[1]]={"id":int(row[0]),"key":row[1],"label":row[2],"color":row[3] or "","description":row[4] or ""}
    return out
def _tag_row(cur,key):
    row=cur.execute("SELECT id,key,label,color,description FROM Tags WHERE key=?",(key,)).fetchone()
    return {"id":int(row[0]),"key":row[1],"label":row[2],"color":row[3] or "","description":row[4] or ""} if row else None
def _ensure_tag(cur,text):
    name=label(text)
    if not name:return None
    found=_tag_row(cur,name.lower())
    if found:return found
    now=_now()
    cur.execute("INSERT INTO Tags(key,label,color,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",(name.lower(),name,"","",now,now))
    return _tag_row(cur,name.lower())
def _canonical(cur,labels):
    out=[]
    for text in clean_list(labels):
        row=_ensure_tag(cur,text)
        out.append(row["label"] if row else text)
    return clean_list(out)
def _safe_rows(cur,sql,args=()):
    try:return cur.execute(sql,args).fetchall()
    except Exception:return []
def _row(kind,ref,title,subtitle,tags,archived,opener,workspace_id="",read_only=False):
    out={"kind":kind,"ref":ref,"title":title,"subtitle":subtitle,"tags":tags,"archived":bool(archived),"open":opener,"workspace_id":workspace_id}
    if read_only:out["read_only"]=True
    return out
def _link_map(cur):
    out={}
    for kind,ref,text in _safe_rows(cur,"SELECT l.kind,l.ref,t.label FROM TagLinks l JOIN Tags t ON t.id=l.tag_id ORDER BY t.label COLLATE NOCASE"):
        out.setdefault((kind,ref),[]).append(text)
    return out
def _scan_notes(cur,workspace,links):
    return [_row("note",str(r[0]),_text(r[1]) or "Untitled note",_text(r[2]),clean_list(r[3]),r[4],{"id":int(r[0])}) for r in _safe_rows(cur,"SELECT id,note_name,group_name,tags,archived_at FROM Notes")]
def _scan_commands(cur,workspace,links):
    out=[_row("command",str(r[0]),_text(r[1]) or "Unlinked",(" / ".join(part for part in (_text(r[2]),_text(r[3])) if part)),clean_list(r[4]),r[5],{"id":int(r[0]),"src":"CommandsNotes"}) for r in _safe_rows(cur,"SELECT id,note_name,category,sub_category,tags,archived_at FROM CommandsNotes")]
    for r in _safe_rows(cur,"SELECT c.id,c.cmd_note_title,c.note_name,c.tags,c.archived_at,n.archived_at FROM Commands c LEFT JOIN Notes n ON n.id=c.note_id"):
        out.append(_row("command",NOTE_COMMAND_PREFIX+str(r[0]),_text(r[1]) or _text(r[2]) or "Command",("In note "+_text(r[2])) if _text(r[2]) else "In a note",clean_list(r[3]),r[4] or r[5],{"id":int(r[0]),"src":"Commands"},read_only=True))
    return out
def _finding_tags(data):
    try:parsed=json.loads(data or "{}")
    except Exception:return []
    return clean_list(parsed.get("tags")) if isinstance(parsed,dict) else []
def _scan_findings(cur,workspace,links):
    return [_row("finding",str(r[0]),_text(r[1]) or "Untitled finding",(_text(r[5]) or "Report")+" | "+(_text(r[2]) or "info"),_finding_tags(r[3]),r[6],{"id":int(r[0]),"report_id":int(r[4])}) for r in _safe_rows(cur,"SELECT f.id,f.title,f.severity,f.data,r.id,r.title,r.archived_at FROM ReportFindings f JOIN Reports r ON r.id=f.report_id")]
def profile_tags(row):
    profile=row.get("profile") if isinstance(row,dict) and isinstance(row.get("profile"),dict) else {}
    fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
    stored=fields.get(PROFILE_TAG_PATH)
    entries=stored if isinstance(stored,list) else [stored] if isinstance(stored,dict) else []
    return clean_list([entry.get("value") for entry in entries if isinstance(entry,dict)])
def _profile_rows(workspace_id):
    from Cores import doc_store as _doc_store
    try:data=_doc_store.read_json(_workspaces().profile_targets_json_path(workspace_id),[])
    except Exception:return []
    return [row for row in data if isinstance(row,dict) and _text(row.get("id"))] if isinstance(data,list) else []
def _scan_profiles(cur,workspace,links):
    out=[]
    for workspace_id in (workspace_ids() if workspace==ALL_WORKSPACES else [workspace]):
        for row in _profile_rows(workspace_id):
            out.append(_row("profile",_text(row.get("id")),_text(row.get("name")) or "Profile",_text(row.get("kind")),profile_tags(row),row.get("archived") or row.get("archived_at"),{"id":_text(row.get("id")),"workspace_id":workspace_id},workspace_id))
    return out
def _in_workspace(workspace,value):return workspace==ALL_WORKSPACES or _text(value)==workspace
def _scan_projects(cur,workspace,links):
    return [_row("project",r[1],_text(r[2]) or "Project",_text(r[3]),links.get(("project",r[1]),[]),r[5],{"id":int(r[0]),"uid":r[1]},_text(r[4])) for r in _safe_rows(cur,"SELECT id,uid,name,client,workspace_id,archived_at FROM Projects") if _in_workspace(workspace,r[4])]
def _scan_reports(cur,workspace,links):
    return [_row("report",r[1],_text(r[2]) or "Untitled report",_text(r[3]),links.get(("report",r[1]),[]),r[4],{"id":int(r[0]),"uid":r[1]}) for r in _safe_rows(cur,"SELECT id,uid,title,status,archived_at FROM Reports")]
def _scan_chains(cur,workspace,links):
    return [_row("chain",str(r[0]),_text(r[1]) or "Chain",("/"+_text(r[2])) if _text(r[2]) else "",links.get(("chain",str(r[0])),[]),r[3],{"id":int(r[0])}) for r in _safe_rows(cur,"SELECT id,name,caller,archived_at FROM Playbooks")]
def _target_names(workspace_id):return {_text(row.get("id")):_text(row.get("name")) for row in _profile_rows(workspace_id)}
def _scan_loot(cur,workspace,links):
    names={};out=[]
    for r in _safe_rows(cur,"SELECT id,profile_id,target_id,kind,username,hash_type FROM TargetLoot"):
        if not _in_workspace(workspace,r[1]):continue
        if r[1] not in names:names[r[1]]=_target_names(r[1])
        title=" ".join(part for part in (_text(r[4]) or "(no user)",_text(r[3]),_text(r[5])) if part)
        out.append(_row("loot",str(r[0]),title,names[r[1]].get(_text(r[2]),""),links.get(("loot",str(r[0])),[]),False,{"id":int(r[0]),"target_id":_text(r[2])},_text(r[1])))
    return out
_SCANNERS={"note":_scan_notes,"command":_scan_commands,"finding":_scan_findings,"profile":_scan_profiles,"project":_scan_projects,"report":_scan_reports,"chain":_scan_chains,"loot":_scan_loot}
def _scan(cur,kinds,workspace):
    links=_link_map(cur)
    out=[]
    for kind in kinds:out.extend(_SCANNERS[kind](cur,workspace,links))
    return out
def catalog(kinds=None,workspace_id=None):
    chosen=_kinds(kinds);workspace=_workspace(workspace_id)
    _ensure_colors()
    with _connection() as con:
        cur=con.cursor()
        vocabulary=_vocabulary(cur)
        rows=_scan(cur,chosen,workspace)
    out={}
    for key,entry in vocabulary.items():out[key]={"key":key,"tag":entry["label"],"color":entry["color"],"description":entry["description"],"counts":{kind:0 for kind in chosen},"total":0}
    for row in rows:
        for text in row["tags"]:
            key=text.lower()
            entry=out.setdefault(key,{"key":key,"tag":text,"color":"","description":"","counts":{kind:0 for kind in chosen},"total":0})
            entry["counts"][row["kind"]]+=1
            entry["total"]+=1
    return sorted(out.values(),key=lambda entry:(-entry["total"],entry["tag"].lower()))
def colors():
    _ensure_colors()
    with _connection() as con:return {key:entry["color"] for key,entry in _vocabulary(con.cursor()).items() if entry["color"]}
def tags_of(kind,refs,workspace_id=None):
    chosen=_kind(kind);wanted=set(_refs(refs))
    if not wanted:return {}
    with _connection() as con:rows=_scan(con.cursor(),[chosen],_workspace(workspace_id))
    return {row["ref"]:row["tags"] for row in rows if row["ref"] in wanted}
def items(tags,kinds=None,match="any",workspace_id=None,include_archived=False,limit=ITEMS_MAX):
    keys={text.lower() for text in clean_list(tags)}
    if not keys:return []
    chosen=_kinds(kinds);how=_match(match)
    with _connection() as con:rows=_scan(con.cursor(),chosen,_workspace(workspace_id))
    out=[]
    for row in rows:
        if row["archived"] and not include_archived:continue
        have={text.lower() for text in row["tags"]}
        if (keys<=have) if how=="all" else (keys&have):out.append(row)
    out.sort(key=lambda row:(KINDS.index(row["kind"]),row["title"].lower(),row["ref"]))
    try:cap=max(1,min(ITEMS_MAX,int(limit)))
    except (TypeError,ValueError):cap=ITEMS_MAX
    return out[:cap]
def preview(tags):
    rows=items(tags,None,"any",ALL_WORKSPACES,True,ITEMS_MAX)
    counts={kind:0 for kind in KINDS}
    for row in rows:counts[row["kind"]]+=1
    return {"tags":clean_list(tags),"counts":counts,"total":len(rows)}
def _note_exists(cur,ref):
    try:return cur.execute("SELECT 1 FROM Notes WHERE id=?",(int(ref),)).fetchone() is not None
    except (TypeError,ValueError):return False
def _int_ref(ref,message):
    try:return int(_text(ref))
    except (TypeError,ValueError):raise ValueError(message) from None
def _set_note(cur,ref,labels):
    note_id=_int_ref(ref,"Note not found.")
    cur.execute("UPDATE Notes SET tags=?,updated_at=? WHERE id=?",(",".join(labels),_now(),note_id))
    if cur.rowcount<1:raise ValueError("Note not found.")
def _set_command(cur,ref,labels):
    if _text(ref).startswith(NOTE_COMMAND_PREFIX):raise ValueError(NOTE_COMMAND_READ_ONLY)
    command_id=_int_ref(ref,"Command not found.")
    cur.execute("UPDATE CommandsNotes SET tags=?,updated_at=? WHERE id=?",(",".join(labels),_now(),command_id))
    if cur.rowcount<1:raise ValueError("Command not found.")
def _link_owner(cur,kind,ref):
    if kind=="project":
        row=cur.execute("SELECT workspace_id FROM Projects WHERE uid=?",(ref,)).fetchone()
        if not row:raise ValueError("Project not found.")
        return _text(row[0])
    if kind=="report":
        if not cur.execute("SELECT 1 FROM Reports WHERE uid=?",(ref,)).fetchone():raise ValueError("Report not found.")
        return ""
    if kind=="chain":
        if not cur.execute("SELECT 1 FROM Playbooks WHERE id=?",(_int_ref(ref,"Chain not found."),)).fetchone():raise ValueError("Chain not found.")
        return ""
    row=cur.execute("SELECT profile_id FROM TargetLoot WHERE id=?",(_int_ref(ref,"Loot item not found."),)).fetchone()
    if not row:raise ValueError("Loot item not found.")
    return _text(row[0])
def _write_links(cur,kind,ref,labels,workspace_id):
    cur.execute("DELETE FROM TagLinks WHERE kind=? AND ref=?",(kind,ref))
    now=_now()
    for text in labels:
        row=_ensure_tag(cur,text)
        if row:cur.execute("INSERT OR IGNORE INTO TagLinks(tag_id,kind,ref,workspace_id,linked_at) VALUES(?,?,?,?,?)",(row["id"],kind,ref,workspace_id,now))
def _change_profile_tags(work,labels):
    from Cores.Services.profiles import model as _profile_model
    profile=_profile_model.ensure_profile(work)
    stored=profile["fields"].get(PROFILE_TAG_PATH)
    entries=stored if isinstance(stored,list) else [stored] if isinstance(stored,dict) else []
    wanted=set(labels)
    drop=[entry.get("id") for entry in entries if isinstance(entry,dict) and entry.get("value") not in wanted]
    if drop:_profile_model.remove_values(work,PROFILE_TAG_PATH,drop)
    have={entry.get("value") for entry in entries if isinstance(entry,dict) and entry.get("value") in wanted}
    missing=[text for text in labels if text not in have]
    if missing:
        result=_profile_model.add_values(work,PROFILE_TAG_PATH,missing,"manual")
        if result["invalid"]:raise ValueError(result["invalid"][0]["error"])
    return labels
def _profile_store(workspace_id):
    from Cores.Services import targets_service as _targets_service
    return _targets_service.Store(workspace_id)
def _set_profile(ref,labels,workspace_id):
    store=_profile_store(workspace_id)
    ok,message,_result=store.mutate(ref,lambda work:_change_profile_tags(work,labels),source="manual")
    if not ok:raise ValueError("Profile not found." if message=="Not found" else message)
def set_tags(kind,ref,tags,workspace_id=""):
    chosen=_kind(kind);ref=_text(ref)
    if not ref:raise ValueError("Name the item to tag.")
    if isinstance(tags,(list,tuple)) and len(tags)>TAGS_PER_ITEM:raise ValueError(f"An item holds at most {TAGS_PER_ITEM} tags.")
    _ensure_colors()
    with _LOCK:
        with _connection(immediate=True) as con:
            cur=con.cursor()
            labels=_canonical(cur,tags)
            if chosen=="note":_set_note(cur,ref,labels)
            elif chosen=="command":_set_command(cur,ref,labels)
            elif chosen in LINKED_KINDS:_write_links(cur,chosen,ref,labels,_link_owner(cur,chosen,ref))
            elif chosen=="finding":_int_ref(ref,"Finding not found.")
        if chosen=="finding":
            from Cores.Services import reports_service as _reports_service
            _reports_service.update_finding(int(ref),{"tags":labels})
        elif chosen=="profile":_set_profile(ref,labels,_workspace(workspace_id) if workspace_id!=ALL_WORKSPACES else active_workspace())
    return {"kind":chosen,"ref":ref,"tags":labels}
def _replace(labels,mode,old_keys,new_label):
    out=[]
    for text in labels:
        if text.lower() in old_keys:
            if mode!="delete" and new_label:out.append(new_label)
        else:out.append(text)
    return clean_list(out)
def _change_findings(cur,mode,old_keys,new_label):
    changed=0;now=_now()
    for finding_id,data in _safe_rows(cur,"SELECT id,data FROM ReportFindings"):
        try:parsed=json.loads(data or "{}")
        except Exception:continue
        if not isinstance(parsed,dict) or not isinstance(parsed.get("tags"),list):continue
        current=[str(text) for text in parsed["tags"] if isinstance(text,str)]
        if not any(key_of(text) in old_keys for text in current):continue
        parsed["tags"]=_replace(current,mode,old_keys,new_label)
        cur.execute("UPDATE ReportFindings SET data=?,updated_at=? WHERE id=?",(json.dumps(parsed,ensure_ascii=False,separators=(",",":")),now,finding_id))
        changed+=1
    return changed
def _change_links(cur,mode,old_keys,new_label):
    vocabulary=_vocabulary(cur)
    old_rows=[vocabulary[key] for key in vocabulary if key in old_keys]
    counts={kind:0 for kind in LINKED_KINDS}
    now=_now()
    target=None
    if mode!="delete":
        new_key=new_label.lower()
        target=vocabulary.get(new_key)
        donor=next((row for row in old_rows if row["color"]),None)
        described=next((row for row in old_rows if row["description"]),None)
        if target:
            cur.execute("UPDATE Tags SET label=?,color=?,description=?,updated_at=? WHERE id=?",(new_label,target["color"] or (donor["color"] if donor else ""),target["description"] or (described["description"] if described else ""),now,target["id"]))
        else:
            cur.execute("INSERT INTO Tags(key,label,color,description,created_at,updated_at) VALUES(?,?,?,?,?,?)",(new_key,new_label,donor["color"] if donor else "",described["description"] if described else "",now,now))
            target=_tag_row(cur,new_key)
    moving=[row["id"] for row in old_rows if not target or row["id"]!=target["id"]]
    if not moving:return counts
    marks=",".join("?"*len(moving))
    touched=set(cur.execute(f"SELECT kind,ref FROM TagLinks WHERE tag_id IN ({marks})",moving).fetchall())
    for kind,_ref in touched:
        if kind in counts:counts[kind]+=1
    if target:cur.execute(f"INSERT OR IGNORE INTO TagLinks(tag_id,kind,ref,workspace_id,linked_at) SELECT ?,kind,ref,workspace_id,linked_at FROM TagLinks WHERE tag_id IN ({marks})",[target["id"]]+moving)
    cur.execute(f"DELETE FROM TagLinks WHERE tag_id IN ({marks})",moving)
    cur.execute(f"DELETE FROM Tags WHERE id IN ({marks})",moving)
    return counts
def _change_profiles(mode,old_keys,new_label):
    changed=0;failed=0
    for workspace_id in workspace_ids():
        hits=[_text(row.get("id")) for row in _profile_rows(workspace_id) if any(text.lower() in old_keys for text in profile_tags(row))]
        if not hits:continue
        store=_profile_store(workspace_id)
        for target_id in hits:
            ok,_message,_result=store.mutate(target_id,lambda work:_change_profile_tags(work,_replace(profile_tags(work),mode,old_keys,new_label)),source="manual")
            if ok:changed+=1
            else:failed+=1
    return changed,failed
def _change(mode,tags,new_tag="",include_linked=True):
    old=clean_list(tags,REFS_MAX)
    old_keys={text.lower() for text in old}
    if not old_keys:raise ValueError("Select at least one tag.")
    new_label=label(new_tag) if mode!="delete" else ""
    if mode!="delete" and not new_label:raise ValueError("New tag name is required.")
    _ensure_colors()
    with _LOCK:
        with _connection(immediate=True) as con:
            cur=con.cursor()
            legacy=_settings().TagManager().change_cursor(cur,mode,old_keys,new_label,bool(include_linked))
            findings=_change_findings(cur,mode,old_keys,new_label)
            links=_change_links(cur,mode,old_keys,new_label)
        profiles,failed=_change_profiles(mode,old_keys,new_label)
    counts={"note":legacy["note_tags"],"command":legacy["commands_notes"]+legacy["linked"],"finding":findings,"profile":profiles}
    counts.update(links)
    out={"mode":mode,"tags":old,"new_tag":new_label,"counts":counts,"total":sum(counts.values()),"note_cards":legacy["notes"],"profiles_failed":failed}
    out.update(legacy)
    return out
def rename(tag,new_tag,include_linked=True):
    old=clean_list(tag if isinstance(tag,(list,tuple)) else [tag])
    if len(old)!=1:raise ValueError("Select exactly one tag to rename.")
    if label(new_tag)==old[0]:raise ValueError("New tag matches the old tag.")
    return _change("rename",old,new_tag,include_linked)
def merge(tags,new_tag,include_linked=True):
    if len(clean_list(tags,REFS_MAX))<2:raise ValueError("Select two or more tags to merge.")
    return _change("merge",tags,new_tag,include_linked)
def delete(tags,include_linked=True):
    return _change("delete",tags if isinstance(tags,(list,tuple)) else [tags],"",include_linked)
def set_color(tag,color):
    name=label(tag)
    if not name:raise ValueError("Tag is required.")
    value=_text(color)
    if value and not COLOR_PATTERN.match(value):raise ValueError("Color must be a hex value like #3b82f6.")
    _ensure_colors()
    with _LOCK,_connection() as con:
        cur=con.cursor()
        row=_ensure_tag(cur,name)
        cur.execute("UPDATE Tags SET color=?,updated_at=? WHERE id=?",(value,_now(),row["id"]))
        return {"tag":row["label"],"color":value}
def set_description(tag,description):
    name=label(tag)
    if not name:raise ValueError("Tag is required.")
    text=re.sub(r"\s+"," ",_text(description))[:DESCRIPTION_MAX]
    _ensure_colors()
    with _LOCK,_connection() as con:
        cur=con.cursor()
        row=_ensure_tag(cur,name)
        cur.execute("UPDATE Tags SET description=?,updated_at=? WHERE id=?",(text,_now(),row["id"]))
        return {"tag":row["label"],"description":text}
def export_links(kind,refs):
    chosen=_kind(kind)
    found=tags_of(chosen,refs,ALL_WORKSPACES)
    used={text.lower() for labels in found.values() for text in labels}
    with _connection() as con:vocabulary=_vocabulary(con.cursor())
    return {"kind":chosen,"tags":[{"tag":vocabulary[key]["label"],"color":vocabulary[key]["color"],"description":vocabulary[key]["description"]} for key in sorted(used) if key in vocabulary],"links":{ref:labels for ref,labels in found.items() if labels}}
def import_links(kind,mapping,data):
    chosen=_kind(kind)
    data=data if isinstance(data,dict) else {}
    links=data.get("links") if isinstance(data.get("links"),dict) else {}
    mapping=mapping if isinstance(mapping,dict) else None
    plan={}
    for old_ref,labels in links.items():
        new_ref=_text(mapping.get(old_ref) if mapping is not None else old_ref)
        if new_ref:plan[new_ref]=clean_list(labels)
    with _LOCK:
        with _connection(immediate=True) as con:
            cur=con.cursor()
            for entry in data.get("tags") if isinstance(data.get("tags"),list) else []:
                if not isinstance(entry,dict):continue
                row=_ensure_tag(cur,entry.get("tag"))
                if not row:continue
                color=_text(entry.get("color"))
                if not row["color"] and COLOR_PATTERN.match(color):cur.execute("UPDATE Tags SET color=? WHERE id=?",(color,row["id"]))
                if not row["description"] and _text(entry.get("description")):cur.execute("UPDATE Tags SET description=? WHERE id=?",(_text(entry.get("description"))[:DESCRIPTION_MAX],row["id"]))
    current=tags_of(chosen,list(plan),ALL_WORKSPACES) if plan else {}
    done=0;skipped=0
    for ref,labels in plan.items():
        if ref not in current:
            skipped+=1;continue
        merged=clean_list(current[ref]+labels)
        if merged==current[ref]:continue
        try:
            set_tags(chosen,ref,merged,_owner_workspace(chosen,ref))
            done+=1
        except ValueError:skipped+=1
    return {"linked":done,"skipped":skipped}
def _owner_workspace(kind,ref):
    if kind!="profile":return ""
    for workspace_id in workspace_ids():
        if any(_text(row.get("id"))==ref for row in _profile_rows(workspace_id)):return workspace_id
    return ""
def drop_links(kind,ref):
    chosen=_kind(kind)
    with _LOCK,_connection() as con:
        cur=con.cursor()
        cur.execute("DELETE FROM TagLinks WHERE kind=? AND ref=?",(chosen,_text(ref)))
        return cur.rowcount
def _existing_refs(cur,kind):
    if kind=="project":return {r[0] for r in _safe_rows(cur,"SELECT uid FROM Projects")}
    if kind=="report":return {r[0] for r in _safe_rows(cur,"SELECT uid FROM Reports")}
    if kind=="chain":return {str(r[0]) for r in _safe_rows(cur,"SELECT id FROM Playbooks")}
    return {str(r[0]) for r in _safe_rows(cur,"SELECT id FROM TargetLoot")}
def prune():
    removed=0
    with _LOCK,_connection() as con:
        cur=con.cursor()
        existing={kind:_existing_refs(cur,kind) for kind in LINKED_KINDS}
        for kind,ref in cur.execute("SELECT DISTINCT kind,ref FROM TagLinks").fetchall():
            if kind in existing and ref in existing[kind]:continue
            cur.execute("DELETE FROM TagLinks WHERE kind=? AND ref=?",(kind,ref))
            removed+=cur.rowcount
    return {"removed":removed}
def import_legacy_colors(mapping):
    added=0;skipped=0
    entries=mapping if isinstance(mapping,dict) else {}
    _ensure_colors()
    with _LOCK,_connection() as con:
        cur=con.cursor()
        for key,value in entries.items():
            entry=value if isinstance(value,dict) else {"tag":key,"color":value}
            color=_text(entry.get("color"))
            name=label(entry.get("tag") or key)
            if not name or not COLOR_PATTERN.match(color):
                skipped+=1;continue
            row=_ensure_tag(cur,name)
            if row["color"]:
                skipped+=1;continue
            cur.execute("UPDATE Tags SET color=?,updated_at=? WHERE id=?",(color,_now(),row["id"]))
            added+=1
    return {"added":added,"skipped":skipped}
