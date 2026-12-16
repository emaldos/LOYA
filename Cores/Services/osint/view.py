import csv,hashlib,io,ipaddress
from Cores.Services.osint import held as _held
from Cores.Services.osint import history as _history
from Cores.Services.osint import links as _links
from Cores.Services.osint import complete as _complete
from Cores.Services.osint import model as _model
from Cores.Services.osint import nodes as _nodes
from Cores.Services.osint import policy as _policy
from Cores.Services.profiles import catalog as _catalog
from Cores.Services.profiles import model as _profile_model
from Cores.Services.profiles import values as _values
ENTITIES_MAX=5000
DERIVED_MAX=5000
GROUP_PAIRS_MAX=20
TIMELINE_MAX=2000
DETAIL_HISTORY_MAX=500
CSV_COLUMNS=("Type","Label","Key field","Sources","Confidence","First seen","Last seen","Review")
SECTION_TYPES={"employees":"person","social_accounts":"account","identity":"username","domains":"domain","hosts":"host","asns":"asn","certificates":"certificate","documents":"document","breaches":"breach","findings":"finding"}
KEY_FIELDS={"person":("job_title","work_emails"),"account":("platform","handle"),"username":("account_type","directory"),"domain":("registrar","expiry_date"),"host":("ipv4_addresses","hostnames"),"asn":("holder","country"),"certificate":("issuer","valid_until"),"document":("document_type","publisher"),"image":("document_type","software"),"breach":("breach_date","data_classes"),"finding":("severity","status"),"organization":("legal_name","domains"),"target":("domains","websites")}
VALUE_TYPES={"company.business_emails":"email","company.main_phone_numbers":"phone","online.domains":"domain","network.subdomains":"domain","network.ipv4_addresses":"host","network.ipv6_addresses":"host","network.asn":"asn","employees.work_emails":"email","employees.work_phones":"phone","employees.work_account_names":"username","domains.subdomains":"domain"}
ROOT_FIELDS=("company.company_name","company.legal_name","company.registration_number","company.industry","company.headquarters","company.country","online.websites","online.domains")
FILTER_KEYS=("types","sources","confidence","review","query","seen_after","origins","include_derived","limit","offset")
def _short(*parts):return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:12]
def _value(entry):return _model.stored_value(entry)
def _stamp(item,*keys):
    for key in keys:
        value=item.get(key) if isinstance(item,dict) else None
        if isinstance(value,str) and value:return value
    return ""
