import copy
from Cores.Services.osint import held as _held
from Cores.Services.osint import layers as _layers
from Cores.Services.osint import history as _history
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
from Cores.Services.osint import policy as _policy
from Cores.Services.osint import quick as _quick
from Cores.Services.osint import view as _view
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _profile_model
from Cores.Services.profiles import values as _values
ACTIONS=("keep","skip","merge")
RETYPE_TYPES=("person","email","phone","domain","host","account","username","asn","document","breach")
PASTE_TYPES=("email","phone","domain","host","account","username","asn")
PASTE_LINES_MAX=500
PASTE_LABEL="Pasted text"
VALUE_INTO={"employees":{"company.business_emails":"work_emails","company.main_phone_numbers":"work_phones"}}
MONITORS_MAX=50
REVIEW_LABEL="Kept from OSINT review"
def _audit(event,**fields):
    try:
        from Cores.Services import security_service as _security
        _security.log_osint_event(event,True,**fields)
    except Exception:pass
def _project_event(workspace_id,target_id,action,outcome):
    try:
        from Cores.Services import osint_glue as _glue
        _glue.project_event_review(workspace_id,target_id,action,outcome)
    except Exception:pass
def row_of(store,target_id):
    row=store.get_target(target_id)
    if row is None:raise ValueError("That profile is not in the active workspace.")
    return row
def _raise(message):
    if isinstance(message,list):raise ValueError("Some values could not be saved.")
    raise ValueError(str(message or "The profile could not be saved."))
def locate(profile,ref):
    parsed=_model.parse_ref(ref)
    if parsed["kind"]=="rec":
        record=_profile_model._find_record(profile,parsed["section"],parsed["id"])
        return {"record":record,"entry":None,"container":None,"key":None} if record is not None else None
    if parsed["kind"]!="val":return None
    spec=_catalog.field(parsed["path"])
    if not spec:return None
    containers=[(record.get("fields") or {},spec["id"],record) for record in profile["records"].get(spec["section"]) or [] if isinstance(record,dict)] if spec.get("repeatable") else [(profile["fields"],spec["path"],None)]
    for container,key,record in containers:
        for entry in _model.entries(container.get(key)):
            if entry.get("id")==parsed["id"]:return {"record":record,"entry":entry,"container":container,"key":key}
    return None
def _mutate(store,target_id,change,source="manual"):
    snapshots={}
    def wrapped(work):
        snapshots["before"]=_history.snapshot(work)
        result=change(work)
        snapshots["after"]=_history.snapshot(work)
        return result
    ok,message,result=store.mutate(target_id,wrapped,source)
    if not ok:_raise(message)
    return result,_history.diff(snapshots["before"],snapshots["after"])
def _known_refs(store,target_id):
    projection=_view.project(row_of(store,target_id),store.profile_id)
    return set(projection.entities),projection
def _check_ref(store,ref,known,root):
    if ref.startswith(("rec:","val:")) or ref==root:
        if ref not in known:raise ValueError("That entity is not in this profile.")
        return
    if ref.startswith("tgt:") and store.get_target(ref[4:]) is None:raise ValueError("That profile is not in the active workspace.")
def link_add(store,target_id,from_ref,to_ref,relation,confidence="",note="",by="operator"):
    from_ref=_model.clean_ref(from_ref);to_ref=_model.clean_ref(to_ref);relation=_model.clean_relation(relation);level=_model.clean_confidence(confidence);note=_model.clean_note(note)
    _policy.require_write(store.profile_id,target_id)
    known,projection=_known_refs(store,target_id)
    for ref in (from_ref,to_ref):_check_ref(store,ref,known,projection.root)
    link=_links.add(store.profile_id,target_id,from_ref,to_ref,relation,level,note,"ai" if by=="ai" else "manual","","ai" if by=="ai" else "operator")
    _audit("osint_link",action="add",profile=target_id,relation=relation,count=1)
    return link
def link_remove(store,target_id,link_id):
    link_id=_model.clean_ids([link_id],1)[0]
    row_of(store,target_id)
    removed=_links.remove(store.profile_id,target_id,link_id)
    if removed:_audit("osint_link",action="remove",profile=target_id,count=1)
    return {"removed":removed,"id":link_id}
