import base64,threading
from Cores import common_db
from Cores.Services.plugins import content as _content
from Cores.Services.plugins import manifest as _manifest
from Cores.Services.plugins import registry as _registry
from Cores.Services.plugins import store as _store
from Cores.Services.plugins.manifest import PluginError,clean,text
UNTRUSTED_MESSAGE="This plugin is signed with a key you have not trusted. Check the fingerprint with the author over another channel, then trust the key to install it."
CODE_NOT_YET="Code plugins (parsers and chain nodes) are not available yet: LOYA NG cannot yet confine plugin code tightly enough. Data plugins (finding packs, checklists, report themes and chain packs) work."
CHAINS_KEPT_NOTE="Chains this plugin imported stay in the Chains page as your own chains, and each still needs your review before it runs. Delete them there if you do not want them."
PREVIEW_ITEMS_MAX=50
_operation_lock=threading.RLock()
def _guard():
    if common_db.db_locked():raise PluginError(common_db.LOCKED_MESSAGE)
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service
        security_service.log_audit_event(event,str(detail)[:1000],success)
    except Exception:pass
def _reports():
    from Cores.Services import reports_service
    return reports_service
def _app_version():
    try:
        from Cores.Update import update_service
        return text(update_service.get_app_version())
    except Exception:return ""
def _compatible(manifest):
    minimum=_manifest.version_tuple(manifest["min_loya_version"])
    current=_manifest.version_tuple(_app_version())
    return minimum is None or current is None or current>=minimum
def _trusted(state):return {key["fingerprint"] for key in state["trusted_keys"]}
def permission_view(permissions):return [{"id":item,"text":_manifest.PERMISSIONS[item],"code":item in _manifest.CODE_PERMISSIONS} for item in permissions]
def _manifest_view(manifest):
    return {"id":manifest["id"],"name":manifest["name"],"version":manifest["version"],"author":manifest["author"],"description":manifest["description"],"min_loya_version":manifest["min_loya_version"],"kinds":[{"id":kind,"label":_manifest.KIND_LABELS[kind],"code":kind in _manifest.CODE_KINDS} for kind in manifest["kinds"]],"permissions":permission_view(manifest["permissions"]),"code":any(kind in _manifest.CODE_KINDS for kind in manifest["kinds"])}
def _content_view(validated):
    content=validated["content"];out={}
    if "finding_pack" in content:out["finding_pack"]=[{"id":item["id"],"title":item["title"],"severity":item["severity"],"category":item["category"]} for item in content["finding_pack"][:PREVIEW_ITEMS_MAX]]
    if "checklist" in content:out["checklist"]=[{"id":item["id"],"name":item["name"],"task_count":item["task_count"]} for item in content["checklist"][:PREVIEW_ITEMS_MAX]]
    if "report_theme" in content:out["report_theme"]=[{"id":item["local_id"],"name":item["name"],"accent":item["accent"]} for item in content["report_theme"][:PREVIEW_ITEMS_MAX]]
    if "chain_pack" in content:out["chain_pack"]=[{"name":item["name"],"nodes":item["nodes"],"scripts":item["scripts"]} for item in content["chain_pack"][:PREVIEW_ITEMS_MAX]]
    return {"items":out,"counts":dict(validated["counts"])}
def _install_problem(manifest,key,installed):
    if installed is None:return ""
    if installed["fingerprint"]!=key["fingerprint"]:return "A plugin with the id %s is already installed and was signed with another key. Remove it first if you really want this one."%manifest["id"]
    new=_manifest.version_tuple(manifest["version"]);old=_manifest.version_tuple(installed["version"])
    if old and new and new<old:return "Version %s of this plugin is installed, which is newer. Remove it first to go back to %s."%(installed["version"],manifest["version"])
    if old and new and new==old:return "Version %s of this plugin is already installed."%manifest["version"]
    return ""
def inspect(files):
    _guard()
    state=_store.load_state()
    checked=_manifest.verify(files,_trusted(state))
    manifest=checked["manifest"]
    installed=state["plugins"].get(manifest["id"])
    view=dict(_manifest_view(manifest),key=dict(checked["key"]),digest=checked["digest"],app_version=_app_version(),compatible=_compatible(manifest),installed=({"version":installed["version"],"enabled":installed["enabled"],"same_key":installed["fingerprint"]==checked["key"]["fingerprint"]} if installed else None),content={"items":{},"counts":{}},tests=[])
    problems=[]
    if view["code"]:problems.append(CODE_NOT_YET)
    else:
        try:
            validated=_content.validate(checked)
            view["content"]=_content_view(validated);view["tests"]=validated["tests"]
        except PluginError as error:problems.append(str(error))
    if not view["compatible"]:problems.append("This plugin needs LOYA NG %s or newer."%manifest["min_loya_version"])
    problem=_install_problem(manifest,checked["key"],installed)
    if problem:problems.append(problem)
    view["problems"]=problems
    view["needs_trust"]=not checked["key"]["trusted"]
    view["installable"]=not problems
    return view
