import os,bisect,threading,time,random,logging,hashlib,re,json,base64,html,csv,zipfile,shutil,uuid,difflib,io
from logging.handlers import RotatingFileHandler
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import db_driver as _db_driver
from Cores import note_refs as _note_refs
from Cores import note_targets as _note_targets
from Cores import note_order as _note_order
from Cores import target_profiles as _target_profiles
from Cores import recycle_bin as _recycle_bin
from Cores import elements as _elements
from Cores import command_text as _command_text
from Cores import settings_lock as _settings_lock
from Cores.Theme import palettes as _palettes
from Cores.Theme import tokens as _tokens
from Cores import doc_store as _doc_store
def _pal():
    try:return _palettes.PALETTES.get(_tokens.current_theme()) or _palettes.PALETTES[_palettes.DEFAULT_THEME]
    except Exception:return {}
def _abs(*p):return os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..",*p)
def _log_setup():
    d=_common_db.logs_dir()
    lg=logging.getLogger("Note");lg.setLevel(logging.INFO)
    fp=os.path.abspath(os.path.join(d,"Note_log.log"))
    for h in list(lg.handlers):
        try:
            if getattr(h,"baseFilename","") and os.path.abspath(h.baseFilename)==fp:return lg
        except Exception:pass
    h=RotatingFileHandler(fp,maxBytes=1024*1024,backupCount=5,encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s","%Y-%m-%d %H:%M:%S"))
    lg.addHandler(h);return lg
_LOG=None
def _log(tag,msg):
    global _LOG
    if _LOG is None:_LOG=_log_setup()
    try:_LOG.info(f"{tag} {msg}")
    except Exception:pass
_NOTE_REF_COLOR_DEFAULT="#b197fc"
_NOTE_LINK_COLOR_DEFAULT="#4dabf7"
_NOTE_REF_RX=re.compile(r"-Notename-([^\r\n-]+)-",re.I)
_NOTE_LINK_ANCHOR="notelink:"
def _db_path():
    return _common_db.db_path()
DB_SCHEMA_VERSION=_common_db.DB_SCHEMA_VERSION
def _ensure_schema(con):
    _common_db.ensure_schema(con)
def _ensure_cmd_schema(con):
    _common_db.ensure_schema(con)
def _table_cols(cur,t):
    return _common_db.table_cols(cur,t)
def _norm(s):return " ".join((s or "").strip().split())
def _kci(s):return _norm(s).lower()
def _group_label(s):return _norm(s) or "Ungrouped"
def _group_sort_key(s):
    g=_norm(s)
    return (1 if not g else 0,_group_label(g).lower())
def _parse_cmd_blocks(text):
    t=text or ""
    out=[]
    for m in re.finditer(r"<C\s*\[(.*?)\]\s*>\s*(.*?)\s*</C>",t,re.S|re.I):
        meta=(m.group(1) or "").strip()
        body=(m.group(2) or "").rstrip()
        d={"cmd_note_title":"","category":"","sub_category":"","description":"","tags":"","command":body}
        for p in [x.strip() for x in meta.split(",") if x.strip()]:
            if ":" not in p:continue
            k,v=p.split(":",1)
            k=(k or "").strip().lower()
            v=(v or "").strip()
            if "command note tittle" in k or "note title" in k:d["cmd_note_title"]=v
            elif k=="category":d["category"]=v
            elif "sub category" in k or "subcategory" in k:d["sub_category"]=v
            elif k=="description":d["description"]=v
            elif k=="tags":d["tags"]=v
        if _norm(d["command"]):out.append(d)
    return out
def _sync_commands(con,note_id,note_name,note_text,now):
    cmds=note_text if isinstance(note_text,list) else _parse_cmd_blocks(note_text)
    cur=con.cursor()
    nn=(note_name or "").strip()
    # Rows are updated in place (unchanged commands first, then edited ones by position) so a command keeps its id across note saves:
    # Snippets favourites, playbook steps and run history point at that id, and noise_level only lives on the row.
    cur.execute("SELECT id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,command_type FROM Commands WHERE note_id=? ORDER BY id",(int(note_id),))
    old=cur.fetchall()
    def key(t,cat,sub,desc,tg,cmd):return (_norm(t),_norm(cat),_norm(sub),_norm(desc),_norm(tg),_norm(cmd))
    new=[(key(c.get("cmd_note_title",""),c.get("category",""),c.get("sub_category",""),c.get("description",""),c.get("tags",""),c.get("command","")),c) for c in cmds]
    pair=[None]*len(new);used=set()
    for i,(k,_c) in enumerate(new):
        for r in old:
            if r[0] not in used and key(*r[3:9])==k:pair[i]=r;used.add(r[0]);break
    rest=[r for r in old if r[0] not in used]
    for i in range(len(new)):
        if pair[i] is None and rest:pair[i]=rest.pop(0)
    for r in rest:
        _insert_cmd_history(cur,r[0],r[1],r[2],r[3],r[4],r[5],r[6],r[7],r[8],"delete",now)
        cur.execute("DELETE FROM Commands WHERE id=?",(r[0],))
    for (k,c),r in zip(new,pair):
        vals=(nn,_norm(c.get("cmd_note_title","")),_norm(c.get("category","")),_norm(c.get("sub_category","")),_norm(c.get("description","")),_norm(c.get("tags","")),(c.get("command","") or "").rstrip(),_norm(c.get("command_type","")) or "other")
        if r is not None:
            if (r[2] or "")==vals[0] and tuple(r[3:8])==vals[1:6] and (r[8] or "")==vals[6] and (r[9] or "other")==vals[7]:continue
            cur.execute("UPDATE Commands SET note_name=?,cmd_note_title=?,category=?,sub_category=?,description=?,tags=?,command=?,command_type=?,updated_at=? WHERE id=?",vals+(now,r[0]))
            _insert_cmd_history(cur,r[0],int(note_id),*vals[:7],"update",now)
            continue
        cur.execute("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,command_type,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(int(note_id),)+vals+(now,now))
        try:cid=int(cur.lastrowid)
        except Exception:cid=None
        _insert_cmd_history(cur,cid,int(note_id),*vals[:7],"insert",now)
    con.commit()
    return len(cmds)
def _strip_html(s,decode=html.unescape):
    if not s:return ""
    t=str(s)
    t=re.sub(r"(?i)<br\s*/?>","\n",t)
    t=re.sub(r"(?i)</p>","\n",t)
    t=re.sub(r"(?i)</pre>","\n",t)
    t=re.sub(r"(?i)<pre[^>]*>","",t)
    t=re.sub(r"(?i)<span[^>]*>","",t)
    t=re.sub(r"(?i)</span>","",t)
    t=re.sub(r"<[^>]+>","",t)
    t=decode(t)
    t=t.replace("\r\n","\n").replace("\r","\n")
    lines=[ln.rstrip() for ln in t.split("\n")]
    while lines and not lines[0].strip():lines.pop(0)
    while lines and not lines[-1].strip():lines.pop()
    return "\n".join(lines)
def _notes_meta_path():
    d=_common_db.data_dir()
    return os.path.join(d,"notes_meta.json")
def _read_json(p):
    if _doc_store.active(p):return _doc_store.read_json(p,None)
    try:
        with open(p,"r",encoding="utf-8") as f:return json.load(f)
    except Exception:
        return None
def _write_json(p,data):
    if _doc_store.active(p):return _doc_store.write_json(p,data)
    t=p+".tmp"
    try:
        os.makedirs(os.path.dirname(p),exist_ok=True)
        with open(t,"w",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=True,indent=2)
        os.replace(t,p)
        return True
    except Exception as e:
        _log("[!]",f"JSON write failed: {p} ({e})")
        try:
            if os.path.isfile(t):os.remove(t)
        except Exception:pass
        return False
def _dedupe_ci(items):
    out=[];seen=set()
    for x in items or []:
        t=_norm(x)
        if not t:continue
        k=t.lower()
        if k in seen:continue
        seen.add(k);out.append(t)
    return out
def _load_notes_meta():
    p=_notes_meta_path()
    d=_read_json(p)
    if not isinstance(d,dict):d={}
    pinned=_note_refs.dedupe_note_refs(d.get("pinned",[]))
    recent=_note_refs.dedupe_note_refs(d.get("recent",[]))
    groups=_dedupe_ci(d.get("groups",[]))
    nav_collapsed_groups=_dedupe_ci(d.get("nav_collapsed_groups",[]))
    return {"pinned":pinned,"recent":recent,"groups":groups,"nav_collapsed_groups":nav_collapsed_groups}
def _save_notes_meta(pinned,recent,groups=None,nav_collapsed_groups=None):
    if groups is None:
        cur=_read_json(_notes_meta_path())
        if not isinstance(cur,dict):cur={}
        groups=_dedupe_ci(cur.get("groups",[]))
    if nav_collapsed_groups is None:
        cur=_read_json(_notes_meta_path())
        if not isinstance(cur,dict):cur={}
        nav_collapsed_groups=_dedupe_ci(cur.get("nav_collapsed_groups",[]))
    data={"pinned":_note_refs.dedupe_note_refs(pinned),"recent":_note_refs.dedupe_note_refs(recent),"groups":_dedupe_ci(groups),"nav_collapsed_groups":_dedupe_ci(nav_collapsed_groups)}
    return _write_json(_notes_meta_path(),data)
def pinned_refs():
    return _load_notes_meta().get("pinned",[])
def pinned_note_ids():
    ids=set()
    for r in pinned_refs():
        nid=_note_refs.note_ref_id(r)
        if nid is not None:ids.add(int(nid))
    return ids
def set_pinned(note_id,note_name,pinned):
    meta=_load_notes_meta()
    key=_note_refs.note_ref_key(note_id=note_id,note_name=note_name)
    current=meta.get("pinned",[])
    filtered=[r for r in current if _note_refs.note_ref_key(r)!=key]
    if pinned and key:
        filtered.append(_note_refs.serialize_note_ref(note_id=note_id,note_name=note_name))
    _save_notes_meta(filtered,meta.get("recent",[]),meta.get("groups",[]),meta.get("nav_collapsed_groups",[]))
    return bool(pinned)
def _templates_path():
    d=_common_db.data_dir()
    return os.path.join(d,"notes_templates.json")
def list_templates():
    items=_read_json(_templates_path())
    items=items if isinstance(items,list) else []
    out=[]
    for t in items:
        if not isinstance(t,dict):continue
        tid=_norm(t.get("id",""));name=_norm(t.get("name",""))
        if not tid or not name:continue
        out.append({"id":tid,"name":name,"content_html":t.get("content_html","") or ""})
    out.sort(key=lambda x:x["name"].lower())
    return out
def get_template(template_id):
    tid=_norm(template_id)
    for t in list_templates():
        if t["id"]==tid:return t
    return None
def save_template(name,content_html):
    name=_norm(name)
    if not name:raise ValueError("Template name is required.")
    items=_read_json(_templates_path())
    items=items if isinstance(items,list) else []
    key=name.lower()
    existing=next((t for t in items if isinstance(t,dict) and _norm(t.get("name","")).lower()==key),None)
    if existing:
        existing["content_html"]=content_html or ""
        tid=_norm(existing.get("id",""))
    else:
        tid=hashlib.sha1(f"{name}|{datetime.now(timezone.utc).isoformat()}".encode("utf-8")).hexdigest()[:12]
        items.append({"id":tid,"name":name,"content_html":content_html or ""})
    _write_json(_templates_path(),items)
    return tid
def delete_template(template_id):
    tid=_norm(template_id)
    items=_read_json(_templates_path())
    items=items if isinstance(items,list) else []
    filtered=[t for t in items if not(isinstance(t,dict) and _norm(t.get("id",""))==tid)]
    if len(filtered)==len(items):return False
    _write_json(_templates_path(),filtered)
    return True
_ATTACHMENT_IMAGE_EXTS={"png","jpg","jpeg","gif","webp","bmp","svg"}
_ATTACHMENT_ID_RX=re.compile(r'data-attachment-id="([^"]+)"')
def _attachments_root():
    d=os.path.join(_common_db.data_dir(),"Attachments");os.makedirs(d,exist_ok=True)
    return d
def _attachments_pending_dir():
    d=os.path.join(_attachments_root(),"_pending");os.makedirs(d,exist_ok=True)
    return d
def _attachments_note_dir(note_id):
    d=os.path.join(_attachments_root(),str(int(note_id)));os.makedirs(d,exist_ok=True)
    return d
def _attachment_kind(ext):
    return "image" if (ext or "").lower().lstrip(".") in _ATTACHMENT_IMAGE_EXTS else "file"
def _file_url(path):
    return "file:///"+os.path.abspath(path).replace("\\","/")
def save_pending_attachment(filename,data_b64):
    raw=data_b64 or ""
    if raw.strip().lower().startswith("data:") and "," in raw:
        raw=raw.split(",",1)[1]
    try:
        blob=base64.b64decode(raw)
    except Exception:
        raise ValueError("Invalid attachment data.")
    safe_name=re.sub(r'[\\/:*?"<>|]',"_",_norm(filename) or "file")
    ext=os.path.splitext(safe_name)[1].lstrip(".").lower()
    aid=uuid.uuid4().hex[:16]
    out_name=f"{aid}.{ext}" if ext else aid
    path=os.path.join(_attachments_pending_dir(),out_name)
    _write_attachment(path,blob)
    kind=_attachment_kind(ext)
    return {"id":aid,"filename":safe_name,"kind":kind,"size":len(blob),"url":_file_url(path)}
def finalize_attachments(content_html,note_id):
    t=content_html or ""
    ids=set(_ATTACHMENT_ID_RX.findall(t))
    if not ids:return t
    pending=_attachments_pending_dir()
    dest_dir=_attachments_note_dir(note_id)
    for aid in ids:
        try:matches=[f for f in os.listdir(pending) if f.startswith(aid+".") or f==aid]
        except Exception:matches=[]
        for fname in matches:
            src=os.path.join(pending,fname)
            dest=os.path.join(dest_dir,fname)
            try:shutil.move(src,dest)
            except Exception:continue
            t=t.replace(_file_url(src),_file_url(dest))
        for fname in os.listdir(dest_dir):
            if fname.startswith(aid+".") or fname==aid:t=t.replace(_file_url(os.path.join(pending,fname)),_file_url(os.path.join(dest_dir,fname)))
    return t
def discard_pending_attachments(ids):
    pending=_attachments_pending_dir()
    for aid in ids or []:
        aid=_norm(aid)
        if not aid:continue
        try:matches=[f for f in os.listdir(pending) if f.startswith(aid+".") or f==aid]
        except Exception:matches=[]
        for fname in matches:
            try:os.remove(os.path.join(pending,fname))
            except Exception:pass
def purge_note_attachments(note_id):
    d=os.path.join(_attachments_root(),str(int(note_id)))
    try:
        if os.path.isdir(d):shutil.rmtree(d)
    except Exception:pass
_ATTACHMENT_DIR_REF_RX=re.compile(r"Attachments[\\/]+(\d+)[\\/]")
def purge_orphan_attachments(dbp=None):
    # A soft-deleted note keeps its files (the Recycle Bin can restore it, under a new id, with the old paths); a folder is only removed once no note and no Recycle Bin entry mentions it.
    dbp=dbp or _db_path()
    root=_attachments_root()
    try:dirs=[d for d in os.listdir(root) if d.isdigit() and os.path.isdir(os.path.join(root,d))]
    except Exception:return 0
    if not dirs:return 0
    used=set()
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            _ensure_schema(con)
            cur=con.cursor()
            for sql in ("SELECT content FROM Notes","SELECT payload FROM RecycleBin"):
                try:
                    cur.execute(sql)
                    for (t,) in cur.fetchall():used.update(_ATTACHMENT_DIR_REF_RX.findall(t or ""))
                except Exception:pass
    except Exception:return 0
    n=0
    for d in dirs:
        if d in used:continue
        try:shutil.rmtree(os.path.join(root,d));n+=1
        except Exception:pass
    return n
_ATTACHMENT_ID_SAFE_RX=re.compile(r"^[0-9a-f]{8,32}$")
_ATTACHMENT_DATA_MIME={"png":"image/png","jpg":"image/jpeg","jpeg":"image/jpeg","gif":"image/gif","webp":"image/webp","bmp":"image/bmp"}
_ATTACHMENT_DATA_MAX=48*1024*1024
def _attachment_key():
    """The session data key when attachments are stored encrypted (encryption at rest on), else None."""
    if not _common_db.encryption_configured():return None
    k=_common_db.session_key()
    if k is None:raise _common_db.DatabaseLocked(_common_db.ENCRYPTED_MESSAGE)
    return k
def _write_attachment(path,blob):
    """Encryption at rest on: the file is a crypto_store AES-256-GCM stream (same name, so note HTML and purge logic are
    unchanged; the notes view shows it through attachment_view). Off: the plain bytes, as before."""
    from Cores import crypto_store as _cs
    key=_attachment_key()
    data=_cs.encrypt_bytes(blob,key) if key is not None else blob
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|getattr(os,"O_BINARY",0),0o600)
    with os.fdopen(fd,"wb") as f:f.write(data)
def attachment_bytes(raw):
    """Plain bytes of an attachment file's content (decrypted when it is a crypto_store stream)."""
    from Cores import crypto_store as _cs
    if raw[:8]==_cs.MAGIC:
        k=_common_db.session_key()
        if k is None:raise _common_db.DatabaseLocked(_common_db.ENCRYPTED_MESSAGE)
        return _cs.decrypt_bytes(raw,k)
    return raw
def _find_attachment(aid):
    root=_attachments_root()
    dirs=[_attachments_pending_dir()]
    try:dirs+=[os.path.join(root,d) for d in sorted(os.listdir(root),key=lambda x:(len(x),x),reverse=True) if d.isdigit() and os.path.isdir(os.path.join(root,d))]
    except Exception:pass
    for d in dirs:
        try:names=[f for f in os.listdir(d) if f.startswith(aid+".")]
        except Exception:continue
        for fname in names:return os.path.join(d,fname)
    return None
def attachment_view(attachment_id):
    """An image attachment as a data: URL for the notes view, when its file is encrypted at rest (an <img> cannot read the
    ciphertext from its file:// URL). Only ids, never paths."""
    aid=_norm(attachment_id).lower()
    if not _ATTACHMENT_ID_SAFE_RX.match(aid):raise ValueError("Invalid attachment id.")
    path=_find_attachment(aid)
    if not path:raise ValueError("Attachment not found.")
    ext=os.path.splitext(path)[1].lstrip(".").lower()
    mime={"png":"image/png","jpg":"image/jpeg","jpeg":"image/jpeg","gif":"image/gif","webp":"image/webp","bmp":"image/bmp","svg":"image/svg+xml"}.get(ext)
    if not mime:raise ValueError("Not an image attachment.")
    if os.path.getsize(path)>_ATTACHMENT_DATA_MAX:raise ValueError("This image is too large to show.")
    with open(path,"rb") as f:blob=attachment_bytes(f.read())
    return {"id":aid,"mime":mime,"size":len(blob),"data_url":f"data:{mime};base64,"+base64.b64encode(blob).decode("ascii")}
def attachment_data_url(attachment_id):
    """A raster image attachment as a data: URL, for the drawing tool (a canvas that drew a file:// image cannot be exported). Only ids, never paths."""
    aid=_norm(attachment_id).lower()
    if not _ATTACHMENT_ID_SAFE_RX.match(aid):raise ValueError("Invalid attachment id.")
    root=_attachments_root()
    dirs=[_attachments_pending_dir()]
    try:dirs+=[os.path.join(root,d) for d in sorted(os.listdir(root),key=lambda x:(len(x),x),reverse=True) if d.isdigit() and os.path.isdir(os.path.join(root,d))]
    except Exception:pass
    for d in dirs:
        try:names=[f for f in os.listdir(d) if f.startswith(aid+".")]
        except Exception:continue
        for fname in names:
            ext=os.path.splitext(fname)[1].lstrip(".").lower()
            mime=_ATTACHMENT_DATA_MIME.get(ext)
            if not mime:raise ValueError("This image type cannot be annotated.")
            path=os.path.join(d,fname)
            if os.path.getsize(path)>_ATTACHMENT_DATA_MAX:raise ValueError("This image is too large to annotate.")
            with open(path,"rb") as f:blob=attachment_bytes(f.read())
            return {"id":aid,"mime":mime,"size":len(blob),"data_url":f"data:{mime};base64,"+base64.b64encode(blob).decode("ascii")}
    raise ValueError("Attachment not found.")
# ---- Open / Save as for file attachments. The UI only ever sends an attachment id (and a display name for the copy); the file is
# looked up here and must be a regular file inside Data/Attachments (no traversal, no symlink out of the folder). With encryption at
# rest on, Open decrypts into a private temp folder (0700 dir, 0600 file) that is removed on lock, on exit and at the next start;
# Save as decrypts straight into the chosen file (written atomically, so a tampered stream leaves nothing behind).
# Types the desktop would run rather than show (xdg-open launches .desktop files, os.startfile runs .exe/.bat...): Save as only.
_ATTACHMENT_OPEN_BLOCKED={"exe","com","bat","cmd","scr","pif","msi","msp","cpl","hta","jar","lnk","reg","ps1","psm1","vbs","vbe","js","jse","wsf","wsh","desktop","appimage","run","sh","bash","zsh","py","pyw","pl","rb","bin","elf","deb","rpm","url","scf","inf"}
_ATTACHMENT_OPEN_PREFIX="loya_att_"
_ATTACHMENT_OPEN_STATE={"dir":None,"swept":False}
def _attachment_audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _sec
        _sec.log_audit_event(event,detail,success)
    except Exception:pass
def _attachment_require_unlocked():
    try:
        from Cores.Services import security_service as _sec
        locked=_sec.is_locked()
    except Exception:locked=_common_db.is_locked()
    if locked or _common_db.is_locked():raise _common_db.DatabaseLocked("LOYA NG is locked. Unlock it to open or save attachments.")
def resolve_attachment_file(attachment_id):
    """The real path of an attachment, by id only; it must be a regular file directly inside an Attachments/<note id> or _pending folder."""
    aid=_norm(attachment_id).lower()
    if not _ATTACHMENT_ID_SAFE_RX.match(aid):raise ValueError("Invalid attachment id.")
    path=_find_attachment(aid)
    if not path:raise ValueError("Attachment not found.")
    root=os.path.realpath(_attachments_root())
    real=os.path.realpath(path)
    parent=os.path.dirname(real)
    ok=os.path.islink(path) is False and os.path.dirname(parent)==root and os.path.isfile(real)
    ok=ok and (os.path.basename(parent).isdigit() or os.path.basename(parent)=="_pending") and not os.path.islink(os.path.dirname(path))
    if not ok:raise ValueError("Attachment not found.")
    return real
def _attachment_copy_name(display_name,real_path):
    ext=os.path.splitext(real_path)[1].lstrip(".").lower()
    base=os.path.basename(str(display_name or "").replace("\\","/"))
    base=re.sub(r'[\x00-\x1f<>:"/\\|?*]',"_",base).strip(" .")
    stem=os.path.splitext(base)[0].strip(" .")[:120] if base else ""
    stem=stem or os.path.splitext(os.path.basename(real_path))[0]
    return (stem+"."+ext) if ext else stem,ext
def _pid_alive(pid):
    if pid==os.getpid():return True
    if os.name=="nt":return False  # an open file there cannot be removed anyway; the rmtree below just skips it
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    except Exception:return True
    return True
def sweep_stale_attachment_copies(tmp_root=None):
    """Removes decrypted copies left by an earlier run that did not exit cleanly (folders named for a process that is gone)."""
    import tempfile
    tmp_root=tmp_root or tempfile.gettempdir()
    n=0
    try:names=os.listdir(tmp_root)
    except Exception:return 0
    for name in names:
        m=re.match(r"^"+_ATTACHMENT_OPEN_PREFIX+r"(\d+)_",name)
        if not m or _pid_alive(int(m.group(1))):continue
        p=os.path.join(tmp_root,name)
        try:
            if os.path.islink(p) or not os.path.isdir(p):continue
            if os.name!="nt" and os.stat(p).st_uid!=os.getuid():continue
            shutil.rmtree(p,ignore_errors=True);n+=1
        except Exception:pass
    return n
def _attachment_open_dir():
    import tempfile,atexit
    st=_ATTACHMENT_OPEN_STATE
    if not st["swept"]:
        st["swept"]=True
        sweep_stale_attachment_copies()
    d=st["dir"]
    if not d or not os.path.isdir(d):
        d=tempfile.mkdtemp(prefix=f"{_ATTACHMENT_OPEN_PREFIX}{os.getpid()}_")  # 0700 on POSIX
        st["dir"]=d
        atexit.register(purge_open_attachment_copies)
    return d
def purge_open_attachment_copies():
    """Drops every decrypted copy this process made for Open (called on lock and at exit)."""
    d=_ATTACHMENT_OPEN_STATE.get("dir")
    _ATTACHMENT_OPEN_STATE["dir"]=None
    if d and os.path.isdir(d):shutil.rmtree(d,ignore_errors=True)
def _copy_attachment_plain(real,dst):
    """Writes the plain bytes of the attachment file `real` to the open binary file dst (decrypting a crypto_store stream)."""
    from Cores import crypto_store as _cs
    with open(real,"rb") as src:
        head=src.read(8)
        src.seek(0)
        if head==_cs.MAGIC:
            k=_common_db.session_key()
            if k is None:raise _common_db.DatabaseLocked(_common_db.ENCRYPTED_MESSAGE)
            for chunk in _cs.decrypt_stream(src,k):dst.write(chunk)
        else:shutil.copyfileobj(src,dst,1024*1024)
def attachment_open_copy(attachment_id,display_name=""):
    """A private plaintext copy of the attachment for the system viewer: (path, name). 0600 file in a 0700 folder."""
    _attachment_require_unlocked()
    real=resolve_attachment_file(attachment_id)
    name,ext=_attachment_copy_name(display_name,real)
    if ext in _ATTACHMENT_OPEN_BLOCKED:raise ValueError(f"\"{name}\" could run as a program, so it is not opened from here. Use Save as\u2026 and check it first.")
    import tempfile
    sub=tempfile.mkdtemp(dir=_attachment_open_dir())
    out=os.path.join(sub,name)
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    try:
        with os.fdopen(fd,"wb") as f:_copy_attachment_plain(real,f)
    except BaseException:
        try:os.remove(out)
        except OSError:pass
        raise
    return out,name
def _open_with_system(path):
    if os.name=="nt":
        os.startfile(path)  # noqa - Windows only
        return
    from Cores.Update import recovery as _recovery
    ok,msg=_recovery.open_with_desktop(path)
    if not ok:raise ValueError(msg or "No application is set up to open this file.")
def open_attachment(attachment_id,display_name="",opener=None):
    """Open a file attachment with the system default application (xdg-open / os.startfile) via a private plaintext copy."""
    aid=_norm(attachment_id).lower()
    try:
        path,name=attachment_open_copy(aid,display_name)
        (opener or _open_with_system)(path)
    except Exception as e:
        _attachment_audit("attachment_open",f"{aid[:32]} refused: {e}",False)
        raise
    _attachment_audit("attachment_open",f"{aid} {name}",True)
    return {"id":aid,"name":name}
def save_attachment_copy(attachment_id,out_path,display_name=""):
    """Save as: the plain bytes of the attachment into out_path (a path from the native save dialog), written atomically."""
    from Cores import crypto_store as _cs
    aid=_norm(attachment_id).lower()
    try:
        _attachment_require_unlocked()
        real=resolve_attachment_file(aid)
        out=os.path.abspath(str(out_path or ""))
        if not out_path or os.path.isdir(out):raise ValueError("Choose a file name to save to.")
        if os.path.realpath(out)==real:raise ValueError("Choose another place to save the copy.")
        with _cs.atomic_write(out) as dst:_copy_attachment_plain(real,dst)
    except Exception as e:
        _attachment_audit("attachment_save",f"{aid[:32]} refused: {e}",False)
        raise
    _attachment_audit("attachment_save",f"{aid} {_attachment_copy_name(display_name,real)[0]} -> {os.path.basename(out)}",True)
    return out
def attachment_save_default(attachment_id,display_name=""):
    """(suggested file name, extension) for the Save as dialog."""
    real=resolve_attachment_file(attachment_id)
    return _attachment_copy_name(display_name,real)
_SAN_BLOCK_NAMES=("script","style","iframe","object","embed","applet","frameset","noscript","template","svg","math","form","textarea","select","title")
_SAN_BLOCK_OPEN_RX=re.compile(r"<\s*("+"|".join(_SAN_BLOCK_NAMES)+r")\b",re.I)
_SAN_BLOCK_CLOSE_RX=re.compile(r"<\s*/\s*("+"|".join(_SAN_BLOCK_NAMES)+r")\s*>",re.I)
_SAN_BLOCK_CLOSE_BY_NAME={name:re.compile(r"<\s*/\s*"+name+r"\s*>",re.I) for name in _SAN_BLOCK_NAMES}
_SAN_TAG_RX=re.compile(r"<\s*/?\s*(?:script|style|iframe|frame|frameset|object|embed|applet|meta|link|base|form|input|textarea|select|option|svg|math|noscript|template|portal)\b[^>]*>",re.I)
_SAN_TAG_START_RX=re.compile(r"<[a-zA-Z]")
_SAN_TAG_SPECIAL_RX=re.compile(r"""[>"']""")
_SAN_ON_ATTR_RX=re.compile(r"""(?<![\w-])on[a-zA-Z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""",re.I)
_SAN_URL_ATTR_RX=re.compile(r"""((?:href|src|action|formaction|xlink:href|background|poster)\s*=\s*)(?:"\s*(?:javascript|vbscript|data\s*:\s*text)[^"]*"|'\s*(?:javascript|vbscript|data\s*:\s*text)[^']*'|(?:javascript|vbscript):[^\s>]*)""",re.I)
_SAN_SRCDOC_RX=re.compile(r"""(?<![\w-])(?:srcdoc|formaction)\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""",re.I)
def _san_remove_blocks(text):
    last_closer={}
    for match in _SAN_BLOCK_CLOSE_RX.finditer(text):last_closer[match.group(1).lower()]=match.start()
    if not last_closer:return text
    parts=[]
    kept_from=0
    position=0
    bracket=text.find(">")
    while bracket!=-1:
        opener=_SAN_BLOCK_OPEN_RX.search(text,position)
        if opener is None:break
        name=opener.group(1).lower()
        position=opener.start()+1
        if opener.start()>=last_closer.get(name,-1):continue
        if bracket<opener.end():bracket=text.find(">",opener.end())
        if bracket==-1 or bracket+1>last_closer[name]:continue
        closer=_SAN_BLOCK_CLOSE_BY_NAME[name].search(text,bracket+1)
        parts.append(text[kept_from:opener.start()])
        kept_from=position=closer.end()
    parts.append(text[kept_from:])
    return "".join(parts)
def _san_tag_ends(text):
    specials=[match.start() for match in _SAN_TAG_SPECIAL_RX.finditer(text)]
    count=len(specials)
    ends=[-1]*(count+1)
    following={'"':count,"'":count}
    for index in range(count-1,-1,-1):
        character=text[specials[index]]
        if character==">":
            ends[index]=specials[index]
            continue
        partner=following[character]
        following[character]=index
        quoted_end=ends[partner+1] if partner<count else -1
        ends[index]=quoted_end if quoted_end!=-1 else ends[index+1]
    return specials,ends
def _san_clean_tag(tag_text):
    low=tag_text.lower()
    if "on" not in low and "script" not in low and "srcdoc" not in low and "formaction" not in low and "data" not in low:return tag_text
    tag_text=_SAN_ON_ATTR_RX.sub("",tag_text)
    tag_text=_SAN_SRCDOC_RX.sub("",tag_text)
    return _SAN_URL_ATTR_RX.sub(lambda match:match.group(1)+'"#"',tag_text)
def sanitize_note_html(content):
    text=content or ""
    if "<" not in text:return text
    text=_san_remove_blocks(text)
    last_bracket=text.rfind(">")
    if last_bracket<0:return text
    text=_SAN_TAG_RX.sub("",text[:last_bracket+1])+text[last_bracket+1:]
    specials,ends=_san_tag_ends(text)
    parts=[]
    position=0
    while True:
        start=_SAN_TAG_START_RX.search(text,position)
        if start is None:break
        end=ends[bisect.bisect_left(specials,start.start()+2)]
        if end==-1:break
        parts.append(text[position:start.start()])
        parts.append(_san_clean_tag(text[start.start():end+1]))
        position=end+1
    parts.append(text[position:])
    return "".join(parts)
def _unpin_note(note_id):
    meta=_load_notes_meta()
    key=_note_refs.note_ref_key(note_id=note_id)
    current=meta.get("pinned",[])
    filtered=[r for r in current if _note_refs.note_ref_key(r)!=key]
    if len(filtered)!=len(current):
        _save_notes_meta(filtered,meta.get("recent",[]),meta.get("groups",[]),meta.get("nav_collapsed_groups",[]))
def _settings_path():
    d=_common_db.data_dir()
    return os.path.join(d,"settings.json")
_SETTINGS_CACHE=None
_SETTINGS_MTIME=None
def _read_settings():
    global _SETTINGS_CACHE,_SETTINGS_MTIME
    p=_settings_path()
    try:m=os.path.getmtime(p)
    except Exception:m=None
    if _SETTINGS_CACHE is not None and m==_SETTINGS_MTIME:return _SETTINGS_CACHE
    settings=_settings_lock.read_settings(p)
    if not _settings_lock.is_unreadable(p):_SETTINGS_CACHE,_SETTINGS_MTIME=settings,m
    return settings
def _load_settings():return _settings_lock.load_settings(_settings_path())
def _write_settings(data):
    global _SETTINGS_CACHE
    _settings_lock.save_settings(_settings_path(),data)
    _SETTINGS_CACHE=None
def _norm_hex_color(v):
    s=_norm(v)
    if not s:return ""
    if re.fullmatch(r"#?[0-9a-fA-F]{6}",s):
        return s if s.startswith("#") else "#"+s
    return ""
def _auto_fg_for_bg(hexv):
    color=_norm_hex_color(hexv) or _NOTE_LINK_COLOR_DEFAULT
    h=color.lstrip("#")
    if len(h)!=6:
        return "#000000"
    try:
        r=int(h[0:2],16);g=int(h[2:4],16);b=int(h[4:6],16)
    except Exception:
        return "#000000"
    lum=(0.299*r+0.587*g+0.114*b)/255.0
    return "#000000" if lum>0.6 else "#ffffff"
def _note_ref_color():
    s=_read_settings()
    c=_norm_hex_color(s.get("note_ref_color","") if isinstance(s,dict) else "")
    return c or _pal().get("note-ref-default",_NOTE_REF_COLOR_DEFAULT)
@_settings_lock.serialized
def _set_note_ref_color_setting(hexv):
    s=_load_settings()
    if hexv:s["note_ref_color"]=hexv
    else:s.pop("note_ref_color",None)
    _write_settings(s)
def _note_text_color():
    s=_read_settings()
    c=_norm_hex_color(s.get("note_text_color","") if isinstance(s,dict) else "")
    return c or _pal().get("note-text-default","#ffffff")
@_settings_lock.serialized
def _set_note_text_color_setting(hexv):
    s=_load_settings()
    c=_norm_hex_color(hexv) or _pal().get("note-text-default","#ffffff")
    s["note_text_color"]=c
    _write_settings(s)
def _note_highlight_color():
    s=_read_settings()
    c=_norm_hex_color(s.get("note_highlight_color","") if isinstance(s,dict) else "")
    return c or _pal().get("note-highlight-default","#fff3bf")
@_settings_lock.serialized
def _set_note_highlight_color_setting(hexv):
    s=_load_settings()
    c=_norm_hex_color(hexv) or _pal().get("note-highlight-default","#fff3bf")
    s["note_highlight_color"]=c
    _write_settings(s)
def _draft_recovery_path():
    d=_common_db.data_dir()
    return os.path.join(d,"note_draft_recovery.json")
def _iter_note_refs(text):
    t=text or ""
    for m in _NOTE_REF_RX.finditer(t):
        raw=m.group(1) or ""
        if not raw:continue
        name=raw.strip()
        if not name:continue
        start=m.start(1)
        ltrim=len(raw)-len(raw.lstrip())
        rtrim=len(raw.rstrip())
        if rtrim<=ltrim:continue
        yield name,start+ltrim,start+rtrim
def _cmd_id(data):
    parts=[
        _norm(data.get("cmd_note_title","")),
        _norm(data.get("category","")),
        _norm(data.get("sub_category","")),
        _norm(data.get("description","")),
        _norm(data.get("tags","")),
        _norm(data.get("command","")),
    ]
    raw="|".join(parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12] if raw else ""
def _encode_cmd_data(data):
    if not isinstance(data,dict):return ""
    d=dict(data)
    if not _norm(d.get("cid","")):d["cid"]=_cmd_id(d)
    raw=json.dumps(d,ensure_ascii=False)
    b=base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")
    return b.rstrip("=")
def _decode_cmd_data(token):
    t=_norm(token)
    if not t:return {}
    pad="="*((4-len(t)%4)%4)
    try:
        raw=base64.urlsafe_b64decode(t+pad).decode("utf-8")
        d=json.loads(raw)
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}
def _encode_note_link_data(note,color=None):
    ref=_note_refs.normalize_note_ref(note)
    d={
        "note_id":ref.get("note_id"),
        "note_name":ref.get("note_name",""),
        "note":ref.get("note_name",""),
    }
    raw=json.dumps(d,ensure_ascii=False)
    b=base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")
    return b.rstrip("=")
