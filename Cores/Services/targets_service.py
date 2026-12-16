import os,json,logging,hashlib,re,html,base64,ipaddress,copy,functools,threading
from Cores import common_db as _common_db
from Cores import settings_lock as _settings_lock
from logging.handlers import RotatingFileHandler
from datetime import datetime,timezone
from Cores.Update import health_check as _health_check
from Cores import recycle_bin as _recycle_bin
from Cores import note_targets as _note_targets
from Cores import target_profiles as _profiles
from Cores import doc_store as _doc_store
from Cores import elements as _elements
from Cores import command_text as _command_text
from Cores.Services.profiles import catalog as _profile_catalog
from Cores.Services.profiles import element_config as _element_config
from Cores.Services.profiles import migrate as _profile_migrate
from Cores.Services.profiles import drafts as _profile_drafts
from Cores.Services.profiles import model as _profile_model
from Cores.Services.profiles import shards as _profile_shards
from Cores.Services.profiles import values as _profile_values
from Cores.Services import event_triggers as _event_triggers
def _abs(*p):return os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..",*p)
def _log_setup():
    d=_health_check.logs_dir();os.makedirs(d,exist_ok=True)
    lg=logging.getLogger("Target");lg.setLevel(logging.INFO)
    fp=os.path.abspath(os.path.join(d,"Target_log.log"))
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
def _data_dir():
    d=_health_check.data_dir();os.makedirs(d,exist_ok=True);return d
def _db_path():
    return _health_check.db_path()
def _paths(profile_id=None):
    return _profiles.profile_target_values_path(profile_id),_profiles.profile_targets_json_path(profile_id)
def list_profiles():return _profiles.list_profiles()
def active_profile_id():return _profiles.active_profile_id()
def create_profile(name):return _profiles.create_profile(name)
def rename_profile(pid,name):return _profiles.rename_profile(pid,name)
def switch_profile(pid):return _profiles.switch_profile(pid)
def delete_profile(pid):
    result=_profiles.delete_profile(pid)
    if result and result[0]:
        _profile_migrate.drop_backup(pid)
        _profile_shards.drop_workspace(pid)
        _profile_drafts.drop_workspace(pid)
        try:
            with _common_db.connection(_db_path(),timeout=5) as con:
                _common_db.ensure_schema(con)
                _note_targets.remove_profile(con.cursor(),pid)
                con.commit()
        except Exception as e:_log("[!]",f"Note links of the deleted profile were not removed ({e})")
        try:
            from Cores.Services.projects import store as _project_store
            _project_store.on_workspace_deleted(pid)
        except Exception as e:_log("[!]",f"Projects of the deleted profile were not moved to the Recycle Bin ({e})")
    return result
