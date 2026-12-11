import json,os,re
from Cores import common_db as _common_db
from Cores.Services.projects import model as _project_model
from Cores.Services.projects import store as _project_store
from Cores.Services.sync import bundle as _bundle
from Cores.Services.sync import crypto as _crypto
from Cores.Services.sync import folder as _folder
from Cores.Services.sync import git_transport as _git
from Cores.Services.sync import merge as _merge
from Cores.Services.sync import payload as _payload
from Cores.Services.sync import store as _store
CONFIRM_TEXT="SHARE SECRETS"
PERSONAL_CONFIRM_TEXT="SHARE PERSONAL DATA"
CHUNK_BYTES=32*1024*1024
DEFAULT_LABEL="LOYA device"
CHOICES=("mine","theirs","merge","copy")
CHOICE_LABELS={"mine":"Keep mine","theirs":"Take theirs","merge":"Merge","copy":"Keep both"}
class NeedsPassphrase(ValueError):pass
def _text(value):return _project_model.text(value)
def _audit(event,detail,success=True):
    try:
        from Cores.Services import security_service as _security
        _security.log_audit_event(event,detail,success)
    except Exception:pass
def operator_label():
    try:
        from Cores.Services import settings_service as _settings
        getter=getattr(_settings,"get_operator_name",None)
        name=_text(getter()) if callable(getter) else ""
    except Exception:name=""
    return name[:_bundle.LABEL_MAX] or DEFAULT_LABEL
def _label(value):return " ".join(_text(value).split())[:_bundle.LABEL_MAX]
def _include(options,current=None):
    options=options if isinstance(options,dict) else {}
    out={"loot":bool((current or {}).get("loot")),"secrets":bool((current or {}).get("secrets")),"personal":bool((current or {}).get("personal"))}
    wanted={key:bool(options[key]) for key in ("loot","secrets","personal") if key in options}
    widening=any(value and not out[key] for key,value in wanted.items() if key!="personal")
    if widening and _text(options.get("confirm")).upper()!=CONFIRM_TEXT:raise ValueError(f"To share Loot or secret element values, type {CONFIRM_TEXT} to confirm.")
    if wanted.get("personal") and not out["personal"] and _text(options.get("confirm_personal")).upper()!=PERSONAL_CONFIRM_TEXT:raise ValueError(f"To share OSINT personal data, type {PERSONAL_CONFIRM_TEXT} to confirm.")
    out.update(wanted)
    return out
def _transport(options):
    value=_text((options or {}).get("transport")).lower() or "folder"
    if value not in _store.TRANSPORTS:raise ValueError("Pick folder or git as the way to exchange bundles.")
    return value
def _git_root(path):return _git.working_copy_root(path)
def _space_folder(space):return _folder.Folder(space["folder"],space["uid"])
def _read_roster(folder,space_uid,epoch,key):
    rosters=[]
    for path in folder.roster_files():
        try:rosters.append(_bundle.open_roster(folder.read_roster_file(path),space_uid,epoch,key))
        except (ValueError,OSError):continue
    return _bundle.merge_rosters(rosters) if rosters else None
def _own_entry(device_id,label,public_key,revoked=False):
    stamp=_bundle.now()
    return {"device":device_id,"label":label,"public_key":public_key,"added_at":stamp,"updated_at":stamp,"revoked":bool(revoked),"revoked_at":stamp if revoked else ""}
def _write_roster(folder,roster,key):
    roster["updated_at"]=_bundle.now()
    folder.write_roster(_bundle.seal_roster(roster,key))
def _project_view(project_uid):
    try:return _project_store.by_uid(project_uid) if project_uid else None
    except Exception:return None
def _event(project,title,detail,space_uid):
    if not project:return
    kind="sync" if "sync" in _project_model.EVENT_KINDS else "entry"
    try:_project_store.add_event(project["id"],kind,title[:_project_model.EVENT_TITLE_MAX],detail[:_project_model.EVENT_DETAIL_MAX],"sync",space_uid,"system")
    except Exception:pass
def _space_summary(space,conflicts=0):
    project=_project_view(space["project_uid"])
    return {"id":space["id"],"uid":space["uid"],"project_uid":space["project_uid"],"project_id":project["id"] if project else None,"project_name":project["name"] if project else "","folder":space["folder"],"transport":space["transport"],"device_id":space["device_id"],"device_label":space["device_label"],"epoch":space["epoch"],"include":{"loot":bool(space["include"].get("loot")),"secrets":bool(space["include"].get("secrets")),"personal":bool(space["include"].get("personal"))},"last_sync_at":space["last_sync_at"],"last_export_seq":space["last_export_seq"],"conflicts":int(conflicts),"created_at":space["created_at"]}