def link_note(store,target_id,link_id,note):
    link_id=_model.clean_ids([link_id],1)[0];note=_model.clean_note(note)
    _policy.require_write(store.profile_id,target_id)
    row_of(store,target_id)
    link=_links.set_note(store.profile_id,target_id,link_id,note)
    if link is None:raise ValueError("That link is not stored in this profile. Only saved links carry an explanation.")
    _audit("osint_link",action="changed",profile=target_id,relation=link["relation"],count=1)
    return _layers.decorate(link)
def link_accept(store,target_id,link_id):
    link_id=_model.clean_ids([link_id],1)[0]
    _policy.require_write(store.profile_id,target_id)
    row_of(store,target_id)
    link=_links.accept(store.profile_id,target_id,link_id)
    if link is None:raise ValueError("That link is not waiting to be accepted.")
    _audit("osint_link",action="accept",profile=target_id,relation=link["relation"],count=1)
    return _layers.decorate(link)
def set_confidence(store,target_id,refs,level):
    refs=_model.clean_refs(refs);level=_model.clean_confidence(level)
    _policy.require_write(store.profile_id,target_id)
    state={"changed":0,"missing":0}
    def change(work):
        profile=_profile_model.ensure_profile(work)
        for ref in refs:
            found=locate(profile,ref)
            if found is None:
                state["missing"]+=1;continue
            item=found["entry"] if found["entry"] is not None else found["record"]
            if _profile_model.confidence_of(item)!=level:
                _profile_model.set_confidence(item,level);state["changed"]+=1
        return dict(state)
    result,_changes=_mutate(store,target_id,change)
    if result["changed"]:
        with _model.connection() as con:_history.record(store.profile_id,target_id,[{"ref":ref,"path":"confidence","change":"changed","old_value":"","new_value":level} for ref in refs[:500]],"manual","","operator",con)
    return result
def _merge_records(profile,section_id,keep,drop):
    moved={}
    keep_fields=keep.setdefault("fields",{})
    for field_id,stored in (drop.get("fields") or {}).items():
        spec=_catalog.field(section_id+"."+str(field_id))
        if not spec:continue
        incoming=_model.entries(stored)
        current=_model.entries(keep_fields.get(field_id))
        if _values.is_list_type(spec.get("type")):
            keys={_values.dedupe_key(spec["type"],entry.get("value")):entry for entry in current}
            for entry in incoming:
                key=_values.dedupe_key(spec["type"],entry.get("value"))
                if key in keys:
                    moved[entry.get("id")]=(section_id+"."+field_id,keys[key].get("id"));continue
                if len(current)>=_values.list_max(spec["type"],spec):continue
                current.append(copy.deepcopy(entry));keys[key]=current[-1]
            if current:keep_fields[field_id]=current
        elif not current and incoming:keep_fields[field_id]=copy.deepcopy(incoming[0])
        elif incoming:moved[incoming[0].get("id")]=(section_id+"."+field_id,current[0].get("id"))
    labels={(str(item.get("label")),str(item.get("value"))) for item in keep.get("extra") or [] if isinstance(item,dict)}
    for item in drop.get("extra") or []:
        if isinstance(item,dict) and (str(item.get("label")),str(item.get("value"))) not in labels:keep.setdefault("extra",[]).append(copy.deepcopy(item))
    if _model.confidence_rank(_profile_model.confidence_of(drop))>_model.confidence_rank(_profile_model.confidence_of(keep)):_profile_model.set_confidence(keep,_profile_model.confidence_of(drop))
    for spec in _catalog.fields():
        if spec.get("ref")!=section_id:continue
        holders=[profile["fields"]] if not spec.get("repeatable") else [record.get("fields") or {} for record in profile["records"].get(spec["section"]) or [] if isinstance(record,dict)]
        key=spec["path"] if not spec.get("repeatable") else spec["id"]
        for holder in holders:
            stored=holder.get(key)
            if isinstance(stored,dict) and stored.get("value")==drop["id"]:stored["value"]=keep["id"]
            elif isinstance(stored,list):
                seen=set();kept=[]
                for entry in stored:
                    if isinstance(entry,dict) and entry.get("value")==drop["id"]:entry["value"]=keep["id"]
                    marker=entry.get("value") if isinstance(entry,dict) else entry
                    if marker in seen:continue
                    seen.add(marker);kept.append(entry)
                holder[key]=kept
    records=profile["records"].get(section_id) or []
    profile["records"][section_id]=[record for record in records if not (isinstance(record,dict) and record.get("id")==drop["id"])]
    keep["updated_at"]=_model.now()
    return moved
