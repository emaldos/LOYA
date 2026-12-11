import asyncio,hashlib,hmac,html,json,os,secrets,socket,threading,time,urllib.request,urllib.error,uuid
from urllib.parse import urlsplit
from Cores.Services import ai_service as _ai_svc
DEFAULT_PORT=8765
_lock=threading.Lock()
_server=None
_thread=None
_port=None
# Access control (S30): the server binds 127.0.0.1 only, and every HTTP request must also carry
#   Authorization: Bearer <token>   - a random token made each time the server starts, compared in constant time
#   Host: 127.0.0.1|localhost|[::1] - anything else is refused (DNS rebinding: a web page that resolves its own name to 127.0.0.1)
#   Origin (when a browser sends one) on localhost too
# and nothing is served while the app is locked. The main token is for an MCP client the operator connects on purpose
# (shown masked in Settings). LOYA's own agent processes get their own per-run tokens via issue_client_token(), so the
# audit log and the approval prompts can say which agent made each call.
_tokens_lock=threading.Lock()
_main_token=None
_client_tokens={}
_LOCAL_HOSTS=("127.0.0.1","localhost","::1")
EXTERNAL_CLIENT={"id":"external","label":"External MCP client","provider":"external","session_id":""}
def _new_token():return secrets.token_urlsafe(32)
def _local_url(port):
    return f"http://127.0.0.1:{port}/mcp"
def _http_reachable(port):
    try:
        urllib.request.urlopen(_local_url(port),timeout=1)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False
def is_running():
    return _server is not None and _thread is not None and _thread.is_alive() and bool(getattr(_server,"started",False))
def status():
    running=is_running()
    return {"running":running,"port":_port if running else None,"url":_local_url(_port) if running else None,"auth":"bearer","token_set":bool(_main_token) and running}
def _mask(tok):
    tok=tok or ""
    return (tok[:4]+"…"+tok[-4:]) if len(tok)>12 else ("*"*len(tok))
def token_info(reveal=False):
    """Masked by default. reveal=True is for the Settings "Copy" button only and is written to the audit log."""
    with _tokens_lock:tok=_main_token if is_running() else None
    if not tok:return {"running":False,"token":"","masked":""}
    out={"running":True,"masked":_mask(tok),"token":""}
    if reveal:
        out["token"]=tok
        try:
            from Cores.Services import security_service as _security
            _security.log_audit_event("mcp_token_copied","the MCP access token was copied from Settings",True)
        except Exception:pass
    return out
def issue_client_token(client):
    """A token for one agent run. client: {"id","label","provider","session_id"}. Revoke it when the run ends."""
    tok=_new_token()
    with _tokens_lock:_client_tokens[tok]=dict(client or {})
    return tok
def revoke_client_token(tok):
    with _tokens_lock:client=_client_tokens.pop(tok,None)
    if client and client.get("id"):_ai_svc.cancel_client_approvals(client["id"])
def revoke_all_client_tokens():
    with _tokens_lock:_client_tokens.clear()
def resolve_token(presented):
    """The client identity for a presented bearer token, or None. Compares against every live token in constant time."""
    if not presented or not isinstance(presented,str):return None
    p=presented.encode("utf-8","replace")
    hit=None
    with _tokens_lock:
        cands=[(_main_token,EXTERNAL_CLIENT)]+list(_client_tokens.items())
    for tok,client in cands:
        if tok and hmac.compare_digest(p,tok.encode("utf-8")) and hit is None:hit=client
    if hit is None:
        for fn in list(_token_resolvers):
            try:c=fn(presented)
            except Exception:c=None
            if c and hit is None:hit=c
    return dict(hit) if hit else None
_client_scopers=[]
def add_client_scoper(fn):
    if fn not in _client_scopers:_client_scopers.append(fn)
def scoped_client(client,headers):
    presented=str((headers or {}).get("x-loya-cli-session") or "")[:64]
    for fn in list(_client_scopers):
        try:client=fn(client,presented) or client
        except Exception:pass
    return client
