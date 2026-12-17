import sys,time
from datetime import datetime,timezone,timedelta
from Cores import common_db,target_profiles
from Cores import secret_keys as _secret_keys
CATALOG=[
    {"id":"schedules","label":"Schedules","icon":"flow-schedule","kind":"schedules","default_size":"1x1.5","group":"Automation","description":"Scheduled runs in this workspace: what runs next and when, and whether scheduled runs are on."},
    {"id":"expiry_alerts","label":"Expiring Soon","icon":"certificate","kind":"expiry","default_size":"1x1.5","group":"Targets","description":"Certificates and domain registrations that expire within 30 days, and project or task dates that are close."},
    {"id":"osint_summary","label":"OSINT Summary","icon":"globe","kind":"osint","default_size":"1x1.5","group":"OSINT","description":"How many records each section holds in this workspace and how many items wait for review. Counts only, no personal values."},
    {"id":"findings_board","label":"Findings Board","icon":"board-columns","kind":"board","default_size":"1x1","group":"Reporting","description":"Findings per board column (New, Confirmed, Reported, Retest, Fixed) and the open ones by severity."},
    {"id":"recent_evidence","label":"Recent Evidence","icon":"image","kind":"evidence","default_size":"1x1.5","group":"Reporting","description":"The latest evidence items: commands, recordings, text and screenshots. Secret values stay hidden."},
    {"id":"team_chat","label":"Team Chat","icon":"chat","kind":"teamchat","default_size":"1x1","group":"Team","description":"Unread messages per room. Message text is never shown here."},
    {"id":"cve_watch","label":"CVE Watch","icon":"bug","kind":"cve","default_size":"1x1.5","group":"CVE","description":"New Known Exploited Vulnerabilities and the CVEs that match your watchlist."},
    {"id":"capture_inbox","label":"Capture Inbox","icon":"clipboard-check","kind":"inbox","default_size":"1x1","group":"Notes","description":"Inbox notes filled by Quick Capture and the screenshots captured this week."},
    {"id":"project_time","label":"Project Time","icon":"gauge","kind":"time","default_size":"1x1","group":"Projects","description":"The running timer, time tracked today and this week, and the projects it went to."},
    {"id":"pivot_status","label":"Pivot Status","icon":"network","kind":"pivot","default_size":"1x1","group":"Projects","description":"Pivot proxies of the projects in this workspace and what uses them. Passwords are never shown."},
    {"id":"loot_counts","label":"Loot","icon":"key","kind":"loot","default_size":"1x1","group":"Targets","description":"Loot in this workspace by kind and by profile. Counts only, never a username or a secret."},
]
_cache={}
def _dash():
    from Cores.Services import dashboard_service
    return dashboard_service
def _cached(name,ttl,reader):
    key=(name,common_db.db_path(),target_profiles.active_profile_id())
    stamp=time.monotonic()
    hit=_cache.get(key)
    if hit and stamp-hit[0]<ttl:return hit[1]
    value=reader()
    _cache[key]=(stamp,value)
    return value
def clear_cache():_cache.clear()
def _now(now=None):return now if now is not None else time.time()
def _until(seconds):
    seconds=int(seconds)
    if seconds<=0:return "due now"
    if seconds<3600:return f"in {max(1,seconds//60)}m"
    if seconds<86400:return f"in {seconds//3600}h {(seconds%3600)//60}m"
    return f"in {seconds//86400}d"
def _days_text(days):
    if days==0:return "today"
    if days==1:return "tomorrow"
    if days==-1:return "yesterday"
    return f"in {days} days" if days>0 else f"{-days} days ago"
def _label(section):return str(section or "").replace("_"," ").strip().capitalize() or "Other"
SCHEDULE_KINDS={"chain":"Chain","diagram":"Diagram","rescan":"Rescan"}
def schedules(limit=8,now=None):
    from Cores.Services import run_schedules as _runs
    dash=_dash()
    stamp=_now(now)
    workspace=target_profiles.active_profile_id()
    settings=_runs.get_settings()
    with _runs.connection() as con:
        total,enabled=con.execute("SELECT COUNT(*),COALESCE(SUM(enabled),0) FROM RunSchedules WHERE workspace_id IN ('',?)",(workspace,)).fetchone()
    items=[]
    for row in _runs.enabled_rows():
        if row.get("workspace_id") not in ("",None,workspace):continue
        due=dash._parse_iso_ts(row.get("next_run_at"))
        if due is None:continue
        last=dash._parse_iso_ts(row.get("last_run_at"))
        items.append({"id":int(row["id"]),"name":str(row.get("name") or "").strip() or "Schedule","kind":row.get("kind") or "","kind_label":SCHEDULE_KINDS.get(row.get("kind"),"Run"),"when":_runs.spec_text(row.get("spec")),"next_run_at":row.get("next_run_at") or "","next_in":int(due-stamp),"next_text":_until(due-stamp),"last_text":dash._relative_time(last) if last else "","project_uid":row.get("project_uid") or ""})
    return {"enabled":bool(settings.get("enabled")),"total":int(total or 0),"on":int(enabled or 0),"due_day":sum(1 for item in items if item["next_in"]<86400),"items":items[:limit]}
