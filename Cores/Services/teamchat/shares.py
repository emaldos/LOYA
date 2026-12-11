import copy,hashlib,json,re
from Cores import html_guard as _html_guard
from Cores.Services.teamchat import messages as _messages
from Cores.Services.teamchat import store as _store
KINDS=("profiles","notes","commands","chains","findings","loot")
KIND_LABELS={"profiles":"profile","notes":"note","commands":"command","chains":"chain","findings":"finding","loot":"Loot item"}
REFS_MAX=5000
JSON_DEPTH_MAX=64
JSON_NODES_MAX=200000
LABEL_MAX=200
SHA_RX=re.compile(r"^[0-9a-f]{64}$")
NOTES_MAX=5000
COMMANDS_MAX=20000
LOOT_MAX=5000
FINDING_HTML_FIELDS=("description","impact","steps","remediation")
LOOT_PREVIEW_FIELDS=("kind","username","source","hash_type")
FORMAT_LOOT="loya-teamchat-loot"
class ShareError(ValueError):pass
def _norm(value):return " ".join(str(value if value is not None else "").replace("\x00","").split())
def label_for(names,kind,total):
    names=[_norm(name) for name in names if _norm(name)]
    if not names:return f"{total} {KIND_LABELS[kind]}{'' if total==1 else 's'}"
    rest=total-1
    return (names[0][:120]+(f" and {rest} more" if rest>0 else ""))[:LABEL_MAX]
def _refs(refs):
    if not isinstance(refs,(list,tuple)) or not refs:raise ShareError("Pick at least one item to share.")
    if len(refs)>REFS_MAX:raise ShareError(f"Share at most {REFS_MAX} items at a time.")
    return list(refs)
def _int_refs(refs):
    out=[]
    for value in _refs(refs):
        if isinstance(value,dict):value=value.get("id")
        try:out.append(int(value))
        except (TypeError,ValueError):raise ShareError("Some of the chosen items are not valid.") from None
    return out
def _profile_store():
    from Cores.Services import targets_service as _targets
    return _targets.Store(_targets.active_profile_id())
def strip_personal(document):
    from Cores.Services import osint_privacy as _privacy
    return _privacy.strip_document(document)
def _profile_payload(refs,include_secrets,include_personal=False):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import transfer as _transfer
    store=_profile_store()
    try:rows=_transfer.export_rows(store,[str(item) for item in _refs(refs)])
    except ValueError as error:raise ShareError(str(error)) from None
    if not rows:raise ShareError("There are no profiles to share.")
    config=_element_config.load()
    plain=_transfer.build_document(rows,config,False)
    document=_transfer.build_document(rows,config,True) if include_secrets else plain
    secret=bool(include_secrets) and _messages.encode({"p":document["profiles"],"e":document["elements"]})!=_messages.encode({"p":plain["profiles"],"e":plain["elements"]})
    if not secret:document=plain
    if not include_personal:document,_removed=strip_personal(document)
    return document,{"profiles":len(document["profiles"])},label_for([item.get("name") for item in document["profiles"]],"profiles",len(document["profiles"])),secret
def _personal_masker():
    from Cores.Services import personal_share as _personal
    return _personal.masker()
def mask_notes(data,masker=None):
    masker=masker or _personal_masker()
    data=copy.deepcopy(data)
    for row in data.get("Notes") if isinstance(data.get("Notes"),list) else []:
        if not isinstance(row,dict):continue
        for key in ("note_name","group_name","tags"):
            if isinstance(row.get(key),str):row[key]=masker.plain(row[key])
        if isinstance(row.get("content"),str):row["content"]=masker.html(row["content"])
    return data
def mask_findings(data,masker=None):
    masker=masker or _personal_masker()
    data=copy.deepcopy(data)
    if isinstance(data.get("entries"),list):data["entries"]=masker.tree(data["entries"])
    return data
def drop_osint_loot(items,loot_ids=()):
    from Cores.Services import personal_share as _personal
    return [item for item in items if not _personal.is_osint_loot(item,loot_ids)]
def _notes_payload(refs,include_personal=False):
    from Cores.Services import notes_service as _notes
    wanted=set(_int_refs(refs))
    rows=[{key:row.get(key,"") for key in ("note_name","group_name","tags","content")} for row in _notes.NotesExport().load() if int(row.get("id") or 0) in wanted]
    if not rows:raise ShareError("There are no notes to share.")
    if not include_personal:rows=mask_notes({"Notes":rows})["Notes"]
    return {"Notes":rows},{"notes":len(rows)},label_for([row["note_name"] for row in rows],"notes",len(rows)),False
