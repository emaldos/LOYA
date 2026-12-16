import base64,copy,hashlib,io,json,os,re,threading,zipfile,zlib
from datetime import datetime,timezone
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from Cores import elements as _elements
from Cores.Services import chain_history as _history
from Cores.Services import evidence_manifest as _signing
from Cores.Services import flow_service as _flows
FORMAT="loya-chain-pack"
FORMAT_VERSION=1
EXTENSION="loyapack"
MANIFEST_NAME="manifest.json"
SIGNATURE_NAME="manifest.sig"
CHAINS_NAME="chains.json"
TOOLS_NAME="tools.json"
ELEMENTS_NAME="elements.json"
CONTENT_NAMES=(CHAINS_NAME,TOOLS_NAME,ELEMENTS_NAME)
ALLOWED_NAMES=(MANIFEST_NAME,SIGNATURE_NAME)+CONTENT_NAMES
PACK_MAX_BYTES=16*1024*1024
ENTRY_MAX_BYTES=32*1024*1024
TOTAL_MAX_BYTES=64*1024*1024
ENTRIES_MAX=8
RATIO_MAX=200
CHAINS_MAX=200
TOOLS_MAX=200
ELEMENTS_MAX=200
NAME_MAX=120
AUTHOR_MAX=120
TOOL_DROPPED_KEYS=("favorite","hotkey","revision","updated_at","created_at","working_dir")
TOOL_COMPARE_SKIPPED=("id","alias","source","schema")+TOOL_DROPPED_KEYS
ELEMENT_KEYS=("value_type","multi","multi_mode","separator","choices","default_choice","feeds","port_statuses","collect_choices")
UNKNOWN_KEY_MESSAGE="This pack was signed with a key this install does not know. Check the fingerprint with the author over another channel before you import it."
_CONTROL_RE=re.compile(r"[\x00-\x1f\x7f]")
_pending_lock=threading.Lock()
class PackError(ValueError):pass
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _clean(value,limit):return _CONTROL_RE.sub(" ",_text(value))[:limit].strip()
def _now():return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service
        security_service.log_audit_event(event,str(detail)[:1000],success)
    except Exception:pass
def _tool_store():
    from Cores.Services.tools import store
    return store
def _tool_model():
    from Cores.Services.tools import model
    return model
def _tool_launch():
    from Cores.Services.tools import launch
    return launch
def _element_config():
    from Cores.Services.profiles import element_config
    return element_config
def _sha256(data):return hashlib.sha256(data).hexdigest()
def _json_bytes(value):return (json.dumps(value,ensure_ascii=False,indent=1,sort_keys=True)+"\n").encode("utf-8")
def _ids(chain_ids):
    out=[]
    for value in chain_ids if isinstance(chain_ids,(list,tuple)) else [chain_ids]:
        try:number=int(value)
        except (TypeError,ValueError):continue
        if number not in out:out.append(number)
    return out
def _with_subchains(chain_ids):
    ordered=[];queue=list(chain_ids)
    while queue and len(ordered)<CHAINS_MAX:
        playbook_id=queue.pop(0)
        if playbook_id in ordered:continue
        try:graph=_flows._load(playbook_id)["graph"]
        except ValueError:continue
        ordered.append(playbook_id)
        for node in graph.get("nodes") or []:
            if node.get("type")!="subchain":continue
            child=(node.get("config") or {}).get("playbook_id")
            try:child=int(child)
            except (TypeError,ValueError):continue
            if child not in ordered:queue.append(child)
    return ordered
def _strings(value,depth=0):
    if depth>8:return
    if isinstance(value,str):yield value
    elif isinstance(value,dict):
        for item in value.values():yield from _strings(item,depth+1)
    elif isinstance(value,list):
        for item in value:yield from _strings(item,depth+1)
def _graph_texts(graph):
    for node in graph.get("nodes") or []:yield from _strings(node.get("config") or {})