SCHEDULES_EMPTY={"enabled":False,"total":0,"on":0,"due_day":0,"items":[]}
def expiry_alerts(limit=12,now=None):
    from Cores.Services import alerts_service as _alerts
    today=_alerts._today(datetime.fromtimestamp(now,timezone.utc) if now is not None else None)
    today=today.date() if isinstance(today,datetime) else today
    notices=list(_alerts._expiry_notices(today))
    workspace=target_profiles.active_profile_id()
    with _dash()._connect() as con:
        cur=con.cursor()
        own={int(row[0]) for row in cur.execute("SELECT id FROM Projects WHERE workspace_id=?",(workspace,)).fetchall()}
        notices+=[notice for notice in _alerts._project_notices(cur,today) if int((notice.get("place") or {}).get("id") or 0) in own]
    items=[]
    for notice in notices:
        place=notice.get("place") if isinstance(notice.get("place"),dict) else {}
        days=int(notice.get("days_left") or 0)
        items.append({"kind":notice.get("kind") or "expiry","text":str(notice.get("message") or ""),"date":str(notice.get("date") or ""),"days_left":days,"when":_days_text(days),"level":"bad" if days<=1 else ("warn" if days<=7 else "info"),"place_kind":str(place.get("kind") or ""),"place_id":place.get("id") or "","place_name":str(place.get("name") or "")})
    items.sort(key=lambda item:(item["days_left"],item["text"]))
    return {"total":len(items),"week":sum(1 for item in items if item["days_left"]<=7),"overdue":sum(1 for item in items if item["days_left"]<0),"items":items[:limit]}
EXPIRY_EMPTY={"total":0,"week":0,"overdue":0,"items":[]}
def osint_summary(limit=8):
    targets=_dash()._read_targets()
    sections={};top=[];records=0
    for target in targets:
        profile=target.get("profile") if isinstance(target.get("profile"),dict) else {}
        stored=profile.get("records") if isinstance(profile.get("records"),dict) else {}
        own=0
        for section,rows in stored.items():
            if not isinstance(rows,list) or not rows:continue
            sections[section]=sections.get(section,0)+len(rows)
            own+=len(rows)
        records+=own
        if own:top.append({"id":str(target.get("id") or ""),"name":str(target.get("name") or ""),"count":own})
    top.sort(key=lambda item:(-item["count"],item["name"].lower()))
    held=0;state="ok"
    try:
        from Cores.Services.osint import model as _model
        if _model.tables_ready():
            with _model.connection() as con:held=int(con.execute("SELECT COUNT(*) FROM OsintHeld WHERE workspace_id=? AND expires_at>?",(target_profiles.active_profile_id(),_model.now())).fetchone()[0])
        else:state="locked"
    except Exception:state="locked"
    ordered=sorted(sections.items(),key=lambda item:(-item[1],item[0]))
    return {"state":state,"profiles":len(targets),"with_records":len(top),"records":records,"held":held,"sections":[{"id":name,"label":_label(name),"count":count} for name,count in ordered[:limit]],"more_sections":max(0,len(ordered)-limit),"top":top[:6]}
OSINT_EMPTY={"state":"ok","profiles":0,"with_records":0,"records":0,"held":0,"sections":[],"more_sections":0,"top":[]}
SEVERITIES=("critical","high","medium","low","info")
def _board():
    from Cores.Services import report_board as _report_board
    board=_report_board.board()
    cards=board.get("cards") or []
    open_cards=[card for card in cards if card.get("column")!="fixed" and not card.get("accepted")]
    severity={name:0 for name in SEVERITIES}
    for card in open_cards:
        if card.get("severity") in severity:severity[card["severity"]]+=1
    recent=[{"id":card["id"],"title":card.get("title") or "","severity":card.get("severity") or "info","column":card.get("column") or "","report_id":card.get("report_id"),"report_title":card.get("report_title") or ""} for card in open_cards[:8]]
    return {"total":int(board.get("total") or 0),"open":len(open_cards),"reports":len(board.get("reports") or []),"columns":[{"id":column["id"],"label":column["label"],"count":int((board.get("counts") or {}).get(column["id"],0))} for column in board.get("columns") or []],"severity":severity,"recent":recent}