def merge(store,target_id,keep_ref,drop_ref):
    keep_ref=_model.clean_ref(keep_ref);drop_ref=_model.clean_ref(drop_ref)
    if keep_ref==drop_ref:raise ValueError("Choose two different entities to merge.")
    keep_parsed=_model.parse_ref(keep_ref);drop_parsed=_model.parse_ref(drop_ref)
    if keep_parsed["kind"]!=drop_parsed["kind"] or keep_parsed["kind"] not in ("rec","val"):raise ValueError("Merge two records of the same kind, or two values.")
    if keep_parsed["kind"]=="rec" and keep_parsed["section"]!=drop_parsed["section"]:raise ValueError("Merge two records of the same kind.")
    _policy.require_write(store.profile_id,target_id)
    known,projection=_known_refs(store,target_id)
    for ref in (keep_ref,drop_ref):
        if ref not in known:raise ValueError("That entity is not in this profile.")
    if projection.entities[keep_ref]["type"]!=projection.entities[drop_ref]["type"]:raise ValueError("Merge two entities of the same type.")
    def change(work):
        profile=_profile_model.ensure_profile(work)
        if keep_parsed["kind"]=="rec":
            keep=_profile_model._find_record(profile,keep_parsed["section"],keep_parsed["id"]);drop=_profile_model._find_record(profile,drop_parsed["section"],drop_parsed["id"])
            if keep is None or drop is None:raise ValueError("That entity is not in this profile.")
            return _merge_records(profile,keep_parsed["section"],keep,drop)
        found=locate(profile,drop_ref)
        if found is None:raise ValueError("That entity is not in this profile.")
        stored=found["container"].get(found["key"])
        if isinstance(stored,dict):found["container"].pop(found["key"],None)
        else:
            kept=[entry for entry in _model.entries(stored) if entry.get("id")!=drop_parsed["id"]]
            if kept:found["container"][found["key"]]=kept
            else:found["container"].pop(found["key"],None)
        return {}
    moved,changes=_mutate(store,target_id,change)
    with _model.connection() as con:
        _links.replace_ref(store.profile_id,target_id,drop_ref,keep_ref,con)
        for old_id,(path,new_id) in (moved or {}).items():
            if old_id and new_id:_links.replace_ref(store.profile_id,target_id,_model.value_ref(path,old_id),_model.value_ref(path,new_id),con)
        _links.prune(store.profile_id,target_id,set(_view.project(row_of(store,target_id)).entities),con)
        _history.record(store.profile_id,target_id,changes,"manual","","operator",con)
    _audit("osint_review",action="merge",profile=target_id,kept=1,skipped=0)
    return {"kept":keep_ref,"dropped":drop_ref,"moved_values":len(moved or {})}
def held_list(store,target_id):
    row_of(store,target_id)
    items=_held.list_for(store.profile_id,target_id)
    return {"items":items,"counts":_held.counts(store.profile_id,target_id),"keep_reasons":list(_policy.KEEP_REASONS),"reason_text":dict(_held.REASON_TEXT)}
def _split_ids(ids):
    if isinstance(ids,(str,int)) and not isinstance(ids,bool):ids=[ids]
    if not isinstance(ids,(list,tuple)) or not ids:raise ValueError("Choose at least one item.")
    if len(ids)>_model.IDS_MAX:raise ValueError(f"Choose at most {_model.IDS_MAX} items at a time.")
    numbers=[];refs=[]
    for item in ids:
        text=str(item).strip()
        if text.isdigit():numbers.append(item)
        else:refs.append(text)
    return _model.clean_ids(numbers) if numbers else [],_model.clean_refs(refs) if refs else []
def _merge_batch(into,part):
    for path,items in (part.get("fields") or {}).items():
        if isinstance(items,list):into["fields"].setdefault(path,[]).extend(items)
        else:into["fields"].setdefault(path,[]).append(items)
    for section,items in (part.get("records") or {}).items():
        if isinstance(items,list):into["records"].setdefault(section,[]).extend(item for item in items if isinstance(item,dict))