def _aliases_in(graph):
    found=[]
    for text in _graph_texts(graph):
        for line in text.splitlines():
            match=_tool_launch().AT_LINE_RX.match(line)
            if match and not line.lstrip().startswith("@@") and match.group(1).lower() not in found:found.append(match.group(1).lower())
    return found
def _element_names_in(graph):
    found=[]
    for text in _graph_texts(graph):
        try:names=_elements.names(text)
        except Exception:names=[]
        for name in names:
            if name.lower() not in [item.lower() for item in found]:found.append(name)
    return found
def _pack_tools(aliases):
    library=_tool_store().load()
    out=[]
    for record in library.get("tools") or []:
        if record.get("source") not in ("user","detected"):continue
        if str(record.get("alias") or "").lower() not in aliases:continue
        out.append({key:copy.deepcopy(value) for key,value in record.items() if key not in TOOL_DROPPED_KEYS})
    return out[:TOOLS_MAX]
def _element_settings(definition):
    settings={key:copy.deepcopy(definition.get(key)) for key in ELEMENT_KEYS}
    if definition.get("value_type")=="secret":settings["choices"]=[];settings["default_choice"]=""
    settings["choices"]=[{"value":choice.get("value"),"label":choice.get("label","")} if isinstance(choice,dict) else choice for choice in settings.get("choices") or []]
    return settings
def _pack_elements(names):
    known=_element_config().load()["elements"]
    out=[]
    for name in names:
        definition=known.get(name.lower())
        if definition is None or definition.get("builtin_id"):continue
        out.append(dict(_element_settings(definition),name=definition["name"]))
    return out[:ELEMENTS_MAX]
def build(chain_ids,name="",author=""):
    wanted=_ids(chain_ids)
    if not wanted:raise PackError("Pick the chains to put in the pack.")
    ordered=_with_subchains(wanted)
    if not ordered:raise PackError("None of the picked chains exist.")
    bundle=_history.export_bundle(ordered,include_chains=True,include_runs=False)
    if not bundle["chains"]:raise PackError("There is nothing to export.")
    aliases=[];names=[]
    for chain in bundle["chains"]:
        for alias in _aliases_in(chain["graph"]):
            if alias not in aliases:aliases.append(alias)
        for element_name in _element_names_in(chain["graph"]):
            if element_name.lower() not in [item.lower() for item in names]:names.append(element_name)
    tools=_pack_tools(aliases)
    element_list=_pack_elements(names)
    files={CHAINS_NAME:_json_bytes(bundle),TOOLS_NAME:_json_bytes({"format":_tool_store().EXPORT_FORMAT,"version":_tool_store().EXPORT_VERSION,"tools":tools}),ELEMENTS_NAME:_json_bytes({"elements":element_list})}
    entry,private_key=_signing._signing_key()
    manifest={"format":FORMAT,"format_version":FORMAT_VERSION,"name":_clean(name,NAME_MAX) or (bundle["chains"][0]["name"] if len(bundle["chains"])==1 else "Chain pack"),"author":_clean(author,AUTHOR_MAX),"created_at":_now(),"app":"LOYA NG","app_version":_signing.app_version(),"hash_algorithm":"sha256","contents":[{"name":file_name,"size":len(data),"sha256":_sha256(data)} for file_name,data in files.items()],"counts":{"chains":len(bundle["chains"]),"tools":len(tools),"elements":len(element_list)},"chains":[{"name":chain["name"],"nodes":len(chain["graph"].get("nodes") or [])} for chain in bundle["chains"]],"signing":{"algorithm":"Ed25519","public_key":entry["public_key"],"key_fingerprint":entry["fingerprint"],"signature_file":SIGNATURE_NAME,"signature_encoding":"base64"}}
    manifest_bytes=_signing.canonical_bytes(manifest)
    signature=base64.b64encode(private_key.sign(manifest_bytes)).decode("ascii")
    private_key=None
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_NAME,manifest_bytes)
        archive.writestr(SIGNATURE_NAME,(signature+"\n").encode("ascii"))
        for file_name,data in files.items():archive.writestr(file_name,data)
    return {"data":buffer.getvalue(),"manifest":manifest,"fingerprint":entry["fingerprint"]}
