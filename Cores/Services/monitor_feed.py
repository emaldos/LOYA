import json,re
from datetime import datetime,timedelta,timezone
from Cores.Services import osint_privacy as _privacy
KINDS=("port","subdomain","domain","host","certificate","account","email","person","leak","header","document","screenshot","other")
KIND_LABELS={"port":"Port","subdomain":"Subdomain","domain":"Domain","host":"Host","certificate":"Certificate","account":"Account","email":"Email","person":"Person","leak":"Leak","header":"Header","document":"Document","screenshot":"Screenshot","other":"Other"}
SOURCES=("osint","chain","schedule","profile","screenshot")
SOURCE_LABELS={"osint":"OSINT history","chain":"Chain diff","schedule":"Scheduled run","profile":"Profile ports","screenshot":"Screenshot compare"}
CHANGES=("added","removed","changed")
SEVERITIES=("high","medium","low")
HIGH_WHEN_ADDED=("port","leak")
MEDIUM_WHEN_ADDED=("subdomain","domain","host","certificate","account","email","person")
MEDIUM_WHEN_CHANGED=("port","header","certificate","screenshot")
FILTER_KEYS=("kinds","sources","severities","changes","target_id","since","until","query","limit","offset")
PAGE_DEFAULT=50
PAGE_MAX=200
TARGETS_MAX=300
HISTORY_PER_TARGET=2000
RUNS_MAX=200
NODE_ITEMS_MAX=200
SCHEDULES_MAX=200
LOGS_PER_SCHEDULE=50
ITEMS_MAX=20000
LABEL_MAX=300
QUERY_MAX=120
SUMMARY_DAYS=7
SUMMARY_ROWS=6
SUMMARY_TTL=60
SOURCE_RANK={"schedule":0,"chain":1,"osint":2,"profile":3,"screenshot":4}
PERSONAL_KINDS={"account":"handle","email":"email","person":"name"}
RECORD_KINDS={"employees":"name","social_accounts":"account","identity":"handle"}
GUARDED_SECTIONS=("employees","social_accounts","identity","ad_users")
OPEN_FIELDS=("job_title","department","platform","account_type","verification_status","directory","status","seniority","role")
GUARDED_PATHS=("documents.internal_paths",)
TYPE_KINDS={"port":"port","service":"port","subdomain":"subdomain","domain":"domain","host":"host","ip":"host","ipv4":"host","ipv6":"host","address":"host","certificate":"certificate","account":"account","social account":"account","username":"account","handle":"account","email":"email","person":"person","employee":"person","breach":"leak","leak":"leak","document":"document","image":"document","header":"header"}
HEADER_NAMES=("server","x-powered-by","content-security-policy","strict-transport-security","x-frame-options","x-content-type-options","set-cookie","referrer-policy","permissions-policy","via","x-aspnet-version","access-control-allow-origin","cache-control","location","www-authenticate","content-type","x-xss-protection")
_DATE_RX=re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TARGET_RX=re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
_PORT_RX=re.compile(r"^\S+[ :]\d{1,5}/(?:tcp|udp|sctp)\b",re.I)
_IP_RX=re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$|^[0-9a-f:]{3,39}$",re.I)
_HOST_RX=re.compile(r"^(?:\*\.)?(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$",re.I)
_HEADER_RX=re.compile(r"^[A-Za-z][A-Za-z0-9-]{1,60}:\s")
_EMAIL_RX=_privacy._EMAIL
def _text(value,limit=LABEL_MAX):return " ".join(str(value if value is not None else "").replace("\x00","").split())[:limit]
def _mask_emails(text):return _EMAIL_RX.sub(lambda match:_privacy.mask_email(match.group(0)),text)
def severity(kind,change):
    if change=="removed":return "low"
    if change=="added":return "high" if kind in HIGH_WHEN_ADDED else "medium" if kind in MEDIUM_WHEN_ADDED else "low"
    return "medium" if kind in MEDIUM_WHEN_CHANGED else "low"