def _target_note_ids(profile_id,target_id):
    with _common_db.connection(_db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        return _note_targets.note_ids_of_target(con.cursor(),profile_id,target_id)
def _remove_target_links(profile_id,target_id):
    with _common_db.connection(_db_path(),timeout=5) as con:
        _common_db.ensure_schema(con)
        _note_targets.remove_target(con.cursor(),profile_id,target_id)
        con.commit()
def notes_of(target_id,profile_id=None):
    from Cores.Services import notes_service as _notes_svc
    return _notes_svc.target_note_list(target_id,profile_id or active_profile_id())
def _now():return datetime.now(timezone.utc).isoformat()
def _norm(s):return (str(s) if s is not None else "").strip()
def _kci(s):return _norm(s).lower()
def _sid(s):return hashlib.sha256(_norm(s).lower().encode("utf-8")).hexdigest()[:16]
def _clamp_u16(n):
    try:n=int(n)
    except Exception:return 0
    if n<0:n=0
    if n>65535:n=65535
    return n
_SETTINGS_CACHE=None
_SETTINGS_MTIME=None
_KEY_RE_STRICT=re.compile(r"^[^{}\r\n]+$")
_KEY_RE_EXT=re.compile(r"^[^{}\r\n]+$")
def _settings_path():
    return _health_check.settings_path()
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
    saved=_settings_lock.write_json(_settings_path(),data)
    _SETTINGS_CACHE=None
    return saved
def _allow_dots_colons():
    s=_read_settings()
    t=s.get("targets",{}) if isinstance(s,dict) else {}
    return bool(t.get("allow_dots_colons",False))
@_settings_lock.serialized
def _set_allow_dots_colons(val):
    s=_load_settings()
    t=s.get("targets",{}) if isinstance(s.get("targets",{}),dict) else {}
    t["allow_dots_colons"]=bool(val)
    s["targets"]=t
    return _write_settings(s)
# Quotes, $ and backticks never appear in a target key: they mark shell/JSON braces such as ${HOME}, {"a":1}, awk '{print $1}' or { $_.Name }.
# Commas, pipes, =, <, >, parentheses, *, ; and backslashes mark jq objects {id,email}, bash brace expansion {a,b}, regex counts {2,3},
# format strings and code blocks - none is a placeholder (Cores/elements.py decides what is an element in a command).
_KEY_BAD_CHARS=frozenset('"\'$`,;=|<>()*\\')
_KEY_NUMERIC_RE=re.compile(r"[\d\s.]+")
def _is_valid_key(k):
    k=_norm(k)
    if not k or any(c in _KEY_BAD_CHARS for c in k):return False
    if _KEY_NUMERIC_RE.fullmatch(k):return False
    return bool(_KEY_RE_EXT.fullmatch(k))
def _strip_braces(k):
    k=_norm(k)
    if len(k)>=2 and k.startswith("{") and k.endswith("}"):k=_norm(k[1:-1])
    return k
_TOKEN_RE=re.compile(r"(cmdedit:|cmddelete:|cmdcard:)([A-Za-z0-9_-]+)")
def _table_cols(cur,t):
    try:cur.execute(f"PRAGMA table_info({t})");return [r[1] for r in cur.fetchall()]
    except Exception:return []
def _extract_keys_from_text(text):
    return [k for k in _elements.keys(_command_text.decode(text)) if _is_valid_key(k)]
def _older_keys_from_text(text):
    return [span["key"] for span in _elements.older(_command_text.decode(text)) if _is_valid_key(span["key"])]
def _used_keys_from_text(text):return _extract_keys_from_text(text)+_older_keys_from_text(text)
def _extract_keys_from_db(dbp,tables=("Commands","CommandsNotes")):
    keys=[]
    seen=set()
    if not dbp or not os.path.isfile(dbp):return keys
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        for table in tables:
            col="command"
            try:
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
                if not cur.fetchone():continue
                cols=set(_table_cols(cur,table))
                if col not in cols:continue
                q="SELECT {col} FROM {table} WHERE {col} LIKE '%{{%' AND {col} LIKE '%}}%'".format(col=col,table=table)
                cur.execute(q)
                for (text,) in cur.fetchall():
                    for k in _extract_keys_from_text(text):
                        lk=_kci(k)
                        if lk in seen:continue
                        seen.add(lk)
                        keys.append(k)
            except Exception:
                continue
        return keys
    except Exception as e:
        _log("[!]",f"Read keys from DB failed ({e})")
        return keys
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _command_links_map(dbp,include_unlinked=False):
    links={}
    if not dbp or not os.path.isfile(dbp):return links
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        tables=("CommandsNotes","Commands") if include_unlinked else ("Commands",)
        for table in tables:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
            if not cur.fetchone():continue
            cols=set(_table_cols(cur,table))
            if "command" not in cols:continue
            q=f"SELECT command FROM {table} WHERE command LIKE '%{{%' AND command LIKE '%}}%'"
            cur.execute(q)
            for (text,) in cur.fetchall():
                if not text:continue
                keys=set(_used_keys_from_text(text))
                for k in keys:
                    lk=_kci(k)
                    links[lk]=links.get(lk,0)+1
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='Notes'")
        if cur.fetchone():
            cols=set(_table_cols(cur,"Notes"))
            if "content" in cols:
                cur.execute("SELECT content FROM Notes WHERE content LIKE '%cmdedit:%' OR content LIKE '%cmdcard:%' OR content LIKE '%cmddelete:%'")
                for (content,) in cur.fetchall():
                    keys=set()
                    for cmd in _note_token_commands(content):keys.update(_used_keys_from_text(cmd))
                    for k in keys:
                        lk=_kci(k)
                        links[lk]=links.get(lk,0)+1
        return links
    except Exception as e:
        _log("[!]",f"Read links from DB failed ({e})")
        return links
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _all_placeholder_usage(dbp):
    used={}
    def record(k,older):
        lk=_kci(k)
        if not lk:return
        if lk not in used:used[lk]={"key":k,"count":0,"older":older}
        used[lk]["count"]+=1
    def record_all(text):
        for k in _extract_keys_from_text(text):record(k,False)
        for k in _older_keys_from_text(text):record(k,True)
    if not dbp or not os.path.isfile(dbp):return used
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        for table in ("CommandsNotes","Commands"):
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
            if not cur.fetchone():continue
            cols=set(_table_cols(cur,table))
            if "command" not in cols:continue
            cur.execute(f"SELECT command FROM {table}")
            for (text,) in cur.fetchall():
                record_all(text)
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='Notes'")
        if cur.fetchone():
            cols=set(_table_cols(cur,"Notes"))
            if "content" in cols:
                cur.execute("SELECT content FROM Notes")
                for (content,) in cur.fetchall():
                    if not content:continue
                    for cmd in _note_token_commands(content):record_all(cmd)
                    record_all(content)
        return used
    except Exception as e:
        _log("[!]",f"Audit placeholder scan failed ({e})")
        return used
    finally:
        try:
            if con:con.close()
        except Exception:pass
def audit_keys():
    dbp=_db_path()
    store=Store()
    used=_all_placeholder_usage(dbp)
    unused=[]
    for k,v in store.values.items():
        if _kci(k) not in used:
            unused.append({"key":k,"priority":_clamp_u16(_priority_from(v)),"manual":_manual_from(v)})
    registered={_kci(k) for k in store.values.keys()}
    undefined=[{"key":u["key"],"count":u["count"]} for lk,u in used.items() if lk not in registered and not u["older"]]
    unused.sort(key=lambda x:x["key"].lower())
    undefined.sort(key=lambda x:x["key"].lower())
    return {"unused":unused,"undefined":undefined}
def _parse_dt(s):
    try:
        if not s:return None
        v=str(s).replace("Z","+00:00")
        return datetime.fromisoformat(v)
    except Exception:
        return None
def _command_last_seen_map(dbp,include_unlinked=False):
    out={}
    if not dbp or not os.path.isfile(dbp):return out
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        tables=("CommandsNotes","Commands") if include_unlinked else ("Commands",)
        for table in tables:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
            if not cur.fetchone():continue
            cols=set(_table_cols(cur,table))
            if "command" not in cols:continue
            time_col="updated_at" if "updated_at" in cols else ("created_at" if "created_at" in cols else "")
            if not time_col:continue
            q=f"SELECT command,{time_col} FROM {table} WHERE command LIKE '%{{%' AND command LIKE '%}}%'"
            cur.execute(q)
            for cmd,ts in cur.fetchall():
                if not cmd:continue
                dt=_parse_dt(ts)
                if not dt:continue
                keys=set(_used_keys_from_text(cmd))
                for k in keys:
                    lk=_kci(k)
                    cur_dt=out.get(lk)
                    if cur_dt is None or dt>cur_dt:
                        out[lk]=dt
        return out
    except Exception as e:
        _log("[!]",f"Read last seen from DB failed ({e})")
        return out
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _save_last_seen_map(dbp,last_seen_map):
    if not dbp or not os.path.isfile(dbp):return False
    if not isinstance(last_seen_map,dict):return False
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS TargetKeyStats(key TEXT PRIMARY KEY,last_seen TEXT)")
        for k,dt in last_seen_map.items():
            if not k or not dt:continue
            cur.execute("INSERT INTO TargetKeyStats(key,last_seen) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET last_seen=excluded.last_seen",(str(k),dt.isoformat()))
        con.commit()
        return True
    except Exception as e:
        _log("[!]",f"Save last seen failed ({e})")
        try:
            if con:con.rollback()
        except Exception:pass
        return False
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _delete_key_stats(dbp,key):
    if not dbp or not os.path.isfile(dbp):return False
    k=_norm(key)
    if not k:return False
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS TargetKeyStats(key TEXT PRIMARY KEY,last_seen TEXT)")
        cur.execute("DELETE FROM TargetKeyStats WHERE lower(key)=?",(k.lower(),))
        con.commit()
        return bool(cur.rowcount)
    except Exception as e:
        _log("[!]",f"Delete key stats failed ({e})")
        try:
            if con:con.rollback()
        except Exception:pass
        return False
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _rename_key_stats(dbp,old_key,new_key):
    if not dbp or not os.path.isfile(dbp):return False
    ok=_norm(old_key);nk=_norm(new_key)
    if not ok or not nk:return False
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        cur.execute("CREATE TABLE IF NOT EXISTS TargetKeyStats(key TEXT PRIMARY KEY,last_seen TEXT)")
        cur.execute("SELECT last_seen FROM TargetKeyStats WHERE lower(key)=?",(ok.lower(),))
        r=cur.fetchone()
        if not r:return False
        last_seen=r[0]
        cur.execute("DELETE FROM TargetKeyStats WHERE lower(key)=?",(ok.lower(),))
        cur.execute("INSERT INTO TargetKeyStats(key,last_seen) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET last_seen=excluded.last_seen",(nk,last_seen))
        con.commit()
        return True
    except Exception as e:
        _log("[!]",f"Rename key stats failed ({e})")
        try:
            if con:con.rollback()
        except Exception:pass
        return False
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _commands_for_key(dbp,key,include_unlinked=False):
    out=[]
    if not dbp or not os.path.isfile(dbp):return out
    lk=_kci(key)
    if not lk:return out
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        cur=con.cursor()
        tables=[("Commands","Linked")]
        if include_unlinked:tables.append(("CommandsNotes","Unlinked"))
        for table,label in tables:
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
            if not cur.fetchone():continue
            cols=set(_table_cols(cur,table))
            if "command" not in cols:continue
            field="note_name" if "note_name" in cols else "''"
            q=f"SELECT {field},command FROM {table} WHERE lower(command) LIKE ?"
            cur.execute(q,(f"%{{{lk}}}%",))
            for note,cmd in cur.fetchall():
                if not cmd:continue
                out.append({"note":_norm(note) or "Unlinked","command":_clean_cmd_text(cmd),"src":label})
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='Notes'")
        if cur.fetchone():
            cols=set(_table_cols(cur,"Notes"))
            if "content" in cols:
                field="note_name" if "note_name" in cols else "''"
                cur.execute(f"SELECT {field},content FROM Notes WHERE content LIKE '%cmdedit:%' OR content LIKE '%cmdcard:%' OR content LIKE '%cmddelete:%'")
                for note,content in cur.fetchall():
                    for cmd in _note_token_commands(content):
                        if lk in {_kci(x) for x in _used_keys_from_text(cmd)}:
                            out.append({"note":_norm(note) or "Note","command":cmd,"src":"Note block"})
        return out
    except Exception:
        return out
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _replace_placeholders(text,old_keys,new_key):
    if not text:return text
    out=str(text)
    plain=_command_text.decode(out)
    if plain==out:return _elements.rename(out,old_keys,new_key)
    if _is_rich_text(plain):return _elements.rename_in_markup(out,old_keys,new_key)
    _plain,places=_command_text.decode_with_places(out)
    renamed=[];last=0
    for start,end,replacement in _elements.rename_edits(plain,old_keys,new_key):
        renamed+=[out[last:places[start]],html.escape(replacement,quote=False)]
        last=places[end]
    return "".join(renamed)+out[last:]
_RICH_TEXT_MARKS=("<span","<pre","<p","<div","<br","style=","-qt-")
def _is_rich_text(text):
    low=text.lower()
    return any(mark in low for mark in _RICH_TEXT_MARKS)
def _clean_cmd_text(text):
    if text is None:return ""
    raw=_command_text.decode(text)
    if _is_rich_text(raw):
        raw=re.sub(r"<[^>]+>"," ",raw)
    raw=raw.replace("\xa0"," ")
    raw=re.sub(r"[ \t\r\f\v]+"," ",raw)
    raw=re.sub(r"\n\s+","\n",raw)
    raw=re.sub(r"\s+\n","\n",raw)
    return raw.strip()
def _decode_cmd_token(token):
    t=_norm(token)
    if not t:return {}
    pad="="*((4-len(t)%4)%4)
    try:
        raw=base64.urlsafe_b64decode(t+pad).decode("utf-8")
        d=json.loads(raw)
        return d if isinstance(d,dict) else {}
    except Exception:
        return {}
def _encode_cmd_token(data):
    if not isinstance(data,dict):return ""
    raw=json.dumps(data,ensure_ascii=False)
    b=base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")
    return b.rstrip("=")
def _note_token_commands(text):
    out=[];seen=set()
    for _,token in _TOKEN_RE.findall(str(text or "")):
        if token in seen:continue
        seen.add(token)
        d=_decode_cmd_token(token)
        cmd=_clean_cmd_text(d.get("command","") if isinstance(d,dict) else "")
        if cmd:out.append(cmd)
    return out
def _update_note_tokens(html_text,old_keys,new_key):
    if not html_text:return html_text
    def repl(m):
        prefix=m.group(1);token=m.group(2)
        d=_decode_cmd_token(token)
        if not d:return m.group(0)
        cmd=d.get("command","")
        new_cmd=_replace_placeholders(cmd,old_keys,new_key)
        if new_cmd==cmd:return m.group(0)
        d["command"]=new_cmd
        nt=_encode_cmd_token(d)
        if not nt:return m.group(0)
        return prefix+nt
    return _TOKEN_RE.sub(repl,html_text)
def _rename_placeholders_db(dbp,old_keys,new_key):
    res={"commands":0,"commands_notes":0,"notes":0}
    if not dbp or not os.path.isfile(dbp):return res
    if not isinstance(old_keys,(list,tuple,set)):old_keys=[old_keys]
    old_keys=[_norm(k) for k in old_keys if _norm(k)]
    if not old_keys:return res
    con=None
    try:
        con=_common_db.connect(dbp,timeout=5)
        con.execute("BEGIN IMMEDIATE")
        cur=con.cursor()
        for table,label in (("Commands","commands"),("CommandsNotes","commands_notes")):
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(table,))
            if not cur.fetchone():continue
            cols=set(_table_cols(cur,table))
            if "command" not in cols:continue
            q=f"SELECT id,command FROM {table} WHERE command LIKE '%{{%' AND command LIKE '%}}%'"
            cur.execute(q)
            for rid,cmd in cur.fetchall():
                new_cmd=_replace_placeholders(cmd,old_keys,new_key)
                if new_cmd!=cmd:
                    cur.execute(f"UPDATE {table} SET command=? WHERE id=?",(new_cmd,int(rid)))
                    res[label]+=1
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='Notes'")
        if cur.fetchone():
            cols=set(_table_cols(cur,"Notes"))
            if "content" in cols:
                q="SELECT id,content FROM Notes WHERE (content LIKE '%{{%' AND content LIKE '%}}%') OR content LIKE '%cmdedit:%' OR content LIKE '%cmdcard:%' OR content LIKE '%cmddelete:%'"
                cur.execute(q)
                for rid,htmls in cur.fetchall():
                    new_html=_elements.rename_in_markup(htmls,old_keys,new_key)
                    new_html=_update_note_tokens(new_html,old_keys,new_key)
                    if new_html!=htmls:
                        cur.execute("UPDATE Notes SET content=? WHERE id=?",(new_html,int(rid)))
                        res["notes"]+=1
        con.commit()
        return res
    except Exception as e:
        _log("[!]",f"Rename placeholders failed ({e})")
        try:
            if con:con.rollback()
        except Exception:pass
        return res
    finally:
        try:
            if con:con.close()
        except Exception:pass