def _decode_note_link_data(token):
    t=_norm(token)
    if not t:return {}
    pad="="*((4-len(t)%4)%4)
    try:
        raw=base64.urlsafe_b64decode(t+pad).decode("utf-8")
        d=json.loads(raw)
        if not isinstance(d,dict):
            return {}
        ref=_note_refs.normalize_note_ref(d)
        return {"note_id":ref.get("note_id"),"note_name":ref.get("note_name",""),"note":ref.get("note_name",""),"color":_norm_hex_color(d.get("color",""))}
    except Exception:
        return {}
def _parse_cmd_meta(meta):
    d={"cmd_note_title":"","category":"","sub_category":"","description":"","tags":""}
    for p in [x.strip() for x in (meta or "").split(",") if x.strip()]:
        if ":" not in p:continue
        k,v=p.split(":",1)
        k=(k or "").strip().lower()
        v=(v or "").strip()
        if "command note tittle" in k or "note title" in k:d["cmd_note_title"]=v
        elif k=="category":d["category"]=v
        elif "sub category" in k or "subcategory" in k:d["sub_category"]=v
        elif k=="description":d["description"]=v
        elif k=="tags":d["tags"]=v
    return d
def _cmd_meta(dbp):
    cats=set();subm={}
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            cur=con.cursor()
            for t in ("CommandsNotes","Commands"):
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(t,))
                if not cur.fetchone():continue
                cols=[c.lower() for c in _table_cols(cur,t)]
                if "category" not in cols:continue
                subcol="sub_category" if "sub_category" in cols else ("subcategory" if "subcategory" in cols else "")
                if not subcol:continue
                cur.execute(f"SELECT DISTINCT category,{subcol} FROM {t} WHERE category IS NOT NULL AND TRIM(category)!=''")
                for c,sc in cur.fetchall():
                    c=_norm(c);sc=_norm(sc)
                    if not c:continue
                    cats.add(c);subm.setdefault(c,set())
                    if sc:subm[c].add(sc)
    except Exception:pass
    cats=sorted(list(cats),key=lambda x:x.lower())
    return cats,{c:sorted(list(subm.get(c,set())),key=lambda x:x.lower()) for c in cats}
def _sig(name,htmls,group_name=""):
    s=(name or "").strip()+"\n"+_norm(group_name)+"\n"+(htmls or "")
    return hashlib.sha256(s.encode("utf-8","ignore")).hexdigest()
def _fmt_note_time(t):
    raw=_norm(t)
    if not raw:return ""
    dt=None
    try:
        dt=datetime.fromisoformat(raw.replace("Z","+00:00"))
    except Exception:
        for fmt in ("%Y-%m-%d %H:%M:%S","%Y-%m-%dT%H:%M:%S"):
            try:
                dt=datetime.strptime(raw[:19],fmt)
                break
            except Exception:
                dt=None
    if not dt:return raw.replace("T"," ")[:19]
    try:dt=dt.astimezone()
    except Exception:pass
    return dt.strftime("%H:%M %d/%m/%Y")