class Projection:
    def __init__(self,row):
        self.row=row
        self.profile=_profile_model.ensure_profile(row)
        self.target_id=str(row.get("id") or "")
        self.root=_model.target_ref(self.target_id)
        self.entities={}
        self.links=[]
        self.derived=[]
        self.link_ids=set()
        self.names={}
        self.titles={}
        self.parents={}
        self.import_ids={}
        self.import_order={str(item.get("id")):position for position,item in enumerate(self.profile.get("imports") or []) if isinstance(item,dict) and item.get("id")}
        for section_id,records in self.profile["records"].items():
            section=_catalog.section(section_id) or {}
            for record in records or []:
                if isinstance(record,dict) and isinstance(record.get("id"),str):self.titles[(section_id,record["id"])]=self._title(section,record)
        self._root()
        self._records()
        self._values()
        self._derive()
    def _title(self,section,record):
        found=_model.entries((record.get("fields") or {}).get(section.get("title_field")))
        return _value(found[0]) if found else ""
    def _display(self,spec,stored):
        values=[]
        for entry in _model.entries(stored):
            if spec.get("type") in ("record_ref","record_ref_list"):values.append(self.titles.get((spec.get("ref",""),_value(entry)),""))
            else:values.append(_value(entry))
        values=[value for value in values if value]
        if not values:return None
        return values if _values.is_list_type(spec.get("type")) else values[0]
    def _provenance(self,owner,items):
        sources=set();first=[];last=[];review=False;imports=set()
        for item in [owner]+list(items):
            if not isinstance(item,dict):continue
            seen=item.get("seen_by") if isinstance(item.get("seen_by"),list) else []
            sources.update(str(source) for source in seen if source)
            if item.get("source"):sources.add(str(item["source"]))
            stamp=_stamp(item,"added_at","created_at")
            if stamp:first.append(stamp)
            stamp=_stamp(item,"last_seen_at","updated_at","added_at")
            if stamp:last.append(stamp)
            if item.get("unchecked"):review=True
            if item.get("import_id"):imports.add(str(item["import_id"]))
        return {"sources":sorted(sources),"confidence":_profile_model.confidence_of(owner),"first_seen":min(first) if first else "","last_seen":max(last) if last else "","review":review,"imports":imports}
    def _add(self,ref,type_name,label,section,path,fields,owner,items,key=""):
        if ref in self.entities or len(self.entities)>=ENTITIES_MAX:return ref in self.entities
        provenance=self._provenance(owner,items)
        self.import_ids[ref]=provenance.pop("imports")
        entity={"ref":ref,"type":type_name,"label":label or "(untitled)","section":section,"path":path,"fields":fields,"key":type_name+":"+(key or label).lower(),"loot":0,"import_id":max(self.import_ids[ref],key=lambda import_id:self.import_order.get(import_id,-1)) if self.import_ids[ref] else ""}
        entity.update(provenance)
        self.entities[ref]=entity
        return True
    def link(self,from_ref,to_ref,relation,origin="structural",rule="",confidence="unrated"):
        if from_ref==to_ref:return
        from_ref,to_ref=_model.ordered(from_ref,to_ref,relation)
        item={"id":("s:" if origin=="structural" else "d:")+_short(from_ref,relation,to_ref,rule),"from":from_ref,"to":to_ref,"relation":relation,"origin":origin,"confidence":confidence}
        if item["id"] in self.link_ids:return
        self.link_ids.add(item["id"])
        if rule:item["rule"]=rule
        if origin=="derived":
            if len(self.derived)<DERIVED_MAX:self.derived.append(item)
        else:self.links.append(item)
    def _root(self):
        kind=self.row.get("kind") or ""
        fields={};items=[]
        for path in ROOT_FIELDS:
            spec=_catalog.field(path)
            stored=self.profile["fields"].get(path)
            shown=self._display(spec,stored) if spec else None
            if shown is not None:fields[path.split(".",1)[1]]=shown
            items.extend(_model.entries(stored))
        label=fields.get("company_name") or self.row.get("name") or ""
        self._add(self.root,"organization" if kind in ("organization","custom") else "target",label,"","",fields,{"created_at":self.row.get("created",""),"updated_at":self.row.get("updated","")},items,self.target_id)
        self.entities[self.root]["review"]=False
    def _record_fields(self,section,record):
        out={}
        for field_id,stored in (record.get("fields") or {}).items():
            spec=_catalog.field(section["id"]+"."+str(field_id))
            if not spec:continue
            shown=self._display(spec,stored)
            if shown is not None:out[field_id]=shown
        extra=[str(item.get("label") or "")+": "+str(item.get("value") or "") for item in record.get("extra") or [] if isinstance(item,dict)]
        if extra:out["extra"]=extra
        return out
    def _record_entity(self,section_id,record):
        section=_catalog.section(section_id) or {"id":section_id}
        fields=self._record_fields(section,record)
        type_name=SECTION_TYPES[section_id]
        if section_id=="documents" and fields.get("document_type")=="Image":type_name="image"
        items=[entry for stored in (record.get("fields") or {}).values() for entry in _model.entries(stored)]
        ref=_model.record_ref(section_id,record["id"])
        title=self.titles.get((section_id,record["id"]),"")
        self._add(ref,type_name,title,section_id,"",fields,record,items)
        if section_id=="breaches":self.entities.get(ref,{})["loot"]=len(fields.get("loot_ids") or [])
        return ref
    def _value_entity(self,path,entry,owner_ref="",relation=""):
        if not isinstance(entry.get("id"),str) or not entry["id"]:return ""
        type_name=VALUE_TYPES[path]
        label=_value(entry)
        dedupe=(type_name,label.lower().lstrip("*."))
        if type_name in ("domain","host","asn") and dedupe in self.names:
            ref=self.names[dedupe]
        else:
            ref=_model.value_ref(path,entry["id"])
            self._add(ref,type_name,label,path.split(".",1)[0],path,{"value":label},entry,[entry])
            self.names.setdefault(dedupe,ref)
        if owner_ref and relation:self.link(owner_ref,ref,relation)
        return ref
    def _ref_of(self,section_id,record_id):return _model.record_ref(section_id,record_id) if (section_id,record_id) in self.titles else ""
    def _records(self):
        records=self.profile["records"]
        for section_id in ("employees","identity","social_accounts","domains","hosts","asns","certificates","documents","breaches","findings"):
            for record in records.get(section_id) or []:
                if isinstance(record,dict) and isinstance(record.get("id"),str):
                    ref=self._record_entity(section_id,record)
                    entity=self.entities.get(ref)
                    if entity is None:continue
                    if section_id in ("domains","hosts","asns"):
                        key=entity["label"].lower().lstrip("*.")
                        self.names.setdefault((entity["type"],key),ref)
                        if section_id=="hosts":
                            for name in (entity["fields"].get("ipv4_addresses") or [])+(entity["fields"].get("ipv6_addresses") or []):self.names.setdefault(("host",name.lower()),ref)
        for record in records.get("employees") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            person=_model.record_ref("employees",record["id"])
            self.link(person,self.root,"works_for")
            fields=record.get("fields") or {}
            for entry in _model.entries(fields.get("work_emails")):self._value_entity("employees.work_emails",entry,person,"has_email")
            for entry in _model.entries(fields.get("work_phones")):self._value_entity("employees.work_phones",entry,person,"has_phone")
            for entry in _model.entries(fields.get("work_account_names")):self._value_entity("employees.work_account_names",entry,person,"uses_username")
        for record in records.get("identity") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            owner=self._ref_of("employees",_value((_model.entries((record.get("fields") or {}).get("account_owner")) or [{}])[0]))
            if owner:self.link(owner,_model.record_ref("identity",record["id"]),"uses_username")
        for record in records.get("social_accounts") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            owner=self._ref_of("employees",_value((_model.entries((record.get("fields") or {}).get("employee")) or [{}])[0]))
            self.link(owner or self.root,_model.record_ref("social_accounts",record["id"]),"has_account")
        for record in records.get("domains") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            ref=_model.record_ref("domains",record["id"])
            self.link(self.root,ref,"owns_domain")
            for entry in _model.entries((record.get("fields") or {}).get("subdomains")):self._value_entity("domains.subdomains",entry,ref,"related_to")
        for record in records.get("certificates") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            ref=_model.record_ref("certificates",record["id"]);fields=record.get("fields") or {}
            for field_id,section_id in (("linked_domain","domains"),("linked_host","hosts")):
                target=self._ref_of(section_id,_value((_model.entries(fields.get(field_id)) or [{}])[0]))
                if target:self.link(ref,target,"issued_for")
        for record in records.get("breaches") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            ref=_model.record_ref("breaches",record["id"]);fields=record.get("fields") or {}
            for field_id,section_id in (("affected_employees","employees"),("affected_accounts","identity")):
                for entry in _model.entries(fields.get(field_id)):
                    owner=self._ref_of(section_id,_value(entry))
                    if owner:self.link(owner,ref,"appears_in")
        for record in records.get("findings") or []:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str):continue
            ref=_model.record_ref("findings",record["id"])
            for entry in _model.entries((record.get("fields") or {}).get("affected_hosts")):
                host=self._ref_of("hosts",_value(entry))
                if host:self.link(ref,host,"mentions")
    def _values(self):
        fields=self.profile["fields"]
        for path,relation in (("company.business_emails","has_email"),("company.main_phone_numbers","has_phone"),("online.domains","owns_domain"),("network.subdomains",""),("network.ipv4_addresses",""),("network.ipv6_addresses",""),("network.asn","")):
            for entry in _model.entries(fields.get(path)):
                ref=self._value_entity(path,entry,self.root if relation else "",relation)
                if path=="network.subdomains" and ref:
                    parent=self._parent_domain(_value(entry))
                    if parent and parent!=ref:self.link(parent,ref,"related_to")
        for ref,entity in list(self.entities.items()):
            if entity["type"]!="host":continue
            names=entity["fields"].get("hostnames") or []
            for name in names if isinstance(names,list) else [names]:
                domain=self.names.get(("domain",str(name).lower()))
                if domain:self.link(domain,ref,"resolves_to")
    def _parent_domain(self,name):
        labels=str(name).lower().lstrip("*.").split(".")
        for start in range(1,len(labels)-1):
            found=self.names.get(("domain",".".join(labels[start:])))
            if found:return found
        return ""
    def _derive(self):
        domains={entity["label"].lower().lstrip("*."):ref for ref,entity in self.entities.items() if entity["type"]=="domain"}
        for ref,entity in self.entities.items():
            if entity["type"]!="email":continue
            host=entity["label"].rpartition("@")[2].lower()
            target=domains.get(host) or self._parent_domain(host)
            if target:self.link(ref,target,"related_to","derived","email_domain")
        handles={}
        for ref,entity in self.entities.items():
            if entity["type"]=="account":
                for handle in [entity["fields"].get("handle")]:
                    if isinstance(handle,str) and handle.strip("@ "):handles.setdefault(handle.strip("@ ").lower(),[]).append(ref)
            elif entity["type"]=="username":handles.setdefault(entity["label"].strip("@ ").lower(),[]).append(ref)
        for refs in handles.values():
            for position,first in enumerate(refs[:GROUP_PAIRS_MAX]):
                for second in refs[position+1:GROUP_PAIRS_MAX]:self.link(first,second,"related_to","derived","same_username")
        people={}
        for ref,entity in self.entities.items():
            if entity["type"]=="person":
                for name in (entity["label"],entity["fields"].get("preferred_name")):
                    if isinstance(name,str) and name.strip():people.setdefault(name.strip().lower(),ref)
            elif entity["type"]=="username":people.setdefault(entity["label"].strip().lower(),ref)
        for ref,entity in self.entities.items():
            if entity["type"] not in ("document","image"):continue
            for author in entity["fields"].get("authors") or []:
                person=people.get(str(author).strip().lower())
                if person:self.link(person,ref,"authored","derived","document_author")
        networks=[]
        for ref,entity in self.entities.items():
            if entity["type"]!="asn":continue
            for cidr in entity["fields"].get("ranges") or []:
                try:networks.append((ipaddress.ip_network(cidr,strict=False),ref))
                except ValueError:continue
        addresses={}
        for ref,entity in self.entities.items():
            if entity["type"]!="host":continue
            found=(entity["fields"].get("ipv4_addresses") or [])+(entity["fields"].get("ipv6_addresses") or []) if entity["section"]=="hosts" else [entity["label"]]
            for text in found:
                try:address=ipaddress.ip_address(text)
                except ValueError:continue
                addresses.setdefault(str(address),[]).append(ref)
                for network,asn in networks:
                    if address.version==network.version and address in network:self.link(ref,asn,"announced_by","derived","ip_in_range")
        for refs in addresses.values():
            unique=list(dict.fromkeys(refs))
            for position,first in enumerate(unique[:GROUP_PAIRS_MAX]):
                for second in unique[position+1:GROUP_PAIRS_MAX]:self.link(first,second,"related_to","derived","shared_ip")
    def entity(self,ref):return self.entities.get(ref)