def findings_board():return _cached("board",30,_board)
BOARD_EMPTY={"total":0,"open":0,"reports":0,"columns":[],"severity":{name:0 for name in SEVERITIES},"recent":[]}
EVIDENCE_KINDS={"command":"Command","recording":"Recording","text":"Text","image":"Image"}
def recent_evidence(limit=8,now=None):
    dash=_dash()
    since=datetime.fromtimestamp(_now(now)-7*86400,timezone.utc).isoformat()
    with dash._connect() as con:
        cur=con.cursor()
        if not common_db.table_cols(cur,"ReportEvidence"):return dict(EVIDENCE_EMPTY)
        kinds={str(kind or ""):int(count) for kind,count in cur.execute("SELECT kind,COUNT(*) FROM ReportEvidence GROUP BY kind").fetchall()}
        week=int(cur.execute("SELECT COUNT(*) FROM ReportEvidence WHERE created_at>=?",(since,)).fetchone()[0])
        rows=cur.execute("SELECT id,uid,kind,title,source,created_at FROM ReportEvidence ORDER BY created_at DESC,id DESC LIMIT ?",(int(limit),)).fetchall()
    targets=dash._read_targets()
    secrets=_secret_keys.secret_values(targets)
    items=[]
    for evidence_id,uid,kind,title,source,created in rows:
        stamp=dash._parse_iso_ts(created)
        shown=_secret_keys.hide_values((title or "").strip(),targets,secrets).splitlines()
        items.append({"id":int(evidence_id),"uid":uid or "","kind":kind or "","kind_label":EVIDENCE_KINDS.get(kind,"Evidence"),"title":(shown[0] if shown else "")[:160] or "Untitled evidence","source":str(source or "")[:40],"relative":dash._relative_time(stamp) if stamp else ""})
    return {"total":sum(kinds.values()),"week":week,"kinds":[{"id":name,"label":EVIDENCE_KINDS.get(name,_label(name)),"count":kinds[name]} for name in sorted(kinds,key=lambda name:-kinds[name])],"items":items}
EVIDENCE_EMPTY={"total":0,"week":0,"kinds":[],"items":[]}
def team_chat(limit=6):
    module=sys.modules.get("Cores.Services.teamchat.service")
    if module is None:return dict(TEAMCHAT_EMPTY)
    summary=module.default().summary()
    enabled=bool(summary.get("enabled"))
    ready=True
    try:ready=bool(sys.modules["Cores.Services.teamchat.store"].encryption_ready())
    except Exception:ready=True
    dash=_dash()
    rooms=[]
    for room in summary.get("rooms") or []:
        stamp=dash._parse_iso_ts(room.get("last_activity"))
        rooms.append({"name":str(room.get("name") or "Room"),"kind":str(room.get("kind") or ""),"members":int(room.get("members") or 0),"unread":int(room.get("unread") or 0),"relative":dash._relative_time(stamp) if stamp else "","ts":stamp or 0})
    rooms.sort(key=lambda room:(-room["unread"],-room["ts"],room["name"].lower()))
    for room in rooms:room.pop("ts",None)
    return {"state":"off" if not enabled else ("ok" if ready else "locked"),"enabled":enabled,"listening":bool(summary.get("listening")),"paired_devices":int(summary.get("paired_devices") or 0),"unread":sum(room["unread"] for room in rooms),"room_count":len(rooms),"rooms":rooms[:limit]}
TEAMCHAT_EMPTY={"state":"off","enabled":False,"listening":False,"paired_devices":0,"unread":0,"room_count":0,"rooms":[]}
def _cve_row(item):
    return {"id":str(item.get("id") or ""),"title":str(item.get("title") or "")[:200],"severity":str(item.get("severity") or "").lower(),"score":item.get("score"),"kev":bool(item.get("kev")),"published":str(item.get("published") or "")[:10],"watch":[str(term)[:60] for term in (item.get("watch") or [])][:4],"is_read":bool(item.get("is_read"))}
def cve_watch(limit=5):
    from Cores.Services import cve_service as _cve
    try:
        kev=_cve.feed({"kev_only":True,"unread_only":True,"limit":limit})
        watch=_cve.feed({"watch_only":True,"limit":limit})
        watchlist=_cve.get_settings().get("watchlist") or []
    except _cve.CveError as error:
        if getattr(error,"code","")=="locked":return dict(CVE_EMPTY,state="locked")
        raise
    stamp=_dash()._parse_iso_ts(kev.get("last_refresh"))
    return {"state":"ok","unread":int(kev.get("unread") or 0),"kev_new":int(kev.get("total") or 0),"watch_hits":int(watch.get("total") or 0),"watchlist":len(watchlist),"kev":[_cve_row(item) for item in kev.get("items") or []],"watch":[_cve_row(item) for item in watch.get("items") or []],"refreshed":_dash()._relative_time(stamp) if stamp else ""}