def _priority_from(v):
    if isinstance(v,dict):
        return v.get("priority",v.get("value",0))
    return v
def _manual_from(v):
    if isinstance(v,dict):
        return bool(v.get("manual",False))
    return False
def _serialize_values(values):
    out={}
    if not isinstance(values,dict):return out
    for k,v in values.items():
        nk=_norm(k)
        if not nk:continue
        entry={"priority":_clamp_u16(_priority_from(v))}
        if _manual_from(v):entry["manual"]=True
        out[nk]=entry
    return out
def _read_json(p,default):
    if _doc_store.active(p):return _doc_store.read_json(p,default)
    try:
        if not os.path.isfile(p):return default
        with open(p,"r",encoding="utf-8") as f:
            v=json.load(f)
            return v if v is not None else default
    except Exception as e:
        _log("[!]",f"Read JSON failed: {p} ({e})")
        return default
def _write_json(p,obj):
    if _doc_store.active(p):return _doc_store.write_json(p,obj)
    try:
        os.makedirs(os.path.dirname(p),exist_ok=True)
        t=p+".tmp"
        with open(t,"w",encoding="utf-8") as f:json.dump(obj,f,ensure_ascii=False,indent=2)
        os.replace(t,p)
        return True
    except Exception as e:
        _log("[!]",f"Write JSON failed: {p} ({e})")
        try:
            if os.path.isfile(t):os.remove(t)
        except Exception:pass
        return False
def _pretty(obj):return json.dumps(obj,ensure_ascii=False,indent=2)
_ENGAGEMENT_STATUSES={"not_started","in_progress","compromised","reported"}
def _norm_engagement_status(s):
    v=_kci(s)
    return v if v in _ENGAGEMENT_STATUSES else "not_started"
SERVICES_MAX=500
def norm_services(services):
    out=[]
    for item in services if isinstance(services,list) else []:
        if not isinstance(item,dict):continue
        try:port=int(item.get("port"))
        except (TypeError,ValueError):continue
        if not 0<=port<=65535:continue
        out.append({"port":port,"proto":_norm(item.get("proto") or "tcp").lower()[:12],"service":_norm(item.get("service"))[:120],"version":" ".join(_norm(item.get("version")).split())[:300]})
        if len(out)>=SERVICES_MAX:break
    return out
_CIDR_RE=re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}/\d{1,2}$")
def is_cidr(value):
    return bool(_CIDR_RE.match(_norm(value)))
def expand_cidr(value,limit=1024):
    v=_norm(value)
    try:
        net=ipaddress.ip_network(v,strict=False)
    except Exception as e:
        raise ValueError(f"Invalid CIDR: {e}")
    hosts=list(net.hosts()) if net.num_addresses>2 else list(net)
    total=len(hosts)
    return {"network":str(net),"total":total,"hosts":[str(h) for h in hosts[:limit]],"truncated":total>limit}
# Called after a note/command save (ORIG _auto_add_target_values): registers new {KEY}s in the active profile. Never raises.
def auto_add_target_values(profile_id=None):
    try:return Store(profile_id).auto_added
    except Exception as e:
        _log("[!]",f"Auto-add target values failed ({e})")
        return 0
# Fingerprint of everything a Store is read from; when it changes a cached Store is stale.
def store_signature(profile_id=None):
    pid=profile_id or _profiles.active_profile_id()
    vp,tp=_paths(pid)
    dbp=_db_path() or ""
    out=[pid]
    for p in (vp,tp):out.append(_doc_store.signature(p))
    for p in (dbp,dbp+"-wal"):
        try:
            st=os.stat(p);out.append((st.st_mtime_ns,st.st_size))
        except OSError:out.append(None)
    return tuple(out)
