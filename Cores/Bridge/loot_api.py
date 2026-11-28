import os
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
    def add_detected(self,items,target_id="",command=""):
        from Cores.Services import terminal_service as _terminal_svc
        command=" ".join(_terminal_svc.redact_secrets(str(command or ""))[0].split())
        for item in items if isinstance(items,list) else []:
            secret=str(item.get("secret") or "") if isinstance(item,dict) else ""
            if len(secret)>=4:command=command.replace(secret,"[redacted]")
        return _loot_svc.add_many(items,target_id,("Terminal: "+command if command else "Terminal")[:_loot_svc.SOURCE_MAX])
    def update(self,loot_id,patch):return _loot_svc.update(loot_id,patch)
    def set_verified(self,loot_id,verified=True):return _loot_svc.set_verified(loot_id,verified)
    def delete(self,loot_id):return _loot_svc.delete(loot_id)
    def identify(self,text,hint=""):return _loot_svc.identify(text,hint)
    def add_to_report(self,report_id,ids):return _loot_svc.add_to_report(report_id,ids)
    def export_csv(self,ids,include_secrets=False,pin=None):
        items=_loot_svc.items_by_ids(ids,bool(include_secrets))
        if not items:raise ValueError("No loot to export.")
        if include_secrets:
            from Cores.Services import security_service as _security
            ok,message=_security.plain_export_allowed(pin,"loot CSV export",log_success=False)
            if not ok:raise ValueError(message)
        from Cores.Bridge import api as _api
        path=_api._save_dialog(self._window,"CSV","csv","loot.csv")
        if not path:return None
        from Cores import crypto_store as _crypto_store
        with _crypto_store.atomic_write(path) as handle:handle.write(_loot_svc.csv_text(items,bool(include_secrets)).encode("utf-8-sig"))
        if include_secrets:_security.log_audit_event("loot_export","%d loot entries with secrets to CSV"%len(items))
        return {"path":path,"count":len(items)}
