import collections,threading
from Cores import common_db as _common_db
from Cores.Services.ai_futures import history as _history
from Cores.Services.ai_futures import jobs as _jobs
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import saved_profiles as _saved_profiles
from Cores.Services.ai_futures import service as _service
from Cores.Services.ai_futures.converters import evaluation as _evaluation
ADDED="added"
CHANGED="changed"
UNCHANGED="unchanged"
DELETED="deleted"
OVERRIDE_KEYS=("dataset_version","base_version","incremental","output")
LOCKED_MESSAGE="LOYA NG is locked. Unlock it to continue."
_lock=threading.RLock()
_local=threading.local()
_trackers={}
_finished={}
def record_type_of(record_id):return str(record_id).split(":",1)[0]
class IncrementalTracker:
    def __init__(self,base_version=None,base_records=None,base_export_id=None,profile_uid="",config=None):
        self.base=dict(base_records) if base_records is not None else None
        self.base_version=base_version if self.base is not None else None
        self.base_export_id=base_export_id if self.base is not None else None
        self.profile_uid=profile_uid or ""
        self.config=config or {}
        self.observed={}
        self.counts=collections.Counter()
        self._deleted=None
    @property
    def is_incremental(self):return self.base is not None
    def observe(self,record):
        content_hash=record.content_hash or _models.content_hash(record)
        first=record.id not in self.observed
        self.observed[record.id]=(content_hash,_evaluation.scenario_key(record))
        self._deleted=None
        if self.base is None:return None
        previous=self.base.get(record.id)
        change=ADDED if previous is None else UNCHANGED if previous==content_hash else CHANGED
        if first:self.counts[change]+=1
        return change
    def deleted_ids(self):
        if self.base is None:return []
        if self._deleted is None:self._deleted=sorted(record_id for record_id in self.base if record_id not in self.observed)
        return self._deleted
    def deletions(self):
        for record_id in self.deleted_ids():yield {"record_id":record_id,"record_type":record_type_of(record_id),"change":DELETED,"base_version":self.base_version,"last_content_hash":self.base[record_id]}
    def summary(self):
        if self.base is None:return None
        return {"base_version":self.base_version,ADDED:self.counts[ADDED],CHANGED:self.counts[CHANGED],UNCHANGED:self.counts[UNCHANGED],DELETED:len(self.deleted_ids())}
    def record_rows(self,split_assignments=None):
        assignments=split_assignments or {}
        for record_id,(content_hash,group_key) in sorted(self.observed.items()):
            split=assignments.get(group_key,"")
            yield record_id,content_hash,split if split in _layout.SPLITS else ""
    def forget(self):
        self.base=None;self.observed={};self._deleted=None;self.counts.clear()
def prepare(config,profile_uid=""):
    if _common_db.is_locked():raise ValueError(LOCKED_MESSAGE)
    _history.flush_unsaved()
    settings=_service.normalize_config(config)
    dataset_key=settings["dataset_key"]
    base_entry=None;base_records=None
    if settings["base_version"]:
        base_entry=_history.done_version(dataset_key,settings["base_version"])
        if base_entry is None:raise ValueError(f"There is no finished export of version {settings['base_version']} for this dataset, so it cannot be the base version.")
        if _history.version_key(settings["dataset_version"])<=_history.version_key(settings["base_version"]):raise ValueError("The new dataset version must be higher than its base version.")
        base_records=_history.base_records(base_entry["export_id"])
    profile_uid=profile_uid or _saved_profiles.profile_for_dataset(dataset_key)
    stored=_history.config_from_settings(settings)
    tracker=IncrementalTracker(settings["base_version"],base_records,base_entry["export_id"] if base_entry else None,profile_uid,stored)
    return stored,tracker,_history.split_assignments(dataset_key)
def _prune():
    known=set(_jobs.MANAGER.jobs)
    for job_id in [job_id for job_id in _trackers if job_id not in known]:_trackers.pop(job_id,None).forget()
    _finished.clear()
def start(config,pin=None,password=None,profile_uid="",wait=False):
    stored,tracker,previous=prepare(config,profile_uid)
    with _lock:
        _prune()
        _local.starting=True
        try:snapshot=_jobs.start(stored,pin=pin,password=password,previous_assignments=previous,incremental=tracker,wait=wait)
        finally:
            _local.starting=False
            pin=None;password=None
        job_id=snapshot.get("job_id")
        finished=_finished.pop(job_id,None)
        if finished is None:_trackers[job_id]=tracker
    if finished is not None:record(tracker,finished)
    return snapshot
