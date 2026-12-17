import json
import os
import sys
import time
from dataclasses import dataclass,field
from pathlib import Path
from Cores import common_db
from Cores import recycle_bin
from Cores import settings_lock
from . import update_helpers as _update_helpers
from . import update_service as _update_service
DEFAULT_APP_VERSION=_update_helpers.DEFAULT_APP_VERSION
APP_MAIN_FILE="loya_ng.py"
OLD_VERSIONS_INFO="Cores/Update/OldVersions/ is not there yet. It is created when an update or a code snapshot first needs it."
@dataclass
class HealthReport:
    repairs:list[str]=field(default_factory=list)
    warnings:list[str]=field(default_factory=list)
    errors:list[str]=field(default_factory=list)
    info:list[str]=field(default_factory=list)
    db_deferred:bool=False
    @property
    def fatal(self):
        return bool(self.errors)
    def has_notice(self):
        return bool(self.repairs or self.warnings)
    def merge(self,other):
        if not other:
            return self
        self.repairs.extend(other.repairs)
        self.warnings.extend(other.warnings)
        self.errors.extend(other.errors)
        self.info.extend(other.info)
        self.db_deferred=self.db_deferred or bool(other.db_deferred)
        return self
    def notice_text(self):
        lines=[]
        if self.repairs:
            lines.append("Startup repairs completed:")
            lines.extend(f"- {item}" for item in self.repairs)
        if self.warnings:
            if lines:
                lines.append("")
            lines.append("Startup warnings:")
            lines.extend(f"- {item}" for item in self.warnings)
        if self.info:
            if lines:
                lines.append("")
            lines.append("Startup information:")
            lines.extend(f"- {item}" for item in self.info)
        return "\n".join(lines).strip() or "Startup health check completed."
    def fatal_text(self):
        lines=["Startup health check failed."]
        if self.errors:
            lines.append("")
            lines.extend(f"- {item}" for item in self.errors)
        if self.repairs or self.warnings:
            lines.append("")
            lines.append(self.notice_text())
        return "\n".join(lines).strip()
def _root_dir():
    return Path(__file__).resolve().parents[2]
def data_dir():
    return str(_root_dir().joinpath("Data"))
def logs_dir():
    return str(_root_dir().joinpath("Logs"))
def backups_dir():
    return str(_root_dir().joinpath("Backups"))
def update_dir():
    return str(_root_dir().joinpath("Cores","Update"))
def old_versions_dir():
    return os.path.join(update_dir(),"OldVersions")
def db_path():
    return common_db.db_path()
def settings_path():
    return os.path.join(data_dir(),"settings.json")
def target_values_path():
    return os.path.join(data_dir(),"target_values.json")
def targets_path():
    return os.path.join(data_dir(),"Targets.json")
def legacy_targets_path():
    return os.path.join(data_dir(),"Targes.json")
def version_info_path():
    return str(_update_helpers.version_info_path())
def update_state_path():
    return str(_update_helpers.update_state_path())
def _utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def default_settings():
    return {
        "backup":{"auto_enabled":False,"interval_hours":24,"keep":20},
        "chat_output":{"structured_output":False},
        "security":{
            "app_lock_enabled":False,
            "pin_salt":"",
            "pin_hash":"",
            "enc_enabled":False,
            "enc_salt":"",
        },
        "targets":{"allow_dots_colons":False},
        "update":{"auto_enabled":False,"check_interval_hours":24,"repo_url":_update_helpers.OFFICIAL_SOURCE_REPO,"manifest_url":_update_helpers.GITHUB_RELEASES_API_URL,"last_checked":"","last_channel":"stable"},
    }
def default_target_values():
    return {}
def default_targets():
    return []
def default_update_state(current_version=DEFAULT_APP_VERSION):
    return _update_service.default_update_state(current_version)
def _write_json(path,obj):
    tmp=path+".tmp"
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(tmp,"w",encoding="utf-8") as fh:
        json.dump(obj,fh,ensure_ascii=False,indent=2)
    os.replace(tmp,path)
def _quarantine_file(path):
    stamp=time.strftime("%Y%m%d-%H%M%S")
    new_path=f"{path}.broken-{stamp}"
    os.replace(path,new_path)
    return os.path.basename(new_path)
def _ensure_dir(path,label,report):
    if os.path.isdir(path):
        return
    os.makedirs(path,exist_ok=True)
    report.repairs.append(f"Created {label}")