CVE_EMPTY={"state":"ok","unread":0,"kev_new":0,"watch_hits":0,"watchlist":0,"kev":[],"watch":[],"refreshed":""}
INBOX_GROUP="Inbox"
def capture_inbox(limit=6,now=None):
    dash=_dash()
    stored=dash._read_settings().get("quick_capture")
    stored=stored if isinstance(stored,dict) else {}
    since=datetime.fromtimestamp(_now(now)-7*86400,timezone.utc).isoformat()
    with dash._connect() as con:
        cur=con.cursor()
        count=int(cur.execute("SELECT COUNT(*) FROM Notes WHERE group_name=? AND "+dash._ACTIVE,(INBOX_GROUP,)).fetchone()[0])
        rows=cur.execute("SELECT id,note_name,updated_at,LENGTH(COALESCE(content,'')) FROM Notes WHERE group_name=? AND "+dash._ACTIVE+" ORDER BY updated_at DESC,id DESC LIMIT ?",(INBOX_GROUP,int(limit))).fetchall()
        images=int(cur.execute("SELECT COUNT(*) FROM ReportEvidence WHERE kind='image' AND created_at>=?",(since,)).fetchone()[0]) if common_db.table_cols(cur,"ReportEvidence") else 0
    notes=[]
    for note_id,name,updated,size in rows:
        stamp=dash._parse_iso_ts(updated)
        notes.append({"id":int(note_id),"name":(name or "").strip() or "Inbox","relative":dash._relative_time(stamp) if stamp else "","size":int(size or 0),"fresh":bool(stamp and _now(now)-stamp<86400)})
    return {"enabled":stored.get("enabled") is True,"hotkey":str(stored.get("hotkey") or "")[:40],"note_count":count,"images_week":images,"fresh":sum(1 for note in notes if note["fresh"]),"notes":notes}
INBOX_EMPTY={"enabled":False,"hotkey":"","note_count":0,"images_week":0,"fresh":0,"notes":[]}
def project_time(days=7,now=None):
    from Cores.Services.projects import time_store as _time
    dash=_dash()
    stamp=_now(now)
    today=dash._local_day(stamp)
    workspace=target_profiles.active_profile_id()
    since=datetime.fromtimestamp(stamp-(days+1)*86400,timezone.utc).isoformat()
    with _time._store.connection() as con:
        rows=con.execute("SELECT t.project_id,p.name,p.color,t.started_at,t.ended_at,t.seconds FROM ProjectTime t JOIN Projects p ON p.id=t.project_id WHERE p.workspace_id=? AND (t.started_at>=? OR t.ended_at='') ORDER BY t.started_at",(workspace,since)).fetchall()
    series=[0]*days;projects={};running=None
    for project_id,name,color,started,ended,seconds in rows:
        begin=dash._parse_iso_ts(started)
        if begin is None:continue
        live=not ended
        length=max(0,int(stamp-begin)) if live else max(0,int(seconds or 0))
        if live:running={"project_id":int(project_id),"project_name":(name or "").strip() or "Untitled project","color":color or "blue","seconds":length,"started_at":started}
        cursor=begin;finish=begin+length
        while cursor<finish:
            day=dash._local_day(cursor)
            midnight=datetime.combine(day+timedelta(days=1),datetime.min.time()).timestamp()
            piece=min(finish,midnight)-cursor
            offset=(today-day).days
            if 0<=offset<days:
                series[days-1-offset]+=int(piece)
                own=projects.setdefault(int(project_id),{"id":int(project_id),"name":(name or "").strip() or "Untitled project","color":color or "blue","seconds":0})
                own["seconds"]+=int(piece)
            cursor+=max(1,piece)
    labels=[(today-timedelta(days=days-1-index)).strftime("%a") for index in range(days)]
    top=sorted(projects.values(),key=lambda item:(-item["seconds"],item["name"].lower()))
    return {"running":running,"today_seconds":series[-1],"week_seconds":sum(series),"days":[{"label":labels[index],"seconds":series[index]} for index in range(days)],"projects":top[:5]}