def available():return {"encryption":_store.encryption_ready(),"git":_git.available(),"confirm_text":CONFIRM_TEXT,"default_label":operator_label()}
def spaces():
    if not _store.encryption_ready():return []
    with _store.connection() as con:
        cur=con.cursor()
        counts=_store.conflict_counts(cur)
        rows=_store.spaces(cur)
    return [_space_summary(space,counts.get(space["id"],0)) for space in rows]
def space_for_project(project_id):
    if not _store.encryption_ready():return None
    project=_project_store.get(project_id)
    with _store.connection() as con:
        cur=con.cursor()
        space=_store.space_by_project(cur,project["uid"])
        count=_store.conflict_counts(cur).get(space["id"],0) if space else 0
    return _space_summary(space,count) if space else None
def create(project_id,folder,passphrase,options=None):
    _store.require_encryption()
    options=options if isinstance(options,dict) else {}
    project=_project_store.get(project_id)
    if project.get("archived"):raise ValueError("Restore the project before sharing it.")
    base=_folder.validate_base(folder)
    transport=_transport(options)
    if transport=="git":_git_root(base)
    include=_include(options)
    secret=_crypto.check_passphrase(passphrase)
    if "passphrase_confirm" in options and options.get("passphrase_confirm")!=passphrase:raise ValueError("The two passphrases do not match.")
    label=_label(options.get("device_label")) or operator_label()
    with _store.lock():
        with _store.connection() as con:
            if _store.space_by_project(con.cursor(),project["uid"]):raise ValueError("This project is already shared through team sync.")
        space_uid=_store.new_space_uid()
        device_id=_store.new_device_id()
        kdf=_crypto.new_kdf()
        key=_crypto.derive_space_key(secret,kdf)
        private_key,public_key=_crypto.new_device()
        sync_folder=_folder.Folder(base,space_uid)
        sync_folder.write_space(1,kdf,_crypto.key_check(key,space_uid,1,kdf))
        _write_roster(sync_folder,_bundle.new_roster(space_uid,1,project["uid"],[_own_entry(device_id,label,public_key)]),key)
        with _store.connection() as con:
            cur=con.cursor()
            space_id=_store.insert_space(cur,space_uid,project["uid"],base,transport,device_id,label,kdf,include,1)
            _store.set_epoch_key(cur,space_uid,1,key)
            _store.set_device_key(cur,space_uid,private_key)
    _audit("sync_space_create",f"Team sync space {space_uid} for project {project['name']} in {base} ({transport}); loot {'on' if include['loot'] else 'off'}, secret values {'on' if include['secrets'] else 'off'}")
    _event(project,"Team sync started",f"Shared through {transport} folder {base}.",space_uid)
    result=sync_now(space_id)
    return result
def join(folder,passphrase,options=None):
    _store.require_encryption()
    options=options if isinstance(options,dict) else {}
    if _transport(options)=="git":
        root=_git_root(_folder.validate_base(folder))
        _git.pull(root)
        _audit("sync_git",f"Team sync join: git pull in {root}")
    base,found=_folder.discover(folder)
    wanted=_text(options.get("space_uid"))
    if wanted:found=[item for item in found if item==wanted]
    if not found:raise ValueError("No LOYA sync space was found in that folder.")
    if len(found)>1:raise ValueError("That folder holds more than one sync space. Pick the space folder itself under loya-sync.")
    space_uid=found[0]
    sync_folder=_folder.Folder(base,space_uid)
    document=sync_folder.read_space()
    kdf=_crypto.clean_kdf(document["kdf"])
    key=_crypto.derive_space_key(passphrase,kdf)
    if not _crypto.verify_key_check(key,space_uid,document["epoch"],kdf,document.get("check")):
        _audit("sync_join",f"Team sync space {space_uid} in {base}: wrong passphrase",False)
        raise _crypto.WrongPassphrase("That passphrase does not open this sync space.")
    roster=_read_roster(sync_folder,space_uid,document["epoch"],key)
    if roster is None:raise ValueError("The device list of the sync space cannot be read.")
    with _store.lock():
        with _store.connection() as con:
            cur=con.cursor()
            existing=_store.space_by_uid(cur,space_uid)
            if existing:
                own=next((item for item in roster["devices"] if item["device"]==existing["device_id"]),None)
                if own and own["revoked"]:raise ValueError("This device was removed from the space. Leave the space here and join again as a new device.")
                _store.set_epoch_key(cur,space_uid,document["epoch"],key)
                _store.update_space(cur,existing["id"],epoch=int(document["epoch"]),kdf=kdf,folder=base)
                space_id=existing["id"]
                rekey=True
            else:
                other=_store.space_by_project(cur,roster["project_uid"]) if roster["project_uid"] else None
                if other:raise ValueError("The project of that space is already shared here through another space.")
                transport=_transport(options)
                if transport=="git":_git_root(base)
                include=_include(options)
                label=_label(options.get("device_label")) or operator_label()
                device_id=_store.new_device_id()
                private_key,public_key=_crypto.new_device()
                space_id=_store.insert_space(cur,space_uid,roster["project_uid"],base,transport,device_id,label,kdf,include,document["epoch"])
                _store.set_epoch_key(cur,space_uid,document["epoch"],key)
                _store.set_device_key(cur,space_uid,private_key)
                roster["devices"].append(_own_entry(device_id,label,public_key))
                rekey=False
        if not rekey:_write_roster(sync_folder,roster,key)
    _audit("sync_join",f"Team sync space {space_uid} in {base}: {'new passphrase accepted' if rekey else 'joined as a new device'}")
    return sync_now(space_id)
