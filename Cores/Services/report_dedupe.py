import difflib,html,json,re
from Cores import recycle_bin as _recycle_bin
from Cores.Services import reports_service as _reports
from Cores.Services import report_workflow as _workflow
THRESHOLD=55
FINDING_LIMIT=3000
BUCKET_LIMIT=200
GROUP_LIMIT=200
MERGE_LIMIT=20
REASON_LIMIT=6
EXCERPT_MAX=400
SCAN_MAX=6000
AUDIT_UIDS=20
POINTS={"same_title":60,"similar_title":45,"same_cve":40,"same_plugin":40,"same_cwe":10,"same_target":15,"same_location":10,"different_cve":-30,"different_cwe":-10,"different_target":-5}
SIMILAR_FLOOR=0.6
TOOLS=("nmap","nuclei","burp","nessus","openvas","nikto","zap","wpscan","sqlmap","ffuf","gobuster","feroxbuster","dirsearch","testssl","sslyze","sslscan","masscan","metasploit","nxc","crackmapexec","bloodhound","acunetix","qualys","nexpose","trivy","semgrep","whatweb","hydra","enum4linux","smbmap","amass","subfinder","httpx","naabu","wapiti","dalfox","kerbrute","impacket","responder","certipy","linpeas","winpeas")
TOOL_ALIASES={"burpsuite":"burp","burp suite":"burp","burp-suite":"burp","owasp zap":"zap","owasp-zap":"zap","zaproxy":"zap","testssl.sh":"testssl","netexec":"nxc","msf":"metasploit","msfconsole":"metasploit","cme":"crackmapexec"}
SOURCE_LABELS={"note":"notes","autogen":"auto-generate","import":"import","library":"library","osint":"OSINT"}
STOPWORDS=frozenset(("a","an","the","of","on","in","to","for","and","or","with","via","by","is","are","was","at","from","detected","detection","found","vulnerability","vulnerable","issue","finding","possible","potential"))
_SEVERITY_RANK={key:index for index,key in enumerate(_reports.SEVERITIES)}
_BRACKET_RX=re.compile(r"^\s*\[([^\]]{1,80})\]\s*")
_CVE_RX=re.compile(r"CVE-\d{4}-\d{4,19}",re.I)
_CWE_RX=re.compile(r"CWE[-\s:]?(\d{1,6})",re.I)
_PLUGIN_RX=re.compile(r"(?:plugin|nessus|nasl|qid)(?:\s+id)?\s*[:#]?\s*(\d{3,7})\b",re.I)
_TEMPLATE_RX=re.compile(r"template(?:[-\s]id)?\s*[:=]\s*([a-z0-9][a-z0-9_:.-]{2,80})",re.I)
_SLUG_RX=re.compile(r"^[a-z0-9]+(?:[-_:.][a-z0-9]+)+$")
_URL_RX=re.compile(r"\bhttps?://[^\s\"'<>]+",re.I)
_HOSTPORT_RX=re.compile(r"\b((?:\d{1,3}\.){3}\d{1,3}|[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9-]+)+):(\d{1,5})\b",re.I)
_PORT_RX=re.compile(r"\b(?:port\s+|tcp/|udp/)(\d{1,5})\b|\b(\d{1,5})/(?:tcp|udp)\b",re.I)
_IP_RX=re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_WORD_RX=re.compile(r"[a-z0-9]+")
def _text(value):return value if isinstance(value,str) else ""
def _tool(name):
    key=" ".join(_text(name).lower().split())
    key=TOOL_ALIASES.get(key,key)
    return key if key in TOOLS else ""
def tools_of(finding):
    out=[]
    def add(name):
        if name and name.lower() not in [item.lower() for item in out]:out.append(name)
    for name in _workflow.found_by(finding.get("found_by")):add(name)
    source=finding.get("source") if isinstance(finding.get("source"),dict) else {}
    for candidate in [_text(tag) for tag in finding.get("tags") or []]+[_text(source.get("kind")),_text(source.get("ref"))]:add(_tool(candidate))
    bracket=_BRACKET_RX.match(_text(finding.get("title")))
    if bracket:add(_tool(bracket.group(1)))
    for word in _WORD_RX.findall(_text(finding.get("title")).lower()):add(_tool(word))
    if not out:add(SOURCE_LABELS.get(_text(source.get("kind")).lower(),""))
    return _workflow.found_by(out)
