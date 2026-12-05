import hashlib,json,logging,os,re,secrets,threading,time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import doc_store as _doc_store
FORMAT="loya-profile-shards"
VERSION=1
SHARD_MIN_PROFILES=200
SHARD_MIN_BYTES=2*1024*1024
RETRY_LIMIT=3
READ_ATTEMPTS=3
GRACE_SECONDS=600
CACHE_WORKSPACES=4
SYNC_WRITES_MAX=64
FETCH_CHUNK=400
BACKUP_TABLE="ProfileStoreBackups"
BACKUP_TABLE_SQL="CREATE TABLE IF NOT EXISTS ProfileStoreBackups(workspace_id TEXT NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(workspace_id,kind))"
PRE_SHARD="pre_shard"
STATE="state"
SHARD_DIR="targets/"
_LOG=logging.getLogger("Target")
_KEY_RX=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_DOC_RX=re.compile(r"^targets/([A-Za-z0-9][A-Za-z0-9_-]{0,90})\.(\d{1,12})-([0-9a-f]{6})\.json$")
_TEMP_RX=re.compile(r"^targets/_manifest\.(\d{1,12})-([0-9a-f]{6})\.json$")
_RESERVED=frozenset(["con","prn","aux","nul"]+["com%d"%number for number in range(1,10)]+["lpt%d"%number for number in range(1,10)])
_LOCKS={}
_LOCKS_GUARD=threading.Lock()
_CACHE=OrderedDict()
_CACHE_LOCK=threading.Lock()
_CLEANED=set()
class ShardError(Exception):pass
class _Changed(Exception):pass
def _now():return datetime.now(timezone.utc).isoformat()
def _sha(text):return hashlib.sha256(text.encode("utf-8")).hexdigest()
def _row_text(row):return json.dumps(row,ensure_ascii=False,separators=(",",":"))
def _canonical(row):return json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def _manifest_text(manifest):return json.dumps(manifest,ensure_ascii=False,separators=(",",":"))
def _number(value,default=0):
    try:return int(value)
    except (TypeError,ValueError):return default
def _seconds(value):
    try:return float(value)
    except (TypeError,ValueError):return 0.0
def _workspace(rel):return _doc_store.workspace_of(rel)
def _base(rel):return "Profiles/%s/"%_workspace(rel)
def _full(rel):return os.path.join(_common_db.data_dir(),*rel.split("/"))
def _in_db():return _common_db.encryption_configured()
def _targets_path(workspace_id):
    from Cores import target_profiles as _target_profiles
    return _target_profiles.profile_targets_json_path(workspace_id or None)
def _resolve(workspace_id=None,path=None):
    path=path or _targets_path(workspace_id)
    rel=_doc_store.rel_name(path)
    if not _workspace(rel):raise ShardError("This is not a profiles document.")
    return _workspace(rel),path,rel
def _path_lock(rel):
    with _LOCKS_GUARD:return _LOCKS.setdefault(rel,threading.RLock())
def is_manifest(value):return isinstance(value,dict) and value.get("format")==FORMAT and isinstance(value.get("order"),list) and isinstance(value.get("shards"),dict)
def parse_manifest(text):
    if not isinstance(text,str) or not text.lstrip().startswith("{"):return None
    try:value=json.loads(text)
    except ValueError:return None
    return value if is_manifest(value) else None
def _looks_sharded(head):return isinstance(head,str) and head.lstrip().startswith("{") and FORMAT in head
def _read_file(full):
    for attempt in range(4):
        try:
            with open(full,"rb") as handle:return handle.read().decode("utf-8")
        except FileNotFoundError:return None
        except PermissionError:
            if attempt==3:raise
            time.sleep(0.02*(attempt+1))
def _replace(source,target):
    for attempt in range(20):
        try:
            os.replace(source,target);return
        except PermissionError:
            if os.name!="nt" or attempt==19:raise
            time.sleep(0.01*(attempt+1))
def _write_file(full,text,sync=False):
    os.makedirs(os.path.dirname(full),exist_ok=True)
    temp="%s.%d.%d.tmp"%(full,os.getpid(),threading.get_ident())
    try:
        with open(temp,"wb") as handle:
            handle.write(text.encode("utf-8"))
            if sync:
                handle.flush();os.fsync(handle.fileno())
        _replace(temp,full)
    except BaseException:
        try:os.remove(temp)
        except OSError:pass
        raise