def attach_nodes(workspace_id,projection):
    try:found=_nodes.list_for(workspace_id,projection.target_id)
    except Exception:found=[]
    for node in found:
        if len(projection.entities)>=ENTITIES_MAX:break
        projection.entities[node["ref"]]=_nodes.entity_of(node)
        projection.import_ids[node["ref"]]=set()
    return projection
def project(row,workspace_id=""):
    projection=Projection(row)
    return attach_nodes(workspace_id,projection) if workspace_id else projection
def _list_filter(raw,allowed=None,limit=50):
    if raw in (None,"",[]):return []
    if isinstance(raw,str):raw=[raw]
    if not isinstance(raw,(list,tuple)) or len(raw)>limit:raise ValueError("A filter takes a short list.")
    out=[]
    for item in raw:
        text=_model.text(item,40).lower()
        if allowed is not None and text not in allowed:raise ValueError("Unknown filter value "+text+".")
        if text and text not in out:out.append(text)
    return out
def clean_filters(filters):
    filters=filters if isinstance(filters,dict) else {}
    unknown=[key for key in filters if key not in FILTER_KEYS]
    if unknown:raise ValueError("Unknown filter "+_model.text(unknown[0],40)+".")
    review=filters.get("review")
    if review not in (None,True,False):raise ValueError("The review filter is true, false or empty.")
    try:limit=int(filters.get("limit") or ENTITIES_MAX);offset=int(filters.get("offset") or 0)
    except (TypeError,ValueError):raise ValueError("Limit and offset are whole numbers.") from None
    sources=_list_filter(filters.get("sources"))
    if any(not _model.SOURCE_RX.match(source) for source in sources):raise ValueError("Unknown source filter.")
    return {"types":_list_filter(filters.get("types"),_model.NODE_TYPES),"sources":sources,"confidence":_list_filter(filters.get("confidence"),_model.CONFIDENCE_LEVELS),"review":review,"query":_model.text(filters.get("query"),_model.QUERY_MAX).lower(),"seen_after":_model.clean_stamp(filters.get("seen_after")),"origins":_list_filter(filters.get("origins"),_model.ORIGINS),"include_derived":filters.get("include_derived") is not False,"limit":max(1,min(limit,ENTITIES_MAX)),"offset":max(0,offset)}