_token_resolvers=[]
def add_token_resolver(fn):
    """fn(presented) -> client dict or None, for tokens that outlive one server start: the operator's own CLI connected
    under Settings > AI > Agents > Connections (ext_connections_service). Same guard and AI Roles checks as every token."""
    if fn not in _token_resolvers:_token_resolvers.append(fn)
def _port_text_ok(port_text):
    return port_text.isascii() and port_text.isdigit() and 0<len(port_text)<=5 and int(port_text)<=65535
def _host_ok(value):
    if not value:return False
    v=value.strip().lower()
    if v.startswith("["):
        end=v.find("]")
        if end<0:return False
        host,rest=v[1:end],v[end+1:]
    elif v.count(":")==1:
        host,_,port_text=v.partition(":")
        rest=":"+port_text
    else:
        host,rest=v,""
    if rest and not (rest.startswith(":") and _port_text_ok(rest[1:])):return False
    return host in _LOCAL_HOSTS
def _origin_ok(value):
    if value is None:return True
    try:
        u=urlsplit(value.strip())
        port=u.port
    except Exception:return False
    if u.username is not None or u.password is not None or u.path not in ("","/") or u.query or u.fragment:return False
    if port is not None and not _port_text_ok(u.netloc.rsplit(":",1)[-1]):return False
    return u.scheme in ("http","https") and (u.hostname or "") in _LOCAL_HOSTS
def check_request(headers,locked=False):
    """headers: dict of lower-case names. Returns (status, message, client). status 200 means let it through."""
    if not _host_ok(headers.get("host","")):return 403,"Host not allowed - the LOYA MCP server only answers on localhost.",None
    if not _origin_ok(headers.get("origin")):return 403,"Origin not allowed.",None
    auth=headers.get("authorization","")
    scheme,_,tok=auth.partition(" ")
    client=resolve_token(tok.strip()) if scheme.lower()=="bearer" else None
    if client is None:return 401,"Missing or wrong bearer token.",None
    if locked:return 423,"LOYA NG is locked. Unlock the app before using its tools.",None
    return 200,"",scoped_client(client,headers)
_CLIENT_HEADER=b"x-loya-client"
_AUTHORIZATION_HEADER=b"authorization"
def token_principal(presented):
    return "loya-token-"+hashlib.sha256(str(presented or "").encode("utf-8","replace")).hexdigest()[:32]
def _session_user(headers):
    from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
    from mcp.server.auth.provider import AccessToken
    _scheme,_,presented=headers.get("authorization","").partition(" ")
    return AuthenticatedUser(AccessToken(token="",client_id=token_principal(presented.strip()),scopes=[]))
MAX_HEADER_BYTES=16*1024
MAX_HEADER_COUNT=100
def _headers_too_large(scope):
    raw_headers=scope.get("headers") or []
    if len(raw_headers)>MAX_HEADER_COUNT or sum(len(name)+len(value)+4 for name,value in raw_headers)>MAX_HEADER_BYTES:return 431,"Request headers too large.",None
    if len(scope.get("query_string") or b"")+len(scope.get("raw_path") or b"")>MAX_HEADER_BYTES:return 414,"Request target too long.",None
    return None