TARGET_ARCHIVE_KEYS=("archived","archived_at","archived_reason","last_used_at")
def visible_targets(targets,include_archived=False):return [t for t in targets or [] if include_archived or not t.get("archived_at")]
BUILTIN_REMOVE_MESSAGE="Built-in elements cannot be removed. Hide it in the element editor."
def _ci_get(mapping,key):
    lk=_kci(key)
    return next((v for k,v in (mapping or {}).items() if _kci(k)==lk),None)
def _service_ports(services):return [{"port":s["port"],"protocol":s.get("proto") or "tcp","service":s.get("service",""),"version":s.get("version",""),"status":"open"} for s in norm_services(services)]
def port_status_usage():
    used=set()
    for workspace in _profiles.list_profiles():
        rows=_read_json(_profiles.profile_targets_json_path(workspace.get("id")),[])
        for row in rows if isinstance(rows,list) else []:
            profile=row.get("profile") if isinstance(row,dict) else None
            for entry in (profile or {}).get("ports") or []:
                if isinstance(entry,dict) and entry.get("status"):used.add(str(entry["status"]))
    return used
def unregister_element_everywhere(name):
    lk=_kci(name)
    if not lk or _command_links_map(_db_path(),include_unlinked=True).get(lk,0)>0:return 0
    removed=0
    for workspace in _profiles.list_profiles():
        path=_profiles.profile_target_values_path(workspace.get("id"))
        with workspace_lock(workspace.get("id")):
            data=_read_json(path,{})
            if not isinstance(data,dict):continue
            kept={k:v for k,v in data.items() if _kci(k)!=lk}
            if len(kept)!=len(data):
                if _write_json(path,kept):removed+=1
    return removed
def _registry_keys(data):
    if isinstance(data,dict):return list(data)
    if isinstance(data,list):return [(item.get("key") or item.get("name")) if isinstance(item,dict) else item for item in data]
    return []
def element_registered_elsewhere(name,workspace_id):
    lk=_kci(name)
    for workspace in _profiles.list_profiles():
        if _norm(workspace.get("id"))==_norm(workspace_id):continue
        if any(_kci(key)==lk for key in _registry_keys(_read_json(_profiles.profile_target_values_path(workspace.get("id")),{}))):return True
    return False
_WORKSPACE_LOCKS={}
_PROJECTED={}
_WORKSPACE_LOCKS_GUARD=threading.Lock()
def workspace_lock(workspace_id):
    key=_norm(workspace_id) or _norm(_profiles.active_profile_id())
    with _WORKSPACE_LOCKS_GUARD:return _WORKSPACE_LOCKS.setdefault(key,threading.RLock())
def _row_fingerprint(row):
    try:return hash(json.dumps(row,ensure_ascii=False,separators=(",",":"),default=str))
    except (TypeError,ValueError):return None
def _locked_writer(method):
    @functools.wraps(method)
    def locked(self,*arguments,**keywords):
        with workspace_lock(self.profile_id):
            self._reload_if_stale()
            return method(self,*arguments,**keywords)
    return locked
def restore_targets_backup(profile_id=None,target_keys=None):return _profile_migrate.restore_backup(profile_id or _profiles.active_profile_id(),target_keys)
def restore_targets_preview(profile_id=None):return _profile_migrate.restore_preview(profile_id or _profiles.active_profile_id())
UPGRADE_NOTICE_KEY="upgrade_notice_seen"
def upgrade_notice():
    settings=_read_settings()
    section=settings.get("targets",{}) if isinstance(settings,dict) else {}
    if isinstance(section,dict) and section.get(UPGRADE_NOTICE_KEY):return {"show":False,"workspaces":[]}
    upgraded=set(_profile_migrate.backup_workspaces())
    if not upgraded:return {"show":False,"workspaces":[]}
    names=[{"id":_norm(item.get("id")),"name":_norm(item.get("name"))} for item in _profiles.list_profiles() if _norm(item.get("id")) in upgraded]
    active=_norm(_profiles.active_profile_id())
    return {"show":True,"workspaces":names,"active_has_backup":active in upgraded}
@_settings_lock.serialized
def dismiss_upgrade_notice():
    settings=_load_settings()
    section=settings.get("targets",{}) if isinstance(settings.get("targets",{}),dict) else {}
    section[UPGRADE_NOTICE_KEY]=True
    settings["targets"]=section
    return bool(_write_settings(settings))
def _storage_call(action,workspace_id):
    workspace=_norm(workspace_id) or _profiles.active_profile_id()
    if workspace not in {_norm(item.get("id")) for item in _profiles.list_profiles()}:return {"ok":False,"message":"That workspace does not exist."}
    with workspace_lock(workspace):
        try:return action(workspace)
        except _profile_shards.ShardError as error:return {"ok":False,"message":str(error)}
def storage_status(workspace_id=None):
    def read(workspace):return dict(_profile_shards.status(workspace),ok=True)
    return _storage_call(read,workspace_id)