def _write_parts(writes,sync):
    folders=set();written=[]
    try:
        for name,text,_sha_value in writes:
            full=_full(name)
            folder=os.path.dirname(full)
            if folder not in folders:
                os.makedirs(folder,exist_ok=True);folders.add(folder)
            written.append(name)
            with open(full,"wb") as handle:
                handle.write(text.encode("utf-8"))
                if sync:
                    handle.flush();os.fsync(handle.fileno())
    except BaseException:
        for name in written:_remove_file(_full(name))
        raise
    return written
def _remove_file(full):
    try:
        os.remove(full);return True
    except FileNotFoundError:return True
    except OSError:return False
def _mark(full):
    try:
        status=os.stat(full);return (status.st_mtime_ns,status.st_size)
    except OSError:return None
@contextmanager
def _session(write=False):
    if not _in_db():
        yield None
        return
    con=_doc_store._con()
    try:
        con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield con
        if write:con.commit()
        else:con.rollback()
    except BaseException:
        try:con.rollback()
        except Exception:pass
        raise
    finally:con.close()
def _load(rel,con=None):
    if con is not None:
        row=_doc_store._row(rel,con)
        return (row[0],_seconds(row[1])) if row else None
    full=_full(rel)
    text=_read_file(full)
    if text is None:return None
    try:stamp=os.path.getmtime(full)
    except OSError:stamp=time.time()
    return text,stamp
def _head(rel):
    if _in_db():
        con=_doc_store._con()
        try:row=con.execute("SELECT substr(data,1,96) FROM AppDocs WHERE name=?",(rel,)).fetchone()
        finally:con.close()
        return row[0] if row else None
    try:
        with open(_full(rel),"rb") as handle:return handle.read(96).decode("utf-8","replace")
    except FileNotFoundError:return None
def _fetch(names,con=None):
    out={}
    if con is not None:
        for start in range(0,len(names),FETCH_CHUNK):
            chunk=names[start:start+FETCH_CHUNK]
            for name,data in con.execute("SELECT name,data FROM AppDocs WHERE name IN (%s)"%",".join("?"*len(chunk)),chunk).fetchall():out[name]=data
        return out
    for name in names:
        try:text=_read_file(_full(name))
        except (OSError,ValueError):text=None
        if text is not None:out[name]=text
    return out
def _names(rel,con=None):
    prefix=_base(rel)+SHARD_DIR
    if con is not None:return [row[0] for row in con.execute("SELECT name FROM AppDocs WHERE substr(name,1,?)=?",(len(prefix),prefix)).fetchall()]
    try:return [prefix+name for name in os.listdir(_full(prefix.rstrip("/")))]
    except OSError:return []
def _cache_get(rel):
    with _CACHE_LOCK:
        found=_CACHE.get(rel)
        if found is not None:_CACHE.move_to_end(rel)
        return found or {}
def _cache_put(rel,docs):
    with _CACHE_LOCK:
        _CACHE[rel]=docs;_CACHE.move_to_end(rel)
        while len(_CACHE)>CACHE_WORKSPACES:_CACHE.popitem(last=False)
def _forget(rel):
    with _CACHE_LOCK:_CACHE.pop(rel,None)
def clear_cache():
    with _CACHE_LOCK:_CACHE.clear()
def _entry_doc(entry):
    doc=entry.get("doc") if isinstance(entry,dict) else None
    return doc if isinstance(doc,str) and _DOC_RX.match(doc) and isinstance(entry.get("sha256"),str) else None
