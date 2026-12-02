from Cores.Services.sync import service as _service
def _dict(value):return value if isinstance(value,dict) else {}
def _text(value):return str(value if value is not None else "").strip()
class SyncAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def available(self):return _service.available()
    def spaces(self):return _service.spaces()
    def for_project(self,project_id):return _service.space_for_project(project_id)
    def create(self,project_id,folder,passphrase,options=None):return _service.create(project_id,_text(folder),passphrase if isinstance(passphrase,str) else "",_dict(options))
    def join(self,folder,passphrase,options=None):return _service.join(_text(folder),passphrase if isinstance(passphrase,str) else "",_dict(options))
    def status(self,space_id):return _service.status(space_id)
    def sync_now(self,space_id):return _service.sync_now(space_id)
    def conflicts(self,space_id):return _service.conflicts(space_id)
    def resolve(self,conflict_id,choice,merged=None):return _service.resolve(conflict_id,_text(choice),_dict(merged))
    def devices(self,space_id):return _service.devices(space_id)
    def revoke(self,space_id,device_id):return _service.revoke(space_id,_text(device_id))
    def rotate(self,space_id,passphrase):return _service.rotate(space_id,passphrase if isinstance(passphrase,str) else "")
    def leave(self,space_id):return _service.leave(space_id)
    def settings(self,space_id,patch):return _service.update_settings(space_id,_dict(patch))