def kind_of_path(path):
    path=str(path or "");section=path.split(".",1)[0]
    if path in ("network.subdomains","domains.subdomains"):return "subdomain"
    if section=="domains" or path=="online.domains":return "domain"
    if section=="hosts" or path in ("network.ipv4_addresses","network.ipv6_addresses"):return "host"
    if section=="certificates":return "certificate"
    if section=="breaches":return "leak"
    if section in ("social_accounts","identity") or path=="employees.work_account_names":return "account"
    if path in ("employees.work_emails","company.business_emails"):return "email"
    if section=="employees":return "person"
    if section=="documents":return "document"
    return "other"
def kind_of_text(text):
    text=str(text or "").strip()
    if _PORT_RX.match(text):return "port"
    if _EMAIL_RX.fullmatch(text):return "email"
    if _IP_RX.match(text):return "host"
    if _HOST_RX.match(text):return "subdomain" if text.lstrip("*.").count(".")>1 else "domain"
    if _HEADER_RX.match(text):return "header"
    return "other"
def privacy_kind(path):
    path=str(path or "");section,_dot,field=path.partition(".")
    found=_privacy.FIELD_KINDS.get(path)
    if found:return found
    if not field:return RECORD_KINDS.get(section)
    if path in GUARDED_PATHS or (section in GUARDED_SECTIONS and field not in OPEN_FIELDS):return "handle"
    return None
def mask_text(value,kind=None):
    text=_text(value)
    if not text:return ""
    if kind=="account":
        handle,joiner,platform=text.partition(" on ")
        return _privacy.mask_handle(handle)+joiner+platform if joiner and handle.strip() and " " not in handle.strip() else _privacy.mask_value(text,"handle")
    return _privacy.mask_value(text,kind) if kind else _mask_emails(text)
def _stamp_key(stamp):
    text=str(stamp or "").strip().replace(" ","T")
    if text.endswith("Z"):text=text[:-1]+"+00:00"
    try:moment=datetime.fromisoformat(text)
    except ValueError:
        try:moment=datetime.strptime(text[:19],"%Y-%m-%dT%H:%M:%S")
        except ValueError:return 0.0
    if moment.tzinfo is None:moment=moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()
def _day(stamp):
    key=_stamp_key(stamp)
    return datetime.fromtimestamp(key,timezone.utc).strftime("%Y-%m-%d") if key else ""
def _list_filter(raw,allowed,name):
    if raw in (None,"",[]):return []
    if isinstance(raw,str):raw=[part for part in raw.split(",")]
    if not isinstance(raw,(list,tuple)) or len(raw)>len(allowed):raise ValueError("The "+name+" filter takes a short list.")
    out=[]
    for item in raw:
        text=_text(item,40).lower()
        if not text:continue
        if text not in allowed:raise ValueError("Unknown "+name+" "+text+". Use one of: "+", ".join(allowed)+".")
        if text not in out:out.append(text)
    return out
def _date_filter(raw):
    text=_text(raw,40)
    if not text:return ""
    if not _DATE_RX.match(text[:10]):raise ValueError("Use a date like 2026-12-01.")
    try:datetime.strptime(text[:10],"%Y-%m-%d")
    except ValueError:raise ValueError("That date does not exist.") from None
    return text[:10]
def _whole(raw,default,low,high):
    if raw in (None,""):return default
    if isinstance(raw,bool):raise ValueError("Limit and offset are whole numbers.")
    try:number=int(raw)
    except (TypeError,ValueError):raise ValueError("Limit and offset are whole numbers.") from None
    return max(low,min(high,number))