def store_as_one_document(workspace_id=None):return _storage_call(_profile_shards.switch_back,workspace_id)
def store_split(workspace_id=None):return _storage_call(lambda workspace:_profile_shards.switch_on(workspace,force=True),workspace_id)
class Store:
    def __init__(self,profile_id=None):
        self.profile_id=profile_id or _profiles.active_profile_id()
        self.values_path,self.targets_path=_paths(self.profile_id)
        self._snapshots={}
        self._upgraded=[]
        self._fingerprints={}
        self._backup_pending=False
        with workspace_lock(self.profile_id):
            self._backup_documents={"target_values.json":_profile_migrate.raw_text(self.values_path)}
            self.values=self._load_values()
            self.targets=self._load_targets()
            if not self._upgraded:self._backup_documents=None
            self._auto_add_values_from_db()
            self._register_builtin_elements()
            self._finish_upgrade()
            self._prune_targets_to_current_keys(save=True)
            self._shard_if_big()
    def _shard_if_big(self):
        if self._backup_pending:return
        if not _profile_shards.maybe_switch_on(self.profile_id,self.targets_path,len(self.targets)):return
        self._disk_signature=_doc_store.signature(self.targets_path)
        if self._projected_mark is not None:self._remember_projection(self._projected_mark)
    def ordered_keys(self):
        items=[(k,_clamp_u16(_priority_from(v))) for k,v in self.values.items()]
        items.sort(key=lambda x:(x[1],x[0].lower()))
        return [k for k,_ in items]
    def _load_values(self):
        exists=_doc_store.exists(self.values_path)
        d=_read_json(self.values_path,{})
        out={}
        seen=set()
        dupe=False
        invalid=False
        def addk(k,val,manual=False):
            nonlocal dupe
            nonlocal invalid
            nk=_norm(k)
            if not nk:return
            if not _is_valid_key(nk):
                invalid=True
                return
            lk=_kci(nk)
            if lk in seen:
                dupe=True
                return
            seen.add(lk)
            out[nk]={"priority":_clamp_u16(val),"manual":bool(manual)}
        if isinstance(d,list):
            for it in d:
                if isinstance(it,str):addk(it,0)
                elif isinstance(it,dict):
                    k=it.get("key") if "key" in it else it.get("name")
                    addk(k,it.get("priority",it.get("value",0)),it.get("manual",False))
        elif isinstance(d,dict):
            for k,v in d.items():
                if isinstance(v,dict):addk(k,v.get("priority",v.get("value",0)),v.get("manual",False))
                elif isinstance(v,int):addk(k,v,False)
                else:addk(k,0,False)
        if not out:out={}
        changed=dupe or invalid or (not exists)
        for k,v in out.items():
            if not isinstance(v,dict) or "priority" not in v:
                out[k]={"priority":_clamp_u16(_priority_from(v)),"manual":False};changed=True
            else:
                vv=_clamp_u16(v.get("priority",0))
                if vv!=v.get("priority"):out[k]["priority"]=vv;changed=True
                mm=bool(v.get("manual",False))
                if v.get("manual",False)!=mm:out[k]["manual"]=mm;changed=True
        if changed or not (isinstance(d,dict) and all(isinstance(v,dict) and "priority" in v for v in d.values())):_write_json(self.values_path,_serialize_values(out))
        self._values_signature=_doc_store.signature(self.values_path)
        _log("[+]",f"Values loaded: {len(out)}")
        return out
    def _clean_row(self,t):
        name=_norm(t.get("name",""))
        if not name:return None
        st=_kci(t.get("status","not_used"))
        st="live" if st=="live" else "not_used"
        vals=t.get("values",{})
        if not isinstance(vals,dict):vals={}
        row={"id":t.get("id") or _sid(name),"name":name,"status":st,"engagement_status":_norm_engagement_status(t.get("engagement_status","not_started")),"values":{str(k):("" if v is None else str(v)) for k,v in vals.items()},"created":t.get("created") or _now(),"updated":t.get("updated") or _now()}
        services=norm_services(t.get("services"))
        if services:row["services"]=services
        for key in TARGET_ARCHIVE_KEYS:
            if t.get(key):row[key]=t[key]
        if row.get("archived_at"):row["archived"]=True;row["status"]="not_used"
        else:row.pop("archived",None);row.pop("archived_reason",None)
        if _profile_migrate.is_current(t):
            row["schema"]=_profile_model.SCHEMA_VERSION
            row["kind"]=_profile_catalog.normalize_kind(t.get("kind"))
            try:row["revision"]=max(1,int(t.get("revision") or 1))
            except (TypeError,ValueError):row["revision"]=1
            row["profile"]=t["profile"]
            _profile_model.ensure_profile(row)
        return row
    def _load_targets(self):
        d=_read_json(self.targets_path,[])
        if not isinstance(d,list):d=[]
        out=[]
        config=None
        for t in d:
            if not isinstance(t,dict):continue
            row=self._clean_row(t)
            if row is None:continue
            if not _profile_migrate.is_current(row):
                if config is None:config=_element_config.load()
                row,_changed=_profile_migrate.upgrade_row(row,list(self.values),config)
                self._upgraded.append(row.get("id"))
            out.append(row)
        self._take_snapshots(out)
        self._fingerprints={row.get("id"):_row_fingerprint(row) for row in out}
        self._disk_signature=_doc_store.signature(self.targets_path)
        known=_PROJECTED.get(self._projection_key())
        self._projected_mark=known[1] if known and known[0]==self._disk_signature and self._disk_signature is not None else None
        _log("[+]",f"Targets loaded: {len(out)}")
        return out
    def _take_snapshots(self,rows=None):
        self._snapshots={t.get("id"):(dict(t.get("values") or {}),copy.deepcopy(t.get("services") or [])) for t in (self.targets if rows is None else rows)}
    def _register_builtin_elements(self):
        existing={_kci(k) for k in self.values.keys()}
        added=0
        for name in _element_config.visible_builtin_names():
            if _kci(name) in existing:continue
            self.values[name]={"priority":0,"manual":False}
            existing.add(_kci(name));added+=1
        if added and self.save_values():_log("[+]",f"Built-in elements registered: {added}")
        return added
    def _finish_upgrade(self):
        if not self._upgraded:return False
        count=len(self._upgraded);self._upgraded=[]
        self._backup_pending=True
        if self.save_targets():
            _log("[+]",f"Targets upgraded to schema 2: {count}")
            return True
        return False
    def _backup_ready(self):
        if not self._backup_pending:return True
        if not _profile_migrate.ensure_backup(self.profile_id,self._backup_documents):
            _log("[!]",f"Targets of {self.profile_id} stay on schema 1 on disk: the backup could not be written, the next load tries again")
            return False
        self._backup_pending=False;self._backup_documents=None
        return True
    def _reload_if_stale(self):
        with workspace_lock(self.profile_id):
            if _doc_store.signature(self.values_path)!=getattr(self,"_values_signature",None):self.values=self._load_values()
            if _doc_store.signature(self.targets_path)!=getattr(self,"_disk_signature",None):
                self.targets=self._load_targets()
                self._finish_upgrade()
    def _auto_add_values_from_db(self):
        self.auto_added=0
        keys=_extract_keys_from_db(_db_path())
        if not keys:return 0
        existing={_kci(k) for k in self.values.keys()}
        added=0
        for k in keys:
            lk=_kci(k)
            if lk in existing:continue
            self.values[k]={"priority":0,"manual":False}
            existing.add(lk)
            added+=1
        if added:
            if self.save_values():_log("[+]",f"Auto-added target values: {added}")
        self.auto_added=added
        return added
    def save_values(self):
        with workspace_lock(self.profile_id):
            ok=_write_json(self.values_path,_serialize_values(self.values))
            if ok:self._values_signature=_doc_store.signature(self.values_path)
            return ok
    def _route_legacy_writes(self,t,config):
        snap=self._snapshots.get(t.get("id"))
        if snap is None:return False
        old_values,old_services=snap
        current=t.get("values") if isinstance(t.get("values"),dict) else {}
        changed=False
        for k,v in current.items():
            if _norm(v)!=_norm(_ci_get(old_values,k)):
                _profile_model.legacy_set_value(t,k,_norm(v),"api",config);changed=True
        for k in old_values:
            if _ci_get(current,k) is None:
                _profile_model.legacy_set_value(t,k,"","api",config);changed=True
        if norm_services(t.get("services"))!=norm_services(old_services):
            _profile_model.merge_ports(t,_service_ports(t.get("services")),"api");changed=True
        if changed:t["revision"]=int(t.get("revision") or 1)+1
        return changed
    def _registry_values(self,projected):
        registry={_kci(k):k for k in self.values}
        return {registry[_kci(k)]:v for k,v in (projected or {}).items() if _kci(k) in registry and _norm(v)}
    def _changed_ids(self):return {t.get("id") for t in self.targets if t.get("id") not in self._fingerprints or self._fingerprints.get(t.get("id"))!=_row_fingerprint(t)}
    def _merged_rows(self,changed):
        mine={t.get("id"):t for t in self.targets}
        disk=_read_json(self.targets_path,[])
        out=[];seen=set()
        for item in disk if isinstance(disk,list) else []:
            if not isinstance(item,dict):continue
            item_id=item.get("id")
            if item_id in seen:continue
            seen.add(item_id)
            if item_id in changed and item_id in mine:out.append(mine[item_id])
            elif item_id in mine or item_id not in self._fingerprints:out.append(item)
        out.extend(t for t in self.targets if t.get("id") not in seen and t.get("id") not in self._fingerprints)
        return out
    def save_targets(self):
        with workspace_lock(self.profile_id):
            if not self._backup_ready():return False
            stale=_doc_store.signature(self.targets_path)!=getattr(self,"_disk_signature",None)
            changed=self._changed_ids() if stale else None
            config=_element_config.load()
            mark=self._projection_mark()
            trusted=not stale and mark==self._projected_mark
            changed=self._changed_ids() if stale or trusted else None
            processed=set()
            for t in self.targets:
                if not _profile_migrate.is_current(t):
                    base=self._clean_row(t) or t
                    new,_changed=_profile_migrate.upgrade_row(base,list(self.values),config)
                    t.clear();t.update(new)
                elif trusted and t.get("id") not in changed:continue
                else:self._route_legacy_writes(t,config)
                _profile_model.project(t,config)
                t["values"]=self._registry_values(t.get("values"))
                processed.add(t.get("id"))
            if stale:
                _log("[!]",f"Targets of {self.profile_id} changed on disk under this Store: only its changed rows are written")
                ok=_write_json(self.targets_path,self._merged_rows(changed))
                if ok:
                    self.targets=self._load_targets()
                    self._finish_upgrade()
                return ok
            ok=_profile_shards.write(self.targets_path,self.targets,processed if trusted else None)
            if ok:
                if trusted:self._refresh_rows(processed)
                else:
                    self._take_snapshots()
                    self._fingerprints={t.get("id"):_row_fingerprint(t) for t in self.targets}
                self._disk_signature=_doc_store.signature(self.targets_path)
                self._remember_projection(mark)
            return ok
    def _refresh_rows(self,processed):
        fingerprints={};snapshots={}
        for t in self.targets:
            key=t.get("id")
            if key in processed or key not in self._fingerprints:
                fingerprints[key]=_row_fingerprint(t);snapshots[key]=(dict(t.get("values") or {}),copy.deepcopy(t.get("services") or []))
            else:
                fingerprints[key]=self._fingerprints[key]
                if key in self._snapshots:snapshots[key]=self._snapshots[key]
        self._fingerprints=fingerprints;self._snapshots=snapshots
    def _projection_mark(self):return (_element_config.signature(),tuple(sorted(self.values)))
    def _projection_key(self):return os.path.normcase(os.path.abspath(self.targets_path))
    def _remember_projection(self,mark):
        self._projected_mark=mark
        if mark is None:_PROJECTED.pop(self._projection_key(),None)
        else:_PROJECTED[self._projection_key()]=(self._disk_signature,mark)
    def _sync_targets_keys(self,save=False):
        keys=self.ordered_keys()
        kset_ci={_kci(k) for k in keys}
        changed=False
        for t in self.targets:
            if _profile_migrate.is_current(t):continue
            v=t.get("values",{})
            if not isinstance(v,dict):v={}
            nv={}
            for k in keys:nv[k]="" if v.get(k) is None else str(v.get(k,""))
            for k0,val0 in v.items():
                if _kci(k0) in kset_ci and k0 not in nv:
                    for kk in keys:
                        if _kci(kk)==_kci(k0):nv[kk]="" if val0 is None else str(val0);break
            if nv!=v:
                t["values"]=nv
                t["updated"]=_now()
                changed=True
        if save and changed:self.save_targets()
    def _rename_target_value_keys(self,old_keys,new_key):
        if not isinstance(old_keys,(list,tuple,set)):old_keys=[old_keys]
        old_ci={_kci(k) for k in old_keys if _norm(k)}
        nk=_norm(new_key)
        if not old_ci or not nk:return False
        changed=False
        value_type=_element_config.element_from(_element_config.load(),nk)["value_type"]
        for t in self.targets:
            if _profile_migrate.is_current(t):
                if self._move_profile_element(t,old_ci,nk,value_type):changed=True
                continue
            vals=t.get("values",{})
            if not isinstance(vals,dict):vals={}
            nv={};moved=""
            for k,v in vals.items():
                if _kci(k) in old_ci:
                    vv=_norm(v)
                    if vv and not moved:moved=vv
                else:nv[k]=v
            target_key=None
            for k in nv.keys():
                if _kci(k)==_kci(nk):
                    target_key=k
                    break
            if moved:
                if target_key:
                    if not _norm(nv.get(target_key,"")):nv[target_key]=moved
                else:nv[nk]=moved
            if nv!=vals:
                t["values"]=nv
                t["updated"]=_now()
                changed=True
        return changed
    def _move_profile_element(self,t,old_ci,nk,value_type="text"):
        profile=_profile_model.ensure_profile(t)
        changed=False
        target_key=next((k for k in profile["element_values"] if _kci(k)==_kci(nk) and _kci(k) not in old_ci),None)
        for k in [k for k in list(profile["element_values"]) if _kci(k) in old_ci]:
            moved=_profile_model._entries(profile["element_values"].pop(k))
            current=_profile_model._entries(profile["element_values"].get(target_key)) if target_key is not None else []
            have={_profile_values.dedupe_key(value_type,e.get("value")) for e in current}
            for e in moved:
                key=_profile_values.dedupe_key(value_type,e.get("value"))
                if key in have:continue
                have.add(key);current.append(e)
            if target_key is None:target_key=nk
            profile["element_values"][target_key]=current
            changed=True
        if target_key and target_key!=nk and _kci(target_key)==_kci(nk):
            profile["element_values"][nk]=profile["element_values"].pop(target_key);changed=True
        for lk in [lk for lk in list(profile["defaults"]) if lk in old_ci]:
            pin=profile["defaults"].pop(lk)
            if _kci(nk) not in profile["defaults"]:profile["defaults"][_kci(nk)]=pin
            changed=True
        if changed:t["revision"]=int(t.get("revision") or 1)+1
        return changed
    def _drop_profile_element(self,lk):
        changed=False
        for t in self.targets:
            if not _profile_migrate.is_current(t):continue
            profile=_profile_model.ensure_profile(t)
            for k in [k for k in profile["element_values"] if _kci(k)==lk]:
                profile["element_values"].pop(k,None);changed=True
            if profile["defaults"].pop(lk,None) is not None:changed=True
        return changed
    @_locked_writer
    def add_key(self,k,val,manual=True):
        nk=_strip_braces(k)
        if not nk:return False,"Key is empty"
        if not _is_valid_key(nk) or nk.startswith("!"):return False,"Invalid key"
        lk=_kci(nk)
        existing=next((x for x in self.values.keys() if _kci(x)==lk),None)
        if existing and existing==nk and _element_config.builtin_id_of(existing) and not _manual_from(self.values.get(existing)):
            self.values[existing]={"priority":_clamp_u16(val),"manual":bool(manual)}
            if not self.save_values():return False,"Save failed"
            return True,"Added"
        if existing:return False,f"Key already exists as '{existing}' (case-insensitive) - reuse that name instead of creating a new one."
        self.values[nk]={"priority":_clamp_u16(val),"manual":bool(manual)}
        if not self.save_values():return False,"Save failed"
        return True,"Added"
    @_locked_writer
    def sync_manual_flags(self,links_map=None,save=True):
        links=links_map if isinstance(links_map,dict) else _command_links_map(_db_path(),include_unlinked=True)
        changed=False
        for k,v in self.values.items():
            if isinstance(v,dict) and v.get("manual") and links.get(_kci(k),0)>0:
                v["manual"]=False
                changed=True
        if changed and save:self.save_values()
        return changed
    @_locked_writer
    def bulk_rename(self,old_keys,new_key):
        nk=_strip_braces(new_key)
        if not nk:return False,"New key is empty"
        if not _is_valid_key(nk):return False,"Invalid key"
        if not isinstance(old_keys,(list,tuple,set)):return False,"No keys to merge"
        cleaned=[]
        seen=set()
        for k in old_keys:
            kk=_norm(k)
            if kk.startswith("{"):kk=kk[1:]
            if kk.endswith("}"):kk=kk[:-1]
            kk=_norm(kk)
            if not kk:continue
            lk=_kci(kk)
            if lk==_kci(nk):continue
            if lk in seen:continue
            seen.add(lk);cleaned.append(kk)
        if not cleaned:return False,"No keys to merge"
        config=_element_config.load()
        builtin_ids={_element_config.builtin_id_of(k,config) for k in cleaned+[nk]}-{""}
        if len(builtin_ids)>1:return False,"Two built-in elements cannot be merged into one."
        try:
            for k in cleaned:_element_config.rename_element(k,nk)
        except ValueError as e:return False,str(e)
        res=_rename_placeholders_db(_db_path(),cleaned,nk)
        old_set={_kci(k) for k in cleaned}
        old_actuals=[k for k in list(self.values.keys()) if _kci(k) in old_set]
        new_actual=None
        for k in self.values.keys():
            if _kci(k)==_kci(nk):new_actual=k;break
        if new_actual:
            new_pr=_clamp_u16(_priority_from(self.values.get(new_actual)))
        elif old_actuals:
            new_pr=min(_clamp_u16(_priority_from(self.values.get(k))) for k in old_actuals)
        else:
            new_pr=0
        for k in old_actuals:self.values.pop(k,None)
        if new_actual and new_actual!=nk:self.values.pop(new_actual,None)
        self.values[nk]={"priority":new_pr,"manual":False}
        if self._rename_target_value_keys(cleaned,nk) and not self.save_targets():return False,"Save failed"
        for k in cleaned:_delete_key_stats(_db_path(),k)
        if new_actual and new_actual!=nk:_rename_key_stats(_db_path(),new_actual,nk)
        if not self.save_values():return False,"Save failed"
        self._prune_targets_to_current_keys(save=True)
        msg=f"Updated commands:{res.get('commands',0)} notes:{res.get('notes',0)}"
        if res.get("commands_notes",0):msg+=f" unlinked:{res.get('commands_notes',0)}"
        return True,msg
    @_locked_writer
    def rename_key(self,old_key,new_key):
        ok_key=_strip_braces(old_key)
        nk=_strip_braces(new_key)
        if not ok_key:return False,"Key is empty"
        if not nk:return False,"New key is empty"
        if not _is_valid_key(nk):return False,"Invalid key"
        old_actual=None
        for k in self.values.keys():
            if _kci(k)==_kci(ok_key):old_actual=k;break
        if not old_actual:return False,"Key not found"
        new_actual=None
        for k in self.values.keys():
            if _kci(k)==_kci(nk):new_actual=k;break
        config=_element_config.load()
        builtin_ids={_element_config.builtin_id_of(k,config) for k in (old_actual,nk)}-{""}
        if len(builtin_ids)>1:return False,"Two built-in elements cannot be merged into one."
        try:_element_config.rename_element(old_actual,nk)
        except ValueError as e:return False,str(e)
        res=_rename_placeholders_db(_db_path(),old_actual,nk)
        _rename_key_stats(_db_path(),old_actual,nk)
        if new_actual and _kci(new_actual)==_kci(old_actual):
            if old_actual!=nk:
                val=self.values.pop(old_actual)
                self.values[nk]=val
        elif new_actual:
            self.values.pop(old_actual,None)
        else:
            val=self.values.pop(old_actual)
            self.values[nk]=val
        # Saved here: the next Store rebuild would otherwise prune the old key from Targets.json and drop every target's value for it.
        if self._rename_target_value_keys([old_actual],nk) and not self.save_targets():return False,"Save failed"
        if not self.save_values():return False,"Save failed"
        self._prune_targets_to_current_keys(save=True)
        msg=f"Updated commands:{res.get('commands',0)} notes:{res.get('notes',0)}"
        if res.get("commands_notes",0):
            msg+=f" unlinked:{res.get('commands_notes',0)}"
        return True,msg
    @_locked_writer
    def remove_key(self,k):
        lk=_kci(k)
        found=None
        for kk in list(self.values.keys()):
            if _kci(kk)==lk:found=kk;break
        if not found:return False,"Key not found"
        if _element_config.builtin_id_of(found):return False,BUILTIN_REMOVE_MESSAGE
        links=_command_links_map(_db_path(),include_unlinked=True).get(lk,0)
        if links>0:return False,f"Key is used in {links} command(s). Remove it from commands first."
        self.values.pop(found,None)
        _delete_key_stats(_db_path(),found)
        if not self.save_values():return False,"Save failed"
        if not element_registered_elsewhere(found,self.profile_id):
            try:_element_config.remove_element(found)
            except ValueError as e:_log("[!]",f"Element settings of {found} were not removed ({e})")
        if self._drop_profile_element(lk) and not self.save_targets():return False,"Save failed"
        self._prune_targets_to_current_keys(save=True)
        return True,"Removed"
    @_locked_writer
    def apply_values_json(self,raw):
        out={}
        def addk(k,val,manual=False):
            nk=_norm(k)
            if not nk:return
            lk=_kci(nk)
            for ex in list(out.keys()):
                if _kci(ex)==lk:return
            out[nk]={"priority":_clamp_u16(val),"manual":bool(manual)}
        if isinstance(raw,dict):
            for k,v in raw.items():
                if isinstance(v,dict):addk(k,v.get("priority",v.get("value",0)),v.get("manual",False))
                elif isinstance(v,int):addk(k,v,False)
                else:addk(k,0,False)
        elif isinstance(raw,list):
            for it in raw:
                if isinstance(it,dict):addk(it.get("key") if "key" in it else it.get("name"),it.get("priority",it.get("value",0)),it.get("manual",False))
                elif isinstance(it,str):addk(it,0,False)
        else:return False,"JSON must be an object or a list"
        if not out:return False,"At least one key is required"
        self.values=out
        if not self.save_values():return False,"Save failed"
        self._prune_targets_to_current_keys(save=True)
        return True,"Applied"
    def _registered_values(self,vals):
        out={}
        if not isinstance(vals,dict):return out
        keys=self.ordered_keys()
        for k0,val0 in vals.items():
            for kk in keys:
                if _kci(kk)==_kci(k0) and kk not in out:
                    out[kk]=_norm(val0)
                    break
        return out
    def _apply_legacy_values(self,t,vals,source,config):
        changed=False
        for k,v in self._registered_values(vals).items():
            if v and v==_norm(_ci_get(t.get("values") or {},k)):continue
            _profile_model.legacy_set_value(t,k,v,source,config);changed=True
        return changed
    def _find(self,tid):
        tid=_norm(tid)
        return next((t for t in self.targets if _norm(t.get("id"))==tid),None) if tid else None
    def _remember(self,t):self._snapshots[t.get("id")]=(dict(t.get("values") or {}),copy.deepcopy(t.get("services") or []))
    def _apply_change(self,t,change):
        if change is None:return None
        try:change(t)
        except ValueError as e:return str(e)
        return _profile_model.check_size(t) or None
    def _commit(self,t,before):
        if self.save_targets():return True
        if before is None:self.targets=[x for x in self.targets if x is not t]
        else:
            t.clear();t.update(before)
        return False
    @_locked_writer
    def upsert_target(self,tid,name,status,vals,engagement_status=None,kind=None,source="api",change=None):
        name=_norm(name)
        if not name:return False,"Target name is required"
        config=_element_config.load()
        now=_now()
        if tid:
            t=self._find(tid)
            if t is not None:
                before=copy.deepcopy(t)
                t["name"]=name
                if engagement_status is not None:t["engagement_status"]=_norm_engagement_status(engagement_status)
                if kind:t["kind"]=_profile_catalog.normalize_kind(kind)
                self._apply_legacy_values(t,vals,source,config)
                problem=self._apply_change(t,change)
                if problem:
                    t.clear();t.update(before)
                    return False,problem
                self._remember(t)
                t["updated"]=now;t["last_used_at"]=now;t["revision"]=int(t.get("revision") or 1)+1
                return (True,"Updated") if self._commit(t,before) else (False,"Save failed")
        if _kci(name) in {_kci(t["name"]) for t in self.targets}:return False,"Target name already exists (case-insensitive)"
        t={"id":_sid(name+now),"name":name,"status":"not_used","engagement_status":_norm_engagement_status(engagement_status),"values":{},"created":now,"updated":now,"schema":_profile_model.SCHEMA_VERSION,"kind":_profile_catalog.normalize_kind(kind),"revision":1,"profile":_profile_model.empty_profile()}
        self._apply_legacy_values(t,vals,source,config)
        problem=self._apply_change(t,change)
        if problem:return False,problem
        self.targets.append(t)
        return (True,"Created") if self._commit(t,None) else (False,"Save failed")
    @_locked_writer
    def set_target_services(self,tid,services):
        t=self._find(tid)
        if t is None:return False,"Not found"
        before=copy.deepcopy(t)
        clean=_service_ports(services)
        if clean:_profile_model.merge_ports(t,clean,"api")
        listed={(item["port"],item["protocol"]) for item in clean}
        gone=[entry.get("id") for entry in _profile_model.ensure_profile(t)["ports"] if isinstance(entry,dict) and entry.get("source")=="api" and not entry.get("host_id") and (entry.get("port"),entry.get("protocol")) not in listed]
        if gone:_profile_model.remove_ports(t,gone)
        self._remember(t)
        t["updated"]=_now();t["revision"]=int(t.get("revision") or 1)+1
        return (True,"Updated") if self._commit(t,before) else (False,"Save failed")
    @_locked_writer
    def set_target_engagement_status(self,tid,status):
        now=_now()
        for t in self.targets:
            if t.get("id")==tid:
                t["engagement_status"]=_norm_engagement_status(status)
                t["updated"]=now;t["revision"]=int(t.get("revision") or 1)+1
                return (True,"Updated") if self.save_targets() else (False,"Save failed")
        return False,"Not found"
    def get_target(self,target_id):
        t=self._find(target_id)
        return copy.deepcopy(t) if t is not None else None
    def _name_taken(self,name,skip_id=""):return _kci(name) in {_kci(t["name"]) for t in self.targets if t.get("id")!=skip_id}
    def _name_error(self,message):return [{"path":"name","record_id":"","index":-1,"message":message}]
    @_locked_writer
    def create_profile_target(self,name,kind,document=None,engagement_status=None,source="manual"):
        name=_norm(name)
        if not name:return False,self._name_error("Give the profile a name"),None
        if self._name_taken(name):return False,self._name_error("A profile with this name already exists"),None
        now=_now()
        t={"id":_sid(name+now),"name":name,"status":"not_used","engagement_status":_norm_engagement_status(engagement_status),"values":{},"created":now,"updated":now,"schema":_profile_model.SCHEMA_VERSION,"kind":_profile_catalog.normalize_kind(kind),"revision":1,"profile":_profile_model.empty_profile()}
        if document:
            errors=_profile_model.apply_document(t,document,source,_element_config.load())
            if errors:return False,errors,None
        size=_profile_model.check_size(t)
        if size:return False,size,None
        self.targets.append(t)
        if not self._commit(t,None):return False,"Save failed",None
        return True,"Created",copy.deepcopy(t)
    def _replace_row(self,t,work,bump=True):
        before=copy.deepcopy(t)
        if bump:work["revision"]=int(t.get("revision") or 1)+1;work["updated"]=_now()
        else:work["revision"]=t.get("revision") or 1;work["updated"]=t.get("updated")
        t.clear();t.update(work)
        self._remember(t)
        return self._commit(t,before)
    @_locked_writer
    def save_profile_document(self,target_id,payload,revision):
        t=self._find(target_id)
        if t is None:return False,"Not found",None
        try:wanted=int(revision)
        except (TypeError,ValueError):wanted=-1
        if wanted!=int(t.get("revision") or 1):return False,"conflict",None
        payload=payload if isinstance(payload,dict) else {}
        work=copy.deepcopy(t)
        if "name" in payload:
            name=_norm(payload.get("name"))
            if not name:return False,self._name_error("Give the profile a name"),None
            if self._name_taken(name,t.get("id")):return False,self._name_error("A profile with this name already exists"),None
            work["name"]=name
        if payload.get("kind"):work["kind"]=_profile_catalog.normalize_kind(payload.get("kind"))
        if payload.get("engagement_status") is not None:work["engagement_status"]=_norm_engagement_status(payload.get("engagement_status"))
        if isinstance(payload.get("document"),dict):
            errors=_profile_model.apply_document(work,payload["document"],"manual",_element_config.load())
            if errors:return False,errors,None
        size=_profile_model.check_size(work)
        if size:return False,size,None
        if not self._replace_row(t,work):return False,"Save failed",None
        return True,"Saved",copy.deepcopy(t)
    @_locked_writer
    def mutate(self,target_id,change,source="manual",bump=True):
        t=self._find(target_id)
        if t is None:return False,"Not found",None
        work=copy.deepcopy(t)
        watched=_event_triggers.watch(t)
        try:result=change(work)
        except ValueError as e:return False,str(e),None
        size=_profile_model.check_size(work)
        if size:return False,size,None
        if not self._replace_row(t,work,bump):return False,"Save failed",None
        _event_triggers.profile_changed(self.profile_id,target_id,watched,work,source)
        return True,"Updated",result
    @_locked_writer
    def delete_target(self,tid):
        found=None
        for t in self.targets:
            if t.get("id")==tid:found=dict(t);break
        if not found:return False,"Not found"
        try:linked_notes=_target_note_ids(self.profile_id,tid)
        except Exception:linked_notes=[]
        try:
            from Cores.Services.osint import target_rows as _osint_rows
            osint_rows=_osint_rows.take(self.profile_id,tid)
        except Exception as e:
            osint_rows={}
            _log("[!]",f"OSINT rows of the deleted target were not moved ({e})")
        def keep_osint_rows():
            if not osint_rows:return
            try:_osint_rows.put_back(self.profile_id,tid,osint_rows)
            except Exception as e:_log("[!]",f"OSINT rows could not be put back ({e})")
        ok,recycle_id=_recycle_bin.put_entry(_recycle_bin.TYPE_TARGET,_norm(found.get("name","")),{"target":found,"profile_id":self.profile_id,"notes":linked_notes,"osint":osint_rows},source="Targets",entity_key=_norm(found.get("id","")))
        if not ok:
            keep_osint_rows()
            return False,f"Recycle Bin failed: {recycle_id}"
        before=len(self.targets)
        self.targets=[t for t in self.targets if t["id"]!=tid]
        if len(self.targets)==before:
            _recycle_bin.delete_entry(recycle_id)
            keep_osint_rows()
            return False,"Not found"
        if self.save_targets():
            try:_remove_target_links(self.profile_id,tid)
            except Exception as e:_log("[!]",f"Note links of the deleted target were not removed ({e})")
            return True,"Moved to Recycle Bin"
        _recycle_bin.delete_entry(recycle_id)
        self.targets.append(found)
        keep_osint_rows()
        return False,"Save failed"
    @_locked_writer
    def set_live_target(self,tid):
        tid=_norm(tid)
        if not tid:return False,"Missing id"
        found=None
        for t in self.targets:
            if t.get("id")==tid:found=t;break
        if not found:return False,"Not found"
        if found.get("archived_at"):return False,"This target is archived. Unarchive it before you use it."
        changed=False
        now=_now()
        for t in self.targets:
            cur=_kci(t.get("status","not_used"))
            want="live" if t.get("id")==tid else "not_used"
            if cur!=want:
                t["status"]=want
                t["updated"]=now
                changed=True
            if want=="live":t["last_used_at"]=now
        if not changed:return True,"No change"
        return (True,"Using") if self.save_targets() else (False,"Save failed")
    @_locked_writer
    def clear_live_target(self):
        changed=False
        now=_now()
        for t in self.targets:
            if _kci(t.get("status","not_used"))!="not_used":
                t["status"]="not_used"
                t["updated"]=now
                changed=True
        if not changed:return True,"No change"
        return (True,"Cleared") if self.save_targets() else (False,"Save failed")
    def _prune_targets_to_current_keys(self,save=False):
        keys_ci={_kci(k) for k in self.ordered_keys()}
        changed=False
        for t in self.targets:
            if _profile_migrate.is_current(t):continue
            v=t.get("values",{})
            if not isinstance(v,dict):v={}
            nv={}
            for k,val in v.items():
                kk=_norm(k)
                vv=_norm(val)
                if not kk or not vv:continue
                if _kci(kk) in keys_ci:nv[kk]=vv
            if nv!=v:
                t["values"]=nv
                t["updated"]=_now()
                changed=True
        if save and changed:self.save_targets()
    @_locked_writer
    def set_target_status(self,tid,status):
        st="live" if _kci(status)=="live" else "not_used"
        now=_now()
        for t in self.targets:
            if t.get("id")==tid:
                if st=="live" and t.get("archived_at"):return False,"This target is archived. Unarchive it before you use it."
                t["status"]=st
                t["updated"]=now
                return (True,"Updated") if self.save_targets() else (False,"Save failed")
        return False,"Not found"