def _load_json_checked(path,label,valid_types,report,repair_on_invalid=False,default_value=None):
    if not os.path.isfile(path):
        _write_json(path,default_value)
        report.repairs.append(f"Created {label}")
        return default_value
    try:
        with open(path,"r",encoding="utf-8") as fh:
            data=json.load(fh)
    except Exception as exc:
        if repair_on_invalid:
            broken_name=_quarantine_file(path)
            _write_json(path,default_value)
            report.repairs.append(f"Rebuilt {label}")
            report.warnings.append(f"{label} was invalid and was replaced. Old copy saved as {broken_name}.")
            return default_value
        report.errors.append(f"{label} is invalid JSON and cannot be repaired safely ({exc}).")
        return None
    if valid_types and not isinstance(data,valid_types):
        if repair_on_invalid:
            broken_name=_quarantine_file(path)
            _write_json(path,default_value)
            report.repairs.append(f"Rebuilt {label}")
            report.warnings.append(f"{label} had the wrong structure and was replaced. Old copy saved as {broken_name}.")
            return default_value
        names=", ".join(t.__name__ for t in valid_types)
        report.errors.append(f"{label} must be {names}.")
        return None
    return data
def _load_settings_checked(report):
    path=settings_path()
    try:data=settings_lock.load_json(path)
    except settings_lock.SettingsUnreadable as error:
        report.errors.append(f"Data/settings.json cannot be used and was left as it is: {error}{_copy_beside(path)}")
        return None
    if data is not None:return data
    _write_json(path,default_settings())
    report.repairs.append("Created Data/settings.json")
    return default_settings()
def _copy_beside(path):
    try:return f" A copy is kept as {settings_lock.keep_copy(path)}."
    except OSError:return ""
def _ensure_version_info(report):
    path=version_info_path()
    legacy_path=str(_update_helpers.legacy_version_info_path())
    if not os.path.isfile(path) and os.path.isfile(legacy_path):
        legacy_ver=_update_helpers.coerce_local_version(_update_helpers.read_text(legacy_path,""),"")
        if legacy_ver:
            _update_service.write_current_version(legacy_ver)
            report.repairs.append("Created Cores/Update/CurrentVersion.info from legacy CurentVersion.info")
            return legacy_ver
    if not os.path.isfile(path):
        ver=_update_service.write_current_version(DEFAULT_APP_VERSION)
        report.repairs.append("Created Cores/Update/CurrentVersion.info")
        return ver
    try:
        text=_update_helpers.read_text(path,"").strip()
    except Exception as exc:
        report.errors.append(f"Cores/Update/CurrentVersion.info could not be read ({exc}).")
        return DEFAULT_APP_VERSION
    ver=_update_helpers.coerce_local_version(text,"")
    if ver:
        if text!=ver:
            _update_service.write_current_version(ver)
            report.repairs.append("Normalized Cores/Update/CurrentVersion.info")
        return ver
    ver=_update_service.write_current_version(DEFAULT_APP_VERSION)
    report.repairs.append("Reset invalid Cores/Update/CurrentVersion.info")
    report.warnings.append("CurrentVersion.info had a non-semantic version and was reset to the default manifest version.")
    return ver
def _split_targets(path):
    try:
        from Cores import doc_store as _docs
        return _docs.is_sharded(path)
    except Exception:return False
def _read_split_targets(path,report):
    from Cores.Services.profiles import shards as _shards
    try:
        with open(path,"r",encoding="utf-8") as fh:manifest=_shards.parse_manifest(fh.read())
    except Exception:manifest=None
    if manifest is not None:return manifest
    report.errors.append("Data/Targets.json is stored one document per profile and its index cannot be read.")
    return None
def _ensure_targets_file(report):
    target_file=targets_path()
    legacy_file=legacy_targets_path()
    if os.path.isfile(target_file):
        if _split_targets(target_file):return _read_split_targets(target_file,report)
        return _load_json_checked(target_file,"Data/Targets.json",(list,),report,False,default_targets())
    if os.path.isfile(legacy_file):
        return _load_json_checked(legacy_file,"Data/Targes.json",(list,),report,False,default_targets())
    _write_json(target_file,default_targets())
    report.repairs.append("Created Data/Targets.json")
    return default_targets()