def _redirect(batch,into_ref):
    parsed=_model.parse_ref(into_ref)
    if parsed["kind"]!="rec":raise ValueError("Merge into a record such as a person or a domain.")
    items=(batch.get("records") or {}).get(parsed["section"]) or []
    if items:
        for item in items:
            item.pop("match",None);item["record_id"]=parsed["id"]
        batch["records"]={parsed["section"]:items}
        batch["fields"]={}
        return True
    moved={}
    for path,field_id in VALUE_INTO.get(parsed["section"],{}).items():
        values=(batch.get("fields") or {}).get(path)
        values=values if isinstance(values,list) else [values] if values else []
        if values:moved.setdefault(field_id,[]).extend(values)
    if not moved:return False
    batch["records"]={parsed["section"]:[{"record_id":parsed["id"],"fields":moved}]}
    batch["fields"]={}
    return True
def _keep_held(store,target_id,rows,into_ref="",by="operator"):
    from Cores.Services.profiles import ingest as _ingest
    groups={};skipped=[];kept=[]
    for row in rows:
        batch=copy.deepcopy(row.get("batch") or {})
        if not batch or (into_ref and not _redirect(batch,into_ref)):
            skipped.append(row["id"]);continue
        group=groups.setdefault(row.get("source") or "manual",{"fields":{},"records":{}})
        _merge_batch(group,batch);kept.append(row["id"])
    imports=[]
    for source,part in groups.items():
        clean=_ingest.normalize_batch({"source":source,"format":"review","label":REVIEW_LABEL,"fields":part["fields"],"records":part["records"]})
        summary=_policy.commit(store,target_id,clean,"ai" if by=="ai" else "operator",False,by=="ai",None,False)
        imports.append(summary["import_id"])
    return kept,skipped,imports
def _clear_unchecked(store,target_id,refs,remove,captured=None):
    state={"done":0,"missing":0}
    def change(work):
        profile=_profile_model.ensure_profile(work)
        projection=_view.project(copy.deepcopy(work)) if captured is not None else None
        for ref in refs:
            found=locate(profile,ref)
            if found is None:
                state["missing"]+=1;continue
            if not remove:
                item=found["entry"] if found["entry"] is not None else found["record"]
                item.pop("unchecked",None)
                if found["entry"] is None:
                    for stored in (item.get("fields") or {}).values():
                        for entry in _model.entries(stored):entry.pop("unchecked",None)
                state["done"]+=1;continue
            parsed=_model.parse_ref(ref)
            if captured is not None:
                from Cores.Services.osint import recycle as _recycle
                captured.append(_recycle.capture(projection,found,ref))
            if parsed["kind"]=="rec":
                if _profile_model.remove_record(work,parsed["section"],parsed["id"]):state["done"]+=1
                continue
            stored=found["container"].get(found["key"])
            if isinstance(stored,dict):found["container"].pop(found["key"],None)
            else:
                kept=[entry for entry in _model.entries(stored) if entry.get("id")!=parsed["id"]]
                if kept:found["container"][found["key"]]=kept
                else:found["container"].pop(found["key"],None)
            state["done"]+=1
        return dict(state)
    result,changes=_mutate(store,target_id,change)
    if changes and _model.tables_ready():
        with _model.connection() as con:
            _history.record(store.profile_id,target_id,changes,"manual","","operator",con)
            if remove:_links.prune(store.profile_id,target_id,set(_view.project(row_of(store,target_id)).entities),con)
    return result
