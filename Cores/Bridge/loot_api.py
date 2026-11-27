from Cores.Services import loot_service as _loot_svc
class LootAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def kinds(self):return [{"id":kind,"label":_loot_svc.KIND_LABELS[kind]} for kind in _loot_svc.KINDS]
    def list(self,filters=None):
        filters=filters if isinstance(filters,dict) else {}
        return _loot_svc.list_loot(filters.get("profile_id"),filters.get("target_id"),filters.get("kind"),filters.get("query") or "",False,filters.get("verified"))
    def counts(self,profile_id=None):return _loot_svc.counts(profile_id)
    def get(self,loot_id):return _loot_svc.get(loot_id)
    def reveal(self,loot_id):return _loot_svc.reveal(loot_id)
    def add(self,fields):return _loot_svc.add(fields)
    def update(self,loot_id,patch):return _loot_svc.update(loot_id,patch)
    def set_verified(self,loot_id,verified=True):return _loot_svc.set_verified(loot_id,verified)
    def delete(self,loot_id):return _loot_svc.delete(loot_id)
    def identify(self,text,hint=""):return _loot_svc.identify(text,hint)