def preview_path(path):
    files=_manifest.read_package(path)
    view=inspect(files)
    _audit("plugin_preview","%s %s: key %s %s, %s"%(view["id"],view["version"],view["key"]["fingerprint_text"],"trusted" if view["key"]["trusted"] else "not trusted","installable" if view["installable"] else "refused: "+"; ".join(view["problems"])[:300]))
    return view,files
def _plugin_view(plugin_id,entry,state):
    view={"id":plugin_id,"enabled":entry["enabled"],"version":entry["version"],"installed_at":entry["installed_at"],"enabled_at":entry["enabled_at"],"fingerprint":entry["fingerprint"],"fingerprint_text":_manifest.fingerprint_text(entry["fingerprint"]),"chains_imported":len(entry["applied"]["chains"]),"findings_added":len(entry["applied"]["findings"]),"status":"ok","problem":""}
    try:
        checked=_manifest.verify(_store.read_installed(plugin_id),_trusted(state))
        view.update(_manifest_view(checked["manifest"]))
        if checked["manifest"]["id"]!=plugin_id or checked["key"]["fingerprint"]!=entry["fingerprint"]:raise PluginError("The installed files do not belong to this plugin.")
        if not checked["key"]["trusted"]:raise PluginError("The key that signed this plugin is no longer trusted.")
    except (ValueError,OSError) as error:
        view.update(status="problem",problem=str(error))
        view.setdefault("name",plugin_id);view.setdefault("kinds",[]);view.setdefault("permissions",[]);view.setdefault("code",False)
    return view
def _checked_installed(plugin_id,entry,state):
    checked=_manifest.verify(_store.read_installed(plugin_id),_trusted(state))
    if checked["manifest"]["id"]!=plugin_id or checked["key"]["fingerprint"]!=entry["fingerprint"]:raise PluginError("The installed files of %s do not match what was installed. Remove the plugin and install it again."%plugin_id)
    if not checked["key"]["trusted"]:raise PluginError("The key that signed %s is no longer trusted. Trust it again to turn the plugin on."%plugin_id)
    return checked
def install(files,options=None):
    options=options if isinstance(options,dict) else {}
    with _operation_lock:
        _guard()
        state=_store.load_state()
        checked=_manifest.verify(files,_trusted(state))
        manifest=checked["manifest"];key=checked["key"]
        if text(options.get("digest"))!=checked["digest"]:raise PluginError("Preview the plugin before you install it.")
        if not key["trusted"]:
            _audit("plugin_install","refused %s %s: key %s is not trusted"%(manifest["id"],manifest["version"],key["fingerprint_text"]),False)
            raise PluginError(UNTRUSTED_MESSAGE+" Fingerprint: "+key["fingerprint_text"])
        installed=state["plugins"].get(manifest["id"])
        problem=CODE_NOT_YET if any(kind in _manifest.CODE_KINDS for kind in manifest["kinds"]) else (_install_problem(manifest,key,installed) or ("" if _compatible(manifest) else "This plugin needs LOYA NG %s or newer."%manifest["min_loya_version"]))
        if not problem:
            try:_content.validate(checked)
            except PluginError as error:problem=str(error)
        if problem:
            _audit("plugin_install","refused %s %s: %s"%(manifest["id"],manifest["version"],problem),False)
            raise PluginError(problem)
        notes=_deactivate(manifest["id"],installed) if installed and installed["enabled"] else []
        _store.write_installed(manifest["id"],checked["files"])
        record={"enabled":False,"version":manifest["version"],"fingerprint":key["fingerprint"],"installed_at":_store.now(),"enabled_at":"","permissions":list(manifest["permissions"]),"applied":{"findings":[],"chains":[]}}
        def mutate(state):state["plugins"][manifest["id"]]=record
        _store.change_state(mutate)
        _registry.forget()
        _audit("plugin_install","%s %s %s by %s, key %s, kinds %s, permissions %s, installed turned off"%(manifest["id"],manifest["version"],"upgraded" if installed else "installed",manifest["author"] or "unknown author",key["fingerprint_text"],",".join(manifest["kinds"]),",".join(manifest["permissions"])))
        return {"ok":True,"plugin":_plugin_view(manifest["id"],record,_store.load_state()),"notes":notes}