def review_decide(store,target_id,ids,action,reason="",into_ref="",by="operator"):
    action=_model.text(action,20).lower()
    if action not in ACTIONS:raise ValueError("Choose keep, skip or merge.")
    held_ids,refs=_split_ids(ids)
    row_of(store,target_id)
    reason=_model.text(reason,40).lower()
    into_ref=_model.clean_ref(into_ref) if into_ref else ""
    if action=="merge" and not into_ref:raise ValueError("Choose the entity to merge into.")
    if action=="merge" and into_ref not in _known_refs(store,target_id)[0]:raise ValueError("That entity is not in this profile.")
    out={"kept":0,"skipped":0,"merged":0,"not_keepable":0,"missing":0,"imports":[]}
    reasons={}
    if action in ("keep","merge"):_policy.require_write(store.profile_id,target_id)
    if held_ids:
        with _model.connection() as con:rows=_held.take(store.profile_id,target_id,held_ids,con)
        out["missing"]+=len(held_ids)-len(rows)
        for row in rows:reasons[row["reason"]]=reasons.get(row["reason"],0)+1
        if action=="skip":
            with _model.connection() as con:out["skipped"]+=_held.drop(store.profile_id,target_id,[row["id"] for row in rows],con)
        else:
            if reasons.get("personal") and reason not in _policy.KEEP_REASONS:raise ValueError("Say why you keep personal data: "+", ".join(_policy.KEEP_REASONS)+".")
            kept,skipped,imports=_keep_held(store,target_id,rows,into_ref if action=="merge" else "",by)
            with _model.connection() as con:_held.drop(store.profile_id,target_id,kept,con)
            out["merged" if action=="merge" else "kept"]+=len(kept);out["not_keepable"]+=len(skipped);out["imports"]+=imports
    if refs:
        if action=="merge":
            for ref in refs:
                if ref!=into_ref:
                    merge(store,target_id,into_ref,ref);out["merged"]+=1
        else:
            result=_clear_unchecked(store,target_id,refs,action=="skip")
            out["kept" if action=="keep" else "skipped"]+=result["done"];out["missing"]+=result["missing"]
    _audit("osint_review",action=action,profile=target_id,kept=out["kept"]+out["merged"],skipped=out["skipped"],reasons=sorted(reasons))
    _project_event(store.profile_id,target_id,action,out)
    return out
def review_retype(store,target_id,held_id,new_type):
    from Cores.Services.profiles import element_config as _element_config
    from Cores.Services.profiles import ingest as _ingest
    new_type=_model.text(new_type,30).lower()
    if new_type not in RETYPE_TYPES:raise ValueError("Choose one of: "+", ".join(RETYPE_TYPES)+".")
    ids=_model.clean_ids([held_id])
    row=row_of(store,target_id)
    _policy.require_write(store.profile_id,target_id)
    with _model.connection() as con:rows=_held.take(store.profile_id,target_id,ids,con)
    if not rows:raise ValueError("That held item is no longer waiting.")
    item=rows[0]
    if item["kind"] not in ("value","record") or item["reason"]=="conflict" or not item.get("batch"):raise ValueError("Only a held value or record can change its type.")
    if item["type"]==new_type:raise ValueError("That is its type already.")
    batch=_quick.entity_batch({"type":new_type,"value":_model.text(item["label"],300)})
    clean=_ingest.normalize_batch(dict(batch,source="manual",format="review",label=REVIEW_LABEL))
    work=copy.deepcopy(row)
    result=_ingest.run(work,clean,_profile_model.add_import(work,"manual","review",REVIEW_LABEL,"operator"),_element_config.load())
    if result["invalid"]:raise ValueError("That value is not a valid "+new_type+".")
    with _model.connection() as con:
        if not _held.retype(store.profile_id,target_id,item["id"],new_type,{"fields":clean["fields"],"records":clean["records"]},con):raise ValueError("That held item is no longer waiting.")
    _audit("osint_review",action="changed",profile=target_id,kept=0,skipped=0)
    return {"id":item["id"],"type":new_type,"from_type":item["type"]}
def paste_plan(row,lines):
    if isinstance(lines,str):lines=[lines]
    if not isinstance(lines,(list,tuple)) or not lines:raise ValueError("Choose at least one found item.")
    if len(lines)>PASTE_LINES_MAX:raise ValueError(f"Add at most {PASTE_LINES_MAX} found items at a time.")
    batch={};count=0;seen=set()
    for line in lines:
        parsed=_quick.parse(line)
        subject=parsed["subject"]
        if parsed["object"] is not None or subject["type"] not in PASTE_TYPES:raise ValueError("A found item is one of: "+", ".join(PASTE_TYPES)+".")
        key=(subject["type"],subject["value"].lower())
        if key in seen:continue
        seen.add(key)
        part,_link=_quick.plan(row,parsed)
        _quick._merge(batch,part);count+=1
    return batch,count
def paste_commit(store,target_id,lines,preview_only=False):
    from Cores.Services.profiles import ingest as _ingest
    row=row_of(store,target_id)
    batch,count=paste_plan(row,lines)
    clean=_ingest.normalize_batch(dict(batch,source="manual",format="paste",label=PASTE_LABEL,unchecked=True))
    screened=_policy.screen(row,clean,{})
    preview={"items":count,"held":[{"reason":item["reason"],"reason_text":_held.REASON_TEXT[item["reason"]],"label":item["label"]} for item in screened["held"]],"writable":_model.tables_ready() and _policy.authorization(store.profile_id,target_id)["state"]=="authorized"}
    if preview_only:return dict(preview,saved=False)
    summary=_policy.commit(store,target_id,clean,"operator",True,True,{})
    return dict(preview,saved=True,import_id=summary["import_id"],counts=summary["counts"],osint=summary["osint"])