class AuthGuard:
    """ASGI middleware in front of the MCP app. Strips any client-sent x-loya-client header and sets it from the token."""
    def __init__(self,app,locked=None):
        self.app=app
        self._locked=locked or _db_locked
    async def __call__(self,scope,receive,send):
        if scope.get("type")!="http":
            return await self.app(scope,receive,send)
        headers={}
        for k,v in scope.get("headers") or []:headers.setdefault(k.decode("latin-1").lower(),v.decode("latin-1"))
        raw=[(k,v) for k,v in scope.get("headers") or [] if k.lower() not in (_CLIENT_HEADER,_AUTHORIZATION_HEADER)]
        code,msg,client=_headers_too_large(scope) or check_request(headers,self._locked())
        if code!=200:
            body=json.dumps({"error":msg}).encode("utf-8")
            hdrs=[(b"content-type",b"application/json"),(b"content-length",str(len(body)).encode())]
            if code==401:hdrs.append((b"www-authenticate",b'Bearer realm="loya-mcp"'))
            await send({"type":"http.response.start","status":code,"headers":hdrs})
            await send({"type":"http.response.body","body":body})
            return
        raw.append((_CLIENT_HEADER,json.dumps(client).encode("utf-8")))
        scope=dict(scope,headers=raw,user=_session_user(headers))
        return await self.app(scope,receive,send)
def _db_locked():
    try:
        from Cores import common_db as _common_db
        return _common_db.db_locked()
    except Exception:
        return False
_redact_hook=None
def set_redact_hook(fn):
    """fn(client) -> True when tool results for that client must pass through the secret redactor (External Agents setting)."""
    global _redact_hook
    _redact_hook=fn
def _wants_redaction(client):
    if not client:return False
    try:return bool(_redact_hook(client)) if _redact_hook else True
    except Exception:return True
CANCEL_POLL_SECONDS=0.2
def _cancel_requested_event(context):
    try:request_context=context.request_context
    except Exception:return None
    for holder in (request_context,getattr(getattr(request_context,"session",None),"_request_outbound",None)):
        event=getattr(holder,"cancel_requested",None)
        if event is not None and hasattr(event,"is_set"):return event
    return None
async def _deny_approvals_once_cancelled(cancel_event,call_id,finished):
    import anyio
    with anyio.CancelScope(shield=True):
        while not finished.is_set():
            if cancel_event.is_set():
                _ai_svc.cancel_call_approvals(call_id)
                return
            await anyio.sleep(CANCEL_POLL_SECONDS)
async def _run_with_cancel_watch(awaitable,context,call_id):
    cancel_event=_cancel_requested_event(context)
    if cancel_event is None:return await awaitable
    import anyio
    finished=anyio.Event()
    outcome={}
    async with anyio.create_task_group() as group:
        group.start_soon(_deny_approvals_once_cancelled,cancel_event,call_id,finished)
        try:outcome["value"]=await awaitable
        except Exception as error:outcome["error"]=error
        finally:finished.set()
    if "error" in outcome:raise outcome["error"]
    return outcome["value"]
MAX_CALLS_PER_CLIENT=8
MAX_SESSIONS=256
SESSION_IDLE_TIMEOUT=1800
_calls_in_flight={}
_calls_lock=threading.Lock()
def _claim_call_slot(client_key):
    with _calls_lock:
        running=_calls_in_flight.get(client_key,0)
        if running>=MAX_CALLS_PER_CLIENT:return False
        _calls_in_flight[client_key]=running+1
        return True
def _release_call_slot(client_key):
    with _calls_lock:
        left=_calls_in_flight.get(client_key,0)-1
        if left>0:_calls_in_flight[client_key]=left
        else:_calls_in_flight.pop(client_key,None)
def calls_in_flight():
    with _calls_lock:return dict(_calls_in_flight)
