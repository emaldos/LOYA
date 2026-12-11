import base64,ipaddress,json,logging,os,queue,re,threading,time,urllib.parse,uuid
from datetime import datetime,timezone
from Cores import common_db
from Cores import settings_lock as _settings_file
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
SETTINGS_KEY="notify_channels"
TYPES=("ntfy","gotify","matrix")
TYPE_LABELS={"ntfy":"ntfy","gotify":"Gotify","matrix":"Matrix"}
EVENTS=("schedule_finished","schedule_failed","changes_found","app_alerts")
EVENT_LABELS={"schedule_finished":"A scheduled run finished","schedule_failed":"A scheduled run failed or did not run","changes_found":"A scheduled run found changes (Diff node or rescan)","app_alerts":"App alerts"}
DETAILS=("minimal","names")
CHANNELS_MAX=10
NAME_MAX=60
SERVER_MAX=300
TOKEN_MAX=4096
TITLE_MAX=120
TEXT_MAX=600
PROFILES_SHOWN=10
TIMEOUT_SECONDS=10
RESPONSE_KB=16
RETRY_DELAY_SECONDS=3
QUEUE_MAX=100
RESULT_MAX=200
KEYRING_SERVICE="LOYA NG - Notify channels"
THREAD_NAME="loya-notify-channels"
PRIVACY_TEXT="Messages leave this computer and go to the server you set. Only summaries are sent."
ID_PATTERN=re.compile(r"^nc_[0-9a-f]{12}$")
TOPIC_PATTERN=re.compile(r"^[A-Za-z0-9_-]{1,64}$")
HOST_PATTERN=re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
ROOM_PATTERN=re.compile(r"^![^\s?#]{1,250}$")
TOKEN_PATTERN=re.compile(r"^[\x21-\x7e]{1,%d}$"%TOKEN_MAX)
CONTROL_PATTERN=re.compile("[\\x00-\\x1f\\x7f-\\x9f\\u200b-\\u200f\\u202a-\\u202e\\u2066-\\u2069]+")
REFUSED_HOSTS=frozenset(("metadata","metadata.google.internal","metadata.goog","instance-data","instance-data.ec2.internal"))
NTFY_PRIORITY={"info":"3","success":"3","error":"4"}
GOTIFY_PRIORITY={"info":4,"success":4,"error":7}
_session_tokens={}
_token_lock=threading.Lock()
_jobs=queue.Queue(QUEUE_MAX)
_worker_lock=threading.Lock()
_worker={"thread":None}
class ChannelError(ValueError):pass
def _norm(value):return (str(value) if value is not None else "").strip()
def _now():return datetime.now(timezone.utc).isoformat(timespec="seconds")
def _log(tag,message):
    try:logging.getLogger("Note").info(f"{tag} Channels: {message}")
    except Exception:pass
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def _require_unlocked():
    if common_db.is_locked():raise ChannelError("LOYA NG is locked. Unlock it to continue.")
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _flow_nodes():
    from Cores.Services import flow_nodes as _nodes
    return _nodes
def _ext():
    from Cores.Services import ext_agents_service as _agents
    return _agents
def clean_text(text,limit):
    text=CONTROL_PATTERN.sub(" ",_norm(text))
    try:
        from Cores.Services import terminal_service as _terminal
        text=_terminal.scrub_known_secrets(_terminal.redact_secrets(text)[0])
    except Exception:pass
    return re.sub(r" {2,}"," ",text).strip()[:limit]
