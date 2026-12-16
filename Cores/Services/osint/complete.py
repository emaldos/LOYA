from Cores.Services.osint import detect as _detect
from Cores.Services.osint import model as _model
from Cores.Services.profiles import catalog as _catalog
EXPECTED={"person":("job_title","work_emails","work_phones","professional_profiles","work_account_names"),"account":("platform","handle","profile_url","account_type","employee"),"username":("account_type","directory","domain_or_tenant","account_owner"),"domain":("registrar","expiry_date","registration_date","name_servers","mail_providers"),"host":("ipv4_addresses","hostnames","operating_system","host_type"),"asn":("holder","country","registry","ranges"),"certificate":("issuer","valid_until","valid_from","subject_alt_names","sha256_fingerprint"),"document":("document_type","publisher","publication_date","public_url","authors"),"image":("document_type","software","file_hash","evidence_uid"),"breach":("breach_date","data_classes","source_reference","verification"),"finding":("severity","status"),"organization":("legal_name","domains","websites","industry","country"),"target":("domains","websites")}
ROOT_PATHS={"legal_name":"company.legal_name","domains":"online.domains","websites":"online.websites","industry":"company.industry","country":"company.country"}
TEXT_MISSING=("Type",)
OWNED_TYPES=("email","phone","username","account")
OWNER_RELATIONS=("has_email","has_phone","has_account","uses_username")
GENERIC_TYPES=("person","email","phone","username","account","domain","host","asn","certificate","document","image","breach")
LEAST_MAX=5
MISSING_TOP_MAX=8
TAG_FIELDS_MAX=40
def field_label(entity,field_id):
    path=ROOT_PATHS.get(field_id,"") if entity["type"] in ("organization","target") and not entity.get("section") else str(entity.get("section") or "")+"."+field_id
    spec=_catalog.field(path) if path else None
    return str((spec or {}).get("label") or field_id.replace("_"," ").capitalize())
def owned_refs(workspace_id,projection):
    out=set()
    try:
        from Cores.Services.osint import links as _links
        stored=_links.list_for(workspace_id,projection.target_id) if workspace_id else []
    except Exception:stored=[]
    for link in list(projection.links)+list(stored):
        if link["relation"] in OWNER_RELATIONS:out.add(link["to"])
    return out
def score(entity,owned=None):
    kind=entity["type"]
    if kind=="text":return 0,list(TEXT_MISSING)
    names=() if entity.get("path") else EXPECTED.get(kind,())
    fields=entity.get("fields") or {}
    missing=[field_label(entity,name) for name in names if fields.get(name) in (None,"",[])]
    total=len(names)+1
    if kind in GENERIC_TYPES:
        total+=2
        if not entity.get("sources"):missing.append("Source")
        if entity.get("confidence") in (None,"","unrated"):missing.append("Confidence")
        if kind in OWNED_TYPES and owned is not None:
            total+=1
            if entity["ref"] not in owned:missing.append("Owner")
    return round(100*(total-len(missing))/total),missing
def handle_of(entity):
    kind=entity["type"]
    raw=""
    if kind=="account":raw=str((entity.get("fields") or {}).get("handle") or "")
    elif kind=="username":raw=entity["label"]
    elif kind=="text" and entity["label"].startswith("@"):
        found=_detect.best(entity["label"])
        raw=found["normalized"] if found and found["kind"]=="handle" else ""
    raw=raw.strip().lstrip("@")
    return "@"+raw if raw and " " not in raw and len(raw)<=64 else ""
def tags_of(entity):
    parts=[]
    for value in list((entity.get("fields") or {}).values())[:TAG_FIELDS_MAX]:
        for item in value if isinstance(value,list) else [value]:
            if isinstance(item,str) and "#" in item:parts.append(item)
    return _detect.tags_of("\n".join(parts)) if parts else []
def enrich(entity,thumbs=(),owned=None):
    completeness,missing=score(entity,owned)
    entity["completeness"]=completeness
    entity["missing"]=missing
    entity["thumbnail"]=entity["ref"] in thumbs
    entity["handle"]=handle_of(entity)
    entity["tags"]=tags_of(entity)
    entity["to_sort"]=entity["type"]=="text"
    return entity
def thumb_refs(workspace_id,target_id):
    try:
        from Cores.Services.osint import images as _images
        return _images.refs(workspace_id,target_id)
    except Exception:return set()
def decorate_nodes(workspace_id,projection,nodes):
    thumbs=thumb_refs(workspace_id,projection.target_id)
    owned=owned_refs(workspace_id,projection)
    for node in nodes:
        entity=projection.entities.get(node.get("id"))
        if entity is None:continue
        completeness,_missing=score(entity,owned)
        node["completeness"]=completeness
        node["thumbnail"]=entity["ref"] in thumbs
        node["to_sort"]=entity["type"]=="text"
        node["handle"]=handle_of(entity)
    return nodes
def summary(workspace_id,projection,held=0,suggestions=0):
    counts={};sums={};missing={};scored=[]
    owned=owned_refs(workspace_id,projection)
    to_sort=0;unchecked=0
    for ref,entity in projection.entities.items():
        if ref==projection.root:continue
        kind=entity["type"]
        counts[kind]=counts.get(kind,0)+1
        if entity.get("review"):unchecked+=1
        if kind=="text":
            to_sort+=1;continue
        completeness,lacking=score(entity,owned)
        total,number=sums.get(kind,(0,0))
        sums[kind]=(total+completeness,number+1)
        for label in lacking:missing[(kind,label)]=missing.get((kind,label),0)+1
        if lacking:scored.append((completeness,entity["label"].lower(),{"ref":ref,"type":kind,"label":entity["label"],"personal":kind in _model.PERSONAL_LABEL_TYPES,"completeness":completeness,"missing":lacking}))
    scored.sort(key=lambda item:item[:2])
    every=[value for value in sums.values()]
    overall=round(sum(total for total,_number in every)/sum(number for _total,number in every)) if every else 100
    top=sorted(missing.items(),key=lambda item:(-item[1],item[0]))[:MISSING_TOP_MAX]
    root_completeness,root_missing=score(projection.entities[projection.root])
    return {"target_id":projection.target_id,"total":sum(counts.values()),"counts":counts,"completeness":{"overall":overall,"by_type":{kind:round(total/number) for kind,(total,number) in sums.items()},"profile":root_completeness,"profile_missing":root_missing},"to_sort":to_sort,"unchecked":unchecked,"held":int(held),"suggestions":int(suggestions),"missing_top":[{"type":kind,"label":label,"count":number} for (kind,label),number in top],"least_complete":[item[2] for item in scored[:LEAST_MAX]]}