def _insert_note_history(cur,note_id,note_name,group_name,content,action,action_at):
    try:
        cur.execute("INSERT INTO NotesHistory(note_id,note_name,group_name,content,action,action_at) VALUES(?,?,?,?,?,?)",(note_id,note_name,group_name,content,action,action_at))
    except Exception:pass
def _insert_cmd_history(cur,cmd_id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,action,action_at):
    try:
        cur.execute("INSERT INTO CommandsHistory(cmd_id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,action,action_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(cmd_id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,action,action_at))
    except Exception:pass
_ARCHIVE_COLUMNS=("archived_at","archived_reason","last_used_at")
def _load_notes(dbp,include_archived=False,note_id=None):
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            _ensure_schema(con)
            cur=con.cursor()
            cols=set(_table_cols(cur,"Notes"))
            sel=["id","note_name"]
            if "group_name" in cols:sel.append("group_name")
            if "tags" in cols:sel.append("tags")
            sel+=["content","created_at","updated_at"]
            extra=[c for c in _ARCHIVE_COLUMNS if c in cols]
            where=[];args=[]
            if "archived_at" in cols and not include_archived:where.append("(archived_at IS NULL OR archived_at='')")
            if note_id is not None:where.append("id=?");args.append(int(note_id))
            cur.execute("SELECT "+",".join(sel+extra)+" FROM Notes"+(" WHERE "+" AND ".join(where) if where else "")+" ORDER BY updated_at DESC",args)
            rows=cur.fetchall()
        out=[]
        for r in rows:
            i=0
            rid=r[i];i+=1
            note_name=r[i];i+=1
            group_name=(r[i] if "group_name" in sel else "");i+=1 if "group_name" in sel else 0
            tags=(r[i] if "tags" in sel else "");i+=1 if "tags" in sel else 0
            content=r[i] if i<len(r) else "";i+=1
            created_at=r[i] if i<len(r) else "";i+=1
            updated_at=r[i] if i<len(r) else "";i+=1
            row={"id":rid,"note_name":(note_name or "").strip(),"group_name":_norm(group_name),"tags":_norm(tags),"content":content or "","created_at":created_at or "","updated_at":updated_at or ""}
            for c in extra:row[c]=r[i] or "";i+=1
            row["archived"]=bool(row.get("archived_at"))
            out.append(row)
        return out
    except Exception as e:
        _log("[!]",f"Load notes failed ({e})")
        return []
def note_by_id(note_id,dbp=None):
    found=_load_notes(dbp or _db_path(),True,int(note_id))
    return found[0] if found else None
def _load_note_commands(dbp,note_id=None,note_name=""):
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            _ensure_schema(con);_ensure_cmd_schema(con)
            cur=con.cursor()
            rows=[]
            if note_id is not None:
                try:
                    cur.execute("SELECT cmd_note_title,category,sub_category,description,tags,command,command_type FROM Commands WHERE note_id=? ORDER BY id",(int(note_id),))
                    rows=cur.fetchall()
                except Exception:rows=[]
            if not rows and _norm(note_name):
                cur.execute("SELECT cmd_note_title,category,sub_category,description,tags,command,command_type FROM Commands WHERE note_name=? ORDER BY id",(_norm(note_name),))
                rows=cur.fetchall()
        out=[]
        for r in rows:
            d={"cmd_note_title":_norm(r[0] if len(r)>0 else ""),"category":_norm(r[1] if len(r)>1 else ""),"sub_category":_norm(r[2] if len(r)>2 else ""),"description":_norm(r[3] if len(r)>3 else ""),"tags":_norm(r[4] if len(r)>4 else ""),"command":(r[5] if len(r)>5 else "") or "","command_type":_norm(r[6] if len(r)>6 else "") or "other"}
            if _norm(d.get("command","")):d["cid"]=_cmd_id(d);out.append(d)
        return out
    except Exception as e:
        _log("[!]",f"Load note commands failed ({e})")
        return []
def _recycle_note(cur,note_id,now,group_info=None):
    nid=int(note_id)
    cur.execute("SELECT note_name,group_name,tags,content,created_at,updated_at,archived_at,archived_reason,last_used_at FROM Notes WHERE id=?",(nid,))
    row=cur.fetchone()
    if not row:raise ValueError("Note not found.")
    note_name,group_name,tags,content,created_at,updated_at,archived_at,archived_reason,last_used_at=(value or "" for value in row)
    _insert_note_history(cur,nid,note_name,group_name,content,"delete",now)
    commands=[]
    cur.execute("SELECT id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,created_at,updated_at,command_type,noise_level,archived_at,archived_reason,last_used_at FROM Commands WHERE note_id=? ORDER BY id",(nid,))
    for found in cur.fetchall():
        _insert_cmd_history(cur,*found[:9],"delete",now)
        commands.append({"id":found[0],"note_id":found[1],"note_name":found[2],"cmd_note_title":found[3],"category":found[4],"sub_category":found[5],"description":found[6],"tags":found[7],"command":found[8],"created_at":found[9] or "","updated_at":found[10] or "","command_type":found[11] or "other","noise_level":found[12] or "normal","archived_at":found[13] or "","archived_reason":found[14] or "","last_used_at":found[15] or ""})
    note={"id":nid,"note_name":note_name,"group_name":group_name,"tags":tags,"content":content,"created_at":created_at,"updated_at":updated_at,"archived_at":archived_at,"archived_reason":archived_reason,"last_used_at":last_used_at}
    payload={"note":note,"commands":commands,"targets":_note_targets.links_of_note(cur,nid),"position":_note_order.note_position(cur,nid),"group_order":_note_order.chain_rows(cur,group_name)}
    if group_info:payload["group_info"]=group_info
    _recycle_bin.put_entry_cur(cur,_recycle_bin.TYPE_NOTE,note_name,payload,source="Notes",entity_key=str(nid),deleted_at=now,expires_at=_recycle_bin.expires_text())
    cur.execute("DELETE FROM Commands WHERE note_id=?",(nid,))
    _note_targets.remove_note(cur,nid)
    _note_order.drop_note(cur,nid)
    cur.execute("DELETE FROM Notes WHERE id=?",(nid,))
def _delete_note(dbp,name):
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            _ensure_schema(con);_ensure_cmd_schema(con)
            cur=con.cursor()
            cur.execute("SELECT id FROM Notes WHERE note_name=?",(name,))
            found=cur.fetchone()
            if not found:return False
            nid=int(found[0])
            _recycle_note(cur,nid,datetime.now(timezone.utc).isoformat())
        _unpin_note(nid)
        return True
    except Exception as e:
        _log("[!]",f"Delete note failed ({e})")
        return False
def linked_from_notes(dbp,target,notes=None):
    if not isinstance(target,dict):return []
    if notes is None:notes=_load_notes(dbp)
    tid=target.get("id",None);tn=_norm(target.get("note_name",""))
    out=[];seen=set()
    for n in notes:
        try:
            if tid is not None and int(n.get("id"))==int(tid):continue
        except Exception:
            pass
        if tn and _kci(n.get("note_name",""))==_kci(tn):continue
        content=n.get("content","") or ""
        matched=False
        for m in re.finditer(re.escape(_NOTE_LINK_ANCHOR)+r"([A-Za-z0-9_-]+)",content):
            data=_decode_note_link_data(m.group(1))
            did=_note_refs.note_ref_id(data);dn=_note_refs.note_ref_name(data)
            try:
                if tid is not None and did is not None and int(did)==int(tid):matched=True
            except Exception:
                pass
            if not matched and tn and dn and _kci(dn)==_kci(tn):matched=True
            if matched:break
        if matched:
            ref=_note_refs.serialize_note_ref(note_id=n.get("id"),note_name=n.get("note_name",""))
            key=_note_refs.note_ref_key(ref)
            if key and key not in seen:seen.add(key);out.append(n)
    return out
def note_link_graph():
    dbp=_db_path()
    notes=_load_notes(dbp)
    ids={n["id"] for n in notes}
    nodes=[{"id":n["id"],"note_name":n["note_name"],"group_name":n["group_name"],"index":is_index_note(n.get("content",""))} for n in notes]
    edges=[];seen=set();lookup=_note_lookup(notes)
    for n in notes:
        content=render_index_blocks(n.get("content","") or "",notes,n["id"],n["note_name"],dbp)
        covered={hit["id"] for block in _INDEX_BLOCK_RX.findall(content) for hit in [_resolve_link(_decode_note_link_data(t),lookup) for t in re.findall(re.escape(_NOTE_LINK_ANCHOR)+r"([A-Za-z0-9_-]+)",block)] if hit}
        for m in re.finditer(re.escape(_NOTE_LINK_ANCHOR)+r"([A-Za-z0-9_-]+)",content):
            hit=_resolve_link(_decode_note_link_data(m.group(1)),lookup)
            did=hit["id"] if hit else None
            if did is None or did not in ids or did==n["id"]:continue
            key=(n["id"],did)
            if key in seen:continue
            seen.add(key);edges.append({"source":n["id"],"target":did,"index":did in covered})
    return {"nodes":nodes,"edges":edges}
def group_summary_text(notes):
    names=[_norm(n.get("note_name","")) for n in (notes or []) if _norm(n.get("note_name",""))]
    if not names:return "No notes"
    head=", ".join(names[:3])
    if len(names)>3:head+=f", +{len(names)-3} more"
    return head
def group_full_text(notes):
    names=[_norm(n.get("note_name","")) for n in (notes or []) if _norm(n.get("note_name",""))]
    return ", ".join(names)
def apply_group_update(dbp,notes,target_group,action):
    rows=[]
    for n in notes or []:
        try:nid=int(n.get("id"))
        except Exception:continue
        rows.append({"id":nid,"note_name":_norm(n.get("note_name","")),"content":n.get("content","") or "","moved":_kci(n.get("group_name",""))!=_kci(target_group)})
    if not rows:return 0,[]
    target=_norm(target_group)
    now=datetime.now(timezone.utc).isoformat()
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=con.cursor()
        for row in rows:
            cur.execute("UPDATE Notes SET group_name=?,updated_at=? WHERE id=?",(target,now,int(row["id"])))
            if action!="group_rename" and row["moved"]:_note_order.drop_note(cur,row["id"])
            _insert_note_history(cur,row["id"],row["note_name"],target,row["content"],action,now)
    return len(rows),[r["id"] for r in rows]
_NAV_UNGROUPED_KEY="__ungrouped__"
def _nav_group_key(g):
    g=_norm(g)
    return _NAV_UNGROUPED_KEY if not g or _kci(g)==_NAV_UNGROUPED_KEY else _kci(g)
def _store_meta(meta,groups=None,collapsed=None):
    return _save_notes_meta(meta.get("pinned",[]),meta.get("recent",[]),meta.get("groups",[]) if groups is None else groups,meta.get("nav_collapsed_groups",[]) if collapsed is None else collapsed)
def ensure_group_meta(name):
    grp=_norm(name)
    if not grp:return ""
    meta=_load_notes_meta()
    known=meta["groups"]+[n["group_name"] for n in _load_notes(_db_path(),True) if n["group_name"]]
    hit=next((g for g in known if _kci(g)==_kci(grp)),None)
    if hit and any(_kci(g)==_kci(grp) for g in meta["groups"]):return hit
    _store_meta(meta,groups=meta["groups"]+[hit or grp])
    return hit or grp
def rename_group(dbp,old_group,new_group):
    old=_norm(old_group);new=_norm(new_group)
    if not old:raise ValueError("Ungrouped notes cannot be renamed. Move a note into a named group instead.")
    if not new:raise ValueError("Group name is required.")
    if old==new:return 0
    case_only=_kci(old)==_kci(new)
    existing=_load_notes(dbp,True)
    notes=[n for n in existing if _kci(n["group_name"])==_kci(old)]
    merging=not case_only and any(_kci(n["group_name"])==_kci(new) for n in existing)
    changed=apply_group_update(dbp,notes,new,"group_rename")[0] if notes else 0
    meta=_load_notes_meta()
    groups=[new if case_only and _kci(g)==_kci(old) else g for g in meta["groups"] if case_only or _kci(g)!=_kci(old)]
    if not any(_kci(g)==_kci(new) for g in groups):groups.append(new)
    collapsed=[(new if _nav_group_key(c)==_kci(old) else c) for c in meta["nav_collapsed_groups"]]
    _store_meta(meta,groups=groups,collapsed=collapsed)
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=con.cursor()
        _note_order.rename_path(cur,_group_names(cur),old,new)
        if merging:_note_order.append_notes(cur,[n["id"] for n in notes])
    return changed
def move_note_to_group(dbp,note_id,target_group):
    note=next((n for n in _load_notes(dbp,True) if int(n["id"])==int(note_id)),None)
    if not note:raise ValueError("Note not found.")
    target=_norm(target_group)
    if target:target=ensure_group_meta(target) or target
    if _kci(target)==_kci(note["group_name"]) and target==note["group_name"]:return 0
    return apply_group_update(dbp,[note],target,"group_move" if target else "ungroup")[0]
DELETE_GROUP_WORD="CONFIRM"
def _group_names(cur,meta=None):
    cur.execute("SELECT DISTINCT group_name FROM Notes")
    return _dedupe_ci(list((meta or _load_notes_meta())["groups"])+[row[0] or "" for row in cur.fetchall()])
def _group_is_inside(name,group,nested):
    if _kci(name)==_kci(group):return True
    key=_note_order.path_key(group)
    return bool(nested) and key==_kci(group) and _note_order.path_key(name).startswith(key+"/")
def _count_text(count,word):return f"{count} {word}{'' if count==1 else 's'}"
def _group_delete_plan(cur,meta,group,nested):
    key=_kci(group)
    if not key or key==_NAV_UNGROUPED_KEY:raise ValueError("Ungrouped notes are not a group. Choose a named group.")
    names=[name for name in _group_names(cur,meta) if _group_is_inside(name,group,nested)]
    if not names:raise ValueError("Group not found.")
    cur.execute("SELECT id,group_name,archived_at FROM Notes ORDER BY id")
    notes=[(int(row[0]),_norm(row[1]),bool(_norm(row[2]))) for row in cur.fetchall() if _norm(row[1]) and _group_is_inside(row[1],group,nested)]
    pinned={_note_refs.note_ref_id(ref) for ref in meta["pinned"]}
    nodes=[node for node in _note_order.tree_nodes(names,nested).values() if _group_is_inside(node["name"],group,nested)]
    subgroups=[node["name"] for node in nodes if node["key"]!=key]
    token=hashlib.sha256(json.dumps([sorted(_kci(name) for name in names),[[row[0],row[2]] for row in notes]]).encode("utf-8")).hexdigest()[:16]
    return {"group":next((name for name in names if _kci(name)==key),_norm(group)),"notes":len(notes),"archived":sum(1 for row in notes if row[2]),"pinned":sum(1 for row in notes if row[0] in pinned),"subgroups":subgroups,"note_ids":[row[0] for row in notes],"empty":not notes and not subgroups,"token":token,"rows":notes,"names":names,"keys":[key]+[node["key"] for node in nodes if node["key"]!=key]}
def group_delete_plan(group_name):
    nested=sidebar_prefs()["nested"]
    with _common_db.connection(_db_path(),timeout=5) as con:
        _ensure_schema(con)
        plan=_group_delete_plan(con.cursor(),_load_notes_meta(),group_name,nested)
    return {name:plan[name] for name in ("group","notes","archived","pinned","subgroups","note_ids","empty","token")}
def _commit_with_meta(con,meta,before):
    path=_notes_meta_path()
    stored=_doc_store.active(path)
    data={"pinned":_note_refs.dedupe_note_refs(meta["pinned"]),"recent":_note_refs.dedupe_note_refs(meta["recent"]),"groups":_dedupe_ci(meta["groups"]),"nav_collapsed_groups":_dedupe_ci(meta["nav_collapsed_groups"])}
    if stored:_doc_store.put_raw(_doc_store.rel_name(path),json.dumps(data,ensure_ascii=False,indent=2),con=con)
    elif not _write_json(path,data):raise ValueError("Could not save the list of groups, so nothing was changed.")
    try:con.commit()
    except Exception:
        if not stored:_write_json(path,before)
        raise
def _begin(con):
    con.commit()
    con.execute("BEGIN IMMEDIATE")
    return con.cursor()
def _group_info(meta,styles,name,keys):
    wanted=[key for key in _note_order.chain_keys(name) if key in keys]
    return {"declared":[group for group in meta["groups"] if _kci(group) in wanted],"styles":{key:styles[key] for key in wanted if key in styles}}
def delete_group(group_name,confirm="",expected=""):
    nested=sidebar_prefs()["nested"];styles=_sb_group_styles(_sb_dict().get("group_styles"))
    with _common_db.connection(_db_path(),timeout=5) as con:
        _ensure_schema(con);_ensure_cmd_schema(con)
        cur=_begin(con)
        before=_load_notes_meta()
        plan=_group_delete_plan(cur,before,group_name,nested)
        if _norm(expected) and _norm(expected)!=plan["token"]:raise ValueError("This group changed since the dialog was opened. Nothing was deleted. Check it and try again.")
        if not plan["empty"] and (confirm.strip() if isinstance(confirm,str) else "")!=DELETE_GROUP_WORD:
            raise ValueError(f"The group {plan['group']} is not empty: {_count_text(plan['notes'],'note')} ({plan['archived']} archived, {plan['pinned']} pinned) and {_count_text(len(plan['subgroups']),'sub group')}. Confirm with {DELETE_GROUP_WORD} to move them to the Recycle Bin.")
        now=datetime.now(timezone.utc).isoformat();keys=set(plan["keys"]);gone=set(plan["note_ids"]);covered=set()
        for note_id,name,_archived in plan["rows"]:
            covered.update(_note_order.chain_keys(name))
            _recycle_note(cur,note_id,now,_group_info(before,styles,name,keys))
        for name in plan["names"]:
            if plan["empty"] or _kci(name) in covered:continue
            _recycle_bin.put_entry_cur(cur,_recycle_bin.TYPE_NOTE_GROUP,name,{"group":name,"group_order":_note_order.chain_rows(cur,name),"group_info":_group_info(before,styles,name,keys)},source="Notes",entity_key=_kci(name),deleted_at=now,expires_at=_recycle_bin.expires_text())
        _note_order.drop_groups(cur,keys)
        meta={"pinned":[ref for ref in before["pinned"] if _note_refs.note_ref_id(ref) not in gone],"recent":before["recent"],"groups":[group for group in before["groups"] if _kci(group) not in keys],"nav_collapsed_groups":[group for group in before["nav_collapsed_groups"] if _nav_group_key(group) not in keys]}
        _commit_with_meta(con,meta,before)
    for key in keys:move_group_style(key,"")
    return {"group":plan["group"],"notes":plan["notes"],"subgroups":len(plan["subgroups"]),"note_ids":plan["note_ids"]}
def restore_group_info(group_info):
    info=group_info if isinstance(group_info,dict) else {}
    meta=_load_notes_meta();have={_kci(group) for group in meta["groups"]}
    missing=[group for group in _dedupe_ci([name for name in info.get("declared") or [] if isinstance(name,str)]) if _kci(group) not in have]
    if missing:_store_meta(meta,groups=meta["groups"]+missing)
    current=_sb_group_styles(_sb_dict().get("group_styles"))
    for key,style in _sb_group_styles(info.get("styles")).items():
        if key not in current:set_group_style(key,style["color"],style["icon"])
def _with_order(work):
    with _common_db.connection(_db_path(),timeout=5) as con:
        _ensure_schema(con)
        return work(_begin(con))
def reorder_groups(parent,names,nested=True):
    def work(cur):
        _note_order.set_group_order(cur,_group_names(cur),parent,names,bool(nested))
        return _note_order.group_positions(cur,_note_order.scope_of(nested))
    return _with_order(work)
def place_group(group_name,anchor,after=False,nested=True):
    def work(cur):
        _note_order.place_group(cur,_group_names(cur),group_name,anchor,bool(after),bool(nested))
        return _note_order.group_positions(cur,_note_order.scope_of(nested))
    return _with_order(work)
def reorder_notes(group,note_ids):
    return _with_order(lambda cur:_note_order.set_note_order(cur,group,note_ids))
def place_note(note_id,anchor_id,after=False):
    return _with_order(lambda cur:_note_order.place_note(cur,int(note_id),int(anchor_id),bool(after)))
def sync_order(note_ids=None,group_names=None,nested=True):
    rank={};group_rank={}
    for value in note_ids if isinstance(note_ids,(list,tuple)) else []:
        if isinstance(value,int) and not isinstance(value,bool):rank.setdefault(value,len(rank))
    for name in group_names if isinstance(group_names,(list,tuple)) else []:
        if isinstance(name,str):group_rank.setdefault(_kci(name),len(group_rank))
    def work(cur):
        _note_order.sync_notes(cur,rank)
        _note_order.sync_groups(cur,_group_names(cur),bool(nested),group_rank)
    _with_order(work)
def start_manual_order(note_ids=None,group_names=None):
    sync_order(note_ids,group_names,sidebar_prefs()["nested"])
    return _sb_update(lambda sb:sb.__setitem__("manual",True))
def move_group(group_name,new_parent="",anchor="",after=False):
    group=_norm(group_name);key=_kci(group);parts=_note_order.path_parts(group)
    if not parts or key==_NAV_UNGROUPED_KEY:raise ValueError("Ungrouped notes are not a group. Choose a named group.")
    with _common_db.connection(_db_path(),timeout=5) as con:
        _ensure_schema(con)
        cur=_begin(con)
        before=_load_notes_meta();names=_group_names(cur,before);nodes=_note_order.tree_nodes(names,True)
        parent=nodes.get(_kci(new_parent)) or nodes.get(_note_order.path_key(new_parent)) if _norm(new_parent) else None
        if _norm(new_parent) and not parent:raise ValueError("The group to move into was not found.")
        inside=[name for name in names if _group_is_inside(name,group,True)]
        if not inside:raise ValueError("Group not found.")
        if parent and _group_is_inside(parent["name"],group,True):raise ValueError("A group cannot be moved into itself.")
        destination="/".join((_note_order.path_parts(parent["name"]) if parent else [])+parts[-1:])
        def renamed(name):return destination if _kci(name)==key else "/".join(_note_order.path_parts(destination)+_note_order.path_parts(name)[len(parts):])
        jobs={_kci(name):renamed(name) for name in inside} if _kci(destination)!=key else {}
        pairs=[(node["key"],_kci(renamed(node["name"]))) for node in _note_order.tree_nodes(inside,True).values() if _group_is_inside(node["name"],group,True)] if jobs else []
        if jobs and _kci(destination) in _note_order.tree_nodes([name for name in names if _kci(name) not in jobs],True):raise ValueError(f"A group named {parts[-1]} already exists there.")
        now=datetime.now(timezone.utc).isoformat();changed=0
        cur.execute("SELECT id,group_name FROM Notes")
        for note_id,name in cur.fetchall():
            target=jobs.get(_kci(name)) if _norm(name) else None
            if not target:continue
            cur.execute("UPDATE Notes SET group_name=?,updated_at=? WHERE id=?",(target,now,int(note_id)))
            cur.execute("INSERT INTO NotesHistory(note_id,note_name,group_name,content,action,action_at) SELECT id,note_name,group_name,content,'group_rename',? FROM Notes WHERE id=?",(now,int(note_id)))
            changed+=1
        if jobs:
            _note_order.drop_groups(cur,[key])
            _note_order.rename_groups(cur,pairs)
        moved=dict(pairs)
        meta=dict(before,groups=[jobs.get(_kci(name),name) for name in before["groups"]],nav_collapsed_groups=[moved.get(_nav_group_key(name),name) for name in before["nav_collapsed_groups"]])
        if _norm(anchor):
            after_names=_group_names(cur,meta)
            _note_order.sync_groups(cur,after_names,True)
            _note_order.place_group(cur,after_names,destination,anchor,bool(after),True)
        _commit_with_meta(con,meta,before)
    for old,new in pairs:move_group_style(old,new)
    return {"group":destination,"changed":changed}
def collapsed_group_keys():
    return [_nav_group_key(c) for c in _load_notes_meta().get("nav_collapsed_groups",[])]
def set_group_collapsed(group_name,collapsed):
    grp=_norm(group_name);key=_nav_group_key(grp)
    meta=_load_notes_meta()
    rows=[c for c in meta["nav_collapsed_groups"] if _nav_group_key(c)!=key]
    if collapsed:rows.append(grp or _NAV_UNGROUPED_KEY)
    _store_meta(meta,collapsed=rows)
    return bool(collapsed)
_CMD_BOX_CMD_MIN_H=72
_CMD_BOX_CMD_DEFAULT_H=86
_CMD_BOX_CMD_MAX_H=180
def _cmd_box_height_clamp(v):
    try:n=int(v)
    except Exception:n=_CMD_BOX_CMD_DEFAULT_H
    return max(_CMD_BOX_CMD_MIN_H,min(_CMD_BOX_CMD_MAX_H,n))
def _cmd_box_command_height():
    s=_read_settings()
    n=s.get("note",{}) if isinstance(s,dict) and isinstance(s.get("note",{}),dict) else {}
    return _cmd_box_height_clamp(n.get("cmd_box_command_height",_CMD_BOX_CMD_DEFAULT_H))
_NOTE_BOOL_PREFS=("editor_maximized","editor_outline","suggest_title","suggest_tags","auto_pairs_off","editor_bubble_off","editor_toolbar_more")
_TOOLBAR_ID_RX=re.compile(r"^[a-z][a-zA-Z0-9.]{0,39}$")
def _toolbar_main(v):
    """The pinned main-bar tools of the note editor: a list of command ids, or None for the default bar. The UI drops ids it does not know."""
    if not isinstance(v,(list,tuple)):return None
    out=[]
    for x in v:
        if isinstance(x,str) and _TOOLBAR_ID_RX.match(x) and x not in out:out.append(x)
    return out[:40]
_NOTE_RECENT_COLORS_MAX=12
def _note_prefs_dict():
    s=_read_settings()
    n=s.get("note",{}) if isinstance(s,dict) else {}
    return n if isinstance(n,dict) else {}
def _recent_colors(v):
    out=[]
    for c in (v if isinstance(v,(list,tuple)) else []):
        h=(_norm_hex_color(c) or "").lower()
        if h and h not in out:out.append(h)
    return out[:_NOTE_RECENT_COLORS_MAX]
def _draw_width(v):
    try:n=int(v)
    except Exception:n=2
    return n if n in (1,2,3,4) else 2
def editor_prefs():
    s=_read_settings()
    s=s if isinstance(s,dict) else {}
    n=_note_prefs_dict()
    out={"note_ref_color":_note_ref_color(),"note_text_color":_norm_hex_color(s.get("note_text_color","")),"note_highlight_color":_norm_hex_color(s.get("note_highlight_color","")),"cmd_box_command_height":_cmd_box_command_height(),"cmd_box_min":_CMD_BOX_CMD_MIN_H,"cmd_box_max":_CMD_BOX_CMD_MAX_H}
    # Pro editor preferences (all under settings.json "note"). The suggestion toggles are opt-in: off unless the user turned them on.
    for k in _NOTE_BOOL_PREFS:out[k]=n.get(k) is True
    # Privacy default: remote (http/https) images in notes are not fetched until clicked, unless the user turns this off.
    out["block_remote_images"]=n.get("block_remote_images") is not False
    out["recent_colors"]=_recent_colors(n.get("recent_colors"))
    out["draw_color"]=(_norm_hex_color(n.get("draw_color","")) or "#f03e3e").lower()
    out["draw_width"]=_draw_width(n.get("draw_width",2))
    out["toolbar_main"]=_toolbar_main(n.get("toolbar_main"))
    return out
def set_editor_pref(key,value):
    global _SETTINGS_CACHE
    k=_norm(key)
    def note_set(d,name,v):
        n=dict(d.get("note",{})) if isinstance(d.get("note",{}),dict) else {}
        n[name]=v;d["note"]=n
    def mut(d):
        if k=="note_text_color":d[k]=_norm_hex_color(value) or _pal().get("note-text-default","#ffffff")
        elif k=="note_highlight_color":d[k]=_norm_hex_color(value) or _pal().get("note-highlight-default","#fff3bf")
        elif k=="note_ref_color":
            if _norm_hex_color(value):d[k]=_norm_hex_color(value)
            else:d.pop(k,None)
        elif k in _NOTE_BOOL_PREFS:note_set(d,k,value is True)
        elif k=="block_remote_images":note_set(d,k,value is not False)
        elif k=="recent_colors":note_set(d,k,_recent_colors(value))
        elif k=="draw_color":note_set(d,k,(_norm_hex_color(value) or "#f03e3e").lower())
        elif k=="draw_width":note_set(d,k,_draw_width(value))
        elif k=="toolbar_main":
            t=_toolbar_main(value)
            if t is None:
                n=dict(d.get("note",{})) if isinstance(d.get("note",{}),dict) else {}
                n.pop(k,None);d["note"]=n
            else:note_set(d,k,t)
        else:note_set(d,"cmd_box_command_height",_cmd_box_height_clamp(value))
    if k not in ("note_text_color","note_highlight_color","note_ref_color","cmd_box_command_height","recent_colors","draw_color","draw_width","toolbar_main","block_remote_images")+_NOTE_BOOL_PREFS:raise ValueError(f"Unknown editor preference: {k}")
    _settings_lock.update_json(_settings_path(),mut)
    _SETTINGS_CACHE=None
    return editor_prefs()
# ---- Notes sidebar: one payload for the whole left bar (a single DB read), its UI preferences (settings.json "note"."sidebar"),
# per-group colour/icon, pinned order, recently opened notes and the content search. Per-note facts are cached on (id, updated_at, size).
_SB_VIEWS=("groups","tags","recent","targets")
_SB_SORTS=("name","edited","created")
_SB_DIRS=("asc","desc")
_SB_DENSITIES=("comfortable","compact")
_SB_FILTERS=("pinned","findings","commands","untagged")
_SB_SCOPES=("name","tags","content")
_SB_ICONS=("folder","target","command-line","report","star","file","link","brain","search","list","home","info")
_SB_BOOL_PREFS={"nested":True,"show_recent":True,"manual":False,"desktop":True}
_SB_DESKTOP_LAYOUTS=("icons","details")
_SB_W_MIN=220
_SB_W_MAX=560
_SB_W_DEFAULT=280
_SB_RECENT_MAX=12
_SB_SEVERITIES=("critical","high","medium","low","info")
_SB_SEV_RX=re.compile(r'data-sev="(critical|high|medium|low|info)"',re.I)
_SB_CALLOUT_RX=re.compile(r'data-callout="([a-z]+)"',re.I)
_SB_CMD_TOKEN_RX=re.compile(r'src="cmdcard:([^"]+)"',re.I)
_SB_META_CACHE={}
_SB_TEXT_CACHE={}
def _sb_pick(v,allowed,default):
    s=_kci(v) if isinstance(v,str) else ""
    return s if s in allowed else default
def _sb_list(v,allowed):
    return [x for x in allowed if x in {_kci(i) for i in (v if isinstance(v,(list,tuple)) else []) if isinstance(i,str)}]
def _sb_width(v):
    try:n=int(v)
    except Exception:n=_SB_W_DEFAULT
    return max(_SB_W_MIN,min(_SB_W_MAX,n))
def _sb_group_styles(v):
    out={}
    for k,st in (v.items() if isinstance(v,dict) else []):
        key=_kci(k)
        if not key or not isinstance(st,dict):continue
        color=(_norm_hex_color(st.get("color","")) or "").lower();icon=_sb_pick(st.get("icon",""),_SB_ICONS,"")
        if color or icon:out[key]={"color":color,"icon":icon}
    return out
def _sb_dict():
    s=_note_prefs_dict().get("sidebar")
    return s if isinstance(s,dict) else {}
def sidebar_prefs():
    s=_sb_dict()
    scopes=_sb_list(s.get("scopes"),_SB_SCOPES) if "scopes" in s else ["name","tags"]
    out={"view":_sb_pick(s.get("view"),_SB_VIEWS,"groups"),"sort":_sb_pick(s.get("sort"),_SB_SORTS,"name"),"dir":_sb_pick(s.get("dir"),_SB_DIRS,"asc"),"density":_sb_pick(s.get("density"),_SB_DENSITIES,"comfortable"),"width":_sb_width(s.get("width",_SB_W_DEFAULT)),"filters":_sb_list(s.get("filters"),_SB_FILTERS),"scopes":scopes or ["name"],"group_styles":_sb_group_styles(s.get("group_styles")),"desktop_layout":_sb_pick(s.get("desktop_layout"),_SB_DESKTOP_LAYOUTS,"icons"),"width_min":_SB_W_MIN,"width_max":_SB_W_MAX}
    for k,d in _SB_BOOL_PREFS.items():out[k]=s.get(k) if isinstance(s.get(k),bool) else d
    if s.get("desktop_chosen") is not True:out["desktop"]=_SB_BOOL_PREFS["desktop"]
    return out
def _sb_update(mutate):
    global _SETTINGS_CACHE
    def mut(d):
        n=dict(d.get("note",{})) if isinstance(d.get("note",{}),dict) else {}
        sb=dict(n.get("sidebar",{})) if isinstance(n.get("sidebar",{}),dict) else {}
        mutate(sb);n["sidebar"]=sb;d["note"]=n
    _settings_lock.update_json(_settings_path(),mut)
    _SETTINGS_CACHE=None
    return sidebar_prefs()
def set_sidebar_pref(key,value):
    k=_kci(key) if isinstance(key,str) else ""
    if k=="view":v=_sb_pick(value,_SB_VIEWS,"groups")
    elif k=="sort":v=_sb_pick(value,_SB_SORTS,"name")
    elif k=="dir":v=_sb_pick(value,_SB_DIRS,"asc")
    elif k=="density":v=_sb_pick(value,_SB_DENSITIES,"comfortable")
    elif k=="width":v=_sb_width(value)
    elif k=="filters":v=_sb_list(value,_SB_FILTERS)
    elif k=="scopes":v=_sb_list(value,_SB_SCOPES) or ["name"]
    elif k=="desktop_layout":v=_sb_pick(value,_SB_DESKTOP_LAYOUTS,"icons")
    elif k in _SB_BOOL_PREFS:v=value is True
    else:raise ValueError(f"Unknown sidebar preference: {k}")
    def store(sb):
        sb[k]=v
        if k=="desktop":sb["desktop_chosen"]=True
    return _sb_update(store)
def set_group_style(group_name,color="",icon=""):
    key=_nav_group_key(group_name if isinstance(group_name,str) else "")
    c=(_norm_hex_color(color) or "").lower();i=_sb_pick(icon,_SB_ICONS,"")
    def mut(sb):
        st=_sb_group_styles(sb.get("group_styles"))
        if c or i:st[key]={"color":c,"icon":i}
        else:st.pop(key,None)
        sb["group_styles"]=st
    return _sb_update(mut)["group_styles"]
def move_group_style(old_group,new_group=""):
    """Carry a group's colour/icon to its new name (rename), or drop it (delete: new_group empty)."""
    old=_kci(old_group);new=_kci(new_group)
    if not old or old not in _sb_group_styles(_sb_dict().get("group_styles")):return False
    def mut(sb):
        st=_sb_group_styles(sb.get("group_styles"))
        cur=st.pop(old,None)
        if cur and new and new not in st:st[new]=cur
        sb["group_styles"]=st
    _sb_update(mut)
    return True
def note_epoch_ms(t):
    raw=_norm(t)
    if not raw:return 0
    dt=None
    try:dt=datetime.fromisoformat(raw.replace("Z","+00:00"))
    except Exception:
        try:dt=datetime.strptime(raw[:19].replace("T"," "),"%Y-%m-%d %H:%M:%S")
        except Exception:return 0
    try:return int(dt.timestamp()*1000)
    except Exception:return 0
def note_sidebar_meta(content):
    """Cheap facts for a note row: command cards, callouts, and the highest severity among its finding/vulnerability callouts."""
    t=content or ""
    kinds=[k.lower() for k in _SB_CALLOUT_RX.findall(t)]
    sevs={s.lower() for s in _SB_SEV_RX.findall(t)}
    findings=sum(1 for k in kinds if k in ("finding","vuln"))
    return {"cmds":len(_SB_CMD_TOKEN_RX.findall(t)),"callouts":len(kinds),"findings":findings,"sev":next((s for s in _SB_SEVERITIES if s in sevs),"")}
_SB_WORD_CACHE={}
_SB_TAG_RX=re.compile(r"<[^>]*>")
def note_word_count(content):return len(html.unescape(_SB_TAG_RX.sub(" ",content or "")).split())
def _sb_cached(cache,note,build):
    key=(note.get("updated_at",""),len(note.get("content","")),note.get("note_name",""))
    hit=cache.get(note["id"])
    if hit and hit[0]==key:return hit[1]
    v=build(note);cache[note["id"]]=(key,v)
    return v
def _sb_prune(cache,notes):
    live={n["id"] for n in notes}
    for k in [k for k in cache if k not in live]:cache.pop(k,None)
def note_search_text(content):
    """Plain text of a note for searching: the visible text plus the title and command of every command card (they live in base64 tokens)."""
    t=content or ""
    parts=[_strip_html(re.sub(r"(?i)</(?:h[1-6]|div|li|tr|td|th|blockquote|summary)>"," \n",t))]
    for tok in dict.fromkeys(_SB_CMD_TOKEN_RX.findall(t)):
        d=_decode_cmd_data(tok)
        if isinstance(d,dict):parts+=[_norm(d.get("cmd_note_title","")),_norm(d.get("command",""))]
    return "\n".join(p for p in parts if p)
def _sb_text(note):
    return _sb_cached(_SB_TEXT_CACHE,note,lambda n:note_search_text(n.get("content","")))
def target_terms(targets):
    """[{name, terms}] for the Targets view: the target name plus its distinctive values (hosts, addresses, URLs) - not ports, paths or short words."""
    out=[]
    for t in targets if isinstance(targets,(list,tuple)) else []:
        if not isinstance(t,dict):continue
        name=_norm(t.get("name",""))
        if not name:continue
        terms=[name.lower()]
        vals=t.get("values",{})
        for v in (vals.values() if isinstance(vals,dict) else []):
            s=_norm(v).lower()
            if len(s)<4 or len(s)>120 or s.startswith(("/","~","\\")) or re.fullmatch(r"[\d\s,;-]{1,6}",s) or re.fullmatch(r"[a-z]:\\.*",s):continue
            if s not in terms:terms.append(s)
        out.append({"name":name,"terms":terms})
    return out
_TERM_GRAM=4
def target_term_index(terms):
    long_terms=[];short=[];counts={}
    for position,target in enumerate(terms):
        for term in target["terms"]:
            if len(term)<_TERM_GRAM:short.append((position,term));continue
            long_terms.append((position,term))
            for gram in {term[offset:offset+_TERM_GRAM] for offset in range(len(term)-_TERM_GRAM+1)}:counts[gram]=counts.get(gram,0)+1
    grams={}
    for position,term in long_terms:
        offset=min(range(len(term)-_TERM_GRAM+1),key=lambda start:counts[term[start:start+_TERM_GRAM]])
        grams.setdefault(term[offset:offset+_TERM_GRAM],[]).append((position,term,offset))
    return {"grams":grams,"short":short}
def note_targets(note,terms,index=None):
    hay="\n".join([note.get("note_name",""),note.get("group_name",""),note.get("tags",""),_sb_text(note)]).lower()
    index=index or target_term_index(terms)
    grams=index["grams"]
    found=set()
    for start in range(len(hay)-_TERM_GRAM+1):
        for position,term,offset in grams.get(hay[start:start+_TERM_GRAM],()):
            if position not in found and start>=offset and hay.startswith(term,start-offset):found.add(position)
    found.update(position for position,term in index["short"] if position not in found and term in hay)
    return [terms[position]["name"] for position in sorted(found)]
def _profile_id(profile_id=None):return _norm(profile_id) or _target_profiles.active_profile_id()
def profile_target_rows(profile_id=None):
    data=_read_json(_target_profiles.profile_targets_json_path(_profile_id(profile_id)))
    return [t for t in data if isinstance(t,dict) and _norm(t.get("id")) and _norm(t.get("name"))] if isinstance(data,list) else []
def _target_brief(target):
    return {"id":_norm(target.get("id")),"name":_norm(target.get("name")),"status":"live" if _kci(target.get("status"))=="live" else "not_used","archived":bool(target.get("archived_at"))}
def note_target_map(profile_id=None,dbp=None):
    with _common_db.connection(dbp or _db_path(),timeout=5) as con:
        _ensure_schema(con)
        return _note_targets.target_ids_by_note(con.cursor(),_profile_id(profile_id))
def note_target_list(note_id,profile_id=None,dbp=None):
    pid=_profile_id(profile_id)
    with _common_db.connection(dbp or _db_path(),timeout=5) as con:
        _ensure_schema(con)
        ids=[link["target_id"] for link in _note_targets.links_of_note(con.cursor(),int(note_id)) if link["profile_id"]==pid]
    by_id={_norm(t.get("id")):t for t in profile_target_rows(pid)}
    return [_target_brief(by_id[i]) for i in ids if i in by_id]
def set_note_targets(note_id,target_ids,profile_id=None,dbp=None):
    pid=_profile_id(profile_id);dbp=dbp or _db_path()
    try:nid=int(note_id)
    except Exception:raise ValueError("Note not found.")
    known={_norm(t.get("id")) for t in profile_target_rows(pid)}
    wanted=[]
    for tid in target_ids if isinstance(target_ids,(list,tuple)) else []:
        tid=_norm(tid)
        if not tid or tid in wanted:continue
        if tid not in known:raise ValueError("That target is not in the active target profile.")
        wanted.append(tid)
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=con.cursor()
        cur.execute("SELECT 1 FROM Notes WHERE id=?",(nid,))
        if not cur.fetchone():raise ValueError("Note not found.")
        _note_targets.replace_note_links(cur,nid,pid,wanted)
        con.commit()
    return note_target_list(nid,pid,dbp)
def target_note_list(target_id,profile_id=None,dbp=None):
    pid=_profile_id(profile_id);dbp=dbp or _db_path()
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        ids=_note_targets.note_ids_of_target(con.cursor(),pid,target_id)
    by_id={int(n["id"]):n for n in _load_notes(dbp)}
    return [{"id":by_id[i]["id"],"note_name":by_id[i]["note_name"],"group_name":by_id[i]["group_name"],"updated_label":_fmt_note_time(by_id[i]["updated_at"])} for i in ids if i in by_id]
def recent_note_ids(live=None):
    out=[]
    for r in _load_notes_meta().get("recent",[]):
        nid=_note_refs.note_ref_id(r)
        if nid is None:continue
        nid=int(nid)
        if nid not in out and (live is None or nid in live):out.append(nid)
    return out[:_SB_RECENT_MAX]
def touch_recent(note_id,note_name=""):
    nid=int(note_id)
    meta=_load_notes_meta()
    rest=[r for r in meta.get("recent",[]) if _note_refs.note_ref_id(r) is not None and int(_note_refs.note_ref_id(r))!=nid]
    recent=[_note_refs.serialize_note_ref(note_id=nid,note_name=_norm(note_name))]+rest
    _save_notes_meta(meta.get("pinned",[]),recent[:_SB_RECENT_MAX],meta.get("groups",[]),meta.get("nav_collapsed_groups",[]))
    return recent_note_ids()
def pinned_order_ids():
    out=[]
    for r in pinned_refs():
        nid=_note_refs.note_ref_id(r)
        if nid is not None and int(nid) not in out:out.append(int(nid))
    return out
def reorder_pinned(note_ids):
    """Rewrite the pinned list in the given order. Ids that are not pinned are ignored; pinned notes left out keep their place at the end."""
    meta=_load_notes_meta()
    cur=meta.get("pinned",[])
    by_id={}
    for r in cur:
        nid=_note_refs.note_ref_id(r)
        if nid is not None:by_id.setdefault(int(nid),r)
    order=[]
    for i in note_ids if isinstance(note_ids,(list,tuple)) else []:
        try:n=int(i)
        except Exception:continue
        if n in by_id and n not in order:order.append(n)
    head=[by_id[n] for n in order]
    tail=[r for r in cur if _note_refs.note_ref_id(r) is None or int(_note_refs.note_ref_id(r)) not in order]
    _save_notes_meta(head+tail,meta.get("recent",[]),meta.get("groups",[]),meta.get("nav_collapsed_groups",[]))
    return pinned_order_ids()
def set_groups_collapsed(group_names,collapsed):
    """Collapse or expand many groups in one write (Expand all / Collapse all)."""
    group_names=[g for g in (group_names if isinstance(group_names,(list,tuple)) else []) if isinstance(g,str)]
    keys={_nav_group_key(g) for g in group_names}
    meta=_load_notes_meta()
    rows=[c for c in meta["nav_collapsed_groups"] if _nav_group_key(c) not in keys]
    if collapsed:rows+=[_norm(g) or _NAV_UNGROUPED_KEY for g in group_names if _nav_group_key(g) in keys]
    _store_meta(meta,collapsed=rows)
    return collapsed_group_keys()
def _sidebar_order(prefs):
    try:
        with _common_db.connection(_db_path(),timeout=5) as con:
            _ensure_schema(con)
            cur=con.cursor()
            if prefs["manual"]:
                names=_group_names(cur)
                if _note_order.needs_sync(cur,names,prefs["nested"]):
                    cur=_begin(con)
                    _note_order.sync_notes(cur)
                    _note_order.sync_groups(cur,names,prefs["nested"])
            return _note_order.note_positions(cur),_note_order.group_positions(cur,_note_order.scope_of(prefs["nested"]))
    except Exception as e:
        _log("[!]",f"Load note order failed ({e})")
        return {},{}
def sidebar_data(dbp,targets=None,target_links=None,include_archived=False):
    notes=_load_notes(dbp,include_archived)
    meta=_load_notes_meta()
    live={int(n["id"]) for n in notes}
    pinned=[i for i in pinned_order_ids() if i in live]
    pset=set(pinned)
    terms=target_terms(targets)
    target_names={_norm(t.get("id")):_norm(t.get("name")) for t in (targets if isinstance(targets,(list,tuple)) else []) if isinstance(t,dict) and _norm(t.get("id")) and _norm(t.get("name"))}
    sig=hashlib.sha256(json.dumps(terms,sort_keys=True).encode("utf-8")).hexdigest()
    index=target_term_index(terms) if terms else None
    prefs=sidebar_prefs()
    positions,group_order=_sidebar_order(prefs)
    rows=[]
    for n in notes:
        m=_sb_cached(_SB_META_CACHE,n,lambda x:note_sidebar_meta(x.get("content","")))
        row={"id":n["id"],"note_name":n["note_name"],"group_name":n["group_name"],"tags":n.get("tags",""),"updated_at":n["updated_at"],"updated_label":_fmt_note_time(n["updated_at"]),"updated_ts":note_epoch_ms(n["updated_at"]),"created_ts":note_epoch_ms(n["created_at"]),"pinned":int(n["id"]) in pset,"archived":bool(n.get("archived")),"position":positions.get(int(n["id"]))}
        row.update(m)
        row["words"]=_sb_cached(_SB_WORD_CACHE,n,lambda x:note_word_count(x.get("content","")))
        if terms:row["targets"]=_sb_cached(_SB_TEXT_CACHE,{"id":("t",n["id"]),"updated_at":n["updated_at"],"content":n["content"],"note_name":n["note_name"]+"\0"+n["group_name"]+"\0"+n.get("tags","")+"\0"+sig},lambda x:note_targets(n,terms,index))
        linked=[target_names[t] for t in (target_links or {}).get(int(n["id"]),[]) if t in target_names]
        if linked:row["linked_targets"]=linked
        rows.append(row)
    _sb_prune(_SB_META_CACHE,notes);_sb_prune(_SB_WORD_CACHE,notes)
    live_text=live|{("t",i) for i in live}
    for k in [k for k in _SB_TEXT_CACHE if k not in live_text]:_SB_TEXT_CACHE.pop(k,None)
    return {"notes":rows,"groups":_dedupe_ci(meta["groups"]),"collapsed":[_nav_group_key(c) for c in meta["nav_collapsed_groups"]],"pinned":pinned,"recent":recent_note_ids(live),"targets":[t["name"] for t in terms],"prefs":prefs,"group_order":group_order,"include_archived":bool(include_archived),"now":int(datetime.now(timezone.utc).timestamp()*1000)}
def _sb_snippet(text,pos,size,before=14,after=90):
    a=max(0,pos-before);b=min(len(text),pos+size+after)
    s=" ".join(text[a:b].split())
    return ("..." if a>0 else "")+s+("..." if b<len(text) else "")
def search_content(dbp,query,limit=300,include_archived=False):
    """Notes whose text contains every word of the query (case-insensitive). Returns [{id, snippet}] with the snippet around the first word found."""
    words=[w for w in _norm(query).lower().split() if w][:8]
    if not words or max(len(w) for w in words)<2:return []
    try:cap=max(1,min(1000,int(limit)))
    except Exception:cap=300
    out=[]
    for n in _load_notes(dbp,include_archived):
        text=_sb_text(n);low=text.lower()
        if not all(w in low for w in words):continue
        pos=min(low.find(w) for w in words)
        out.append({"id":n["id"],"snippet":_sb_snippet(text,pos,len(words[0]))})
        if len(out)>=cap:break
    return out
def group_rows_data(notes,group_meta,group_filter="*"):
    by_group={}
    for n in notes or []:
        grp=_norm(n.get("group_name",""))
        by_group.setdefault(grp,[]).append(n)
    for grp in list(by_group.keys()):
        by_group[grp]=sorted(by_group[grp],key=lambda n:_kci(n.get("note_name","")))
    rows=[]
    if by_group.get("") or group_filter=="":
        rows.append({"group_name":"","label":"Ungrouped","notes":by_group.get("",[]),"count":len(by_group.get("",[]))})
    groups=sorted(set(_dedupe_ci(group_meta))|{g for g in by_group if g},key=lambda s:s.lower())
    for grp in groups:
        rows.append({"group_name":grp,"label":grp,"notes":by_group.get(grp,[]),"count":len(by_group.get(grp,[]))})
    if group_filter not in ("*",None):
        rows=[r for r in rows if _kci(r.get("group_name",""))==_kci(group_filter)]
    return rows
def _split_tags(s):
    if not s:return []
    raw=str(s).replace(";",",").split(",")
    out=[];seen=set()
    for p in raw:
        t=_norm(p)
        if not t:continue
        k=t.lower()
        if k in seen:continue
        seen.add(k);out.append(t)
    return out
# cmd:edit: is NG's anchor; the original app wrote cmdedit: (and Qt may wrap the image in a span).
_CMD_CARD_A_RX=re.compile(r'<a[^>]*href="cmd[a-z]*:[^"]*"[^>]*>\s*(?:<span[^>]*>\s*)?<img[^>]*src="cmdcard:([^"]+)"[^>]*/?>\s*(?:</span>\s*)?</a>',re.I)
_CMD_CARD_IMG_RX=re.compile(r'<img[^>]*src="cmdcard:([^"]+)"[^>]*/?>',re.I)
_NOTE_LINK_A_RX=re.compile(r'<a[^>]*href="notelink:([^"]+)"[^>]*>(.*?)</a>',re.I|re.S)
_NOTE_LINK_TOKEN_RX=re.compile(r'notelink:([A-Za-z0-9_-]+)')
_LEGACY_CMD_TABLE_RX=re.compile(r'<table\b[^>]*>(?:(?!</?table\b).)*?(?:cmdedit:|cmdcopy:|cmddelete:)([A-Za-z0-9_-]+)(?:(?!</?table\b).)*?</table>',re.I|re.S)
_LEGACY_C_BLOCK_RX=re.compile(r'(?:<|&lt;)C\s*\[(.*?)\]\s*(?:>|&gt;)(.*?)(?:<|&lt;)/C\s*(?:>|&gt;)',re.I|re.S)
_NOTE_IMAGES_SRC_RX=re.compile(r'(<img\b[^>]*?\bsrc=")([^"]*?[\\/]NoteImages[\\/]([^"\\/]+))(")',re.I)
_NOTE_REF_HTML_RX=re.compile(r"-Notename-([^\r\n<>-]+)-",re.I)
def _cmd_card_token_html(d):
    token=_encode_cmd_data(d)
    return f'<a href="cmd:edit:{token}"><img src="cmdcard:{token}" width="320" height="90" /></a>'
def _legacy_table_repl(m):
    block=m.group(0)
    if "cmdcard:" in block.lower():return block
    d=_decode_cmd_data(m.group(1))
    return _cmd_card_token_html(d) if _norm(d.get("command","")) else block
def upgrade_legacy_content(content,note_name=""):
    """Turn the original app's command formats into NG cards: <C [meta]>..</C> text blocks, the old command tables (cmdedit:/cmdcopy: anchors) and cmdedit: image anchors."""
    t=content or ""
    low=t.lower()
    if "<head" in low or "<!doctype" in low:
        # Qt's toHtml() wraps the note in a full document whose <style> would leak into the whole page once inserted.
        m=re.search(r"<body\b[^>]*>(.*)</body>",t,re.I|re.S)
        if m:t=m.group(1).strip("\r\n");low=t.lower()
    if "cmd" in low:t=_LEGACY_CMD_TABLE_RX.sub(_legacy_table_repl,t)
    if "c [" in low or "c[" in low:
        def crepl(m):
            body=_strip_html(re.sub(r"</(?:div|li|h[1-6])\s*>","\n",m.group(2) or "",flags=re.I),_command_text.decode).rstrip()
            if not _norm(body):return m.group(0)
            d=_parse_cmd_meta(html.unescape(re.sub(r"<[^>]+>","",m.group(1) or "")))
            if not _norm(d.get("cmd_note_title","")):d["cmd_note_title"]=_norm(note_name)
            d["command"]=body
            return _cmd_card_token_html(d)
        t=_LEGACY_C_BLOCK_RX.sub(crepl,t)
    if "cmdedit:" in t or "cmdcopy:" in t:
        def arepl(m):
            d=_decode_cmd_data(m.group(1))
            return _cmd_card_token_html(d) if _norm(d.get("command","")) else m.group(0)
        t=_CMD_CARD_A_RX.sub(arepl,t)
    return t
def ensure_db_cards(content,db_cmds):
    """A note whose commands live only in the Commands table (no card in the content) gets them appended as cards, as the original did on load."""
    t=content or ""
    if "cmdcard:" in t or not db_cmds:return t
    return t+"".join(f"<p>{_cmd_card_token_html(c)}</p>" for c in db_cmds if isinstance(c,dict) and _norm(c.get("command","")))
def _note_images_dir():
    return os.path.join(_common_db.data_dir(),"NoteImages")
def rewrite_legacy_image_paths(content):
    """Images pasted in the original app were saved as absolute paths under its Data/NoteImages; point them at this install's copy (or keep the old file if it still exists)."""
    t=content or ""
    if "noteimages" not in t.lower():return t
    def repl(m):
        fname=html.unescape(m.group(3))
        local=os.path.join(_note_images_dir(),fname)
        if os.path.isfile(local):return m.group(1)+html.escape(_file_url(local),quote=True)+m.group(4)
        src=html.unescape(m.group(2))
        p=re.sub(r"^file:/*","",src,flags=re.I) if src.lower().startswith("file:") else src
        if os.name!="nt" and src.lower().startswith("file:"):p="/"+p
        if os.path.isfile(p):return m.group(1)+html.escape(_file_url(p),quote=True)+m.group(4)
        return m.group(0)
    return _NOTE_IMAGES_SRC_RX.sub(repl,t)
def _note_lookup(notes):
    by_id={};by_name={}
    for n in notes or []:
        try:by_id[int(n.get("id"))]=n
        except Exception:continue
        k=_kci(n.get("note_name",""))
        if k and k not in by_name:by_name[k]=n
    return by_id,by_name
def _resolve_link(data,lookup):
    # Same order as note_refs.resolve_note_ref: the id if it still exists, otherwise the name.
    by_id,by_name=lookup
    nid=_note_refs.note_ref_id(data)
    if nid is not None and nid in by_id:return by_id[nid]
    nm=_kci(_note_refs.note_ref_name(data))
    return by_name.get(nm) if nm else None
def normalize_note_links(content,notes):
    t=content or ""
    if "notelink:" not in t:return t
    lookup=_note_lookup(notes)
    def repl(m):
        n=_resolve_link(_decode_note_link_data(m.group(1)),lookup)
        if not n:return m.group(0)
        return _NOTE_LINK_ANCHOR+_encode_note_link_data({"note_id":n["id"],"note_name":n.get("note_name","")})
    return _NOTE_LINK_TOKEN_RX.sub(repl,t)
def _cmd_card_align_class(d):
    align=_norm(d.get("align",""))
    return f" cmd-card-align-{align}" if align in ("left","center","right") else ""
def _cmd_type_slug(t):
    return re.sub(r"[^a-z0-9]+","-",(t or "").lower()).strip("-") or "other"
def _cmd_type_badge_html(d):
    t=_norm(d.get("command_type","")) or "other"
    return f'<span class="cmd-card-type cmd-card-type-{_cmd_type_slug(t)}">{html.escape(t)}</span>'
def _cmd_code_html(cmd):
    out=[];last=0
    for span in _elements.tokens(cmd):
        if span["kind"]=="element":continue
        out.append(html.escape(cmd[last:span["start"]])+f'<span class="cmd-card-{span["kind"]}">{{{html.escape(span["key"])}}}</span>')
        last=span["end"]
    return "".join(out)+html.escape(cmd[last:])
def _cmd_card_html(token):
    d=_decode_cmd_data(token)
    title=_norm(d.get("cmd_note_title","")) or "Command"
    meta=" / ".join([x for x in (_norm(d.get("category","")),_norm(d.get("sub_category",""))) if x])
    desc=_norm(d.get("description",""))
    cmd=(d.get("command","") or "").rstrip()
    tags=_split_tags(d.get("tags",""))
    meta_html=f'<span class="cmd-card-meta">{html.escape(meta)}</span>' if meta else ""
    desc_html=f'<div class="cmd-card-desc">{html.escape(desc)}</div>' if desc else ""
    tags_html="".join(f'<span class="cmd-card-tag">{html.escape(t)}</span>' for t in tags)
    tags_wrap=f'<div class="cmd-card-tags">{tags_html}</div>' if tags_html else ""
    align_class=_cmd_card_align_class(d)
    return f'<div class="cmd-card{align_class}"><div class="cmd-card-head"><span class="cmd-card-title">{html.escape(title)}</span>{_cmd_type_badge_html(d)}{meta_html}<span class="cmd-card-actions"><button type="button" class="cmd-card-copy" title="Copy command">Copy</button></span></div>{desc_html}<pre class="cmd-card-code">{_cmd_code_html(cmd)}</pre>{tags_wrap}</div>'
def _note_link_repl(m,lookup=None):
    data=_decode_note_link_data(m.group(1))
    if lookup is not None:
        n=_resolve_link(data,lookup)
        if not n:return f'<span class="note-link note-link-missing" title="Note not found: {html.escape(_note_refs.note_ref_name(data))}">{m.group(2)}</span>'
        nid=int(n["id"]);nm=html.escape(_norm(n.get("note_name","")))
    else:
        nid=data.get("note_id")
        if nid is None:return m.group(2)
        nm=html.escape(_norm(data.get("note_name","")))
    shape=" note-link-button" if "note-link-button" in m.group(0)[:m.start(2)-m.start()] else ""
    return f'<a href="#" class="note-link{shape}" data-note-id="{nid}" title="Open note: {nm}">{m.group(2)}</a>'
def _note_ref_text_repl(m,lookup):
    name=_norm(m.group(1))
    n=lookup[1].get(_kci(name)) if name else None
    if not n:return f'<span class="note-ref note-ref-missing" title="Note not found: {html.escape(name)}">{m.group(0)}</span>'
    return f'<a href="#" class="note-link note-ref" data-note-id="{int(n["id"])}" title="Open note: {html.escape(n.get("note_name",""))}">{m.group(0)}</a>'
_INDEX_BLOCK_RX=re.compile(r'<div\b(?=[^>]*\bclass="(?:[^"]*\s)?note-index(?:\s[^"]*)?")[^>]*>.*?</div>',re.I|re.S)
_INDEX_RULE_RX=re.compile(r'\bdata-rule="([^"]*)"',re.I)
def parse_index_rule(rule):
    kind,_,value=html.unescape(str(rule or "")).partition(":")
    kind=kind.strip().lower();value=value.strip()
    if kind=="group":return {"kind":"group","value":_norm(value)}
    if kind=="tag":return {"kind":"tag","value":_norm(value)} if _norm(value) else None
    if kind=="target":
        profile_id,_,target_id=value.partition("/")
        return {"kind":"target","profile_id":profile_id.strip(),"target_id":target_id.strip()} if profile_id.strip() and target_id.strip() else None
    if kind=="notes":
        ids=[]
        for part in value.split(","):
            part=part.strip()
            if part.isdigit() and int(part) not in ids:ids.append(int(part))
        return {"kind":"notes","ids":ids}
    return None
def index_rule_text(rule):
    if rule["kind"]=="target":return f'target:{rule["profile_id"]}/{rule["target_id"]}'
    if rule["kind"]=="notes":return "notes:"+",".join(str(i) for i in rule["ids"])
    return f'{rule["kind"]}:{rule["value"]}'
def _index_group_match(group,value):
    g=re.sub(r"\s*/\s*","/",_kci(group));v=re.sub(r"\s*/\s*","/",_kci(value))
    return g==v or (v!="" and g.startswith(v+"/"))
def index_rule_notes(rule,notes,self_id=None,self_name="",dbp=None):
    pool=[n for n in notes or [] if not (self_id is not None and int(n["id"])==int(self_id)) and not (self_name and _kci(n.get("note_name",""))==_kci(self_name))]
    if rule["kind"]=="notes":
        by_id={int(n["id"]):n for n in pool}
        return [by_id[i] for i in rule["ids"] if i in by_id]
    if rule["kind"]=="group":hits=[n for n in pool if _index_group_match(n.get("group_name",""),rule["value"])]
    elif rule["kind"]=="tag":hits=[n for n in pool if any(_kci(t)==_kci(rule["value"]) for t in _split_tags(n.get("tags","")))]
    else:
        with _common_db.connection(dbp or _db_path(),timeout=5) as con:
            _ensure_schema(con)
            ids=set(_note_targets.note_ids_of_target(con.cursor(),rule["profile_id"],rule["target_id"]))
        hits=[n for n in pool if int(n["id"]) in ids]
    return sorted(hits,key=lambda n:(_kci(n.get("note_name","")),int(n["id"])))
def index_rule_label(rule):
    if rule["kind"]=="group":return f'Notes in the group {rule["value"]}' if rule["value"] else "Ungrouped notes"
    if rule["kind"]=="tag":return f'Notes tagged {rule["value"]}'
    if rule["kind"]=="target":
        hit=next((t for t in profile_target_rows(rule["profile_id"]) if _norm(t.get("id"))==rule["target_id"]),None)
        return f'Notes tied to {_norm(hit.get("name"))}' if hit else "Notes tied to a target that no longer exists"
    return "Picked notes"
def render_index_block(rule_raw,notes,self_id=None,self_name="",dbp=None,editor=False):
    rule=parse_index_rule(rule_raw)
    lock=' contenteditable="false"' if editor else ""
    if not rule:return f'<div class="note-index" data-rule="{html.escape(str(rule_raw or ""))}"{lock}><p class="note-index-title">Index rule not understood</p></div>'
    hits=index_rule_notes(rule,notes,self_id,self_name,dbp)
    items="".join(f'<li><a href="{_NOTE_LINK_ANCHOR}{_encode_note_link_data({"note_id":n["id"],"note_name":n["note_name"]})}">{html.escape(_norm(n["note_name"]))}</a></li>' for n in hits)
    body=f'<ul class="note-index-list">{items}</ul>' if items else '<p class="note-index-empty">No notes match yet.</p>'
    return f'<div class="note-index" data-rule="{html.escape(index_rule_text(rule))}"{lock}><p class="note-index-title">{html.escape(index_rule_label(rule))}</p>{body}</div>'
def render_index_blocks(content,notes=None,self_id=None,self_name="",dbp=None,editor=False):
    t=content or ""
    if "note-index" not in t:return t
    if notes is None:notes=_load_notes(dbp or _db_path())
    def repl(m):
        block=m.group(0)
        found=_INDEX_RULE_RX.search(block[:block.find(">")+1])
        return render_index_block(found.group(1) if found else "",notes,self_id,self_name,dbp,editor)
    return _INDEX_BLOCK_RX.sub(repl,t)
def is_index_note(content):return bool(_INDEX_BLOCK_RX.search(content or ""))
def index_rule_for(kind,value,profile_id=None):
    kind=_norm(kind).lower()
    if kind=="group":return {"kind":"group","value":_norm(value if isinstance(value,str) else "")}
    if kind=="tag":
        tag=_norm(value if isinstance(value,str) else "")
        if not tag:raise ValueError("Pick a tag for the index.")
        return {"kind":"tag","value":tag}
    if kind=="target":
        pid=_profile_id(profile_id);want=_norm(value if isinstance(value,str) else "")
        rows=profile_target_rows(pid)
        hit=next((t for t in rows if _norm(t.get("id"))==want),None) or next((t for t in rows if _kci(t.get("name"))==_kci(want)),None)
        if not hit:raise ValueError("That target is not in the active target profile.")
        return {"kind":"target","profile_id":pid,"target_id":_norm(hit.get("id"))}
    if kind=="notes":
        ids=[]
        for item in value if isinstance(value,(list,tuple)) else []:
            try:nid=int(item)
            except Exception:continue
            if nid not in ids:ids.append(nid)
        if not ids:raise ValueError("Pick at least one note for the index.")
        return {"kind":"notes","ids":ids}
    raise ValueError("An index lists a group, a tag, a target or picked notes.")
def index_block_html(kind,value,self_id=None,self_name="",editor=True,dbp=None):
    rule=index_rule_for(kind,value)
    return {"rule":index_rule_text(rule),"html":render_index_block(index_rule_text(rule),_load_notes(dbp or _db_path()),self_id,self_name,dbp,editor)}
def index_note_draft(kind,value,dbp=None):
    rule=index_rule_for(kind,value)
    if rule["kind"]=="group":label=rule["value"] or "Ungrouped"
    elif rule["kind"]=="tag":label="#"+rule["value"]
    elif rule["kind"]=="target":label=index_rule_label(rule).replace("Notes tied to ","",1)
    else:label="Picked notes"
    taken={_kci(n.get("note_name","")) for n in _load_notes(dbp or _db_path(),True)}
    base=f"Index: {label}"[:120];name=base;n=1
    while _kci(name) in taken:
        n+=1;name=f"{base} ({n})"
    content=f'<div class="note-index" data-rule="{html.escape(index_rule_text(rule))}"></div><p><br></p>'
    return {"note_name":name,"group_name":rule["value"] if rule["kind"]=="group" else "","content":content}
def render_note_content(content,notes=None,note_name="",db_cmds=None):
    t=upgrade_legacy_content(content,note_name)
    if notes is not None:t=render_index_blocks(t,[n for n in notes if not n.get("archived")],None,note_name)
    if db_cmds:t=ensure_db_cards(t,db_cmds)
    t=rewrite_legacy_image_paths(t)
    t=_CMD_CARD_A_RX.sub(lambda m:_cmd_card_html(m.group(1)),t)
    t=_CMD_CARD_IMG_RX.sub(lambda m:_cmd_card_html(m.group(1)),t)
    lookup=_note_lookup(notes) if notes is not None else None
    t=_NOTE_LINK_A_RX.sub(lambda m:_note_link_repl(m,lookup),t)
    if lookup is not None and "-notename-" in t.lower():t=_NOTE_REF_HTML_RX.sub(lambda m:_note_ref_text_repl(m,lookup),t)
    return t
_CMD_CARD_MARKER_RX=re.compile(r'<span[^>]*class="cmd-card-marker"[^>]*data-cid="([^"]+)"[^>]*>\s*</span>',re.I)
def _cmd_card_embed_html(d):
    cid=_norm(d.get("cid","")) or _cmd_id(d)
    title=_norm(d.get("cmd_note_title","")) or "Command"
    meta=" / ".join([x for x in (_norm(d.get("category","")),_norm(d.get("sub_category",""))) if x])
    desc=_norm(d.get("description",""))
    cmd=(d.get("command","") or "").rstrip()
    tags=_split_tags(d.get("tags",""))
    meta_html=f'<span class="cmd-card-meta">{html.escape(meta)}</span>' if meta else ""
    desc_html=f'<div class="cmd-card-desc">{html.escape(desc)}</div>' if desc else ""
    tags_html="".join(f'<span class="cmd-card-tag">{html.escape(t)}</span>' for t in tags)
    tags_wrap=f'<div class="cmd-card-tags">{tags_html}</div>' if tags_html else ""
    align=_norm(d.get("align",""))
    align_class=_cmd_card_align_class(d)
    align_btns="".join(f'<button type="button" class="cmd-card-align-btn{" active" if align==a else ""}" data-align="{a}" title="Align {a}"><i class="icon icon-align-{a}"></i></button>' for a in ("left","center","right"))
    return f'<div class="cmd-card cmd-card-embed{align_class}" contenteditable="false" draggable="true" data-cid="{html.escape(cid)}"><div class="cmd-card-head"><span class="cmd-card-grip" title="Drag to move"><i class="icon icon-grip"></i></span><span class="cmd-card-title">{html.escape(title)}</span>{_cmd_type_badge_html(d)}{meta_html}<span class="cmd-card-actions">{align_btns}<button type="button" class="cmd-card-copy" title="Copy command">Copy</button><button type="button" class="cmd-card-menu" title="More options"><i class="icon icon-dots-vertical"></i></button></span></div>{desc_html}<pre class="cmd-card-code">{_cmd_code_html(cmd)}</pre>{tags_wrap}</div>'
def render_editor_content(content,note_name=""):
    t=rewrite_legacy_image_paths(upgrade_legacy_content(content,note_name))
    t=_CMD_CARD_A_RX.sub(lambda m:_cmd_card_embed_html(_decode_cmd_data(m.group(1))),t)
    t=_CMD_CARD_IMG_RX.sub(lambda m:_cmd_card_embed_html(_decode_cmd_data(m.group(1))),t)
    return t
def extract_editor_cmd_cards(content,note_name=""):
    t=upgrade_legacy_content(content,note_name)
    out=[]
    seen=set()
    for m in _CMD_CARD_IMG_RX.finditer(t):
        d=_decode_cmd_data(m.group(1))
        if not isinstance(d,dict):continue
        cid=_norm(d.get("cid","")) or _cmd_id(d)
        if not cid or cid in seen or not _norm(d.get("command","")):continue
        seen.add(cid)
        d["cid"]=cid
        out.append(d)
    return out
CMD_BLOCK_TAGS_MAX=5
def _tag_keys(tags):
    return frozenset(tag.lower() for tag in _split_tags(tags))
def check_block_tags(tags,old_tags="",title=""):
    new=_tag_keys(tags)
    if len(new)<=CMD_BLOCK_TAGS_MAX or new<=_tag_keys(old_tags):return
    raise ValueError(f'The command block "{_norm(title) or "Command"}" has {len(new)} tags. A command block can have at most {CMD_BLOCK_TAGS_MAX}.')
def _block_tag_rows(content,note_name=""):
    out=[];seen=set()
    for match in _CMD_CARD_IMG_RX.finditer(upgrade_legacy_content(content,note_name)):
        token=match.group(1)
        if token in seen:continue
        seen.add(token)
        data=_decode_cmd_data(token)
        tags=data.get("tags","")
        out.append((str(data.get("cmd_note_title","") or ""),",".join(str(tag) for tag in tags) if isinstance(tags,(list,tuple)) else str(tags or "")))
    return out
def check_note_block_tags(content,note_id=None,note_name="",dbp=None):
    over=[row for row in _block_tag_rows(content,note_name) if len(_tag_keys(row[1]))>CMD_BLOCK_TAGS_MAX]
    if not over:return
    dbp=dbp or _db_path()
    old=[]
    if note_id:
        note=note_by_id(note_id,dbp)
        if not note:return
        old=[tags for _title,tags in _block_tag_rows(note["content"],note["note_name"])] or [row.get("tags","") for row in _load_note_commands(dbp,note_id=note_id,note_name=note["note_name"])]
        old=[tags for tags in old if len(_tag_keys(tags))>CMD_BLOCK_TAGS_MAX]
    rest=[]
    for title,tags in over:
        same=next((item for item in old if _tag_keys(item)==_tag_keys(tags)),None)
        if same is None:rest.append((title,tags))
        else:old.remove(same)
    for title,tags in rest:
        wider=next((item for item in old if _tag_keys(tags)<=_tag_keys(item)),None)
        if wider is None:check_block_tags(tags,"",title)
        else:old.remove(wider)
def finalize_editor_content(content_html,cmds):
    by_cid={}
    for c in cmds or []:
        if not isinstance(c,dict):continue
        cid=_norm(c.get("cid",""))or _cmd_id(c)
        by_cid[cid]=c
    def repl(m):
        d=by_cid.get(m.group(1))
        if not d:return ""
        return _cmd_card_token_html(d)
    return _CMD_CARD_MARKER_RX.sub(repl,content_html or "")
def note_html_is_empty(content):
    t=content or ""
    if "cmdcard:" in t or re.search(r"<(?:img|hr|figure|table)\b",t,re.I) or "data-attachment-id" in t:return False
    return not _norm(_strip_html(t))
def prepare_note_html(content,note_name="",dbp=None):
    """What a save stores: legacy commands upgraded and note links resolved to current ids."""
    t=upgrade_legacy_content(content,note_name)
    notes=_load_notes(dbp or _db_path(),True) if "notelink:" in t or "note-index" in t else None
    if notes is not None:t=render_index_blocks(t,[n for n in notes if not n.get("archived")],None,note_name,dbp)
    if "notelink:" in t:t=normalize_note_links(t,notes)
    return sanitize_note_html(t)
def replace_saved_content(dbp,note_id,content,expected=None):
    # Used after a new note's attachments are moved under its id: rewrite the row and its first history entry instead of saving twice.
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=_begin(con)
        cur.execute("SELECT content FROM Notes WHERE id=?",(int(note_id),))
        row=cur.fetchone()
        if not row:return
        if expected is not None and (row[0] or "")!=expected:
            current=row[0] or ""
            for attachment_id in set(_ATTACHMENT_ID_RX.findall(content)):
                current=current.replace(_file_url(os.path.join(_attachments_pending_dir(),attachment_id))+".",_file_url(os.path.join(_attachments_note_dir(note_id),attachment_id))+".")
            cur.execute("UPDATE Notes SET content=? WHERE id=?",(current,int(note_id)))
            cur.execute("UPDATE NotesHistory SET content=? WHERE note_id=? AND content=?",(content,int(note_id),expected))
            return
        cur.execute("UPDATE Notes SET content=? WHERE id=?",(content,int(note_id)))
        cur.execute("UPDATE NotesHistory SET content=? WHERE id=(SELECT MAX(id) FROM NotesHistory WHERE note_id=?)",(content,int(note_id)))
_FOLD_HEADING_RX=re.compile(r"""<(/?)h([1-4])(?=[\s>/])([^<>]{0,8000})>""",re.I)
_FOLD_ATTR_RX=re.compile(r"""\sdata-collapsed(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>"']+))?(?=\s|$)""",re.I)
_FOLD_BLANK_RX=re.compile(r"[\s\u200b\ufeff\u001c-\u001f\u0085]+")
_FOLD_MAX=2000
def _fold_label(inner):
    return _FOLD_BLANK_RX.sub("",html.unescape(re.sub(r"<[^<>]*>","",inner or "")))
def _fold_headings(text):
    out=[];opened=None
    for match in _FOLD_HEADING_RX.finditer(text):
        if not match.group(1):
            opened=match
            continue
        if opened is None or opened.group(2)!=match.group(2):continue
        out.append({"key":(int(opened.group(2)),_fold_label(text[opened.end():match.start()])),"attributes":opened.group(3),"span":opened.span(3),"tag":opened.start(),"after":match.end(),"folded":bool(_FOLD_ATTR_RX.search(opened.group(3)))})
        opened=None
    seen={}
    for head in out:
        head["nth"]=seen.get(head["key"],-1)+1
        seen[head["key"]]=head["nth"]
    return out
def _write_folds(text,heads,states):
    parts=[];copied=0
    for head,state in zip(heads,states):
        attributes=head["attributes"]
        if state is None or state==head["folded"] or attributes.count('"')%2 or attributes.count("'")%2:continue
        parts.append(text[copied:head["span"][0]])
        parts.append(_FOLD_ATTR_RX.sub("",attributes)+(' data-collapsed="1"' if state else ""))
        copied=head["span"][1]
    return "".join(parts)+text[copied:]
def _fold_number(value):return isinstance(value,int) and not isinstance(value,bool)
def _fold_wishes(folds):
    out=set()
    for item in (folds if isinstance(folds,(list,tuple)) else [])[:_FOLD_MAX]:
        if isinstance(item,(list,tuple)) and len(item)==3 and _fold_number(item[0]) and isinstance(item[1],str) and _fold_number(item[2]):out.add(((item[0],item[1]),item[2]))
    return out
def _fold_outline(outline):
    if not isinstance(outline,(list,tuple)):return None
    out=[]
    for item in outline:
        if not isinstance(item,(list,tuple)) or len(item)!=2 or not _fold_number(item[0]) or not isinstance(item[1],str):return None
        out.append((item[0],item[1]))
    return out
def note_fold_rev(content):
    return hashlib.sha256((content or "").encode("utf-8","surrogatepass")).hexdigest()[:32]
def note_text_rev(name,group_name,tags,content):
    parts=[name or "",_norm(group_name),_norm(tags),apply_folds(content,[])]
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()[:32]
def apply_folds(content,folds):
    text=content or "";heads=_fold_headings(text);wishes=_fold_wishes(folds)
    return _write_folds(text,heads,[(head["key"],head["nth"]) in wishes for head in heads])
def resolve_folds(content,folds,rev="",outline=None,exact=True):
    text=content or "";heads=_fold_headings(text);wishes=_fold_wishes(folds);known=_fold_outline(outline)
    keys=[head["key"] for head in heads]
    if exact and rev and rev==note_fold_rev(text) and (known is None or known==keys):
        return _write_folds(text,heads,[(head["key"],head["nth"]) in wishes for head in heads]),0,True
    have={};listed={};wanted={}
    for key in keys:have[key]=have.get(key,0)+1
    for key in known or []:listed[key]=listed.get(key,0)+1
    for key,_nth in wishes:wanted[key]=wanted.get(key,0)+1
    states={};skipped=0
    for key,count in have.items():
        wish=wanted.get(key,0);same=count==listed.get(key,0) if known is not None else count==1 or not wish
        if known is not None and key not in listed:continue
        if same and wish in (0,count):states[key]=bool(wish)
        else:skipped+=count
    skipped+=sum(wish for key,wish in wanted.items() if key not in have)
    return _write_folds(text,heads,[states.get(key) for key in keys]),skipped,False
def merge_folds(old,new):
    text=new or ""
    if "data-collapsed" not in (old or "").lower() and "data-collapsed" not in text.lower():return text
    before=_fold_headings(old or "");after=_fold_headings(text)
    groups={}
    for index,head in enumerate(before):groups.setdefault(head["key"],([],[]))[0].append(index)
    for index,head in enumerate(after):groups.setdefault(head["key"],([],[]))[1].append(index)
    same_order=[head["key"] for head in before]==[head["key"] for head in after]
    states=[None]*len(after)
    def body(source,heads,index):
        return source[heads[index]["after"]:heads[index+1]["tag"] if index+1<len(heads) else len(source)]
    for old_list,new_list in groups.values():
        if not old_list or not new_list:continue
        if len(old_list)==len(new_list)==1:
            states[new_list[0]]=before[old_list[0]]["folded"]
            continue
        if len(old_list)==len(new_list) and len({before[index]["folded"] for index in old_list})==1:
            for index in new_list:states[index]=before[old_list[0]]["folded"]
            continue
        old_bodies=[_fold_label(body(old,before,index)) for index in old_list]
        new_bodies=[_fold_label(body(text,after,index)) for index in new_list]
        taken=set();open_new=[]
        for place,value in enumerate(new_bodies):
            if old_bodies.count(value)==1 and new_bodies.count(value)==1:
                at=old_bodies.index(value);taken.add(at)
                states[new_list[place]]=before[old_list[at]]["folded"]
            else:open_new.append(place)
        if same_order:
            for place in open_new:
                if place not in taken:states[new_list[place]]=before[old_list[place]]["folded"]
    return _write_folds(text,after,states)
def set_note_folds(dbp,note_id,folds,rev="",outline=None,exact=True):
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=_begin(con)
        cur.execute("SELECT content FROM Notes WHERE id=?",(int(note_id),))
        row=cur.fetchone()
        if not row:raise ValueError("Note not found.")
        stored=row[0] or ""
        content,skipped,placed=resolve_folds(stored,folds,rev,outline,exact)
        if content!=stored:cur.execute("UPDATE Notes SET content=? WHERE id=?",(content,int(note_id)))
    return {"changed":content!=stored,"skipped":skipped,"exact":placed,"same":bool(rev) and rev==note_fold_rev(stored),"rev":note_fold_rev(content)}
def load_draft():
    d=_read_json(_draft_recovery_path())
    kept=[item for item in d.get("kept") or [] if isinstance(item,dict)] if isinstance(d,dict) and isinstance(d.get("kept"),list) else []
    if kept and not (_norm(d.get("name","")) or _norm(d.get("html","")) or d.get("cmd_cards")):d=dict(kept[0],kept=kept[1:])
    return d if isinstance(d,dict) and (_norm(d.get("name",""))or _norm(d.get("html",""))or d.get("cmd_cards")) else None
def save_draft(payload):
    if not isinstance(payload,dict):return False
    payload=dict(payload)
    payload["saved_at"]=datetime.now(timezone.utc).isoformat()
    return _write_json(_draft_recovery_path(),payload)
def clear_draft():
    try:
        p=_draft_recovery_path()
        if _doc_store.active(p):return _doc_store.remove(p)
        if os.path.isfile(p):os.remove(p)
        return True
    except Exception:
        return False
def _cmd_rows_key(rows):
    return [tuple(_norm(x) for x in r[:5])+((r[5] or "").rstrip(),) for r in rows]
class NoteChanged(ValueError):
    pass
class NoteNewer(ValueError):
    pass
NOTE_NEWER_MESSAGE="The stored note is newer than this draft."
def _note_time(value):
    try:
        found=datetime.fromisoformat(_norm(value).replace("Z","+00:00"))
        return found if found.tzinfo else found.replace(tzinfo=timezone.utc)
    except Exception:return None
def draft_outdated(row,updated_at,base):
    base=base if isinstance(base,dict) else {}
    rev=base.get("rev")
    if isinstance(rev,str) and rev:return rev!=note_text_rev(*row)
    made,changed=_note_time(base.get("saved_at")),_note_time(updated_at)
    return not made or not changed or changed>made
def _state_row(note_id,dbp=None):
    with _common_db.connection(dbp or _db_path(),timeout=5) as con:
        _ensure_schema(con)
        return con.execute("SELECT note_name,group_name,tags,content,updated_at FROM Notes WHERE id=?",(int(note_id),)).fetchone()
def note_changed_since(note_id,base,dbp=None):
    row=_state_row(note_id,dbp)
    return tuple(value or "" for value in row[:4]) if row and draft_outdated(row[:4],row[4],base) else None
def copy_name(name,dbp=None):
    taken={_kci(note.get("note_name","")) for note in _load_notes(dbp or _db_path(),True)}
    number=1;found=name+" (my version)"
    while _kci(found) in taken:
        number+=1;found=f"{name} (my version {number})"
    return found
def draft_state(note_id,base,dbp=None):
    row=_state_row(note_id,dbp)
    if not row:return {"state":"missing","rev":"","updated_label":""}
    return {"state":"newer" if draft_outdated(row[:4],row[4],base) else "same","rev":note_text_rev(*row[:4]),"updated_label":_fmt_note_time(row[4])}
_NOTE_RETRIES=60
_NOTE_APPEND_LOCK=threading.Lock()
def _retry_pause(attempt):time.sleep(random.uniform(0.002,min(0.06,0.006*(attempt+1))))
def note_row(dbp,note_id):
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        row=con.execute("SELECT note_name,group_name,tags,content FROM Notes WHERE id=?",(int(note_id),)).fetchone()
    return tuple(value or "" for value in row) if row else None
def retry_note_change(work):
    for attempt in range(_NOTE_RETRIES):
        try:return work()
        except NoteChanged:
            if attempt==_NOTE_RETRIES-1:raise
            _retry_pause(attempt)
def _check_expected(old,expect):
    if expect is None:return
    if not old or any(value is not None and (old[index] or "")!=value for index,value in enumerate(expect)):raise NoteChanged("The note was changed at the same time. Try again.")
def save_note(dbp,note_id,name,group_name,htmls,cmds=None,tags="",fold_rev="",expect=None,outcome=None,base=None):
    """cmds=None (what every caller should pass) rebuilds the note's Commands rows from the cards in htmls, as the original did on every save."""
    now=datetime.now(timezone.utc).isoformat()
    tags=_norm(tags)
    if cmds is None:cmds=extract_editor_cmd_cards(htmls,name)
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con);_ensure_cmd_schema(con)
        cur=_begin(con)
        if note_id:
            cur.execute("SELECT id FROM Notes WHERE note_name=? AND id<>?",(name,int(note_id)))
            if cur.fetchone():raise ValueError(f'A note named "{name}" already exists.')
            cur.execute("SELECT note_name,group_name,tags,content,updated_at FROM Notes WHERE id=?",(int(note_id),))
            old=cur.fetchone()
            _check_expected(old,expect)
            if base is not None and old and draft_outdated(old[:4],old[4],base):raise NoteNewer(NOTE_NEWER_MESSAGE)
            # The note was deleted while it was open (another page, Mini, AI): save it as a new note instead of updating nothing and reporting success.
            if not old:note_id=None
            elif not fold_rev or fold_rev!=note_fold_rev(old[3]):htmls=merge_folds(old[3],htmls)
        if outcome is not None:outcome["content"]=htmls or ""
        if note_id:
            if old and (old[0] or "")==name and _norm(old[1])==_norm(group_name) and _norm(old[2])==tags and (old[3] or "")==(htmls or ""):
                cur.execute("SELECT cmd_note_title,category,sub_category,description,tags,command FROM Commands WHERE note_id=? ORDER BY id",(int(note_id),))
                have=_cmd_rows_key(cur.fetchall())
                want=_cmd_rows_key([(c.get("cmd_note_title",""),c.get("category",""),c.get("sub_category",""),c.get("description",""),c.get("tags",""),c.get("command","")) for c in cmds])
                if have==want:return int(note_id),len(have),"unchanged"
                return int(note_id),_sync_commands(con,int(note_id),name,cmds,now),"update"
            if base is not None or expect is not None:
                known=cur.execute("SELECT 1 FROM NotesHistory WHERE note_id=? AND content=?",(int(note_id),old[3] or "")).fetchone()
                if not known:_insert_note_history(cur,int(note_id),old[0],old[1],old[3] or "","update",now)
            cur.execute("UPDATE Notes SET note_name=?,group_name=?,tags=?,content=?,updated_at=? WHERE id=?",(name,group_name,tags,htmls,now,int(note_id)))
            nid=int(note_id)
            if _kci(old[1])!=_kci(group_name):_note_order.drop_note(cur,nid)
            action="update"
        else:
            # A new note never replaces an existing one with the same name. A repeat of the identical save (double-clicked Save) returns that note unchanged.
            def same_name_note():
                cur.execute("SELECT id,group_name,tags,content FROM Notes WHERE note_name=?",(name,));ex=cur.fetchone()
                if not ex:return None
                if _norm(ex[1])==_norm(group_name) and _norm(ex[2])==tags and (ex[3] or "")==(htmls or ""):
                    cur.execute("SELECT COUNT(*) FROM Commands WHERE note_id=?",(int(ex[0]),));return int(ex[0]),int(cur.fetchone()[0]),"unchanged"
                raise ValueError(f'A note named "{name}" already exists.')
            dup=same_name_note()
            if dup:return dup
            try:cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?)",(name,group_name,tags,htmls,now,now))
            except _db_driver.IntegrityError:
                dup=same_name_note()
                if dup:return dup
                raise
            nid=int(cur.lastrowid)
            action="insert"
        _insert_note_history(cur,nid,name,group_name,htmls,action,now)
        if nid:_prune_note_history(cur,nid)
        ncmd=_sync_commands(con,nid,name,cmds,now) if nid else 0
    return nid,ncmd,action