def clean_filters(filters):
    filters=filters if isinstance(filters,dict) else {}
    unknown=[key for key in filters if key not in FILTER_KEYS]
    if unknown:raise ValueError("Unknown filter "+_text(unknown[0],40)+".")
    target_id=_text(filters.get("target_id"),200)
    if target_id and not _TARGET_RX.match(target_id):raise ValueError("Choose a profile.")
    since=_date_filter(filters.get("since"));until=_date_filter(filters.get("until"))
    if since and until and until<since:raise ValueError("The end date is before the start date.")
    return {"kinds":_list_filter(filters.get("kinds"),KINDS,"kind"),"sources":_list_filter(filters.get("sources"),SOURCES,"source"),"severities":_list_filter(filters.get("severities"),SEVERITIES,"severity"),"changes":_list_filter(filters.get("changes"),CHANGES,"change"),"target_id":target_id,"since":since,"until":until,"query":_text(filters.get("query"),QUERY_MAX).lower(),"limit":_whole(filters.get("limit"),PAGE_DEFAULT,1,PAGE_MAX),"offset":_whole(filters.get("offset"),0,0,ITEMS_MAX)}
def _context(project_id):
    from Cores.Services import targets_service as _targets_service
    from Cores.Services.projects import store as _projects
    project=None
    if project_id not in (None,"",0,"0"):
        project=_projects.get(project_id)
        workspace_id=project["workspace_id"]
    else:workspace_id=_projects.active_workspace_id()
    rows=[row for row in _targets_service.Store(workspace_id).targets if isinstance(row,dict) and row.get("id")]
    project_uids=set()
    if project is not None:
        linked={str(link.get("ref")) for link in _projects.links(project["id"],"target")}
        rows=[row for row in rows if str(row.get("id")) in linked]
        project_uids.add(project["uid"])
    else:
        rows=[row for row in rows if not row.get("archived_at")]
        try:project_uids={item["uid"] for item in _projects.list_projects(True) if item.get("workspace_id")==workspace_id}
        except Exception:project_uids=set()
    rows=rows[:TARGETS_MAX]
    return {"project":project,"workspace_id":workspace_id,"rows":rows,"names":{str(row["id"]):_text(row.get("name"),200) or "Profile" for row in rows},"project_uids":project_uids}
def _item(source,number,at,kind,change,label,target_id="",detail="",old_value="",new_value="",origin="",ref="",by="",masked=False,count=1):
    kind=kind if kind in KINDS else "other";change=change if change in CHANGES else "changed"
    return {"id":source+":"+str(number),"at":str(at or ""),"kind":kind,"change":change,"severity":severity(kind,change),"label":_text(label) or "(no value)","detail":_text(detail),"old_value":_text(old_value),"new_value":_text(new_value),"source":source,"origin":_text(origin,120),"target_id":str(target_id or ""),"ref":_text(ref,200),"by":_text(by,40),"masked":bool(masked),"count":max(1,int(count))}
def _field_title(path):
    from Cores.Services.profiles import catalog as _catalog
    path=str(path or "")
    spec=_catalog.field(path) if "." in path else None
    if spec:return _text(spec.get("label") or path,80)
    section=_catalog.section(path.split(".",1)[0]) or {}
    title=_text(section.get("record_label") or section.get("title") or path,80)
    return title[:1].upper()+title[1:]
def _osint_items(context,since,until,notes):
    from Cores.Services.osint import history as _history
    from Cores.Services.osint import model as _model
    if not context["rows"]:return []
    if not _model.tables_ready():return []
    out=[]
    with _model.connection() as con:
        for row in context["rows"]:
            target_id=str(row["id"])
            for change in _history.list_for(context["workspace_id"],target_id,since,until,None,HISTORY_PER_TARGET,con):
                path=change["path"];kind=kind_of_path(path);private=privacy_kind(path)
                old_value=mask_text(change["old_value"],private);new_value=mask_text(change["new_value"],private)
                verb="removed" if change["change"] in ("removed","stale") else change["change"]
                label=old_value if verb=="removed" else new_value or old_value
                detail=_field_title(path)
                if change["change"]=="stale":detail+=", no longer seen"
                elif verb=="changed" and old_value:detail+=", was "+old_value
                out.append(_item("osint",change["id"],change["at"],kind,verb,label,target_id,detail,old_value,new_value,change["source"],change["ref"],change["by"],bool(private) or old_value!=_text(change["old_value"]) or new_value!=_text(change["new_value"])))
    return out