def _texts(rel,manifest,con=None,use_cache=True):
    base=_base(rel)
    cached=_cache_get(rel) if use_cache else {}
    plan=[];wanted=[]
    for key in manifest["order"]:
        entry=manifest["shards"].get(key) if isinstance(key,str) else None
        doc=_entry_doc(entry)
        if doc is None:
            plan.append((None,None));continue
        name=base+doc
        plan.append((name,entry["sha256"]))
        hit=cached.get(name)
        if not (hit and hit[0]==entry["sha256"]):wanted.append(name)
    fetched=_fetch(wanted,con) if wanted else {}
    texts=[];problems=[];docs={}
    for index,(name,sha) in enumerate(plan):
        hit=cached.get(name) if name else None
        if hit and hit[0]==sha:text=hit[1]
        else:
            text=fetched.get(name) if name else None
            if text is None or _sha(text)!=sha:
                problems.append(index);texts.append(text);continue
        docs[name]=(sha,text);texts.append(text)
    return texts,problems,docs
def _parses(text):
    try:
        json.loads(text);return True
    except (TypeError,ValueError):return False
def _snapshot(rel,strict=False):
    found=None
    for attempt in range(READ_ATTEMPTS):
        if attempt:time.sleep(0.05*attempt)
        try:
            with _session() as con:
                loaded=_load(rel,con)
                if loaded is None:return None
                manifest=parse_manifest(loaded[0])
                if manifest is None:return {"kind":"plain","text":loaded[0],"mtime":loaded[1]}
                texts,problems,docs=_texts(rel,manifest,con)
        except (OSError,ValueError):
            if attempt==READ_ATTEMPTS-1 and found is None:raise
            continue
        found=(manifest,texts,problems,loaded[1])
        if not problems:
            _cache_put(rel,docs)
            return {"kind":"sharded","manifest":manifest,"texts":texts,"mtime":loaded[1]}
    manifest,texts,problems,stamp=found
    if strict:raise ShardError("%d of %d profiles cannot be read back."%(len(problems),len(texts)))
    return {"kind":"sharded","manifest":manifest,"texts":_salvage(rel,manifest,texts,problems),"mtime":stamp,"damaged":True}
def _other_generation(rel,key):
    prefix=SHARD_DIR+key+"."
    best=None
    with _session() as con:
        for name in _names(rel,con):
            doc=name[len(_base(rel)):]
            if not doc.startswith(prefix) or not _DOC_RX.match(doc):continue
            if con is not None:
                row=_doc_store._row(name,con)
                candidate=(_seconds(row[1]),row[0]) if row else None
            else:
                try:candidate=(os.path.getmtime(_full(name)),_read_file(_full(name)))
                except (OSError,ValueError):candidate=None
            if candidate and candidate[1] is not None and _parses(candidate[1]) and (best is None or candidate[0]>best[0]):best=candidate
    return best[1] if best else None
def _backup_rows(workspace_id):
    try:
        stored=_backup_get(workspace_id,PRE_SHARD)
        rows=json.loads(stored[0]) if stored else []
    except Exception:return {}
    return {row["id"]:_row_text(row) for row in rows if isinstance(row,dict) and isinstance(row.get("id"),str)} if isinstance(rows,list) else {}
def _salvage(rel,manifest,texts,problems):
    fixed=list(texts);lost=0;recovered=0;backup=None
    for index in problems:
        key=manifest["order"][index]
        text=texts[index] if isinstance(texts[index],str) and _parses(texts[index]) else None
        if text is None and isinstance(key,str):
            try:text=_other_generation(rel,key)
            except Exception:text=None
        if text is None:
            if backup is None:backup=_backup_rows(_workspace(rel))
            entry=manifest["shards"].get(key) if isinstance(key,str) else None
            ident=entry.get("id") if isinstance(entry,dict) and isinstance(entry.get("id"),str) else key
            text=backup.get(ident)
        if text is None:lost+=1
        else:recovered+=1
        fixed[index]=text
    _LOG.info(f"[!] Profiles of {_workspace(rel)}: {len(problems)} parts could not be read as written, {recovered} recovered, {lost} missing")
    try:_set_state(_workspace(rel),damage={"at":_now(),"parts":len(problems),"recovered":recovered,"missing":lost})
    except Exception:pass
    return [text for text in fixed if text is not None]
def _rows(texts):
    try:return json.loads("["+",".join(texts)+"]")
    except ValueError:
        out=[]
        for text in texts:
            try:out.append(json.loads(text))
            except ValueError:continue
        return out
