import collections,secrets,threading,time
from Cores import common_db as _common_db
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import service as _service
from Cores.Services.ai_futures.writers import package as _package
STARTING="starting"
RUNNING="running"
CANCELLING="cancelling"
DONE="done"
CANCELLED="cancelled"
LOCKED="locked"
FAILED="failed"
ACTIVE_STATES=(STARTING,RUNNING,CANCELLING)
FINISHED_STATES=(DONE,CANCELLED,LOCKED,FAILED)
KEEP_FINISHED=5
LOCK_LISTENERS=[]
STAGE_SPANS={"read":(0,55),"classify":(0,55),"sanitize":(0,55),"review":(0,55),"convert":(55,70),"split":(70,75),"quality":(75,82),"write":(82,95),"finalize":(95,100)}
MESSAGES={DONE:"The dataset package is ready.",CANCELLED:"The export was cancelled and its partial files were removed.",LOCKED:"LOYA was locked, so the export stopped and its partial files were removed.",FAILED:"The export failed and its partial files were removed."}
class Job:
    def __init__(self,job_id,settings):
        self.job_id=job_id
        self.settings=settings
        self.state=STARTING
        self.stage=""
        self.done=0
        self.total=None
        self.percent=0
        self.started_at=time.time()
        self.finished_at=None
        self.message="Preparing the export."
        self.result=None
        self.lock_requested=False
        self.cancel_requested=False
        self.cancel_event=threading.Event()
        self.thread=None
        self.run=None
        self.guard=threading.Lock()
    def progress(self,stage,done,total=None):
        with self.guard:
            if self.state==STARTING:self.state=RUNNING
            self.stage=stage;self.done=int(done);self.total=None if total is None else int(total)
            low,high=STAGE_SPANS.get(stage,(0,100))
            share=min(1.0,self.done/self.total) if self.total else 0.0
            self.percent=max(self.percent,int(low+(high-low)*share))
            self.message=""
    def finish(self,state,message=None,result=None):
        with self.guard:
            self.state=state
            self.finished_at=time.time()
            self.message=message or MESSAGES[state]
            self.result=result
            if state==DONE:self.percent=100
            self.run=None
            self.settings=None
    def snapshot(self):
        with self.guard:
            end=self.finished_at or time.time()
            return {"job_id":self.job_id,"state":self.state,"active":self.state in ACTIVE_STATES,"stage":self.stage,"done":self.done,"total":self.total,"percent":self.percent,"started_at":self.started_at,"finished_at":self.finished_at,"elapsed_seconds":round(end-self.started_at,2),"message":self.message,"result":dict(self.result) if self.result else None}
