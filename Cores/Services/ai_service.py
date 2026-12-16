import os,json,shutil,threading,time,uuid,contextvars,unicodedata,urllib.request,urllib.error
from Cores import common_db
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
from Cores import settings_lock as _settings_file
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _read_settings():return _settings_file.read_settings(_settings_path())
def _load_settings():return _settings_file.load_settings(_settings_path())
def _known_settings():return _settings_file.known_settings(_settings_path())
def _write_settings(d):_settings_file.save_settings(_settings_path(),d)
def _extensions(d):
    ext=d.get("extensions",{})
    return ext if isinstance(ext,dict) else {}
_PANEL_MODES=("left","right","bottom")
def _clamp_int(value,low,high,default):
    try:return max(low,min(high,int(value)))
    except Exception:return default
def get_settings():
    ext=_extensions(_read_settings())
    mode=str(ext.get("ai_panel_mode","") or "").strip().lower()
    return {"enabled":bool(ext.get("ai_enabled",True)),"panel_width":int(ext.get("ai_width",380) or 380),"panel_mode":mode if mode in _PANEL_MODES else "left","panel_height":_clamp_int(ext.get("ai_panel_height",320),160,1200,320)}
def set_enabled(enabled):
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        ext["ai_enabled"]=bool(enabled)
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
def set_panel_width(width):
    try:width=max(260,min(900,int(width)))
    except Exception:width=380
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        ext["ai_width"]=width
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
def set_panel_layout(values):
    """Where the AI panel docks (left/right/bottom) and its bottom-dock height; width stays in set_panel_width."""
    values=values if isinstance(values,dict) else {}
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        if "mode" in values:
            mode=str(values.get("mode") or "").strip().lower()
            if mode in _PANEL_MODES:ext["ai_panel_mode"]=mode
        if "width" in values:ext["ai_width"]=_clamp_int(values.get("width"),260,900,380)
        if "height" in values:ext["ai_panel_height"]=_clamp_int(values.get("height"),160,1200,320)
        d["extensions"]=ext
        _write_settings(d)
    return get_settings()
PROVIDER_TYPES=["api","ollama","lmstudio","mcp"]
CHAT_PROVIDER_TYPES=["api","ollama","lmstudio"]
_DEFAULT_PROVIDERS={
    "api":{"enabled":False,"provider_kind":"anthropic","api_key":"","base_url":"","model":""},
    "ollama":{"enabled":False,"host":"127.0.0.1","port":11434,"model":""},
    "lmstudio":{"enabled":False,"host":"127.0.0.1","port":1234,"model":""},
    "mcp":{"enabled":False,"url":""},
}
_DEFAULT_API_BASE_URLS={"anthropic":"https://api.anthropic.com","openai":"https://api.openai.com"}
_STATIC_MODEL_FALLBACKS={
    "anthropic":["claude-opus-5","claude-sonnet-5","claude-fable-5","claude-haiku-4-5-20251001"],
    "openai":["gpt-4o","gpt-4o-mini","gpt-4.1","o3"],
}
PRICING_PER_1K_TOKENS={
    "claude-opus-5":0.020,"claude-sonnet-5":0.006,"claude-fable-5":0.003,"claude-haiku-4-5-20251001":0.002,
    "gpt-4o":0.006,"gpt-4o-mini":0.001,"gpt-4.1":0.005,"o3":0.015,
}
PROVIDER_LABELS={"api":"API","ollama":"Ollama","lmstudio":"LM Studio","mcp":"MCP Server"}
_LMSTUDIO_INSTALL_HINTS=[
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\LM Studio\LM Studio.exe"),
    os.path.expandvars(r"%LOCALAPPDATA%\LM-Studio\LM Studio.exe"),
    os.path.expanduser("~/.lmstudio"),
    os.path.expanduser("~/Applications/LM Studio.app"),
    "/Applications/LM Studio.app",
]
def _provider_store(d):
    ext=_extensions(d)
    p=ext.get("ai_providers",{})
    return p if isinstance(p,dict) else {}
def _merged_provider(kind,stored):
    base=dict(_DEFAULT_PROVIDERS[kind])
    if isinstance(stored,dict):
        for k in base:
            if k in stored:base[k]=stored[k]
    return base
API_KEY_SECRET_NAME="ai_provider:api"
def _api_key_vault():
    try:
        from Cores import secret_store
        return secret_store if secret_store.available() else None
    except Exception:
        return None
def _place_api_key(current,previous,changed):
    store=str((previous if isinstance(previous,dict) else {}).get("key_store") or "")
    if not changed:
        if store:current["key_store"]=store
        return current
    key=str(current.get("api_key") or "").strip()
    current["api_key"]=key
    vault=_api_key_vault()
    if vault is None:return current
    if not key:
        vault.delete(API_KEY_SECRET_NAME)
        return current
    if vault.put(API_KEY_SECRET_NAME,key,_mask_key(key)):
        current["api_key"]=""
        current["key_store"]="encrypted"
    return current
def _adopt_plain_api_key(key):
    vault=_api_key_vault()
    if vault is None:return False
    with _settings_lock:
        try:d=_load_settings()
        except _settings_file.SettingsUnreadable:return False
        ext=_extensions(d)
        providers=ext.get("ai_providers")
        api=providers.get("api") if isinstance(providers,dict) else None
        if not isinstance(api,dict) or api.get("api_key")!=key or not vault.put(API_KEY_SECRET_NAME,key,_mask_key(key)):return False
        api["api_key"]=""
        api["key_store"]="encrypted"
        d["extensions"]=ext
        _write_settings(d)
    return True
def get_providers():
    stored=_provider_store(_read_settings())
    providers={k:_merged_provider(k,stored.get(k)) for k in PROVIDER_TYPES}
    api=providers["api"]
    if api.get("api_key"):_adopt_plain_api_key(api["api_key"])
    elif isinstance(stored.get("api"),dict) and stored["api"].get("key_store")=="encrypted":
        vault=_api_key_vault()
        api["api_key"]=(vault.get(API_KEY_SECRET_NAME) if vault is not None else "") or ""
    return providers
def _mask_key(key):
    key=key or ""
    if len(key)<=8:return "*"*len(key)
    return key[:4]+"…"+key[-4:]