def _commands_payload(refs):
    from Cores.Services import commands_service as _commands
    wanted=set(_int_refs(refs))
    fields=("note_name","category","sub_category","command","tags","description","command_type","noise_level")
    rows=[{key:row.get(key,"") for key in fields} for row in _commands.CommandsExport().load() if int(row.get("id") or 0) in wanted]
    if not rows:raise ShareError("There are no commands to share.")
    return {"CommandsNotes":rows},{"commands":len(rows)},label_for([row["note_name"]+": "+row["command"][:60] for row in rows],"commands",len(rows)),False
def _chains_payload(refs):
    from Cores.Services import chain_history as _chains
    bundle=_chains.export_bundle(chain_ids=_int_refs(refs),include_chains=True,include_runs=False)
    chains=bundle.get("chains") if isinstance(bundle,dict) else None
    if not chains:raise ShareError("There are no chains to share.")
    return bundle,{"chains":len(chains)},label_for([item.get("name") for item in chains if isinstance(item,dict)],"chains",len(chains)),False
def _findings_payload(refs,include_personal=False):
    from Cores.Services import report_export as _report_export
    from Cores.Services import report_import as _report_import
    from Cores.Services import reports_service as _reports
    entries=[]
    for library_id in [item.get("uid") or item.get("id") if isinstance(item,dict) else item for item in _refs(refs)]:
        try:entry=_reports.library_get(str(library_id).strip())
        except (ValueError,TypeError):continue
        entries.append({key:entry.get(key) for key in ("title","category","severity","cvss_vector","cvss_score","cwe","owasp","references","description","impact","likelihood","steps","remediation","tags","cves")})
    if not entries:raise ShareError("There are no findings to share.")
    if not include_personal:entries=mask_findings({"entries":entries})["entries"]
    try:assets=_report_import._assets_for(entry.get(key) for entry in entries for key in FINDING_HTML_FIELDS)
    except Exception:assets={}
    return {"format":_report_export.LIBRARY_FORMAT,"version":1,"app":"LOYA NG","entries":entries,"assets":assets},{"findings":len(entries)},label_for([entry["title"] for entry in entries],"findings",len(entries)),False
def _loot_payload(refs,include_personal=False):
    from Cores.Services import loot_service as _loot
    from Cores.Services import personal_share as _personal
    from Cores.Services.sync import payload as _sync_payload
    found=_loot.items_by_ids(_int_refs(refs),reveal=True)
    if not include_personal:
        kept=drop_osint_loot(found,_personal.workspace_terms().loot_ids)
        if found and not kept:raise ShareError("Loot from OSINT is shared only in a room that allows OSINT personal data.")
        found=kept
    items=[{key:item.get(key) for key in _sync_payload.LOOT_FIELDS} for item in found]
    if not items:raise ShareError("There are no Loot items to share.")
    return {"format":FORMAT_LOOT,"version":1,"items":items},{"loot":len(items)},label_for([],"loot",len(items)),True
def build(kind,refs,include_secrets,include_personal=False):
    if kind not in KINDS:raise ShareError("This kind of item cannot be shared.")
    if kind=="profiles":document,counts,label,secret=_profile_payload(refs,include_secrets,include_personal)
    elif kind=="notes":document,counts,label,secret=_notes_payload(refs,include_personal)
    elif kind=="commands":document,counts,label,secret=_commands_payload(refs)
    elif kind=="chains":document,counts,label,secret=_chains_payload(refs)
    elif kind=="findings":document,counts,label,secret=_findings_payload(refs,include_personal)
    else:
        if not include_secrets:raise ShareError("Loot is shared only when you and every member allowed Loot and secrets here.")
        document,counts,label,secret=_loot_payload(refs,include_personal)
    payload=_messages.encode(document)
    if len(payload)>_messages.limit("SHARE_BYTES_MAX"):raise ShareError(f"A share can hold at most {_messages.limit('SHARE_BYTES_MAX')//(1024*1024)} MB. Pick fewer items.")
    return {"payload":payload,"counts":counts,"label":label,"secret":bool(secret),"size":len(payload),"sha256":hashlib.sha256(payload).hexdigest()}