NOTE_NAME_MAX=300
def rename_note(note_id,new_name,expected_updated_at="",dbp=None):
    if isinstance(note_id,bool) or not isinstance(note_id,int) or note_id<=0:raise ValueError("Note not found.")
    name=_norm(new_name) if isinstance(new_name,str) else ""
    if not name:raise ValueError("Note name is required.")
    if len(name)>NOTE_NAME_MAX:raise ValueError(f"A note name can have at most {NOTE_NAME_MAX} characters.")
    if any(ord(char)<32 or ord(char)==127 for char in name):raise ValueError("A note name cannot contain control characters.")
    expected=expected_updated_at if isinstance(expected_updated_at,str) else ""
    dbp=dbp or _db_path()
    note=next(iter(_load_notes(dbp,True,note_id)),None)
    if not note:raise ValueError("Note not found.")
    if expected and expected!=note["updated_at"]:raise NoteChanged("The note was changed at the same time. Try again.")
    content=note["content"] or ""
    if note["note_name"]==name:return {"id":note_id,"note_name":name,"updated_at":note["updated_at"],"action":"unchanged","content":content}
    action=save_note(dbp,note_id,name,note["group_name"],content,None,note.get("tags",""),note_fold_rev(content),(None,None,None,content,note["updated_at"]))[2]
    saved=next(iter(_load_notes(dbp,True,note_id)),None)
    return {"id":note_id,"note_name":name,"updated_at":saved["updated_at"] if saved else "","action":action,"content":content}