def file_name(manifest):
    stem="".join(character if character.isalnum() or character in " -_." else "_" for character in str(manifest.get("name") or "")).strip(" .")[:80] or "chain-pack"
    return stem+"."+EXTENSION
def export_to(path,chain_ids,name="",author=""):
    pack=build(chain_ids,name,author)
    target=_flows.file_name_with_ext(path,EXTENSION)
    temporary=target+".part"
    with open(temporary,"wb") as handle:handle.write(pack["data"])
    os.replace(temporary,target)
    counts=pack["manifest"]["counts"]
    _audit("chain_pack_export","%d chain(s), %d tool(s), %d element(s) exported to %s, fingerprint=%s"%(counts["chains"],counts["tools"],counts["elements"],os.path.basename(target),_signing.fingerprint_text(pack["fingerprint"])))
    return {"ok":True,"path":target,"counts":dict(counts),"fingerprint":pack["fingerprint"],"fingerprint_text":_signing.fingerprint_text(pack["fingerprint"])}
def _safe_member(name):
    return name in ALLOWED_NAMES and "/" not in name and "\\" not in name and ".." not in name and not os.path.isabs(name)
def _read_zip(raw):
    if not isinstance(raw,(bytes,bytearray)):raise PackError("This is not a chain pack.")
    if len(raw)>PACK_MAX_BYTES:raise PackError("This pack is too large (the limit is 16 MB).")
    try:archive=zipfile.ZipFile(io.BytesIO(bytes(raw)))
    except (zipfile.BadZipFile,ValueError):raise PackError("This file is not a chain pack (it is not a zip file).") from None
    with archive:
        members=archive.infolist()
        if len(members)>ENTRIES_MAX:raise PackError("This pack holds too many files.")
        files={};total=0
        for member in members:
            if not _safe_member(member.filename):raise PackError("This pack holds a file it may not hold: "+_clean(member.filename,80))
            if member.filename in files:raise PackError("This pack holds the same file twice.")
            if member.flag_bits&0x1:raise PackError("This pack is encrypted.")
            if member.file_size>ENTRY_MAX_BYTES or member.compress_size and member.file_size/member.compress_size>RATIO_MAX:raise PackError("This pack looks like a zip bomb.")
            try:
                with archive.open(member) as handle:data=handle.read(ENTRY_MAX_BYTES+1)
            except (zipfile.BadZipFile,NotImplementedError,RuntimeError,EOFError,OSError,zlib.error):raise PackError("This pack is damaged and cannot be read.") from None
            if len(data)>ENTRY_MAX_BYTES or len(data)!=member.file_size:raise PackError("This pack looks like a zip bomb.")
            total+=len(data)
            if total>TOTAL_MAX_BYTES:raise PackError("This pack looks like a zip bomb.")
            files[member.filename]=data
    return files
def _known_fingerprints():
    try:return {key["fingerprint"] for key in _signing._registry()["keys"]}
    except Exception:return set()