def offer_body(uid,room_uid,kind,built,sent_at):return {"uid":uid,"room":room_uid,"kind":kind,"label":built["label"],"counts":built["counts"],"size":built["size"],"sha256":built["sha256"],"secret":built["secret"],"sent_at":sent_at}
def check_offer(data):
    uid=_messages.uid_field(data,"uid")
    room=_messages.text_field(data,"room",64)
    kind=_messages.text_field(data,"kind",16)
    if kind not in KINDS:raise _messages.Malformed("kind")
    label=_norm(_messages.text_field(data,"label",LABEL_MAX*2))[:LABEL_MAX]
    counts=data.get("counts")
    if not isinstance(counts,dict) or len(counts)>len(KINDS):raise _messages.Malformed("counts")
    clean={}
    for key,value in counts.items():
        if key not in KINDS or isinstance(value,bool) or not isinstance(value,int) or value<0 or value>10**6:raise _messages.Malformed("counts")
        clean[key]=value
    size=_messages.int_field(data,"size",1,_messages.limit("SHARE_BYTES_MAX"))
    sha256=_messages.text_field(data,"sha256",64)
    if not SHA_RX.match(sha256):raise _messages.Malformed("sha256")
    secret=data.get("secret")
    if not isinstance(secret,bool):raise _messages.Malformed("secret")
    if kind=="loot" and not secret:raise _messages.Malformed("secret")
    sent_at=_messages.text_field(data,"sent_at",40,False) or _store.now()
    return {"uid":uid,"room":room,"kind":kind,"label":label,"counts":clean,"size":size,"sha256":sha256,"secret":secret,"sent_at":sent_at}
def measure(value):
    stack=[(value,1)];nodes=0
    while stack:
        item,depth=stack.pop()
        nodes+=1
        if depth>JSON_DEPTH_MAX:raise ShareError("The shared data is nested too deeply.")
        if nodes>JSON_NODES_MAX:raise ShareError("The shared data holds too many entries.")
        if isinstance(item,dict):stack.extend((child,depth+1) for child in item.values())
        elif isinstance(item,list):stack.extend((child,depth+1) for child in item)
    return nodes
def verify_payload(share,payload):
    payload=bytes(payload or b"")
    if len(payload)!=int(share["size"]) or len(payload)>_messages.limit("SHARE_BYTES_MAX"):raise ShareError("The shared data does not have the announced size.")
    if hashlib.sha256(payload).hexdigest()!=share["sha256"]:raise ShareError("The shared data does not match its checksum.")
    return payload
def parse(share,payload,allow_personal=False):
    payload=verify_payload(share,payload)
    try:data=json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError,ValueError,RecursionError):raise ShareError("The shared data is not valid.") from None
    measure(data)
    kind=share["kind"]
    if kind in ("profiles","chains","findings","loot") and not isinstance(data,dict):raise ShareError("The shared data is not valid.")
    if kind=="notes":
        if not isinstance(data,dict) or not isinstance(data.get("Notes"),list) or len(data["Notes"])>NOTES_MAX:raise ShareError("The shared notes are not valid.")
    if kind=="commands":
        if not isinstance(data,dict) or not isinstance(data.get("CommandsNotes"),list) or len(data["CommandsNotes"])>COMMANDS_MAX:raise ShareError("The shared commands are not valid.")
    if kind=="loot":
        items=data.get("items")
        if data.get("format")!=FORMAT_LOOT or not isinstance(items,list) or len(items)>LOOT_MAX:raise ShareError("The shared Loot is not valid.")
    if kind=="profiles" and not share["secret"]:data=strip_profile_secrets(data)
    if kind=="profiles" and not allow_personal:data,_removed=strip_personal(data)
    if kind=="notes" and not allow_personal:data=mask_notes(data)
    if kind=="findings" and not allow_personal:data=mask_findings(data)
    if kind=="loot" and not allow_personal:data=dict(data,items=drop_osint_loot([item for item in data["items"] if isinstance(item,dict)]))
    if kind=="loot" and not share["secret"]:raise ShareError("Loot needs both sides to allow Loot and secrets.")
    return data
def strip_profile_secrets(document):
    from Cores.Services.profiles import element_config as _element_config
    config=_element_config.load()
    document=copy.deepcopy(document)
    for item in document.get("profiles") if isinstance(document.get("profiles"),list) else []:
        profile=item.get("profile") if isinstance(item,dict) else None
        values=profile.get("element_values") if isinstance(profile,dict) else None
        if not isinstance(values,dict):continue
        for key in [key for key in values if (_element_config.element_from(config,key) or {}).get("secret")]:values.pop(key,None)
    for entry in document.get("elements") if isinstance(document.get("elements"),list) else []:
        if isinstance(entry,dict) and (_element_config.element_from(config,entry.get("name")) or {}).get("secret"):entry["choices"]=[]
    return document
def sanitize_notes(data):
    from Cores.Services import notes_service as _notes
    data=copy.deepcopy(data)
    for row in data.get("Notes") or []:
        if isinstance(row,dict):row["content"]=_notes.sanitize_note_html(_html_guard.defuse_markup_declarations(str(row.get("content") or "")))
    return data