def _feeds_profile(schedule,cache):
    from Cores.Services import run_schedules as _run_schedules
    if schedule.get("kind")=="rescan":return True
    chain_id=schedule.get("chain_id")
    if chain_id in cache:return cache[chain_id]
    try:
        if _run_schedules.has_diagram(chain_id):
            from Cores.Services import flow_service as _flow_service
            graph=_flow_service.get(int(chain_id))["graph"]
            found=any(isinstance(node,dict) and node.get("type")=="profile_ingest" for node in graph.get("nodes") or [])
        else:found=any(_run_schedules.is_scan_command(text) for text in _run_schedules.source_of("chain",chain_id)["texts"])
    except Exception:found=False
    cache[chain_id]=found
    return found
def monitors_by_target(workspace_id):
    try:
        from Cores.Services import run_schedules as _run_schedules
        rows=_run_schedules.list_schedules({"workspace_id":workspace_id})
    except Exception:return {}
    out={};cache={}
    for row in rows:
        if not _feeds_profile(row,cache):continue
        view={"id":row["id"],"name":_model.text(row.get("name"),120),"kind":row.get("kind",""),"enabled":bool(row.get("enabled")),"next_run_at":row.get("next_run_at") or "","last_run_at":row.get("last_run_at") or "","when":_model.text(row.get("spec_text"),120)}
        for found_id in row.get("target_ids") or []:out.setdefault(found_id,[]).append(view)
    return out
def monitors(store,target_id):
    row_of(store,target_id)
    items=monitors_by_target(store.profile_id).get(target_id,[])
    return {"items":items[:MONITORS_MAX],"total":len(items),"enabled":sum(1 for item in items if item["enabled"])}
def delete(store,target_id,refs,revision=None):
    refs=_model.clean_refs(refs,_model.IDS_MAX)
    if any(not ref.startswith(("rec:","val:","txt:")) for ref in refs):raise ValueError("Only records and values of this profile can be deleted.")
    row=row_of(store,target_id)
    notes=[ref for ref in refs if ref.startswith("txt:")]
    refs=[ref for ref in refs if not ref.startswith("txt:")]
    dropped=_drop_notes(store,target_id,notes) if notes else 0
    if not refs:
        _audit("osint_review",action="remove",profile=target_id,kept=0,skipped=dropped)
        return {"deleted":dropped,"recycled":0,"missing":len(notes)-dropped,"revision":int(row.get("revision") or 1)}
    if revision not in (None,""):
        try:wanted=int(revision)
        except (TypeError,ValueError):raise ValueError("The revision is a whole number.") from None
        if wanted!=int(row.get("revision") or 1):raise ValueError("This profile changed meanwhile. Reload it and try again.")
    known,_projection=_known_refs(store,target_id)
    missing=[ref for ref in refs if ref not in known]
    from Cores.Services.osint import recycle as _recycle
    captured=[]
    stored_links=_links.list_for(store.profile_id,target_id) if _model.tables_ready() else []
    result=_clear_unchecked(store,target_id,[ref for ref in refs if ref in known],True,captured) if len(missing)<len(refs) else {"done":0,"missing":0}
    recycled=_recycle.put(store.profile_id,target_id,row.get("name",""),captured,stored_links) if result["done"] else 0
    if result["done"] and _model.tables_ready():
        from Cores.Services.osint import images as _images
        with _model.connection() as con:_images.drop_refs(store.profile_id,target_id,[ref for ref in refs if ref in known],con)
    _audit("osint_review",action="remove",profile=target_id,kept=0,skipped=result["done"]+dropped)
    return {"deleted":result["done"]+dropped,"recycled":recycled,"missing":result["missing"]+len(missing)+len(notes)-dropped,"revision":int((row_of(store,target_id) or {}).get("revision") or 1)}
def _drop_notes(store,target_id,refs):
    from Cores.Services.osint import nodes as _nodes
    _model.require_unlocked()
    with _model.connection() as con:
        removed=_nodes.remove(store.profile_id,target_id,[_nodes.node_id_of(ref) for ref in refs],con)
        _links.drop_refs(store.profile_id,target_id,refs,con)
        con.execute("DELETE FROM OsintSuggestions WHERE workspace_id=? AND target_id=? AND ref IN ("+",".join("?" for _ref in refs)+")",[store.profile_id,target_id]+list(refs))
    return removed