def read(path,default=None):
    rel=_doc_store.rel_name(path)
    try:found=_snapshot(rel)
    except Exception:return default
    if found is None:return default
    if found["kind"]=="plain":
        try:value=json.loads(found["text"])
        except ValueError:return default
        return default if value is None else value
    return _rows(found["texts"])
def assemble_offline(rel,manifest,read_text):
    if not is_manifest(manifest) or not _workspace(rel):return None
    base=_base(rel);rows=[];missing=0
    for key in manifest["order"]:
        entry=manifest["shards"].get(key) if isinstance(key,str) else None
        doc=_entry_doc(entry)
        try:text=read_text(base+doc) if doc else None
        except Exception:text=None
        if not isinstance(text,str) or _sha(text)!=entry["sha256"] or not _parses(text):
            missing+=1;continue
        rows.append(json.loads(text))
    if missing:_LOG.info(f"[!] {missing} profiles of an imported split document could not be read")
    return rows
def raw(rel):
    found=_snapshot(rel)
    if found is None:return None
    if found["kind"]=="plain":return found["text"],found["mtime"]
    return "["+",".join(found["texts"])+"]",found["mtime"]
def is_sharded(path):
    rel=_doc_store.rel_name(path)
    if not _workspace(rel):return False
    try:return _looks_sharded(_head(rel))
    except Exception:return False
def _keys(rows,texts):
    out=[];seen={row["id"].lower() for row,text in zip(rows,texts) if text is None}
    for row,text in zip(rows,texts):
        if text is None:
            out.append(row["id"]);continue
        ident=row.get("id") if isinstance(row,dict) else None
        if isinstance(ident,str) and _KEY_RX.match(ident) and ident.lower() not in _RESERVED:key=ident
        else:key="h"+_sha(text if ident is None else json.dumps(ident,ensure_ascii=False))[:20]
        candidate=key;number=2
        while candidate.lower() in seen:
            candidate="%s_d%d"%(key,number);number+=1
        seen.add(candidate.lower());out.append(candidate)
    return out
def _entry(doc,sha,text,row):
    entry={"doc":doc,"sha256":sha,"bytes":len(text.encode("utf-8")),"revision":_number(row.get("revision"),0) if isinstance(row,dict) else 0}
    if isinstance(row,dict) and isinstance(row.get("id"),str):entry["id"]=row["id"]
    return entry
def _reusable(rows,changed):
    if changed is None:return set()
    counts={}
    for row in rows:
        ident=row.get("id") if isinstance(row,dict) else None
        if isinstance(ident,str):counts[ident.lower()]=counts.get(ident.lower(),0)+1
    return {ident for ident in (row.get("id") for row in rows if isinstance(row,dict)) if isinstance(ident,str) and ident not in changed and counts.get(ident.lower())==1 and _KEY_RX.match(ident) and ident.lower() not in _RESERVED}
def _plan(rel,rows,manifest,in_db,changed=None):
    base=_base(rel)
    generation=_number(manifest.get("generation"))+1
    token="%d-%s"%(generation,secrets.token_hex(3))
    old=manifest.get("shards") if isinstance(manifest.get("shards"),dict) else {}
    reuse={ident for ident in _reusable(rows,changed) if _entry_doc(old.get(ident)) and old[ident].get("id")==ident}
    texts=[None if isinstance(row,dict) and row.get("id") in reuse else _row_text(row) for row in rows]
    keys=_keys(rows,texts)
    entries={};writes=[]
    for key,row,text in zip(keys,rows,texts):
        entry=old.get(key)
        if text is None:
            entries[key]=entry;continue
        sha=_sha(text)
        if _entry_doc(entry) and entry["sha256"]==sha:
            entries[key]=entry;continue
        doc="%s%s.%s.json"%(SHARD_DIR,key,token)
        entries[key]=_entry(doc,sha,text,row)
        writes.append((base+doc,text,sha))
    kept={entry["doc"] for entry in entries.values()}
    dropped=[doc for doc in (_entry_doc(entry) for entry in old.values()) if doc and doc not in kept]
    retired={};expired=[]
    if not in_db:
        now=time.time()
        previous=manifest.get("retired") if isinstance(manifest.get("retired"),dict) else {}
        for doc,stamp in previous.items():
            if doc in kept or not isinstance(doc,str) or not _DOC_RX.match(doc):continue
            if now-_seconds(stamp)>=GRACE_SECONDS:expired.append(base+doc)
            else:retired[doc]=_seconds(stamp)
        for doc in dropped:retired.setdefault(doc,now)
    new={"format":FORMAT,"version":VERSION,"generation":generation,"order":keys,"shards":entries,"retired":retired}
    changed=bool(writes) or keys!=manifest.get("order")
    return {"manifest":new,"writes":writes,"retire":[base+doc for doc in dropped] if in_db else [],"expired":expired,"changed":changed,"token":token}