def _activate(plugin_id,checked,validated):
    applied={"findings":[],"chains":[]}
    content=validated["content"]
    try:
        for item in content.get("finding_pack") or []:
            saved=_reports().library_save(dict(item["entry"]))
            applied["findings"].append(saved["uid"])
        if "chain_pack" in content:
            from Cores.Services import chain_history
            result=chain_history.import_bundle(bytes(checked["files"][_manifest.KIND_FILES["chain_pack"]]),{"chains":"skip","import_runs":False},origin="plugin "+plugin_id)
            applied["chains"]=[{"playbook_id":int(item["playbook_id"]),"name":text(item["name"])} for item in result["chains"]["created"]]
    except Exception:
        _remove_findings(applied["findings"])
        raise
    return applied
def _remove_findings(uids):
    removed=0
    for uid in uids:
        try:
            _reports().library_delete(uid);removed+=1
        except ValueError:continue
    return removed
def _deactivate(plugin_id,entry):
    notes=[]
    removed=_remove_findings(entry["applied"]["findings"]) if entry else 0
    if removed:notes.append("%d finding template(s) of this plugin were taken out of the Findings Library. Findings already in reports stay."%removed)
    if entry and entry["applied"]["chains"]:notes.append(CHAINS_KEPT_NOTE)
    return notes
def _entry(state,plugin_id):
    entry=state["plugins"].get(text(plugin_id))
    if entry is None:raise PluginError("Plugin not found.")
    return entry
def _accepted(value):
    if not isinstance(value,(list,tuple)):return None
    return sorted({text(item) for item in value if text(item)})
def enable(plugin_id,accepted_permissions=None):
    plugin_id=text(plugin_id)
    with _operation_lock:
        _guard()
        state=_store.load_state()
        entry=_entry(state,plugin_id)
        if entry["enabled"]:return {"ok":True,"plugin":_plugin_view(plugin_id,entry,state),"notes":[]}
        try:
            checked=_checked_installed(plugin_id,entry,state)
            manifest=checked["manifest"]
            if any(kind in _manifest.CODE_KINDS for kind in manifest["kinds"]):raise PluginError(CODE_NOT_YET)
            if _accepted(accepted_permissions)!=sorted(manifest["permissions"]):raise PluginError("Allow the permissions this plugin asks for before you turn it on: "+", ".join(manifest["permissions"])+".")
            if not _compatible(manifest):raise PluginError("This plugin needs LOYA NG %s or newer."%manifest["min_loya_version"])
            validated=_content.validate(checked)
        except PluginError as error:
            _audit("plugin_enable","refused %s: %s"%(plugin_id,error),False)
            raise
        applied=_activate(plugin_id,checked,validated)
        def mutate(state):
            current=state["plugins"].get(plugin_id)
            if current is not None:current.update(enabled=True,enabled_at=_store.now(),applied=applied,permissions=list(manifest["permissions"]))
        try:_store.change_state(mutate)
        except Exception:
            _remove_findings(applied["findings"])
            raise
        _registry.forget()
        _audit("plugin_enable","%s %s turned on, permissions allowed: %s, %d finding template(s), %d chain(s) imported as needs review"%(plugin_id,manifest["version"],",".join(manifest["permissions"]),len(applied["findings"]),len(applied["chains"])))
        state=_store.load_state()
        return {"ok":True,"plugin":_plugin_view(plugin_id,_entry(state,plugin_id),state),"notes":[]}
def _turn_off(plugin_id,entry):
    notes=_deactivate(plugin_id,entry)
    def mutate(state):
        current=state["plugins"].get(plugin_id)
        if current is not None:current.update(enabled=False,enabled_at="",applied={"findings":[],"chains":[]})
    _store.change_state(mutate)
    _registry.forget()
    return notes
def disable(plugin_id):
    plugin_id=text(plugin_id)
    with _operation_lock:
        _guard()
        state=_store.load_state()
        entry=_entry(state,plugin_id)
        if not entry["enabled"]:return {"ok":True,"plugin":_plugin_view(plugin_id,entry,state),"notes":[]}
        notes=_turn_off(plugin_id,entry)
        _audit("plugin_disable","%s %s turned off"%(plugin_id,entry["version"]))
        state=_store.load_state()
        return {"ok":True,"plugin":_plugin_view(plugin_id,_entry(state,plugin_id),state),"notes":notes}
