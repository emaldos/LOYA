import os
from datetime import datetime,timezone
from Cores import common_db
from Cores import os_toast as _os_toast
from Cores import settings_lock as _settings_file
from Cores.settings_lock import SETTINGS_LOCK as _settings_lock
SETTINGS_KEY="terminal_done_notify"
THRESHOLD_DEFAULT=30
THRESHOLD_MIN=5
THRESHOLD_MAX=86400
FINISHED_STATES={"done":"finished","failed":"failed"}
CHANNELS=("app","os")
def _settings_path():return os.path.join(common_db.data_dir(),"settings.json")
def _threshold(value):
    if isinstance(value,bool):raise ValueError("The threshold must be a number of seconds.")
    try:seconds=int(value)
    except (TypeError,ValueError):raise ValueError("The threshold must be a number of seconds.") from None
    if seconds<THRESHOLD_MIN or seconds>THRESHOLD_MAX:raise ValueError(f"The threshold must be between {THRESHOLD_MIN} seconds and {THRESHOLD_MAX//3600} hours.")
    return seconds
def _alerts():
    from Cores.Services import alerts_service
    return alerts_service
def get_settings():
    data=_settings_file.read_settings(_settings_path())
    stored=data.get(SETTINGS_KEY) if isinstance(data,dict) and isinstance(data.get(SETTINGS_KEY),dict) else {}
    try:seconds=_threshold(stored.get("threshold_seconds",THRESHOLD_DEFAULT))
    except ValueError:seconds=THRESHOLD_DEFAULT
    return {"enabled":bool(stored.get("enabled",True)),"threshold_seconds":seconds,"threshold_min":THRESHOLD_MIN,"threshold_max":THRESHOLD_MAX,"os_enabled":_alerts()._os_enabled()}
def update_settings(patch):
    if not isinstance(patch,dict):raise ValueError("The done notification settings are not valid.")
    with _settings_lock:
        data=_settings_file.load_settings(_settings_path())
        current=data.get(SETTINGS_KEY) if isinstance(data.get(SETTINGS_KEY),dict) else {}
        clean={"enabled":bool(current.get("enabled",True)),"threshold_seconds":current.get("threshold_seconds",THRESHOLD_DEFAULT)}
        if "enabled" in patch:clean["enabled"]=bool(patch["enabled"])
        if "threshold_seconds" in patch:clean["threshold_seconds"]=_threshold(patch["threshold_seconds"])
        data[SETTINGS_KEY]=clean
        _settings_file.save_settings(_settings_path(),data)
    return get_settings()
def _mark(job_key):
    alerts=_alerts()
    try:
        if common_db.db_locked():return False
        stamp=datetime.now(timezone.utc).isoformat()
        with alerts._connection() as con:
            cur=con.cursor()
            for channel in CHANNELS:alerts._mark(cur,["job:"+job_key],channel,stamp)
        return True
    except Exception:return False
def _silent(reason):return {"notify":False,"reason":reason}
def job_done(job_key,hidden=True,cancelled=False,send=None):
    from Cores.Services import terminal_service as _terminal
    alerts=_alerts()
    key=str(job_key or "").strip()[:80]
    job=_terminal.get_job(key) if key else None
    if not job:return _silent("no_job")
    state=str(job.get("state") or "")
    if cancelled or state=="killed":
        _mark(key)
        return _silent("cancelled")
    if state not in FINISHED_STATES:return _silent("not_finished")
    settings=get_settings()
    if not settings["enabled"]:return _silent("off")
    start=alerts._parse_ts(job.get("started_at"));end=alerts._parse_ts(job.get("ended_at"))
    if not start or not end:return _silent("no_times")
    seconds=(end-start).total_seconds()
    if seconds<settings["threshold_seconds"]:return _silent("short")
    if not hidden:return _silent("visible")
    code=job.get("exit_code")
    message="Job %s%s after %s: %s"%(FINISHED_STATES[state],"" if code is None else " (exit %d)"%int(code),alerts.duration_text(seconds),alerts.safe_label(job.get("label") or job.get("command")))
    _mark(key)
    os_sent=False
    if settings["os_enabled"]:
        try:
            (send or _os_toast.send_async)("LOYA NG",message)
            os_sent=True
        except Exception:os_sent=False
    return {"notify":True,"message":message,"level":"success" if state=="done" else "error","os_sent":os_sent,"job_key":key,"session_id":str(job.get("session_id") or ""),"seconds":int(seconds)}