def _location(url):
    match=re.match(r"(https?)://([^/\s?#]+)([^\s?#]*)",url,re.I)
    if not match:return ""
    return (match.group(1).lower()+"://"+match.group(2).lower()+(match.group(3).rstrip("/") or "")).rstrip(".,;)")
def signature(finding,linked=()):
    title=_text(finding.get("title"))
    plain=_reports._plain(_text(finding.get("description"))[:SCAN_MAX*4])[:SCAN_MAX]
    references=" ".join(_text(reference) for reference in finding.get("references") or [])[:SCAN_MAX]
    plugins=set()
    core=title
    bracket=_BRACKET_RX.match(title)
    if bracket:
        core=title[bracket.end():] or title
        slug=bracket.group(1).strip().lower()
        if _SLUG_RX.match(slug) and not _tool(slug) and not _CVE_RX.fullmatch(slug):plugins.add(slug)
    scan=title+"\n"+plain+"\n"+references
    for match in _PLUGIN_RX.finditer(scan):plugins.add("plugin:"+match.group(1))
    for match in _TEMPLATE_RX.finditer(scan):plugins.add(match.group(1).lower().rstrip(".:"))
    cves={match.group(0).upper() for match in _CVE_RX.finditer(title+"\n"+plain)}
    for entry in finding.get("cves") or []:
        if isinstance(entry,dict) and _text(entry.get("id")):cves.add(_text(entry.get("id")).upper())
    cwes={match.group(1) for match in _CWE_RX.finditer(_text(finding.get("cwe")))}
    targets=set();locations=set();ports=set()
    values=[_text(name) for name in linked]
    for row in finding.get("affected") or []:
        if isinstance(row,dict):values+=[_text(row.get("name")),_text(row.get("value"))]
    for value in values:
        label=" ".join(value.lower().split())
        if not label:continue
        host=_HOSTPORT_RX.fullmatch(label)
        targets.add(host.group(1) if host else re.sub(r"^https?://([^/:\s]+).*$",r"\1",label))
    for value in values+[title]:
        for match in _URL_RX.finditer(value):
            found=_location(match.group(0))
            if found:locations.add(found)
        for match in _HOSTPORT_RX.finditer(value):locations.add(match.group(1).lower()+":"+match.group(2))
        for match in _PORT_RX.finditer(value):ports.add(match.group(1) or match.group(2))
    for target in targets:
        for port in ports:locations.add(target+":"+port)
    words=[word for word in _WORD_RX.findall(_CVE_RX.sub(" ",core).lower()) if word not in STOPWORDS and not _tool(word)]
    tokens={word for word in words if not word.isdigit() or len(word)>2}
    return {"title_key":" ".join(words),"tokens":tokens,"cves":cves,"cwes":cwes,"plugins":plugins,"targets":targets,"locations":locations}
def _similarity(first,second):
    if not first["tokens"] or not second["tokens"]:return 0.0
    if first["title_key"]==second["title_key"]:return 1.0
    shared=len(first["tokens"]&second["tokens"])
    jaccard=shared/len(first["tokens"]|second["tokens"])
    ratio=difflib.SequenceMatcher(None,first["title_key"],second["title_key"]).ratio()
    return max(jaccard,ratio if shared else 0.0)
def _reason(kind,label,points):return {"kind":kind,"label":label,"points":points}
def pair_score(first,second):
    reasons=[]
    similarity=_similarity(first,second)
    if similarity>=1.0:reasons.append(_reason("same_title","Same title",POINTS["same_title"]))
    elif similarity>=SIMILAR_FLOOR:reasons.append(_reason("similar_title",f"Similar title ({round(similarity*100)}%)",round(POINTS["similar_title"]*similarity)))
    shared=sorted(first["cves"]&second["cves"])
    if shared:reasons.append(_reason("same_cve","Same CVE: "+", ".join(shared[:3]),POINTS["same_cve"]))
    elif first["cves"] and second["cves"]:reasons.append(_reason("different_cve","Different CVEs",POINTS["different_cve"]))
    shared=sorted(first["plugins"]&second["plugins"])
    if shared:reasons.append(_reason("same_plugin","Same plugin or template: "+", ".join(shared[:3]),POINTS["same_plugin"]))
    shared=sorted(first["cwes"]&second["cwes"])
    if shared:reasons.append(_reason("same_cwe","Same CWE: "+", ".join("CWE-"+item for item in shared[:3]),POINTS["same_cwe"]))
    elif first["cwes"] and second["cwes"]:reasons.append(_reason("different_cwe","Different CWEs",POINTS["different_cwe"]))
    shared=sorted(first["targets"]&second["targets"])
    if shared:reasons.append(_reason("same_target","Same target: "+", ".join(shared[:3]),POINTS["same_target"]))
    elif first["targets"] and second["targets"]:reasons.append(_reason("different_target","Different targets",POINTS["different_target"]))
    shared=sorted(first["locations"]&second["locations"])
    if shared:reasons.append(_reason("same_location","Same port or URL: "+", ".join(shared[:2]),POINTS["same_location"]))
    anchored=any(reason["kind"] in ("same_title","similar_title","same_cve","same_plugin") for reason in reasons)
    score=max(0,min(100,sum(reason["points"] for reason in reasons))) if anchored else 0
    return score,reasons
