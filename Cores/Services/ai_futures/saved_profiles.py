import hashlib,json,os,re,secrets,threading
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores import secret_store as _secret_store
from Cores.Services.ai_futures import history as _history
from Cores.Services.ai_futures import review as _review
from Cores.Services.ai_futures import service as _service
TABLE="AiExportProfiles"
COLUMNS=("uid","name","dataset_key","config","key_store","key_created_at","created_at","updated_at")
UID_PATTERN=re.compile(r"^[0-9a-f]{16}$")
DATASET_PREFIX="profile-"
DATASET_PATTERN=re.compile(r"^profile-([0-9a-f]{16})$")
NAME_LIMIT=80
PROFILE_LIMIT=200
STORE_ENCRYPTED="encrypted"
STORE_KEYRING="keyring"
STORE_SESSION="session"
KEY_STORES=(STORE_ENCRYPTED,STORE_KEYRING,STORE_SESSION)
SECRET_PREFIX="ai_futures_profile:"
KEYRING_SERVICE="LOYA NG - AI Futures"
KEYRING_TIMEOUT_SECONDS=10
class KeyUnavailable(ValueError):pass
def now():return datetime.now(timezone.utc).isoformat()
def clean_uid(value):
    text=str(value or "").strip()
    if not UID_PATTERN.match(text):raise ValueError("That is not an AI Futures export profile id.")
    return text
def clean_name(value):
    text=" ".join(str(value or "").split())
    if not text:raise ValueError("Give the export profile a name.")
    if len(text)>NAME_LIMIT:raise ValueError(f"An export profile name has at most {NAME_LIMIT} characters.")
    return text
def dataset_key_for(uid):return DATASET_PREFIX+uid
def keyring_module():
    try:
        from Cores.Services import ext_agents_service as _ext_agents
        return _ext_agents._keyring()
    except Exception:return None
def keyring_user(uid):
    tag=hashlib.sha256(os.path.realpath(_common_db.data_dir()).encode("utf-8")).hexdigest()[:10]
    return uid+"@"+tag
def keyring_call(function,*arguments):
    outcome={}
    def run():
        try:outcome["value"]=function(*arguments)
        except Exception as error:outcome["error"]=error
    worker=threading.Thread(target=run,daemon=True,name="loya-ai-futures-keyring")
    worker.start()
    worker.join(KEYRING_TIMEOUT_SECONDS)
    if "error" in outcome:raise outcome["error"]
    if "value" not in outcome:raise TimeoutError("The OS keyring did not answer in time.")
    return outcome["value"]
def best_store():
    if _secret_store.available():return STORE_ENCRYPTED
    if keyring_module() is not None:return STORE_KEYRING
    return STORE_SESSION
def store_key(uid,key):
    text=bytes(key).hex()
    try:
        if _secret_store.available() and _secret_store.put(SECRET_PREFIX+uid,text):return STORE_ENCRYPTED
    except Exception:pass
    module=keyring_module()
    if module is not None:
        try:
            keyring_call(module.set_password,KEYRING_SERVICE,keyring_user(uid),text)
            if keyring_call(module.get_password,KEYRING_SERVICE,keyring_user(uid))==text:return STORE_KEYRING
        except Exception:pass
    return STORE_SESSION
def load_key(uid,store):
    if store==STORE_ENCRYPTED:
        if not _secret_store.available():
            if _common_db.encryption_configured():raise KeyUnavailable("Unlock LOYA NG to use the saved pseudonym key of this export profile.")
            return None
        text=_secret_store.get(SECRET_PREFIX+uid)
    elif store==STORE_KEYRING:
        module=keyring_module()
        if module is None:return None
        try:text=keyring_call(module.get_password,KEYRING_SERVICE,keyring_user(uid))
        except Exception:return None
    else:return None
    try:key=bytearray.fromhex(text or "")
    except ValueError:return None
    return key if len(key)>=_service.PSEUDONYM_KEY_BYTES else None
def delete_key(uid):
    try:
        if _secret_store.available():_secret_store.delete(SECRET_PREFIX+uid)
    except Exception:pass
    module=keyring_module()
    if module is not None:
        try:keyring_call(module.delete_password,KEYRING_SERVICE,keyring_user(uid))
        except Exception:pass
def _rows(where="",parameters=()):
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        rows=connection.execute("SELECT "+",".join(COLUMNS)+" FROM "+TABLE+(" WHERE "+where if where else "")+" ORDER BY lower(name),id",parameters).fetchall()
    return [dict(zip(COLUMNS,row)) for row in rows]
def _execute(sql,parameters=()):
    with _common_db.connection() as connection:
        _common_db.ensure_schema(connection)
        return max(connection.execute(sql,parameters).rowcount,0)
def _row(uid):
    rows=_rows("uid=?",(clean_uid(uid),))
    return rows[0] if rows else None
def _required(uid):
    row=_row(uid)
    if row is None:raise ValueError("That export profile no longer exists.")
    return row
def _config(row):
    try:value=json.loads(row["config"] or "{}")
    except ValueError:value={}
    return value if isinstance(value,dict) else {}
