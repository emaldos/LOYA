import csv,html,io,re,threading
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db
from Cores import recycle_bin as _recycle_bin
from Cores import target_profiles as _profiles
from Cores.Services import hash_identify as _hash_identify
KINDS=("password","hash","token","key","username","other")
KIND_LABELS={"password":"Password","hash":"Hash","token":"Token","key":"Key","username":"Username","other":"Other"}
USERNAME_MAX=512
SECRET_MAX=65536
SOURCE_MAX=500
NOTE_MAX=4000
OSINT_NOTE="OSINT import"
HASH_TYPE_MAX=120
LIST_MAX=5000
ADD_MANY_MAX=200
ADD_BULK_MAX=20000
BULK_ERRORS_MAX=50
_COLUMNS=("id","profile_id","target_id","kind","username","secret","hash_type","hashcat_mode","source","note","verified","created_at","updated_at")
_SELECT="SELECT "+",".join(_COLUMNS)+" FROM TargetLoot"
_EDITABLE=("target_id","kind","username","secret","hash_type","hashcat_mode","source","note","verified")
_HEX_RX=re.compile(r"^[0-9a-fA-F]+$")
def _now():return datetime.now(timezone.utc).isoformat()
def _text(value,limit):return str(value if value is not None else "").strip()[:limit]
@contextmanager
def _db():
    with common_db.connection(common_db.db_path(),timeout=5) as con:
        common_db.ensure_schema(con)
        yield con
def _profile_id(profile_id=None):
    pid=_text(profile_id,64)
    if pid and any(str(p.get("id"))==pid for p in _profiles.list_profiles()):return pid
    if pid:raise ValueError("That target profile does not exist.")
    return _profiles.active_profile_id()
_names_cache={}
_names_lock=threading.Lock()
def _targets_signature(path):
    try:
        from Cores import doc_store as _doc_store
        return _doc_store.signature(path)
    except Exception:return None
def target_names(profile_id):
    path=_profiles.profile_targets_json_path(profile_id)
    signature=_targets_signature(path)
    with _names_lock:
        hit=_names_cache.get(path)
        if signature is not None and hit and hit[0]==signature:return dict(hit[1])
    data=_profiles._read_json(path,[])
    names={str(t.get("id")):str(t.get("name") or "") for t in data if isinstance(t,dict) and t.get("id")} if isinstance(data,list) else {}
    if signature is not None:
        with _names_lock:
            _names_cache[path]=(signature,names)
            if len(_names_cache)>32:_names_cache.pop(next(iter(_names_cache)))
    return dict(names)
def _mode(value):
    if value in (None,""):return None
    try:mode=int(value)
    except (TypeError,ValueError):raise ValueError("The hashcat mode must be a whole number.") from None
    if not 0<=mode<=999999:raise ValueError("The hashcat mode must be a whole number.")
    return mode
def _infer_kind(secret,username):
    guess=_hash_identify.best(secret) if secret else None
    if guess:return "token" if guess["hashcat_mode"]==16500 else "hash"
    if secret:return "password"
    return "username" if username else ""
def _clean(fields,profile_id,current=None,names=None):
    fields=fields if isinstance(fields,dict) else {}
    out=dict(current or {})
    for name in _EDITABLE:
        if name in fields:out[name]=fields[name]
    username=_text(out.get("username"),USERNAME_MAX)
    raw_secret=str(out.get("secret") if out.get("secret") is not None else "")
    if len(raw_secret)>SECRET_MAX:raise ValueError("The secret is longer than 64 KB.")
    secret=raw_secret.strip()
    kind=_text(out.get("kind"),20).lower() or _infer_kind(secret,username)
    if kind not in KINDS:raise ValueError("Unknown loot kind. Use one of: "+", ".join(KINDS)+".")
    if not username and not secret:raise ValueError("Enter a username or a secret.")
    hash_type=_text(out.get("hash_type"),HASH_TYPE_MAX)
    mode=_mode(out.get("hashcat_mode"))
    if kind=="hash" and secret:
        guess=_hash_identify.best(secret,_text(out.get("source"),SOURCE_MAX)+" "+_text(out.get("note"),NOTE_MAX))
        if guess and guess.get("username") and guess["value"]!=secret:
            secret=guess["value"];username=username or guess["username"]
        if guess and not hash_type:
            hash_type=guess["name"]
            if mode is None:mode=guess["hashcat_mode"]
        if _HEX_RX.match(secret):secret=secret.lower()
    target_id=_text(out.get("target_id"),64)
    if target_id and target_id not in (names if names is not None else target_names(profile_id)):raise ValueError("That target is not in this profile.")
    return {"target_id":target_id,"kind":kind,"username":username,"secret":secret,"hash_type":hash_type if kind=="hash" else "","hashcat_mode":mode if kind=="hash" else None,"source":_text(out.get("source"),SOURCE_MAX),"note":_text(out.get("note"),NOTE_MAX),"verified":1 if out.get("verified") in (True,1,"1","true","yes") else 0}