def _retest_pair(first,second):
    return bool((first["retest_of"] and first["retest_of"] in (second["uid"],second["retest_of"])) or (second["retest_of"] and second["retest_of"]==first["uid"]))
def _candidate_pairs(items):
    buckets={}
    for index,item in enumerate(items):
        keys={"t:"+token for token in item["signature"]["tokens"] if len(token)>=4}|{"c:"+cve for cve in item["signature"]["cves"]}|{"p:"+plugin for plugin in item["signature"]["plugins"]}
        if item["signature"]["title_key"]:keys.add("k:"+item["signature"]["title_key"])
        for key in keys:buckets.setdefault(key,[]).append(index)
    pairs=set()
    for key,members in buckets.items():
        if len(members)<2 or (len(members)>BUCKET_LIMIT and key[0]=="t"):continue
        members=members[:BUCKET_LIMIT]
        for position,left in enumerate(members):
            for right in members[position+1:]:pairs.add((left,right))
    return pairs
def find_groups(items):
    parent=list(range(len(items)))
    def root(index):
        while parent[index]!=index:
            parent[index]=parent[parent[index]];index=parent[index]
        return index
    links={}
    for left,right in sorted(_candidate_pairs(items)):
        first,second=items[left],items[right]
        if first["workspace"]!=second["workspace"] or _retest_pair(first,second):continue
        score,reasons=pair_score(first["signature"],second["signature"])
        if score<THRESHOLD:continue
        links[(left,right)]=(score,reasons)
        parent[root(left)]=root(right)
    groups={}
    for (left,right),(score,reasons) in links.items():
        group=groups.setdefault(root(left),{"members":set(),"score":0,"reasons":{}})
        group["members"].update((left,right))
        group["score"]=max(group["score"],score)
        for reason in reasons:
            if reason["points"]>0:group["reasons"].setdefault(reason["label"],reason)
    out=[]
    for group in groups.values():
        members=sorted(group["members"],key=lambda index:_keep_rank(items[index]))[:MERGE_LIMIT+1]
        reasons=sorted(group["reasons"].values(),key=lambda reason:(-reason["points"],reason["label"]))[:REASON_LIMIT]
        out.append({"members":members,"score":group["score"],"reasons":reasons})
    out.sort(key=lambda group:(-group["score"],-len(group["members"]),group["members"][0]))
    return out[:GROUP_LIMIT]
def _keep_rank(item):
    finding=item["finding"]
    return (_SEVERITY_RANK.get(finding["severity"],9),0 if finding["cvss_score"] is not None else 1,-len(_text(finding.get("description"))),-len(finding.get("evidence") or []),finding["id"])
def _scope(scope):
    if scope is None:return 0,""
    if not isinstance(scope,dict):raise ValueError("Invalid duplicate search scope.")
    report_id=scope.get("report_id");project_uid=scope.get("project_uid")
    if report_id not in (None,"",0):
        if isinstance(report_id,bool) or not isinstance(report_id,int) or report_id<0:raise ValueError("Report not found.")
        return report_id,""
    if project_uid in (None,""):return 0,""
    if not isinstance(project_uid,str) or not _reports._UID_RX.match(project_uid):raise ValueError("Unknown project.")
    return 0,project_uid
