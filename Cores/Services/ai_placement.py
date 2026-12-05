import re,threading,time
from Cores.Services import ai_service as _ai
BATCH_SECONDS=900
BATCH_MAX=200
OWNERS_MAX=200
LISTED_MAX=20
NAME_MAX=120
UNGROUPED="(no category)"
CATEGORY_MEANINGS=(
    ("activedirectory","ad","adds"),
    ("web","webapp","webapps","webapplication","webapplications","webapplicationsecurity","websecurity","webhacking","webpentest"),
    ("privilegeescalation","privesc","privilegeesc","localprivilegeescalation"),
    ("reconnaissance","recon"),
    ("enumeration","enum"),
    ("windows","win","microsoftwindows"),
    ("linux","gnulinux"),
    ("macos","osx","macosx"),
    ("network","networking","networks"),
    ("wireless","wifi","wlan"),
    ("exploitation","exploit","exploits"),
    ("postexploitation","postexploit","postex"),
    ("lateralmovement","lateral"),
    ("passwordattacks","passwords","passwordattack"),
    ("bruteforce","bruteforcing"),
    ("sqlinjection","sqli"),
    ("crosssitescripting","xss"),
    ("commandinjection","cmdi","oscommandinjection"),
    ("reverseshells","reverseshell","revshell","revshells"),
    ("filetransfers","filetransfer"),
    ("kubernetes","k8s"),
    ("cheatsheets","cheatsheet"),
    ("pivoting","pivot","tunneling","tunnelling"),
)
_MEANING_OF={alias:names[0] for names in CATEGORY_MEANINGS for alias in names}
_batches={}
_lock=threading.Lock()
def _now():return time.monotonic()
def clean(value):return " ".join(str(value if value is not None else "").split())
def split_path(value):return [part for part in (clean(piece) for piece in str(value or "").split("/")) if part]
def _folded(parts):return [part.casefold() for part in parts]
def meaning_key(name):
    compact=re.sub(r"[^\w+#]|_","",clean(name).casefold())
    if not compact:return clean(name).casefold()
    if compact in _MEANING_OF:return _MEANING_OF[compact]
    if len(compact)>3 and compact.endswith("s") and not compact.endswith("ss"):
        single=compact[:-1]
        return _MEANING_OF.get(single,single)
    return compact
def match_name(name,existing):
    wanted=clean(name)
    names=[entry for entry in existing if entry]
    if wanted in names:return wanted
    same_case=next((entry for entry in names if entry.casefold()==wanted.casefold()),None)
    if same_case:return same_case
    key=meaning_key(wanted)
    return next((entry for entry in names if meaning_key(entry)==key),None)
def _unique(names):
    seen=set();out=[]
    for name in names:
        if name and name.casefold() not in seen:
            seen.add(name.casefold());out.append(name)
    return out
def note_groups():
    from Cores.Services import notes_service as _notes
    declared=_notes._load_notes_meta().get("groups",[])
    return _unique([clean(group) for group in declared]+[clean(note["group_name"]) for note in _notes._load_notes(_notes._db_path())])
def _nested():
    from Cores.Services import notes_service as _notes
    try:return bool(_notes.sidebar_prefs().get("nested",True))
    except Exception:return True
def match_path(parts,groups):
    paths=[split_path(group) for group in groups]
    chosen=[]
    for part in parts:
        depth=len(chosen)
        prefix=_folded(chosen)
        level=_unique([path[depth] for path in paths if len(path)>depth and _folded(path[:depth])==prefix])
        chosen.append(match_name(part,level) or part)
    return chosen
def _stored_spelling(parts,groups):
    return next((group for group in groups if _folded(split_path(group))==_folded(parts)),"/".join(parts))
def _requested_path(group,category,sub_category):
    group_parts=split_path(group);category_parts=split_path(category);sub_parts=split_path(sub_category)
    if category_parts:
        if group_parts and _folded(group_parts) not in (_folded(category_parts),_folded(category_parts+sub_parts)):raise ValueError("group and category name different places. Pass category and sub_category, or group, not both.")
        return category_parts+sub_parts
    if sub_parts and not group_parts:raise ValueError("sub_category needs a category above it.")
    return group_parts+sub_parts
def place_note(group="",category="",sub_category="",can_read=True):
    wanted=_requested_path(group,category,sub_category)
    if any(len(part)>NAME_MAX for part in wanted):raise ValueError(f"A category name can have at most {NAME_MAX} characters.")
    if not wanted:return {"group":"","category":"","sub_category":""}
    groups=note_groups() if can_read else []
    raw=clean(group)
    if raw and not split_path(category) and not split_path(sub_category):
        same=next((name for name in groups if name.casefold()==raw.casefold()),None)
        if same:return _placed(split_path(same),same,wanted,False)
        if not _nested():return _placed([raw],raw,[raw],True)
    parts=match_path(wanted,groups)
    known=any(_folded(split_path(entry))[:1]==_folded(parts[:1]) for entry in groups)
    return _placed(parts,_stored_spelling(parts,groups),wanted,not known)