def check_server(raw):
    url=_norm(raw)
    if not url:raise ChannelError("Type the server address, for example https://ntfy.example.org")
    if len(url)>SERVER_MAX:raise ChannelError("The server address is too long.")
    if CONTROL_PATTERN.search(url) or any(ch in url for ch in " \\"):raise ChannelError("The server address contains a space, a backslash or a control character.")
    try:
        parts=urllib.parse.urlsplit(url)
        port=parts.port
    except ValueError:raise ChannelError("The server address is not valid.") from None
    scheme=parts.scheme.lower()
    if scheme not in ("http","https"):raise ChannelError("Only http:// and https:// server addresses are allowed.")
    if "@" in parts.netloc or parts.username is not None or parts.password is not None:raise ChannelError("Do not put a user name, password or token in the server address. Use the token field.")
    if parts.query or parts.fragment or "?" in url or "#" in url:raise ChannelError("The server address cannot have a query or a fragment.")
    host=(parts.hostname or "").lower().rstrip(".")
    if not host:raise ChannelError("The server address has no host.")
    if host in REFUSED_HOSTS:raise ChannelError("That host is a cloud metadata address and is refused.")
    try:address=ipaddress.ip_address(host.split("%")[0])
    except ValueError:address=None
    if address is None and not HOST_PATTERN.match(host):raise ChannelError("The server host name has characters that are not allowed.")
    if address is not None:
        if getattr(address,"ipv4_mapped",None):address=address.ipv4_mapped
        if str(address) in _flow_nodes().METADATA_ADDRESSES:raise ChannelError("That address is a cloud metadata address and is refused.")
        if address.is_link_local or address.is_unspecified or address.is_multicast or (address.is_reserved and not address.is_loopback):raise ChannelError("Link-local, unspecified, multicast and reserved addresses are refused.")
    shown_host="["+host+"]" if ":" in host else host
    path=parts.path.rstrip("/")
    return {"url":scheme+"://"+shown_host+(":"+str(port) if port else "")+path,"scheme":scheme,"host":shown_host+(":"+str(port) if port else ""),"loopback":bool(host=="localhost" or (address is not None and address.is_loopback))}
def check_topic(kind,raw):
    topic=_norm(raw)
    if kind=="ntfy":
        if not TOPIC_PATTERN.match(topic):raise ChannelError("The ntfy topic is 1 to 64 letters, digits, - or _.")
        return topic
    if kind=="matrix":
        if not ROOM_PATTERN.match(topic) or CONTROL_PATTERN.search(topic):raise ChannelError("The Matrix room is its internal room ID, which starts with ! (for example !abc123:example.org).")
        return topic
    return ""
def check_token(kind,raw,required):
    token=_norm(raw)
    if not token:
        if required and kind in ("gotify","matrix"):raise ChannelError(TYPE_LABELS[kind]+" needs a token.")
        return ""
    if not TOKEN_PATTERN.match(token):raise ChannelError("The token has a space, a line break or a character that cannot be sent, or it is too long.")
    return token
def _clean_last(stored):
    stored=stored if isinstance(stored,dict) else {}
    try:status=int(stored.get("status") or 0)
    except (TypeError,ValueError):status=0
    return {"at":_norm(stored.get("at"))[:40],"ok":stored.get("ok") is True,"status":status,"message":_norm(stored.get("message"))[:RESULT_MAX],"test":stored.get("test") is True} if _norm(stored.get("at")) else {}
def _clean_channel(stored):
    if not isinstance(stored,dict):return None
    channel_id=_norm(stored.get("id"))
    kind=_norm(stored.get("type"))
    if not ID_PATTERN.match(channel_id) or kind not in TYPES:return None
    events=[name for name in EVENTS if name in (stored.get("events") if isinstance(stored.get("events"),list) else [])]
    store=_norm(stored.get("token_store"))
    return {"id":channel_id,"name":_norm(stored.get("name"))[:NAME_MAX] or TYPE_LABELS[kind],"type":kind,"server":_norm(stored.get("server"))[:SERVER_MAX],"topic":_norm(stored.get("topic"))[:260],"enabled":stored.get("enabled") is True,"events":events,"detail":"names" if stored.get("detail")=="names" else "minimal","verify_tls":stored.get("verify_tls") is not False,"token_store":store if store in ("keyring","encrypted","session") else "","last":_clean_last(stored.get("last"))}
def _clean_all(stored):
    rows=stored.get("channels") if isinstance(stored,dict) else None
    out=[];seen=set()
    for row in rows if isinstance(rows,list) else []:
        clean=_clean_channel(row)
        if clean and clean["id"] not in seen:
            out.append(clean);seen.add(clean["id"])
    return out[:CHANNELS_MAX]
def _stored():
    data=_settings_file.read_settings(_settings_path())
    return _clean_all(data.get(SETTINGS_KEY) if isinstance(data,dict) else {})
def _mutate(change):
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        channels=_clean_all(data.get(SETTINGS_KEY))
        result=change(channels)
        data[SETTINGS_KEY]={"channels":channels}
        _settings_file.save_settings(_settings_path(),data)
    return result
def _warnings(channel):
    out=[]
    try:server=check_server(channel["server"])
    except ChannelError as error:return [str(error)]
    if server["scheme"]=="http" and not server["loopback"]:out.append("This address is not HTTPS: the token and the messages travel unencrypted.")
    if not channel["verify_tls"]:out.append("TLS certificate checks are off for this channel. Use that only for a lab server you own.")
    if channel["token_store"]=="session":out.append("The token is kept only until LOYA NG closes: no OS keyring or encrypted store is available.")
    if channel["token_store"]=="session" and not _session_tokens.get(channel["id"]):out.append("The token is gone. Replace it to send again.")
    return out
