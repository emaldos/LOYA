import os,re,threading
from Cores.Services.ai_futures import generation as _generation
from Cores.Services.ai_futures import history as _history
from Cores.Services.ai_futures import incremental as _incremental
from Cores.Services.ai_futures import jobs as _jobs
from Cores.Services.ai_futures import saved_profiles as _saved_profiles
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures import service as _service
PICKED_LIMIT=32
DIGEST_PATTERN=re.compile(r"^[0-9a-f]{64}$")
class AiFuturesAPI:
    def __init__(self):
        self._window=None
        self._picked_folders=[]
        self._picked_packages=[]
        self._sweeper=threading.Thread(target=_jobs.MANAGER.sweep,daemon=True,name="loya-ai-futures-sweep")
        self._sweeper.start()
    def bind(self,window):self._window=window
    def _remember(self,store,path):
        real=os.path.realpath(str(path))
        if real in store:store.remove(real)
        store.append(real)
        del store[:-PICKED_LIMIT]
        return real
    def _picked(self,store,path,message):
        real=os.path.realpath(str(path or ""))
        if not path or real not in store:raise ValueError(message)
        return real
    def catalog(self):return _service.catalog()|{"excluded":[{"key":source.key,"reason":source.reason} for source in _registry.sources(_registry.EXCLUDED) if source.registered]}
    def validate(self,config):return _service.validate_config(config)
    def preview(self,config,sample_size=None):return _service.preview(config,sample_size)
    def review_queue(self,config,limit=50,offset=0,status="pending"):return _service.review_queue(config,limit,offset,status)
    def decide(self,config,record_ids,decision):return _service.decide(config,record_ids,decision)
    def approve_source(self,config,source_key):return _service.approve_source(config,source_key)
    def review_counts(self,dataset_key="adhoc"):return _service.review_counts(dataset_key)
    def forget_reviews(self,dataset_key):return _service.forget_reviews(dataset_key)
    def pick_output_folder(self):
        from Cores.Bridge import api as _api
        folder=_api._folder_dialog(self._window)
        if not folder:return None
        real=self._remember(self._picked_folders,folder)
        return {"path":real,"name":os.path.basename(real) or real}
    def start(self,config,pin=None,password=None):
        config=dict(config) if isinstance(config,dict) else {}
        output=dict(config.get("output")) if isinstance(config.get("output"),dict) else {}
        output["folder"]=self._picked(self._picked_folders,output.get("folder"),"Choose the output folder for the dataset package again.")
        config["output"]=output
        return _incremental.start(config,pin=str(pin or "") or None,password=str(password or "") or None)
    def _overrides(self,overrides):
        overrides=dict(overrides) if isinstance(overrides,dict) else {}
        if isinstance(overrides.get("output"),dict):
            output=dict(overrides["output"])
            if output.get("folder"):output["folder"]=self._picked(self._picked_folders,output.get("folder"),"Choose the output folder for the dataset package again.")
            overrides["output"]=output
        return overrides
    def profiles_list(self):return {"profiles":_saved_profiles.list_profiles()}
    def profile_get(self,profile_id):return _saved_profiles.get_profile(profile_id)
    def profile_save(self,profile):
        profile=dict(profile) if isinstance(profile,dict) else {}
        profile_id=profile.get("id") or None
        config=dict(profile.get("settings")) if isinstance(profile.get("settings"),dict) else {}
        output=dict(config.get("output")) if isinstance(config.get("output"),dict) else {}
        if output.get("folder"):
            stored=_saved_profiles.profile_folder(profile_id) if profile_id else ""
            if not stored or os.path.realpath(str(output["folder"]))!=os.path.realpath(stored):output["folder"]=self._picked(self._picked_folders,output.get("folder"),"Choose the output folder for this export profile again.")
            config["output"]=output
        return _saved_profiles.save_profile(profile.get("name"),config,profile_id)
    def profile_delete(self,profile_id,forget_data=False):return _saved_profiles.delete_profile(profile_id,forget_data is True)
    def start_from_profile(self,profile_id,overrides=None,pin=None,password=None):return _incremental.start_from_profile(profile_id,self._overrides(overrides),pin=str(pin or "") or None,password=str(password or "") or None)
    def history_list(self,filters=None):
        filters=filters if isinstance(filters,dict) else {}
        return _history.list_history(filters.get("dataset_key"),filters.get("profile_id"),filters.get("state"),filters.get("limit",50),filters.get("offset",0))
    def history_get(self,export_id):return _history.history_entry(export_id)
    def history_forget(self,export_id=None,dataset_key=None):
        if export_id:return {"forgotten":_history.forget(export_id),"split_assignments":0}
        if dataset_key:return _history.forget_dataset(dataset_key)
        raise ValueError("Choose the export or the dataset to forget.")
    def history_repeat(self,export_id,overrides=None,pin=None,password=None):return _incremental.repeat(export_id,self._overrides(overrides),pin=str(pin or "") or None,password=str(password or "") or None)
    def drafting_status(self):return _generation.status()
    def drafting_preview(self,config,record_ids,kind="sft",per_record=None):return _generation.preview(config,record_ids,kind,per_record)
    def drafting_run(self,config,record_ids,kind,per_record,digest,consent=False):
        digest=str(digest or "").strip().lower()
        if not DIGEST_PATTERN.match(digest):raise ValueError("Review what will be sent first (Show what will be sent).")
        return _generation.run(config,record_ids,kind,per_record,digest,consent is True)
    def drafting_list(self,config):return _generation.list_drafts(config)
    def drafting_discard(self,dataset_key,draft_ids=None):return _generation.discard(dataset_key,draft_ids)
    def poll(self,job_id=None):return _jobs.poll(job_id)
    def cancel(self,job_id=None):return _jobs.cancel(job_id)
    def pick_package(self,kind="folder"):
        from Cores.Bridge import api as _api
        if kind=="zip":
            paths=_api._open_dialog(self._window,"Dataset ZIP","zip")
            path=paths[0] if paths else None
        else:path=_api._folder_dialog(self._window)
        if not path:return None
        real=self._remember(self._picked_packages,path)
        return {"path":real,"name":os.path.basename(real) or real,"kind":"zip" if kind=="zip" else "folder"}
    def _exported(self):return [os.path.realpath(job.result["path"]) for job in list(_jobs.MANAGER.jobs.values()) if job.result and job.result.get("path") and not job.result.get("encrypted")]+_history.output_paths()
    def validate_package(self,path):return _service.validate_package(self._picked(self._picked_packages+self._exported(),path,"Choose the dataset package to check again."))