TIME_EMPTY={"running":None,"today_seconds":0,"week_seconds":0,"days":[],"projects":[]}
PIVOT_TYPES={"socks5":"SOCKS5","socks4":"SOCKS4","http":"HTTP proxy","proxychains":"proxychains"}
def pivot_status(limit=8):
    from Cores.Services import pivot_profiles as _pivot
    stored=_pivot.statuses()
    if not stored:return dict(PIVOT_EMPTY)
    workspace=target_profiles.active_profile_id()
    with _dash()._connect() as con:
        names={str(uid):(int(project_id),(name or "").strip() or "Untitled project",color or "blue") for project_id,uid,name,color in con.execute("SELECT id,uid,name,color FROM Projects WHERE workspace_id=? AND (archived_at IS NULL OR archived_at='')",(workspace,)).fetchall()}
    items=[]
    for uid,profile in stored.items():
        if uid not in names:continue
        project_id,name,color=names[uid]
        items.append({"project_id":project_id,"project_name":name,"color":color,"type":profile.get("type") or "","type_label":PIVOT_TYPES.get(profile.get("type"),str(profile.get("type") or "Proxy")),"endpoint":str(profile.get("endpoint") or ""),"uses":[str(use) for use in profile.get("uses") or []],"active":bool(profile.get("active"))})
    items.sort(key=lambda item:(not item["active"],item["project_name"].lower()))
    return {"total":len(items),"active":sum(1 for item in items if item["active"]),"items":items[:limit]}
PIVOT_EMPTY={"total":0,"active":0,"items":[]}
LOOT_KINDS=(("password","Passwords"),("hash","Hashes"),("token","Tokens"),("key","Keys"),("username","Usernames"),("other","Other"))
def loot_counts(now=None):
    dash=_dash()
    workspace=target_profiles.active_profile_id()
    since=datetime.fromtimestamp(_now(now)-7*86400,timezone.utc).isoformat()
    with dash._connect() as con:
        cur=con.cursor()
        if not common_db.table_cols(cur,"TargetLoot"):return dict(LOOT_EMPTY)
        kinds={str(kind or "other"):(int(count),int(verified or 0)) for kind,count,verified in cur.execute("SELECT kind,COUNT(*),SUM(verified) FROM TargetLoot WHERE profile_id=? GROUP BY kind",(workspace,)).fetchall()}
        week=int(cur.execute("SELECT COUNT(*) FROM TargetLoot WHERE profile_id=? AND created_at>=?",(workspace,since)).fetchone()[0])
        per_target=cur.execute("SELECT target_id,COUNT(*) FROM TargetLoot WHERE profile_id=? GROUP BY target_id ORDER BY COUNT(*) DESC LIMIT 6",(workspace,)).fetchall()
    names={str(target.get("id") or ""):str(target.get("name") or "") for target in dash._read_targets()}
    known={name for name,_label_text in LOOT_KINDS}
    other=sum(count for name,(count,_verified) in kinds.items() if name not in known)
    rows=[]
    for name,label in LOOT_KINDS:
        count=kinds.get(name,(0,0))[0]+(other if name=="other" and "other" not in kinds else 0)
        rows.append({"id":name,"label":label,"count":count})
    return {"total":sum(count for count,_verified in kinds.values()),"verified":sum(verified for _count,verified in kinds.values()),"week":week,"kinds":rows,"targets":[{"id":str(target_id or ""),"name":names.get(str(target_id or ""),"") or ("No profile" if not target_id else "Removed profile"),"count":int(count)} for target_id,count in per_target]}
LOOT_EMPTY={"total":0,"verified":0,"week":0,"kinds":[{"id":name,"label":label,"count":0} for name,label in LOOT_KINDS],"targets":[]}
READERS={
    "schedules":(schedules,SCHEDULES_EMPTY),
    "expiry_alerts":(expiry_alerts,EXPIRY_EMPTY),
    "osint_summary":(osint_summary,OSINT_EMPTY),
    "findings_board":(findings_board,BOARD_EMPTY),
    "recent_evidence":(recent_evidence,EVIDENCE_EMPTY),
    "team_chat":(team_chat,TEAMCHAT_EMPTY),
    "cve_watch":(cve_watch,CVE_EMPTY),
    "capture_inbox":(capture_inbox,INBOX_EMPTY),
    "project_time":(project_time,TIME_EMPTY),
    "pivot_status":(pivot_status,PIVOT_EMPTY),
    "loot_counts":(loot_counts,LOOT_EMPTY),
}
def collect(errors,widgets,safe):
    wanted={str(name) for name in widgets if isinstance(name,str)} if isinstance(widgets,(list,tuple,set)) else set()
    out={}
    for name,(reader,empty) in READERS.items():
        if name not in wanted:continue
        out[name]=safe(errors,name,reader,dict(empty))
    return out
