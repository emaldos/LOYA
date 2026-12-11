import os,shutil,sys,threading,time
from datetime import datetime,timezone
from Cores import common_db
STATES=("ok","warn","bad","info")
AREAS=("Encryption","App lock","Backup","Storage","Scheduled runs","OSINT","Recycle Bin","AI access","Team chat","Updates")
CACHE_SECONDS=5
INTEGRITY_CACHE_SECONDS=600
INTEGRITY_MAX_BYTES=32*1024*1024
BACKUP_WARN_DAYS=7
SOON_DAYS=3
DISK_BAD_BYTES=200*1024*1024
DISK_WARN_BYTES=1024*1024*1024
NAMES_SHOWN=3
NAME_MAX=60
DAY=86400
LOOPBACK_PREFIXES=("127.","::1","localhost","::ffff:127.")
FAILED_LOG_STATES=("failed","partial")
LOCKED_DETAIL="LOYA NG is locked. Unlock it to see this check."
_cache_lock=threading.Lock()
_cache={"key":None,"at":0.0,"value":None}
_integrity={"key":None,"at":0.0,"value":None}
def _check(check_id,area,state,title,detail="",label="",target=""):
    return {"id":check_id,"area":area,"state":state if state in STATES else "info","title":title,"detail":detail,"action":{"label":label,"target":target} if label and target else None}
def _plural(count,word):return f"{count} {word}{'' if count==1 else 's'}"
def _size_text(size):
    units=("B","KB","MB","GB","TB")
    value=float(size or 0);index=0
    while value>=1024 and index<len(units)-1:
        value/=1024;index+=1
    return f"{value:.1f} {units[index]}" if index else f"{int(value)} {units[index]}"