def _public(channel):
    try:host=check_server(channel["server"])["host"]
    except ChannelError:host=""
    return {"id":channel["id"],"name":channel["name"],"type":channel["type"],"type_label":TYPE_LABELS[channel["type"]],"server":channel["server"],"host":host,"topic":channel["topic"],"enabled":channel["enabled"],"events":list(channel["events"]),"detail":channel["detail"],"verify_tls":channel["verify_tls"],"token_stored":bool(channel["token_store"]),"token_store":channel["token_store"],"last":dict(channel["last"]),"warnings":_warnings(channel)}
def describe():
    return {"types":[{"id":kind,"label":TYPE_LABELS[kind]} for kind in TYPES],"events":[{"id":name,"label":EVENT_LABELS[name]} for name in EVENTS],"details":[{"id":"minimal","label":"Minimal: state and counts only"},{"id":"names","label":"Names: adds the schedule and profile names"}],"privacy":PRIVACY_TEXT,"max":CHANNELS_MAX}
def list_channels():return {"channels":[_public(channel) for channel in _stored()],**describe()}
def get(channel_id):
    found=next((channel for channel in _stored() if channel["id"]==_norm(channel_id)),None)
    if found is None:raise ChannelError("No such channel.")
    return _public(found)
def _keyring_user(channel_id):return _ext()._kr_user("notify:"+channel_id)
def _store_token(channel_id,token):
    try:keyring=_ext()._keyring()
    except Exception:keyring=None
    if keyring is not None:
        try:
            keyring.set_password(KEYRING_SERVICE,_keyring_user(channel_id),token)
            if keyring.get_password(KEYRING_SERVICE,_keyring_user(channel_id))==token:return "keyring"
        except Exception:pass
    try:secrets=_ext()._secrets()
    except Exception:secrets=None
    try:
        if secrets is not None and secrets.put(SETTINGS_KEY+":"+channel_id,token,"set"):return "encrypted"
    except Exception:pass
    with _token_lock:_session_tokens[channel_id]=token
    return "session"
def _forget_token(channel_id):
    try:
        keyring=_ext()._keyring()
        if keyring is not None:keyring.delete_password(KEYRING_SERVICE,_keyring_user(channel_id))
    except Exception:pass
    try:
        secrets=_ext()._secrets()
        if secrets is not None:secrets.delete(SETTINGS_KEY+":"+channel_id)
    except Exception:pass
    with _token_lock:_session_tokens.pop(channel_id,None)
def _read_token(channel):
    store=channel["token_store"]
    try:
        if store=="keyring":
            keyring=_ext()._keyring()
            return _norm(keyring.get_password(KEYRING_SERVICE,_keyring_user(channel["id"]))) if keyring is not None else ""
        if store=="encrypted":
            secrets=_ext()._secrets()
            return _norm(secrets.get(SETTINGS_KEY+":"+channel["id"])) if secrets is not None else ""
    except Exception:return ""
    if store=="session":
        with _token_lock:return _session_tokens.get(channel["id"],"")
    return ""
