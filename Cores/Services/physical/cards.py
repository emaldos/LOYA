from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import store as _store
COMPASS=("E","SE","S","SW","W","NW","N","NE")
PORTS_SHOWN=40
SCAN_PORTS_MAX=200
LINK_KINDS={"person_ref":"person","host_ref":"host","account_ref":"account"}
def _join(value):
    if isinstance(value,(list,tuple)):return ", ".join(str(item) for item in value if item not in (None,""))
    return "" if value is None else str(value)
def direction_text(rotation):
    angle=float(rotation or 0)%360.0
    return ("%g"%round(angle,1))+" degrees "+COMPASS[int((angle+22.5)//45)%8]
def coverage_text(data):return ("%g"%float(data.get("fov") or _model.FOV_DEFAULT))+" degrees over "+("%g"%float(data.get("range") or _model.RANGE_DEFAULT))+" m"
class Context:
    def __init__(self,masker=None,photos=True):
        self.workspace=_model.workspace()
        self.masker=masker if masker is not None and not getattr(masker,"real",False) else None
        self.photos=bool(photos)
        self.rows={}
        self.projections={}
        self.findings={}
        self.evidence={}
        self.thumbs=None
    @property
    def masked(self):return self.masker is not None
    def row(self,target_id):
        if target_id not in self.rows:
            try:self.rows[target_id]=_store._targets().get_target(target_id)
            except Exception:self.rows[target_id]=None
            if self.masker is not None and self.rows[target_id] is not None:self.masker.learn_row(self.rows[target_id])
        return self.rows[target_id]
    def projection(self,target_id):
        if target_id not in self.projections:
            row=self.row(target_id)
            found=None
            if row is not None:
                try:
                    from Cores.Services.osint import view as _view
                    found=_view.project(row,self.workspace)
                except Exception:found=None
            self.projections[target_id]=found
        return self.projections[target_id]
    def entity(self,ref):
        if not ref:return None
        projection=self.projection(ref["target_id"])
        return projection.entities.get(ref["ref"]) if projection is not None else None
    def finding(self,finding_id):
        if finding_id not in self.findings:
            try:
                from Cores.Services import reports_service as _reports
                found=_reports.get_finding(finding_id)
                self.findings[finding_id]={"id":int(found["id"]),"title":_model.text(found.get("title"),200),"severity":_model.text(found.get("severity"),40),"status":_model.text(found.get("status"),40),"report_id":found.get("report_id")}
            except Exception:self.findings[finding_id]=None
        return self.findings[finding_id]
    def evidence_title(self,uid):
        if uid not in self.evidence:
            try:
                from Cores.Services import evidence_service as _evidence
                self.evidence[uid]=_model.text(_evidence.get(uid).get("title"),200)
            except Exception:self.evidence[uid]=""
        return self.evidence[uid]
    def hide(self,value,kind):
        if self.masker is None or value in (None,""):return value
        return self.masker.replace(value,kind if kind in ("name","email","phone") else "value")
    def scrub(self,value):
        if self.masker is None or not value:return value
        return self.masker.text(value)
def _port_rows(context,ref):
    row=context.row(ref["target_id"])
    profile=(row or {}).get("profile") if isinstance((row or {}).get("profile"),dict) else {}
    host_id=ref["ref"].rsplit(":",1)[-1] if ref["ref"].startswith("rec:hosts:") else ""
    return [port for port in profile.get("ports") or [] if isinstance(port,dict) and str(port.get("host_id") or "")==host_id and str(port.get("status") or "open").lower() in ("open","")]
def _scan(context,ref):
    from Cores.Services.osint import sources as _sources
    rows=_port_rows(context,ref)
    ports=[]
    for port in rows[:SCAN_PORTS_MAX]:
        service=_model.text(port.get("service"),60)
        ports.append({"port":port.get("port"),"protocol":_model.text(port.get("protocol") or "tcp",8),"service":service,"version":context.scrub(_model.text(" ".join(str(part) for part in (port.get("product"),port.get("version")) if part),120)),"risk":_sources.risk_of(port.get("port"),service,bool(port.get("stale")))})
    return {"ports":ports,"total":len(rows)}
def _ports(context,ref,entity):
    out=[]
    for port in _port_rows(context,ref):
        text=str(port.get("port") or "")+"/"+str(port.get("protocol") or "tcp")
        if port.get("service"):text+=" "+str(port["service"])
        out.append(_model.text(text,60))
    more=len(out)-PORTS_SHOWN
    return ", ".join(out[:PORTS_SHOWN])+(" and "+str(more)+" more" if more>0 else "")
def _is_address(value):
    import ipaddress
    try:ipaddress.ip_address(str(value).strip())
    except ValueError:return False
    return True
def _host_name(fields):
    title=_join(fields.get("host_name"))
    names=fields.get("hostnames") if isinstance(fields.get("hostnames"),(list,tuple)) else [fields.get("hostnames")] if fields.get("hostnames") else []
    named=[str(name) for name in names if name and not _is_address(name)]
    if named and (not title or _is_address(title)):return named[0]
    return title or _join(names)
def _host_values(context,ref,entity):
    fields=entity.get("fields") or {}
    is_record=entity.get("section")=="hosts"
    out={"hostname":_host_name(fields) if is_record else (_join(fields.get("host_name")) or entity.get("label","")),"ip":_join([_join(fields.get("ipv4_addresses")),_join(fields.get("ipv6_addresses"))]),"mac":_join(fields.get("mac_addresses")),"os":" ".join(part for part in (_join(fields.get("operating_system")),_join(fields.get("os_version"))) if part),"owner":_join(fields.get("owner")),"model":" ".join(part for part in (_join(fields.get("manufacturer")),_join(fields.get("model"))) if part),"serial":_join(fields.get("serial_number")),"vlan":_join(fields.get("segment")),"last_seen":str(entity.get("last_seen") or "")[:10],"open_ports":_ports(context,ref,entity),"network":_join(fields.get("ipv4_addresses"))}
    if not is_record:
        values=(context.row(ref["target_id"]) or {}).get("values") or {}
        out["ip"]=out["ip"] or _join(values.get("IPv4"))
    return out
def _person_values(entity):
    fields=entity.get("fields") or {}
    return {"name":entity.get("label","") if entity.get("label")!="(untitled)" else "","role":_join(fields.get("job_title")),"email":_join(fields.get("work_emails")),"phone":_join(fields.get("work_phones")),"department":_join(fields.get("department")),"desk":_join(fields.get("primary_location")),"owner":entity.get("label","")}
def _own_photo(context,item):
    ref=(item.get("data") or {}).get("photo")
    if not ref:return ""
    from Cores.Services.physical import photos as _photos
    return _photos.thumbnail(ref).get("data_uri","")
def _entity_photo(context,ref):
    try:
        from Cores.Services.osint import images as _images
        return _images.thumbnail(context.workspace,ref["ref"],ref["target_id"]).get("data_uri","")
    except Exception:return ""
def is_personal(item):
    data=item.get("data") or {}
    return _kinds.is_person(item.get("kind"),data.get("type","")) or bool(data.get("person_ref") or data.get("account_ref"))
def build(item,context=None):
    context=context or Context()
    data=item.get("data") or {}
    kind=item["kind"];type_name=data.get("type","")
    own=dict(data.get("fields") or {})
    person=context.entity(data.get("person_ref"))
    host=context.entity(data.get("host_ref"))
    account=context.entity(data.get("account_ref"))
    personal=is_personal(item)
    person_pin=_kinds.is_person(kind,type_name)
    if person_pin and data.get("name") and not own.get("name"):own["name"]=data["name"]
    merged={}
    if person is not None:
        for key,value in _person_values(person).items():
            if value:merged[key]=(value,"osint")
    if host is not None:
        for key,value in _host_values(context,data["host_ref"],host).items():
            if value:merged[key]=(value,"target")
    if kind=="camera":
        merged["direction"]=(direction_text(item.get("rotation")),"map")
        merged["coverage"]=(coverage_text(data),"map")
    for key,value in own.items():
        if value:merged[key]=(value,"map")
    fields=[];missing=[]
    for spec in _kinds.fields_for(kind,type_name):
        found=merged.get(spec["key"])
        if found:fields.append({"key":spec["key"],"label":spec["label"],"value":context.hide(found[0],spec["value_kind"]) if spec["personal"] else context.scrub(found[0]),"origin":found[1]})
        elif spec["expected"]:missing.append(spec["label"])
    photo=""
    if context.photos and not (context.masked and personal):
        photo=_own_photo(context,item)
        if not photo and person is not None:photo=_entity_photo(context,data["person_ref"])
    has_photo=bool(data.get("photo")) or (person is not None and bool(_entity_photo(context,data["person_ref"])))
    if person_pin and not has_photo:missing.insert(min(2,len(missing)),_kinds.PHOTO_LABEL)
    name=data.get("name") or (merged.get("name") or ("",""))[0]
    if name:title=context.hide(name,"name") if person_pin or person is not None else context.scrub(name)
    elif merged.get("hostname"):title=context.scrub(merged["hostname"][0])
    else:title=_kinds.label(kind,type_name)
    subtitle_parts=[_kinds.label(kind,type_name)]
    for key in {"pin":("role",),"device":("ip",),"camera":("model",),"entry":("access_control",),"zone":("level",),"room":("purpose",)}.get(kind,()):
        if merged.get(key):subtitle_parts.append(context.scrub(merged[key][0]))
    links=[]
    for key,entity in (("person_ref",person),("host_ref",host),("account_ref",account)):
        ref=data.get(key)
        if not ref:continue
        label=entity.get("label","") if entity is not None else ""
        if key!="host_ref":label=context.hide(label,"name" if key=="person_ref" else "value")
        links.append({"kind":LINK_KINDS[key],"ref":ref["ref"],"target_id":ref["target_id"],"label":label or "(no longer in the profile)","found":entity is not None})
    for uid in data.get("evidence_refs") or []:links.append({"kind":"evidence","ref":uid,"target_id":"","label":context.scrub(context.evidence_title(uid)) or uid,"found":bool(context.evidence_title(uid))})
    findings=[]
    for finding_id in data.get("finding_refs") or []:
        found=context.finding(finding_id)
        if found:
            findings.append(dict(found,title=context.scrub(found["title"])))
            links.append({"kind":"finding","ref":str(finding_id),"target_id":"","label":context.scrub(found["title"]),"found":True})
    out={"uid":item.get("uid",""),"kind":kind,"type":type_name,"title":title,"subtitle":" · ".join(part for part in subtitle_parts if part),"photo":photo,"fields":fields,"missing":missing,"links":links,"findings":findings,"notes":context.scrub(data.get("notes","")),"source":item.get("source","operator"),"personal":personal}
    if host is not None:out["scan"]=_scan(context,data["host_ref"])
    return out
def card(uid):
    found,_floor,_owner=_store.item(uid)
    return build(found)
def masked_item(item,context):
    if not context.masked:return item
    out=dict(item)
    data=dict(item.get("data") or {})
    kind=item["kind"];type_name=data.get("type","")
    for ref_key in ("person_ref","host_ref"):
        if data.get(ref_key):context.row(data[ref_key]["target_id"])
    fields=dict(data.get("fields") or {})
    for spec in _kinds.fields_for(kind,type_name):
        if spec["personal"] and fields.get(spec["key"]):fields[spec["key"]]=context.hide(fields[spec["key"]],spec["value_kind"])
    for key in list(fields):
        spec=_kinds.field(kind,key)
        if not (spec and spec["personal"]):fields[key]=context.scrub(fields[key])
    if fields:data["fields"]=fields
    if data.get("name"):data["name"]=context.hide(data["name"],"name") if _kinds.is_person(kind,type_name) else context.scrub(data["name"])
    if data.get("notes"):data["notes"]=context.scrub(data["notes"])
    if data.get("props"):data["props"]={key:context.scrub(value) if isinstance(value,str) else value for key,value in data["props"].items()}
    if is_personal(item):data.pop("photo",None)
    out["data"]=data
    return out
def learn(items,context):
    if not context.masked:return
    for item in items:
        data=item.get("data") or {}
        kind=item["kind"];type_name=data.get("type","")
        for spec in _kinds.fields_for(kind,type_name):
            value=(data.get("fields") or {}).get(spec["key"])
            if spec["personal"] and value:context.hide(value,spec["value_kind"])
        if _kinds.is_person(kind,type_name) and data.get("name"):context.hide(data["name"],"name")
        for ref_key in ("person_ref","host_ref","account_ref"):
            if data.get(ref_key):context.row(data[ref_key]["target_id"])