def get_providers_masked():
    out={}
    for kind,cfg in get_providers().items():
        c=dict(cfg)
        if "api_key" in c:
            c["api_key_set"]=bool(c["api_key"])
            c["api_key_masked"]=_mask_key(c["api_key"])
            del c["api_key"]
        out[kind]=c
    return out
def set_provider(kind,cfg):
    if kind not in PROVIDER_TYPES:raise ValueError(f"Unknown provider type: {kind}")
    if not isinstance(cfg,dict):raise ValueError("cfg must be an object")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        providers=ext.get("ai_providers",{})
        if not isinstance(providers,dict):providers={}
        current=_merged_provider(kind,providers.get(kind))
        for key in current:
            if key in cfg:current[key]=cfg[key]
        current["enabled"]=bool(current.get("enabled",False))
        if kind=="api":current=_place_api_key(current,providers.get(kind),"api_key" in cfg)
        providers[kind]=current
        ext["ai_providers"]=providers
        if not current["enabled"] and ext.get("ai_default_provider")==kind:ext["ai_default_provider"]=None
        d["extensions"]=ext
        _write_settings(d)
    return get_providers_masked()[kind]
def enabled_providers():
    providers=get_providers()
    return [{"kind":k,"label":PROVIDER_LABELS[k]} for k in CHAT_PROVIDER_TYPES if providers[k]["enabled"]]
_AGENT_REASON_TEXT={"not_installed":"not installed","no_key":"no API key","consent_required":"needs consent","reconsent_required":"needs consent again","disabled":"off"}
def _local_installed(kind):
    if kind=="ollama":return bool(shutil.which("ollama"))
    return any(os.path.exists(p) for p in _LMSTUDIO_INSTALL_HINTS)
def _catalog_entry(kind,label,category,state,reason=""):
    return {"kind":kind,"label":label,"category":category,"state":state,"reason":reason}
def provider_catalog():
    providers=get_providers()
    api=providers["api"]
    api_label="Anthropic API" if api.get("provider_kind")=="anthropic" else "OpenAI-compatible API"
    key_set=bool(api.get("api_key"))
    if api["enabled"] and key_set:api_entry=_catalog_entry("api",api_label,"api","ready")
    elif api["enabled"]:api_entry=_catalog_entry("api",api_label,"api","available","no API key")
    elif key_set:api_entry=_catalog_entry("api",api_label,"api","available","off")
    else:api_entry=_catalog_entry("api",api_label,"api","setup","not set up")
    entries=[api_entry]
    for kind in ("ollama","lmstudio"):
        if providers[kind]["enabled"]:entries.append(_catalog_entry(kind,PROVIDER_LABELS[kind],"local","ready"))
        elif _local_installed(kind):entries.append(_catalog_entry(kind,PROVIDER_LABELS[kind],"local","available","off"))
        else:entries.append(_catalog_entry(kind,PROVIDER_LABELS[kind],"local","setup","not installed"))
    try:
        from Cores.Services import ext_agents_service as _ext_agents
        agent_statuses=[(provider,_ext_agents.provider_status(provider)) for provider in _ext_agents.PROVIDERS]
    except Exception:
        agent_statuses=[]
    for provider,status in agent_statuses:
        label=status.get("label") or provider
        if status.get("ready"):state,reason="ready",""
        elif status.get("installed"):state,reason="available",_AGENT_REASON_TEXT.get(status.get("reason"),"off")
        else:state,reason="setup","not installed"
        entries.append(_catalog_entry("ext:"+provider,label,"agent",state,reason))
    return entries
def get_default_provider():
    ext=_extensions(_read_settings())
    kind=ext.get("ai_default_provider")
    return kind if kind in CHAT_PROVIDER_TYPES else None
def set_default_provider(kind):
    if kind=="mcp":raise ValueError("An MCP server only provides tools, it cannot answer chat messages. Pick API, Ollama or LM Studio as the default.")
    if kind is not None and kind not in PROVIDER_TYPES:raise ValueError(f"Unknown provider type: {kind}")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        stored=ext.get("ai_providers",{})
        if not isinstance(stored,dict):stored={}
        if kind is not None and not _merged_provider(kind,stored.get(kind))["enabled"]:raise ValueError("Provider must be enabled to be set as default.")
        ext["ai_default_provider"]=kind
        d["extensions"]=ext
        _write_settings(d)
    return get_default_provider()
def _classify_error(e):
    import socket
    if isinstance(e,urllib.error.HTTPError):
        return "auth_failed" if e.code in (401,403) else "http_error"
    if isinstance(e,urllib.error.URLError):
        reason=getattr(e,"reason",None)
        if isinstance(reason,socket.timeout):return "timeout"
        if isinstance(reason,ConnectionRefusedError) or "refused" in str(reason).lower():return "connection_refused"
        return "unreachable"
    if isinstance(e,socket.timeout):return "timeout"
    return "unknown"
def _http_get_json(url,headers=None,timeout=3):
    req=urllib.request.Request(url,headers=headers or {})
    with urllib.request.urlopen(req,timeout=timeout) as resp:
        raw=resp.read()
    try:return json.loads(raw.decode("utf-8","replace"))
    except Exception:return {}
def test_ollama(host=None,port=None):
    cfg=get_providers()["ollama"]
    host=host or cfg["host"];port=port or cfg["port"]
    try:
        data=_http_get_json(f"http://{host}:{port}/api/tags")
        models=[m.get("name","") for m in (data.get("models") or []) if isinstance(m,dict)]
        return {"status":"online","models":models}
    except Exception as e:
        return {"status":"offline","error":str(e),"reason":_classify_error(e)}
def status_ollama():
    r=test_ollama()
    if r["status"]=="online":return r
    if shutil.which("ollama"):return r
    return {"status":"not_installed"}
OLLAMA_SUGGESTED_MODELS=[
    {"name":"qwen3-coder:480b-cloud","cloud":True},
    {"name":"gpt-oss:120b-cloud","cloud":True},
    {"name":"gpt-oss:20b-cloud","cloud":True},
    {"name":"deepseek-v3.1:671b-cloud","cloud":True},
    {"name":"llama3.2","cloud":False},
    {"name":"qwen2.5:1.5b","cloud":False},
    {"name":"gemma2:9b","cloud":False},
    {"name":"mistral","cloud":False},
]
def suggested_ollama_models():
    return OLLAMA_SUGGESTED_MODELS