def save(payload):
    _require_unlocked()
    if not isinstance(payload,dict):raise ChannelError("The channel is not valid.")
    channel_id=_norm(payload.get("id"))
    kind=_norm(payload.get("type"))
    if kind not in TYPES:raise ChannelError("Pick a channel type: ntfy, Gotify or Matrix.")
    name=clean_text(payload.get("name"),NAME_MAX) or TYPE_LABELS[kind]
    server=check_server(payload.get("server"))
    topic=check_topic(kind,payload.get("topic"))
    events=[event for event in EVENTS if event in (payload.get("events") if isinstance(payload.get("events"),list) else [])]
    detail="names" if payload.get("detail")=="names" else "minimal"
    verify_tls=payload.get("verify_tls") is not False
    enabled=payload.get("enabled") is True
    clear_token=payload.get("clear_token") is True
    existing=next((channel for channel in _stored() if channel["id"]==channel_id),None) if channel_id else None
    if channel_id and existing is None:raise ChannelError("No such channel.")
    keeps_token=bool(existing and existing["token_store"] and existing["type"]==kind and existing["server"]==server["url"] and not clear_token)
    if existing and existing["token_store"] and not _norm(payload.get("token")) and not keeps_token and not clear_token:raise ChannelError("The server or type changed: type the token again."+(" To send without a token, replace it with an empty one." if kind=="ntfy" else ""))
    token=check_token(kind,payload.get("token"),not keeps_token)
    new_id=channel_id or "nc_"+uuid.uuid4().hex[:12]
    store=existing["token_store"] if keeps_token else ""
    if token:store=_store_token(new_id,token)
    elif existing and existing["token_store"] and not keeps_token:_forget_token(new_id)
    def change(channels):
        if existing is None and len(channels)>=CHANNELS_MAX:raise ChannelError(f"At most {CHANNELS_MAX} channels.")
        row={"id":new_id,"name":name,"type":kind,"server":server["url"],"topic":topic,"enabled":enabled,"events":events,"detail":detail,"verify_tls":verify_tls,"token_store":store,"last":{}}
        for index,channel in enumerate(channels):
            if channel["id"]==new_id:
                row["last"]=channel["last"] if channel["server"]==row["server"] else {}
                channels[index]=row
                return row
        channels.append(row)
        return row
    try:row=_mutate(change)
    except Exception:
        if existing is None and token:_forget_token(new_id)
        raise
    changed=[] if existing is None else [key for key in ("name","type","server","topic","events","detail","verify_tls") if existing[key]!=row[key]]+(["token"] if token or (existing["token_store"] and not store) else [])
    if existing is None:_audit("notify_channel_added",f"{TYPE_LABELS[kind]} channel added, host {server['host']}, {'enabled' if enabled else 'disabled'}, token {store or 'none'}")
    elif changed:_audit("notify_channel_changed",f"{TYPE_LABELS[kind]} channel changed ({', '.join(changed)}), host {server['host']}")
    if existing is not None and existing["enabled"]!=enabled:_audit("notify_channel_enabled",f"{TYPE_LABELS[kind]} channel {'enabled' if enabled else 'disabled'}, host {server['host']}")
    if not verify_tls and (existing is None or existing["verify_tls"]):_audit("notify_channel_tls_off",f"TLS certificate checks turned off, host {server['host']}")
    return _public(row)
def enable(channel_id,on):
    _require_unlocked()
    def change(channels):
        for channel in channels:
            if channel["id"]==_norm(channel_id):
                channel["enabled"]=bool(on)
                return dict(channel)
        raise ChannelError("No such channel.")
    row=_mutate(change)
    _audit("notify_channel_enabled",f"{TYPE_LABELS[row['type']]} channel {'enabled' if row['enabled'] else 'disabled'}, host {_public(row)['host']}")
    return _public(row)
def delete(channel_id):
    _require_unlocked()
    def change(channels):
        for index,channel in enumerate(channels):
            if channel["id"]==_norm(channel_id):return channels.pop(index)
        raise ChannelError("No such channel.")
    row=_mutate(change)
    _forget_token(row["id"])
    _audit("notify_channel_removed",f"{TYPE_LABELS[row['type']]} channel removed, host {_public(row)['host']}")
    return {"deleted":row["id"]}
def _header_text(text):
    try:
        text.encode("ascii")
        return text
    except UnicodeEncodeError:return "=?UTF-8?B?"+base64.b64encode(text.encode("utf-8")).decode("ascii")+"?="
def build_request(channel,token,title,text,level="info",transaction=""):
    server=check_server(channel["server"])
    kind=channel["type"]
    title=clean_text(title,TITLE_MAX) or "LOYA NG"
    text=clean_text(text,TEXT_MAX) or title
    level=level if level in NTFY_PRIORITY else "info"
    if kind=="ntfy":
        headers=[("Title",_header_text(title)),("Priority",NTFY_PRIORITY[level]),("Content-Type","text/plain; charset=utf-8")]
        if token:headers.append(("Authorization","Bearer "+token))
        return {"method":"POST","url":server["url"]+"/"+check_topic(kind,channel["topic"]),"headers":headers,"body":text,"host":server["host"]}
    if kind=="gotify":
        if not token:raise ChannelError("The Gotify token is missing. Replace it.")
        return {"method":"POST","url":server["url"]+"/message","headers":[("X-Gotify-Key",token),("Content-Type","application/json")],"body":json.dumps({"title":title,"message":text,"priority":GOTIFY_PRIORITY[level]}),"host":server["host"]}
    if kind=="matrix":
        if not token:raise ChannelError("The Matrix access token is missing. Replace it.")
        room=urllib.parse.quote(check_topic(kind,channel["topic"]),safe="")
        transaction=re.sub(r"[^A-Za-z0-9]","",_norm(transaction))[:40] or uuid.uuid4().hex
        return {"method":"PUT","url":server["url"]+"/_matrix/client/v3/rooms/"+room+"/send/m.room.message/loya"+transaction,"headers":[("Authorization","Bearer "+token),("Content-Type","application/json")],"body":json.dumps({"msgtype":"m.text","body":title+"\n"+text}),"host":server["host"]}
    raise ChannelError("Unknown channel type.")
