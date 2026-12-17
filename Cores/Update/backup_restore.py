import json,logging,os,shutil,tempfile,time,zipfile
from logging.handlers import RotatingFileHandler
from pathlib import Path
from . import update_helpers as _helpers
from . import update_service as _service
_DATA_LOGGER=None
_DOWNGRADE_LOGGER=None
_SKIP_DIR_NAMES={"Data","Logs","Backups",".venv_windows",".venv_linux","__pycache__",".git",".pytest_cache",".mypy_cache",".ruff_cache",".idea",".vs",".vscode"}
_SKIP_FILE_NAMES={"Thumbs.db",".DS_Store"}
_SKIP_FILE_SUFFIXES={".pyc",".pyo",".tmp",".temp",".log",".bak",".old",".swp",".swo"}
def _utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def _stamp():
    return time.strftime("%Y-%m-%d_%H-%M-%S",time.gmtime())
def _root_dir(root_dir=None):
    p=Path(root_dir) if root_dir else _helpers.root_dir()
    return p.resolve()
def _data_dir(root_dir=None):
    if not root_dir:
        # This installation: the Data/ the app actually uses (common_db), so a moved/isolated Data/ is the one backed up.
        try:
            from Cores import common_db as _cdb
            return Path(_cdb.data_dir()).resolve()
        except Exception:pass
    return _root_dir(root_dir).joinpath("Data")
def _backups_dir(root_dir=None,out_dir=None):
    if not out_dir and not root_dir:
        # This installation: common_db.backups_dir() (overridable, and never the app's Backups/ for a moved/isolated Data/).
        try:
            from Cores import common_db as _cdb
            out_dir=_cdb.backups_dir()
        except Exception:pass
    p=Path(out_dir) if out_dir else _root_dir(root_dir).joinpath("Backups")
    p.mkdir(parents=True,exist_ok=True)
    return p.resolve()
def old_versions_dir(root_dir=None,out_dir=None,create=False):
    p=Path(out_dir) if out_dir else _root_dir(root_dir).joinpath("Cores","Update","OldVersions")
    if create:p.mkdir(parents=True,exist_ok=True)
    return p.resolve()
def _logs_dir(root_dir=None):
    p=_root_dir(root_dir).joinpath("Logs")
    p.mkdir(parents=True,exist_ok=True)
    return p.resolve()
def _safe_name(text,fallback):
    raw="".join(ch if ch.isalnum() or ch in ("-","_",".") else "_" for ch in str(text or "").strip())
    raw=raw.strip("._")
    return raw or fallback
def _free_path(folder,prefix,extension):
    base=f"{_safe_name(prefix,'Backup')}_{_stamp()}"
    candidate=Path(folder).joinpath(base+extension)
    number=2
    while candidate.exists():
        candidate=Path(folder).joinpath(f"{base}_{number}{extension}");number+=1
    return candidate
def _within_root(path,root):
    try:return os.path.commonpath([str(Path(path).resolve()),str(Path(root).resolve())])==str(Path(root).resolve())
    except Exception:return False
def _skip_dir(name):
    return str(name or "").strip() in _SKIP_DIR_NAMES
def _skip_file(name):
    base=str(name or "").strip()
    if not base:return True
    if base in _SKIP_FILE_NAMES:return True
    if base.endswith("~"):return True
    low=base.lower()
    return any(low.endswith(sfx) for sfx in _SKIP_FILE_SUFFIXES)
def _should_skip_rel(rel_path):
    rel=str(rel_path or "").replace("\\","/").strip("/")
    if not rel:return False
    parts=[p for p in rel.split("/") if p]
    if any(_skip_dir(p) for p in parts):return True
    if parts[:3]==["Cores","Update","OldVersions"]:return True
    return _skip_file(parts[-1])
def _iter_project_files(root_dir=None):
    root=_root_dir(root_dir)
    for base,dirs,files in os.walk(root):
        rel_dir=os.path.relpath(base,root)
        if rel_dir==".":
            rel_dir=""
        dirs[:]=[d for d in dirs if not _should_skip_rel(os.path.join(rel_dir,d))]
        for fn in files:
            rel=os.path.join(rel_dir,fn) if rel_dir else fn
            if _should_skip_rel(rel):continue
            src=root.joinpath(rel)
            if src.is_file():yield src,rel.replace("\\","/")
