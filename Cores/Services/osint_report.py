import html
from datetime import datetime,timezone
from Cores.Services import osint_glue as _glue
from Cores.Services import osint_privacy as _privacy
from Cores.Services.osint import model as _model
from Cores.Services.osint import view as _view
SECTION_KIND="external_footprint"
SECTION_TITLE="External Footprint"
TARGETS_MAX=20
DOMAINS_MAX=15
SUBDOMAINS_MAX=15
EMAILS_MAX=10
BREACHES_MAX=20
CHANGES_MAX=8
CHANGE_DAYS=30
SUBDOMAIN_PATHS=("network.subdomains","domains.subdomains")
PERSONAL_TYPES=("person","email","username","account","phone")
TYPE_ORDER=("domain","host","asn","certificate","document","image","person","email","username","account","phone","breach","finding")
NO_TARGETS_MESSAGE="Link a profile to the report first, or add this section from the OSINT view of a profile."
def _escape(value):return html.escape(str(value if value is not None else ""),quote=False)
def _plural(count,type_name):return str(count)+" "+(_glue.type_label(type_name).lower() if count==1 else _glue.TYPE_PLURALS.get(type_name,type_name+"s"))
def _values(value):
    if isinstance(value,list):return [str(item) for item in value if item not in (None,"")]
    return [str(value)] if value not in (None,"") else []
def _changes(workspace_id,target_id,mode):
    try:
        from Cores.Services import monitor_feed as _feed
        since=datetime.fromtimestamp(datetime.now(timezone.utc).timestamp()-CHANGE_DAYS*86400,timezone.utc).strftime("%Y-%m-%d")
        clean=_feed.clean_filters({"since":since,"target_id":target_id})
        context={"project":None,"workspace_id":workspace_id,"rows":[],"names":{target_id:""},"project_uids":set()}
        from Cores.Services import targets_service as _targets_service
        row=_targets_service.Store(workspace_id).get_target(target_id)
        if row is None:return {"total":0,"severity":{},"items":[]}
        context["rows"]=[row]
        notes=[];items=[]
        for loader in (lambda:_feed._osint_items(context,since,"",notes),lambda:_feed._profile_items(context)):
            try:items.extend(loader())
            except Exception:continue
        for item in items:item["target_name"]=""
        items=[item for item in _feed._dedupe(items) if _feed._matches(item,clean)]
        if mode=="omitted":items=[item for item in items if item["kind"] not in ("account","email","person","leak")]
        items.sort(key=lambda item:(_feed.SEVERITIES.index(item["severity"]),-_feed._stamp_key(item["at"])))
        return {"total":len(items),"severity":_feed._counts(items,"severity",_feed.SEVERITIES),"items":[{"kind":item["kind"],"change":item["change"],"severity":item["severity"],"label":item["label"],"at":item["at"][:10]} for item in items[:CHANGES_MAX]]}
    except Exception:return {"total":0,"severity":{},"items":[]}
def footprint(workspace_id,row,mode="masked"):
    mode=mode if mode in _glue.MODES else "masked"
    projection=_view.project(row)
    entities=[entity for entity in projection.entities.values() if entity["ref"]!=projection.root]
    counts={}
    for entity in entities:counts[entity["type"]]=counts.get(entity["type"],0)+1
    subdomains=[entity for entity in entities if entity["type"]=="domain" and entity["path"] in SUBDOMAIN_PATHS]
    domains=[entity for entity in entities if entity["type"]=="domain" and entity["path"] not in SUBDOMAIN_PATHS]
    platforms={}
    for entity in entities:
        if entity["type"]=="account":
            name=_model.text(entity["fields"].get("platform"),60) or "Other"
            platforms[name]=platforms.get(name,0)+1
    emails=[entity for entity in entities if entity["type"]=="email"]
    breaches=[]
    for entity in entities:
        if entity["type"]!="breach":continue
        fields=entity["fields"]
        breaches.append({"name":entity["label"],"date":_model.text(fields.get("breach_date"),40),"data_classes":_values(fields.get("data_classes"))[:12],"affected":len(_values(fields.get("affected_employees")))+len(_values(fields.get("affected_accounts"))),"loot":int(entity.get("loot") or 0)})
    breaches.sort(key=lambda breach:breach["date"],reverse=True)
    sources=sorted({source for entity in entities for source in entity["sources"]})
    seen=[entity["first_seen"] for entity in entities if entity["first_seen"]]
    last=[entity["last_seen"] for entity in entities if entity["last_seen"]]
    out={"target":{"id":projection.target_id,"name":_model.text(row.get("name"),200)},"mode":mode,"total":len(entities),"counts":[{"type":type_name,"label":_glue.type_label(type_name),"count":counts[type_name],"personal":type_name in PERSONAL_TYPES} for type_name in list(TYPE_ORDER)+sorted(set(counts)-set(TYPE_ORDER)) if counts.get(type_name)],"domains":{"total":len(domains),"items":[entity["label"] for entity in domains[:DOMAINS_MAX]]},"subdomains":{"total":len(subdomains),"items":[entity["label"] for entity in subdomains[:SUBDOMAINS_MAX]]},"hosts":counts.get("host",0),"certificates":counts.get("certificate",0),"accounts":{"total":counts.get("account",0)+counts.get("username",0),"people":counts.get("person",0),"emails":len(emails),"phones":counts.get("phone",0),"platforms":sorted(platforms.items(),key=lambda pair:(-pair[1],pair[0].lower()))[:12],"email_samples":[_glue.shown_label(entity,mode) for entity in emails[:EMAILS_MAX]] if mode!="omitted" else []},"breaches":{"total":len(breaches),"affected":sum(breach["affected"] for breach in breaches),"items":breaches[:BREACHES_MAX]},"changes":_changes(workspace_id,projection.target_id,mode),"sources":sources,"first_seen":min(seen)[:10] if seen else "","last_seen":max(last)[:10] if last else "","personal_total":sum(counts.get(type_name,0) for type_name in PERSONAL_TYPES)}
    if mode=="omitted":
        out["counts"]=[item for item in out["counts"] if not item["personal"] and item["type"]!="breach"]
        out["accounts"]={"total":0,"people":0,"emails":0,"phones":0,"platforms":[],"email_samples":[]}
        out["breaches"]={"total":0,"affected":0,"items":[]}
    return out
