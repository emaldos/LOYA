import collections,dataclasses,json,os,re,secrets,shutil,tempfile,time,zipfile
from Cores import common_db as _common_db
from Cores import crypto_store as _crypto_store
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures import schema_lite as _schema_lite
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
from Cores.Services.ai_futures.writers import base as _base
MODE_FOLDER="folder"
MODE_ZIP="zip"
MODE_ENCRYPTED="encrypted"
MODES=(MODE_FOLDER,MODE_ZIP,MODE_ENCRYPTED)
STAGING_PREFIX=".loya_backup_ai_export_"
ENCRYPTED_KIND="ai-dataset"
PLAIN_EXPORT_WHAT="AI Futures dataset export"
KDF=None
MAX_OPEN_FILES=32
CANCEL_EVERY=200
TOKEN_METHOD="about 4 characters per token"
CALLER_FIELDS=("counts","sources","licenses","deletions")
UTILITY_FILES=("validate_dataset.py","dataset_statistics.py","convert_dataset.py")
UTILITIES_SOURCE=os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))),"tools","ai_futures")
QUARANTINE_FIELDS=("record_id","record_type","source_key","stage","reasons")
NOT_CORRECTNESS="Schema validity is not technical correctness: commands, findings and expected answers were checked by people, not proven."
def now():return time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
def app_version():
    try:
        from Cores.Update import update_service as _update_service
        identity=_update_service.get_app_identity() or {}
        return str(identity.get("display_version") or identity.get("version") or "")
    except Exception:return ""
def extension(mode):return {MODE_FOLDER:"",MODE_ZIP:_layout.PACKAGE_ZIP_EXTENSION,MODE_ENCRYPTED:_layout.PACKAGE_ENCRYPTED_EXTENSION}[mode]
def sweep_stale_staging(parent=None):
    parent=parent or _common_db.data_dir()
    removed=0
    for name in os.listdir(parent) if os.path.isdir(parent) else ():
        path=os.path.join(parent,name)
        if name.startswith(STAGING_PREFIX) and os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path,ignore_errors=True)
            removed+=1
    return removed
def _count(value,name):
    if isinstance(value,bool) or not isinstance(value,int) or value<0:raise ValueError(f"The {name} count must be a whole number of zero or more.")
    return value