def remove(plugin_id):
    plugin_id=text(plugin_id)
    with _operation_lock:
        _guard()
        state=_store.load_state()
        entry=_entry(state,plugin_id)
        notes=_deactivate(plugin_id,entry) if entry["enabled"] else []
        _store.delete_installed(plugin_id)
        def mutate(state):state["plugins"].pop(plugin_id,None)
        _store.change_state(mutate)
        _registry.forget()
        _audit("plugin_remove","%s %s removed"%(plugin_id,entry["version"]))
        return {"ok":True,"id":plugin_id,"notes":notes}
def _fingerprint(value):return "".join(text(value).lower().split())
def trust_key(public_key,fingerprint,label=""):
    with _operation_lock:
        _guard()
        try:raw=base64.b64decode(text(public_key),validate=True)
        except Exception:raw=b""
        if len(raw)!=32:raise PluginError("This is not an Ed25519 public key.")
        actual=_manifest.fingerprint_of(raw)
        if _fingerprint(fingerprint)!=actual:
            _audit("plugin_key_trust","refused: the confirmed fingerprint does not match key "+_manifest.fingerprint_text(actual),False)
            raise PluginError("The fingerprint you confirmed does not match this key. Nothing was trusted.")
        entry={"public_key":base64.b64encode(raw).decode("ascii"),"fingerprint":actual,"label":clean(label,_store.KEY_LABEL_MAX),"added_at":_store.now()}
        def mutate(state):
            if any(key["fingerprint"]==actual for key in state["trusted_keys"]):return False
            if len(state["trusted_keys"])>=_store.KEYS_MAX:raise PluginError("You trust %d keys already. Remove one first."%_store.KEYS_MAX)
            state["trusted_keys"].append(entry);return True
        added=_store.change_state(mutate)
        _registry.forget()
        if added:_audit("plugin_key_trust","trusted plugin signing key %s%s"%(_manifest.fingerprint_text(actual),(" ("+entry["label"]+")") if entry["label"] else ""))
        return {"ok":True,"added":bool(added),"fingerprint":actual,"fingerprint_text":_manifest.fingerprint_text(actual)}
def untrust_key(fingerprint):
    wanted=_fingerprint(fingerprint)
    with _operation_lock:
        _guard()
        state=_store.load_state()
        if not any(key["fingerprint"]==wanted for key in state["trusted_keys"]):raise PluginError("This key is not trusted.")
        turned_off=[]
        for plugin_id,entry in state["plugins"].items():
            if entry["enabled"] and entry["fingerprint"]==wanted:
                _turn_off(plugin_id,entry);turned_off.append(plugin_id)
        def mutate(state):state["trusted_keys"]=[key for key in state["trusted_keys"] if key["fingerprint"]!=wanted]
        _store.change_state(mutate)
        _registry.forget()
        _audit("plugin_key_untrust","stopped trusting plugin signing key %s, plugins turned off: %s"%(_manifest.fingerprint_text(wanted),",".join(turned_off) or "none"))
        return {"ok":True,"turned_off":turned_off}
def overview():
    _guard()
    state=_store.load_state()
    plugins=[_plugin_view(plugin_id,entry,state) for plugin_id,entry in sorted(state["plugins"].items())]
    keys=[dict(key,fingerprint_text=_manifest.fingerprint_text(key["fingerprint"]),plugins=[plugin_id for plugin_id,entry in sorted(state["plugins"].items()) if entry["fingerprint"]==key["fingerprint"]]) for key in state["trusted_keys"]]
    return {"plugins":plugins,"keys":keys,"permissions":permission_view(list(_manifest.PERMISSIONS)),"kinds":[{"id":kind,"label":_manifest.KIND_LABELS[kind],"code":kind in _manifest.CODE_KINDS,"available":kind in _manifest.DATA_KINDS} for kind in _manifest.KINDS],"code_note":CODE_NOT_YET,"extension":_manifest.EXTENSION}
def read_only_listing():
    _guard()
    state=_store.load_state()
    out=[]
    for plugin_id,entry in sorted(state["plugins"].items()):
        view=_plugin_view(plugin_id,entry,state)
        out.append({"id":view["id"],"name":view["name"],"version":view["version"],"author":view.get("author",""),"description":view.get("description",""),"kinds":[kind["id"] for kind in view["kinds"]],"permissions":[permission["id"] for permission in view["permissions"]],"enabled":view["enabled"],"status":view["status"],"problem":view["problem"],"key_fingerprint":view["fingerprint_text"]})
    return {"plugins":out,"count":len(out),"enabled":sum(1 for item in out if item["enabled"]),"note":"Read only. Plugins are installed, turned on and removed by the operator in Settings > Plugins."}
