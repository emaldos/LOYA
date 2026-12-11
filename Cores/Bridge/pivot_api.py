from Cores.Services import pivot_profiles as _pivot
def _text(value,limit=200):return ("" if value is None else str(value)).strip()[:limit]
def _payload(value):return value if isinstance(value,dict) else {}
class PivotAPI:
    def describe(self):return _pivot.describe()
    def get(self,project_uid):return _pivot.get(_text(project_uid))
    def statuses(self,project_uids=None):return _pivot.statuses(project_uids if isinstance(project_uids,list) else None)
    def save(self,project_uid,payload):return _pivot.save(_text(project_uid),_payload(payload))
    def remove(self,project_uid):return _pivot.remove(_text(project_uid))
    def test(self,project_uid="",payload=None):return _pivot.test(_text(project_uid),payload if isinstance(payload,dict) else None)
    def session_plan(self,session_id,use="terminal"):return _pivot.session_plan(_text(session_id),_text(use,40))
    def wrap_session_command(self,session_id,command,use="terminal"):return _pivot.wrap_session_command(_text(session_id),"" if command is None else str(command),_text(use,40))
class MiniPivotAPI:
    def session_plan(self,session_id,use="terminal"):return _pivot.session_plan(_text(session_id),_text(use,40))
    def wrap_session_command(self,session_id,command,use="terminal"):return _pivot.wrap_session_command(_text(session_id),"" if command is None else str(command),_text(use,40))