class PackageWriter(_contracts.PackageWriter):
    def __init__(self,output_dir,mode=MODE_FOLDER,password=None,pin=None,staging_parent=None,max_open_files=MAX_OPEN_FILES):
        if mode not in MODES:raise ValueError("Choose a folder, a ZIP file or an encrypted package.")
        self.output_dir=os.path.abspath(output_dir)
        self.mode=mode
        self.password=password
        self.pin=pin
        self.staging_parent=staging_parent
        self.max_open_files=max(1,int(max_open_files))
        self.state="new"
        self.staging=None
        self.root=None
        self.partial_path=None
        self.final_path=None
        self.published=False
        self.handles=collections.OrderedDict()
        self.writers={}
        self.context=None
    def _require_open(self):
        if self.state!="open":raise ValueError("The dataset package is not open for writing.")
    def begin(self,context):
        if self.state!="new":raise ValueError("This package writer was already used.")
        name=_layout.package_name(context.dataset_name,context.dataset_version)
        selected=_profiles.expand(context.profile_ids)
        if not selected:raise ValueError("Choose at least one export profile.")
        if self.mode==MODE_ENCRYPTED:
            from Cores.Services import work_export as _work_export
            _work_export.check_password(self.password)
        else:
            from Cores.Services import security_service as _security_service
            allowed,message=_security_service.plain_export_allowed(self.pin,PLAIN_EXPORT_WHAT)
            if not allowed:raise ValueError(message)
        self.pin=None
        final_path=os.path.join(self.output_dir,name+extension(self.mode))
        if os.path.lexists(final_path):raise ValueError("A dataset package with this name and version already exists in that folder.")
        os.makedirs(self.output_dir,exist_ok=True)
        self.staging=tempfile.mkdtemp(prefix=STAGING_PREFIX,dir=self.staging_parent or _common_db.data_dir())
        try:os.chmod(self.staging,0o700)
        except OSError:pass
        self.root=os.path.join(self.staging,name)
        os.makedirs(self.root)
        self.name=name
        self.final_path=final_path
        self.context=context
        self.selected=selected
        self.entries=[]
        self.profile_rows=collections.Counter()
        self.split_counts={}
        self.tokens=collections.Counter()
        self.exported_ids=set()
        self.issue_severities=collections.Counter()
        self.issue_codes=collections.Counter()
        self.quarantined_rows=0
        self.schema_paths={}
        self.state="open"
        return self.root
    def _writer(self,file_format):
        if file_format not in self.writers:
            writer_class=_contracts.writer_class(file_format)
            if writer_class is None:raise ValueError(f"No writer is available for {file_format} files.")
            self.writers[file_format]=writer_class()
        return self.writers[file_format]
    def _open_streams(self):return [path for path,(writer,handle,profile_id) in self.handles.items() if handle.stream is not None]
    def _handle(self,path,file_format,profile_id):
        if path in self.handles:
            writer,handle,owner=self.handles[path]
            if handle.file_format!=file_format:raise ValueError("Rows of one dataset file must share one format.")
            self.handles.move_to_end(path)
            return writer,handle
        if any(entry.path==path for entry in self.entries):raise ValueError("This dataset file was already written.")
        writer=self._writer(file_format)
        for open_path in self._open_streams():
            if len(self._open_streams())<self.max_open_files:break
            if getattr(self.handles[open_path][0],"suspendable",False):self.handles[open_path][1].suspend()
        handle=writer.open(self.root,path)
        self.handles[path]=(writer,handle,profile_id)
        return writer,handle
    def _check_row_path(self,row):
        path=row.resolved_path()
        if not _layout.is_safe_relative_path(path) or "/" not in path:raise ValueError("A dataset row has an unsafe path, so it was not written.")
        if row.profile_id==_profiles.COMPLETE:
            if _layout.top_folder(path)!=_layout.METADATA_DIR:raise ValueError("Package wide rows can only write metadata files.")
        elif row.profile_id not in self.selected:raise ValueError("A dataset row belongs to an export profile that was not selected.")
        else:
            folder=_profiles.get(row.profile_id).folder
            if not path.startswith(folder+"/"):raise ValueError("A dataset row is outside the folder of its profile.")
        if row.file_format not in _layout.FILE_FORMATS or not path.endswith(_layout.file_extension(row.file_format)):raise ValueError("A dataset row has a file name that does not match its format.")
        return path
    def _write_row(self,row):
        path=self._check_row_path(row)
        writer,handle=self._handle(path,row.file_format,row.profile_id)
        writer.write(handle,row.payload)
        if row.profile_id==_profiles.COMPLETE:return
        self.profile_rows[row.profile_id]+=1
        if row.split in _layout.SPLITS:
            counts=self.split_counts.setdefault(row.profile_id,{split:0 for split in _layout.SPLITS})
            counts[row.split]+=1
        estimate=row.token_estimate if isinstance(row.token_estimate,int) and not isinstance(row.token_estimate,bool) and row.token_estimate>=0 else _fingerprints.estimate_tokens(row.payload if isinstance(row.payload,str) else _fingerprints.row_text(row.payload))
        self.tokens[row.profile_id]+=estimate
        for record_id in row.record_ids or ():
            if _models.is_record_id(record_id):self.exported_ids.add(record_id)
    def _guard(self,work):
        try:return work()
        except BaseException:
            self.abort()
            raise
    def write_rows(self,rows,context=None):
        self._require_open()
        context=context or self.context
        def work():
            written=0
            for row in rows:
                if written%CANCEL_EVERY==0:context.check_cancelled()
                self._write_row(row)
                written+=1
            return written
        return self._guard(work)
    def _internal_write(self,path,file_format,payloads):
        writer,handle=self._handle(path,file_format,_profiles.COMPLETE)
        for payload in payloads:writer.write(handle,payload)
        return handle
    def write_issues(self,issues,context=None):
        self._require_open()
        def payloads():
            for issue in issues:
                self.issue_severities[issue.severity]+=1
                self.issue_codes[issue.code]+=1
                yield {"code":issue.code,"severity":issue.severity,"message":issue.message,"record_ids":list(issue.record_ids),"path":issue.path}
        return self._guard(lambda:self._internal_write(_layout.VALIDATION_FILES["issues"],"jsonl",payloads()).rows)
    def write_quarantine(self,entries,context=None):
        self._require_open()
        def payloads():
            for entry in entries:
                item={name:entry[name] for name in QUARANTINE_FIELDS if name in entry}
                if not _models.is_record_id(item.get("record_id")):raise ValueError("A quarantine entry needs a valid record id.")
                item["reasons"]=[str(reason) for reason in item.get("reasons") or ()]
                if not all(re.match(_contracts.REASON_CODE_PATTERN,reason) for reason in item["reasons"]):raise ValueError("Quarantine reasons are short codes, never captured values.")
                self.quarantined_rows+=1
                yield item
        return self._guard(lambda:self._internal_write(_layout.VALIDATION_FILES["quarantine"],"jsonl",payloads()).rows)
    def write_schema(self,relative_path,schema,applies_to=()):
        self._require_open()
        if not _layout.is_safe_relative_path(relative_path) or _layout.top_folder(relative_path)!=_layout.SCHEMAS_DIR or not relative_path.endswith(".schema.json") or relative_path==_layout.RECORD_SCHEMA_PATH or not isinstance(schema,dict):raise ValueError("A profile schema is a JSON object written to schemas/<name>.schema.json.")
        if self._written(relative_path):raise ValueError("This schema was already written.")
        targets=[str(path) for path in applies_to or ()]
        if not all(_layout.is_safe_relative_path(path) for path in targets):raise ValueError("A schema can only describe safe package paths.")
        entry=self._guard(lambda:self._write_bytes(relative_path,"json",self._json_bytes(schema)))
        for path in targets:self.schema_paths[path]=relative_path
        return entry
    def _close_all(self):
        while self.handles:
            path,(writer,handle,profile_id)=self.handles.popitem(last=False)
            self.entries.append(dataclasses.replace(writer.close(handle),profile_id="" if profile_id==_profiles.COMPLETE else profile_id))
    def _write_bytes(self,path,file_format,data):
        handle=_base.FileHandle(self.root,path,file_format)
        handle.emit(data)
        handle.rows=1
        handle.finish()
        entry=handle.entry()
        self.entries.append(entry)
        return entry
    def _written(self,path):return any(entry.path==path for entry in self.entries)
    def _json_bytes(self,value):return (json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    def _manifest(self,caller,context):
        counts={name:0 for name in _layout.COUNT_KEYS}
        given=caller.get("counts") or {}
        unknown=sorted(set(given)-set(_layout.COUNT_KEYS))
        if unknown:raise ValueError("Unknown manifest counts: "+", ".join(unknown))
        for name,value in given.items():counts[name]=_count(value,name)
        counts["exported"]=len(self.exported_ids)
        if not given.get("quarantined") and self.quarantined_rows:counts["quarantined"]=self.quarantined_rows
        licenses=sorted({str(item) for item in caller.get("licenses") or ()})
        bad=[item for item in licenses if item not in _registry.LICENSES]
        if bad:raise ValueError("The manifest names a license LOYA does not know.")
        totals={split:sum(per.get(split,0) for per in self.split_counts.values()) for split in _layout.SPLITS}
        ratios=getattr(context,"split_ratios",_layout.DEFAULT_SPLIT_RATIOS)
        return {"format":_layout.DATASET_FORMAT,"format_version":_layout.DATASET_FORMAT_VERSION,"dataset_name":str(context.dataset_name),"dataset_version":str(context.dataset_version),"base_version":context.base_version,"created_at":now(),"app_version":app_version(),"profiles":list(self.selected),"sources":list(caller.get("sources") or []),"counts":counts,"splits":{"ratios":dict(zip(_layout.SPLITS,[float(value) for value in ratios])),"by_profile":{key:dict(value) for key,value in sorted(self.split_counts.items())},"total":totals},"split_seed":context.split_seed,"files":[],"token_estimates":{"label":_layout.TOKEN_ESTIMATE_LABEL,"method":TOKEN_METHOD,"total":sum(self.tokens.values()),"by_profile":dict(sorted(self.tokens.items()))},"schema_versions":{"record":_models.RECORD_SCHEMA_VERSION,"contract":_contracts.CONTRACT_VERSION,"package":_layout.DATASET_FORMAT_VERSION},"licenses":licenses,"encrypted":self.mode==MODE_ENCRYPTED,"deletions":_count(caller.get("deletions",0),"deletions")}
    def _readme(self,manifest):
        lines=["# "+manifest["dataset_name"],"",f"LOYA AI dataset package, format `{manifest['format']}` version {manifest['format_version']}, dataset version {manifest['dataset_version']}"+(f", based on {manifest['base_version']}" if manifest["base_version"] else "")+".",f"Created {manifest['created_at']} by LOYA NG {manifest['app_version'] or ''}".rstrip()+". The dataset version is independent of the app version. Nothing in this package was run while it was built.","","## Profiles","","| Profile | Folder | Rows | Estimated tokens |","|---|---|---|---|"]
        for profile_id in manifest["profiles"]:
            profile=_profiles.get(profile_id)
            lines.append(f"| {profile.label} | `{profile.folder}/` | {self.profile_rows.get(profile_id,0)} | {self.tokens.get(profile_id,0)} |")
        lines+=["","## Counts","","| Count | Records |","|---|---|"]+[f"| {name} | {manifest['counts'][name]} |" for name in _layout.COUNT_KEYS]
        ratios=manifest["splits"]["ratios"]
        lines+=["","## Splits","",f"Grouped by source, scenario and near duplicates, seed {manifest['split_seed']}, ratios train {ratios['train']}, validation {ratios['validation']}, test {ratios['test']}.",""]
        if manifest["splits"]["by_profile"]:
            lines+=["| Profile | Train | Validation | Test |","|---|---|---|---|"]+[f"| {profile_id} | {counts['train']} | {counts['validation']} | {counts['test']} |" for profile_id,counts in manifest["splits"]["by_profile"].items()]
        else:lines.append("No split files in this package.")
        protection="This copy is an encrypted LOYA package (`.loyaai`): AES-256-GCM under a key wrapped by your password. A plain `.zip` or folder is not encrypted." if manifest["encrypted"] else "This copy is not encrypted. Anyone with the files can read them."
        lines+=["","## Checking the files","","`manifest.json` lists every file with its size, rows and SHA-256. `checksums.sha256` holds the same hashes in `sha256sum` format: run `sha256sum -c checksums.sha256` inside the package folder.","","## Notes","",f"- Token counts are estimates ({TOKEN_METHOD}), labelled `{_layout.TOKEN_ESTIMATE_LABEL}` in the manifest.","- "+NOT_CORRECTNESS,"- Items in `evaluation/` are for testing only. Keep them and their answers out of training and RAG sources.","- A published CVE is not proof that it applies to any system.","- Targets appear only as pseudonyms (`target:t-...`). The mapping back to real targets is not part of this package.","- "+protection,""]
        return "\n".join(lines).encode("utf-8")
    def _copy_utilities(self):
        for name in UTILITY_FILES:
            source=os.path.join(UTILITIES_SOURCE,name)
            if os.path.isfile(source) and not os.path.islink(source):
                with open(source,"rb") as handle:self._write_bytes(_layout.UTILITIES_DIR+"/"+name,"py",handle.read())
    def finalize(self,manifest=None,context=None):
        self._require_open()
        context=context or self.context
        caller=dict(manifest or {})
        unknown=sorted(set(caller)-set(_layout.MANIFEST_FIELDS))
        if unknown:
            self.abort()
            raise ValueError("Unknown manifest fields: "+", ".join(unknown))
        return self._guard(lambda:self._finalize(caller,context))
    def _finalize(self,caller,context):
        context.check_cancelled()
        self._close_all()
        with open(os.path.join(_schema_lite.SCHEMA_DIR,_models.RECORD_SCHEMA_FILE),"rb") as handle:self._write_bytes(_layout.RECORD_SCHEMA_PATH,"json",handle.read())
        if (context.options or {}).get("include_utilities"):self._copy_utilities()
        data=self._manifest(caller,context)
        if data["sources"] and not self._written(_layout.METADATA_FILES["sources"]):self._write_bytes(_layout.METADATA_FILES["sources"],"json",self._json_bytes({"sources":data["sources"]}))
        if data["licenses"] and not self._written(_layout.METADATA_FILES["licenses"]):self._write_bytes(_layout.METADATA_FILES["licenses"],"json",self._json_bytes({"licenses":[dict(id=item,**_registry.LICENSES[item]) for item in data["licenses"]]}))
        issues={"total":sum(self.issue_severities.values()),"by_severity":{severity:self.issue_severities.get(severity,0) for severity in _contracts.ISSUE_SEVERITIES},"by_code":dict(sorted(self.issue_codes.items()))}
        self._write_bytes(_layout.VALIDATION_FILES["report"],"json",self._json_bytes({"format":_layout.DATASET_FORMAT,"dataset_version":data["dataset_version"],"passed":issues["by_severity"][_contracts.ISSUE_ERROR]==0,"issues":issues,"note":NOT_CORRECTNESS}))
        self._write_bytes(_layout.VALIDATION_FILES["statistics"],"json",self._json_bytes({"rows_by_profile":dict(sorted(self.profile_rows.items())),"splits":data["splits"],"token_estimates":data["token_estimates"],"counts":data["counts"],"quarantined_rows":self.quarantined_rows}))
        self._write_bytes(_layout.README_FILE,"md",self._readme(data))
        context.check_cancelled()
        for entry in self.entries:
            if not _layout.is_safe_relative_path(entry.path):raise ValueError("A dataset file has an unsafe path, so the package was not finished.")
        data["files"]=[dict({"path":entry.path,"format":entry.file_format,"sha256":entry.sha256,"size_bytes":entry.size_bytes,"rows":entry.rows,"profile":entry.profile_id},**({"schema":self.schema_paths[entry.path]} if entry.path in self.schema_paths else {})) for entry in sorted(self.entries,key=lambda item:item.path)]
        manifest_entry=self._write_bytes(_layout.MANIFEST_FILE,"json",self._json_bytes(data))
        lines="".join(f"{entry.sha256}  {entry.path}\n" for entry in sorted(self.entries,key=lambda item:item.path))
        self._write_bytes(_layout.CHECKSUMS_FILE,"txt",lines.encode("utf-8"))
        self._publish(context)
        context.check_cancelled()
        self.state="done"
        self.password=None
        shutil.rmtree(self.staging,ignore_errors=True)
        self.staging=None
        return {"path":self.final_path,"name":os.path.basename(self.final_path),"mode":self.mode,"encrypted":self.mode==MODE_ENCRYPTED,"files":len(self.entries),"counts":data["counts"],"manifest":data,"manifest_sha256":manifest_entry.sha256}
    def _ordered_paths(self):
        first=[_layout.README_FILE,_layout.MANIFEST_FILE,_layout.CHECKSUMS_FILE]
        return first+sorted(entry.path for entry in self.entries if entry.path not in first)
    def _publish_member(self,archive,path,context):
        context.check_cancelled()
        archive.write(os.path.join(self.root,*path.split("/")),path)
    def _zip_into(self,stream,context):
        with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as archive:
            for path in self._ordered_paths():self._publish_member(archive,path,context)
    def _publish(self,context):
        if self.mode==MODE_FOLDER:
            context.check_cancelled()
            if os.name!="nt":
                for folder,folders,files in os.walk(self.root):
                    os.chmod(folder,0o700)
                    for name in files:os.chmod(os.path.join(folder,name),0o600)
            try:
                os.replace(self.root,self.final_path)
                self.published=True
            except OSError:
                self.partial_path=os.path.join(self.output_dir,"."+self.name+".partial-"+secrets.token_hex(4))
                shutil.copytree(self.root,self.partial_path)
                context.check_cancelled()
                os.replace(self.partial_path,self.final_path)
                self.partial_path=None
                self.published=True
        elif self.mode==MODE_ZIP:
            with _crypto_store.atomic_write(self.final_path) as stream:self._zip_into(stream,context)
            self.published=True
        else:
            from Cores import loyabak as _loyabak
            zip_path=os.path.join(self.staging,"package.zip")
            with open(zip_path,"xb") as stream:self._zip_into(stream,context)
            context.check_cancelled()
            data_key=_crypto_store.DataKey.generate()
            try:
                keyfile=_crypto_store.wrap_dek(data_key,self.password,KDF)
                _loyabak.write(zip_path,self.final_path,data_key,keyfile,{"kind":ENCRYPTED_KIND,"protect":"password","format":_layout.DATASET_FORMAT,"format_version":_layout.DATASET_FORMAT_VERSION,"created_at":now(),"app":app_version()})
                self.published=True
            finally:data_key.wipe()
    def abort(self):
        if self.state in ("aborted","done"):return
        for writer,handle,profile_id in self.handles.values():handle.discard()
        self.handles.clear()
        if self.partial_path:
            shutil.rmtree(self.partial_path,ignore_errors=True)
            self.partial_path=None
        if self.staging:
            shutil.rmtree(self.staging,ignore_errors=True)
            self.staging=None
        if self.published and self.final_path:
            if os.path.isdir(self.final_path) and not os.path.islink(self.final_path):shutil.rmtree(self.final_path,ignore_errors=True)
            else:
                try:os.remove(self.final_path)
                except OSError:pass
            self.published=False
        self.password=None
        self.pin=None
        self.state="aborted"