_pulls={}
_pulls_lock=threading.Lock()
def start_pull_ollama_model(model_name,host=None,port=None):
    cfg=get_providers()["ollama"]
    host=host or cfg["host"];port=port or cfg["port"]
    model_name=(model_name or "").strip()
    if not model_name:raise ValueError("Model name is required.")
    pull_id=uuid.uuid4().hex[:16]
    buf={"status":"starting","total":0,"completed":0,"done":False,"error":None}
    with _pulls_lock:_pulls[pull_id]=buf
    def run():
        try:
            url=f"http://{host}:{port}/api/pull"
            body=json.dumps({"model":model_name,"stream":True}).encode("utf-8")
            req=urllib.request.Request(url,data=body,headers={"Content-Type":"application/json"},method="POST")
            with urllib.request.urlopen(req,timeout=3600) as resp:
                for raw_line in resp:
                    line=raw_line.decode("utf-8","replace").strip()
                    if not line:continue
                    try:evt=json.loads(line)
                    except Exception:continue
                    if not isinstance(evt,dict):continue
                    with _pulls_lock:
                        if evt.get("error"):
                            buf["error"]=str(evt["error"])
                            buf["done"]=True
                        if evt.get("status"):buf["status"]=evt["status"]
                        if "total" in evt:buf["total"]=evt["total"]
                        if "completed" in evt:buf["completed"]=evt["completed"]
                    if buf["done"]:break
            with _pulls_lock:
                buf["done"]=True
        except urllib.error.HTTPError as e:
            with _pulls_lock:
                buf["error"]=f"HTTP {e.code}: model not found or Ollama rejected the request."
                buf["done"]=True
        except Exception as e:
            with _pulls_lock:
                buf["error"]=str(e)
                buf["done"]=True
    threading.Thread(target=run,daemon=True).start()
    return pull_id
def poll_pull_ollama_model(pull_id):
    with _pulls_lock:
        buf=_pulls.get(pull_id)
        if buf is None:return {"status":"","total":0,"completed":0,"done":True,"error":"Unknown or already-finished pull."}
        out=dict(buf)
        if buf["done"]:del _pulls[pull_id]
        return out
def test_lmstudio(host=None,port=None):
    cfg=get_providers()["lmstudio"]
    host=host or cfg["host"];port=port or cfg["port"]
    try:
        data=_http_get_json(f"http://{host}:{port}/v1/models")
        models=[m.get("id","") for m in (data.get("data") or []) if isinstance(m,dict)]
        return {"status":"online","models":models}
    except Exception as e:
        return {"status":"offline","error":str(e),"reason":_classify_error(e)}
def status_lmstudio():
    r=test_lmstudio()
    if r["status"]=="online":return r
    if any(os.path.exists(p) for p in _LMSTUDIO_INSTALL_HINTS):return r
    return {"status":"not_installed"}
def test_api(provider_kind=None,api_key=None,base_url=None):
    cfg=get_providers()["api"]
    provider_kind=provider_kind or cfg["provider_kind"]
    api_key=api_key if api_key is not None else cfg["api_key"]
    base_url=base_url or cfg["base_url"] or _DEFAULT_API_BASE_URLS.get(provider_kind,"")
    if not api_key:return {"status":"offline","error":"No API key configured.","reason":"not_configured"}
    if not base_url:return {"status":"offline","error":"No base URL configured.","reason":"not_configured"}
    headers={"x-api-key":api_key,"anthropic-version":"2023-06-01"} if provider_kind=="anthropic" else {"Authorization":f"Bearer {api_key}"}
    try:
        data=_http_get_json(base_url.rstrip("/")+"/v1/models",headers=headers)
        models=[m.get("id",m.get("name","")) for m in (data.get("data") or []) if isinstance(m,dict)]
        return {"status":"online","models":models}
    except urllib.error.HTTPError as e:
        if e.code in (401,403):return {"status":"offline","error":"Authentication failed.","reason":"auth_failed"}
        return {"status":"offline","error":f"HTTP {e.code}","reason":"http_error"}
    except Exception as e:
        return {"status":"offline","error":str(e),"reason":_classify_error(e)}
def status_api():
    cfg=get_providers()["api"]
    if not cfg["api_key"]:return {"status":"offline","error":"No API key configured."}
    return test_api()
def test_mcp(url=None):
    cfg=get_providers()["mcp"]
    url=url or cfg["url"]
    if not url:return {"status":"offline","error":"No MCP server URL configured.","reason":"not_configured"}
    try:
        with urllib.request.urlopen(urllib.request.Request(url),timeout=3) as resp:
            return {"status":"online","http_status":resp.status}
    except urllib.error.HTTPError as e:
        return {"status":"online","http_status":e.code}
    except Exception as e:
        return {"status":"offline","error":str(e),"reason":_classify_error(e)}
def status_mcp():
    cfg=get_providers()["mcp"]
    if not cfg["url"]:return {"status":"not_installed","error":"No MCP server URL configured."}
    return test_mcp()
def detect_all():
    return {"api":status_api(),"ollama":status_ollama(),"lmstudio":status_lmstudio(),"mcp":status_mcp()}
def list_models(provider_kind):
    if provider_kind not in PROVIDER_TYPES:raise ValueError(f"Unknown provider type: {provider_kind}")
    if provider_kind=="ollama":
        models=test_ollama().get("models") or []
    elif provider_kind=="lmstudio":
        models=test_lmstudio().get("models") or []
    elif provider_kind=="api":
        cfg=get_providers()["api"]
        models=test_api().get("models") or []
        if not models:models=_STATIC_MODEL_FALLBACKS.get(cfg["provider_kind"],[])
    else:
        models=[]
    return [{"id":m,"label":m} for m in models if m]