def install_client_context(server):
    """Wrap server.call_tool so the tool (and the worker thread it runs on) knows which client called it, and so results
    sent to external agents pass through the secret redactor."""
    orig=server.call_tool
    async def call_tool(name,arguments,context=None,*a,**k):
        client=None
        try:
            hdrs=context.headers if context is not None else None
            raw=hdrs.get("x-loya-client") if hdrs else None
            client=json.loads(raw) if raw else None
        except Exception:
            client=None
        client_key=str((client or {}).get("id") or EXTERNAL_CLIENT["id"])
        if not _claim_call_slot(client_key):
            from mcp.server.mcpserver.exceptions import ToolError
            raise ToolError(f"Too many tool calls at once from this client (at most {MAX_CALLS_PER_CLIENT}). Wait for one to finish, then try again.")
        tok=_ai_svc.set_client(client)
        call_id=uuid.uuid4().hex
        call_token=_ai_svc.set_call(call_id)
        try:
            result=await _run_with_cancel_watch(orig(name,arguments,context,*a,**k),context,call_id)
        finally:
            _ai_svc.reset_call(call_token,call_id)
            _ai_svc.reset_client(tok)
            _release_call_slot(client_key)
        if client and _wants_redaction(client):
            try:
                from Cores.Services import ext_agents_service as _ext
                result=_ext.redact_tool_result(result)
            except Exception:pass
        return result
    server.call_tool=call_tool
    return server
def _expected_errors():
    from Cores import common_db as _common_db
    # KeyError/IndexError are left masked: their text is usually an internal detail, not a message meant for the agent.
    return (ValueError,PermissionError,TimeoutError,_common_db.DatabaseLocked)
_SECRET_TOOLS=frozenset(("targets_secret_values",))
SECRET_MIN_LENGTH=3
SECRET_VALUES_MAX=5000
STRUCTURE_KEYS=frozenset(("id","ref","refs","ids","target_id","kind","type","state","status","origin","source","mode","action","value_type","multi_mode","protocol","builtin_id"))
_workspace_secret_cache={"signature":None,"values":frozenset()}
_workspace_secret_lock=threading.Lock()
def _secret_masks():
    masks={"[hidden]"}
    try:
        from Cores import secret_keys as _secret_keys
        from Cores.Bridge import mcp_app_tools as _app_tools
        from Cores.Services.profiles import model as _profile_model
        masks.update((_secret_keys.MASK,_app_tools.MASK,_profile_model.MASK))
    except Exception:pass
    return masks
def _workspace_ids():
    from Cores import target_profiles as _target_profiles
    return tuple(str(item.get("id")) for item in _target_profiles.list_profiles())
def _loot_fingerprint():
    from Cores.Services import loot_service as _loot_service
    with _loot_service._db() as connection:
        return tuple(connection.execute("SELECT COUNT(*),COALESCE(MAX(id),0),COALESCE(MAX(updated_at),'') FROM TargetLoot").fetchone())
def _project_fingerprint():
    try:
        from Cores.Services.projects import store as _project_store
        with _project_store.connection() as connection:
            return tuple(connection.execute("SELECT COUNT(*),COALESCE(MAX(updated_at),''),COALESCE(SUM(LENGTH(value)),0) FROM ProjectElementValues WHERE secret=1").fetchone())
    except Exception:return None
def _project_secrets():
    from Cores.Services.projects import elements as _project_elements
    return set(_project_elements.secret_values())
def _workspace_signature():
    from Cores import doc_store as _doc_store
    from Cores import target_profiles as _target_profiles
    from Cores.Services.profiles import element_config as _element_config
    workspace_ids=_workspace_ids()
    paths=tuple(path for workspace_id in workspace_ids for path in (_target_profiles.profile_target_values_path(workspace_id),_target_profiles.profile_targets_json_path(workspace_id)))
    return (workspace_ids,paths,tuple(_doc_store.signature(path) for path in paths),_element_config.signature(),_loot_fingerprint(),_project_fingerprint())
def _loot_secrets():
    from Cores.Services import loot_service as _loot_service
    return {str(item.get("secret")) for workspace_id in _workspace_ids() for item in _loot_service.list_loot(workspace_id,None,None,"",True) if str(item.get("secret") or "").strip()}