def _searchable(entity):
    parts=[entity["label"]]
    for value in entity["fields"].values():parts.extend(value if isinstance(value,list) else [value])
    return " ".join(str(part) for part in parts).lower()
def matches(entity,filters):
    if filters["types"] and entity["type"] not in filters["types"]:return False
    if filters["sources"] and not set(filters["sources"])&set(entity["sources"]):return False
    if filters["confidence"] and entity["confidence"] not in filters["confidence"]:return False
    if filters["review"] is not None and entity["review"]!=filters["review"]:return False
    if filters["seen_after"] and entity["last_seen"]<filters["seen_after"]:return False
    if filters["query"] and filters["query"] not in _searchable(entity):return False
    return True
def all_links(workspace_id,projection,stored=None,include_derived=True):
    stored=_links.list_for(workspace_id,projection.target_id) if stored is None else stored
    known=set(projection.entities)
    kept=[dict(link) for link in stored if all(ref in known or not ref.startswith(("rec:","val:")) for ref in (link["from"],link["to"]))]
    return projection.links+kept+(projection.derived if include_derived else [])
def _attach_loot(workspace_id,projection):
    try:
        from Cores.Services import loot_service as _loot
        items=_loot.list_loot(workspace_id,projection.target_id)
    except Exception:return 0
    count=len(items) if isinstance(items,list) else 0
    projection.entities[projection.root]["loot"]=count
    return count