LEVELS=("allow","ask","deny")
_LEVEL_RANK={"deny":0,"ask":1,"allow":2}
ACTION_ORDER=["Read","Secrets","Add","Edit","Restore","Run","Kill","Delete"]
PERMISSION_TOOL_MAP={}
PERMISSION_LABELS={}
_DELETE_PERMISSION_KEYS=set()
_SHELL_PERMISSION_KEYS=set()
# Sensitive reads (unmasked target secrets, the audit log): Deny by default and in every preset except Full, where they Ask.
_SENSITIVE_PERMISSION_KEYS=set()
_DEFAULT_LEVELS={}
_ENTITY_ACTIONS={}
def register_permission(key,entity,action,tools,shell=False,delete=None,default=None,sensitive=False):
    """Add one AI permission. Every MCP tool must be listed under exactly one key - unlisted tools are denied."""
    PERMISSION_TOOL_MAP[key]=list(tools)
    PERMISSION_LABELS[key]=(entity,action)
    is_delete=(action=="Delete") if delete is None else bool(delete)
    if is_delete:_DELETE_PERMISSION_KEYS.add(key)
    else:_DELETE_PERMISSION_KEYS.discard(key)
    if shell:_SHELL_PERMISSION_KEYS.add(key)
    else:_SHELL_PERMISSION_KEYS.discard(key)
    if sensitive:_SENSITIVE_PERMISSION_KEYS.add(key);default="deny"
    else:_SENSITIVE_PERMISSION_KEYS.discard(key)
    _DEFAULT_LEVELS[key]=default if default in LEVELS else ("deny" if is_delete or shell else "allow")
    _ENTITY_ACTIONS.setdefault(entity,{})[action]=key
for _key,_entity,_action,_tools,_shell in (
    ("notes_read","Notes","Read",["notes_list","notes_get","notes_command_block_html","notes_archived_list"],False),
    ("notes_add","Notes","Add",["notes_create","notes_index_create"],False),
    ("notes_edit","Notes","Edit",["notes_update","notes_append","notes_index_add","notes_groups_reorder","notes_reorder","notes_archive","notes_unarchive"],False),
    ("notes_delete","Notes","Delete",["notes_delete","notes_group_delete"],False),
    ("reports_read","Reports","Read",["reports_list","reports_get","findings_list","report_templates_list","findings_library_search","evidence_list","evidence_get","report_export","reports_archived_list"],False),
    ("reports_add","Reports","Add",["reports_create","report_section_add","findings_add"],False),
    ("reports_edit","Reports","Edit",["reports_update","report_section_update","findings_update","reports_archive","reports_unarchive"],False),
    ("reports_delete","Reports","Delete",["reports_delete","findings_delete"],False),
    ("commands_read","Commands","Read",["commands_list","command_elements","command_elements_mark","commands_archived_list"],False),
    ("commands_add","Commands","Add",["commands_create"],False),
    ("commands_edit","Commands","Edit",["commands_update","command_elements_save","commands_archive","commands_unarchive"],False),
    ("commands_delete","Commands","Delete",["commands_delete"],False),
    ("targets_read","Targets","Read",["targets_list","targets_archived_list"],False),
    ("targets_add","Targets","Add",["targets_add"],False),
    ("targets_edit","Targets","Edit",["targets_update","targets_archive","targets_unarchive"],False),
    ("targets_delete","Targets","Delete",["targets_remove"],False),
    ("parameter_read","Parameter","Read",["parameter_list","parameter_match"],False),
    ("parameter_add","Parameter","Add",["parameter_add"],False),
    ("parameter_edit","Parameter","Edit",["parameter_update"],False),
    ("parameter_delete","Parameter","Delete",["parameter_remove"],False),
    ("templates_read","Templates","Read",["ai_prompt_template"],False),
    ("quickrun_read","Quick Run","Read",["quickrun_list"],False),
    ("quickrun_run","Quick Run","Run",["quickrun_run"],True),
    ("chains_read","Action Chains","Read",["chains_list","chains_status","chains_archived_list"],False),
    ("chains_run","Action Chains","Run",["chains_run"],True),
    ("chain_diagrams_read","Chain Diagrams","Read",["chain_get","chain_dry_run","chain_run_status","chain_templates"],False),
    ("chain_diagrams_add","Chain Diagrams","Add",["chain_create"],False),
    ("chain_diagrams_edit","Chain Diagrams","Edit",["chain_update","chains_archive","chains_unarchive"],False),
    ("chain_diagrams_run","Chain Diagrams","Run",["chain_run","chain_run_stop"],True),
    ("tags_read","Tags","Read",["tags_list","tags_items"],False),
    ("tags_edit","Tags","Edit",["tags_set"],False),
    ("recycle_read","Recycle Bin","Read",["recycle_list"],False),
    ("recycle_restore","Recycle Bin","Restore",["recycle_restore"],False),
    ("recycle_delete","Recycle Bin","Delete",["recycle_purge"],False),
    ("settings_read","Settings","Read",["settings_get"],False),
    ("cve_read","CVE Intel","Read",["cve_lookup"],False),
    ("terminal_read","Terminal","Read",["terminal_list_sessions","terminal_read","terminal_run_status"],True),
    ("terminal_run","Terminal","Run",["terminal_run"],True),
    ("terminal_kill","Terminal","Kill",["terminal_kill"],True),
):register_permission(_key,_entity,_action,_tools,_shell)
TERMINAL_APPROVAL_MODES=("ask","allow")
def _coerce_level(v):
    if isinstance(v,bool):return "allow" if v else "deny"
    v=str(v or "").strip().lower()
    return v if v in LEVELS else None
def _clamp_dependencies(merged,adjusted=None):
    for entity,actions in _ENTITY_ACTIONS.items():
        read_key=actions.get("Read")
        if not read_key:continue
        cap=_LEVEL_RANK[merged.get(read_key,"deny")]
        for act,key in actions.items():
            if act!="Read" and _LEVEL_RANK[merged.get(key,"deny")]>cap:
                if adjusted is not None:adjusted.append({"key":key,"entity":entity,"action":act,"requested":merged.get(key,"deny"),"saved":LEVELS[2-cap],"read_level":LEVELS[2-cap]})
                merged[key]=LEVELS[2-cap]
    return merged
def _default_levels():
    return dict(_DEFAULT_LEVELS)
def _merge_levels(stored):
    merged=_default_levels()
    if isinstance(stored,dict):
        for k in merged:
            lvl=_coerce_level(stored.get(k)) if k in stored else None
            if lvl:merged[k]=lvl
    return _clamp_dependencies(merged)