def _scrub(text):
    try:
        from Cores.Services import run_schedules as _schedules
        return _schedules.scrub(text)
    except Exception:return text
def _value_text(value):
    if isinstance(value,dict):
        if "field" in value:return _text(str(value.get("field"))+": "+_value_text(value.get("value") if "value" in value else value.get("after")))
        for key in ("label","key","name","value","host","address","domain"):
            if isinstance(value.get(key),(str,int,float)) and not isinstance(value.get(key),bool) and str(value.get(key)).strip():return _text(value.get(key))
        try:return _text(json.dumps(value,ensure_ascii=False,sort_keys=True,default=str))
        except (TypeError,ValueError):return _text(value)
    if isinstance(value,(list,tuple)):return _text(", ".join(_value_text(item) for item in value[:10]))
    return _text(value)
def _diff_entry(value,compare,title):
    if compare=="entities" and isinstance(value,dict):
        kind=TYPE_KINDS.get(_text(value.get("type"),40).lower(),"other")
        return kind,_text(value.get("label") or value.get("key"))
    if isinstance(value,dict) and "field" in value:
        name=_text(value.get("field"),80)
        return ("header" if name.lower() in HEADER_NAMES or "header" in title.lower() else "other"),_value_text(value)
    text=_value_text(value)
    return kind_of_text(text),text
def _safe_label(kind,text):
    private=PERSONAL_KINDS.get(kind)
    shown=mask_text(_scrub(text),private)
    return shown,bool(private) or shown!=_text(text)
def diff_items(run_id,node_id,parsed,at,target_id,origin,title=""):
    compare=_text(parsed.get("compare"),20);out=[];number=0
    for change,key in (("added","added"),("removed","removed")):
        for value in (parsed.get(key) or [])[:NODE_ITEMS_MAX]:
            kind,text=_diff_entry(value,compare,title)
            label,masked=_safe_label(kind,text)
            number+=1
            out.append(_item("chain",run_id+":"+node_id+":"+str(number),at,kind,change,label,target_id,title,"","",origin,run_id,"chain",masked))
    for value in (parsed.get("changes") or [])[:NODE_ITEMS_MAX] if isinstance(parsed.get("changes"),list) else []:
        if not isinstance(value,dict):continue
        after=value.get("after");before=value.get("before")
        if "field" in value:
            name=_text(value.get("field"),80)
            kind="header" if name.lower() in HEADER_NAMES or "header" in title.lower() else "other"
            text=name;old_text=_value_text(before);new_text=_value_text(after)
        else:
            kind,text=_diff_entry(after if after is not None else value.get("key"),compare,title)
            old_text=_value_text(before) if compare!="entities" else _text((before or {}).get("label") if isinstance(before,dict) else before)
            new_text=_value_text(after) if compare!="entities" else text
        label,masked=_safe_label(kind,text)
        old_shown,old_masked=_safe_label(kind,old_text);new_shown,new_masked=_safe_label(kind,new_text)
        number+=1
        out.append(_item("chain",run_id+":"+node_id+":"+str(number),at,kind,"changed",label,target_id,title,old_shown,new_shown,origin,run_id,"chain",masked or old_masked or new_masked))
    return out