SCOPE_VALUES_MAX=200
SCOPE_FIELDS=("online.domains","network.ipv4_addresses","network.ipv6_addresses")
SCOPE_RECORD_FIELDS=(("domains","domain_name"),("hosts","ipv4_addresses"),("hosts","ipv6_addresses"))
def own_scope_values(profile):
    out=[]
    for path in SCOPE_FIELDS:out.extend(_model.stored_value(entry) for entry in _model.entries(profile["fields"].get(path)))
    for section_id,field_id in SCOPE_RECORD_FIELDS:
        for record in profile["records"].get(section_id) or []:
            if isinstance(record,dict):out.extend(_model.stored_value(entry) for entry in _model.entries((record.get("fields") or {}).get(field_id)))
    return list(dict.fromkeys(value.strip().lstrip("*.") for value in out if value and value.strip()))[:SCOPE_VALUES_MAX]
def project_scope_status(workspace_id,profile,state):
    if not state.get("project_uid"):return None
    values=own_scope_values(profile)
    if not values:return None
    try:
        from Cores.Services.scope import gate as _gate
        checked=_gate.check_values(values,{"workspace_id":workspace_id,"project_uid":state.get("project_uid","")})
    except Exception:return None
    if checked.get("status")=="out_of_scope":return {"status":"out_of_scope","source":"project","outside":sum(1 for item in checked.get("items") or [] if item.get("verdict") not in ("in",None))}
    if checked.get("status")=="in_scope":return {"status":"in_scope","source":"project"}
    return None