def _load(cur,report_id,project_uid):
    projects=_reports._report_projects() if project_uid else {}
    reports={}
    for row in cur.execute("SELECT id,uid,title,status,profile_id FROM Reports WHERE archived_at IS NULL OR archived_at=''"):
        if report_id and int(row[0])!=report_id:continue
        if project_uid:
            chip=_reports._project_chip(projects.get(row[1]))
            if not chip or chip["uid"]!=project_uid:continue
        reports[int(row[0])]={"id":int(row[0]),"uid":row[1] or "","title":row[2] or "Untitled report","status":row[3] if row[3] in _reports.REPORT_STATUSES else "draft","workspace":row[4] or ""}
    if report_id and not reports:raise ValueError("Report not found.")
    names={}
    for finding_id,name in cur.execute("SELECT ft.finding_id,t.name FROM ReportFindingTargets ft JOIN ReportFindings f ON f.id=ft.finding_id JOIN ReportTargets t ON t.report_id=f.report_id AND t.uid=ft.report_target_uid ORDER BY ft.finding_id,ft.position,ft.id"):
        if name:names.setdefault(int(finding_id),[]).append(str(name))
    items=[]
    for row in cur.execute(f"SELECT {_reports._FINDING_COLS} FROM ReportFindings ORDER BY updated_at DESC,id DESC").fetchall():
        report=reports.get(int(row[1]))
        if not report:continue
        finding=_reports._finding_dict(row)
        linked=names.get(finding["id"],[])
        items.append({"finding":finding,"report":report,"linked":linked,"workspace":report["workspace"],"uid":finding["uid"],"retest_of":finding["retest_of"],"signature":signature(finding,linked)})
        if len(items)>=FINDING_LIMIT:break
    return items
def _brief(item):
    finding=item["finding"];report=item["report"]
    plain=_reports._plain(finding["description"][:SCAN_MAX*4])
    targets=[];seen=set()
    for name in item["linked"]+[_text(row.get("name")) or _text(row.get("value")) for row in finding["affected"] if isinstance(row,dict)]:
        label=" ".join(name.split())[:200]
        if label and label.lower() not in seen:
            seen.add(label.lower());targets.append(label)
    return {"id":finding["id"],"uid":finding["uid"],"report_id":report["id"],"report_title":report["title"],"report_status":report["status"],"title":finding["title"] or "Untitled finding","severity":finding["severity"],"cvss_score":finding["cvss_score"],
        "has_vector":bool(finding["cvss_vector"]),"status":finding["status"],"column":_workflow.column_of(finding,report["status"]),"targets":targets[:12],"found_by":tools_of(finding),"evidence_count":len(finding["evidence"])+len(finding["retest_evidence"]),
        "excerpt":" ".join(plain.split())[:EXCERPT_MAX],"description_length":len(plain),"cves":sorted(item["signature"]["cves"])[:10],"cwe":finding["cwe"],"created_at":finding["created_at"]}
def duplicates(scope=None):
    report_id,project_uid=_scope(scope)
    with _reports._db() as con:items=_load(con.cursor(),report_id,project_uid)
    groups=[]
    for group in find_groups(items):
        members=[items[index] for index in group["members"]]
        groups.append({"key":"-".join(str(item["finding"]["id"]) for item in sorted(members,key=lambda item:item["finding"]["id"])),"score":group["score"],"reasons":group["reasons"],"suggested_keep":members[0]["finding"]["id"],
            "final":any(item["report"]["status"]=="final" for item in members),"same_report":len({item["report"]["id"] for item in members})==1,"findings":[_brief(item) for item in members]})
    return {"groups":groups,"checked":len(items),"truncated":len(items)>=FINDING_LIMIT,"threshold":THRESHOLD,"report_id":report_id,"project_uid":project_uid}
def _id(value,message):
    if isinstance(value,bool) or not isinstance(value,int) or value<=0:raise ValueError(message)
    return value
def _merge_ids(keep_id,merge_ids):
    keep=_id(keep_id,"Choose the finding to keep.")
    if not isinstance(merge_ids,(list,tuple)):raise ValueError("Choose the findings to merge.")
    out=[]
    for value in merge_ids:
        fid=_id(value,"Invalid finding.")
        if fid==keep:raise ValueError("A finding cannot be merged into itself.")
        if fid not in out:out.append(fid)
    if not out:raise ValueError("Choose the findings to merge.")
    if len(out)>MERGE_LIMIT:raise ValueError(f"Merge at most {MERGE_LIMIT} findings into one.")
    return keep,out