def _remember(rel,plan):
    cached=_cache_get(rel);base=_base(rel)
    new={name:(sha,text) for name,text,sha in plan["writes"]}
    docs={}
    for key in plan["manifest"]["order"]:
        entry=plan["manifest"]["shards"][key];name=base+entry["doc"]
        hit=new.get(name) or cached.get(name)
        if hit and hit[0]==entry["sha256"]:docs[name]=hit
    _cache_put(rel,docs)
def _write_db(rel,obj,changed=None):
    with _session(write=True) as con:
        loaded=_load(rel,con)
        manifest=parse_manifest(loaded[0]) if loaded else None
        if manifest is None or not isinstance(obj,list):
            _doc_store.put_raw(rel,_doc_store._dumps(obj),con=con)
            if manifest is not None:
                for name in _names(rel,con):con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
            _forget(rel)
            return True
        plan=_plan(rel,obj,manifest,True,changed)
        if not plan["changed"]:return True
        for name,text,_sha_value in plan["writes"]:_doc_store.put_raw(name,text,con=con)
        _doc_store.put_raw(rel,_manifest_text(plan["manifest"]),con=con)
        for name in plan["retire"]:con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
    _remember(rel,plan)
    return True
def _write_files(rel,obj,changed=None):
    full=_full(rel)
    mark=_mark(full)
    loaded=_load(rel)
    manifest=parse_manifest(loaded[0]) if loaded else None
    if manifest is None or not isinstance(obj,list):
        if not _doc_store._file_write(full,obj):return False
        _forget(rel)
        return True
    plan=_plan(rel,obj,manifest,False,changed)
    if not plan["changed"]:return True
    written=_write_parts(plan["writes"],len(plan["writes"])<=SYNC_WRITES_MAX)
    try:
        if _mark(full)!=mark:raise _Changed()
        _write_file(full,_manifest_text(plan["manifest"]),True)
    except BaseException:
        for name in written:_remove_file(_full(name))
        raise
    for name in plan["expired"]:_remove_file(_full(name))
    _remember(rel,plan)
    return True
def write(path,obj,changed=None):
    rel=_doc_store.rel_name(path)
    changed=None if changed is None else {str(item) for item in changed}
    try:
        with _path_lock(rel):
            for attempt in range(READ_ATTEMPTS):
                try:return _write_db(rel,obj,changed) if _in_db() else _write_files(rel,obj,changed)
                except _Changed:time.sleep(0.02*(attempt+1))
        return False
    except Exception as error:
        _LOG.info(f"[!] Profiles of {_workspace(rel)} were not written ({type(error).__name__})")
        return False
def remove(path):
    rel=_doc_store.rel_name(path)
    try:
        with _path_lock(rel):
            _forget(rel)
            if _in_db():
                with _session(write=True) as con:
                    for name in [rel]+_names(rel,con):con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
                return True
            names=_names(rel)
            if not _remove_file(_full(rel)):return False
            for name in names:_remove_file(_full(name))
            return True
    except Exception:return False
def save_changed(workspace_id,rows,changed=None,removed=None,order=None):
    rows=[row for row in rows or []]
    gone={str(item) for item in removed or []}
    if gone:rows=[row for row in rows if not (isinstance(row,dict) and str(row.get("id")) in gone)]
    if order:
        place={str(ident):index for index,ident in enumerate(order)}
        rows=sorted(rows,key=lambda row:place.get(str(row.get("id")) if isinstance(row,dict) else "",len(place)))
    return write(_targets_path(workspace_id),rows,changed)
def _ensure_table(con):
    con.execute(BACKUP_TABLE_SQL)