NOTE_COPY_MAX=500
def _numbered_copy(base,number,limit=NOTE_NAME_MAX):
    suffix=" (copy)" if number==1 else f" (copy {number})"
    cut=base[:limit-len(suffix)].rstrip() if limit>len(suffix) else ""
    if not cut:raise ValueError(f"The copy would need a group name longer than {NOTE_NAME_MAX} characters. Copy it to a place with a shorter name.")
    return cut+suffix
def _copy_label(name,taken,limit=NOTE_NAME_MAX):
    base=_norm(name) or "untitled";number=1
    while True:
        found=_numbered_copy(base,number,limit)
        if _kci(found) not in taken:return found
        number+=1
def _copy_attachments(content):
    text=content or "";made=[]
    for old in dict.fromkeys(_ATTACHMENT_ID_RX.findall(text)):
        source=_find_attachment(old) if _ATTACHMENT_ID_SAFE_RX.match(old) else None
        if not source:continue
        new=uuid.uuid4().hex[:16]
        target=os.path.join(_attachments_pending_dir(),new+os.path.splitext(source)[1])
        with open(source,"rb") as handle:blob=handle.read()
        descriptor=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
        with os.fdopen(descriptor,"wb") as handle:handle.write(blob)
        made.append(new)
        link=_file_url(target)
        text=re.sub(r"file:///[^\"'<>\s]*?/"+re.escape(old)+r"(?:\.[A-Za-z0-9]+)?(?=[\"'<>\s]|$)",lambda _match:link,text)
        text=text.replace(old,new)
    return text,made