def renew_key(row):
    key=bytearray(secrets.token_bytes(_service.PSEUDONYM_KEY_BYTES))
    store=store_key(row["uid"],key)
    _execute("UPDATE "+TABLE+" SET key_store=?,key_created_at=? WHERE uid=?",(store,now(),row["uid"]))
    return key
def saved_pseudonym_key(dataset_key):
    match=DATASET_PATTERN.match(str(dataset_key or ""))
    if not match:return None
    row=_row(match.group(1))
    if row is None or row["key_store"] not in (STORE_ENCRYPTED,STORE_KEYRING):return None
    key=load_key(row["uid"],row["key_store"])
    return key if key is not None else renew_key(row)
def profile_for_dataset(dataset_key):
    match=DATASET_PATTERN.match(str(dataset_key or ""))
    if not match:return ""
    return match.group(1) if _row(match.group(1)) is not None else ""
def summary(row):
    config=_config(row)
    output=config.get("output") if isinstance(config.get("output"),dict) else {}
    last=_history.latest_done(row["dataset_key"])
    try:upcoming=_history.next_version(row["dataset_key"],config.get("dataset_version"))
    except ValueError:upcoming=None
    return {"id":row["uid"],"name":row["name"],"dataset_key":row["dataset_key"],"dataset_name":config.get("dataset_name"),"dataset_version":config.get("dataset_version"),"profiles":list(config.get("profiles") or []),"sources":list(config.get("sources") or []),"output_mode":output.get("mode") or "folder","output_folder":output.get("folder") or None,"key_store":row["key_store"],"pseudonyms_stable":row["key_store"] in (STORE_ENCRYPTED,STORE_KEYRING),"key_created_at":row["key_created_at"],"created_at":row["created_at"],"updated_at":row["updated_at"],"last_export":_history.brief(last),"next_version":upcoming,"next_base_version":last["dataset_version"] if last else None}
def list_profiles():
    _history.flush_unsaved()
    return [summary(row) for row in _rows()]
def get_profile(uid):
    _history.flush_unsaved()
    row=_required(uid)
    out=summary(row)
    config=_config(row)
    out["settings"]=config
    try:
        _service.normalize_config(config,require_output=False)
        out["valid"]=True;out["errors"]=[]
    except ValueError as error:
        out["valid"]=False;out["errors"]=[str(error)]
    return out
def profile_config(uid):
    row=_required(uid)
    return _config(row),row["uid"]
def profile_folder(uid):
    try:row=_row(uid)
    except ValueError:return ""
    if row is None:return ""
    output=_config(row).get("output")
    return str(output.get("folder") or "") if isinstance(output,dict) else ""
def save_profile(name,config,uid=None):
    name=clean_name(name)
    existing=_required(uid) if uid not in (None,"") else None
    uid=existing["uid"] if existing else secrets.token_hex(8)
    config=dict(config) if isinstance(config,dict) else {}
    config["dataset_key"]=dataset_key_for(uid)
    config["base_version"]=None
    settings=_service.normalize_config(config,require_output=False)
    if settings["output"]["folder"]:settings["output"]=_service.normalize_output(settings["output"],True)
    stored=json.dumps(_history.config_from_settings(settings),sort_keys=True,separators=(",",":"))
    if any(row["uid"]!=uid and row["name"].lower()==name.lower() for row in _rows()):raise ValueError("Another export profile already has that name.")
    stamp=now()
    if existing is None:
        if len(_rows())>=PROFILE_LIMIT:raise ValueError(f"You can keep at most {PROFILE_LIMIT} export profiles.")
        key=bytearray(secrets.token_bytes(_service.PSEUDONYM_KEY_BYTES))
        try:store=store_key(uid,key)
        finally:key[:]=bytes(len(key))
        _execute("INSERT INTO "+TABLE+"(uid,name,dataset_key,config,key_store,key_created_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",(uid,name,dataset_key_for(uid),stored,store,stamp,stamp,stamp))
    else:
        store=existing["key_store"];created=existing["key_created_at"]
        if store not in (STORE_ENCRYPTED,STORE_KEYRING) and best_store()!=STORE_SESSION:
            key=_service.session_pseudonym_key(dataset_key_for(uid))
            try:store=store_key(uid,key)
            finally:key[:]=bytes(len(key))
            created=stamp
        _execute("UPDATE "+TABLE+" SET name=?,config=?,key_store=?,key_created_at=?,updated_at=? WHERE uid=?",(name,stored,store,created,stamp,uid))
    return get_profile(uid)
def delete_profile(uid,forget_data=False):
    row=_required(uid)
    delete_key(row["uid"])
    _service.forget_session_keys(row["dataset_key"])
    deleted=_execute("DELETE FROM "+TABLE+" WHERE uid=?",(row["uid"],))
    out={"deleted":deleted>0,"id":row["uid"],"history_forgotten":0,"split_assignments":0,"reviews_forgotten":0}
    if forget_data:
        forgotten=_history.forget_dataset(row["dataset_key"])
        out["history_forgotten"]=forgotten["forgotten"];out["split_assignments"]=forgotten["split_assignments"]
        out["reviews_forgotten"]=_review.ApprovalStore().forget(row["dataset_key"])
    return out
if saved_pseudonym_key not in _service.PSEUDONYM_KEY_PROVIDERS:_service.PSEUDONYM_KEY_PROVIDERS.append(saved_pseudonym_key)
