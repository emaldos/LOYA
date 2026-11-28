from Cores import pg_migration as _move
def _options(options):
    options=options if isinstance(options,dict) else {}
    out={}
    password=options.get("password")
    if isinstance(password,str) and password:out["password"]=password
    try:out["parked_limit"]=max(0,int(options.get("parked_limit") or 0))
    except (TypeError,ValueError):out["parked_limit"]=0
    return out
def _run(action,*arguments):
    try:
        return action(*arguments)
    except _move.MigrationError as error:
        raise ValueError(error.message) from error
class StorageAPI:
    def status(self):return _move.status()
    def requirements(self):return _move.requirements()
    def dry_run(self):return _run(_move.dry_run)
    def allow_driver_install(self):return _run(_move.allow_driver_install)
    def start(self,options=None):return _run(lambda:_move.start(_options(options),background=True))
    def resume(self,options=None):
        cleaned=_options(options)
        if not (isinstance(options,dict) and "parked_limit" in options):cleaned.pop("parked_limit",None)
        return _run(lambda:_move.resume(cleaned,background=True))
    def rollback_preview(self):return _run(_move.rollback_preview)
    def rollback(self):return _run(_move.rollback)
    def confirm(self):return _run(_move.confirm)
    def delete_archive(self):return _run(_move.delete_archive)