def _row_dict(row,names=None,reveal=False):
    item=dict(zip(_COLUMNS,row))
    item["verified"]=bool(item["verified"])
    item["has_secret"]=bool(item["secret"])
    item["secret_length"]=len(item["secret"] or "")
    if not reveal:item["secret"]=""
    if names is not None:item["target_name"]=names.get(item["target_id"],"") if item["target_id"] else ""
    item["kind_label"]=KIND_LABELS.get(item["kind"],item["kind"])
    return item
def _find_duplicate(cur,profile_id,clean,skip_id=None):
    row=cur.execute("SELECT id FROM TargetLoot WHERE profile_id=? AND target_id=? AND kind=? AND lower(username)=lower(?) AND secret=? AND id<>?",(profile_id,clean["target_id"],clean["kind"],clean["username"],clean["secret"],int(skip_id or 0))).fetchone()
    return int(row[0]) if row else None
def _get_row(cur,loot_id):
    try:loot_id=int(loot_id)
    except (TypeError,ValueError):raise ValueError("Loot entry not found.") from None
    row=cur.execute(_SELECT+" WHERE id=?",(loot_id,)).fetchone()
    if not row:raise ValueError("Loot entry not found.")
    return row
def _ascii_lower(text):return "".join(char.lower() if char.isascii() else char for char in str(text or ""))
def _dedupe_key(target_id,kind,username,secret):return (target_id,kind,_ascii_lower(username),secret)
def _known_keys(cur,pid):
    known={}
    for loot_id,target_id,kind,username,secret in cur.execute("SELECT id,target_id,kind,username,secret FROM TargetLoot WHERE profile_id=? ORDER BY id",(pid,)).fetchall():
        known.setdefault(_dedupe_key(target_id,kind,username,secret),int(loot_id))
    return known
def _store(cur,pid,clean,now,known=None):
    key=_dedupe_key(clean["target_id"],clean["kind"],clean["username"],clean["secret"])
    duplicate=known.get(key) if known is not None else _find_duplicate(cur,pid,clean)
    if duplicate:
        current=dict(zip(_COLUMNS,_get_row(cur,duplicate)))
        patch={}
        for name in ("source","note","hash_type"):
            if clean[name] and not current[name]:patch[name]=clean[name]
        if clean["hashcat_mode"] is not None and current["hashcat_mode"] is None:patch["hashcat_mode"]=clean["hashcat_mode"]
        if clean["verified"] and not current["verified"]:patch["verified"]=1
        if patch:
            cur.execute("UPDATE TargetLoot SET "+",".join(name+"=?" for name in patch)+",updated_at=? WHERE id=?",tuple(patch.values())+(now,duplicate))
        return duplicate,True
    cur.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,hash_type,hashcat_mode,source,note,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(pid,clean["target_id"],clean["kind"],clean["username"],clean["secret"],clean["hash_type"],clean["hashcat_mode"],clean["source"],clean["note"],clean["verified"],now,now))
    if known is not None:known[key]=int(cur.lastrowid)
    return int(cur.lastrowid),False
def add(fields,profile_id=None):
    pid=_profile_id(profile_id if profile_id is not None else (fields or {}).get("profile_id") if isinstance(fields,dict) else None)
    clean=_clean(fields,pid)
    with _db() as con:
        cur=con.cursor()
        loot_id,duplicate=_store(cur,pid,clean,_now())
        return {"item":_row_dict(_get_row(cur,loot_id),target_names(pid)),"duplicate":duplicate}