def _backup_put(workspace_id,kind,data):
    with _common_db.connection(_common_db.db_path(),timeout=10) as con:
        _ensure_table(con)
        con.execute(f"INSERT INTO {BACKUP_TABLE}(workspace_id,kind,data,created_at) VALUES(?,?,?,?) ON CONFLICT(workspace_id,kind) DO UPDATE SET data=excluded.data,created_at=excluded.created_at",(workspace_id,kind,data,_now()))
def _backup_get(workspace_id,kind):
    with _common_db.connection(_common_db.db_path(),timeout=10) as con:
        _ensure_table(con)
        row=con.execute(f"SELECT data,created_at FROM {BACKUP_TABLE} WHERE workspace_id=? AND kind=?",(workspace_id,kind)).fetchone()
    return (row[0],row[1]) if row else None
def _state(workspace_id):
    try:
        stored=_backup_get(workspace_id,STATE)
        value=json.loads(stored[0]) if stored else {}
    except Exception:return {}
    return value if isinstance(value,dict) else {}
def _set_state(workspace_id,**changes):
    state=_state(workspace_id);state.update(changes)
    _backup_put(workspace_id,STATE,json.dumps(state,ensure_ascii=False))
    return state
def drop_workspace(workspace_id):
    try:
        with _common_db.connection(_common_db.db_path(),timeout=10) as con:
            _ensure_table(con)
            return con.execute(f"DELETE FROM {BACKUP_TABLE} WHERE workspace_id=?",(str(workspace_id or ""),)).rowcount
    except Exception as error:
        _LOG.info(f"[!] Profile store copies of the deleted workspace were not removed ({type(error).__name__})")
        return 0
def backup_text(workspace_id):
    stored=_backup_get(workspace_id,PRE_SHARD)
    return stored[0] if stored else None
def _max_generation(rel,con=None):
    top=0
    for name in _names(rel,con):
        doc=name[len(_base(rel)):]
        found=_DOC_RX.match(doc) or _TEMP_RX.match(doc)
        if found:top=max(top,int(found.group(2) if found.re is _DOC_RX else found.group(1)))
    return top
def _parity(rows,texts):
    if len(texts)!=len(rows):raise ShardError(f"Parity check failed: {len(texts)} of {len(rows)} profiles were read back.")
    for index,(row,text) in enumerate(zip(rows,texts)):
        if _canonical(row)!=_canonical(json.loads(text)):raise ShardError(f"Parity check failed at profile {index+1}.")
def _fresh(rel,rows,generation,in_db):
    return _plan(rel,rows,{"generation":generation-1,"order":[],"shards":{}},in_db)
def _switch_on_db(rel,text,rows):
    with _session(write=True) as con:
        loaded=_load(rel,con)
        if loaded is None or loaded[0]!=text:raise _Changed()
        plan=_fresh(rel,rows,_max_generation(rel,con)+1,True)
        for name,shard_text,_sha_value in plan["writes"]:_doc_store.put_raw(name,shard_text,con=con)
        texts,problems,_docs=_texts(rel,plan["manifest"],con,False)
        if problems:raise ShardError(f"Parity check failed: {len(problems)} profiles were not read back.")
        _parity(rows,texts)
        referenced={_base(rel)+entry["doc"] for entry in plan["manifest"]["shards"].values()}
        for name in _names(rel,con):
            if name not in referenced:con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
        _doc_store.put_raw(rel,_manifest_text(plan["manifest"]),con=con)
    return plan
def _switch_on_files(rel,text,rows):
    full=_full(rel)
    mark=_mark(full)
    plan=_fresh(rel,rows,_max_generation(rel)+1,False)
    temp=_base(rel)+SHARD_DIR+"_manifest."+plan["token"]+".json"
    written=_write_parts(plan["writes"],False)
    try:
        _write_file(_full(temp),_manifest_text(plan["manifest"]),True);written.append(temp)
        stored=parse_manifest(_read_file(_full(temp)))
        if stored is None:raise ShardError("The new profile index cannot be read back.")
        texts,problems,_docs=_texts(rel,stored,None,False)
        if problems:raise ShardError(f"Parity check failed: {len(problems)} profiles were not read back.")
        _parity(rows,texts)
        if _mark(full)!=mark or _read_file(full)!=text:raise _Changed()
        _replace(_full(temp),full)
        written.remove(temp)
    except BaseException:
        for name in written:_remove_file(_full(name))
        raise
    return plan