def get_permission_levels():
    try:settings=_known_settings()
    except _settings_file.SettingsUnreadable:return {key:"deny" for key in PERMISSION_TOOL_MAP}
    return _merge_levels(_extensions(settings).get("ai_permissions",{}))
def _merge_permissions(stored):
    return {k:v=="allow" for k,v in _merge_levels(stored).items()}
def get_permissions():
    return {k:v=="allow" for k,v in get_permission_levels().items()}
def set_permission_levels(levels):
    return set_permission_levels_checked(levels)[0]
def set_permission_levels_checked(levels):
    if not isinstance(levels,dict):raise ValueError("levels must be an object")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        merged=_merge_levels(ext.get("ai_permissions",{}))
        for k,v in levels.items():
            if k not in merged:raise ValueError(f"Unknown permission: {k}")
            lvl=_coerce_level(v)
            if not lvl:raise ValueError(f"Level must be one of: {', '.join(LEVELS)}")
            merged[k]=lvl
        adjusted=[]
        merged=_clamp_dependencies(merged,adjusted)
        ext["ai_permissions"]=merged
        d["extensions"]=ext
        _write_settings(d)
        return merged,adjusted
def adjustment_text(adjusted):
    return " ".join(f"{row['entity']} > {row['action']} was saved as {row['saved'].capitalize()}, not {row['requested'].capitalize()}, because {row['entity']} > Read is {row['read_level'].capitalize()} and nothing can be more open than Read. Raise {row['entity']} > Read first." for row in adjusted)
def set_permissions_bulk(keys,enabled):
    lvl=_coerce_level(enabled) or ("allow" if enabled else "deny")
    set_permission_levels({k:lvl for k in keys if k in PERMISSION_TOOL_MAP})
    return get_permissions()
def set_permission(key,enabled):
    if key not in PERMISSION_TOOL_MAP:raise ValueError(f"Unknown permission: {key}")
    return set_permissions_bulk([key],enabled)
def select_all_permissions():
    return set_permissions_bulk([k for k in PERMISSION_TOOL_MAP if k not in _DELETE_PERMISSION_KEYS and k not in _SHELL_PERMISSION_KEYS and k not in _SENSITIVE_PERMISSION_KEYS],True)
def deselect_all_permissions():
    return set_permissions_bulk([k for k in PERMISSION_TOOL_MAP if k not in _DELETE_PERMISSION_KEYS],False)
def assign_all_delete_permissions():
    return set_permissions_bulk(list(_DELETE_PERMISSION_KEYS),True)
def clear_all_delete_permissions():
    return set_permissions_bulk(list(_DELETE_PERMISSION_KEYS),False)
ROLE_PRESETS=[
    {"id":"read_only","label":"Read-only","description":"The AI can look at notes, commands, targets, reports, chains and the rest, but cannot change anything, read hidden secrets or the audit log, or touch the terminal."},
    {"id":"assistant","label":"Assistant","description":"Reads freely. Every add or edit, index notes, links, element marks and archive included, stops for your approval. No deletes, no hidden secrets, no audit log, no shell - reading terminal output asks first."},
    {"id":"full","label":"Full","description":"Reads, adds, edits and archives without asking. Deletes, hidden target secrets, the audit log and running or interrupting commands still ask every time."},
]
def preset_levels(preset_id):
    out={}
    for k,(_entity,action) in PERMISSION_LABELS.items():
        shell=k in _SHELL_PERMISSION_KEYS;delete=k in _DELETE_PERMISSION_KEYS;read=action=="Read"
        if k in _SENSITIVE_PERMISSION_KEYS and preset_id in ("read_only","assistant","full"):
            out[k]="ask" if preset_id=="full" else "deny";continue
        if preset_id=="read_only":lvl="allow" if read and not shell else "deny"
        elif preset_id=="assistant":lvl="deny" if delete or (shell and not read) else ("allow" if read and not shell else "ask")
        elif preset_id=="full":lvl="ask" if delete or (shell and not read) else "allow"
        else:raise ValueError(f"Unknown preset: {preset_id}")
        out[k]=lvl
    return _clamp_dependencies(out)
def current_preset():
    levels=get_permission_levels()
    for p in ROLE_PRESETS:
        if preset_levels(p["id"])==levels:return p["id"]
    return "custom"
def apply_preset(preset_id):
    return set_permission_levels(preset_levels(preset_id))
_session_grants=set()
_grants_lock=threading.Lock()
def client_owner(client=None):
    client=current_client() if client is None else client
    client=client if isinstance(client,dict) else {}
    if client.get("session_id"):return f"{client.get('provider') or ''}:{client.get('session_id')}"
    return str(client.get("id") or "")
def grant_session(key,client=None):
    if key not in PERMISSION_TOOL_MAP:raise ValueError(f"Unknown permission: {key}")
    with _grants_lock:_session_grants.add((key,client_owner(client)))
    return session_grants()
def revoke_session_grant(key=None):
    with _grants_lock:
        if key is None:_session_grants.clear()
        else:_session_grants.difference_update({grant for grant in _session_grants if grant[0]==key})
    return session_grants()
def session_grant_keys():
    levels=get_permission_levels()
    return [key for key in PERMISSION_TOOL_MAP if levels.get(key)=="ask" and key not in _DELETE_PERMISSION_KEYS and key not in _SHELL_PERMISSION_KEYS and key not in _SENSITIVE_PERMISSION_KEYS]
def grant_session_keys(keys,client):
    allowed=set(session_grant_keys())
    chosen=[key for key in keys if key in allowed]
    owner=client_owner(client)
    if not owner:raise ValueError("A session grant needs a client.")
    with _grants_lock:_session_grants.update((key,owner) for key in chosen)
    return chosen
def revoke_client_grants(client):
    owner=client_owner(client)
    with _grants_lock:_session_grants.difference_update({grant for grant in _session_grants if grant[1]==owner})
    return session_grants()
def session_grants():
    with _grants_lock:keys=sorted({key for key,_owner in _session_grants})
    return [{"key":k,"entity":PERMISSION_LABELS[k][0],"action":PERMISSION_LABELS[k][1]} for k in keys if k in PERMISSION_LABELS]
def permission_key(tool_name):
    for key,tools in PERMISSION_TOOL_MAP.items():
        if tool_name in tools:return key
    return None