def _choices(choices,ids):
    if choices is None:choices={}
    if not isinstance(choices,dict):raise ValueError("Invalid merge choices.")
    unknown=[key for key in choices if key not in ("title","severity","cvss","description","append_descriptions")]
    if unknown:raise ValueError("Unknown merge choice.")
    out={}
    for key in ("title","severity","cvss","description"):
        value=choices.get(key)
        if value is None:out[key]=ids[0];continue
        if _id(value,"Invalid merge choice.") not in ids:raise ValueError("A merge choice must name one of the merged findings.")
        out[key]=value
    append=choices.get("append_descriptions",True)
    if not isinstance(append,bool):raise ValueError("Invalid merge choice.")
    out["append_descriptions"]=append
    return out
def _union(lists,key):
    out=[];seen=set()
    for values in lists:
        for value in values or []:
            mark=key(value)
            if mark is None or mark in seen:continue
            seen.add(mark);out.append(value)
    return out
def _heading(finding):
    tools=tools_of(finding)
    return "<h4>Also reported as: "+html.escape(finding["title"] or "Untitled finding",quote=False)+(" ("+html.escape(", ".join(tools),quote=False)+")" if tools else "")+"</h4>"
def _combined_description(main,others,append):
    text=main["description"]
    if not append:return text
    seen={main["description"]}
    for finding in others:
        if _reports._rich_empty(finding["description"]) or finding["description"] in seen:continue
        seen.add(finding["description"])
        text+=_heading(finding)+finding["description"]
    return text
def _first_rich(findings,key):return next((finding[key] for finding in findings if not _reports._rich_empty(finding[key])),"")
def _merged_targets(cur,keep,others):
    own={row[0]:row[1] or "" for row in cur.execute("SELECT uid,target_id FROM ReportTargets WHERE report_id=?",(keep["report_id"],)).fetchall()}
    by_target={target_id:uid for uid,target_id in own.items() if target_id}
    links=[dict(link) for link in keep["targets"]];have={link["uid"] for link in links}
    extra=[]
    for finding in others:
        foreign={row[0]:(row[1] or "",row[2] or "") for row in cur.execute("SELECT uid,target_id,name FROM ReportTargets WHERE report_id=?",(finding["report_id"],)).fetchall()} if finding["report_id"]!=keep["report_id"] else {}
        for link in finding["targets"]:
            uid=link["uid"]
            if finding["report_id"]!=keep["report_id"]:
                target_id,name=foreign.get(uid,("",""))
                uid=by_target.get(target_id,"")
                if not uid:
                    if name:extra.append({"target_id":"","name":name,"value":""})
                    continue
            if uid in have:continue
            have.add(uid);links.append({"uid":uid,"keys":list(link.get("keys") or [])})
    return links,extra
def _audit(keep,removed,reports):
    try:
        from Cores.Services import security_service as _security
        uids=[finding["uid"] for finding in removed]
        _security.log_audit_event("finding_merge",f"kept {keep['uid']}; merged {len(uids)}: {', '.join(uids[:AUDIT_UIDS])}; reports {', '.join(sorted(reports)[:AUDIT_UIDS])}",True)
    except Exception:pass