def switch_on(workspace_id=None,path=None,force=False):
    workspace,path,rel=_resolve(workspace_id,path)
    with _path_lock(rel):
        if force:_set_state(workspace,single=False,attempts=0)
        state=_state(workspace)
        try:
            with _session() as con:loaded=_load(rel,con)
            if loaded is None:return {"ok":False,"message":"There are no profiles to split."}
            if parse_manifest(loaded[0]) is not None:return {"ok":True,"message":"The profiles are already stored one document per profile."}
            rows=json.loads(loaded[0])
            if not isinstance(rows,list):raise ShardError("The profiles document is not a list.")
            _backup_put(workspace,PRE_SHARD,loaded[0])
            plan=_switch_on_db(rel,loaded[0],rows) if _in_db() else _switch_on_files(rel,loaded[0],rows)
        except _Changed:return {"ok":False,"message":"The profiles changed while they were being split. LOYA tries again on the next load."}
        except Exception as error:
            attempts=_number(state.get("attempts"))+1
            message=str(error) if isinstance(error,ShardError) else f"{type(error).__name__} while splitting the profiles"
            _LOG.info(f"[!] Profiles of {workspace} stay in one document: {message} (attempt {attempts} of {RETRY_LIMIT})")
            try:_set_state(workspace,attempts=attempts,last_error=message,last_parity={"ok":False,"at":_now(),"profiles":0,"message":message})
            except Exception:pass
            return {"ok":False,"message":message,"attempts":attempts}
        _remember(rel,plan)
        _CLEANED.add(_full(rel))
        if not _in_db():cleanup(path)
        _set_state(workspace,attempts=0,single=False,last_error="",last_parity={"ok":True,"at":_now(),"profiles":len(rows),"message":""})
        _LOG.info(f"[+] Profiles of {workspace} are stored one document per profile ({len(rows)} profiles)")
        return {"ok":True,"message":f"{len(rows)} profiles are stored one document per profile.","profiles":len(rows)}
def _switch_back_db(rel):
    with _session(write=True) as con:
        loaded=_load(rel,con)
        manifest=parse_manifest(loaded[0]) if loaded else None
        if manifest is None:return None
        texts,problems,_docs=_texts(rel,manifest,con,False)
        if problems:raise ShardError(f"{len(problems)} profiles cannot be read, so the profiles stay split. Restore a backup or contact support.")
        rows=json.loads("["+",".join(texts)+"]")
        _doc_store.put_raw(rel,_doc_store._dumps(rows),con=con)
        _parity(rows,[_row_text(row) for row in json.loads(_load(rel,con)[0])])
        for name in _names(rel,con):con.execute("DELETE FROM AppDocs WHERE name=?",(name,))
    return rows
def _switch_back_files(rel):
    full=_full(rel)
    mark=_mark(full)
    loaded=_load(rel)
    manifest=parse_manifest(loaded[0]) if loaded else None
    if manifest is None:return None
    texts,problems,_docs=_texts(rel,manifest,None,False)
    if problems:raise ShardError(f"{len(problems)} profiles cannot be read, so the profiles stay split. Restore a backup or contact support.")
    rows=json.loads("["+",".join(texts)+"]")
    temp="%s.%d.single.tmp"%(full,os.getpid())
    try:
        _write_file(temp,_doc_store._dumps(rows),True)
        _parity(rows,[_row_text(row) for row in json.loads(_read_file(temp))])
        if _mark(full)!=mark:raise _Changed()
        _replace(temp,full)
    except BaseException:
        _remove_file(temp)
        raise
    for name in _names(rel):_remove_file(_full(name))
    try:os.rmdir(_full(_base(rel)+SHARD_DIR.rstrip("/")))
    except OSError:pass
    return rows