def _load(cur,space_id):
    space=_store.space(cur,space_id)
    keys=_store.epoch_keys(cur,space["uid"])
    private_key=_store.device_key(cur,space["uid"])
    if not keys or not private_key:raise ValueError("The keys of this sync space are missing. Leave the space and join again.")
    return space,keys,private_key
def _check_epoch(space,keys,document):
    epoch=document["epoch"]
    key=keys.get(epoch)
    if epoch>space["epoch"] or key is None or not _crypto.verify_key_check(key,space["uid"],epoch,_crypto.clean_kdf(document["kdf"]),document.get("check")):
        raise NeedsPassphrase("The team passphrase was changed on another device. Join the space again with the new passphrase.")
    return epoch,key
def _refresh_peers(cur,space,roster):
    for item in roster["devices"]:
        if item["device"]==space["device_id"]:continue
        _store.upsert_peer(cur,space["id"],item["device"],item["label"],item["public_key"],item["revoked"])
def _waiting(sync_folder,space,peers):
    out=[]
    for peer in peers:
        if peer["revoked"]:continue
        try:sequences=sync_folder.sequences(peer["device_id"])
        except _folder.FolderError:continue
        later=[seq for seq in sequences if seq>peer["last_seq"]]
        if later and later[0]!=peer["last_seq"]+1:out.append({"device_id":peer["device_id"],"label":peer["label"],"next":peer["last_seq"]+1})
    return out
def _order(op):
    try:return _payload.KINDS.index(op["kind"])
    except ValueError:return len(_payload.KINDS)
def _plan(space,device,records,current,states):
    plans=[]
    personal=_payload.flags(space)["personal"]
    masker=None if personal else _payload.incoming_masker(records)
    for op in sorted(records,key=_order):
        kind=op["kind"]
        if not _payload.enabled(kind,space):
            plans.append({"op":op,"decision":"skip"});continue
        if kind=="loot" and isinstance(op["data"],dict) and _payload.drops_loot(op["data"],personal):
            plans.append({"op":op,"decision":"skip"});continue
        if kind=="element" and op["data"] and op["data"].get("secret") and not _payload.flags(space)["secrets"]:
            plans.append({"op":op,"decision":"skip"});continue
        if op["op"]=="delete" and kind not in _payload.DELETABLE:
            plans.append({"op":op,"decision":"skip"});continue
        state=states.get((kind,op["uid"]))
        record=current.get((kind,op["uid"]))
        current_hash=_merge.record_hash(kind,record["data"]) if record else ""
        decision=_merge.decide(state,current_hash,op,space["device_id"],device)
        data=_payload.sanitize_incoming(kind,op["data"],personal,masker) if op["data"] is not None else None
        plans.append({"op":op,"decision":decision,"state":state,"record":record,"current_hash":current_hash,"data":data,"local_ref":(state or {}).get("local_ref") or (record or {}).get("local_ref","")})
    return plans
def _apply_external(space,project,plan,secrets):
    op=plan["op"]
    if op["kind"]=="profile":
        workspace_id=project["workspace_id"] if project else _project_store.active_workspace_id()
        return _payload.apply_profile(workspace_id,op["uid"],plan["data"],plan["local_ref"],secrets,_payload.flags(space)["personal"])
    if not _payload.apply_external(op["kind"],space["project_uid"],plan["data"],_payload.flags(space)["personal"]):raise ValueError(f"{_payload.KIND_LABELS[op['kind']]} sharing is not on this install yet.")
    return space["project_uid"]