def _is_diff(parsed):return isinstance(parsed,dict) and isinstance(parsed.get("added"),list) and isinstance(parsed.get("removed"),list) and "compare" in parsed and not parsed.get("first_run")
def _chain_items(context,since,notes):
    from Cores import common_db as _common_db
    from Cores.Services import flow_store as _flow_store
    if _common_db.db_locked():return []
    try:
        from Cores.Services import flow_engine as _flow_engine
        _flow_engine.flush_pending()
    except Exception:pass
    project=context["project"]
    sql="SELECT run_id,chain_name,source,started_at,ended_at,data FROM ChainRuns WHERE mode='run' AND data LIKE '%\"first_run\"%'";params=[]
    if project is not None:
        sql+=" AND data LIKE ? ESCAPE '\\'";params.append('%"project\\_uid":"'+project["uid"].replace("_","\\_")+'"%')
    if since:
        sql+=" AND started_at>=?";params.append(since)
    sql+=" ORDER BY started_at DESC,id DESC LIMIT ?";params.append(RUNS_MAX)
    con=_flow_store._con()
    try:rows=con.execute(sql,params).fetchall()
    finally:con.close()
    out=[]
    for run_id,chain_name,_source,started_at,ended_at,data in rows:
        try:status=json.loads(data) if isinstance(data,str) and data else {}
        except ValueError:continue
        if not isinstance(status,dict):continue
        target_id=_text(status.get("target_id"),120);run_project=_text(status.get("project_uid"),40)
        if project is not None and run_project!=project["uid"]:continue
        if project is None and target_id not in context["names"] and run_project not in context["project_uids"]:continue
        titles=status.get("node_titles") if isinstance(status.get("node_titles"),dict) else {}
        for node_id,record in (status.get("nodes") or {}).items() if isinstance(status.get("nodes"),dict) else []:
            output=record.get("output") if isinstance(record,dict) and isinstance(record.get("output"),dict) else {}
            parsed=output.get("parsed")
            if not _is_diff(parsed):continue
            title=_text(titles.get(node_id) or record.get("title") or "Diff",120)
            out.extend(diff_items(str(run_id),str(node_id),parsed,record.get("ended_at") or ended_at or started_at,target_id if target_id in context["names"] else "",_text(chain_name,120) or "Chain",title))
    return out
def _schedule_items(context,notes):
    from Cores.Services import run_schedules as _schedules
    project=context["project"]
    try:schedules=_schedules.list_schedules({"project_uid":project["uid"]} if project is not None else {"workspace_id":context["workspace_id"]})
    except Exception:return []
    out=[]
    for schedule in schedules[:SCHEDULES_MAX]:
        try:logs=_schedules.log(schedule["id"],LOGS_PER_SCHEDULE)
        except Exception:continue
        name=_text(schedule.get("name"),120) or "Schedule"
        for entry in logs:
            summary=entry.get("summary") if isinstance(entry.get("summary"),dict) else {}
            at=entry.get("ended_at") or entry.get("started_at") or entry.get("planned_at")
            number=0
            for diff in summary.get("diff") if isinstance(summary.get("diff"),list) else []:
                if not isinstance(diff,dict):continue
                target_id=_text(diff.get("target_id"),120)
                for line in (diff.get("lines") or [])[:NODE_ITEMS_MAX] if isinstance(diff.get("lines"),list) else []:
                    text=_text(line)
                    change={"+":"added","-":"removed","~":"changed"}.get(text[:1])
                    if not change:continue
                    body=_mask_emails(text[1:].strip());old_value="";new_value=""
                    if change=="changed" and " -> " in body:
                        body,_arrow,new_value=body.partition(" -> ");old_value=body
                    number+=1
                    out.append(_item("schedule",str(entry.get("id"))+":"+str(number),at,"port",change,body,target_id if target_id in context["names"] else "","Port scan",old_value,new_value,name,schedule.get("uid"),"schedule"))
            for diff in summary.get("entity_diff") if isinstance(summary.get("entity_diff"),list) else []:
                if not isinstance(diff,dict):continue
                target_id=_text(diff.get("target_id"),120)
                for change,key in (("added","new"),("removed","removed"),("changed","changed")):
                    for type_name,count in (diff.get(key) or {}).items() if isinstance(diff.get(key),dict) else []:
                        if not isinstance(count,int) or isinstance(count,bool) or count<1:continue
                        kind=TYPE_KINDS.get(_text(type_name,40).lower(),"other")
                        number+=1
                        out.append(_item("schedule",str(entry.get("id"))+":"+str(number),at,kind,change,str(count)+" "+{"added":"new","removed":"removed","changed":"changed"}[change]+" "+_text(type_name,40)+(" items" if count!=1 else " item"),target_id if target_id in context["names"] else "","Counts from the run",origin=name,ref=schedule.get("uid"),by="schedule",count=count))
    return out