class JobManager:
    def __init__(self):
        self.lock=threading.Lock()
        self.jobs=collections.OrderedDict()
        self.listeners=[]
        self.swept=False
    def active(self):
        for job in reversed(self.jobs.values()):
            if job.state in ACTIVE_STATES:return job
        return None
    def _trim(self):
        finished=[job_id for job_id,job in self.jobs.items() if job.state in FINISHED_STATES]
        for job_id in finished[:max(0,len(finished)-KEEP_FINISHED)]:self.jobs.pop(job_id,None)
    def add_listener(self,callback):
        if callable(callback) and callback not in self.listeners:self.listeners.append(callback)
    def remove_listener(self,callback):
        if callback in self.listeners:self.listeners.remove(callback)
    def sweep(self):
        with self.lock:
            if self.swept or self.active() is not None:return
            self.swept=True
            try:_package.sweep_stale_staging()
            except OSError:pass
    def start(self,config,pin=None,password=None,pseudonym_key=None,previous_assignments=None,wait=False,**keywords):
        if _common_db.is_locked():raise ValueError("LOYA NG is locked. Unlock it to continue.")
        settings=_service.normalize_config(config)
        self.sweep()
        with self.lock:
            if self.active() is not None:raise ValueError("An AI Futures export is already running. Wait for it or cancel it first.")
            job=Job("aif-"+secrets.token_hex(8),settings)
            self.jobs[job.job_id]=job
            self._trim()
        try:
            job.run=_service.prepare_export(settings,job.cancel_event,job.progress,pin=pin,password=password,pseudonym_key=pseudonym_key,previous_assignments=previous_assignments,**keywords)
        except BaseException:
            with self.lock:self.jobs.pop(job.job_id,None)
            raise
        finally:pin=None;password=None
        if wait:self._work(job)
        else:
            job.thread=threading.Thread(target=self._work,args=(job,),name="loya-ai-futures-export",daemon=True)
            job.thread.start()
        return job.snapshot()
    def _work(self,job):
        run=job.run
        try:
            result=run.execute()
            job.finish(DONE,result=result)
        except _contracts.ExportLocked:job.finish(LOCKED)
        except _common_db.DatabaseLocked:job.finish(LOCKED)
        except _contracts.ExportCancelled:job.finish(LOCKED if job.lock_requested else CANCELLED)
        except ValueError as error:job.finish(LOCKED if job.lock_requested or _common_db.is_locked() else FAILED,None if job.lock_requested or _common_db.is_locked() else str(error))
        except Exception as error:job.finish(LOCKED if job.lock_requested or _common_db.is_locked() else FAILED,None if job.lock_requested or _common_db.is_locked() else f"The export failed ({type(error).__name__}). Its partial files were removed.")
        finally:
            run.wipe()
            if job.lock_requested:_service.forget_session_keys()
            self._notify(job,run)
    def _notify(self,job,run):
        summary=job.snapshot()
        summary["split_assignments"]=dict(run.split_assignments) if job.state==DONE else {}
        for callback in list(self.listeners):
            try:callback(summary)
            except Exception:pass
    def _find(self,job_id):
        if job_id in (None,""):
            job=self.active()
            if job is None and self.jobs:job=next(reversed(self.jobs.values()))
            return job
        job=self.jobs.get(str(job_id))
        if job is None:raise ValueError("That export is no longer known.")
        return job
    def poll(self,job_id=None):
        job=self._find(job_id)
        return job.snapshot() if job else {"job_id":None,"state":"idle","active":False,"stage":"","done":0,"total":None,"percent":0,"message":"","result":None}
    def cancel(self,job_id=None):
        job=self._find(job_id)
        if job is None or job.state not in ACTIVE_STATES:return {"cancelled":False,"state":job.state if job else "idle"}
        with job.guard:
            job.cancel_requested=True
            job.state=CANCELLING
            job.message="Cancelling the export."
        job.cancel_event.set()
        return {"cancelled":True,"state":CANCELLING,"job_id":job.job_id}
    def on_app_lock(self):
        stopped=0
        for job in list(self.jobs.values()):
            if job.state not in ACTIVE_STATES:continue
            with job.guard:
                job.lock_requested=True
                job.state=CANCELLING
                job.message="LOYA was locked, so the export is stopping."
            job.cancel_event.set()
            stopped+=1
        _service.forget_session_keys()
        for callback in list(LOCK_LISTENERS):
            try:callback()
            except Exception:pass
        return stopped
    def wait(self,job_id=None,timeout=None):
        job=self._find(job_id)
        if job is not None and job.thread is not None:job.thread.join(timeout)
        return self.poll(job.job_id if job else None)
MANAGER=JobManager()
def start(config,pin=None,password=None,**keywords):return MANAGER.start(config,pin=pin,password=password,**keywords)
def poll(job_id=None):return MANAGER.poll(job_id)
def cancel(job_id=None):return MANAGER.cancel(job_id)
def on_app_lock():return MANAGER.on_app_lock()
def add_listener(callback):MANAGER.add_listener(callback)
def remove_listener(callback):MANAGER.remove_listener(callback)
def wait(job_id=None,timeout=None):return MANAGER.wait(job_id,timeout)