def _profile_secrets():
    from Cores.Bridge import mcp_app_tools as _app_tools
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import resolve as _resolve
    config=_element_config.load()
    names=_app_tools.secret_element_names(config)
    found=set()
    for definition in (config.get("elements") or {}).values():
        if definition.get("secret"):found.update(str(choice.get("value")) for choice in definition.get("choices") or [] if isinstance(choice,dict) and str(choice.get("value") or "").strip())
    for row in (row for workspace_id in _workspace_ids() for row in _resolve.workspace_rows(workspace_id,config)):
        for values in _app_tools.secret_direct_values(row,config).values():found.update(values)
        found.update(str(value) for key,value in (row.get("values") or {}).items() if _app_tools.is_secret_name(key,names) and not isinstance(value,(dict,list)) and str(value or "").strip())
    return found
def workspace_secret_values():
    try:signature=_workspace_signature()
    except Exception:signature=None
    with _workspace_secret_lock:
        if signature is not None and _workspace_secret_cache["signature"]==signature:return _workspace_secret_cache["values"]
    found=set()
    for collect in (_loot_secrets,_profile_secrets,_project_secrets):
        try:found|=collect()
        except Exception:pass
    masks=_secret_masks()
    cleaned={value.strip() for value in found if value.strip() and value.strip() not in masks}
    values=frozenset(sorted(cleaned,key=lambda value:(-len(value),value))[:SECRET_VALUES_MAX])
    if signature is not None:
        with _workspace_secret_lock:_workspace_secret_cache.update(signature=signature,values=values)
    return values
def forget_workspace_secrets():
    with _workspace_secret_lock:_workspace_secret_cache.update(signature=None,values=frozenset())
def _live_map_secrets():
    from Cores.Services import search_service as _search_svc
    from Cores.Bridge import mcp_app_tools as _app_tools
    live_map=getattr(_search_svc.LiveTargetContext(),"map",{}) or {}
    return {str(value).strip() for key,value in live_map.items() if _app_tools.is_secret_key(key) and not isinstance(value,(dict,list)) and str(value or "").strip()}
def secret_value_sets():
    found=set(workspace_secret_values())
    try:found|=_live_map_secrets()
    except Exception:pass
    found-=_secret_masks()
    found|={variant for value in found if len(value)>=SECRET_MIN_LENGTH for variant in secret_variants(value)}
    long_values=sorted((value for value in found if len(value)>=SECRET_MIN_LENGTH),key=len,reverse=True)
    return long_values,frozenset(value for value in found if len(value)<SECRET_MIN_LENGTH)
def secret_variants(value):
    return {json.dumps(value,ensure_ascii=False)[1:-1],json.dumps(value)[1:-1],html.escape(value,quote=False),html.escape(value)}-{value}
def live_secret_values():
    try:return secret_value_sets()[0]
    except Exception:return []
def short_secret_values():
    try:return secret_value_sets()[1]
    except Exception:return frozenset()
def _secret_mask():
    try:
        from Cores.Bridge import mcp_app_tools as _app_tools
        return _app_tools.MASK
    except Exception:return "[hidden]"
def mask_live_secrets(obj,values=None,short=None):
    if values is None:
        try:values,found_short=secret_value_sets()
        except Exception:values,found_short=[],frozenset()
        short=found_short if short is None else short
    short=frozenset(short or ())
    if not values and not short:return obj
    mask=_secret_mask()
    def scrub(text,key):
        for secret in values:
            if secret in text:text=text.replace(secret,mask)
        if text.startswith(ELLIPSES) or text.endswith(ELLIPSES):text=_hide_cut_edges(text,values,mask)
        if short and key not in STRUCTURE_KEYS and text.strip() in short:return mask
        return text
    def walk(value,key=None):
        if isinstance(value,str):return scrub(value,key)
        if isinstance(value,list):return [walk(item,key) for item in value]
        if isinstance(value,tuple):return tuple(walk(item,key) for item in value)
        if isinstance(value,dict):return {name:walk(item,name) for name,item in value.items()}
        return value
    return walk(obj)