def on_job_finished(summary):
    job_id=summary.get("job_id")
    with _lock:
        tracker=_trackers.pop(job_id,None)
        if tracker is None:
            if getattr(_local,"starting",False):_finished[job_id]=summary
            return
    record(tracker,summary)
def entry_from(tracker,summary):
    result=summary.get("result") or {}
    config=tracker.config
    done=summary.get("state")==_jobs.DONE
    changes=(result.get("changes") or tracker.summary()) if done else None
    counts={"records":result.get("counts") or {},"splits":result.get("splits") or {},"files":result.get("files") or 0,"token_estimate":result.get("token_estimates") or 0,"deletions":(changes or {}).get(DELETED,0)} if done else {}
    return {"export_id":summary.get("job_id"),"profile_uid":tracker.profile_uid,"dataset_key":config.get("dataset_key"),"dataset_name":config.get("dataset_name") or "","dataset_version":config.get("dataset_version") or "","base_version":config.get("base_version") if tracker.is_incremental else None,"profiles":list(config.get("profiles") or []),"settings":config,"state":summary.get("state"),"counts":counts,"changes":changes or {},"manifest_sha256":result.get("manifest_sha256") or "","output_name":result.get("name") or "","output_path":result.get("path") or "","output_mode":result.get("mode") or (config.get("output") or {}).get("mode") or "","encrypted":bool(result.get("encrypted")),"message":summary.get("message") or "","started_at":_history.iso_time(summary.get("started_at")),"finished_at":_history.iso_time(summary.get("finished_at"))}
def record(tracker,summary):
    try:
        entry=entry_from(tracker,summary)
        done=entry["state"]==_jobs.DONE
        assignments=summary.get("split_assignments") if done else None
        rows=list(tracker.record_rows(assignments)) if done else []
        try:_history.save_export(entry,rows,assignments)
        except _common_db.DatabaseLocked:_history.keep_unsaved(entry,rows,assignments)
    finally:tracker.forget()
def resolve(config,overrides,dataset_key):
    overrides=overrides if isinstance(overrides,dict) else {}
    unknown=sorted(set(overrides)-set(OVERRIDE_KEYS))
    if unknown:raise ValueError("Unknown export choices: "+", ".join(unknown))
    config=dict(config)
    output=dict(config.get("output") or {})
    chosen=overrides.get("output")
    if isinstance(chosen,dict):
        if chosen.get("mode"):output["mode"]=chosen["mode"]
        if chosen.get("folder"):output["folder"]=chosen["folder"]
    config["output"]=output
    incremental=overrides.get("incremental",True) is not False
    last=_history.latest_done(dataset_key)
    if not incremental:config["base_version"]=None
    elif "base_version" in overrides:config["base_version"]=overrides["base_version"] or None
    else:config["base_version"]=last["dataset_version"] if last else None
    config["dataset_version"]=str(overrides.get("dataset_version") or "").strip() or _history.next_version(dataset_key,config.get("dataset_version"))
    return config
def start_from_profile(profile_uid,overrides=None,pin=None,password=None,wait=False):
    if _common_db.is_locked():raise ValueError(LOCKED_MESSAGE)
    config,uid=_saved_profiles.profile_config(profile_uid)
    return start(resolve(config,overrides,config.get("dataset_key")),pin=pin,password=password,profile_uid=uid,wait=wait)
def repeat(export_id,overrides=None,pin=None,password=None,wait=False):
    if _common_db.is_locked():raise ValueError(LOCKED_MESSAGE)
    entry=_history.get_entry(export_id)
    if entry is None:raise ValueError("That export is not in the history any more.")
    config=dict(entry.get("settings") or {})
    if not config:raise ValueError("This history entry has no settings to repeat.")
    uid=_saved_profiles.profile_for_dataset(config.get("dataset_key"))
    return start(resolve(config,overrides,config.get("dataset_key")),pin=pin,password=password,profile_uid=uid,wait=wait)
_jobs.add_listener(on_job_finished)