def _age_text(seconds):
    seconds=max(0,int(seconds))
    if seconds<3600:return "less than an hour ago"
    if seconds<DAY:return _plural(seconds//3600,"hour")+" ago"
    return _plural(seconds//DAY,"day")+" ago"
def _left_text(seconds):
    seconds=max(0,int(seconds))
    if seconds<3600:return "in less than an hour"
    if seconds<DAY:return "in "+_plural(seconds//3600,"hour")
    return "in "+_plural(seconds//DAY,"day")
def _stamp(text):
    raw=str(text or "").strip()
    if not raw:return None
    try:moment=datetime.fromisoformat(raw.replace("Z","+00:00"))
    except ValueError:return None
    if moment.tzinfo is None:moment=moment.replace(tzinfo=timezone.utc)
    return moment.timestamp()
def _names(rows):
    shown=["'"+" ".join(str(name or "").split())[:NAME_MAX]+"'" for name in rows[:NAMES_SHOWN]]
    more=len(rows)-len(shown)
    return ", ".join(shown)+(f" and {more} more" if more>0 else "")
def _locked():
    try:return bool(common_db.db_locked())
    except Exception:return True
def _database_exists():
    try:return os.path.getsize(common_db.db_path())>0
    except OSError:return False
def _table_exists(con,name):return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None
def encryption_check():
    if common_db.encryption_configured():return [_check("encryption","Encryption","ok","Encryption at rest is on","The database is encrypted on disk and opens only after you unlock LOYA NG.","Open Security","settings:security")]
    return [_check("encryption","Encryption","warn","Encryption at rest is off","The database, with target and OSINT data, is stored unencrypted on this computer. Turn on encryption at rest to protect it.","Open Security","settings:security")]
def lock_checks():
    from Cores.Services import security_service as _security
    settings=_security.get_security_settings()
    lock_on=bool(settings.get("app_lock_enabled")) and bool(_security.pin_is_set(settings))
    minutes=int(settings.get("auto_lock_minutes") or 0)
    out=[_check("app_lock","App lock","ok","App lock is on","LOYA NG asks for the PIN when it starts.","Open Security","settings:security") if lock_on else _check("app_lock","App lock","warn","No PIN is set","Anyone who can open this computer session can open LOYA NG.","Open Security","settings:security")]
    if lock_on and minutes>0:out.append(_check("auto_lock","App lock","ok","Auto-lock is on","LOYA NG locks after "+_plural(minutes,"minute")+" without activity.","Open Security","settings:security"))
    elif lock_on:out.append(_check("auto_lock","App lock","warn","Auto-lock is off","LOYA NG stays unlocked until you lock or close it.","Open Security","settings:security"))
    else:out.append(_check("auto_lock","App lock","info","Auto-lock needs a PIN","Set a PIN first, then choose after how many minutes LOYA NG locks.","Open Security","settings:security"))
    return out
def backup_check(now):
    from Cores.Services import settings_service as _settings
    rows=_settings.Backup().list()
    if not rows:return [_check("backup","Backup","bad","No backup yet","There is no backup of this workspace. A broken disk or a wrong delete cannot be undone.","Open Backup","settings:backup")]
    age=max(0,now-float(rows[0][1]))
    detail="Last backup "+_age_text(age)+", "+_plural(len(rows),"backup")+" kept."
    if age>BACKUP_WARN_DAYS*DAY:return [_check("backup","Backup","warn","The last backup is older than "+_plural(BACKUP_WARN_DAYS,"day"),detail,"Open Backup","settings:backup")]
    return [_check("backup","Backup","ok","Backup is recent",detail,"Open Backup","settings:backup")]
def _database_size():
    path=common_db.db_path()
    total=0
    for suffix in ("","-wal"):
        try:total+=os.path.getsize(path+suffix)
        except OSError:pass
    return total
def storage_checks():
    size=_database_size()
    out=[_check("database_size","Storage","ok","Database size: "+_size_text(size),"The size of the workspace database on disk.")]
    try:free=int(shutil.disk_usage(common_db.data_dir()).free)
    except OSError:return out+[_check("disk_space","Storage","info","Free disk space is unknown","The free space of the data folder could not be read.")]
    need=max(DISK_WARN_BYTES,size*2)
    if free<DISK_BAD_BYTES:out.append(_check("disk_space","Storage","bad","The disk is almost full",_size_text(free)+" free. Saving and backups can fail.","Open Backup","settings:backup"))
    elif free<need:out.append(_check("disk_space","Storage","warn","Free disk space is low",_size_text(free)+" free. A backup needs room for a copy of the database.","Open Backup","settings:backup"))
    else:out.append(_check("disk_space","Storage","ok","Free disk space: "+_size_text(free),"Enough room for the database and its backups."))
    return out
def _quick_check():
    with common_db.connection(common_db.db_path(),timeout=2) as con:
        rows=con.execute("PRAGMA quick_check(1)").fetchall()
    return bool(rows) and str(rows[0][0]).lower()=="ok"
def integrity_check(now):
    if _locked():return [_check("integrity","Storage","info","Integrity check waits for unlock",LOCKED_DETAIL)]
    path=common_db.db_path()
    if not _database_exists():return [_check("integrity","Storage","info","No database yet","The database is created when you save the first item.")]
    found=os.stat(path)
    if found.st_size>INTEGRITY_MAX_BYTES:return [_check("integrity","Storage","info","Integrity check skipped","The database is larger than "+_size_text(INTEGRITY_MAX_BYTES)+", so the quick check does not run here.")]
    key=(os.path.normcase(os.path.abspath(path)),found.st_size,int(found.st_mtime))
    if _integrity["key"]!=key or now-_integrity["at"]>INTEGRITY_CACHE_SECONDS or now<_integrity["at"]:
        _integrity.update(key=key,at=now,value=_quick_check())
    if _integrity["value"]:return [_check("integrity","Storage","ok","Database integrity is fine","The quick check found no damage.")]
    return [_check("integrity","Storage","bad","The database is damaged","The quick check found damage. Restore the last good backup.","Open Backup","settings:backup")]
def _schedule_rows():
    if not _database_exists():return [],{"enabled":False}
    module=sys.modules.get("Cores.Services.run_schedules")
    if module is None:
        with common_db.connection(common_db.db_path(),timeout=2) as con:
            if not _table_exists(con,"RunSchedules"):return [],{"enabled":False}
        from Cores.Services import run_schedules as module
    return module.list_schedules({}),module.get_settings()
def schedule_checks(now):
    if _locked():return [_check("schedules","Scheduled runs","info","Scheduled runs wait for unlock",LOCKED_DETAIL)]
    rows,settings=_schedule_rows()
    switch_on=bool(settings.get("enabled"))
    enabled=[row for row in rows if row.get("enabled")]
    out=[]
    if not rows:out.append(_check("schedules","Scheduled runs","ok","No scheduled runs","Nothing runs on a timer.","Open schedules","schedules"))
    elif enabled and not switch_on:out.append(_check("schedules","Scheduled runs","warn","Scheduled runs are switched off",_plural(len(enabled),"enabled schedule")+" will not run until Scheduled runs is on in Settings.","Open schedules","schedules"))
    else:out.append(_check("schedules","Scheduled runs","ok","Scheduled runs are "+("on" if switch_on else "off"),_plural(len(enabled),"schedule")+" enabled of "+str(len(rows))+".","Open schedules","schedules"))
    expired,expiring=[],[]
    for row in rows:
        approval=row.get("approval") or {}
        code=str((row.get("approval_state") or {}).get("code") or "")
        watched=row.get("enabled") or str(row.get("state") or "") in ("needs_approval","expired")
        if not watched:continue
        expires=_stamp(approval.get("expires_at"))
        if approval.get("expired") or code in ("expired","needs_approval") or expires is None or expires<=now:expired.append(row.get("name"))
        elif expires-now<=SOON_DAYS*DAY:expiring.append((expires,row.get("name")))
    if expired:out.append(_check("schedule_approvals_expired","Scheduled runs","warn",_plural(len(expired),"schedule")+(" needs" if len(expired)==1 else " need")+" a new approval",_names(expired)+": the approval expired or the run changed, so it does not run. Check and approve it again.","Open schedules","schedules"))
    if expiring:
        expiring.sort(key=lambda item:item[0])
        out.append(_check("schedule_approvals_expiring","Scheduled runs","warn",_plural(len(expiring),"approval")+(" expires" if len(expiring)==1 else " expire")+" within "+_plural(SOON_DAYS,"day"),_names([name for _,name in expiring])+": the first one expires "+_left_text(expiring[0][0]-now)+".","Open schedules","schedules"))
    if rows and not expired and not expiring:out.append(_check("schedule_approvals","Scheduled runs","ok","Schedule approvals are valid","No approval expires within "+_plural(SOON_DAYS,"day")+"."))
    failed=[row.get("name") for row in rows if str((row.get("last_log") or {}).get("state") or "") in FAILED_LOG_STATES]
    if failed:out.append(_check("schedule_failures","Scheduled runs","warn",_plural(len(failed),"schedule")+" failed on the last run",_names(failed)+": open the log of the schedule to see why.","Open schedules","schedules"))
    elif rows:out.append(_check("schedule_failures","Scheduled runs","ok","No failed scheduled runs","The last run of every schedule ended without a failure."))
    return out
def _expiring(table,now,where=""):
    if not _database_exists():return 0,[]
    with common_db.connection(common_db.db_path(),timeout=2) as con:
        if not _table_exists(con,table):return 0,[]
        stamps=[_stamp(row[0]) for row in con.execute("SELECT expires_at FROM "+table+where).fetchall()]
    live=[stamp for stamp in stamps if stamp is None or stamp>now]
    return len(live),sorted(stamp for stamp in live if stamp is not None and stamp-now<=SOON_DAYS*DAY)
def osint_check(now):
    if _locked():return [_check("osint_held","OSINT","info","Held OSINT items wait for unlock",LOCKED_DETAIL)]
    total,soon=_expiring("OsintHeld",now)
    if soon:return [_check("osint_held","OSINT","warn",_plural(len(soon),"held OSINT item")+(" expires" if len(soon)==1 else " expire")+" within "+_plural(SOON_DAYS,"day"),"Held items are deleted when they expire, the first one "+_left_text(soon[0]-now)+". Keep or drop them in the OSINT review of the profile.","Open Targets","page:targets")]
    return [_check("osint_held","OSINT","ok","No held OSINT item expires soon",_plural(total,"held item")+" waiting for review.","Open Targets","page:targets")]
def recycle_check(now):
    if _locked():return [_check("recycle_bin","Recycle Bin","info","The Recycle Bin waits for unlock",LOCKED_DETAIL)]
    total,soon=_expiring("RecycleBin",now," WHERE expires_at<>''")
    if soon:return [_check("recycle_bin","Recycle Bin","warn",_plural(len(soon),"Recycle Bin item")+(" is" if len(soon)==1 else " are")+" deleted for good within "+_plural(SOON_DAYS,"day"),"The first one goes "+_left_text(soon[0]-now)+". Restore what you still need.","Open Recycle Bin","settings:recycle")]
    return [_check("recycle_bin","Recycle Bin","ok","Nothing leaves the Recycle Bin soon",_plural(total,"item")+" in the Recycle Bin.","Open Recycle Bin","settings:recycle")]
def _is_loopback(host):
    text=str(host or "").strip().lower().strip("[]")
    return bool(text) and text.startswith(LOOPBACK_PREFIXES)
def mcp_listeners():
    module=sys.modules.get("Cores.Services.mcp_local_service")
    if module is None or not module.is_running():return None
    server=getattr(module,"_server",None)
    hosts=[]
    for listener in getattr(server,"servers",None) or []:
        for sock in getattr(listener,"sockets",None) or []:
            try:hosts.append(str(sock.getsockname()[0]))
            except Exception:pass
    if not hosts:hosts=[str(getattr(getattr(server,"config",None),"host","") or "")]
    return {"hosts":sorted(set(hosts)),"port":module.status().get("port")}
def mcp_check():
    found=mcp_listeners()
    if found is None:return [_check("mcp_server","AI access","ok","The local MCP server is off","No program can reach LOYA NG tools over HTTP.","Open AI settings","settings:ai")]
    outside=[host for host in found["hosts"] if not _is_loopback(host)]
    if outside:return [_check("mcp_server","AI access","bad","The MCP server is reachable from the network","It listens on "+", ".join(outside)+" port "+str(found["port"])+". Other computers can reach it. Stop it and start it again on this computer only.","Open AI settings","settings:ai")]
    return [_check("mcp_server","AI access","ok","The MCP server listens on this computer only","Port "+str(found["port"])+" on 127.0.0.1, with a token.","Open AI settings","settings:ai")]
def teamchat_check():
    if "Cores.Services.teamchat.service" not in sys.modules:return [_check("teamchat","Team chat","ok","Team chat is off","LOYA NG does not listen for other devices.","Open Team chat","settings:teamchat")]
    summary=sys.modules["Cores.Services.teamchat.service"].default().summary()
    if summary.get("listening"):return [_check("teamchat","Team chat","info","Team chat is listening","Paired devices on your network can connect: "+_plural(int(summary.get("paired_devices") or 0),"paired device")+".","Open Team chat","settings:teamchat")]
    return [_check("teamchat","Team chat","ok","Team chat is "+("on, not listening" if summary.get("enabled") else "off"),"LOYA NG does not listen for other devices now.","Open Team chat","settings:teamchat")]
def update_check():
    from Cores.Update import update_service as _update,update_helpers as _helpers
    state=_update.get_update_state()
    current=str(state.get("current_version") or "");latest=str(state.get("last_available_version") or "")
    newer=False
    try:newer=bool(latest and current and _helpers.compare_semver(latest,current)>0)
    except Exception:newer=False
    if newer:return [_check("update","Updates","info","Update available: "+latest,"You run "+current+". This is the result of the last update check, nothing was contacted now.","Open Update","settings:update")]
    return [_check("update","Updates","ok","No newer version is known","You run "+(current or "an unknown version")+". This is the result of the last update check.","Open Update","settings:update")]
CHECKS=(("encryption","Encryption",lambda now:encryption_check()),("app_lock","App lock",lambda now:lock_checks()),("backup","Backup",backup_check),("storage","Storage",lambda now:storage_checks()),("integrity","Storage",integrity_check),("schedules","Scheduled runs",schedule_checks),("osint_held","OSINT",osint_check),("recycle_bin","Recycle Bin",recycle_check),("mcp_server","AI access",lambda now:mcp_check()),("teamchat","Team chat",lambda now:teamchat_check()),("update","Updates",lambda now:update_check()))
def compute(now=None):
    now=time.time() if now is None else float(now)
    out=[]
    for check_id,area,run in CHECKS:
        try:out.extend(run(now))
        except Exception:out.append(_check(check_id,area,"info","This check could not run","LOYA NG could not read what this check needs. Nothing was changed."))
    return out
def clear_cache():
    with _cache_lock:
        _cache.update(key=None,at=0.0,value=None)
        _integrity.update(key=None,at=0.0,value=None)
def checks(fresh=False,now=None):
    key=os.path.normcase(os.path.abspath(common_db.data_dir()))
    moment=time.time()
    with _cache_lock:
        if not fresh and now is None and _cache["key"]==key and _cache["value"] is not None and 0<=moment-_cache["at"]<CACHE_SECONDS:return [dict(item) for item in _cache["value"]]
        if fresh is True:_integrity.update(key=None,at=0.0,value=None)
        value=compute(now)
        if now is None:_cache.update(key=key,at=moment,value=value)
        return [dict(item) for item in value]
def overall_of(found):
    states={item["state"] for item in found}
    return "bad" if "bad" in states else "warn" if "warn" in states else "ok"
def summary(fresh=False,now=None):
    found=checks(fresh,now)
    counts={state:sum(1 for item in found if item["state"]==state) for state in STATES}
    return {"overall":overall_of(found),"counts":counts,"total":len(found),"checks":found}