def verify(raw):
    files=_read_zip(raw)
    if MANIFEST_NAME not in files or SIGNATURE_NAME not in files:raise PackError("This pack has no signed manifest.")
    manifest_bytes=files[MANIFEST_NAME]
    try:manifest=json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError,ValueError):raise PackError("The manifest of this pack is not readable.") from None
    if not isinstance(manifest,dict) or manifest.get("format")!=FORMAT:raise PackError("This file is not a LOYA chain pack.")
    version=manifest.get("format_version")
    if isinstance(version,bool) or not isinstance(version,int) or version<1:raise PackError("This chain pack has no valid version.")
    if version>FORMAT_VERSION:raise PackError("This chain pack was made by a newer LOYA NG.")
    signing=manifest.get("signing") if isinstance(manifest.get("signing"),dict) else {}
    try:
        public_raw=base64.b64decode(_text(signing.get("public_key")),validate=True)
        signature=base64.b64decode(_text(files[SIGNATURE_NAME].decode("ascii")),validate=True)
        public_key=Ed25519PublicKey.from_public_bytes(public_raw)
    except Exception:raise PackError("The signature of this pack is not readable. The pack was refused.") from None
    fingerprint=_signing.fingerprint_of(public_raw)
    if fingerprint!=_text(signing.get("key_fingerprint")).lower():raise PackError("The key fingerprint in the manifest does not match its public key. The pack was refused.")
    try:public_key.verify(signature,manifest_bytes)
    except (InvalidSignature,ValueError):raise PackError("The signature does not match the manifest: the pack was changed after it was signed. The pack was refused.") from None
    contents=manifest.get("contents") if isinstance(manifest.get("contents"),list) else []
    listed={}
    for item in contents:
        if not isinstance(item,dict) or item.get("name") not in CONTENT_NAMES or item.get("name") in listed:raise PackError("The manifest content list is not valid. The pack was refused.")
        listed[item["name"]]=item
    for content_name in CONTENT_NAMES:
        item=listed.get(content_name)
        data=files.get(content_name)
        if item is None and data is None:continue
        if item is None or data is None:raise PackError("%s is missing or not listed in the signed manifest. The pack was refused."%content_name)
        if _sha256(data)!=_text(item.get("sha256")).lower() or len(data)!=item.get("size"):raise PackError("%s does not match its SHA-256 in the signed manifest. The pack was refused."%content_name)
    known=fingerprint in _known_fingerprints()
    return {"manifest":manifest,"files":files,"key":{"fingerprint":fingerprint,"fingerprint_text":_signing.fingerprint_text(fingerprint),"known":known,"message":"" if known else UNKNOWN_KEY_MESSAGE},"digest":_sha256(bytes(raw))}
def _load_json(files,name,default):
    if name not in files:return default
    try:return json.loads(files[name].decode("utf-8"))
    except (UnicodeDecodeError,ValueError):raise PackError("%s in this pack is not readable."%name) from None
def _comparable_tool(record):return {key:value for key,value in record.items() if key not in TOOL_COMPARE_SKIPPED}
def _tool_plan(payload):
    store=_tool_store();model=_tool_model()
    library=store.load()
    entries=store._entries(library)
    ids={entry["record"].get("id") for entry in entries}
    taken=store._taken_aliases(library)
    existing={str(entry["record"].get("alias") or "").lower():entry["record"] for entry in entries}
    platform=_tool_launch().platform()
    added=[];reused=[];skipped=[];alias_map={}
    tools=payload.get("tools") if isinstance(payload,dict) and isinstance(payload.get("tools"),list) else []
    for raw in tools[:TOOLS_MAX]:
        if not isinstance(raw,dict):skipped.append({"name":"","reason":"This entry is not a tool."});continue
        name=_clean(raw.get("name"),model.NAME_MAX)
        if raw.get("source","user") not in ("user","detected"):skipped.append({"name":name,"reason":"Only your own and detected tools can be imported."});continue
        record,errors=model.normalize_record({key:value for key,value in raw.items() if key not in TOOL_DROPPED_KEYS},None,platform)
        if errors:skipped.append({"name":name,"reason":errors[0]["message"]});continue
        alias=record["alias"]
        same=existing.get(alias)
        if same is not None and _comparable_tool(same)==_comparable_tool(record):
            reused.append({"name":record["name"],"alias":alias});continue
        if record["id"] in ids:record["id"]=model.new_id()
        if alias in taken:
            record["alias"]=store._next_alias(alias,taken)
            alias_map[alias]=record["alias"]
        taken.add(record["alias"]);ids.add(record["id"])
        added.append(record)
    return {"added":added,"reused":reused,"skipped":skipped,"alias_map":alias_map}
def _free_element_name(name,known):
    number=2
    while True:
        candidate=(name[:56]+"_"+str(number))
        if candidate.lower() not in known:return candidate
        number+=1