def _apply_bundle(space,device,label,sequence,records):
    project,current=_payload.collect(space)
    with _store.connection() as con:states=_store.records(con.cursor(),space["id"])
    plans=_plan(space,device,records,current,states)
    secrets=_payload.flags(space)["secrets"]
    for plan in plans:
        if plan["decision"]!=_merge.APPLY or plan["op"]["kind"] not in _payload.EXTERNAL_KINDS or plan["op"]["op"]!="upsert":continue
        try:plan["new_ref"]=_apply_external(space,project,plan,secrets)
        except ValueError as error:plan["decision"]=_merge.CONFLICT;plan["error"]=str(error)
    counts={"applied":0,"conflicts":0,"same":0,"skipped":0}
    applied=[]
    with _store.connection() as con:
        con.commit()
        cur=con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        context=_payload.ApplyContext(cur,space,project)
        for plan in plans:
            op=plan["op"];kind=op["kind"];uid=op["uid"]
            decision=plan["decision"]
            if decision=="skip":
                counts["skipped"]+=1;continue
            if decision==_merge.APPLY and kind not in _payload.EXTERNAL_KINDS:
                cur.execute("SAVEPOINT sync_op")
                try:
                    plan["new_ref"]=_payload.apply_db(context,kind,uid,op["op"],plan["data"],plan["local_ref"])
                    cur.execute("RELEASE sync_op")
                except (ValueError,TypeError,KeyError) as error:
                    cur.execute("ROLLBACK TO sync_op");cur.execute("RELEASE sync_op")
                    decision=_merge.CONFLICT;plan["error"]=str(error)
            if decision==_merge.APPLY:
                found=_store.open_conflict(cur,space["id"],kind,uid)
                if found:_store.close_conflict(cur,found["id"],"superseded")
                if op["op"]=="delete":_store.save_record(cur,space["id"],kind,uid,local_ref=plan["local_ref"],local_hash="",base_hash="",remote_hash="",remote_device=device)
                else:
                    _store.save_record(cur,space["id"],kind,uid,local_ref=plan.get("new_ref") or plan["local_ref"],local_hash=op["hash"],base_hash=op["hash"],remote_hash="",remote_device=device)
                    applied.append((kind,uid))
                counts["applied"]+=1
            elif decision==_merge.SAME:
                found=_store.open_conflict(cur,space["id"],kind,uid)
                if found:_store.close_conflict(cur,found["id"],"same")
                _store.save_record(cur,space["id"],kind,uid,local_ref=plan["local_ref"],local_hash=plan["current_hash"],base_hash=op["hash"],remote_hash="",remote_device=device)
                counts["same"]+=1
            elif decision==_merge.KEEP:counts["same"]+=1
            else:
                local=(plan.get("record") or {}).get("data") or {}
                remote=dict(op["data"] or {})
                if plan.get("error"):remote["__error"]=plan["error"][:300]
                _store.put_conflict(cur,space["id"],kind,uid,(plan.get("state") or {}).get("base_hash",""),local,remote,device)
                if plan.get("state") is None:_store.save_record(cur,space["id"],kind,uid,local_ref=plan["local_ref"],remote_device=device)
                counts["conflicts"]+=1
        _store.set_peer_seq(cur,space["id"],device,sequence)
    _payload.rebuild_note_commands(context.notes_touched)
    if applied:_settle_hashes(space,applied)
    project=_project_view(space["project_uid"])
    _audit("sync_import",f"Team sync space {space['uid']}: bundle {sequence} from {label or device}, {counts['applied']} change(s) applied, {counts['conflicts']} conflict(s), {counts['skipped']} skipped")
    if counts["applied"] or counts["conflicts"]:_event(project,f"Team sync: {counts['applied']} change(s) from {label or 'a team device'}",f"Bundle {sequence}. {counts['conflicts']} conflict(s) to review." if counts["conflicts"] else f"Bundle {sequence}.",space["uid"])
    return counts
def _settle_hashes(space,keys):
    _project,current=_payload.collect(space)
    with _store.connection() as con:
        cur=con.cursor()
        for kind,uid in keys:
            record=current.get((kind,uid))
            if record is None:continue
            _store.save_record(cur,space["id"],kind,uid,local_ref=record["local_ref"],local_hash=_merge.record_hash(kind,record["data"]))
def _import(space,sync_folder,roster,keys):
    result={"bundles":0,"applied":0,"conflicts":0,"waiting":[],"errors":[],"ignored":[]}
    devices={item["device"]:item for item in roster["devices"]}
    with _store.connection() as con:peers={peer["device_id"]:peer for peer in _store.peers(con.cursor(),space["id"])}
    for device in sync_folder.devices():
        if device==space["device_id"]:continue
        entry=devices.get(device)
        if entry is None or entry["revoked"]:
            result["ignored"].append({"device_id":device,"reason":"revoked" if entry else "unknown"});continue
        last=int((peers.get(device) or {}).get("last_seq") or 0)
        expected=last+1
        for sequence in [value for value in sync_folder.sequences(device) if value>last]:
            if sequence!=expected:
                result["waiting"].append({"device_id":device,"label":entry["label"],"next":expected});break
            try:
                _fields,records=_bundle.open_bundle(sync_folder.read_bundle(device,sequence),{"space":space["uid"],"device":device,"seq":sequence},keys,entry["public_key"])
            except (ValueError,OSError) as error:
                message=f"Bundle {sequence} from {entry['label'] or device} was refused: {error}"
                result["errors"].append(message)
                _audit("sync_import",f"Team sync space {space['uid']}: {message}",False)
                break
            counts=_apply_bundle(space,device,entry["label"],sequence,records)
            space=_reload(space)
            result["bundles"]+=1;result["applied"]+=counts["applied"];result["conflicts"]+=counts["conflicts"]
            expected+=1
    return result