def scope_status(workspace_id,row,state):
    profile=_profile_model.ensure_profile(row)
    found=project_scope_status(workspace_id,profile,state)
    if found is not None:return found
    if any(_model.entries(profile["fields"].get("scope."+name)) for name in ("included_domains","included_ranges","included_urls","included_hosts")):return {"status":"in_scope","source":"profile"}
    try:
        from Cores.Services.scope import gate as _gate
        scope=_gate.build_scope({"workspace_id":workspace_id,"project_uid":state.get("project_uid",""),"target_id":row.get("id","")})
        if scope.rules:return {"status":"in_scope","source":"project" if state.get("project_uid") else "profile"}
    except Exception:pass
    return {"status":"no_scope","source":""}
def view(workspace_id,row,filters=None,studio=False):
    clean=clean_filters(filters)
    projection=project(row,workspace_id if studio else "")
    _attach_loot(workspace_id,projection)
    every=list(projection.entities.values())
    counts={}
    for entity in every:counts[entity["type"]]=counts.get(entity["type"],0)+1
    chosen=[entity for entity in every if matches(entity,clean)]
    page=chosen[clean["offset"]:clean["offset"]+clean["limit"]]
    if studio:
        thumbs=_complete.thumb_refs(workspace_id,projection.target_id);owned=_complete.owned_refs(workspace_id,projection)
        for entity in page:_complete.enrich(entity,thumbs,owned)
    shown={entity["ref"] for entity in page}|{projection.root}
    links=[link for link in all_links(workspace_id,projection,None,clean["include_derived"]) if (not clean["origins"] or link["origin"] in clean["origins"]) and all(ref in shown or not ref.startswith(("rec:","val:")) for ref in (link["from"],link["to"]))]
    state=_policy.authorization(workspace_id,projection.target_id)
    held=_held.counts(workspace_id,projection.target_id)
    return {"target":{"id":projection.target_id,"name":row.get("name",""),"kind":row.get("kind",""),"revision":int(row.get("revision") or 1)},"notice_acknowledged":_policy.notice_acknowledged(workspace_id),"authorization":state,"scope":scope_status(workspace_id,row,state),"counts":counts,"total":len(chosen),"entities":page,"links":links,"review":{"held":held["total"],"held_reasons":held["by_reason"],"unchecked":sum(1 for entity in every if entity["review"]),"to_sort":counts.get("text",0),"suggestions":_suggestions_waiting(workspace_id,projection,studio)},"writable":_model.tables_ready() and state["state"]=="authorized","truncated":len(projection.entities)>=ENTITIES_MAX or clean["offset"]+clean["limit"]<len(chosen),"settings":dict({key:_model.settings()[key] for key in ("report_personal","review_tool_results","held_days")},**_model.studio_settings())}