def _element_plan(payload):
    config=_element_config()
    known=config.load()["elements"]
    added=[];reused=[];skipped=[];name_map={}
    items=payload.get("elements") if isinstance(payload,dict) and isinstance(payload.get("elements"),list) else []
    for raw in items[:ELEMENTS_MAX]:
        if not isinstance(raw,dict):skipped.append({"name":"","reason":"This entry is not an element."});continue
        name=_clean(raw.get("name"),64)
        if not _elements.is_name(name):skipped.append({"name":name,"reason":"The element name is not valid."});continue
        settings={key:copy.deepcopy(raw[key]) for key in ELEMENT_KEYS if key in raw}
        if settings.get("value_type")=="secret":settings["choices"]=[];settings["default_choice"]=""
        current=known.get(name.lower())
        if current is not None and _element_settings(current)==_element_settings(dict(config.default_definition(name),**settings)):
            reused.append({"name":current["name"]});continue
        final=name
        if current is not None:
            final=_free_element_name(name,known)
            name_map[name.lower()]=final
        known[final.lower()]=dict(config.default_definition(final),**settings)
        added.append({"name":final,"settings":settings})
    return {"added":added,"reused":reused,"skipped":skipped,"name_map":name_map}
def _rewrite_text(text,alias_map,name_map):
    for old,new in name_map.items():text=_elements.rename(text,[old],new)
    for old,new in alias_map.items():text=re.sub(r"(?im)^(\s*)@"+re.escape(old)+r"(?=\s|$)",lambda match:match.group(1)+"@"+new,text)
    return text
def _rewrite(value,alias_map,name_map,depth=0):
    if depth>8:return value
    if isinstance(value,str):return _rewrite_text(value,alias_map,name_map)
    if isinstance(value,dict):return {key:_rewrite(item,alias_map,name_map,depth+1) for key,item in value.items()}
    if isinstance(value,list):return [_rewrite(item,alias_map,name_map,depth+1) for item in value]
    return value
def _chain_bundle(files):
    bundle=_load_json(files,CHAINS_NAME,None)
    if bundle is None:raise PackError("This pack holds no chains.")
    try:parsed=_history.parse_bundle(bundle)
    except _history.BundleError as error:raise PackError(str(error)) from None
    if parsed["legacy"]:raise PackError("The chains in this pack are not a chain bundle.")
    if len(parsed["chains"])>CHAINS_MAX:raise PackError("This pack holds too many chains.")
    bundle=dict(bundle,runs=[],contents=["chains"])
    return bundle
def _plan(raw):
    checked=verify(raw)
    files=checked["files"]
    bundle=_chain_bundle(files)
    chain_preview=_history.preview(_json_bytes(bundle))
    if chain_preview["problems"]:raise PackError("A chain in this pack is not valid, so the pack was refused: "+"; ".join(chain_preview["problems"][:5]))
    tools=_tool_plan(_load_json(files,TOOLS_NAME,{}))
    element_plan=_element_plan(_load_json(files,ELEMENTS_NAME,{}))
    return {"checked":checked,"bundle":bundle,"chains":chain_preview,"tools":tools,"elements":element_plan}
def _preview_view(plan):
    manifest=plan["checked"]["manifest"]
    chains=[{"name":item["name"],"nodes":item["nodes"],"scripts":item["scripts"],"raw":item["raw"],"conflict":bool(item["conflict"])} for item in plan["chains"]["chains"]]
    tools=plan["tools"];element_plan=plan["elements"]
    return {"ok":True,"name":_clean(manifest.get("name"),NAME_MAX),"author":_clean(manifest.get("author"),AUTHOR_MAX),"created_at":_clean(manifest.get("created_at"),40),"app_version":_clean(manifest.get("app_version"),40),"key":dict(plan["checked"]["key"]),"digest":plan["checked"]["digest"],"chains":chains,"scripts":plan["chains"]["scripts"],"tools":{"added":[{"name":record["name"],"alias":record["alias"],"kind":record.get("kind",""),"renamed_from":next((old for old,new in tools["alias_map"].items() if new==record["alias"]),"")} for record in tools["added"]],"reused":tools["reused"],"skipped":tools["skipped"]},"elements":{"added":[{"name":item["name"],"value_type":item["settings"].get("value_type","text"),"renamed_from":next((old for old,new in element_plan["name_map"].items() if new==item["name"]),"")} for item in element_plan["added"]],"reused":element_plan["reused"],"skipped":element_plan["skipped"]},"review_note":"Every chain is imported as needs review. Nothing runs during the import."}