def add_bulk(items,target_id="",source="",profile_id=None,import_id=""):
    if not isinstance(items,list) or not items:raise ValueError("There are no credentials to save.")
    if len(items)>ADD_BULK_MAX:raise ValueError("Save at most %d credentials at a time."%ADD_BULK_MAX)
    pid=_profile_id(profile_id)
    names=target_names(pid)
    target_id=_text(target_id,64)
    source=_text(source,SOURCE_MAX)
    cleaned=[];errors=[]
    for position,item in enumerate(items):
        item=item if isinstance(item,dict) else {}
        row={name:item.get(name) for name in ("kind","username","secret","hash_type","hashcat_mode","note","verified")}
        row["target_id"]=item.get("target_id") if item.get("target_id") not in (None,"") else target_id
        row["source"]=item.get("source") if item.get("source") not in (None,"") else source
        try:cleaned.append(_clean(row,pid,names=names))
        except ValueError as error:
            cleaned.append(None)
            if len(errors)<BULK_ERRORS_MAX:errors.append({"index":position,"message":str(error)})
    ids=[];new_ids=[];added=0;duplicates=0
    now=_now()
    with _db() as con:
        cur=con.cursor()
        known=_known_keys(cur,pid)
        for clean in cleaned:
            if clean is None:ids.append(None);continue
            loot_id,duplicate=_store(cur,pid,clean,now,known)
            ids.append(loot_id)
            if duplicate:duplicates+=1
            else:
                added+=1;new_ids.append(loot_id)
    return {"added":added,"duplicates":duplicates,"ids":ids,"new_ids":new_ids,"invalid":sum(1 for clean in cleaned if clean is None),"errors":errors,"import_id":_text(import_id,80)}
def _secret_variants(secret):
    variants={secret}
    if _HEX_RX.match(secret):variants.add(secret.lower())
    return variants
def find_by_secret(profile_id,secrets):
    pid=_profile_id(profile_id)
    wanted={}
    for secret in secrets if isinstance(secrets,(list,tuple,set)) else []:
        text=str(secret if secret is not None else "").strip()
        if not text or len(text)>SECRET_MAX:continue
        for variant in _secret_variants(text):wanted.setdefault(variant,set()).add(text)
        if len(wanted)>ADD_BULK_MAX*2:break
    found={}
    keys=list(wanted)
    with _db() as con:
        for start in range(0,len(keys),500):
            part=keys[start:start+500]
            for loot_id,stored in con.execute("SELECT id,secret FROM TargetLoot WHERE profile_id=? AND secret IN ("+",".join("?"*len(part))+") ORDER BY id",[pid]+part).fetchall():
                for original in wanted.get(stored,()):
                    bucket=found.setdefault(original,[])
                    if int(loot_id) not in bucket:bucket.append(int(loot_id))
    return found
def add_many(items,target_id="",source="",profile_id=None):
    if not isinstance(items,list) or not items:raise ValueError("Select at least one credential to save.")
    if len(items)>ADD_MANY_MAX:raise ValueError("Save at most %d credentials at a time."%ADD_MANY_MAX)
    pid=_profile_id(profile_id)
    rows=[]
    for item in items:
        item=item if isinstance(item,dict) else {}
        rows.append(dict({name:item.get(name) for name in ("kind","username","secret","hash_type","hashcat_mode","note")},target_id=target_id or "",source=source or ""))
    for row in rows:_clean(row,pid)
    results=[add(row,pid) for row in rows]
    duplicates=sum(1 for result in results if result["duplicate"])
    return {"added":len(results)-duplicates,"duplicates":duplicates,"items":[result["item"] for result in results]}
def update(loot_id,patch):
    if not isinstance(patch,dict):raise ValueError("Invalid loot data.")
    with _db() as con:
        cur=con.cursor()
        current=dict(zip(_COLUMNS,_get_row(cur,loot_id)))
        pid=current["profile_id"]
        if "secret" in patch and "hash_type" not in patch and str(patch.get("secret") or "").strip()!=current["secret"]:current["hash_type"]="";current["hashcat_mode"]=None
        clean=_clean(patch,pid,current)
        if _find_duplicate(cur,pid,clean,current["id"]):raise ValueError("The same entry is already in the loot list.")
        cur.execute("UPDATE TargetLoot SET "+",".join(name+"=?" for name in _EDITABLE)+",updated_at=? WHERE id=?",tuple(clean[name] for name in _EDITABLE)+(_now(),current["id"]))
        return _row_dict(_get_row(cur,current["id"]),target_names(pid))
def set_verified(loot_id,verified=True):return update(loot_id,{"verified":bool(verified)})
def get(loot_id,reveal=False):
    with _db() as con:
        row=_get_row(con.cursor(),loot_id)
    return _row_dict(row,target_names(row[1]),reveal)
