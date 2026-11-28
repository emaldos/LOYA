import os
from Cores.Services.ai_futures import jobs as _jobs
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures import service as _service
PICKED_LIMIT=32
class AiFuturesAPI:
    def __init__(self):
        self._window=None
        self._picked_folders=[]
        self._picked_packages=[]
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
        return _jobs.start(config,pin=str(pin or "") or None,password=str(password or "") or None)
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
    def _exported(self):return [os.path.realpath(job.result["path"]) for job in list(_jobs.MANAGER.jobs.values()) if job.result and job.result.get("path") and not job.result.get("encrypted")]
    def validate_package(self,path):return _service.validate_package(self._picked(self._picked_packages+self._exported(),path,"Choose the dataset package to check again."))