def _normalize_update_state(data,current_version):
    return _update_service.normalize_update_state(data,current_version)
def _check_update_runtime_state(state_data,report):
    if not isinstance(state_data,dict):
        return
    pending=str(state_data.get("pending_version","") or "").strip()
    current=str(state_data.get("current_version","") or "").strip()
    err=str(state_data.get("last_launch_error","") or state_data.get("last_error","") or "").strip()
    recovery_reason=str(state_data.get("recovery_reason","") or "").strip()
    pending_matches=_update_service.pending_update_matches_current_install(state_data,current)
    if state_data.get("recovery_required"):
        if recovery_reason:
            report.warnings.append(f"Recovery mode is recommended: {recovery_reason}")
        else:
            report.warnings.append("Recovery mode is recommended before normal startup.")
    if state_data.get("update_in_progress"):
        if pending and pending_matches:
            if err:
                report.warnings.append(f"Installed update {pending} is still waiting for launch confirmation: {err}")
        elif pending:
            report.warnings.append(f"Update state shows an unfinished update to {pending}. Review recovery options before continuing.")
        else:
            report.warnings.append("Update state shows an unfinished update. Review recovery options before continuing.")
    elif pending:
        report.warnings.append(f"Pending update state detected for version {pending}.")
    if state_data.get("last_launch_ok") is False:
        if err:
            report.warnings.append(f"Previous launch did not exit cleanly: {err}")
        else:
            report.warnings.append("Previous launch did not exit cleanly.")
def _security_state(settings_data):
    """(enc_enabled, enc_salt, enc_version) from settings.json."""
    if not isinstance(settings_data,dict):
        return False,"",0
    sec=settings_data.get("security",{})
    if not isinstance(sec,dict):
        return False,"",0
    try:ver=int(sec.get("enc_version") or 0)
    except Exception:ver=0
    return bool(sec.get("enc_enabled",False)),str(sec.get("enc_salt","") or "").strip(),ver
def _check_database(report,after_security,settings_data):
    from Cores import db_driver as _drv
    dbp=db_path()
    enc_path=dbp+".enc"
    enc_enabled,enc_salt,enc_version=_security_state(settings_data)
    kind=_drv.file_kind(dbp)
    if os.path.isdir(os.path.join(data_dir(),".migrate")) or os.path.isfile(os.path.join(data_dir(),"storage_migration.json")):
        report.warnings.append("A storage migration was interrupted; it is finished or rolled back at startup.")
    if kind=="encrypted":
        # SQLCipher: opaque until unlocked. Never "repair", rename or recreate an encrypted file this check cannot open.
        if not enc_enabled:
            report.errors.append("The database is encrypted but settings.json has encryption at rest off.")
            return
        if not os.path.isfile(common_db.key_path()):
            report.errors.append("The database is encrypted but its key file (Data/Note_LOYA_V1.key) is missing.")
            return
        if common_db.session_key() is None:
            report.db_deferred=True
            if not after_security:report.warnings.append("Encrypted database detected (locked). It is checked after unlock.")
            return
    else:
        if os.path.isfile(enc_path) and not enc_enabled:
            report.errors.append("Encrypted database file exists but settings.json does not enable encryption.")
            return
        if enc_enabled and enc_version<2 and not enc_salt:
            report.errors.append("Encryption is enabled in settings.json but enc_salt is missing.")
            return
        if common_db.at_rest_locked(dbp):
            report.db_deferred=True
            if not after_security:report.warnings.append("Encrypted database detected. Database migration will run after unlock.")
            return
    created=kind in ("missing","empty")
    try:
        with common_db.connection(dbp,timeout=5) as con:
            common_db.ensure_schema(con)
            if kind=="encrypted":
                bad=con.execute("PRAGMA cipher_integrity_check").fetchall()
                if bad:report.errors.append(f"Encrypted database integrity check failed ({len(bad)} page(s)).")
    except Exception as exc:
        report.errors.append(f"Database validation failed ({exc}).")
        return
    if created:
        report.repairs.append("Initialized Data/Note_LOYA_V1.db")
    try:
        purged=int(recycle_bin.purge_expired(dbp))
    except Exception:
        purged=0
    if purged:
        report.repairs.append(f"Purged {purged} expired Recycle Bin item(s)")
    if _app_process():
        _run_data_migration(report)