def _reload(space):
    with _store.connection() as con:return _store.space(con.cursor(),space["id"])
def _chunks(ops):
    chunk=[];size=0
    for item in ops:
        weight=len(_crypto.canonical(item[0]["data"])) if item[0]["data"] is not None else 64
        if chunk and (size+weight>CHUNK_BYTES or len(chunk)>=_bundle.RECORDS_MAX):
            yield chunk;chunk=[];size=0
        chunk.append(item);size+=weight
    if chunk:yield chunk
def _export(space,sync_folder,keys,private_key):
    project,current=_payload.collect(space)
    if project is None:return {"bundles":0,"changes":0}
    with _store.connection() as con:
        cur=con.cursor()
        states=_store.records(cur,space["id"])
        blocked={(item["kind"],item["uid"]) for item in _store.open_conflicts(cur,space["id"])}
    ops=[]
    for key,record in sorted(current.items(),key=lambda item:(_order({"kind":item[0][0]}),item[0][1])):
        if key in blocked:continue
        current_hash=_merge.record_hash(record["kind"],record["data"])
        op=_merge.export_op(record,states.get(key),current_hash)
        if op:ops.append((op,record["local_ref"],current_hash,(states.get(key) or {}).get("local_hash")==_merge.FORCE_EXPORT))
    for key,state in states.items():
        if key in current or key in blocked or key[0] not in _payload.DELETABLE or not state["local_hash"]:continue
        op=_merge.delete_op(key[0],key[1],state)
        ops.append((op,state["local_ref"],"",state["local_hash"]==_merge.FORCE_EXPORT))
    if not ops:return {"bundles":0,"changes":0}
    epoch=max(keys)
    written=0;bundles=0
    for chunk in _chunks(ops):
        mine=sync_folder.sequences(space["device_id"])
        sequence=max([space["last_export_seq"]]+mine)+1
        header=_bundle.header_fields(space["uid"],epoch,space["device_id"],sequence)
        blob=_bundle.build(header,[item[0] for item in chunk],keys[epoch],private_key)
        sync_folder.write_bundle(space["device_id"],sequence,blob)
        with _store.connection() as con:
            cur=con.cursor()
            for op,local_ref,current_hash,forced in chunk:
                state=states.get((op["kind"],op["uid"])) or {}
                _store.save_record(cur,space["id"],op["kind"],op["uid"],local_ref=local_ref,local_hash=current_hash,base_hash=current_hash,remote_hash=state.get("remote_hash","") if forced else "")
            _store.update_space(cur,space["id"],last_export_seq=sequence)
        space=dict(space,last_export_seq=sequence)
        written+=len(chunk);bundles+=1
        _audit("sync_export",f"Team sync space {space['uid']}: bundle {sequence} written with {len(chunk)} change(s)")
    return {"bundles":bundles,"changes":written}
def sync_now(space_id):
    _store.require_encryption()
    with _store.lock():
        with _store.connection() as con:space,keys,private_key=_load(con.cursor(),space_id)
        sync_folder=_space_folder(space)
        if not sync_folder.reachable():raise _folder.FolderError("The sync folder cannot be reached. Connect the share or drive and try again.")
        git_root=None;git_messages=[]
        if space["transport"]=="git":
            git_root=_git_root(space["folder"])
            try:
                pulled=_git.pull(git_root)
                git_messages.append(pulled["message"])
                _audit("sync_git",f"Team sync space {space['uid']}: git pull in {git_root}")
            except _git.GitError:
                _audit("sync_git",f"Team sync space {space['uid']}: git pull failed in {git_root}",False)
                raise
        document=sync_folder.read_space()
        epoch,key=_check_epoch(space,keys,document)
        roster=_read_roster(sync_folder,space["uid"],epoch,key)
        if roster is None:raise ValueError("The device list of the sync space cannot be read.")
        own=next((item for item in roster["devices"] if item["device"]==space["device_id"]),None)
        if own and own["revoked"]:raise ValueError("This device was removed from the space. Leave the space here and join again as a new device.")
        if own is None or own["label"]!=space["device_label"]:
            public_key=_crypto.public_of(private_key)
            if own is None:roster["devices"].append(_own_entry(space["device_id"],space["device_label"],public_key))
            else:own["label"]=space["device_label"];own["updated_at"]=_bundle.now()
            _write_roster(sync_folder,roster,key)
        with _store.connection() as con:_refresh_peers(con.cursor(),space,roster)
        imported=_import(space,sync_folder,roster,keys)
        space=_reload(space)
        exported=_export(space,sync_folder,keys,private_key)
        if git_root:
            try:
                published=_git.publish(git_root,os.path.relpath(sync_folder.space_dir,git_root),f"LOYA team sync: {space['device_label'] or 'device'} bundle {space['last_export_seq']}",space["device_label"])
                git_messages.append(published["message"])
                _audit("sync_git",f"Team sync space {space['uid']}: git commit and push in {git_root} ({'pushed' if published['pushed'] else 'not pushed'})")
            except _git.GitError:
                _audit("sync_git",f"Team sync space {space['uid']}: git push failed in {git_root}",False)
                raise
        with _store.connection() as con:_store.update_space(con.cursor(),space["id"],last_sync_at=_store.now())
    result=status(space_id)
    result["last_run"]={"imported":imported,"exported":exported,"git":[message for message in git_messages if message]}
    return result