def _logger(name,path):
    lg=logging.getLogger(name);lg.setLevel(logging.INFO)
    fp=os.path.abspath(str(path))
    for h in list(lg.handlers):
        try:
            if getattr(h,"baseFilename","") and os.path.abspath(h.baseFilename)==fp:return lg
        except Exception:
            pass
    h=RotatingFileHandler(fp,maxBytes=1024*1024,backupCount=5,encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s","%Y-%m-%d %H:%M:%S"))
    lg.addHandler(h);return lg
def _update_log(root_dir=None):
    global _DATA_LOGGER
    if _DATA_LOGGER is None:_DATA_LOGGER=_logger("UpdateService",_logs_dir(root_dir).joinpath("Update_log.log"))
    return _DATA_LOGGER
def _downgrade_log(root_dir=None):
    global _DOWNGRADE_LOGGER
    if _DOWNGRADE_LOGGER is None:_DOWNGRADE_LOGGER=_logger("DowngradeService",_logs_dir(root_dir).joinpath("Downgrade_log.log"))
    return _DOWNGRADE_LOGGER
def _log_update(tag,msg,root_dir=None):
    try:_update_log(root_dir).info(f"{tag} {msg}")
    except Exception:pass
def _log_downgrade(tag,msg,root_dir=None):
    try:_downgrade_log(root_dir).info(f"{tag} {msg}")
    except Exception:pass
_SKIP_BACKUP_DATA_DIR="cve_index"
_SKIP_BACKUP_TOP={"cve_index",".migrate","_backups","_rollback",".data_migration"}
def _is_live(root_dir):
    """True when root_dir is this installation (its Data/ is the one common_db uses)."""
    try:
        from Cores import common_db as _cdb
        return os.path.normcase(os.path.realpath(str(_data_dir(root_dir))))==os.path.normcase(os.path.realpath(_cdb.data_dir()))
    except Exception:return False
def _encrypted_mode(root_dir):
    try:
        from Cores import common_db as _cdb
        return _is_live(root_dir) and _cdb.encryption_configured()
    except Exception:return False
def _create_encrypted_backup(prefix,bdir,data_dir,root_dir,target_dir=None):
    """Encryption at rest on: a .loyabak (Cores/loyabak.py). The zip inside holds a consistent copy of the (still encrypted) DB,
    the encrypted attachments and the key file, and is itself AES-256-GCM under the data key. Needs the app unlocked."""
    from Cores import common_db as _cdb,db_driver as _drv,loyabak as _lb,crypto_store as _cs
    key=_cdb.session_key()
    if key is None:raise _cdb.DatabaseLocked("Unlock LOYA NG to make an encrypted backup.")
    keyfile=_cs.load_keyfile(_cdb.key_path())
    out=_free_path(target_dir or bdir,prefix,_lb.EXT)
    work=tempfile.mkdtemp(prefix=".loya_backup_",dir=str(data_dir))
    try:
        dbp=_cdb.db_path();snap=os.path.join(work,"db.snap")
        if _drv.file_kind(dbp)=="encrypted":_drv.backup_encrypted(dbp,snap,key)
        zp=os.path.join(work,"backup.zip")
        main=os.path.normcase(os.path.realpath(dbp))
        with zipfile.ZipFile(zp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for base,dirs,files in os.walk(data_dir):
                dirs[:]=[d for d in dirs if not _skip_backup_dir(base,d,data_dir,bdir)]
                for fn in files:
                    p=os.path.join(base,fn)
                    if os.path.normcase(os.path.abspath(p)).startswith(main) or fn.endswith(".tmp") or os.path.islink(p):continue
                    z.write(p,arcname="Data/"+os.path.relpath(p,data_dir).replace("\\","/"))
            if os.path.isfile(snap):z.write(snap,arcname="Data/Note_LOYA_V1.db")
        _lb.write(zp,str(out),key,keyfile,{"kind":"data","protect":"pin","label":prefix,"created_at":_utc_now()})
        _lb.verify(str(out),key)
    finally:
        shutil.rmtree(work,ignore_errors=True)
    return out
_DB_NAME="Note_LOYA_V1.db"
_DB_SIDECARS=("-wal","-shm","-journal")
def plain_db_snapshot(dbp,work):
    """A consistent copy of a plain (unencrypted) SQLite DB made with the SQLite backup API, so a backup never catches the
    file halfway through a write (a chain run writes its history and log while it runs). None when it cannot be made
    (an encrypted or missing DB, or the DB is busy past the timeout): the caller then copies the file as before."""
    from Cores import db_driver as _drv
    if _drv.file_kind(str(dbp))!="plain":return None
    snap=os.path.join(str(work),"db.snap")
    try:
        src=_drv.connect(str(dbp),timeout=10)
        try:
            dst=_drv.connect(snap)
            try:src.backup(dst)
            finally:dst.close()
        finally:src.close()
        return snap
    except Exception:
        try:os.remove(snap)
        except OSError:pass
        return None
def _skip_backup_dir(base,name,data_dir,bdir):
    """Top-level Data/ folders a data backup leaves out (public CVE index, migration work, backups kept inside Data/, the
    temporary snapshot folder), plus the backups folder itself wherever it sits under Data/ (no backup inside a backup)."""
    full=os.path.normcase(os.path.abspath(os.path.join(base,name)))
    if bdir is not None and full==os.path.normcase(os.path.abspath(str(bdir))):return True
    # Data/external_agents/connections holds the bearer tokens that let a connected Claude Code / Codex CLI call LOYA NG's
    # tools. They are machine-local secrets: never put them in a backup or an export (reconnect after a restore instead).
    if full==os.path.normcase(os.path.abspath(os.path.join(str(data_dir),"external_agents","connections"))):return True
    if os.path.abspath(base)!=os.path.abspath(str(data_dir)):return False
    return name in _SKIP_BACKUP_TOP or name.startswith(".loya_backup_")
def _collect_data_zip(zp,data_dir,bdir):
    """Write Data/ (minus the skipped folders) into the zip at zp; a plain DB goes in as a consistent snapshot."""
    work=tempfile.mkdtemp(prefix=".loya_backup_",dir=str(data_dir)) if data_dir.is_dir() else None
    try:
        snap=plain_db_snapshot(data_dir.joinpath(_DB_NAME),work) if work else None
        main=os.path.normcase(os.path.abspath(str(data_dir.joinpath(_DB_NAME))))
        with zipfile.ZipFile(zp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            if data_dir.is_dir():
                for base,dirs,files in os.walk(data_dir):
                    # Data/cve_index is public, regenerable CVE data (tens of MB): the app reinstalls it when missing, so backups skip it.
                    dirs[:]=[d for d in dirs if not _skip_backup_dir(base,d,data_dir,bdir)]
                    for fn in files:
                        p=Path(base).joinpath(fn)
                        np=os.path.normcase(os.path.abspath(str(p)))
                        if snap and (np==main or any(np==main+sfx for sfx in _DB_SIDECARS)):continue
                        if fn.endswith(".tmp") or p.is_symlink():continue
                        z.write(str(p),arcname="Data/"+os.path.relpath(p,data_dir).replace("\\","/"))
            if snap:z.write(snap,arcname=f"Data/{_DB_NAME}")
    finally:
        if work:shutil.rmtree(work,ignore_errors=True)
def _create_password_backup(prefix,bdir,data_dir,password,target_dir=None):
    """Encryption at rest off (or locked): a .loyabak whose fresh data key is wrapped under the backup password (Argon2id +
    AES-256-GCM). Nothing readable is written: the zip is built in a private temp folder and encrypted before it reaches bdir."""
    from Cores import loyabak as _lb,crypto_store as _cs
    out=_free_path(target_dir or bdir,prefix,_lb.EXT)
    # The plain zip only ever exists in a private work folder inside Data/ (skipped by the walk), and is removed after encryption.
    tmp=tempfile.mkdtemp(prefix=".loya_backup_",dir=str(data_dir)) if data_dir.is_dir() else tempfile.mkdtemp(prefix="loya_backup_")
    try:
        try:os.chmod(tmp,0o700)
        except OSError:pass
        zp=os.path.join(tmp,"backup.zip")
        _collect_data_zip(zp,data_dir,bdir)
        dek=_cs.DataKey.generate()
        try:
            kf=_cs.wrap_dek(dek,str(password))
            _lb.write(zp,str(out),dek,kf,{"kind":"data","protect":"password","label":prefix,"created_at":_utc_now()})
            _lb.verify(str(out),dek)
        finally:dek.wipe()
    finally:
        shutil.rmtree(tmp,ignore_errors=True)
    return out
def create_data_backup(progress=None,prefix="Backup",root_dir=None,out_dir=None,password=None):
    """Every data backup is an encrypted .loyabak, never a plaintext zip. Encryption at rest on and unlocked: the password-wrapped
    data key protects it (as before). Otherwise the backup password (given, or remembered in the OS keyring) does; without one
    this raises backup_password.PasswordRequired and writes nothing."""
    from Cores import backup_password as _bp
    from Cores import common_db as _cdb
    bdir=_backups_dir(root_dir,out_dir)
    data_dir=_data_dir(root_dir)
    if progress:
        try:progress.setValue(10);progress._label.setText("Collecting Data/ ...")
        except Exception:pass
    if _encrypted_mode(root_dir) and _cdb.session_key() is not None and not password:
        out=_create_encrypted_backup(prefix,bdir,data_dir,root_dir)
        _log_update("[+]",f"Encrypted data backup created: {out}",root_dir)
    else:
        pw=password or _bp.get()
        if not pw:
            raise _bp.PasswordRequired("Unlock LOYA NG or set a backup password first." if _encrypted_mode(root_dir) else "Set a backup password first.")
        err=_bp.check(pw)
        if err:raise ValueError(err)
        out=_create_password_backup(prefix,bdir,data_dir,pw)
        _log_update("[+]",f"Password-protected data backup created: {out}",root_dir)
    if progress:
        try:progress.setValue(100);progress._label.setText("Done.")
        except Exception:pass
    return str(out)
# Backup zips come from the user's own Backups/ folder but also from an off-site folder or a file picked for restore, so they are
# checked before anything is written: safe names (no .., absolute, drive, ADS or reserved names), no links or special files, no
# encrypted entries, and entry-count / per-file / total / compression-ratio / free-space limits against zip bombs. Extraction
# then stops at the declared size of each entry.
BACKUP_MAX_ENTRIES=200000
BACKUP_MAX_FILE_BYTES=4*1024**3
BACKUP_MAX_TOTAL_BYTES=16*1024**3
BACKUP_MAX_RATIO=200
def _backup_extract_plan(zf,out):
    import stat as _stat
    infos=zf.infolist()
    if len(infos)>BACKUP_MAX_ENTRIES:raise ValueError("The backup has too many entries.")
    plan=[];total=0;seen=set()
    for info in infos:
        parts=_helpers.safe_zip_member_parts(info.filename)
        if not parts:continue
        ftype=_stat.S_IFMT((info.external_attr>>16)&0xFFFF)
        if ftype and ftype not in (_stat.S_IFREG,_stat.S_IFDIR):raise ValueError(f"The backup contains a link or special file: {info.filename[:120]}")
        if info.flag_bits&0x1:raise ValueError("The backup contains encrypted entries.")
        target=os.path.abspath(os.path.join(out,*parts))
        if os.path.commonpath([target,out])!=out:raise ValueError("A backup entry escapes the restore folder.")
        key="/".join(parts).lower()
        if key in seen:raise ValueError(f"The backup lists the same path twice: {info.filename[:120]}")
        seen.add(key)
        if not info.is_dir():
            if info.file_size>BACKUP_MAX_FILE_BYTES:raise ValueError(f"A backup entry is too large: {info.filename[:120]}")
            if info.file_size>1024*1024 and info.compress_size>0 and info.file_size/info.compress_size>BACKUP_MAX_RATIO:raise ValueError(f"A backup entry has a suspicious compression ratio: {info.filename[:120]}")
            total+=info.file_size
            if total>BACKUP_MAX_TOTAL_BYTES:raise ValueError("The backup expands beyond the size limit.")
        plan.append((info,target,"/".join(parts)))
    return plan,total
def _extract_member(zf,info,target):
    os.makedirs(os.path.dirname(target),exist_ok=True)
    written=0
    with zf.open(info,"r") as src,open(target,"wb") as fh:
        for chunk in iter(lambda:src.read(1024*1024),b""):
            written+=len(chunk)
            if written>info.file_size:raise ValueError(f"A backup entry is larger than declared: {info.filename[:120]}")
            fh.write(chunk)
def _safe_extract_backup(zip_path,dst):
    out=os.path.abspath(dst)
    with zipfile.ZipFile(zip_path,"r") as zf:
        plan,total=_backup_extract_plan(zf,out)
        try:free=shutil.disk_usage(out).free
        except OSError:free=None
        if free is not None and total>free:raise ValueError("Not enough free disk space to restore this backup.")
        for info,target,_name in plan:
            if info.is_dir():os.makedirs(target,exist_ok=True);continue
            _extract_member(zf,info,target)
def _open_loyabak(path,tmp,pin=None,password=None,trusted=False):
    """Decrypt a .loyabak into tmp/backup.zip. Returns (zip_path, data_key of the DB inside or None).
    protect "password": the backup password opens it (wrong -> "Wrong password."); the container key is not the DB's key.
    protect "pin" (encryption at rest): the password is always asked for. A backup of this installation (same data key) accepts the
    current password or the one set when it was made; another password-era backup needs the password that was current when it was made.
    trusted: an internal caller (the recovery console after its own prompt is not one) may use the session key / remembered password."""
    from Cores import common_db as _cdb,loyabak as _lb,crypto_store as _cs
    header=_lb.read_header(path)
    if str(header.get("kind") or "data")!="data":raise ValueError("This file is a work export, not a backup: import it under Settings > Import & Export.")
    zp=os.path.join(tmp,"backup.zip")
    if str(header.get("protect") or "pin")=="password":
        pw=password
        if not pw and trusted:
            from Cores import backup_password as _bp
            pw=_bp.get()
        if not pw:raise ValueError("Enter the backup password to restore this backup.")
        try:ck=_cs.unwrap(str(pw),header["keyfile"])
        except _cs.WrongPin:raise ValueError("Wrong password.")
        try:_lb.decrypt_to(path,zp,ck)
        finally:ck.wipe()
        return zp,None
    key=_cdb.session_key()
    dek=None
    if key is not None and _cs.verify_dek(key,header["keyfile"]):
        if not trusted:
            if not pin:raise ValueError("Enter your password to restore this backup.")
            ok=_cs.verify_pin(str(pin),header["keyfile"])
            if not ok:
                try:ok=_cs.verify_pin(str(pin),_cdb.key_path())
                except _cs.KeyFileError:ok=False
            if not ok:raise ValueError("Wrong password.")
        dek=key.copy()
    elif pin:
        try:dek=_cs.unwrap(str(pin),header["keyfile"])
        except _cs.WrongPin:raise ValueError("Wrong password for this backup.")
    if dek is None:raise ValueError("This encrypted backup was made with another password: enter the password that was set when it was made.")
    _lb.decrypt_to(path,zp,dek)
    return zp,dek
LEGACY_PLAIN_WARNING="This backup was not encrypted. Make an encrypted backup, then delete this old one."
def backup_needs_pin(path):
    """What a restore of this file has to ask for: {"encrypted", "protect": "password"|"pin"|"none", "needs_password",
    "needs_pin", "legacy_plain", "created_at"}. needs_pin: a password-protected backup whose key file does not wrap this session's
    data key (another password / installation): the restore needs that backup's password (and can re-wrap it under the current one).
    A password-protected backup of this installation still asks for the password (protect "pin"); needs_pin is then False."""
    from Cores import common_db as _cdb,loyabak as _lb,crypto_store as _cs
    if not path or not _lb.is_loyabak(path):
        out={"encrypted":False,"protect":"none","needs_password":False,"needs_pin":False,"legacy_plain":True,"created_at":""}
        kf=_zip_keyfile(path) if path else None
        if kf is not None:
            # A zip made while locked in encrypted mode carries the SQLCipher DB and its key file: a foreign key needs its PIN too.
            key=_cdb.session_key()
            out["needs_pin"]=not (key is not None and _cs.verify_dek(key,kf))
        return out
    try:header=_lb.read_header(path)
    except _lb.BackupError as e:raise ValueError(str(e))
    if str(header.get("protect") or "pin")=="password":
        return {"encrypted":True,"protect":"password","needs_password":True,"needs_pin":False,"legacy_plain":False,"created_at":str(header.get("created_at","")),"kind":str(header.get("kind","data"))}
    key=_cdb.session_key()
    same=key is not None and _cs.verify_dek(key,header["keyfile"])
    # Same data key: the restore keeps this installation's key file (and PIN). Another key: the restore can re-wrap the backup's
    # key under the current PIN (restore(current_pin=...)), or else the backup's PIN comes back with it.
    return {"encrypted":True,"protect":"pin","needs_password":False,"needs_pin":not same,"legacy_plain":False,"created_at":str(header.get("created_at","")),"kind":str(header.get("kind","data"))}
def _zip_keyfile(path):
    """The validated key file inside a plain backup zip (Data/Note_LOYA_V1.key), or None."""
    from Cores import crypto_store as _cs
    try:
        with zipfile.ZipFile(path,"r") as z:
            info=next((i for i in z.infolist() if i.filename.replace("\\","/").lstrip("/") in ("Data/Note_LOYA_V1.key","Note_LOYA_V1.key")),None)
            if info is None or info.file_size>64*1024:return None
            return _cs.validate_keyfile(json.loads(z.read(info).decode("utf-8")))
    except Exception:return None
def _audit_restore(name,mode,ok,note=""):
    try:
        from Cores.Services import security_service as _sec
        _sec.log_audit_event("backup_restored",f"restored backup {name} ({mode})"+(f": {note}" if note else ""),ok)
    except Exception:pass
def _mark_chains_unreviewed():
    """A restored backup does not vouch for its own scripts: every chain diagram must be reviewed again (as import does)."""
    try:
        from Cores import common_db as _cdb
        with _cdb.connection(timeout=10) as con:
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ChainGraphs'").fetchone():
                con.execute("UPDATE ChainGraphs SET ai_reviewed=0")
    except Exception:pass
def _orphan_restored_jobs():
    try:
        from Cores import common_db as _cdb
        with _cdb.connection(timeout=10) as con:con.execute("UPDATE TerminalJobs SET runner_pid=NULL,runner_result=NULL WHERE runner_pid IS NOT NULL")
    except Exception:pass
def _merge_chain_history(bdb,bkind,dek,prev_lock,root_dir=None):
    """Merge mode keeps the live database file, so the backup's chain diagrams (missing ones, matched by name) and run history
    (missing runs, matched by run_id, with their logs) are added row by row through the chain bundle import, which validates
    every diagram and leaves the chains unreviewed. Never raises: a backup it cannot read is logged and left alone."""
    from Cores import common_db as _cdb
    try:
        key=(dek if dek is not None else _cdb.session_key()) if bkind=="encrypted" else None
        if bkind=="encrypted" and key is None:return None
        _cdb.set_locked(bool(prev_lock))   # the import goes through the normal (lock-checked) storage path
        from Cores.Services import chain_history as _hist
        return _hist.merge_from_db(bdb,key)
    except Exception as e:
        _log_downgrade("[!]",f"Chain history from the backup could not be merged: {e}",root_dir)
        return None
def _read_live_audit_rows(dbp):
    """The live DB's AuditEvents rows (kept across a replace restore), [] when there are none or the DB cannot be opened."""
    from Cores import common_db as _cdb,db_driver as _drv
    from Cores.Services import security_service as _sec
    kind=_drv.file_kind(dbp)
    if kind not in ("plain","encrypted"):return []
    key=_cdb.session_key() if kind=="encrypted" else None
    if kind=="encrypted" and key is None:return []
    try:
        con=_drv.connect(dbp,key=key)
        try:return _sec.read_audit_rows(con)
        finally:con.close()
    except Exception:return []
RESTORE_JOURNAL_DIR=".loya_backup_restore"
RESTORE_JOURNAL_NAME="journal.jsonl"
RESTORE_DONE_NAME="done"
class _RestoreJournal:
    def __init__(self,data_dir):
        self.data_dir=os.path.abspath(str(data_dir))
        self.folder=os.path.join(self.data_dir,RESTORE_JOURNAL_DIR)
        os.makedirs(self.folder,exist_ok=True)
        if os.name!="nt":
            try:os.chmod(self.folder,0o700)
            except OSError:pass
        self.path=os.path.join(self.folder,RESTORE_JOURNAL_NAME)
        self.seen=set();self.count=0
    def _record(self,entry):
        with open(self.path,"a",encoding="utf-8") as journal:
            journal.write(json.dumps(entry,ensure_ascii=False)+"\n")
            journal.flush()
            os.fsync(journal.fileno())
    def make_dirs(self,folder):
        missing=[];current=os.path.abspath(folder)
        while not os.path.isdir(current) and _within_root(current,self.data_dir):
            missing.append(current);current=os.path.dirname(current)
        for path in reversed(missing):
            self._record({"path":os.path.relpath(path,self.data_dir),"dir":True})
            os.makedirs(path,exist_ok=True)
    def protect(self,target):
        target=os.path.abspath(target);key=os.path.normcase(target)
        if key in self.seen:return
        self.seen.add(key)
        copy=None
        if os.path.isfile(target):
            self.count+=1;copy=f"{self.count}.bak"
            shutil.copy2(target,os.path.join(self.folder,copy))
        self._record({"path":os.path.relpath(target,self.data_dir),"copy":copy})
    def finish(self):
        with open(os.path.join(self.folder,RESTORE_DONE_NAME),"w",encoding="utf-8") as marker:marker.write(_utc_now())
        shutil.rmtree(self.folder,ignore_errors=True)
def _put_back(source,target):
    try:os.replace(source,target)
    except PermissionError:
        shutil.copyfile(source,target)
        os.remove(source)
def _copy_into_place(source,target):
    temporary_path=target+".restore.tmp"
    shutil.copy2(source,temporary_path)
    try:_put_back(temporary_path,target)
    except Exception:
        try:os.remove(temporary_path)
        except OSError:pass
        raise
def _roll_back_restore(data_dir):
    import re as _re
    data_dir=os.path.abspath(str(data_dir))
    folder=os.path.join(data_dir,RESTORE_JOURNAL_DIR)
    if not os.path.isdir(folder):return None
    if os.path.isfile(os.path.join(folder,RESTORE_DONE_NAME)):
        shutil.rmtree(folder,ignore_errors=True)
        return {"restored":0,"removed":0,"failed":0}
    entries=[]
    try:
        with open(os.path.join(folder,RESTORE_JOURNAL_NAME),"r",encoding="utf-8") as journal:
            for line in journal:
                try:entry=json.loads(line)
                except Exception:continue
                if isinstance(entry,dict):entries.append(entry)
    except OSError:pass
    counts={"restored":0,"removed":0,"failed":0}
    for entry in reversed(entries):
        target=os.path.abspath(os.path.join(data_dir,str(entry.get("path") or "")))
        if os.path.normcase(target)==os.path.normcase(data_dir) or not _within_root(target,data_dir) or _within_root(target,folder):continue
        try:
            if entry.get("dir"):
                if os.path.isdir(target) and not os.listdir(target):os.rmdir(target)
                continue
            copy=entry.get("copy")
            if copy and _re.fullmatch(r"\d+\.bak",str(copy)) and os.path.isfile(os.path.join(folder,copy)):
                _put_back(os.path.join(folder,copy),target);counts["restored"]+=1
            elif not copy and os.path.isfile(target):
                os.remove(target);counts["removed"]+=1
        except Exception:counts["failed"]+=1
    if not counts["failed"]:shutil.rmtree(folder,ignore_errors=True)
    return counts
def recover_interrupted_restore(root_dir=None):
    data_dir=_data_dir(root_dir)
    counts=_roll_back_restore(data_dir)
    if counts and (counts["restored"] or counts["removed"] or counts["failed"]):
        _log_downgrade("[!]",f"An interrupted data restore was rolled back: {counts}",root_dir)
        try:
            from Cores.Services import security_service as _sec
            _sec.log_audit_event("backup_restored",f"an interrupted restore was rolled back ({counts['restored']} file(s) put back, {counts['removed']} removed, {counts['failed']} failed)",not counts["failed"])
        except Exception:pass
    return counts
def _settings_with_live_security(backup_path,live_path):
    from Cores import settings_lock as _settings_lock
    try:live=_settings_lock.load_json(live_path,{})
    except _settings_lock.SettingsUnreadable:live=None
    try:
        with open(backup_path,"r",encoding="utf-8-sig") as handle:restored=json.load(handle)
    except (OSError,ValueError):restored=None
    if not isinstance(live,dict) or not isinstance(restored,dict):
        _copy_into_place(backup_path,live_path)
        return False
    if isinstance(live.get("security"),dict):restored["security"]=live["security"]
    else:restored.pop("security",None)
    if not _settings_lock.write_json(live_path,restored):raise ValueError("settings.json could not be written.")
    return True
def _check_backup_database(path,dek):
    from Cores import db_driver as _drv
    kind=_drv.file_kind(path)
    if kind not in ("plain","encrypted"):return "damaged","The database in the backup is empty."
    if kind=="encrypted" and dek is None:return "not_opened",""
    try:
        con=_drv.connect(path,key=dek if kind=="encrypted" else None)
        try:rows=con.execute("PRAGMA quick_check").fetchall()
        finally:con.close()
    except Exception:return "damaged","The database in the backup does not open."
    if rows and str(rows[0][0]).lower()=="ok":return "ok",""
    return "damaged","The database in the backup failed its integrity check."
def verify_data_backup(path,pin=None,password=None,trusted=False):
    from Cores import loyabak as _lb,crypto_store as _cs
    name=os.path.basename(str(path or ""))
    result={"ok":False,"name":name,"encrypted":False,"protect":"none","created_at":"","entries":0,"files":0,"bytes":0,"database":"missing","key_file":"missing","settings":"missing","problems":[],"notes":[]}
    if not path or not os.path.isfile(path):
        result["problems"].append("Backup not found.")
        return result
    tmp=tempfile.mkdtemp(prefix="loya_verify_")
    dek=None
    try:
        try:os.chmod(tmp,0o700)
        except OSError:pass
        zip_path=str(path)
        if _lb.is_loyabak(zip_path):
            header=_lb.read_header(zip_path)
            if str(header.get("kind") or "data")!="data":raise ValueError("This file is a work export, not a backup.")
            result.update(encrypted=True,protect=str(header.get("protect") or "pin"),created_at=str(header.get("created_at","")))
            zip_path,dek=_open_loyabak(zip_path,tmp,pin,password,trusted)
        else:result["notes"].append(LEGACY_PLAIN_WARNING)
        with zipfile.ZipFile(zip_path,"r") as archive:
            damaged=archive.testzip()
            if damaged:raise ValueError(f"A file in the backup is damaged: {damaged[:120]}")
            plan,total=_backup_extract_plan(archive,os.path.abspath(os.path.join(tmp,"x")))
            members={member.lower():(info,target) for info,target,member in plan if not info.is_dir()}
            result.update(entries=len(plan),files=len(members),bytes=total)
            if any(member.startswith("data/") for member in members):prefix="data/"
            elif "loyabak-manifest.json" in members:prefix=""
            else:raise ValueError("The backup has no Data/ folder.")
            database=members.get(prefix+_DB_NAME.lower())
            if database is not None:
                _extract_member(archive,*database)
                state,problem=_check_backup_database(database[1],dek)
                result["database"]=state
                if problem:result["problems"].append(problem)
                if state=="not_opened":result["notes"].append("The database is encrypted with the password that was set when the backup was made, so it was not opened.")
            else:result["notes"].append("The backup holds no database.")
            key_file=members.get(prefix+"note_loya_v1.key")
            if key_file is not None:
                try:
                    _cs.validate_keyfile(json.loads(archive.read(key_file[0]).decode("utf-8")))
                    result["key_file"]="ok"
                except Exception:
                    result["key_file"]="damaged";result["problems"].append("The key file in the backup is damaged.")
            settings=members.get(prefix+"settings.json")
            if settings is not None:
                try:
                    if not isinstance(json.loads(archive.read(settings[0]).decode("utf-8-sig")),dict):raise ValueError()
                    result["settings"]="ok"
                except Exception:
                    result["settings"]="damaged";result["problems"].append("settings.json in the backup is damaged.")
    except Exception as error:
        result["problems"].append(str(error) or type(error).__name__)
    finally:
        if dek is not None:
            try:dek.wipe()
            except Exception:pass
        shutil.rmtree(tmp,ignore_errors=True)
    result["ok"]=not result["problems"]
    try:
        from Cores.Services import security_service as _sec
        _sec.log_audit_event("backup_verified",f"checked backup {name}: "+("no problems" if result["ok"] else f"{len(result['problems'])} problem(s)"),result["ok"])
    except Exception:pass
    return result
def restore_data_backup(zip_path,mode="merge",progress=None,root_dir=None,pin=None,current_pin=None,password=None,trusted=False):
    """Restore Data/ from a backup. Never rolls back the security audit log (security_audit.jsonl and the AuditEvents table keep
    every live entry; the backup's copy only adds what is missing) and never silently brings back an old password: when the backup's
    data key is this session's, the live key file is kept; when it is another key, current_pin (verified first) re-wraps it so the
    current password keeps working; without current_pin the backup's key file - and so its password - comes back (the UI warns)."""
    if not zip_path or not os.path.isfile(zip_path):return False,"Backup not found"
    if mode not in ("merge","replace"):return False,"Invalid mode"
    tmp=tempfile.mkdtemp(prefix="loya_restore_")
    try:os.chmod(tmp,0o700)
    except Exception:pass
    live=_is_live(root_dir)
    prev_lock=None
    dek=None
    src_name=os.path.basename(str(zip_path))
    audit_secrets=[]
    try:
        from Cores.Services import security_service as _sec
        audit_secrets=_sec.known_audit_secrets()
    except Exception:pass
    try:
        recover_interrupted_restore(root_dir)
        if progress:
            try:progress.setValue(10);progress._label.setText("Extracting ...")
            except Exception:pass
        from Cores import loyabak as _lb
        legacy_plain=not _lb.is_loyabak(zip_path)
        if not legacy_plain:
            zip_path,dek=_open_loyabak(zip_path,tmp,pin,password,trusted)
        ex=os.path.join(tmp,"x");os.makedirs(ex,exist_ok=True)  # own folder: tmp also holds the decrypted backup.zip, which must never reach Data/
        _safe_extract_backup(zip_path,ex)
        src=os.path.join(ex,"Data")
        # Storage-migration backups (pre-encryption-*.loyabak) hold Data/'s contents at the archive root, marked by loyabak-manifest.json.
        if not os.path.isdir(src) and os.path.isfile(os.path.join(ex,"loyabak-manifest.json")):src=ex
        dst=str(_data_dir(root_dir))
        if not os.path.isdir(src):return False,"Missing Data/ in backup"
        from Cores import db_driver as _drv,common_db as _cdb
        bdb=os.path.join(src,"Note_LOYA_V1.db")
        bkind=_drv.file_kind(bdb)
        from Cores import crypto_store as _cs
        src_key=os.path.join(src,"Note_LOYA_V1.key");dst_key=os.path.join(dst,"Note_LOYA_V1.key")
        keep_key=False;new_kf=None;audit_rows=[]
        if live:
            enc_now=_cdb.encryption_configured()
            if enc_now and bkind=="plain":
                return False,"This backup is not encrypted. Turn encryption at rest off, restore it, then turn encryption on again."
            if not enc_now and bkind=="encrypted":
                return False,"This backup is encrypted. Turn encryption at rest on first (with the backup's password), then restore it."
            bkf=None
            if bkind=="encrypted" and os.path.isfile(src_key):
                try:bkf=_cs.load_keyfile(src_key)
                except _cs.KeyFileError:bkf=None
            sess=_cdb.session_key()
            if bkf is not None and dek is None and sess is not None and not _cs.verify_dek(sess,bkf):
                # A plain zip made while locked, under another data key: its PIN opens it (as a .loyabak's would).
                if not pin:return False,"This encrypted backup was made with another password: enter the password that was set when it was made."
                try:dek=_cs.unwrap(str(pin),bkf)
                except _cs.WrongPin:
                    _audit_restore(src_name,mode,False,"wrong password for this backup")
                    return False,"Wrong password for this backup."
            if bkf is not None and mode=="replace" and os.path.isfile(dst_key):
                if sess is not None and _cs.verify_dek(sess,bkf):
                    keep_key=True  # same data key (e.g. the PIN changed since the backup): the current key file, and PIN, stay
                elif dek is not None and current_pin:
                    # Another data key: verify the current PIN BEFORE anything is written, then wrap the backup's key under it.
                    try:live_kf=_cs.load_keyfile(dst_key)
                    except _cs.KeyFileError:return False,"The current key file cannot be read."
                    if not _cs.verify_pin(str(current_pin),live_kf):
                        _audit_restore(src_name,mode,False,"wrong current password")
                        return False,"Wrong current password."
                    new_kf=_cs.wrap_dek(dek,str(current_pin),{k:v for k,v in live_kf["kdf"].items() if k!="salt"})
                    new_kf["created_at"]=live_kf.get("created_at",new_kf["created_at"])
            if mode=="replace" and os.path.isfile(bdb):audit_rows=_read_live_audit_rows(os.path.join(dst,"Note_LOYA_V1.db"))
            if bkind=="encrypted" and dek is not None and mode=="replace":
                # The DB and its key file come back together; the session continues with the backup's data key.
                try:_drv.connect(bdb,key=dek).close()
                except Exception:return False,"The database in this backup does not open with its key."
            prev_lock=_cdb.is_locked()
            _cdb.set_locked(True)
            _cdb.wait_idle(10.0)
        if progress:
            try:progress.setValue(40);progress._label.setText("Restoring Data/ ...")
            except Exception:pass
        db_main=os.path.normcase(os.path.abspath(os.path.join(dst,"Note_LOYA_V1.db")))
        key_main=os.path.normcase(os.path.abspath(dst_key))
        audit_main=os.path.normcase(os.path.abspath(os.path.join(dst,"security_audit.jsonl")))
        settings_main=os.path.normcase(os.path.abspath(os.path.join(dst,"settings.json")))
        db_kept=False;db_replaced=False
        journal=_RestoreJournal(dst)
        try:
            for base,dirs,files in os.walk(src):
                rel=os.path.relpath(base,src)
                if rel==".":dirs[:]=[d for d in dirs if d not in _SKIP_BACKUP_TOP and not d.startswith(".loya_backup_")]
                td=os.path.join(dst,rel) if rel!="." else dst
                journal.make_dirs(td)
                for fn in (sorted(files,key=lambda n:(n!=_DB_NAME,n)) if rel=="." else files):
                    if rel=="." and fn=="loyabak-manifest.json":continue
                    dp=os.path.join(td,fn)
                    if mode=="merge" and os.path.exists(dp):
                        if rel=="." and fn==_DB_NAME:db_kept=True
                        continue
                    ndp=os.path.normcase(os.path.abspath(dp))
                    if ndp==key_main and (keep_key or new_kf is not None):continue
                    if ndp==audit_main:
                        from Cores.Services import security_service as _sec
                        journal.protect(dp)
                        _sec.merge_audit_file(dp,os.path.join(base,fn),audit_secrets)
                        continue
                    if ndp==settings_main and os.path.isfile(dp):
                        journal.protect(dp)
                        _settings_with_live_security(os.path.join(base,fn),dp)
                        continue
                    if ndp==db_main:
                        db_replaced=True
                        for sfx in _DB_SIDECARS:
                            if os.path.exists(dp+sfx):
                                journal.protect(dp+sfx)
                                os.remove(dp+sfx)
                    journal.protect(dp)
                    _copy_into_place(os.path.join(base,fn),dp)
                    if os.name!="nt":
                        try:os.chmod(dp,0o600)
                        except OSError:pass
            if new_kf is not None:
                journal.protect(dst_key)
                _cs.save_keyfile(dst_key,new_kf)
        except Exception as error:
            counts=_roll_back_restore(dst)
            if counts and counts["failed"]:raise ValueError(f"{error}. {counts['failed']} file(s) could not be put back; LOYA NG retries the rollback at the next start or restore.")
            raise ValueError(f"{error}. Data/ was put back as it was before the restore.")
        journal.finish()
        if live:
            if db_replaced and os.path.isfile(os.path.join(dst,_DB_NAME)):
                from Cores.Services import security_service as _sec
                rkey=(dek if dek is not None else _cdb.session_key()) if bkind=="encrypted" else None
                try:
                    con=_drv.connect(os.path.join(dst,_DB_NAME),key=rkey)
                    try:
                        if audit_rows:_sec.merge_audit_rows(con,audit_rows,audit_secrets)
                        _sec.scrub_audit_rows(con,audit_secrets)
                        con.commit()
                    finally:con.close()
                except Exception as e:_log_downgrade("[!]",f"Audit events could not be merged into the restored DB: {e}",root_dir)
            if dek is not None and bkind=="encrypted" and mode=="replace":
                from Cores import common_db as _cdb2
                _cdb2.set_session_key(dek);dek=None
            merged=_merge_chain_history(bdb,bkind,dek,prev_lock,root_dir) if db_kept and os.path.isfile(bdb) else None
            _mark_chains_unreviewed()
            if not db_kept:_orphan_restored_jobs()
            _audit_restore(src_name,mode,True,"current password kept" if (keep_key or new_kf is not None) else ("backup's password restored" if bkind=="encrypted" and mode=="replace" else ""))
            if not prev_lock:
                _cdb.set_locked(False)
                try:
                    from Cores.Services import security_service as _sec
                    _sec.scrub_audit_after_restore()
                except Exception as e:_log_downgrade("[!]",f"Restored audit entries could not be scrubbed again: {e}",root_dir)
        if progress:
            try:progress.setValue(100);progress._label.setText("Done.")
            except Exception:pass
        _log_downgrade("[+]",f"Data restore ok: {src_name} mode={mode}",root_dir)
        warn=(" "+LEGACY_PLAIN_WARNING) if legacy_plain else ""
        if live and merged:
            got=len(merged["chains"]["created"]),merged["runs"]["imported"]
            if got[0] or got[1]:return True,f"Restore done ({got[0]} chain(s) and {got[1]} chain run(s) added from the backup). Restart app if needed."+warn
        return True,"Restore done. Restart app if needed."+warn
    except Exception as e:
        _log_downgrade("[!]",f"Data restore failed: {src_name} ({e})",root_dir)
        if live:_audit_restore(src_name,mode,False,str(e))
        return False,f"Restore failed: {e}"
    finally:
        if prev_lock is not None:
            from Cores import common_db as _cdb3
            _cdb3.set_locked(prev_lock)
        if dek is not None:
            try:dek.wipe()
            except Exception:pass
        try:shutil.rmtree(tmp,ignore_errors=True)
        except Exception:pass
ROLLBACK_FOLDER="Rollback"
ROLLBACK_PLAIN_FOLDER="_rollback"
ROLLBACK_PREFIX="Rollback"
ROLLBACK_KEEP=3
ROLLBACK_EXTENSIONS=(".loyabak",".zip")
def rollback_folders(root_dir=None):
    return [str(_backups_dir(root_dir).joinpath(ROLLBACK_FOLDER)),str(_data_dir(root_dir).joinpath(ROLLBACK_PLAIN_FOLDER))]
def _private_folder(path):
    os.makedirs(str(path),exist_ok=True)
    if os.name!="nt":
        try:os.chmod(str(path),0o700)
        except OSError:pass
    return Path(path)
def _create_plain_rollback(prefix,bdir,data_dir):
    folder=_private_folder(data_dir.joinpath(ROLLBACK_PLAIN_FOLDER))
    out=_free_path(folder,prefix,".zip")
    work=tempfile.mkdtemp(prefix=".loya_backup_",dir=str(data_dir))
    try:
        archive=os.path.join(work,"rollback.zip")
        _collect_data_zip(archive,data_dir,bdir)
        if os.name!="nt":os.chmod(archive,0o600)
        os.replace(archive,str(out))
    finally:
        shutil.rmtree(work,ignore_errors=True)
    return out
def create_rollback_copy(prefix=ROLLBACK_PREFIX,root_dir=None,keep=ROLLBACK_KEEP):
    from Cores import backup_password as _bp,common_db as _cdb
    bdir=_backups_dir(root_dir)
    data_dir=_data_dir(root_dir)
    if _encrypted_mode(root_dir):
        if _cdb.session_key() is None:raise _cdb.DatabaseLocked("Unlock LOYA NG to make a rollback copy.")
        out=_create_encrypted_backup(prefix,bdir,data_dir,root_dir,target_dir=_private_folder(bdir.joinpath(ROLLBACK_FOLDER)))
    else:
        password=_bp.get()
        out=_create_password_backup(prefix,bdir,data_dir,password,target_dir=_private_folder(bdir.joinpath(ROLLBACK_FOLDER))) if password else _create_plain_rollback(prefix,bdir,data_dir)
    _log_update("[+]",f"Rollback copy created: {out}",root_dir)
    prune_rollback_copies(keep,root_dir)
    return str(out)
def _rollback_protect(path):
    from Cores import loyabak as _lb
    if not _lb.is_loyabak(path):return "none"
    try:return str(_lb.read_header(path).get("protect") or "pin")
    except Exception:return "damaged"
def list_rollback_copies(root_dir=None):
    rows=[]
    for location,folder in zip(("backups","data"),rollback_folders(root_dir)):
        try:names=os.listdir(folder)
        except OSError:continue
        for name in names:
            path=os.path.join(folder,name)
            if not name.startswith(ROLLBACK_PREFIX) or not name.lower().endswith(ROLLBACK_EXTENSIONS) or os.path.islink(path) or not os.path.isfile(path):continue
            try:found=os.stat(path)
            except OSError:continue
            rows.append({"name":name,"path":path,"location":location,"size":found.st_size,"modified":found.st_mtime,"protect":_rollback_protect(path)})
    rows.sort(key=lambda row:(row["modified"],row["name"]),reverse=True)
    return rows
def prune_rollback_copies(keep=ROLLBACK_KEEP,root_dir=None):
    encrypted=_encrypted_mode(root_dir)
    try:limit=max(1,int(keep))
    except (TypeError,ValueError):limit=ROLLBACK_KEEP
    removed=[];kept=0
    for row in list_rollback_copies(root_dir):
        plain_while_encrypted=encrypted and row["protect"]=="none"
        if not plain_while_encrypted and kept<limit:
            kept+=1;continue
        try:
            os.remove(row["path"]);removed.append(row["name"])
        except OSError:pass
    if removed:_log_update("[*]",f"Rollback copies removed: {', '.join(removed)}",root_dir)
    return removed
def restore_rollback_copy(name,password=None,root_dir=None,progress=None):
    row=next((row for row in list_rollback_copies(root_dir) if row["name"]==str(name or "")),None)
    if row is None:return False,"Rollback copy not found."
    secret=str(password or "") or None
    if row["protect"]=="pin":return restore_data_backup(row["path"],mode="replace",progress=progress,root_dir=root_dir,pin=secret)
    if row["protect"]=="password":return restore_data_backup(row["path"],mode="replace",progress=progress,root_dir=root_dir,password=secret)
    if row["protect"]=="none" and _encrypted_mode(root_dir):return False,"This rollback copy was made while encryption at rest was off. Turn encryption off to restore it."
    return restore_data_backup(row["path"],mode="replace",progress=progress,root_dir=root_dir)
def list_code_snapshots(root_dir=None,out_dir=None):
    rows=[]
    sdir=old_versions_dir(root_dir,out_dir)
    try:
        for n in os.listdir(sdir):
            if not n.lower().endswith(".zip"):continue
            p=sdir.joinpath(n)
            try:
                st=p.stat()
                rows.append((str(p),st.st_mtime,st.st_size))
            except Exception:
                pass
    except Exception:
        pass
    rows.sort(key=lambda x:x[1],reverse=True)
    return rows
def trim_code_snapshots(keep=2,root_dir=None,out_dir=None):
    try:keep=max(0,int(keep))
    except Exception:keep=2
    rows=list_code_snapshots(root_dir,out_dir)
    ok=0;bad=0
    allowed=str(old_versions_dir(root_dir,out_dir))
    for p,_,_ in rows[keep:]:
        try:
            if p and os.path.isfile(p) and os.path.dirname(os.path.abspath(p))==os.path.abspath(allowed):
                os.remove(p);ok+=1;_log_update("[*]",f"Old snapshot removed: {p}",root_dir)
            else:bad+=1
        except Exception:bad+=1
    return ok,bad
def create_code_snapshot(version="",reason="update",keep=2,progress=None,root_dir=None,out_dir=None):
    root=_root_dir(root_dir)
    sdir=old_versions_dir(root_dir,out_dir,create=True)
    ver=_helpers.coerce_local_version(version,_service.get_app_version())
    tag=_safe_name(reason,"update")
    name=f"CodeSnapshot_{_safe_name(ver,'0.0.0')}_{tag}_{_stamp()}.zip"
    out=sdir.joinpath(name)
    meta={"version":ver,"reason":tag,"created_at":_utc_now(),"source_repo":_helpers.OFFICIAL_SOURCE_REPO}
    if progress:
        try:progress.setValue(5);progress._label.setText("Collecting code files ...")
        except Exception:pass
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("__snapshot__/metadata.json",json.dumps(meta,ensure_ascii=False,indent=2))
        total=0
        for src,rel in _iter_project_files(root):
            z.write(str(src),arcname=f"app/{rel}")
            total+=1
    trim_code_snapshots(keep=keep,root_dir=root,out_dir=sdir)
    if progress:
        try:progress.setValue(100);progress._label.setText("Done.")
        except Exception:pass
    _log_update("[+]",f"Code snapshot created: {out} version={ver} reason={tag}",root)
    return {"path":str(out),"version":ver,"reason":tag}
def _remove_current_code(root):
    root=str(_root_dir(root))
    for base,dirs,files in os.walk(root,topdown=True):
        rel_dir=os.path.relpath(base,root)
        if rel_dir==".":
            rel_dir=""
        dirs[:]=[d for d in dirs if not _should_skip_rel(os.path.join(rel_dir,d))]
        for fn in files:
            rel=os.path.join(rel_dir,fn) if rel_dir else fn
            if _should_skip_rel(rel):continue
            p=os.path.join(base,fn)
            if _within_root(p,root):
                try:os.remove(p)
                except Exception:pass
    for base,dirs,_ in os.walk(root,topdown=False):
        rel_dir=os.path.relpath(base,root)
        if rel_dir in (".",""):continue
        if _should_skip_rel(rel_dir):continue
        if not _within_root(base,root):continue
        try:
            if not os.listdir(base):os.rmdir(base)
        except Exception:
            pass
def restore_code_snapshot(zip_path,root_dir=None,progress=None,replace=True):
    if not zip_path or not os.path.isfile(zip_path):return False,"Snapshot not found"
    root=_root_dir(root_dir)
    tmp=tempfile.mkdtemp(prefix="loya_code_restore_")
    try:
        if progress:
            try:progress.setValue(10);progress._label.setText("Extracting code snapshot ...")
            except Exception:pass
        _safe_extract_backup(zip_path,tmp)
        with zipfile.ZipFile(zip_path,"r") as z:
            if os.name!="nt":
                for info in z.infolist():
                    mode=(info.external_attr>>16)&0o777
                    p=os.path.join(tmp,*[x for x in info.filename.split("/") if x])
                    if mode and not info.is_dir() and _within_root(p,tmp) and os.path.isfile(p):
                        try:os.chmod(p,(mode&0o755)|0o600)
                        except OSError:pass
        app_src=os.path.join(tmp,"app")
        if not os.path.isdir(app_src):return False,"Invalid snapshot format"
        if replace:_remove_current_code(root)
        if progress:
            try:progress.setValue(55);progress._label.setText("Restoring code files ...")
            except Exception:pass
        for base,dirs,files in os.walk(app_src):
            rel_dir=os.path.relpath(base,app_src)
            rel_dir="" if rel_dir=="." else rel_dir
            dirs[:]=[d for d in dirs if not _should_skip_rel(os.path.join(rel_dir,d))]
            td=os.path.join(str(root),rel_dir) if rel_dir else str(root)
            os.makedirs(td,exist_ok=True)
            for fn in files:
                rel=os.path.join(rel_dir,fn) if rel_dir else fn
                if _should_skip_rel(rel):continue
                src=os.path.join(base,fn);dst=os.path.join(td,fn)
                if _within_root(dst,root):shutil.copy2(src,dst)
        if progress:
            try:progress.setValue(100);progress._label.setText("Done.")
            except Exception:pass
        _log_downgrade("[+]",f"Code snapshot restored: {zip_path}",root)
        return True,"Code snapshot restored."
    except Exception as e:
        _log_downgrade("[!]",f"Code snapshot restore failed: {zip_path} ({e})",root)
        return False,f"Restore failed: {e}"
    finally:
        try:shutil.rmtree(tmp,ignore_errors=True)
        except Exception:pass
def prepare_update_backups(current_version="",reason="update",keep_code_versions=2,progress=None,root_dir=None,data_backup_dir=None,code_backup_dir=None):
    """Safety copies before an update. The data copy is always encrypted: under the remembered backup password, or the password-wrapped
    data key while encryption at rest is on and unlocked. With neither, the data copy is skipped (logged, data_backup_skipped
    says why) rather than written unencrypted; the code snapshot holds no user data and is always made."""
    from Cores import backup_password as _bp
    ver=_helpers.coerce_local_version(current_version,_service.get_app_version())
    data_backup="";skipped=""
    try:data_backup=create_data_backup(progress=progress,prefix="UpdateBackup",root_dir=root_dir,out_dir=data_backup_dir)
    except _bp.PasswordRequired as e:
        skipped=f"No encrypted data backup before the update: {e}"
        _log_update("[!]",skipped,root_dir)
    code_snapshot=create_code_snapshot(version=ver,reason=reason,keep=keep_code_versions,progress=progress,root_dir=root_dir,out_dir=code_backup_dir)
    out={"version":ver,"data_backup":data_backup,"data_backup_skipped":skipped,"code_snapshot":code_snapshot.get("path",""),"old_versions_dir":str(old_versions_dir(root_dir,code_backup_dir))}
    _log_update("[+]",f"Update safety backups ready: data={data_backup or 'skipped'} code={out['code_snapshot']}",root_dir)
    return out