def _app_process():
    main=sys.modules.get("__main__")
    return os.path.basename(str(getattr(main,"__file__","") or "")).lower()==APP_MAIN_FILE
def _run_data_migration(report):
    try:
        from Cores import data_migration as _data_migration
        from Cores.Update import backup_restore as _backup_restore
        _backup_restore.prune_rollback_copies()
        result=_data_migration.run_pending("health_check")
    except Exception as exc:
        report.warnings.append(f"The 4.0 data clean up could not run ({exc}). Settings > Backup shows its state.")
        return
    if result.get("state")=="done" and result.get("changed"):
        report.repairs.append(f"Data from older versions was moved to the 4.0 shape (rollback copy {result.get('rollback')}).")
    elif result.get("state")=="failed":
        report.warnings.append(f"The 4.0 data clean up stopped: {result.get('error')}. It tries again at the next start; Settings > Backup has the rollback copy made before it.")
ELEVATED_WARNING="LOYA NG is running with administrator rights (Administrator on Windows, root on Linux). The MCP server, connected AI agents, chains and terminal jobs then run with those rights too. Close LOYA NG and start it again as a normal user."
def running_elevated():
    try:
        if os.name=="nt":
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        effective_user=getattr(os,"geteuid",None)
        return effective_user is not None and effective_user()==0
    except Exception:
        return False
def _read_current_version():
    return _update_service.get_app_version()
def _load_update_state_loose(current_version):
    return _update_service.get_update_state(current_version)
def mark_launch_started():
    current_version=_read_current_version()
    os.makedirs(update_dir(),exist_ok=True)
    state_data=_load_update_state_loose(current_version)
    state_data["current_version"]=current_version
    state_data["last_launch_started_at"]=_utc_now()
    state_data["last_launch_ok"]=False
    state_data["last_launch_error"]=""
    _write_json(update_state_path(),state_data)
def mark_launch_completed(ok=True,error=""):
    current_version=_read_current_version()
    os.makedirs(update_dir(),exist_ok=True)
    state_data=_load_update_state_loose(current_version)
    err=str(error or "").strip()
    state_data["current_version"]=current_version
    state_data["last_launch_completed_at"]=_utc_now()
    state_data["last_launch_ok"]=bool(ok)
    state_data["last_launch_error"]=err
    if ok:
        state_data["last_good_version"]=state_data.get("current_version") or current_version
        state_data["last_error"]=""
        state_data["recovery_required"]=False
        state_data["recovery_reason"]=""
    elif err:
        state_data["last_error"]=err
        state_data["recovery_required"]=True
        state_data["recovery_reason"]=err
    elif not ok:
        state_data["recovery_required"]=True
        state_data["recovery_reason"]="The previous launch did not exit cleanly."
    _write_json(update_state_path(),state_data)
def run_health_check(after_security=False):
    report=HealthReport()
    if not after_security and running_elevated():report.warnings.append(ELEVATED_WARNING)
    _ensure_dir(data_dir(),"Data/",report)
    _ensure_dir(logs_dir(),"Logs/",report)
    _ensure_dir(backups_dir(),"Backups/",report)
    _ensure_dir(update_dir(),"Cores/Update/",report)
    if not os.path.isdir(old_versions_dir()):report.info.append(OLD_VERSIONS_INFO)
    settings_data=_load_settings_checked(report)
    # With encryption at rest on these stores are rows of the encrypted DB (Cores/doc_store.py): never recreate them as files.
    try:
        from Cores import doc_store as _docs
        in_db=_docs.in_database(target_values_path()) or _docs.in_database(targets_path())
    except Exception:in_db=False
    if not in_db:
        _load_json_checked(
            target_values_path(),
            "Data/target_values.json",
            (dict,list),
            report,
            False,
            default_target_values(),
        )
        _ensure_targets_file(report)
    current_version=_ensure_version_info(report)
    state_data=_load_json_checked(
        update_state_path(),
        "Cores/Update/state.json",
        (dict,),
        report,
        True,
        default_update_state(current_version),
    )
    if isinstance(state_data,dict):
        state_data,state_changed=_normalize_update_state(state_data,current_version)
        if state_changed:
            _write_json(update_state_path(),state_data)
            report.repairs.append("Normalized Cores/Update/state.json")
        _check_update_runtime_state(state_data,report)
    if report.fatal:
        return report
    _check_database(report,after_security,settings_data)
    return report