def switch_back(workspace_id=None,path=None):
    workspace,path,rel=_resolve(workspace_id,path)
    with _path_lock(rel):
        try:rows=_switch_back_db(rel) if _in_db() else _switch_back_files(rel)
        except _Changed:return {"ok":False,"message":"The profiles changed meanwhile. Try again."}
        except Exception as error:
            message=str(error) if isinstance(error,ShardError) else f"{type(error).__name__} while joining the profiles"
            _LOG.info(f"[!] Profiles of {workspace} stay split: {message}")
            return {"ok":False,"message":message}
        _forget(rel)
        _set_state(workspace,single=True,attempts=0,last_error="",last_parity={"ok":True,"at":_now(),"profiles":len(rows or []),"message":"joined"})
        if rows is None:return {"ok":True,"message":"The profiles are already stored as one document."}
        _LOG.info(f"[+] Profiles of {workspace} are stored as one document again ({len(rows)} profiles)")
        return {"ok":True,"message":f"{len(rows)} profiles are stored as one document again.","profiles":len(rows)}
def cleanup(path):
    rel=_doc_store.rel_name(path)
    if not _workspace(rel):return 0
    removed=0
    with _path_lock(rel):
        if _in_db():
            with _session(write=True) as con:
                loaded=_load(rel,con)
                manifest=parse_manifest(loaded[0]) if loaded else None
                if manifest is None:return 0
                referenced={_base(rel)+doc for doc in (_entry_doc(entry) for entry in manifest["shards"].values()) if doc}
                for name in _names(rel,con):
                    if name in referenced:continue
                    con.execute("DELETE FROM AppDocs WHERE name=?",(name,));removed+=1
            return removed
        loaded=_load(rel)
        manifest=parse_manifest(loaded[0]) if loaded else None
        if manifest is None:return 0
        referenced={_base(rel)+doc for doc in (_entry_doc(entry) for entry in manifest["shards"].values()) if doc}
        now=time.time()
        for name in _names(rel):
            if name in referenced:continue
            try:age=max(0.0,now-os.path.getmtime(_full(name)))
            except OSError:continue
            if age>=GRACE_SECONDS and _remove_file(_full(name)):removed+=1
    return removed
def maybe_switch_on(workspace_id=None,path=None,rows=None):
    try:
        workspace,path,rel=_resolve(workspace_id,path)
        head=_head(rel)
        if head is None:return False
        if _looks_sharded(head):
            if _full(rel) not in _CLEANED:
                _CLEANED.add(_full(rel));cleanup(path)
            return False
        size=(_doc_store.signature(path) or (0,0))[1]
        if _number(rows)<SHARD_MIN_PROFILES and size<SHARD_MIN_BYTES:return False
        state=_state(workspace)
        if state.get("single") or _number(state.get("attempts"))>=RETRY_LIMIT:return False
        return bool(switch_on(workspace,path).get("ok"))
    except Exception:return False
def status(workspace_id=None,path=None):
    workspace,path,rel=_resolve(workspace_id,path)
    state=_state(workspace)
    try:backup=_backup_get(workspace,PRE_SHARD)
    except Exception:backup=None
    out={"workspace_id":workspace,"mode":"missing","encrypted":_in_db(),"profiles":0,"bytes":0,"documents":0,"generation":0,"threshold":{"profiles":SHARD_MIN_PROFILES,"bytes":SHARD_MIN_BYTES},"kept_as_one":bool(state.get("single")),"attempts":_number(state.get("attempts")),"retry_limit":RETRY_LIMIT,"last_parity":state.get("last_parity") or None,"last_error":state.get("last_error") or "","damage":state.get("damage") or None,"backup_at":backup[1] if backup else ""}
    with _session() as con:loaded=_load(rel,con)
    if loaded is None:return out
    manifest=parse_manifest(loaded[0])
    if manifest is None:
        try:rows=json.loads(loaded[0])
        except ValueError:rows=None
        out.update(mode="single",profiles=len(rows) if isinstance(rows,list) else 0,bytes=len(loaded[0].encode("utf-8")),documents=1)
        return out
    out.update(mode="sharded",profiles=len(manifest["order"]),generation=_number(manifest.get("generation")),documents=len(manifest["order"])+1,bytes=len(loaded[0].encode("utf-8"))+sum(_number(entry.get("bytes")) for entry in manifest["shards"].values() if isinstance(entry,dict)))
    return out