def _check_group_text(group):
    if len(group)>NOTE_NAME_MAX:raise ValueError(f"A group name can have at most {NOTE_NAME_MAX} characters.")
    if any(ord(char)<32 or ord(char)==127 for char in group):raise ValueError("A group name cannot contain control characters.")
    if _kci(group)==_NAV_UNGROUPED_KEY:raise ValueError("Choose a named group.")
def duplicate_note(note_id,target_group=None,dbp=None):
    if isinstance(note_id,bool) or not isinstance(note_id,int) or note_id<=0:raise ValueError("Note not found.")
    if target_group is not None and not isinstance(target_group,str):raise ValueError("Choose a group to copy into.")
    dbp=dbp or _db_path()
    notes=_load_notes(dbp,True)
    note=next((row for row in notes if int(row["id"])==note_id),None)
    if not note:raise ValueError("Note not found.")
    group=note["group_name"] if target_group is None else _norm(target_group)
    _check_group_text(group)
    if group:group=ensure_group_meta(group) or group
    name=_copy_label(note["note_name"],{_kci(row["note_name"]) for row in notes})
    content,made=_copy_attachments(note["content"])
    try:new_id=save_note(dbp,None,name,group,content,None,note.get("tags",""))[0]
    except Exception:
        discard_pending_attachments(made);raise
    moved=finalize_attachments(content,new_id)
    if moved!=content:replace_saved_content(dbp,new_id,moved,content)
    return {"id":new_id,"note_name":name,"group_name":group,"source_id":note_id,"content":moved}