def _suggestions_waiting(workspace_id,projection,studio):
    try:
        from Cores.Services.osint import suggest as _suggest
        return len(_suggest.sync_projection(workspace_id,projection)) if studio else _suggest.count_open(workspace_id,projection.target_id)
    except Exception:return 0
def _other(projection,ref):
    entity=projection.entities.get(ref)
    if entity:return {"ref":ref,"type":entity["type"],"label":entity["label"]}
    return {"ref":ref,"type":ref.split(":",1)[0],"label":ref}
def child_refs(projection,ref):
    entity=projection.entities.get(ref)
    if not entity or not ref.startswith("rec:"):return [ref]
    out=[ref]
    record=_profile_model._find_record(projection.profile,entity["section"],ref.rsplit(":",1)[1]) or {}
    for field_id,stored in (record.get("fields") or {}).items():
        for entry in _model.entries(stored):
            if isinstance(entry.get("id"),str):out.append(_model.value_ref(entity["section"]+"."+field_id,entry["id"]))
    return out[:400]
def entity(workspace_id,row,ref,studio=False):
    ref=_model.clean_ref(ref)
    projection=project(row,workspace_id if studio else "")
    _attach_loot(workspace_id,projection)
    found=projection.entities.get(ref)
    if found is None:raise ValueError("That entity is not in this profile.")
    if studio:_complete.enrich(found,_complete.thumb_refs(workspace_id,projection.target_id),_complete.owned_refs(workspace_id,projection))
    links=[]
    for link in all_links(workspace_id,projection):
        if ref in (link["from"],link["to"]):links.append(dict(link,direction="out" if link["from"]==ref else "in",other=_other(projection,link["to"] if link["from"]==ref else link["from"])))
    imports=[]
    for item in _profile_model.ensure_profile(row)["imports"]:
        if isinstance(item,dict) and item.get("id") in projection.import_ids.get(ref,set()):imports.append({"id":item.get("id",""),"source":item.get("source",""),"format":item.get("format",""),"label":item.get("label",""),"imported_at":item.get("imported_at",""),"by":item.get("by",""),"evidence_uid":item.get("evidence_uid",""),"undone":bool(item.get("undone_at"))})
    history=_history.list_for(workspace_id,projection.target_id,"","",child_refs(projection,ref),DETAIL_HISTORY_MAX) if _model.tables_ready() else []
    return {"entity":found,"links":links,"history":history,"imports":imports,"loot":{"count":found.get("loot",0)}}
def _type_of_path(path):
    section=str(path).split(".",1)[0]
    if str(path) in VALUE_TYPES:return VALUE_TYPES[str(path)]
    return SECTION_TYPES.get(section,"organization")
def _import_types(projection,history):
    touched={};added={};seen=set()
    def note(import_id,ref,type_name):
        if not import_id or (import_id,ref) in seen:return
        seen.add((import_id,ref))
        counts=touched.setdefault(import_id,{})
        counts[type_name]=counts.get(type_name,0)+1
    for ref,import_ids in projection.import_ids.items():
        for import_id in import_ids:note(import_id,ref,projection.entities[ref]["type"])
    for change in history:
        found=projection.entities.get(change["ref"])
        type_name=found["type"] if found else _type_of_path(change["path"])
        note(change["import_id"],change["ref"],type_name)
        if change["import_id"] and change["change"]=="added":
            counts=added.setdefault(change["import_id"],{})
            counts[type_name]=counts.get(type_name,0)+1
    return touched,added