def export_csv_file(store,target_id,path,mode="masked"):
    found=export_csv(store,target_id,mode)
    from Cores import crypto_store as _crypto_store
    with _crypto_store.atomic_write(path) as handle:handle.write(found["text"].encode("utf-8-sig"))
    return {"path":path,"rows":found["rows"],"mode":found["mode"]}
def quick_add(store,target_id,line,preview_only=False,by="operator"):
    from Cores.Services.profiles import ingest as _ingest
    parsed=_quick.parse(line)
    row=row_of(store,target_id)
    batch,link=_quick.plan(row,parsed)
    clean=_ingest.normalize_batch(dict(batch,source="ai" if by=="ai" else "manual",format="quick_add",label="AI Quick Add" if by=="ai" else "Quick Add"))
    screened=_policy.screen(row,clean,{"names_ok":True})
    preview={"parsed":parsed,"link":{"relation":link["relation"]} if link else None,"held":[{"reason":item["reason"],"reason_text":_held.REASON_TEXT[item["reason"]],"label":item["label"]} for item in screened["held"]],"sections":sorted(clean["records"]),"fields":sorted(clean["fields"]),"writable":_model.tables_ready() and _policy.authorization(store.profile_id,target_id)["state"]=="authorized"}
    if preview_only:return dict(preview,saved=False)
    summary=_policy.commit(store,target_id,clean,"ai" if by=="ai" else "operator",True,by=="ai",{"names_ok":True})
    stored=None
    if link:
        projection=_view.project(row_of(store,target_id))
        from_ref=_quick.find_ref(projection,link["from"]);to_ref=_quick.find_ref(projection,link["to"])
        if from_ref and to_ref and from_ref!=to_ref:stored=_links.add(store.profile_id,target_id,from_ref,to_ref,link["relation"],"","","ai" if by=="ai" else "manual",summary["import_id"],"ai" if by=="ai" else "operator")
    return dict(preview,saved=True,import_id=summary["import_id"],counts=summary["counts"],osint=summary["osint"],link=stored)
def export_csv(store,target_id,mode="masked"):
    mode=_model.text(mode,10).lower() or "masked"
    if mode not in ("masked","full"):raise ValueError("Choose masked or full.")
    row=row_of(store,target_id)
    text,rows=_view.csv_text(_view.project(row),mode)
    _audit("osint_export",mode=mode,format="csv",kind="view",values=rows)
    safe="".join(char if char.isalnum() or char in "-_" else "_" for char in _model.text(row.get("name"),60)) or "profile"
    return {"filename":"osint_"+safe+("_full" if mode=="full" else "_masked")+".csv","text":text,"rows":rows,"mode":mode}
def overview(store):
    rows=[row for row in getattr(store,"targets",[]) if isinstance(row,dict) and not row.get("archived_at")][:500]
    counts={}
    watched=monitors_by_target(store.profile_id)
    if _model.tables_ready():
        with _model.connection() as con:
            for target_id,number in con.execute("SELECT target_id,COUNT(*) FROM OsintHeld WHERE workspace_id=? AND expires_at>? GROUP BY target_id",(store.profile_id,_model.now())).fetchall():counts[target_id]=int(number)
    items=[]
    states=_policy.authorizations(store.profile_id)
    for row in rows:
        projection=_view.project(copy.deepcopy(row))
        by_type={}
        for entity in projection.entities.values():
            if entity["ref"]!=projection.root:by_type[entity["type"]]=by_type.get(entity["type"],0)+1
        state=states.get(projection.target_id) or _policy._blank_authorization()
        items.append({"target_id":projection.target_id,"name":row.get("name",""),"kind":row.get("kind",""),"counts":by_type,"total":sum(by_type.values()),"review":{"held":counts.get(projection.target_id,0),"unchecked":sum(1 for entity in projection.entities.values() if entity["review"])},"authorization":state["state"],"retention_date":state["retention_date"],"monitors":{"total":len(watched.get(projection.target_id,[])),"enabled":sum(1 for item in watched.get(projection.target_id,[]) if item["enabled"])}})
    return {"items":items}
