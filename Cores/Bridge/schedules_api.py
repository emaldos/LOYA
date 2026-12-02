from Cores.Services import run_scheduler as _scheduler
from Cores.Services import run_schedules as _schedules
def _dict(value):return value if isinstance(value,dict) else {}
def _with_activity(rows):
    active=set(_scheduler.active_ids())
    waiting=set(_scheduler.waiting_ids())
    for row in rows:
        row["running"]=row["id"] in active
        row["waiting"]=row["id"] in waiting
    return rows
class SchedulesAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def list(self,filters=None):return _with_activity(_schedules.list_schedules(_dict(filters)))
    def get(self,schedule_id):return _with_activity([_schedules.get(schedule_id)])[0]
    def plan(self,payload):return _schedules.plan(_dict(payload))
    def save(self,payload,approval=None):return _schedules.save(_dict(payload),_dict(approval))
    def enable(self,schedule_id,on=True):return _schedules.enable(schedule_id,bool(on))
    def delete(self,schedule_id):return _schedules.delete(schedule_id)
    def run_now(self,schedule_id):return _scheduler.run_now(schedule_id)
    def log(self,schedule_id,limit=50):return _schedules.log(schedule_id,limit)
    def pause_project(self,project_uid):return _schedules.pause_project(project_uid)
    def settings(self):return dict(_schedules.get_settings(),status=_scheduler.status())
    def set_settings(self,patch):return _schedules.update_settings(_dict(patch))
    def choices(self,workspace_id=""):return _schedules.choices(workspace_id)
    def notices(self,focused=True):return _scheduler.notices(focused is not False)
