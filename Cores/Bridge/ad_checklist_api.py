from Cores.Services import ad_checklist as _ad_checklist
def _text(value):return str(value if value is not None else "").strip()
class AdChecklistAPI:
    def state(self,project_id):return _ad_checklist.state(project_id)
    def sync(self,project_id):return _ad_checklist.sync(project_id)
    def sync_workspace(self,workspace_id=""):return _ad_checklist.sync_workspace(_text(workspace_id))
    def untick(self,project_id,task_key):return _ad_checklist.untick(project_id,_text(task_key))
    def allow_auto(self,project_id,task_key):return _ad_checklist.allow_auto(project_id,_text(task_key))