def _table(head,rows):return "<table><thead><tr>"+"".join("<th>"+_escape(cell)+"</th>" for cell in head)+"</tr></thead><tbody>"+"".join("<tr>"+"".join("<td>"+_escape(cell)+"</td>" for cell in row)+"</tr>" for row in rows)+"</tbody></table>"
def _list(items,total):
    out="<ul>"+"".join("<li>"+_escape(item)+"</li>" for item in items)+"</ul>"
    if total>len(items):out+="<p><em>"+_escape("and "+str(total-len(items))+" more in the OSINT view of the profile.")+"</em></p>"
    return out
def footprint_html(data,heading=False):
    mode=data["mode"];parts=[]
    if heading:parts.append("<h3>"+_escape(data["target"]["name"])+"</h3>")
    span=" First seen "+data["first_seen"]+", last seen "+data["last_seen"]+"." if data["first_seen"] and data["last_seen"] else ""
    parts.append("<p>"+_escape("Public sources show "+str(data["total"])+(" entity" if data["total"]==1 else " entities")+" for "+data["target"]["name"]+"."+span)+"</p>")
    if data["counts"]:parts.append("<h4>Entities found</h4>"+_table(("Type","Count"),[(item["label"],item["count"]) for item in data["counts"]]))
    if data["domains"]["total"] or data["subdomains"]["total"]:
        parts.append("<h4>Domains and subdomains</h4><p>"+_escape(_plural(data["domains"]["total"],"domain")+", "+str(data["subdomains"]["total"])+(" subdomain" if data["subdomains"]["total"]==1 else " subdomains")+", "+_plural(data["hosts"],"host")+", "+_plural(data["certificates"],"certificate")+".")+"</p>")
        if data["domains"]["items"]:parts.append("<p><strong>Key domains</strong></p>"+_list(data["domains"]["items"],data["domains"]["total"]))
        if data["subdomains"]["items"]:parts.append("<p><strong>Subdomains</strong></p>"+_list(data["subdomains"]["items"],data["subdomains"]["total"]))
    if mode=="omitted":
        if data["personal_total"]:parts.append("<h4>Exposed accounts and breaches</h4><p>"+_escape(_privacy.OMITTED_TEXT)+"</p>")
    else:
        accounts=data["accounts"]
        if accounts["total"] or accounts["people"] or accounts["emails"]:
            parts.append("<h4>Exposed accounts</h4><p>"+_escape(str(accounts["total"])+(" exposed account" if accounts["total"]==1 else " exposed accounts")+", "+str(accounts["emails"])+(" work email address" if accounts["emails"]==1 else " work email addresses")+", "+_plural(accounts["people"],"person")+(", "+_plural(accounts["phones"],"phone") if accounts["phones"] else "")+".")+"</p>")
            if accounts["platforms"]:parts.append(_table(("Platform","Accounts"),accounts["platforms"]))
            if accounts["email_samples"]:parts.append("<p><strong>"+_escape("Work email addresses" if mode=="full" else "Work email addresses (masked)")+"</strong></p>"+_list(accounts["email_samples"],accounts["emails"]))
        breaches=data["breaches"]
        if breaches["total"]:
            parts.append("<h4>Breaches</h4><p>"+_escape(str(breaches["total"])+(" breach mentions" if breaches["total"]==1 else " breaches mention")+" work accounts, "+str(breaches["affected"])+" affected in total.")+"</p>"+_table(("Breach","Date","Data classes","Affected work accounts"),[(breach["name"],breach["date"],", ".join(breach["data_classes"]),breach["affected"]) for breach in breaches["items"]]))
    changes=data["changes"]
    if changes["total"]:
        severity=changes["severity"]
        parts.append("<h4>"+_escape("Notable changes (last "+str(CHANGE_DAYS)+" days)")+"</h4><p>"+_escape(str(changes["total"])+(" change" if changes["total"]==1 else " changes")+": "+str(severity.get("high",0))+" high, "+str(severity.get("medium",0))+" medium, "+str(severity.get("low",0))+" low.")+"</p><ul>"+"".join("<li>"+_escape(item["at"]+" "+item["severity"]+": "+item["change"]+" "+item["kind"]+" "+item["label"])+"</li>" for item in changes["items"])+"</ul>")
    if data["sources"]:parts.append("<h4>Sources</h4><p>"+_escape(", ".join(data["sources"][:30]))+"</p>")
    if mode=="masked" and data["personal_total"]:parts.append("<p><em>Personal values are masked, following the report setting for OSINT personal data.</em></p>")
    return "".join(parts)