def reveal(loot_id):return get(loot_id,True)["secret"]
def list_loot(profile_id=None,target_id=None,kind=None,query="",reveal=False,verified=None):
    pid=_profile_id(profile_id)
    sql=_SELECT+" WHERE profile_id=?";args=[pid]
    if target_id is not None and str(target_id).strip()!="*":
        sql+=" AND target_id=?";args.append(_text(target_id,64))
    if kind:
        kinds=[k for k in ([kind] if isinstance(kind,str) else list(kind)) if k in KINDS]
        if kinds:sql+=" AND kind IN ("+",".join("?"*len(kinds))+")";args+=kinds
    if verified is not None:
        sql+=" AND verified=?";args.append(1 if verified else 0)
    sql+=" ORDER BY updated_at DESC,id DESC LIMIT ?";args.append(LIST_MAX)
    with _db() as con:
        rows=con.execute(sql,args).fetchall()
    names=target_names(pid)
    items=[_row_dict(row,names,reveal) for row in rows]
    q=_text(query,200).lower()
    if q:items=[item for item in items if q in " ".join(str(item.get(name) or "") for name in ("username","hash_type","source","note","target_name","kind_label")).lower()]
    return items
def counts(profile_id=None):
    pid=_profile_id(profile_id)
    with _db() as con:
        rows=con.execute("SELECT target_id,COUNT(*) FROM TargetLoot WHERE profile_id=? GROUP BY target_id",(pid,)).fetchall()
    return {str(target or ""):int(n) for target,n in rows}
def delete(loot_id):
    with _db() as con:
        cur=con.cursor()
        row=_get_row(cur,loot_id)
        item=dict(zip(_COLUMNS,row))
        label=" ".join(part for part in (KIND_LABELS.get(item["kind"],item["kind"]),item["username"] or item["hash_type"]) if part)
        from Cores.Services import loot_checks as _checks
        checks=_checks.take_for_bin(cur,item["id"])
        _recycle_bin.put_entry_cur(cur,_recycle_bin.TYPE_LOOT,label,{"loot":item,"checks":checks},source="Targets > Loot",entity_key=str(item["id"]))
        cur.execute("DELETE FROM TargetLoot WHERE id=?",(item["id"],))
    return True
def _purge_rows(cur,ids):
    from Cores.Services import loot_checks as _checks
    removed=0
    for loot_id in ids:
        _checks.take_for_bin(cur,int(loot_id))
        removed+=cur.execute("DELETE FROM TargetLoot WHERE id=?",(int(loot_id),)).rowcount
    return removed
def purge(ids):
    wanted=[int(loot_id) for loot_id in ids or [] if str(loot_id).isdigit()]
    if not wanted:return 0
    with _db() as con:return _purge_rows(con.cursor(),wanted)
def _osint_row(source,note,sources):return _text(note,NOTE_MAX)==OSINT_NOTE or _text(source,SOURCE_MAX).lower() in sources
def erase_osint(profile_id,target_id,sources=()):
    pid=_profile_id(profile_id)
    target_id=_text(target_id,64)
    sources={str(item).lower() for item in sources or ()}
    if not target_id:return 0
    with _db() as con:
        cur=con.cursor()
        ids=[int(row[0]) for row in cur.execute("SELECT id,source,note FROM TargetLoot WHERE profile_id=? AND target_id=?",(pid,target_id)).fetchall() if _osint_row(row[1],row[2],sources)]
        removed=_purge_rows(cur,ids)
        for entry_id,payload in cur.execute("SELECT id,payload FROM RecycleBin WHERE entity_type=?",(_recycle_bin.TYPE_LOOT,)).fetchall():
            item=_recycle_bin._payload_obj(payload).get("loot")
            if isinstance(item,dict) and str(item.get("profile_id") or "")==pid and str(item.get("target_id") or "")==target_id and _osint_row(item.get("source"),item.get("note"),sources):
                cur.execute("DELETE FROM RecycleBin WHERE id=?",(int(entry_id),));removed+=1
    return removed