def duplicate_group(group_name,target_parent="",dbp=None):
    if not isinstance(group_name,str) or not isinstance(target_parent,str):raise ValueError("Group not found.")
    group=_norm(group_name);key=_kci(group);parent=_norm(target_parent)
    if not key or key==_NAV_UNGROUPED_KEY:raise ValueError("Ungrouped notes are not a group. Choose a named group.")
    _check_group_text(parent)
    nested=sidebar_prefs()["nested"];dbp=dbp or _db_path()
    notes=_load_notes(dbp,True)
    names=_dedupe_ci(list(_load_notes_meta()["groups"])+[note["group_name"] for note in notes if note["group_name"]])
    nodes=_note_order.tree_nodes(names,nested)
    inside=[name for name in names if _group_is_inside(name,group,nested)]
    if not inside:raise ValueError("Group not found.")
    if parent and not nested:raise ValueError("Sub groups are switched off, so a group can only be copied to the top level.")
    if parent and _kci(parent) not in nodes and _note_order.path_key(parent) not in nodes:raise ValueError("The group to copy into was not found.")
    parts=_note_order.path_parts(group) if nested else [group]
    above=_note_order.path_parts(parent)
    deepest=max((len("/".join(_note_order.path_parts(name)[len(parts):]))+1 for name in inside if nested and len(_note_order.path_parts(name))>len(parts)),default=0)
    room=NOTE_NAME_MAX-(len("/".join(above))+1 if above else 0)-deepest
    number=1
    while True:
        target="/".join(above+[_numbered_copy(parts[-1],number,room)])
        if _kci(target) not in nodes and _note_order.path_key(target) not in nodes:break
        number+=1
    _check_group_text(target)
    def mapped(name):return target if _kci(name)==key or not nested else "/".join(_note_order.path_parts(target)+_note_order.path_parts(name)[len(parts):])
    places={_kci(name):mapped(name) for name in inside}
    rows=[note for note in notes if not note.get("archived") and _kci(note["group_name"]) in places]
    if len(rows)>NOTE_COPY_MAX:raise ValueError(f"A group with more than {NOTE_COPY_MAX} notes cannot be copied in one go.")
    for name in inside:ensure_group_meta(places[_kci(name)])
    created=[duplicate_note(int(note["id"]),places[_kci(note["group_name"])],dbp) for note in rows]
    return {"group":target,"notes":len(created),"note_ids":[made["id"] for made in created],"created":created}
_NOTE_HISTORY_KEEP=20
def _prune_note_history(cur,note_id,keep=_NOTE_HISTORY_KEEP):
    try:
        cur.execute("SELECT id FROM NotesHistory WHERE note_id=? AND action IN ('insert','update') ORDER BY action_at DESC,id DESC",(int(note_id),))
        rows=[r[0] for r in cur.fetchall()]
        if len(rows)>keep:
            cur.executemany("DELETE FROM NotesHistory WHERE id=?",[(i,) for i in rows[keep:]])
    except Exception:pass
def list_versions(note_id):
    dbp=_db_path()
    out=[]
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            _ensure_schema(con)
            cur=con.cursor()
            cur.execute("SELECT id,content,action,action_at FROM NotesHistory WHERE note_id=? AND action IN ('insert','update') ORDER BY action_at DESC,id DESC",(int(note_id),))
            rows=cur.fetchall()
        for r in rows:
            out.append({"id":r[0],"action":r[2],"action_at":r[3] or "","action_label":_fmt_note_time(r[3] or ""),"preview":_strip_html(r[1] or "")[:160]})
    except Exception as e:
        _log("[!]",f"List versions failed ({e})")
    return out
def _history_row(note_id,version_id):
    dbp=_db_path()
    with _common_db.connection(dbp,timeout=5) as con:
        _ensure_schema(con)
        cur=con.cursor()
        cur.execute("SELECT content,action_at FROM NotesHistory WHERE id=? AND note_id=?",(int(version_id),int(note_id)))
        return cur.fetchone()
def diff_versions(note_id,version_id):
    row=_history_row(note_id,version_id)
    if not row:raise ValueError("Version not found.")
    dbp=_db_path()
    notes=_load_notes(dbp,True)
    note=next((n for n in notes if int(n["id"])==int(note_id)),None)
    if not note:raise ValueError("Note not found.")
    old_words=_strip_html(row[0] or "").split()
    new_words=_strip_html(note.get("content","") or "").split()
    sm=difflib.SequenceMatcher(None,old_words,new_words)
    segs=[]
    for op,i1,i2,j1,j2 in sm.get_opcodes():
        if op=="equal":segs.append({"type":"equal","text":" ".join(new_words[j1:j2])})
        elif op=="delete":segs.append({"type":"delete","text":" ".join(old_words[i1:i2])})
        elif op=="insert":segs.append({"type":"insert","text":" ".join(new_words[j1:j2])})
        elif op=="replace":
            segs.append({"type":"delete","text":" ".join(old_words[i1:i2])})
            segs.append({"type":"insert","text":" ".join(new_words[j1:j2])})
    return segs
def restore_version(note_id,version_id):
    row=_history_row(note_id,version_id)
    if not row:raise ValueError("Version not found.")
    dbp=_db_path()
    def work():
        current=note_row(dbp,note_id)
        if not current:raise ValueError("Note not found.")
        name=current[0].strip()
        content=prepare_note_html(row[0] or "",name,dbp)
        nid,ncmd,action=save_note(dbp,note_id,name,_norm(current[1]),content,None,_norm(current[2]),"",current[:3]+(None,))
        return {"id":nid,"action":action}
    return retry_note_change(work)
def all_tags():
    dbp=_db_path()
    notes=_load_notes(dbp)
    counts={}
    for n in notes:
        for t in _split_tags(n.get("tags","")):
            k=t.lower()
            if k not in counts:counts[k]={"tag":t,"count":0}
            counts[k]["count"]+=1
    out=list(counts.values())
    out.sort(key=lambda x:x["tag"].lower())
    return out
_NOTE_EXPORT_FIELDS=["note_name","group_name","tags","content"]
_MD_FRONTMATTER_RX=re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n?",re.S)
_MD_FENCE_RX=re.compile(r"```[a-zA-Z0-9_+-]*\r?\n(.*?)```",re.S)
def _parse_md_frontmatter(raw):
    m=_MD_FRONTMATTER_RX.match(raw or "")
    if not m:return {},raw or ""
    meta={};title="";tags=[]
    lines=m.group(1).split("\n")
    i=0
    while i<len(lines):
        ln=lines[i]
        mm=re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$",ln)
        if mm:
            key=mm.group(1).strip().lower();val=mm.group(2).strip()
            if key=="title" and val:title=val.strip("\"'")
            elif key=="tags":
                if val.startswith("["):
                    tags=[t.strip().strip("\"'") for t in val.strip("[]").split(",") if t.strip()]
                elif val:
                    tags=[t.strip().strip("\"'") for t in val.split(",") if t.strip()]
                else:
                    j=i+1
                    while j<len(lines) and re.match(r"^\s*-\s+",lines[j]):
                        tags.append(re.sub(r"^\s*-\s+","",lines[j]).strip().strip("\"'"))
                        j+=1
                    i=j-1
        i+=1
    meta["title"]=title;meta["tags"]=[t for t in tags if t]
    return meta,(raw or "")[m.end():]