def tool_decision(tool_name):
    key=permission_key(tool_name)
    if key is None:return "deny"
    lvl=get_permission_levels().get(key,"deny")
    if lvl=="ask":
        with _grants_lock:
            if (key,client_owner()) in _session_grants:return "allow"
    return lvl
AUTO_APPROVE_SETTING="ai_auto_approve"
AUTO_APPROVE_DELETES_SETTING="ai_auto_approve_deletes"
AUTO_APPROVE_CHANGES=("Every AI Roles permission set to Ask runs without the approval card, for the in app chat and for every connected agent.","The terminal and the Quick Run queue run AI commands without asking.","Codex and Claude Code start in Allow all, with no question at the start.","Claude Code also gets its own tools allowed (Bash, Read, Write, Edit, MultiEdit, Glob, Grep, WebFetch, WebSearch, NotebookEdit, TodoWrite), so it stops asking on Windows too. Claude Code has no sandbox on Windows, so its own shell commands then run on this machine as you, and they do not pass the LOYA NG scope guard.","The in app Claude agent writes and edits files inside its workspace folder without asking.")
AUTO_APPROVE_STILL_ASKS=("Deletes (they have their own switch).","Hidden target secrets, the audit log, OSINT data and team chat.","Every scope warning. A blocked scope stays blocked.","Destructive commands, first runs of chains that were not reviewed, and changes that are always shown before they are saved.","Shell and web tools of the in app Claude agent, which do not pass the scope guard.","Anything set to Deny stays denied, and nothing runs while the app is locked.")
def auto_approve_state():
    try:ext=_extensions(_known_settings())
    except _settings_file.SettingsUnreadable:return {"enabled":False,"deletes":False}
    enabled=ext.get(AUTO_APPROVE_SETTING) is True
    return {"enabled":enabled,"deletes":enabled and ext.get(AUTO_APPROVE_DELETES_SETTING) is True}
def auto_approve_enabled():
    return auto_approve_state()["enabled"]
def auto_approve_info():
    return dict(auto_approve_state(),changes=list(AUTO_APPROVE_CHANGES),still_asks=list(AUTO_APPROVE_STILL_ASKS))
def auto_approves(key):
    if key not in PERMISSION_TOOL_MAP or key in _SENSITIVE_PERMISSION_KEYS:return False
    state=auto_approve_state()
    if not state["enabled"]:return False
    return key not in _DELETE_PERMISSION_KEYS or state["deletes"]
def _audit_setting(detail):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event("ai_auto_approve",detail,True)
    except Exception:pass
def set_auto_approve(enabled=None,deletes=None):
    for value in (enabled,deletes):
        if value is not None and not isinstance(value,bool):raise ValueError("The auto approve switches take true or false.")
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        before={"enabled":ext.get(AUTO_APPROVE_SETTING) is True,"deletes":ext.get(AUTO_APPROVE_DELETES_SETTING) is True}
        after=dict(before)
        if enabled is not None:after["enabled"]=enabled
        if deletes is not None:after["deletes"]=deletes
        if not after["enabled"]:after["deletes"]=False
        if deletes and not after["enabled"]:raise ValueError("Turn on Auto approve AI actions first.")
        ext[AUTO_APPROVE_SETTING]=after["enabled"]
        ext[AUTO_APPROVE_DELETES_SETTING]=after["deletes"]
        d["extensions"]=ext
        _write_settings(d)
    if after["enabled"]!=before["enabled"]:_audit_setting("Auto approve AI actions turned "+("on: permissions set to Ask, the terminal queue and the agent CLIs no longer ask" if after["enabled"] else "off: the AI asks again"))
    if after["deletes"]!=before["deletes"]:_audit_setting("Auto approve AI actions: deletes "+("are approved without asking too" if after["deletes"] else "ask again"))
    try:
        from Cores.Services import ext_cli_launch as _cli_launch
        _cli_launch.refresh_claude_settings()
    except Exception:pass
    return auto_approve_info()
def tool_allowed(tool_name):
    return tool_decision(tool_name)=="allow"
def permission_rows():
    levels=get_permission_levels()
    with _grants_lock:grants={key for key,_owner in _session_grants}
    return [{"key":k,"entity":PERMISSION_LABELS[k][0],"action":PERMISSION_LABELS[k][1],"level":levels[k],"enabled":levels[k]=="allow","session_grant":k in grants and levels[k]=="ask","is_delete":k in _DELETE_PERMISSION_KEYS,"is_shell":k in _SHELL_PERMISSION_KEYS,"is_sensitive":k in _SENSITIVE_PERMISSION_KEYS,"tools":list(PERMISSION_TOOL_MAP[k])} for k in PERMISSION_TOOL_MAP]
def roles_state():
    return {"rows":permission_rows(),"preset":current_preset(),"presets":ROLE_PRESETS,"levels":list(LEVELS),"actions":[a for a in ACTION_ORDER if any(l[1]==a for l in PERMISSION_LABELS.values())],"session_grants":session_grants(),"terminal_approval":terminal_approval_mode(),"terminal_approval_saved":saved_terminal_approval_mode(),"auto_approve":auto_approve_info()}
def saved_terminal_approval_mode():
    mode=str(_extensions(_read_settings()).get("ai_terminal_approval","") or "").strip().lower()
    return mode if mode in TERMINAL_APPROVAL_MODES else "ask"
def terminal_approval_mode():
    return "allow" if auto_approve_enabled() else saved_terminal_approval_mode()
def set_terminal_approval_mode(mode):
    mode=str(mode or "").strip().lower()
    if mode not in TERMINAL_APPROVAL_MODES:mode="ask"
    with _settings_lock:
        d=_load_settings()
        ext=_extensions(d)
        ext["ai_terminal_approval"]=mode
        d["extensions"]=ext
        _write_settings(d)
    return mode
# Who is calling the tools right now. Set per MCP request from the caller's bearer token (mcp_local_service), never from a
# client-supplied header, and copied into the worker thread that runs the tool. None means LOYA's own in-app AI.
_CLIENT=contextvars.ContextVar("loya_ai_client",default=None)
_client_reason_hooks=[]
def set_client(client):
    """client: None or {"id","label","provider","session_id"}. Returns a token for reset_client."""
    return _CLIENT.set(dict(client) if isinstance(client,dict) else None)