def _safe_error(error,token):
    text=_norm(error)
    if token:text=text.replace(token,"[token]")
    return clean_text(text,RESULT_MAX) or "The message could not be sent."
def deliver(channel,title,text,level="info",transaction=""):
    token=""
    try:
        token=_read_token(channel)
        if channel["token_store"] and not token:raise ChannelError("The stored token could not be read. Replace it.")
        request=build_request(channel,token,title,text,level,transaction)
        answer=_flow_nodes().http_request(request["method"],request["url"],request["headers"],request["body"],TIMEOUT_SECONDS,channel["verify_tls"],False,RESPONSE_KB,None,True)
        status=int(answer.get("status") or 0)
        if 200<=status<300:return {"ok":True,"status":status,"message":"Sent (HTTP %d)."%status}
        if 300<=status<400:return {"ok":False,"status":status,"message":"The server answered with a redirect (HTTP %d). Redirects are not followed: set the final address."%status}
        return {"ok":False,"status":status,"message":"The server refused the message (HTTP %d)."%status+(" Check the token." if status in (401,403) else "")}
    except Exception as error:
        return {"ok":False,"status":0,"message":_safe_error(error,token)}
def _record(channel_id,result,test=False):
    last={"at":_now(),"ok":bool(result["ok"]),"status":int(result["status"]),"message":result["message"][:RESULT_MAX],"test":bool(test)}
    def change(channels):
        for channel in channels:
            if channel["id"]==channel_id:channel["last"]=last
    try:_mutate(change)
    except Exception as error:_log("[-]",f"last result not saved ({type(error).__name__})")
    return last
def send_test(channel_id):
    _require_unlocked()
    channel=next((row for row in _stored() if row["id"]==_norm(channel_id)),None)
    if channel is None:raise ChannelError("Save the channel first.")
    host=_public(channel)["host"]
    result=deliver(channel,"LOYA NG test message","This is a test message from LOYA NG. The channel works.","info")
    _record(channel["id"],result,True)
    _audit("notify_channel_test",f"{TYPE_LABELS[channel['type']]} test message to host {host}: {'sent' if result['ok'] else 'failed'}",result["ok"])
    _log("[+]" if result["ok"] else "[-]",f"test message to {host}: {result['message']}")
    return dict(_public(get_raw(channel["id"])),result=result)
def get_raw(channel_id):
    found=next((channel for channel in _stored() if channel["id"]==channel_id),None)
    if found is None:raise ChannelError("No such channel.")
    return found
def _notice(message):
    try:
        from Cores.Services import run_scheduler as _scheduler
        _scheduler.notify(message,"error",{"kind":"page","page":"settings"})
    except Exception:pass
def _send_job(job):
    channel=next((row for row in _stored() if row["id"]==job["channel_id"]),None)
    if channel is None or not channel["enabled"] or not (set(job["events"])&set(channel["events"])):return None
    title,text=job["render"](channel["detail"])
    transaction=uuid.uuid4().hex
    result=deliver(channel,title,text,job["level"],transaction)
    if not result["ok"]:
        if _retry_wait():return None
        result=deliver(channel,title,text,job["level"],transaction)
    _record(channel["id"],result)
    host=_public(channel)["host"]
    if result["ok"]:_log("[+]",f"message sent to {host}")
    else:
        _log("[-]",f"message to {host} failed after one retry: {result['message']}")
        _notice(f"Channel '{channel['name']}' ({host}) did not get the message: {result['message']}")
    return result
def _retry_wait():
    try:
        from Cores.Services import run_scheduler as _scheduler
        return _scheduler._stop_event().wait(RETRY_DELAY_SECONDS)
    except Exception:
        time.sleep(RETRY_DELAY_SECONDS)
        return False
def _work():
    while True:
        job=_jobs.get()
        try:_send_job(job)
        except Exception as error:_log("[-]",f"send failed ({type(error).__name__})")
        finally:_jobs.task_done()