def status(space_id):
    with _store.connection() as con:
        cur=con.cursor()
        space=_store.space(cur,space_id)
        peers=_store.peers(cur,space["id"])
        conflicts=len(_store.open_conflicts(cur,space["id"]))
    sync_folder=_space_folder(space)
    reachable=sync_folder.reachable()
    needs_passphrase=False
    if reachable:
        try:needs_passphrase=sync_folder.read_space()["epoch"]>space["epoch"]
        except (ValueError,OSError):needs_passphrase=False
    out=_space_summary(space,conflicts)
    out.update({"reachable":reachable,"needs_passphrase":needs_passphrase,"waiting":_waiting(sync_folder,space,peers) if reachable else [],"devices":_device_rows(space,peers)})
    return out
def _device_rows(space,peers):
    rows=[{"device_id":space["device_id"],"label":space["device_label"],"self":True,"revoked":False,"last_seq":space["last_export_seq"],"last_seen_at":space["last_sync_at"]}]
    rows+=[{"device_id":peer["device_id"],"label":peer["label"],"self":False,"revoked":bool(peer["revoked"]),"last_seq":peer["last_seq"],"last_seen_at":peer["last_seen_at"]} for peer in peers]
    return rows
def devices(space_id):
    with _store.connection() as con:space,keys,_private=_load(con.cursor(),space_id)
    try:
        sync_folder=_space_folder(space)
        epoch,key=_check_epoch(space,keys,sync_folder.read_space())
        roster=_read_roster(sync_folder,space["uid"],epoch,key)
        if roster:
            with _store.connection() as con:_refresh_peers(con.cursor(),space,roster)
    except (ValueError,OSError):pass
    with _store.connection() as con:return _device_rows(space,_store.peers(con.cursor(),space["id"]))
def _profile_secret_checker():
    try:
        from Cores.Services.profiles import element_config as _element_config
        config=_element_config.load()
        return lambda name:bool((_element_config.element_from(config,name) or {}).get("secret"))
    except Exception:return lambda name:True
def _profile_catalog():
    try:
        from Cores.Services.profiles import catalog as _catalog
        return _catalog
    except Exception:return None
def _note_preview(data):
    text=re.sub(r"<[^>]+>"," ",str((data or {}).get("content") or ""))
    return " ".join(text.split())[:300]
def _conflict_view(item,labels,personal=True):
    kind=item["kind"];local=item["local"] or {};remote=dict(item["remote"] or {})
    error=remote.pop("__error","")
    if remote and not personal:remote=_payload.sanitize_incoming(kind,remote)
    view={"id":item["id"],"kind":kind,"kind_label":_payload.KIND_LABELS.get(kind,kind),"uid":item["uid"],"label":_merge.summary(kind,local or remote),"local_summary":_merge.summary(kind,local),"remote_summary":_merge.summary(kind,remote),"local_deleted":not local,"remote_deleted":not remote,"remote_device":labels.get(item["remote_device"]) or item["remote_device"],"detected_at":item["detected_at"],"error":error}
    choices=["mine","theirs"]
    if kind=="profile" and local and remote:
        view["fields"]=_merge.profile_header_diff(local,remote)
        view["sections"]=_merge.profile_preview(local,remote,_profile_secret_checker(),_profile_catalog())
        choices.append("merge")
    elif kind=="note":
        view["fields"]=[row for row in _merge.field_diff(kind,{key:value for key,value in local.items() if key!="content"},{key:value for key,value in remote.items() if key!="content"})]
        view["local_text"]=_note_preview(local);view["remote_text"]=_note_preview(remote)
        if remote:choices.append("copy")
    elif kind=="report":
        view["fields"]=_merge.field_diff(kind,{"title":local.get("title"),"status":local.get("status"),"sections":len(local.get("sections") or []),"findings":len(local.get("findings") or [])} if local else {},{"title":remote.get("title"),"status":remote.get("status"),"sections":len(remote.get("sections") or []),"findings":len(remote.get("findings") or [])} if remote else {})
    elif kind in ("scope","tags"):
        view["fields"]=_merge.field_diff(kind,local.get("value") if isinstance(local.get("value"),dict) else {},remote.get("value") if isinstance(remote.get("value"),dict) else {})
    else:
        view["fields"]=_merge.field_diff(kind,local,remote)
        if local and remote and kind in _merge.FLAT_KINDS and kind!="link":choices.append("merge")
    view["choices"]=[{"id":choice,"label":CHOICE_LABELS[choice]} for choice in choices]
    return view