def port_label(entry):
    service=" ".join(part for part in (_text(entry.get("service"),60),_text(entry.get("product"),60),_text(entry.get("version"),40)) if part)
    return (_text(entry.get("host_address"),120) or "?")+" "+str(entry.get("port"))+"/"+(_text(entry.get("protocol"),10).lower() or "tcp")+(" "+service if service else "")
def _profile_items(context):
    out=[]
    for row in context["rows"]:
        profile=row.get("profile") if isinstance(row.get("profile"),dict) else {}
        target_id=str(row["id"])
        for entry in profile.get("ports") if isinstance(profile.get("ports"),list) else []:
            if not isinstance(entry,dict) or not entry.get("id"):continue
            label=port_label(entry);origin=_text(entry.get("source"),40);status=_text(entry.get("status"),20).lower() or "open"
            added_at=_text(entry.get("added_at"),40)
            if added_at:out.append(_item("profile",target_id+":"+str(entry["id"])+":a",added_at,"port" if status=="open" else "other","added",label,target_id,"Port "+status,"","",origin,"port:"+str(entry["id"]),"import"))
            changed_at=_text(entry.get("status_changed_at"),40)
            if changed_at and changed_at!=added_at:out.append(_item("profile",target_id+":"+str(entry["id"])+":s",changed_at,"port","removed" if status in ("closed","filtered") else "changed",label,target_id,"Port is now "+status,"",status,origin,"port:"+str(entry["id"]),"import"))
            stale_at=_text(entry.get("stale_since"),40)
            if entry.get("stale") and stale_at:out.append(_item("profile",target_id+":"+str(entry["id"])+":x",stale_at,"port","removed",label,target_id,"Not seen in the last scan","","",origin,"port:"+str(entry["id"]),"import"))
    return out
def _screenshot_items(context):
    from Cores.Services import screenshot_compare as _compare
    project=context["project"]
    out=[]
    for found in _compare.changed_screenshots(project["uid"] if project is not None else None,context["project_uids"]):
        label=_scrub(found["url"])
        item=_item("screenshot",found["current_uid"],found["at"],"screenshot","changed",label,"","Screenshot changed, "+str(int(round(found["ratio"]*100)))+"% of the page"+(", new size" if found["size_changed"] else ""),"","","Screenshot compare",found["current_uid"],"import")
        item["compare"]={"current_uid":found["current_uid"],"previous_uid":found["previous_uid"],"ratio":found["ratio"],"distance":found["distance"],"grid":found["grid"],"cells":found["cells"]}
        out.append(item)
    return out
def _dedupe(items):
    seen={};out=[]
    for item in sorted(items,key=lambda item:SOURCE_RANK.get(item["source"],9)):
        if item["kind"]=="port" and item["target_id"] and item["count"]==1:
            key=(item["target_id"],item["change"]," ".join(item["label"].lower().split()[:2]),_day(item["at"]))
            if key in seen and seen[key]!=item["source"]:continue
            seen.setdefault(key,item["source"])
        out.append(item)
    return out
def _matches(item,clean):
    if clean["kinds"] and item["kind"] not in clean["kinds"]:return False
    if clean["sources"] and item["source"] not in clean["sources"]:return False
    if clean["severities"] and item["severity"] not in clean["severities"]:return False
    if clean["changes"] and item["change"] not in clean["changes"]:return False
    if clean["target_id"] and item["target_id"]!=clean["target_id"]:return False
    day=_day(item["at"])
    if clean["since"] and day<clean["since"]:return False
    if clean["until"] and day>clean["until"]:return False
    if clean["query"] and clean["query"] not in " ".join((item["label"],item["detail"],item["origin"],item["target_name"])).lower():return False
    return True