def preview(raw):
    plan=_plan(raw)
    view=_preview_view(plan)
    _audit("chain_pack_preview","%s: %d chain(s), key %s %s"%(view["name"][:80],len(view["chains"]),view["key"]["fingerprint_text"],"known" if view["key"]["known"] else "unknown"))
    return view
def apply(raw,options=None):
    options=options if isinstance(options,dict) else {}
    with _pending_lock:
        plan=_plan(raw)
        key=plan["checked"]["key"]
        if _text(options.get("digest"))!=plan["checked"]["digest"]:raise PackError("Preview the pack before you import it.")
        if not key["known"] and options.get("accept_unknown_key") is not True:
            _audit("chain_pack_import","refused: unknown key "+key["fingerprint_text"],False)
            raise PackError(UNKNOWN_KEY_MESSAGE+" Fingerprint: "+key["fingerprint_text"])
        include_tools=options.get("include_tools") is True and bool(plan["tools"]["added"])
        include_elements=options.get("include_elements") is True and bool(plan["elements"]["added"])
        alias_map=plan["tools"]["alias_map"] if include_tools else {}
        name_map=plan["elements"]["name_map"] if include_elements else {}
        bundle=plan["bundle"]
        if alias_map or name_map:
            bundle=dict(bundle,chains=[dict(chain,graph=_rewrite(chain.get("graph"),alias_map,name_map)) if isinstance(chain,dict) else chain for chain in bundle["chains"]])
        warnings=[]
        tools_added=0;elements_added=[]
        if include_tools:
            _tool_store().import_apply({"format":_tool_store().EXPORT_FORMAT,"version":_tool_store().EXPORT_VERSION,"tools":plan["tools"]["added"]})
            tools_added=len(plan["tools"]["added"])
        elif plan["tools"]["added"]:warnings.append({"code":"tools_not_imported","message":"%d tool(s) in the pack were not imported. Chain steps that call them will not find them."%len(plan["tools"]["added"])})
        if include_elements:
            for item in plan["elements"]["added"]:
                try:
                    _element_config().set_element(item["name"],item["settings"])
                    elements_added.append(item["name"])
                except ValueError as error:warnings.append({"code":"element_skipped","message":item["name"]+": "+str(error)})
        elif plan["elements"]["added"]:warnings.append({"code":"elements_not_imported","message":"%d element definition(s) in the pack were not imported. Those elements use the default settings."%len(plan["elements"]["added"])})
        result=_history.import_bundle(_json_bytes(bundle),{"chains":"rename","import_runs":False},origin="pack")
    created=result["chains"]["created"]
    _audit("chain_pack_import","%s: %d chain(s) imported as needs review, %d tool(s), %d element(s), key %s %s"%(_clean(plan["checked"]["manifest"].get("name"),80),len(created),tools_added,len(elements_added),key["fingerprint_text"],"known" if key["known"] else "unknown, accepted by the operator"))
    return {"ok":True,"chains":created,"tools":tools_added,"elements":elements_added,"tool_aliases":alias_map,"element_names":name_map,"warnings":warnings+list(result["warnings"]),"problems":result["problems"]}
def read_file(path):
    path=_text(path)
    if not path or not os.path.isfile(path):raise PackError("Pick a chain pack file.")
    if os.path.getsize(path)>PACK_MAX_BYTES:raise PackError("This pack is too large (the limit is 16 MB).")
    with open(path,"rb") as handle:return handle.read(PACK_MAX_BYTES+1)