def conflicts(space_id):
    with _store.connection() as con:
        cur=con.cursor()
        space=_store.space(cur,space_id)
        labels={peer["device_id"]:peer["label"] for peer in _store.peers(cur,space["id"])}
        items=_store.open_conflicts(cur,space["id"])
    personal=_payload.flags(space)["personal"]
    return [_conflict_view(item,labels,personal) for item in items]
def _apply_choice(space,kind,uid,data,local_ref,op="upsert"):
    project=_project_view(space["project_uid"])
    if kind in _payload.EXTERNAL_KINDS and op=="upsert":
        plan={"op":{"kind":kind,"uid":uid,"op":op},"data":data,"local_ref":local_ref}
        return _apply_external(space,project,plan,_payload.flags(space)["secrets"])
    with _store.connection() as con:
        con.commit()
        cur=con.cursor()
        cur.execute("BEGIN IMMEDIATE")
        context=_payload.ApplyContext(cur,space,project)
        ref=_payload.apply_db(context,kind,uid,op,data,local_ref)
    _payload.rebuild_note_commands(context.notes_touched)
    return ref
def _copy_note(space,remote,device_label):
    from Cores.Services import notes_service as _notes
    clean=_payload.sanitize_incoming("note",remote,_payload.flags(space)["personal"])
    name=f"{_text(clean.get('name'))[:150]} (from {device_label or 'team'})"
    with _store.connection() as con:name=_payload._free_note_name(con.cursor(),name)
    content=clean.get("content") or "<p></p>"
    saved=_notes.save_note(_common_db.db_path(),None,name,_text(clean.get("group")),content,None,_text(clean.get("tags")))
    project=_project_view(space["project_uid"])
    if saved and project:
        try:_project_store.link(project["id"],[{"kind":"note","ref":str(saved[0])}],"import")
        except ValueError:pass
    return saved[0] if saved else None
def resolve(conflict_id,choice,merged=None):
    choice=_text(choice).lower()
    if choice not in CHOICES:raise ValueError("Pick Keep mine, Take theirs, Merge or Keep both.")
    with _store.lock():
        with _store.connection() as con:
            cur=con.cursor()
            item=_store.conflict(cur,conflict_id)
            if item["resolved_at"]:raise ValueError("This conflict was already resolved.")
            space=_store.space(cur,item["space_id"])
            state=_store.record(cur,space["id"],item["kind"],item["uid"]) or {}
            labels={peer["device_id"]:peer["label"] for peer in _store.peers(cur,space["id"])}
        kind=item["kind"];uid=item["uid"]
        local=item["local"] or {};remote=dict(item["remote"] or {});remote.pop("__error",None)
        remote_hash=_merge.record_hash(kind,remote) if remote else ""
        local_ref=state.get("local_ref","")
        if choice=="merge" and not (local and remote):raise ValueError("Merge needs both versions.")
        if choice=="copy" and (kind!="note" or not remote):raise ValueError("Keep both works for notes only.")
        fields={}
        if choice=="theirs":
            if remote:local_ref=_apply_choice(space,kind,uid,_payload.sanitize_incoming(kind,remote,_payload.flags(space)["personal"]),local_ref) or local_ref
            elif kind in _payload.DELETABLE:_apply_choice(space,kind,uid,None,local_ref,"delete")
            fields={"base_hash":remote_hash,"remote_hash":"","local_hash":remote_hash,"local_ref":local_ref}
        elif choice=="merge":
            if kind=="profile":data=_payload.merged_profile(_project_view(space["project_uid"])["workspace_id"] if _project_view(space["project_uid"]) else _project_store.active_workspace_id(),local_ref,remote)
            elif kind in _merge.FLAT_KINDS:data=_merge.pick_fields(local,remote,(merged or {}).get("fields") if isinstance(merged,dict) else {})
            else:raise ValueError("This kind cannot be merged. Keep mine or take theirs.")
            local_ref=_apply_choice(space,kind,uid,_payload.sanitize_incoming(kind,data,_payload.flags(space)["personal"]),local_ref) or local_ref
            fields={"base_hash":remote_hash,"remote_hash":"","local_hash":_merge.FORCE_EXPORT,"local_ref":local_ref}
        else:
            if choice=="copy":_copy_note(space,remote,labels.get(item["remote_device"],""))
            fields={"remote_hash":remote_hash,"local_hash":_merge.FORCE_EXPORT}
        with _store.connection() as con:
            cur=con.cursor()
            _store.save_record(cur,space["id"],kind,uid,**fields)
            _store.close_conflict(cur,item["id"],choice)
        if choice=="theirs":_settle_hashes(space,[(kind,uid)])
    _audit("sync_resolve",f"Team sync space {space['uid']}: {_payload.KIND_LABELS.get(kind,kind)} conflict resolved with {CHOICE_LABELS[choice]}")
    return {"resolved":True,"choice":choice,"conflicts":conflicts(space["id"])}