def collect(project_id=None,clean=None):
    clean=clean or clean_filters(None)
    context=_context(project_id)
    notes=[];items=[]
    wanted=clean["sources"] or list(SOURCES)
    for source,loader in (("osint",lambda:_osint_items(context,clean["since"],clean["until"],notes)),("chain",lambda:_chain_items(context,clean["since"],notes)),("schedule",lambda:_schedule_items(context,notes)),("profile",lambda:_profile_items(context)),("screenshot",lambda:_screenshot_items(context))):
        if source not in wanted:continue
        try:items.extend(loader())
        except Exception as error:notes.append(SOURCE_LABELS[source]+" could not be read ("+type(error).__name__+").")
    items=_dedupe(items)
    for item in items:item["target_name"]=context["names"].get(item["target_id"],"")
    items=[item for item in items if _matches(item,clean)]
    items.sort(key=lambda item:(_stamp_key(item["at"]),item["id"]),reverse=True)
    return context,items[:ITEMS_MAX],notes,len(items)>ITEMS_MAX
def _counts(items,key,names):
    out={name:0 for name in names}
    for item in items:out[item[key]]=out.get(item[key],0)+1
    return out
def _project_view(project):return {"id":project["id"],"uid":project["uid"],"name":project["name"]} if project else None
def feed(project_id=None,filters=None):
    clean=clean_filters(filters)
    context,items,notes,truncated=collect(project_id,clean)
    page=items[clean["offset"]:clean["offset"]+clean["limit"]]
    return {"project":_project_view(context["project"]),"workspace_id":context["workspace_id"],"items":page,"total":len(items),"offset":clean["offset"],"limit":clean["limit"],"more":clean["offset"]+clean["limit"]<len(items),"counts":{"kind":_counts(items,"kind",KINDS),"severity":_counts(items,"severity",SEVERITIES),"source":_counts(items,"source",SOURCES),"change":_counts(items,"change",CHANGES)},"targets":[{"id":target_id,"name":name} for target_id,name in sorted(context["names"].items(),key=lambda pair:pair[1].lower())],"filters":{key:clean[key] for key in ("kinds","sources","severities","changes","target_id","since","until","query")},"notes":notes,"truncated":truncated,"masked":True}
def summary(project_id=None,days=SUMMARY_DAYS):
    days=_whole(days,SUMMARY_DAYS,1,90)
    since=(datetime.now(timezone.utc)-timedelta(days=days)).strftime("%Y-%m-%d")
    context,items,notes,_truncated=collect(project_id,clean_filters({"since":since}))
    return {"project":_project_view(context["project"]),"days":days,"since":since,"total":len(items),"severity":_counts(items,"severity",SEVERITIES),"kind":{key:value for key,value in _counts(items,"kind",KINDS).items() if value},"items":items[:SUMMARY_ROWS],"profiles":len(context["names"]),"notes":notes}
_summary_cache={}
def cached_summary(ttl=SUMMARY_TTL):
    import time
    from Cores import common_db as _common_db
    from Cores.Services.projects import store as _projects
    key=(_common_db.db_path(),_projects.active_workspace_id())
    found=_summary_cache.get(key)
    now=time.monotonic()
    if found and now-found[0]<ttl:return found[1]
    result=summary(None)
    _summary_cache.clear()
    _summary_cache[key]=(now,result)
    return result
def forget_summary():_summary_cache.clear()
def meta():return {"kinds":[{"id":kind,"label":KIND_LABELS[kind]} for kind in KINDS],"sources":[{"id":source,"label":SOURCE_LABELS[source]} for source in SOURCES],"severities":list(SEVERITIES),"changes":list(CHANGES),"page":PAGE_DEFAULT,"page_max":PAGE_MAX}