def _report_targets(report):
    from Cores.Services import reports_service as _reports
    out=[]
    for link in _reports.targets_list(report["id"]):
        pair=(str(link.get("profile_id") or ""),str(link.get("target_id") or ""))
        if all(pair) and pair not in out:out.append(pair)
    return out
def _clean_pairs(raw):
    out=[]
    for item in raw if isinstance(raw,list) else []:
        if not isinstance(item,dict):continue
        workspace_id=_model.text(item.get("workspace_id"),120);target_id=_model.text(item.get("target_id"),200)
        if workspace_id and _model.TARGET_ID_RX.match(target_id) and (workspace_id,target_id) not in out:out.append((workspace_id,target_id))
    return out[:TARGETS_MAX]
def build(report,pairs):
    from Cores.Services import report_export as _export
    from Cores.Services import targets_service as _targets_service
    mode=_export.personal_mode(report)
    stores={};blocks=[];used=[];values=0
    for workspace_id,target_id in pairs[:TARGETS_MAX]:
        try:
            store=stores.get(workspace_id) or _targets_service.Store(workspace_id)
            stores[workspace_id]=store
            row=store.get_target(target_id)
        except Exception:row=None
        if row is None:continue
        data=footprint(workspace_id,row,mode)
        blocks.append(data);used.append({"workspace_id":workspace_id,"target_id":target_id});values+=data["total"]
    if not blocks:raise ValueError(NO_TARGETS_MESSAGE)
    stamp=datetime.now().strftime("%Y-%m-%d")
    intro="<p>"+_escape("This section summarises what public sources show about the organization: the domains, hosts and certificates that can be found from outside, the staff accounts that are exposed and the breaches that mention them. Figures as of "+stamp+".")+"</p>"
    return {"html":intro+"".join(footprint_html(data,len(blocks)>1) for data in blocks),"targets":used,"mode":mode,"values":values,"generated_at":stamp,"profiles":[data["target"]["name"] for data in blocks]}
def preview(store,target_id,mode=None):
    from Cores.Services.osint import actions as _actions
    row=_actions.row_of(store,target_id)
    return footprint(store.profile_id,row,mode if mode in _glue.MODES else _glue.note_mode())
def section_add(report_id,pairs=None,after_id=None):
    from Cores.Services import reports_service as _reports
    report=_reports.get_report(report_id)
    if report.get("archived"):raise ValueError("Unarchive the report to change it.")
    pairs=_clean_pairs(pairs) if pairs else _report_targets(report)
    if not pairs:raise ValueError(NO_TARGETS_MESSAGE)
    built=build(report,pairs)
    fields={"kind":SECTION_KIND,"title":SECTION_TITLE,"content":built["html"],"options":{"osint_targets":built["targets"],"osint_generated_at":built["generated_at"],"osint_mode":built["mode"]}}
    if after_id in (None,""):
        body=[item["id"] for item in report["sections"] if not str(item["kind"]).startswith("appendix")]
        if body and len(body)<len(report["sections"]):after_id=body[-1]
    if after_id not in (None,""):fields["after_id"]=after_id
    section=_reports.add_section(report["id"],fields)
    _glue._audit("osint_export",mode=built["mode"],format="section",kind="report",reports=1,values=built["values"])
    return {"section":section,"report":{"id":report["id"],"uid":report["uid"],"title":report["title"]},"mode":built["mode"],"profiles":built["profiles"]}
def section_refresh(report_id,section_id):
    from Cores.Services import reports_service as _reports
    report=_reports.get_report(report_id)
    try:wanted=int(section_id)
    except (TypeError,ValueError):raise ValueError("Section not found.") from None
    section=next((item for item in report["sections"] if item["id"]==wanted),None)
    if section is None or section["kind"]!=SECTION_KIND:raise ValueError("That is not an External footprint section of this report.")
    pairs=_clean_pairs((section.get("options") or {}).get("osint_targets")) or _report_targets(report)
    if not pairs:raise ValueError(NO_TARGETS_MESSAGE)
    built=build(report,pairs)
    _reports.update_section(section["id"],{"content":built["html"],"options":{"osint_targets":built["targets"],"osint_generated_at":built["generated_at"],"osint_mode":built["mode"]}})
    updated=next(item for item in _reports.get_report(report["id"])["sections"] if item["id"]==wanted)
    _glue._audit("osint_export",mode=built["mode"],format="section",kind="report",reports=1,values=built["values"])
    return {"section":updated,"mode":built["mode"],"profiles":built["profiles"]}