def reset_client(token):
    try:_CLIENT.reset(token)
    except Exception:pass
def current_client():
    return _CLIENT.get()
def client_label(client=None):
    c=current_client() if client is None else client
    return str((c or {}).get("label") or "LOYA AI")
def register_reason_hook(fn):
    """fn(client) -> the agent's latest stated reason (its last words before the tool call), shown on approval prompts."""
    if fn not in _client_reason_hooks:_client_reason_hooks.append(fn)
def _client_reason(client):
    for fn in list(_client_reason_hooks):
        try:
            r=fn(client)
            if r:return " ".join(str(r).split())[:400]
        except Exception:pass
    return ""
APPROVAL_TIMEOUT=180
_APPROVAL_KEEP=50
_approvals={}
_approvals_lock=threading.Lock()
def _public_approval(rec):
    return {k:rec[k] for k in ("id","tool","key","entity","action","summary","commands","labels","state","created","expires","client","reason") if k in rec}
APPROVAL_COMMAND_MAX=20000
APPROVAL_COMMAND_COUNT=200
_APPROVAL_COMMAND_KEYS=("command","commands","steps","actions")
_APPROVAL_COMMANDS=contextvars.ContextVar("loya_ai_approval_commands",default=())
_APPROVAL_LABELS=contextvars.ContextVar("loya_ai_approval_labels",default=())
APPROVAL_SHOWN_MAX=1_000_000
RUN_TOOLS=frozenset(("terminal_run","quickrun_run","chains_run","chain_run"))
_HIDDEN_CATEGORIES=("Cc","Cf","Zl","Zp","Co","Cs")
def visible(text,keep="\n\t"):
    text=str(text or "")
    if text.isascii() and text.isprintable():return text
    return "".join(char if char in keep or unicodedata.category(char) not in _HIDDEN_CATEGORIES else f"\\u{ord(char):04x}" for char in text)
def shown_texts(shown):
    out=[(visible(label,""),visible(text)) for label,text in shown]
    if sum(len(text) for _label,text in out)>APPROVAL_SHOWN_MAX:raise ValueError(f"This change is longer than {APPROVAL_SHOWN_MAX} characters, so it cannot be shown whole for an approval. Nothing was changed. Make smaller changes, or ask the operator to make this one.")
    return out
def approval_commands(args):
    if not isinstance(args,dict):return []
    found=[]
    for key in _APPROVAL_COMMAND_KEYS:
        value=args.get(key)
        for item in value if isinstance(value,(list,tuple)) else [value]:
            if isinstance(item,str) and item.strip():found.append(item if len(item)<=APPROVAL_COMMAND_MAX else item[:APPROVAL_COMMAND_MAX]+f"\n[{len(item)-APPROVAL_COMMAND_MAX} more characters are not shown]")
    if len(found)>APPROVAL_COMMAND_COUNT:found=found[:APPROVAL_COMMAND_COUNT]+[f"[{len(found)-APPROVAL_COMMAND_COUNT} more commands are not shown]"]
    return found
def request_approval(tool_name,summary="",timeout=None,reason=None,labels=None,commands=None):
    """Block the calling tool thread until the operator answers in the app. Returns approved, approved_session, denied or expired.
    labels=(entity,action) names a request that is not an AI Roles tool (an external agent's own built-in tool); those
    have no permission key, so "Allow for this session" cannot widen anything for them."""
    key=permission_key(tool_name)
    entity,action=PERMISSION_LABELS.get(key,("",""))
    if labels and not key:entity,action=labels
    timeout=APPROVAL_TIMEOUT if timeout is None else timeout
    now=time.time()
    client=current_client()
    if reason is None:reason=_client_reason(client) if client else ""
    try:
        from Cores.Services import terminal_service as _term
        reason=_term.redact_secrets(reason)[0]
    except Exception:pass
    call_id=_CALL.get()
    rec={"id":"apr"+uuid.uuid4().hex[:12],"tool":tool_name,"key":key,"entity":entity,"action":action,"summary":summary,"state":"pending","created":now,"expires":now+timeout,"client":client_label(client),"reason":visible(reason or "",""),"commands":[visible(command) for command in (_APPROVAL_COMMANDS.get() if commands is None else commands)],"labels":list(_APPROVAL_LABELS.get()) if commands is None else [],"_client_id":(client or {}).get("id"),"_client":dict(client) if isinstance(client,dict) else None,"_call_id":call_id,"_event":threading.Event()}
    with _approvals_lock:
        if call_id is not None and call_id in _cancelled_calls:return "denied"
        done=[k for k,v in _approvals.items() if v["state"]!="pending"]
        for k in done[:max(0,len(_approvals)-_APPROVAL_KEEP)]:_approvals.pop(k,None)
        _approvals[rec["id"]]=rec
    rec["_event"].wait(timeout)
    with _approvals_lock:
        if rec["state"]=="pending":rec["state"]="expired"
        return rec["state"]
_CALL=contextvars.ContextVar("loya_ai_call",default=None)
_cancelled_calls=set()
def set_call(call_id):
    return _CALL.set(call_id)
def reset_call(token,call_id=None):
    with _approvals_lock:_cancelled_calls.discard(call_id)
    try:_CALL.reset(token)
    except Exception:pass
def cancel_call_approvals(call_id):
    if not call_id:return 0
    with _approvals_lock:
        _cancelled_calls.add(call_id)
        records=[record for record in _approvals.values() if record["state"]=="pending" and record.get("_call_id")==call_id]
        for record in records:record["state"]="denied"
    for record in records:record["_event"].set()
    return len(records)
def cancel_client_approvals(client_id):
    """Deny every pending request from one client (an external agent that was stopped or killed)."""
    if not client_id:return 0
    with _approvals_lock:
        recs=[r for r in _approvals.values() if r["state"]=="pending" and r.get("_client_id")==client_id]
        for r in recs:r["state"]="denied"
    for r in recs:r["_event"].set()
    try:
        from Cores.Services import terminal_service as _term
        queued=_term.cancel_client_ai_requests(client_id)
    except Exception:queued=0
    return len(recs)+queued
def pending_approvals():
    with _approvals_lock:
        return [_public_approval(r) for r in _approvals.values() if r["state"]=="pending"]