def _markdown_to_html(text):
    text=(text or "").replace("\r\n","\n")
    fences=[]
    def stash_fence(m):
        fences.append(m.group(1))
        return f"\x00FENCE{len(fences)-1}\x00"
    text=_MD_FENCE_RX.sub(stash_fence,text)
    lines=text.split("\n")
    out=[];para=[];list_buf=[];list_tag=None
    def flush_para():
        if para:
            out.append("<p>"+_md_inline("\n".join(para))+"</p>")
            para.clear()
    def flush_list():
        nonlocal list_tag
        if list_buf:
            out.append(f"<{list_tag}>"+"".join(f"<li>{_md_inline(x)}</li>" for x in list_buf)+f"</{list_tag}>")
            list_buf.clear();list_tag=None
    for ln in lines:
        if not ln.strip():
            flush_para();flush_list();continue
        hm=re.match(r"^(#{1,6})\s+(.*)$",ln)
        if hm:
            flush_para();flush_list()
            lvl=len(hm.group(1))
            out.append(f"<h{lvl}>{_md_inline(hm.group(2))}</h{lvl}>")
            continue
        qm=re.match(r"^>\s?(.*)$",ln)
        if qm:
            flush_para();flush_list()
            out.append(f"<blockquote>{_md_inline(qm.group(1))}</blockquote>")
            continue
        um=re.match(r"^\s*[-*]\s+(.*)$",ln)
        om=re.match(r"^\s*\d+\.\s+(.*)$",ln)
        if um or om:
            flush_para()
            tag="ol" if om else "ul"
            if list_tag and list_tag!=tag:flush_list()
            list_tag=tag
            list_buf.append((um or om).group(1))
            continue
        flush_list()
        para.append(ln)
    flush_para();flush_list()
    html_out="\n".join(out)
    for i,fence in enumerate(fences):
        html_out=html_out.replace(f"\x00FENCE{i}\x00",f"<pre>{html.escape(fence)}</pre>")
    return html_out
_MD_WIKI_LINK_RX=re.compile(r"\[\[([^\s\[\]|](?:[^\[\]\n|]*[^\s\[\]|])?)(?:\|([^\[\]\n]+))?\]\]")
def _md_wiki_link_html(match):
    name=_norm(html.unescape(match.group(1)))
    label=(match.group(2) or "").strip() or match.group(1)
    return f'<a href="{_NOTE_LINK_ANCHOR}{_encode_note_link_data({"note_id":None,"note_name":name})}">{label}</a>'
def _md_inline(s):
    s=html.escape(s or "")
    stash=[]
    def keep(fragment):
        stash.append(fragment)
        return f"\x01{len(stash)-1}\x01"
    s=re.sub(r"`([^`]+)`",lambda m:keep(f"<code>{m.group(1)}</code>"),s.replace("\x01",""))
    s=_MD_WIKI_LINK_RX.sub(lambda m:keep(_md_wiki_link_html(m)),s)
    s=re.sub(r"\*\*([^*]+)\*\*|__([^_]+)__",lambda m:f"<b>{m.group(1) or m.group(2)}</b>",s)
    s=re.sub(r"\*([^*]+)\*|(?<![A-Za-z0-9_])_([^_]+)_(?![A-Za-z0-9_])",lambda m:f"<i>{m.group(1) or m.group(2)}</i>",s)
    s=re.sub(r"\[([^\[\]\n]{1,1000})\]\(((?:[^()\s]|\([^()\s]{0,256}\)){1,2048})\)",r'<a href="\2">\1</a>',s)
    return re.sub(r"\x01(\d+)\x01",lambda m:stash[int(m.group(1))],s)
_NOTE_LINK_ANCHOR_HTML_RX=re.compile(r'<a\b[^>]*\bhref="notelink:([A-Za-z0-9_-]+)"[^>]*>(.*?)</a>',re.I|re.S)
def note_links_to_wiki(content):
    def repl(m):
        shown=re.sub(r"[\[\]|]","",_norm(html.unescape(re.sub(r"<[^>]+>","",m.group(2)))))
        name=re.sub(r"[\[\]|]","",_norm(_note_refs.note_ref_name(_decode_note_link_data(m.group(1)))))
        if not name and not shown:return ""
        if not name or _kci(name)==_kci(shown):return html.escape(f"[[{shown or name}]]",quote=False)
        return html.escape(f"[[{name}|{shown}]]" if shown else f"[[{name}]]",quote=False)
    return _NOTE_LINK_ANCHOR_HTML_RX.sub(repl,content or "")
def legacy_cblocks_to_cards(content,note_name=""):
    # One converter for import and for the editor/viewer: upgrade_legacy_content (also handles the old command tables and cmdedit: anchors).
    return upgrade_legacy_content(content,note_name)
_NOTE_BUNDLE_TABLES=("Notes","CommandsNotes","Commands")
_CSV_ZIP_ENTRIES_MAX=200
_CSV_ZIP_MEMBER_MAX=64*1024*1024
_CSV_ZIP_TOTAL_MAX=256*1024*1024
def _read_bundle_tables(dbp):
    out={t:[] for t in _NOTE_BUNDLE_TABLES}
    con=_common_db.connect(dbp,timeout=5)
    try:
        con.row_factory=_db_driver.Row;cur=con.cursor()
        for t in _NOTE_BUNDLE_TABLES:
            try:cur.execute(f"SELECT * FROM {t} ORDER BY id");out[t]=[dict(r) for r in cur.fetchall()]
            except Exception:out[t]=[]
    finally:con.close()
    return out
def note_markdown(row,cache):
    name=_norm(row.get("note_name","")) or "untitled"
    group=_norm(row.get("group_name",""))
    header=f"# {name}\n\n"+(f"_Group: {group}_\n\n" if group else "")
    content=row.get("content","") or ""
    if "note-index" in content:
        if cache.get("notes") is None:cache["notes"]=_load_notes(_db_path(),True)
        content=render_index_blocks(content,cache["notes"],row.get("id"),name)
    return header+_strip_html(note_links_to_wiki(content))
NOTE_EXPORT_MAX=5000
_EXPORT_RESERVED=("CON","PRN","AUX","NUL")+tuple(f"COM{number}" for number in range(1,10))+tuple(f"LPT{number}" for number in range(1,10))
def _export_segment(text):
    safe=re.sub(r'[\\/:*?"<>|\x00-\x1f\x7f]',"_",_norm(text))[:80].strip(" .") or "untitled"
    return "_"+safe if safe.split(".")[0].upper() in _EXPORT_RESERVED else safe
def _id_list(values,limit,message):
    if values is None:return []
    if not isinstance(values,(list,tuple)) or len(values)>limit or any(isinstance(value,bool) or not isinstance(value,int) or value<=0 for value in values):raise ValueError(message)
    return list(dict.fromkeys(values))
def _name_list(values,limit,message):
    if values is None:return []
    if not isinstance(values,(list,tuple)) or len(values)>limit or any(not isinstance(value,str) or not _norm(value) or _kci(value)==_NAV_UNGROUPED_KEY for value in values):raise ValueError(message)
    return _dedupe_ci([_norm(value) for value in values])
def export_selection_plan(note_ids=None,group_names=None,base_group="",dbp=None):
    ids=_id_list(note_ids,NOTE_EXPORT_MAX,"Choose the notes to export.")
    groups=_name_list(group_names,NOTE_EXPORT_MAX,"Choose the groups to export.")
    if not isinstance(base_group,str):raise ValueError("Choose the notes to export.")
    nested=sidebar_prefs()["nested"]
    notes=_load_notes(dbp or _db_path(),True)
    by_id={int(note["id"]):note for note in notes}
    chosen={}
    for note_id in ids:
        if note_id not in by_id:raise ValueError("Note not found.")
        chosen[note_id]=by_id[note_id]
    for group in groups:
        for note in notes:
            if not note.get("archived") and note["group_name"] and _group_is_inside(note["group_name"],group,nested):chosen[int(note["id"])]=note
    if not chosen:raise ValueError("There are no notes to export.")
    if len(chosen)>NOTE_EXPORT_MAX:raise ValueError(f"At most {NOTE_EXPORT_MAX} notes can be exported in one go.")
    base=[part.lower() for part in _note_order.path_parts(base_group)] if nested else []
    rows=[]
    for note in chosen.values():
        parts=_note_order.path_parts(note["group_name"]) if nested else ([note["group_name"]] if note["group_name"] else [])
        if base and [part.lower() for part in parts[:len(base)]]==base:parts=parts[len(base):]
        rows.append({"id":note["id"],"note_name":note["note_name"],"group_name":note["group_name"],"content":note["content"],"folder":parts})
    single=len(rows)==1 and not groups
    if single:default=_export_segment(rows[0]["note_name"])+".md"
    else:default=(_export_segment(_note_order.path_parts(groups[0])[-1]) if len(groups)==1 and not ids else "notes")+".zip"
    return {"rows":rows,"single":single,"default":default}
def export_selection_write(out_path,plan):
    cache={};rows=plan["rows"]
    if plan["single"]:
        with open(out_path,"w",encoding="utf-8",newline="\n") as handle:handle.write(note_markdown(rows[0],cache))
    else:
        used=set()
        with zipfile.ZipFile(out_path,"w",zipfile.ZIP_DEFLATED) as archive:
            for row in rows:
                folder="/".join(_export_segment(part) for part in row["folder"])
                base=_export_segment(row["note_name"]);name=base;number=1
                while (folder+"/"+name).lower() in used:
                    number+=1;name=f"{base}_{number}"
                used.add((folder+"/"+name).lower())
                archive.writestr((folder+"/" if folder else "")+name+".md",note_markdown(row,cache))
    return {"notes":len(rows),"file":os.path.basename(out_path),"single":bool(plan["single"])}
class NotesExport:
    def __init__(self):self.invalid=0;self.commands=[]
    def load(self):
        dbp=_db_path()
        notes=_load_notes(dbp,True)
        return [{"id":n["id"],"note_name":n["note_name"],"group_name":n["group_name"],"tags":n.get("tags",""),"content":n["content"]} for n in notes]
    def export_json(self,out_path,rows):
        data=[{k:r.get(k,"") for k in _NOTE_EXPORT_FIELDS} for r in (rows or [])]
        with open(out_path,"w",encoding="utf-8") as f:json.dump(data,f,ensure_ascii=False,indent=2)
    def export_csv(self,out_path,rows):
        with open(out_path,"w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=_NOTE_EXPORT_FIELDS);w.writeheader()
            for r in (rows or []):w.writerow({k:r.get(k,"") for k in _NOTE_EXPORT_FIELDS})
    def export_markdown_zip(self,out_path,rows):
        cache={}
        with zipfile.ZipFile(out_path,"w",zipfile.ZIP_DEFLATED) as zf:
            used=set()
            for r in (rows or []):
                name=_norm(r.get("note_name","")) or "untitled"
                safe=re.sub(r'[\\/:*?"<>|]',"_",name)[:80] or "untitled"
                fname=safe;n=1
                while fname in used:
                    n+=1;fname=f"{safe}_{n}"
                used.add(fname)
                zf.writestr(f"{fname}.md",note_markdown(r,cache))
    def parse_markdown_folder(self,folder):
        out=[]
        if not folder or not os.path.isdir(folder):return out
        for root,_dirs,files in os.walk(folder):
            rel=os.path.relpath(root,folder)
            group="" if rel in (".","") else rel.replace(os.sep,"/")
            for fname in sorted(files):
                if not fname.lower().endswith((".md",".markdown")):continue
                fpath=os.path.join(root,fname)
                try:
                    with open(fpath,"r",encoding="utf-8") as f:raw=f.read()
                except Exception:continue
                meta,body=_parse_md_frontmatter(raw)
                title=_norm(meta.get("title","")) or os.path.splitext(fname)[0]
                tags=",".join(meta.get("tags") or [])
                content=_markdown_to_html(body)
                out.append({"note_name":title,"group_name":group,"tags":tags,"content":content})
        return out
    def parse_cherrytree(self,path):
        import xml.etree.ElementTree as ET
        out=[]
        try:
            tree=ET.parse(path)
        except Exception as e:
            raise ValueError(f"Not a valid CherryTree (.ctd) file: {e}")
        root=tree.getroot()
        pending=[(top,"") for top in reversed(root.findall("node"))]
        while pending:
            node,group=pending.pop()
            name=_norm(node.get("name","")) or "Untitled"
            parts=[rt.text for rt in node.findall("rich_text") if rt.text]
            body="\n\n".join(parts).strip()
            content="".join(f"<p>{html.escape(p)}</p>" for p in body.split("\n\n") if p.strip())
            out.append({"note_name":name,"group_name":group,"tags":"","content":content})
            pending.extend((child,name) for child in reversed(node.findall("node")))
        return out
    def note_row(self,r):
        if not isinstance(r,dict):return None
        g=lambda k,alt="":_norm("" if r.get(k,r.get(alt)) is None else str(r.get(k,r.get(alt))))
        name=g("note_name","title")
        if not name:return None
        return {"note_name":name,"group_name":g("group_name","group"),"tags":g("tags"),"content":legacy_cblocks_to_cards(str(r.get("content","") or ""))}
    def note_rows(self,items):
        out=[]
        for r in (items or []):
            x=self.note_row(r)
            if x is None:self.invalid+=1
            else:out.append(x)
        return out
    def from_tables(self,tables):
        from Cores.Services import commands_service as _cmd_svc
        lk={_norm(k).lower():v for k,v in (tables or {}).items() if isinstance(v,list)}
        if "notes" not in lk and "commandsnotes" not in lk:raise ValueError("No Notes or CommandsNotes table found.")
        out=self.note_rows(lk.get("notes") or [])
        ce=_cmd_svc.CommandsExport();self.commands=ce.rows(lk.get("commandsnotes") or []);self.invalid+=ce.invalid
        return out
    def from_data(self,d):
        if isinstance(d,dict):return self.from_tables(d)
        if not isinstance(d,list):raise ValueError("Unsupported JSON: expected a list of notes or an object of tables (Notes, CommandsNotes).")
        notes=[r for r in d if not (isinstance(r,dict) and "command" in r and "content" not in r)]
        cmds=[r for r in d if isinstance(r,dict) and "command" in r and "content" not in r]
        return self.from_tables({"Notes":notes,"CommandsNotes":cmds})
    def parse_json(self,path):
        with open(path,"r",encoding="utf-8-sig") as f:d=json.load(f)
        return self.from_data(d)
    def parse_csv(self,path):
        with open(path,"r",encoding="utf-8-sig",newline="") as f:return self.note_rows(list(csv.DictReader(f)))
    def parse_db(self,path):
        try:
            with open(path,"rb") as f:head=f.read(16)
        except Exception as e:raise ValueError(f"Cannot read file: {e}")
        if head!=b"SQLite format 3\x00":raise ValueError("Not a SQLite database file.")
        from Cores.Services import work_import as _work_import
        _work_import._check_content_schema(path)
        return self.from_tables(_read_bundle_tables(path))
    def parse_csv_zip(self,path):
        tables={}
        total=0
        try:
            with zipfile.ZipFile(path,"r") as z:
                members=[info for info in z.infolist() if info.filename.lower().endswith(".csv")]
                if len(members)>_CSV_ZIP_ENTRIES_MAX:raise ValueError("The ZIP file holds too many CSV files.")
                for info in members:
                    with z.open(info) as handle:data=handle.read(_CSV_ZIP_MEMBER_MAX+1)
                    total+=len(data)
                    if len(data)>_CSV_ZIP_MEMBER_MAX or total>_CSV_ZIP_TOTAL_MAX:raise ValueError("The ZIP file is too large once unpacked.")
                    txt=data.decode("utf-8-sig","ignore")
                    tables[os.path.splitext(os.path.basename(info.filename))[0]]=list(csv.DictReader(io.StringIO(txt,newline="")))
        except zipfile.BadZipFile:raise ValueError("Not a valid ZIP file.")
        return self.from_tables(tables)
    def export_json_all(self,out_path):
        with open(out_path,"w",encoding="utf-8") as f:json.dump(_read_bundle_tables(_db_path()),f,ensure_ascii=False,indent=2)
    def export_csv_zip(self,out_path):
        tables=_read_bundle_tables(_db_path())
        with zipfile.ZipFile(out_path,"w",zipfile.ZIP_DEFLATED) as zf:
            for t,rows in tables.items():
                cols=[];[cols.append(k) for r in rows for k in r.keys() if k not in cols]
                buf=io.StringIO();w=csv.DictWriter(buf,fieldnames=cols or ["id"]);w.writeheader()
                for r in rows:w.writerow({k:("" if r.get(k) is None else r.get(k)) for k in cols})
                zf.writestr(f"{t}.csv",buf.getvalue())
    def export_db(self,out_path,pin=None):
        # A plain SQLite copy of every note and command: with encryption at rest on it needs the PIN typed now (and is audited).
        from Cores.Services import security_service as _sec
        ok,msg=_sec.plain_export_allowed(pin,"notes export (SQLite DB)")
        if not ok:raise ValueError(msg)
        if os.path.exists(out_path):os.remove(out_path)
        tables=_read_bundle_tables(_db_path())
        con=_common_db.connect(out_path)
        try:
            _ensure_schema(con);_ensure_cmd_schema(con)
            cur=con.cursor()
            for t,rows in tables.items():
                cols=set(_table_cols(cur,t))
                for r in rows:
                    ks=[k for k in r.keys() if k in cols]
                    if ks:cur.execute(f"INSERT INTO {t}({','.join(ks)}) VALUES({','.join('?'*len(ks))})",[r[k] for k in ks])
            con.commit()
        finally:con.close()
    def build_plan(self,incoming,base,cmd_base=None):
        base_by_key={}
        for r in (base or []):base_by_key.setdefault(_norm(r.get("note_name","")).lower(),r)
        new=[];dups=[];seen=set()
        for r in (incoming or []):
            k=_norm(r.get("note_name","")).lower()
            if not k or k in seen:self.invalid+=1;continue
            seen.add(k)
            if k in base_by_key:dups.append({"table":"Notes","key":r.get("note_name",""),"incoming":r,"existing":base_by_key[k]})
            else:new.append(r)
        plan={"new":new,"dups":dups,"new_commands":[],"invalid":self.invalid}
        if self.commands:
            from Cores.Services import commands_service as _cmd_svc
            ce=_cmd_svc.CommandsExport();cp=ce.build_plan(self.commands,ce.load() if cmd_base is None else cmd_base)
            plan["new_commands"]=cp["new"];plan["dups"]+=cp["dups"];plan["invalid"]+=cp["invalid"]
        return plan
    def apply_plan(self,plan,decisions):
        dbp=_db_path();decisions=decisions or {}
        res={"added":0,"replaced":0,"overwritten":0,"skipped":0,"bad":0,"invalid":int((plan or {}).get("invalid",0) or 0)}
        def do_save(note_id,r):
            content=sanitize_note_html(r.get("content","") or "")
            save_note(dbp,note_id,r["note_name"],r.get("group_name",""),content,extract_editor_cmd_cards(content),r.get("tags",""))
        for r in ((plan or {}).get("new") or []):
            try:do_save(None,r);res["added"]+=1
            except Exception as e:res["bad"]+=1;_log("[!]",f"Notes import row failed ({e})")
        cmd_dups=[];cmd_dec={}
        for idx,d in enumerate((plan or {}).get("dups") or []):
            act=decisions.get(idx,"Skip")
            if d.get("table")=="CommandsNotes":cmd_dec[len(cmd_dups)]=act;cmd_dups.append(d);continue
            if act not in ("Replace","Overwrite"):res["skipped"]+=1;continue
            incoming=d.get("incoming") or {};existing=d.get("existing") or {}
            try:
                if act=="Replace":do_save(existing.get("id"),dict(incoming,note_name=existing.get("note_name") or incoming["note_name"]));res["replaced"]+=1
                else:
                    if not _delete_note(dbp,existing.get("note_name","")):raise ValueError("Could not remove the existing note.")
                    do_save(None,incoming);res["overwritten"]+=1
            except Exception as e:res["bad"]+=1;_log("[!]",f"Notes import row failed ({e})")
        if (plan or {}).get("new_commands") or cmd_dups:
            from Cores.Services import commands_service as _cmd_svc
            r2=_cmd_svc.CommandsExport().apply_plan({"new":plan.get("new_commands") or [],"dups":cmd_dups,"invalid":0},cmd_dec)
            for k in ("added","replaced","overwritten","skipped","bad"):res[k]+=r2.get(k,0)
        return res