def sanitize_findings(data):
    from Cores.Services import reports_service as _reports
    data=copy.deepcopy(data)
    for entry in data.get("entries") if isinstance(data.get("entries"),list) else []:
        if not isinstance(entry,dict):continue
        for key in FINDING_HTML_FIELDS:
            if key in entry:entry[key]=_reports.sanitize_html(_html_guard.defuse_markup_declarations(str(entry.get(key) or "")))
    return data
def _findings_checked(data):
    from Cores.Services import report_import as _report_import
    if _report_import.classify(data)!="library":raise ShareError("Only findings library entries can be shared.")
    return sanitize_findings(data)
def _loot_items(data):
    out=[]
    for item in data.get("items") or []:
        if not isinstance(item,dict):continue
        out.append({key:item.get(key) for key in ("kind","username","secret","hash_type","hashcat_mode","note","verified")})
    return out
def preview(share,payload,sender_label,allow_personal=False):
    data=parse(share,payload,allow_personal)
    kind=share["kind"]
    if kind=="profiles":
        from Cores.Services.profiles import transfer as _transfer
        parsed=_transfer.parse_text(json.dumps(data,ensure_ascii=False))
        return {"kind":kind,"plan":_transfer.preview_parsed(parsed,_profile_store(),label=f"Team chat: {sender_label}")}
    if kind=="notes":
        from Cores.Services import notes_service as _notes
        exporter=_notes.NotesExport()
        incoming=exporter.from_data(sanitize_notes(data))
        return {"kind":kind,"plan":exporter.build_plan(incoming,exporter.load())}
    if kind=="commands":
        from Cores.Services import commands_service as _commands
        exporter=_commands.CommandsExport()
        incoming=exporter.from_data(data)
        return {"kind":kind,"plan":exporter.build_plan(incoming,exporter.load())}
    if kind=="chains":
        from Cores.Services import chain_history as _chains
        return {"kind":kind,"plan":_chains.preview(data)}
    if kind=="findings":
        from Cores.Services import report_import as _report_import
        from Cores.Services import reports_service as _reports
        data=_findings_checked(data)
        have=_report_import._library_existing(_reports)
        entries=[{"title":_norm(entry.get("title"))[:300],"severity":_norm(entry.get("severity")),"category":_norm(entry.get("category"))[:80],"exists":_norm(entry.get("title")).lower() in have} for entry in data.get("entries") or [] if isinstance(entry,dict) and _norm(entry.get("title"))]
        return {"kind":kind,"plan":{"entries":entries,"new":sum(1 for entry in entries if not entry["exists"]),"dups":sum(1 for entry in entries if entry["exists"])}}
    items=_loot_items(data)
    return {"kind":kind,"plan":{"items":[{key:_norm(item.get(key))[:200] for key in LOOT_PREVIEW_FIELDS} for item in items],"count":len(items)}}
def apply(share,payload,decisions,sender_label,allow_personal=False):
    data=parse(share,payload,allow_personal)
    kind=share["kind"]
    decisions=decisions if isinstance(decisions,dict) else {}
    if kind=="profiles":
        from Cores.Services.profiles import transfer as _transfer
        store=_profile_store()
        parsed=_transfer.parse_text(json.dumps(data,ensure_ascii=False))
        plan=_transfer.preview_parsed(parsed,store,label=f"Team chat: {sender_label}")
        result=_transfer.apply(plan["plan_id"],decisions,store)
        return {key:result[key] for key in ("added","merged","replaced","copied","skipped","elements_added","secrets_kept","warnings","profiles")}
    if kind=="notes":
        from Cores.Services import notes_service as _notes
        exporter=_notes.NotesExport()
        plan=exporter.build_plan(exporter.from_data(sanitize_notes(data)),exporter.load())
        return exporter.apply_plan(plan,_index_decisions(decisions))
    if kind=="commands":
        from Cores.Services import commands_service as _commands
        exporter=_commands.CommandsExport()
        plan=exporter.build_plan(exporter.from_data(data),exporter.load())
        return exporter.apply_plan(plan,_index_decisions(decisions))
    if kind=="chains":
        from Cores.Services import chain_history as _chains
        options={key:decisions[key] for key in ("chains","runs","import_chains","import_runs") if key in decisions}
        return _chains.import_bundle(data,options,origin="teamchat")
    if kind=="findings":
        from Cores.Services import report_import as _report_import
        return _report_import.import_library(_findings_checked(data))
    from Cores.Services import loot_service as _loot
    items=_loot_items(data)
    if not items:raise ShareError("There are no Loot items in this share.")
    return _loot.add_bulk(items,source="teamchat")
def _index_decisions(decisions):
    out={}
    for key,value in decisions.items():
        try:out[int(key)]=str(value)
        except (TypeError,ValueError):continue
    return out
