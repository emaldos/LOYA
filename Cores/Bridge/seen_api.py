from Cores.Services import seen_before as _seen_before
class SeenAPI:
    def for_service(self,target_id,record_ref=""):return _seen_before.for_service(target_id,record_ref)
    def for_target(self,target_id):return _seen_before.for_target(target_id)
    def settings(self):return _seen_before.settings()
    def set_settings(self,patch=None):return _seen_before.set_settings(patch)