def merge(keep_id,merge_ids,choices=None,options=None):
    if options is not None and not isinstance(options,dict):raise ValueError("Invalid merge options.")
    options=options or {}
    confirmed=options.get("confirm_final") is True
    keep_id,other_ids=_merge_ids(keep_id,merge_ids)
    picks=_choices(choices,[keep_id]+other_ids)
    stamp=_reports._now()
    from Cores.Services import report_board as _board
    actor=_board._actor();origin=_board._origin(options)
    with _reports._db() as con:
        cur=con.cursor()
        keep=_reports._finding_by_id(cur,keep_id)
        others=[_reports._finding_by_id(cur,finding_id) for finding_id in other_ids]
        everyone=[keep]+others
        heads={}
        for finding in everyone:
            if finding["report_id"] in heads:continue
            row=cur.execute("SELECT uid,title,status,profile_id,archived_at FROM Reports WHERE id=?",(finding["report_id"],)).fetchone()
            if not row:raise ValueError("Report not found.")
            heads[finding["report_id"]]={"uid":row[0] or "","title":row[1] or "","status":row[2],"workspace":row[3] or "","archived":bool(row[4])}
        if any(head["archived"] for head in heads.values()):raise ValueError("Findings of an archived report cannot be merged.")
        if len({head["workspace"] for head in heads.values()})>1:raise ValueError("Findings of different workspaces cannot be merged.")
        if any(head["status"]=="final" for head in heads.values()) and not confirmed:raise ValueError("One of these findings belongs to a Final report. Confirm the merge to change a Final report.")
        by_id={finding["id"]:finding for finding in everyone}
        main=by_id[picks["description"]]
        ordered=[main]+[finding for finding in everyone if finding is not main]
        links,extra=_merged_targets(cur,keep,others)
        cvss=by_id[picks["cvss"]]
        patch={"title":by_id[picks["title"]]["title"],"severity":by_id[picks["severity"]]["severity"],"cvss_vector":cvss["cvss_vector"],"cvss_score":cvss["cvss_score"],
            "description":_combined_description(main,[finding for finding in ordered if finding is not main],picks["append_descriptions"]),
            "impact":_first_rich(ordered,"impact"),"steps":_first_rich(ordered,"steps"),"remediation":_first_rich(ordered,"remediation"),
            "cwe":next((finding["cwe"] for finding in everyone if finding["cwe"]),""),"owasp":next((finding["owasp"] for finding in everyone if finding["owasp"]),""),
            "references":_union([finding["references"] for finding in everyone],lambda value:value.lower() if isinstance(value,str) else None),
            "tags":_union([finding["tags"] for finding in everyone],lambda value:value.lower() if isinstance(value,str) else None),
            "cves":_union([finding["cves"] for finding in everyone],lambda value:value.get("id") if isinstance(value,dict) else None),
            "attack":_union([finding["attack"] for finding in everyone],lambda value:json.dumps(value,sort_keys=True,default=str)),
            "evidence":_union([finding["evidence"] for finding in everyone],lambda value:(value.get("evidence_uid"),value.get("asset_uid")) if isinstance(value,dict) else None),
            "retest_evidence":_union([finding["retest_evidence"] for finding in everyone],lambda value:(value.get("evidence_uid"),value.get("asset_uid")) if isinstance(value,dict) else None),
            "affected":_union([finding["affected"] for finding in everyone]+[extra],lambda value:(_text(value.get("name")).lower(),_text(value.get("value")).lower()) if isinstance(value,dict) else None)}
        found=_workflow.found_by([name for finding in everyone for name in tools_of(finding)])
        trail=list(keep["merged_from"])+[{"uid":finding["uid"],"report_uid":heads[finding["report_id"]]["uid"],"title":finding["title"],"found_by":tools_of(finding),"at":stamp,"by":actor} for finding in others]
        column_now=_workflow.column_of(keep,heads[keep["report_id"]]["status"])
        _reports._apply_finding_patch(keep,patch,strict=False)
        keep["found_by"]=found
        keep["merged_from"]=_workflow.merged_from(trail)
        _workflow.record_merge(keep,column_now,len(others),actor,origin,stamp)
        _reports._tv_refresh_finding(cur,keep["report_id"],keep)
        cur.execute("UPDATE ReportFindings SET title=?,severity=?,cvss_vector=?,cvss_score=?,status=?,data=?,updated_at=? WHERE id=?",(keep["title"],keep["severity"],keep["cvss_vector"],keep["cvss_score"],keep["status"],_reports._finding_data(keep),stamp,keep["id"]))
        _reports._set_finding_targets(cur,keep["id"],keep["report_id"],links)
        for finding in others:
            head=heads[finding["report_id"]]
            _recycle_bin.put_entry_cur(cur,_reports.TYPE_REPORT_FINDING,finding["title"] or "Untitled finding",{"finding":_reports._finding_payload(finding),"report_id":finding["report_id"],"report_uid":head["uid"],"report_title":head["title"]},source=head["title"] or "Report",entity_key=finding["uid"])
            cur.execute("DELETE FROM ReportFindings WHERE id=?",(finding["id"],))
            cur.execute("DELETE FROM ReportFindingTargets WHERE finding_id=?",(finding["id"],))
        for report_id in heads:
            _reports._renumber(cur,"ReportFindings",report_id,[row[0] for row in cur.execute("SELECT id FROM ReportFindings WHERE report_id=? ORDER BY position,id",(report_id,)).fetchall()])
            _reports._touch(cur,report_id,stamp)
        merged=_reports._finding_by_id(cur,keep["id"])
    _audit(keep,others,{head["uid"] for head in heads.values()})
    return {"finding":merged,"removed":[finding["id"] for finding in others],"reports":sorted(heads),"found_by":found}