ELLIPSES=("...","\u2026")
SECRET_EDGE_MIN=4
def _cut_size(text,values,at_start):
    best=0
    for secret in values:
        for size in range(min(len(secret)-1,len(text)),max(best,SECRET_EDGE_MIN-1),-1):
            if (secret.endswith(text[:size]) if at_start else secret.startswith(text[len(text)-size:])):
                best=size
                break
    return best
def _hide_cut_edges(text,values,mask):
    head=next((mark for mark in ELLIPSES if text.startswith(mark)),"")
    if head:
        size=_cut_size(text[len(head):],values,True)
        if size:text=head+mask+text[len(head)+size:]
    tail=next((mark for mark in ELLIPSES if text.endswith(mark)),"")
    if tail:
        body=text[:len(text)-len(tail)]
        size=_cut_size(body,values,False)
        if size:text=body[:len(body)-size]+mask+tail
    return text
def _masked_text(text,values,short):
    try:parsed=json.loads(text)
    except Exception:return mask_live_secrets(text,values,short)
    masked=mask_live_secrets(parsed,values,short)
    return text if masked==parsed else json.dumps(masked,ensure_ascii=False,indent=2)
def _mask_result(result,values,short=frozenset()):
    try:
        content=[]
        for item in getattr(result,"content",None) or []:
            if getattr(item,"type","")=="text" and isinstance(getattr(item,"text",None),str):content.append(item.model_copy(update={"text":_masked_text(item.text,values,short)}))
            else:content.append(item)
        update={"content":content}
        structured=getattr(result,"structured_content",None)
        if structured is not None:update["structured_content"]=mask_live_secrets(structured,values,short)
        return result.model_copy(update=update)
    except Exception:
        return result
def _reveals_secrets(name,arguments):
    if name in _SECRET_TOOLS:return True
    return name=="loot_list" and isinstance(arguments,dict) and arguments.get("reveal") in (True,1,"true","True","1")
def passthrough_expected_errors(server):
    """mcp >= 2.2 shows the model only "Error executing tool <name>" for anything that is not a ToolError. LOYA's tools report
    expected refusals (AI Roles denials, the lock, "No such note") as ValueError/PermissionError, and the agent needs that text,
    so those are re-raised as ToolError (through the secret redactor). Real crashes stay masked. A no-op on mcp 2.0."""
    from mcp.server.mcpserver import exceptions as _exc
    unexpected=getattr(_exc,"UnexpectedToolError",None) or type("_NeverRaised",(Exception,),{})
    if getattr(server,"_loya_errors_passthrough",False):return server
    orig=server.call_tool
    expected=_expected_errors()
    async def call_tool(name,arguments,context=None,*a,**k):
        try:
            result=await orig(name,arguments,context,*a,**k)
            if _reveals_secrets(name,arguments):return result
            try:values,short=secret_value_sets()
            except Exception:values,short=[],frozenset()
            return _mask_result(result,values,short) if values or short else result
        except unexpected as e:
            cause=e.__cause__
            if not isinstance(cause,expected):raise
            msg=mask_live_secrets(str(cause))
            try:
                from Cores.Services import ext_agents_service as _ext
                msg=_ext.redact_text(msg)
            except Exception:pass
            raise _exc.ToolError(msg) from cause
    server.call_tool=call_tool
    server._loya_errors_passthrough=True
    return server
def build_app(port=None):
    from Cores.Bridge import mcp_server as _mcp_server
    server=install_client_context(passthrough_expected_errors(_mcp_server.build_server()))
    return AuthGuard(server.streamable_http_app(host="127.0.0.1",max_sessions=MAX_SESSIONS,session_idle_timeout=SESSION_IDLE_TIMEOUT))
def _build_uvicorn(port):
    import uvicorn
    return uvicorn.Server(uvicorn.Config(build_app(port),host="127.0.0.1",port=port,log_level="warning",lifespan="on"))