def _placed(parts,stored,wanted,is_new):
    out={"group":stored,"category":parts[0],"sub_category":"/".join(parts[1:]),"new_category":is_new}
    if list(wanted)!=list(parts):out["asked"]="/".join(wanted)
    return out
def existing_note_category(name):
    parts=split_path(name)
    groups=note_groups()
    chosen=match_path(parts,groups)
    found=bool(parts) and any(_folded(split_path(group)[:len(chosen)])==_folded(chosen) for group in groups)
    return "/".join(chosen) if found else ""
def command_categories():
    from Cores.Services import commands_service as _commands
    _path,rows=_commands._load_cmds()
    out={}
    for row in rows:
        subs=out.setdefault(clean(row.get("category")),[])
        if clean(row.get("sub")) not in subs:subs.append(clean(row.get("sub")))
    return out
def place_command(category,sub_category,can_read=True,can_read_notes=False):
    wanted_category=clean(category);wanted_sub=clean(sub_category)
    if wanted_category and not wanted_sub and "/" in wanted_category:
        parts=split_path(wanted_category)
        wanted_category,wanted_sub=(parts[0] if parts else ""),"/".join(parts[1:])
    if len(wanted_category)>NAME_MAX or len(wanted_sub)>NAME_MAX:raise ValueError(f"A category name can have at most {NAME_MAX} characters.")
    known=command_categories() if can_read else {}
    found=match_name(wanted_category,list(known)) if wanted_category else None
    chosen=found
    if not chosen and wanted_category and can_read_notes:chosen=match_name(wanted_category,_unique([path[0] for path in map(split_path,note_groups()) if path]))
    chosen=chosen or wanted_category
    sub=(match_name(wanted_sub,known.get(found,[])) if found and wanted_sub else None) or wanted_sub
    out={"category":chosen,"sub_category":sub,"new_category":not found}
    if (chosen,sub)!=(wanted_category,wanted_sub):out["asked"]=wanted_category+("/"+wanted_sub if wanted_sub else "")
    return out
def start_batch():
    with _lock:_batches.pop(_ai.client_owner(),None)
def _recent(owner):
    entries=[entry for entry in _batches.get(owner,[]) if _now()-entry["time"]<=BATCH_SECONDS]
    if not entries:_batches.pop(owner,None)
    return entries
def _archived_by_kind():
    from Cores.Services import archive_service as _archive
    return {"note":_archive.archived_note_ids(),"command":{identifier for _table,identifier in _archive.archived_ids("commands")}}
def _scattered(entries):
    try:archived=_archived_by_kind()
    except Exception:return None
    entries=[entry for entry in entries if entry["id"] not in archived.get(entry["kind"],set())]
    tops={}
    for entry in entries:tops.setdefault(meaning_key(entry["category"]) if entry["category"] else "",entry["category"] or UNGROUPED)
    if len(tops)<2:return None
    return {"categories":list(tops.values()),"items":[{"kind":entry["kind"],"id":entry["id"],"name":entry["name"],"category":entry["category"] or UNGROUPED} for entry in entries[-LISTED_MAX:]],
        "fix":"These items were made in one batch but lie in several top level categories. Keep one category, use sub categories below it and move the rest with notes_move or commands_update, unless the operator asked for separate categories."}
def record(kind,item_id,name,placement):
    owner=_ai.client_owner()
    with _lock:
        entries=[entry for entry in _recent(owner) if (entry["kind"],entry["id"])!=(kind,item_id)]
        entries.append({"time":_now(),"kind":kind,"id":item_id,"name":clean(name)[:200],"category":clean(placement.get("category"))})
        _batches.pop(owner,None)
        _batches[owner]=entries[-BATCH_MAX:]
        while len(_batches)>OWNERS_MAX:_batches.pop(next(iter(_batches)))
        return _report(placement,_scattered(_batches[owner]))
def moved(kind,item_id,placement):
    with _lock:
        entries=_recent(_ai.client_owner())
        hit=next((entry for entry in entries if (entry["kind"],entry["id"])==(kind,item_id)),None)
        if hit:hit["category"]=clean(placement.get("category"))
        return _report(placement,_scattered(entries) if hit else None)
def _report(placement,scattered):
    out=dict(placement)
    if not out.get("category"):out["note"]="No category was given, so this is not in any category. Pass category (and sub_category) to keep related items together."
    if scattered:out["scattered"]=scattered
    return out