def revoke(space_id,device_id):
    device_id=_text(device_id)
    with _store.lock():
        with _store.connection() as con:space,keys,_private=_load(con.cursor(),space_id)
        if device_id==space["device_id"]:raise ValueError("To remove this device, leave the space.")
        sync_folder=_space_folder(space)
        document=sync_folder.read_space()
        epoch,key=_check_epoch(space,keys,document)
        roster=_read_roster(sync_folder,space["uid"],epoch,key)
        entry=next((item for item in (roster or {}).get("devices") or [] if item["device"]==device_id),None)
        if entry is None:raise ValueError("That device is not in this space.")
        entry["revoked"]=True;entry["revoked_at"]=_bundle.now();entry["updated_at"]=_bundle.now()
        _write_roster(sync_folder,roster,key)
        with _store.connection() as con:_store.upsert_peer(con.cursor(),space["id"],device_id,entry["label"],entry["public_key"],True)
    _audit("sync_revoke",f"Team sync space {space['uid']}: device {entry['label'] or device_id} removed")
    return {"revoked":True,"devices":devices(space_id),"hint":"Change the team passphrase too, so the removed device cannot read new bundles."}
def rotate(space_id,passphrase):
    secret=_crypto.check_passphrase(passphrase)
    sync_now(space_id)
    with _store.lock():
        with _store.connection() as con:space,keys,_private=_load(con.cursor(),space_id)
        sync_folder=_space_folder(space)
        document=sync_folder.read_space()
        old_epoch,old_key=_check_epoch(space,keys,document)
        roster=_read_roster(sync_folder,space["uid"],old_epoch,old_key)
        if roster is None:raise ValueError("The device list of the sync space cannot be read.")
        epoch=old_epoch+1
        kdf=_crypto.new_kdf()
        key=_crypto.derive_space_key(secret,kdf)
        roster["epoch"]=epoch
        sync_folder.write_space(epoch,kdf,_crypto.key_check(key,space["uid"],epoch,kdf))
        _write_roster(sync_folder,roster,key)
        with _store.connection() as con:
            cur=con.cursor()
            _store.set_epoch_key(cur,space["uid"],epoch,key)
            _store.update_space(cur,space["id"],epoch=epoch,kdf=kdf)
    _audit("sync_rotate",f"Team sync space {space['uid']}: passphrase changed, epoch {epoch}")
    _event(_project_view(space["project_uid"]),"Team sync passphrase changed",f"Epoch {epoch}. The others join again with the new passphrase.",space["uid"])
    return sync_now(space_id)
def leave(space_id):
    with _store.lock():
        with _store.connection() as con:
            cur=con.cursor()
            space=_store.space(cur,space_id)
            keys=_store.epoch_keys(cur,space["uid"])
        try:
            sync_folder=_space_folder(space)
            document=sync_folder.read_space()
            key=keys.get(document["epoch"])
            roster=_read_roster(sync_folder,space["uid"],document["epoch"],key) if key else None
            own=next((item for item in (roster or {}).get("devices") or [] if item["device"]==space["device_id"]),None)
            if own:
                own["revoked"]=True;own["revoked_at"]=_bundle.now();own["updated_at"]=_bundle.now()
                _write_roster(sync_folder,roster,key)
        except (ValueError,OSError):pass
        with _store.connection() as con:_store.delete_space(con.cursor(),space)
    _audit("sync_leave",f"Team sync space {space['uid']}: this device left")
    _event(_project_view(space["project_uid"]),"Team sync stopped on this device","The project stays here; the sync folder is left as it is.",space["uid"])
    return {"left":True}
def update_settings(space_id,patch):
    patch=patch if isinstance(patch,dict) else {}
    with _store.lock():
        with _store.connection() as con:
            cur=con.cursor()
            space=_store.space(cur,space_id)
            fields={}
            if "device_label" in patch:fields["device_label"]=_label(patch.get("device_label")) or operator_label()
            if any(key in patch for key in ("loot","secrets","personal")):fields["include"]=_include(patch,space["include"])
            _store.update_space(cur,space["id"],**fields)
    if "include" in fields:_audit("sync_settings",f"Team sync space {space['uid']}: loot {'on' if fields['include']['loot'] else 'off'}, secret values {'on' if fields['include']['secrets'] else 'off'}, OSINT personal data {'on' if fields['include']['personal'] else 'off'}")
    return status(space_id)