def _ensure_worker():
    with _worker_lock:
        thread=_worker["thread"]
        if thread is not None and thread.is_alive():return
        thread=threading.Thread(target=_work,name=THREAD_NAME,daemon=True)
        _worker["thread"]=thread
        thread.start()
def wait_idle(timeout=30):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if _jobs.unfinished_tasks==0:return True
        time.sleep(0.02)
    return False
def publish(events,render,level="info"):
    events=[event for event in events if event in EVENTS]
    if not events:return 0
    try:channels=[channel for channel in _stored() if channel["enabled"] and set(events)&set(channel["events"])]
    except Exception:return 0
    queued=0
    for channel in channels:
        try:
            _jobs.put_nowait({"channel_id":channel["id"],"events":events,"render":render,"level":level})
            queued+=1
        except queue.Full:
            _log("[-]","the send queue is full, a message was dropped")
            break
    if queued:_ensure_worker()
    return queued
def publish_alert(count=1,label=""):
    try:count=max(1,int(count))
    except (TypeError,ValueError):count=1
    label=clean_text(label,80)
    def render(detail):
        return "LOYA NG alert","%d app alert%s"%(count,"" if count==1 else "s")+(": "+label if label and detail=="names" else "")+"."
    return publish(["app_alerts"],render,"info")
def _diagram_changes(run_ref):
    try:
        from Cores.Services import flow_service as _flow_service
        status=_flow_service.run_status(run_ref)
        found=0
        for record in (status.get("nodes") or {}).values():
            parsed=((record or {}).get("output") or {}).get("parsed") if isinstance(record,dict) else None
            if isinstance(parsed,dict) and parsed.get("changed") is True and "added" in parsed and "removed" in parsed and record.get("branch")=="changed":found+=1
        return found
    except Exception:return 0
def schedule_events(state,port_changes,diff_changes):
    events=["schedule_finished"] if state=="done" else ["schedule_failed"]
    if port_changes or diff_changes:events.append("changes_found")
    return events
def schedule_text(name,state,results,detail,diff_changes=0):
    counts={}
    for item in results:counts[_norm(item.get("state"))]=counts.get(_norm(item.get("state")),0)+1
    verb={"done":"finished","partial":"partly finished","failed":"failed","skipped":"was skipped"}.get(state,"ended")
    named=detail=="names"
    title="LOYA NG: scheduled run "+verb
    text=("Scheduled run '"+_norm(name)[:120]+"' " if named else "A scheduled run ")+verb+": "+(", ".join(f"{count} {label}" for label,count in sorted(counts.items()) if label) or "no profiles")+"."
    diffs=[item["diff"] for item in results if isinstance(item.get("diff"),dict)]
    if diffs:
        added,closed,changed=(sum(int(diff.get(key) or 0) for diff in diffs) for key in ("new","closed","changed"))
        text+=" Ports: %d added, %d closed, %d changed."%(added,closed,changed)
    if diff_changes:text+=" %d Diff check%s found changes."%(diff_changes,"" if diff_changes==1 else "s")
    if named:
        shown=[_norm(item.get("name"))[:60]+" ("+_norm(item.get("state"))+")" for item in results if _norm(item.get("name"))]
        if shown:text+=" Profiles: "+", ".join(shown[:PROFILES_SHOWN])+(" and %d more"%(len(shown)-PROFILES_SHOWN) if len(shown)>PROFILES_SHOWN else "")+"."
    return title,text
def schedule_finished(row,state,results):
    try:
        if not any(channel["enabled"] for channel in _stored()):return 0
        results=[item for item in results if isinstance(item,dict)]
        port_changes=sum(int(item["diff"].get(key) or 0) for item in results if isinstance(item.get("diff"),dict) for key in ("new","closed","changed"))
        diff_changes=sum(max(_diagram_changes(item["run_ref"]) if item.get("run_ref") and not isinstance(item.get("diff"),dict) else 0,int((item.get("entity_diff") or {}).get("total") or 0) if isinstance(item.get("entity_diff"),dict) else 0) for item in results)
        name=_norm(row.get("name"))
        snapshot=[{"name":item.get("name"),"state":item.get("state"),"diff":{key:item["diff"].get(key) for key in ("new","closed","changed")} if isinstance(item.get("diff"),dict) else None} for item in results]
        return publish(schedule_events(state,port_changes,diff_changes),lambda detail:schedule_text(name,state,snapshot,detail,diff_changes),"success" if state=="done" else "error" if state in ("failed","partial") else "info")
    except Exception as error:
        _log("[-]",f"schedule message not queued ({type(error).__name__})")
        return 0