def timeline(workspace_id,row,since="",until="",types=None,sources=None):
    since=_model.clean_stamp(since);until=_model.clean_stamp(until)
    types=_list_filter(types,_model.ENTITY_TYPES);sources=_list_filter(sources)
    projection=project(row)
    items=[]
    history=_history.list_for(workspace_id,projection.target_id,since,until,None,TIMELINE_MAX) if _model.tables_ready() else []
    touched,added=_import_types(projection,history)
    for item in _profile_model.ensure_profile(row)["imports"]:
        if not isinstance(item,dict):continue
        stamp=str(item.get("imported_at") or "")
        if (since and stamp<since) or (until and stamp[:len(until)]>until):continue
        import_types=touched.get(item.get("id",""),{})
        if types and not any(type_name in import_types for type_name in types):continue
        if sources and item.get("source") not in sources:continue
        items.append({"kind":"import","at":stamp,"title":item.get("label") or item.get("source",""),"source":item.get("source",""),"import_id":item.get("id",""),"by":item.get("by",""),"counts":dict(item.get("counts") or {}),"osint":dict(item.get("osint") or {}),"evidence_uid":item.get("evidence_uid",""),"undone":bool(item.get("undone_at")),"types":dict(import_types),"added":dict(added.get(item.get("id",""),{}))})
    for change in history:
        found=projection.entities.get(change["ref"])
        type_name=found["type"] if found else _type_of_path(change["path"])
        if types and type_name not in types:continue
        if sources and change["source"] not in sources:continue
        spec=_catalog.field(change["path"])
        items.append({"kind":"change","at":change["at"],"title":(spec or {}).get("label",change["path"]),"ref":change["ref"],"exists":found is not None,"type":type_name,"label":found["label"] if found else "","path":change["path"],"change":change["change"],"old_value":change["old_value"],"new_value":change["new_value"],"source":change["source"],"import_id":change["import_id"],"by":change["by"],"id":change["id"]})
    items.sort(key=lambda item:item["at"],reverse=True)
    return {"items":items[:TIMELINE_MAX],"truncated":len(items)>TIMELINE_MAX}
def mask_email(value):
    local,at,host=str(value).partition("@")
    if not at:return mask_text(value)
    return (local[:1] or "*")+"***@"+host
def mask_name(value):
    parts=[part for part in str(value).replace(".", " ").split() if part]
    return " ".join(part[0].upper()+"." for part in parts) or "***"
def mask_phone(value):
    text=str(value)
    digits=[position for position,char in enumerate(text) if char.isdigit()]
    hidden=set(digits[-2:])
    return "".join("*" if position in hidden else char for position,char in enumerate(text))
def mask_text(value):
    text=str(value)
    return (text[:1] or "*")+"***"
def masked_label(entity):
    kind=entity["type"]
    if kind=="email":return mask_email(entity["label"])
    if kind=="person":return mask_name(entity["label"])
    if kind=="phone":return mask_phone(entity["label"])
    if kind in ("username","account"):return mask_text(entity["label"])
    return entity["label"]
def key_field(entity,masked):
    names=KEY_FIELDS.get(entity["type"],())
    parts=[]
    for name in names:
        value=entity["fields"].get(name)
        if value in (None,"",[]):continue
        if isinstance(value,list):value=value[0]
        if masked and entity["type"] in _model.PERSONAL_TYPES:value=mask_email(value) if "@" in str(value) else (mask_text(value) if name not in ("job_title","platform","account_type","directory","breach_date","data_classes") else value)
        parts.append(str(value))
    return ", ".join(parts)
def csv_text(projection,mode="masked"):
    from Cores.Services import loot_service as _loot
    masked=mode!="full"
    buffer=io.StringIO()
    writer=csv.writer(buffer,lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    rows=0
    for entity in projection.entities.values():
        label=masked_label(entity) if masked else entity["label"]
        writer.writerow([_loot.csv_cell(value) for value in (entity["type"],label,key_field(entity,masked),", ".join(entity["sources"]),entity["confidence"],entity["first_seen"],entity["last_seen"],"yes" if entity["review"] else "")])
        rows+=1
    return buffer.getvalue(),rows