def resolve_approval(approval_id,decision):
    decision=str(decision or "").strip().lower()
    if decision not in ("once","session","deny"):raise ValueError("decision must be once, session or deny")
    with _approvals_lock:
        rec=_approvals.get(str(approval_id or ""))
        if rec is None or rec["state"]!="pending":return False
        rec["state"]={"once":"approved","session":"approved_session","deny":"denied"}[decision]
    if decision=="session" and rec.get("key"):grant_session(rec["key"],rec.get("_client") or {})
    rec["_event"].set()
    return True
_SUMMARY_TYPES=(str,int,float,bool,list,dict,tuple,type(None))
_SECRET_ARG_KEY_RX=__import__("re").compile(r"pass|pwd|secret|token|hash|ntlm|cookie|cred|api[ _-]?key|private[ _-]?key|ssh[ _-]?key|session[ _-]?(id|key)|bearer",__import__("re").I)
def _mask_secret_keys(v):
    """{"Password": "x"} -> {"Password": "[redacted]"} at any depth: target values and similar maps name their secrets by key."""
    if isinstance(v,dict):return {k:("[redacted]" if _SECRET_ARG_KEY_RX.search(str(k)) and isinstance(x,(str,int,float)) and str(x).strip() else _mask_secret_keys(x)) for k,x in v.items()}
    if isinstance(v,list):return [_mask_secret_keys(x) for x in v]
    return v
def summarize_args(args):
    if not isinstance(args,dict):return ""
    parts=[]
    # Approval prompts and the audit log show resolved commands: live-target secret values are masked before anything is cut.
    try:
        from Cores.Services import mcp_local_service as _mcp_local
        secrets=_mcp_local.live_secret_values();mask=lambda t:_mcp_local.mask_live_secrets(t,secrets)
    except Exception:mask=lambda t:t
    for k,v in args.items():
        if k.startswith("_") or not isinstance(v,_SUMMARY_TYPES) or v in ("",None) or v==[] or v=={}:continue
        if isinstance(v,(dict,list)):v=_mask_secret_keys(v)
        text=v if isinstance(v,str) else json.dumps(v,ensure_ascii=False,default=str)
        text=visible(mask(" ".join(str(text).split())),"")
        parts.append(f"{k}={text[:120]+('…' if len(text)>120 else '')}")
    out="; ".join(parts)[:400]
    try:
        from Cores.Services import terminal_service as _term
        out=_term.redact_secrets(out)[0]
    except Exception:pass
    return out
def log_activity(tool_name,outcome,summary="",success=True):
    client=current_client()
    who=""
    if client:who=f"[{client_label(client)}"+(f" session {client.get('session_id')}" if client.get("session_id") else "")+"] "
    try:
        from Cores.Services import security_service as _security
        return _security.log_audit_event("ai_tool",f"{who}{tool_name} - {outcome}"+(f" - {summary}" if summary else ""),success)
    except Exception:
        return None
def activity(limit=50):
    try:
        from Cores.Services import security_service as _security
        rows=_security.list_audit_events(1000)
    except Exception:
        return []
    try:limit=max(1,min(500,int(limit)))
    except Exception:limit=50
    return [r for r in rows if r.get("event")=="ai_tool"][:limit]
class AIPermissionError(PermissionError):pass
def ensure_still_allowed(tool_name,summary=""):
    if common_db.db_locked():
        log_activity(tool_name,"refused - locked after the approval",summary,False)
        raise AIPermissionError("LOYA NG was locked while it waited for the answer, so nothing was done.")
    if tool_decision(tool_name)=="deny":
        log_activity(tool_name,"denied by AI Roles after the approval",summary,False)
        entity,action=PERMISSION_LABELS.get(permission_key(tool_name),("",tool_name))
        raise AIPermissionError(f"AI permission {entity} > {action} was set to Deny meanwhile, so nothing was done.")
def authorize(tool_name,args=None,defer_ask=False,force_ask=False,shown=()):
    """The single server-side gate every AI tool goes through. Raises AIPermissionError when the call may not run.
    Returns 'allow', or 'ask' when defer_ask is set and the caller hands the approval to its own queue (terminal_run)."""
    summary=summarize_args(args)
    lvl=tool_decision(tool_name)
    if force_ask and lvl=="allow":lvl="ask"
    if permission_key(tool_name) is None:
        log_activity(tool_name,"blocked - not covered by AI Roles",summary,False)
        raise AIPermissionError(f"'{tool_name}' is not covered by AI Roles, so it is blocked.")
    entity,action=PERMISSION_LABELS[permission_key(tool_name)]
    if lvl=="deny":
        log_activity(tool_name,"denied by AI Roles",summary,False)
        raise AIPermissionError(f"AI permission {entity} > {action} is set to Deny. The operator can change it in Settings > AI > Roles.")
    if lvl=="ask" and not force_ask and auto_approves(permission_key(tool_name)):
        log_activity(tool_name,"auto approved (Auto approve AI actions is on)"+(", sent to the terminal queue" if defer_ask else ""),summary,True)
        return "allow"
    if lvl=="ask" and not defer_ask:
        texts=shown_texts(shown) if shown else [("" if tool_name in RUN_TOOLS else "Command",text) for text in approval_commands(args)]
        commands_token=_APPROVAL_COMMANDS.set([text for _label,text in texts])
        labels_token=_APPROVAL_LABELS.set([label for label,_text in texts])
        try:outcome=request_approval(tool_name,summary)
        finally:
            _APPROVAL_LABELS.reset(labels_token)
            _APPROVAL_COMMANDS.reset(commands_token)
        if outcome not in ("approved","approved_session"):
            log_activity(tool_name,"declined by the operator" if outcome=="denied" else "approval timed out",summary,False)
            raise AIPermissionError(f"The operator did not approve {entity} > {action} ('{tool_name}')." if outcome=="denied" else f"No one approved {entity} > {action} ('{tool_name}') in time.")
        ensure_still_allowed(tool_name,summary)
        log_activity(tool_name,"approved for this session" if outcome=="approved_session" else "approved once",summary,True)
        return "allow"
    log_activity(tool_name,"allowed" if lvl=="allow" else "sent to the terminal approval queue",summary,True)
    return lvl