def restore_from_bin(cur,payload):
    item=payload.get("loot") if isinstance(payload,dict) else None
    if not isinstance(item,dict) or not item.get("profile_id") or item.get("kind") not in KINDS:raise ValueError("Recycle Bin loot payload is invalid.")
    pid=str(item["profile_id"])
    target_id=str(item.get("target_id") or "")
    clean={"target_id":target_id,"kind":item["kind"],"username":str(item.get("username") or ""),"secret":str(item.get("secret") or "")}
    if _find_duplicate(cur,pid,clean):raise ValueError("The same entry is already in the loot list.")
    taken=cur.execute("SELECT 1 FROM TargetLoot WHERE id=?",(int(item.get("id") or 0),)).fetchone()
    now=_now()
    values=(pid,target_id,clean["kind"],clean["username"],clean["secret"],str(item.get("hash_type") or ""),item.get("hashcat_mode"),str(item.get("source") or ""),str(item.get("note") or ""),1 if item.get("verified") else 0,str(item.get("created_at") or now),now)
    if item.get("id") and not taken:
        cur.execute("INSERT INTO TargetLoot(id,profile_id,target_id,kind,username,secret,hash_type,hashcat_mode,source,note,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(int(item["id"]),)+values)
        loot_id=int(item["id"])
    else:
        cur.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,hash_type,hashcat_mode,source,note,verified,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",values)
        loot_id=int(cur.lastrowid)
    if payload.get("checks"):
        from Cores.Services import loot_checks as _checks
        _checks.restore_from_bin(cur,loot_id,payload["checks"])
    return loot_id
def identify(text,hint=""):return _hash_identify.identify(text,hint)
CSV_COLUMNS=("Target","Kind","Username","Secret","Hash type","Hashcat mode","Source","Note","Verified","Created","Updated")
_FORMULA_START=("=","+","-","@","\t","\r","|","%")
def csv_cell(value):
    text=str(value if value is not None else "")
    return "'"+text if text[:1] in _FORMULA_START or text.lstrip()[:1] in _FORMULA_START else text
def items_by_ids(ids,reveal=False):
    wanted=[]
    for value in ids or []:
        try:wanted.append(int(value))
        except (TypeError,ValueError):continue
    if not wanted:return []
    wanted=wanted[:LIST_MAX]
    with _db() as con:
        rows=con.execute(_SELECT+" WHERE id IN ("+",".join("?"*len(wanted))+")",wanted).fetchall()
    order={loot_id:i for i,loot_id in enumerate(wanted)}
    names={}
    out=[]
    for row in sorted(rows,key=lambda r:order.get(r[0],0)):
        if row[1] not in names:names[row[1]]=target_names(row[1])
        out.append(_row_dict(row,names[row[1]],reveal))
    return out
def csv_text(items,include_secrets=False):
    buffer=io.StringIO()
    writer=csv.writer(buffer,quoting=csv.QUOTE_ALL,lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for item in items:
        secret=item.get("secret","") if include_secrets else ("[hidden]" if item.get("has_secret") else "")
        writer.writerow([csv_cell(v) for v in (item.get("target_name") or ("" if not item.get("target_id") else "(deleted target)"),KIND_LABELS.get(item.get("kind"),item.get("kind")),item.get("username"),secret,item.get("hash_type"),"" if item.get("hashcat_mode") is None else item.get("hashcat_mode"),item.get("source"),item.get("note"),"yes" if item.get("verified") else "no",item.get("created_at"),item.get("updated_at"))])
    return buffer.getvalue()
def callout_html(items):
    parts=[]
    for item in items:
        rows=[]
        def line(label,text,secret=False):
            text=str(text or "").strip()
            if not text:return
            value='<span class="note-secret">'+html.escape(text)+"</span>" if secret else html.escape(text)
            rows.append("<p><b>"+html.escape(label)+": </b>"+value+"</p>")
        line("Host",item.get("target_name") or ("Whole engagement" if not item.get("target_id") else ""))
        line("User",item.get("username"))
        line("Secret",item.get("secret"),True)
        hash_label=item.get("hash_type") or ""
        if hash_label and item.get("hashcat_mode") is not None:hash_label+=" (hashcat %s)"%item["hashcat_mode"]
        line("Type",hash_label or KIND_LABELS.get(item.get("kind"),item.get("kind")))
        line("Source",item.get("source"))
        line("Notes",item.get("note"))
        if item.get("verified"):line("Verified","Yes")
        parts.append('<div class="note-callout" data-callout="credential">'+"".join(rows)+"</div>")
    return "".join(parts)
def add_to_report(report_id,ids):
    items=items_by_ids(ids,True)
    if not items:raise ValueError("Select the loot to add first.")
    from Cores.Services import reports_service as _reports
    section=_reports.add_section(report_id,{"title":"Credentials","kind":"custom","content":callout_html(items)})
    return {"count":len(items),"section_id":section.get("id"),"report_id":section.get("report_id")}
