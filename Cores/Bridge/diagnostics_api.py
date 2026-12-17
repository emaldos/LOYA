import time
from Cores import diagnostics as _diagnostics
ROLLBACK_FIELDS=("name","location","size","protect")
class DiagnosticsAPI:
    def __init__(self):
        self._window=None
    def bind(self,window):self._window=window
    def summary(self):return _diagnostics.summary()
    def copy_text(self):return _diagnostics.report_text()
    def open_logs(self):return _diagnostics.open_logs()
    def dismiss_notice(self):return _diagnostics.dismiss_notice()
    def data_check(self):
        from Cores import data_integrity as _integrity
        from Cores.Services import security_service as _security
        report=_integrity.run()
        try:_security.log_audit_event("data_check",_integrity.summary_line(report),report["state"]!="bad")
        except Exception:pass
        return report
    def data_check_last(self):
        from Cores import data_integrity as _integrity
        return _integrity.last()
    def data_check_text(self):
        from Cores import data_integrity as _integrity
        report=_integrity.last() or _integrity.run()
        return _integrity.report_text(report)
    def cleanup_status(self):
        from Cores import data_migration as _migration
        from Cores.Update import backup_restore as _backup
        out=_migration.status()
        out["rollback_copies"]=[dict({key:row[key] for key in ROLLBACK_FIELDS},modified=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(row["modified"]))) for row in _backup.list_rollback_copies()]
        out["rollback_keep"]=_backup.ROLLBACK_KEEP
        return out
    def cleanup_run(self):
        from Cores import data_migration as _migration
        result=_migration.run_pending("settings",force=True)
        if result.get("state")=="failed":raise ValueError("The clean up stopped: "+str(result.get("error") or "unknown error"))
        return result
    def rollback_restore(self,name,password=None):
        from Cores import data_migration as _migration
        ok,message=_migration.restore_rollback(str(name or ""),str(password or "") or None)
        if not ok:raise ValueError(message)
        return message