_last_error={"text":""}
def _serve(server):
    # uvicorn reports a failed bind with sys.exit(1): caught here, so it ends this thread only, never the app.
    try:asyncio.run(server.serve())
    except BaseException as e:
        _last_error["text"]=f"{type(e).__name__}: {e}" if not isinstance(e,SystemExit) else "the server could not bind its port"
def _port_free(port):
    """True when 127.0.0.1:<port> can be bound now (same SO_REUSEADDR rule uvicorn uses on POSIX)."""
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        if os.name!="nt":s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(("127.0.0.1",int(port)))
        return True
    except OSError:
        return False
    finally:
        s.close()
AUTO_PORT_TRIES=20
def _auto_port(skip=()):
    """The default port when it is free, else the next free one, else one the OS picks. Another LOYA NG instance (or any
    other program) on 8765 must not stop this one: connected CLIs read the port from their connection file."""
    for p in range(DEFAULT_PORT,DEFAULT_PORT+AUTO_PORT_TRIES):
        if p not in skip and _port_free(p) and not _http_reachable(p):return p  # Windows lets a 127.0.0.1 bind shadow a 0.0.0.0 listener
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1",0))
        return s.getsockname()[1]
    finally:
        s.close()
# Starting is serialized: two callers at once (the CLI autostart thread and a Connect) must share one server, not race
# to start a second one on the same port.
_start_lock=threading.RLock()
def start_server(port=None,register_provider=True):
    """port=None picks a free port (8765 first). An explicit port must be free, or this raises RuntimeError.
    Never raises anything else and never ends the process; a failed start leaves no server behind."""
    with _start_lock:
        if is_running():
            return status()
        explicit=port is not None
        tried=[]
        for attempt in range(1 if explicit else 3):
            p=int(port) if explicit else _auto_port(tried)
            tried.append(p)
            if explicit and (_http_reachable(p) or not _port_free(p)):
                raise RuntimeError(f"Port {p} is already in use - another MCP server (or another app) is listening there.")
            if _try_start(p):
                if register_provider:_ai_svc.set_provider("mcp",{"url":_local_url(p),"enabled":True})
                return status()
        why=_last_error["text"]
        raise RuntimeError(f"Local MCP server did not start on port {tried[-1]}"+(f" ({why})." if why else "."))
def _try_start(port):
    global _server,_thread,_port,_main_token
    _last_error["text"]=""
    try:server=_build_uvicorn(port)
    except Exception as e:
        _last_error["text"]=f"{type(e).__name__}: {e}"
        return False
    with _lock:
        with _tokens_lock:_main_token=_new_token()
        thread=threading.Thread(target=_serve,args=(server,),name="loya-mcp-http",daemon=True)
        thread.start()
        _server,_thread,_port=server,thread,port
    for _ in range(40):
        if server.started:return True
        if not thread.is_alive():break
        time.sleep(0.25)
    stop_server()
    return False
def stop_server():
    global _server,_thread,_port,_main_token
    with _lock:
        server,thread,port=_server,_thread,_port
        _server=None;_thread=None;_port=None
    with _tokens_lock:
        _main_token=None
        _client_tokens.clear()
    if server is not None:
        server.should_exit=True
        if thread is not None:thread.join(timeout=5)
    if port is not None:
        cfg=_ai_svc.get_providers()["mcp"]
        if cfg.get("url")==_local_url(port):
            _ai_svc.set_provider("mcp",{"enabled":False})
    return status()
def serve_forever(port=None):
    """Standalone `python -m Cores.Bridge.mcp_server --http`: same guard, token printed once to stderr."""
    global _main_token
    import sys,uvicorn
    port=int(port or DEFAULT_PORT)
    with _tokens_lock:_main_token=_new_token()
    sys.stderr.write(f"LOYA MCP server on {_local_url(port)} - send 'Authorization: Bearer {_main_token}'\n");sys.stderr.flush()
    uvicorn.Server(uvicorn.Config(build_app(port),host="127.0.0.1",port=port,log_level="warning",lifespan="on")).run()
