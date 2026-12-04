import hashlib,importlib.util,io,json,os,shutil,sys,tempfile,types,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,crypto_store,loyabak
from Cores.Services import security_service
from Cores.Services.ai_futures import contracts,layout,models,profiles,schema_lite
from Cores.Services.ai_futures.writers import base,package
from Cores.Services.ai_futures.writers import parquet as parquet_writer
from Cores.Services.ai_futures.writers.json_files import JsonWriter
from Cores.Services.ai_futures.writers.jsonl import JsonlWriter
from Cores.Services.ai_futures.writers.parquet import ParquetWriter
from Cores.Services.ai_futures.writers.text_files import MarkdownWriter,TextWriter
from Cores.Services.ai_futures.writers.yaml_files import YamlWriter
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
PASSWORD="fake-dataset-password-1"
def rid(number):return models.stable_id("note","db:Notes",str(number))
def context(**changes):
    values=dict(export_id="e1",dataset_name="Fake Lab",dataset_version="1.2.0",profile_ids=(profiles.RAG,profiles.SFT,profiles.EVALUATION))
    values.update(changes)
    return contracts.ExportContext(**values)
def sft(number,split):return contracts.OutputRow(profiles.SFT,"training/sft/{split}.jsonl","jsonl",{"messages":[{"role":"user","content":f"Question {number}"},{"role":"assistant","content":f"Answer {number}"}]},(rid(number),),f"g{number}",split,12)
def sample_rows():
    rows=[sft(number,split) for number,split in enumerate(["train"]*8+["validation","test"])]
    rows.append(contracts.OutputRow(profiles.RAG,"knowledge/chunks.jsonl","jsonl",{"text":"Chunk one about SMB"},(rid(1),)))
    rows.append(contracts.OutputRow(profiles.RAG,"knowledge/chunks.jsonl","jsonl",{"text":"Chunk two about Kerberos"},(rid(20),)))
    rows.append(contracts.OutputRow(profiles.RAG,"knowledge/documents/smb-signing.md","md","# SMB signing\n\nTurn it on.\r\n",(rid(1),)))
    rows.append(contracts.OutputRow(profiles.RAG,"knowledge/index.json","json",{"documents":[rid(1)]},(rid(1),)))
    rows.append(contracts.OutputRow(profiles.EVALUATION,"evaluation/benchmark.jsonl","jsonl",{"question":"q","expected_answer":"a","criteria":[{"id":"x","kind":"reference_match"}]},(rid(30),)))
    rows.append(contracts.OutputRow(profiles.COMPLETE,"metadata/provenance.jsonl","jsonl",{"record_id":rid(1),"source_key":"db:Notes"},(rid(1),)))
    return rows
CALLER={"counts":{"source":40,"approved":30,"skipped":5,"quarantined":2,"duplicate":3},"sources":[{"key":"db:Notes","records":40}],"licenses":["user-content"],"deletions":0}
def sha256_file(path):
    with open(path,"rb") as handle:return hashlib.sha256(handle.read()).hexdigest()
def fake_pyarrow():
    pyarrow=types.ModuleType("pyarrow");parquet=types.ModuleType("pyarrow.parquet")
    pyarrow.bool_=lambda:"bool";pyarrow.int64=lambda:"int64";pyarrow.float64=lambda:"float64";pyarrow.string=lambda:"string"
    pyarrow.schema=lambda fields:list(fields)
    class Table:
        @staticmethod
        def from_pylist(rows,schema=None):return {"rows":rows,"schema":schema}
    class Writer:
        def __init__(self,path,schema):
            self.handle=open(path,"wb");self.handle.write(b"PAR1"+json.dumps(schema).encode()+b"\n")
        def write_table(self,table):
            for item in table["rows"]:self.handle.write(json.dumps(item).encode()+b"\n")
        def close(self):
            self.handle.write(b"PAR1");self.handle.close()
    pyarrow.Table=Table;parquet.ParquetWriter=Writer;pyarrow.parquet=parquet
    return {"pyarrow":pyarrow,"pyarrow.parquet":parquet}
def fake_yaml():
    module=types.ModuleType("yaml")
    module.safe_dump=lambda value,**options:json.dumps(value,sort_keys=False)+"\n"
    return {"yaml":module}
class PackageTestCase(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.data_dir=self.isolated.start()
        self.output=tempfile.mkdtemp(prefix="loya_ai_out_")
        self.kdf=package.KDF;package.KDF=FAST_KDF
    def tearDown(self):
        package.KDF=self.kdf
        shutil.rmtree(self.output,ignore_errors=True);self.isolated.stop()
    def staging_left(self):return [name for name in os.listdir(self.data_dir) if name.startswith(package.STAGING_PREFIX)]
    def build(self,mode=package.MODE_FOLDER,rows=None,export_context=None,caller=CALLER,**options):
        export_context=export_context or context()
        writer=package.PackageWriter(self.output,mode,**options)
        writer.begin(export_context)
        writer.write_rows(sample_rows() if rows is None else rows,export_context)
        writer.write_issues([contracts.Issue("near_duplicate",contracts.ISSUE_WARNING,"fake",(rid(1),),"knowledge/chunks.jsonl")])
        return writer.finalize(caller,export_context)
    def verify_checksums(self,folder):
        with open(os.path.join(folder,layout.CHECKSUMS_FILE),encoding="utf-8") as handle:lines=handle.read().splitlines()
        listed={}
        for line in lines:
            digest,path=line.split("  ",1);listed[path]=digest
            self.assertTrue(layout.is_safe_relative_path(path))
            self.assertEqual(digest,sha256_file(os.path.join(folder,*path.split("/"))),path)
        on_disk={os.path.relpath(os.path.join(top,name),folder).replace(os.sep,"/") for top,_,names in os.walk(folder) for name in names}
        self.assertEqual(on_disk-{layout.CHECKSUMS_FILE},set(listed))
        return listed
class FolderPackageTests(PackageTestCase):
    def test_layout_manifest_counts_and_checksums(self):
        result=self.build()
        folder=result["path"]
        self.assertEqual(os.path.join(self.output,"fake-lab-v1.2.0"),folder);self.assertFalse(result["encrypted"])
        top=sorted(os.listdir(folder))
        self.assertEqual(sorted([layout.README_FILE,layout.MANIFEST_FILE,layout.CHECKSUMS_FILE,"schemas","metadata","knowledge","training","evaluation","validation"]),top)
        for unselected in ("tools","vulnerabilities","methodology","evidence","reporting","utilities"):self.assertNotIn(unselected,top)
        listed=self.verify_checksums(folder)
        self.assertIn(layout.MANIFEST_FILE,listed)
        with open(os.path.join(folder,layout.MANIFEST_FILE),encoding="utf-8") as handle:manifest=json.load(handle)
        self.assertEqual(set(layout.MANIFEST_FIELDS),set(manifest))
        self.assertEqual(result["manifest_sha256"],listed[layout.MANIFEST_FILE])
        self.assertEqual(("loya-ai-dataset",1,"1.2.0"),(manifest["format"],manifest["format_version"],manifest["dataset_version"]))
        self.assertEqual({"source":40,"approved":30,"exported":12,"skipped":5,"quarantined":2,"duplicate":3},manifest["counts"])
        self.assertEqual({"train":8,"validation":1,"test":1},manifest["splits"]["by_profile"]["sft"]);self.assertEqual({"train":0.8,"validation":0.1,"test":0.1},manifest["splits"]["ratios"])
        self.assertEqual(42,manifest["split_seed"]);self.assertEqual("estimated",manifest["token_estimates"]["label"]);self.assertEqual(120,manifest["token_estimates"]["by_profile"]["sft"])
        self.assertEqual(["rag","sft","evaluation"],manifest["profiles"]);self.assertEqual(["user-content"],manifest["licenses"]);self.assertFalse(manifest["encrypted"])
        files={item["path"]:item for item in manifest["files"]}
        self.assertNotIn(layout.MANIFEST_FILE,files);self.assertNotIn(layout.CHECKSUMS_FILE,files);self.assertIn(layout.README_FILE,files)
        for path,item in files.items():self.assertEqual(listed[path],item["sha256"]);self.assertEqual(os.path.getsize(os.path.join(folder,*path.split("/"))),item["size_bytes"])
        self.assertEqual(8,files["training/sft/train.jsonl"]["rows"]);self.assertEqual("sft",files["training/sft/train.jsonl"]["profile"])
        self.assertEqual(sha256_file(os.path.join(schema_lite.SCHEMA_DIR,"record.schema.json")),files[layout.RECORD_SCHEMA_PATH]["sha256"])
        self.assertIn(layout.METADATA_FILES["licenses"],files);self.assertIn(layout.METADATA_FILES["sources"],files)
        with open(os.path.join(folder,"validation","validation_report.json"),encoding="utf-8") as handle:report=json.load(handle)
        self.assertTrue(report["passed"]);self.assertIn("not technical correctness",report["note"]);self.assertEqual(1,report["issues"]["by_code"]["near_duplicate"])
        with open(os.path.join(folder,layout.README_FILE),encoding="utf-8") as handle:readme=handle.read()
        self.assertIn("Fake Lab",readme);self.assertIn("not encrypted",readme);self.assertIn("estimates",readme);self.assertNotIn("\u2014",readme);self.assertNotIn("\u2013",readme)
        self.assertEqual([],self.staging_left())
    def test_file_contents_are_streamed_in_their_formats(self):
        folder=self.build()["path"]
        with open(os.path.join(folder,"training","sft","train.jsonl"),"rb") as handle:lines=handle.read().split(b"\n")
        self.assertEqual(9,len(lines));self.assertEqual(b"",lines[-1]);self.assertNotIn(b"\r",b"".join(lines))
        self.assertEqual("assistant",json.loads(lines[0])["messages"][1]["role"])
        with open(os.path.join(folder,"knowledge","documents","smb-signing.md"),"rb") as handle:self.assertEqual(b"# SMB signing\n\nTurn it on.\n",handle.read())
        with open(os.path.join(folder,"knowledge","index.json"),encoding="utf-8") as handle:self.assertEqual({"documents":[rid(1)]},json.load(handle))
    def test_existing_package_and_bad_versions_are_refused(self):
        self.build()
        with self.assertRaises(ValueError):package.PackageWriter(self.output).begin(context())
        with self.assertRaises(ValueError):package.PackageWriter(self.output).begin(context(dataset_version="1.2"))
        with self.assertRaises(ValueError):package.PackageWriter(self.output).begin(context(profile_ids=()))
        with self.assertRaises(ValueError):package.PackageWriter(self.output,"tarball")
        self.assertEqual([],self.staging_left())
    def test_manifest_inputs_are_checked(self):
        for caller in ({"bogus":1},{"counts":{"source":-1}},{"counts":{"kept":1}},{"licenses":["made-up"]}):
            writer=package.PackageWriter(self.output);writer.begin(context());writer.write_rows(sample_rows())
            with self.assertRaises(ValueError):writer.finalize(caller)
            self.assertEqual("aborted",writer.state);self.assertEqual([],self.staging_left());self.assertEqual([],os.listdir(self.output))
    def test_only_writes_selected_profiles(self):
        result=self.build(export_context=context(profile_ids=(profiles.SFT,)),rows=[sft(1,"train"),sft(2,"test")])
        self.assertEqual(sorted([layout.README_FILE,layout.MANIFEST_FILE,layout.CHECKSUMS_FILE,"schemas","metadata","training","validation"]),sorted(os.listdir(result["path"])))
    def test_utilities_are_copied_when_asked_and_present(self):
        source=tempfile.mkdtemp(prefix="loya_ai_utils_")
        try:
            with open(os.path.join(source,"validate_dataset.py"),"w",encoding="utf-8") as handle:handle.write("print('fake')\n")
            with mock.patch.object(package,"UTILITIES_SOURCE",source):
                result=self.build(export_context=context(options={"include_utilities":True}))
            self.assertTrue(os.path.isfile(os.path.join(result["path"],"utilities","validate_dataset.py")))
            self.verify_checksums(result["path"])
        finally:shutil.rmtree(source,ignore_errors=True)
    def test_issues_and_quarantine_files(self):
        writer=package.PackageWriter(self.output);export_context=context();writer.begin(export_context)
        writer.write_rows(sample_rows())
        writer.write_issues([contracts.Issue("cross_split_duplicate",contracts.ISSUE_ERROR,"fake leak",(rid(1),),"training/sft/{split}.jsonl")])
        writer.write_quarantine([{"record_id":rid(9),"reasons":["secret_detected"],"content":"fake secret text","stage":"secrets"}])
        result=writer.finalize({})
        folder=result["path"]
        with open(os.path.join(folder,"validation","quarantine.jsonl"),encoding="utf-8") as handle:entry=json.loads(handle.readline())
        self.assertEqual({"record_id":rid(9),"reasons":["secret_detected"],"stage":"secrets"},entry)
        with open(os.path.join(folder,"validation","validation_report.json"),encoding="utf-8") as handle:self.assertFalse(json.load(handle)["passed"])
        self.assertEqual(1,result["counts"]["quarantined"])
        writer=package.PackageWriter(self.output);writer.begin(context(dataset_version="2.0.0"))
        with self.assertRaises(ValueError):writer.write_quarantine([{"record_id":rid(9),"reasons":["Captured value here"]}])
        self.assertEqual("aborted",writer.state)
    def test_many_files_with_few_open_handles(self):
        rows=[contracts.OutputRow(profiles.RAG,f"knowledge/part{number%5}.jsonl","jsonl",{"n":number},(rid(number),)) for number in range(40)]
        rows+=[contracts.OutputRow(profiles.RAG,"knowledge/list.json","json",{"n":number},(rid(number),)) for number in range(3)]
        result=self.build(rows=rows,max_open_files=2,export_context=context(profile_ids=(profiles.RAG,)))
        self.verify_checksums(result["path"])
        with open(os.path.join(result["path"],"knowledge","part3.jsonl"),encoding="utf-8") as handle:self.assertEqual([3,8,13,18,23,28,33,38],[json.loads(line)["n"] for line in handle])
        with open(os.path.join(result["path"],"knowledge","list.json"),encoding="utf-8") as handle:self.assertEqual([{"n":0},{"n":1},{"n":2}],json.load(handle))
    def test_quality_and_splits_feed_the_package(self):
        from Cores.Services.ai_futures.converters.evaluation import EvaluationConverter
        from Cores.Services.ai_futures.quality.leakage import LeakageCheck
        from Cores.Services.ai_futures.quality.splits import GroupedSplitter
        from Cores.Services.ai_futures.quality.validate import SchemaCheck
        finding=models.Record(id=models.stable_id("finding","db:ReportFindings","r/f"),record_type="finding",title="Fake finding",content="Fake description of a weak setting.",source=models.source_info("db:ReportFindings","r/f",{"x":1}),severity="low",assessment="suspected",review_status=models.REVIEW_APPROVED).finalized()
        export_context=context()
        rows=[contracts.OutputRow(profiles.SFT,"training/sft/{split}.jsonl","jsonl",{"messages":[{"role":"user","content":f"Fake question {number}"},{"role":"assistant","content":f"Fake answer {number}"}]},(rid(number),),f"g{number}") for number in range(30)]
        rows+=list(EvaluationConverter().convert(finding,export_context))
        splitter=GroupedSplitter();splitter.assign(rows,export_context)
        issues=list(SchemaCheck().check(rows,export_context))+list(LeakageCheck().check(rows,export_context))
        writer=package.PackageWriter(self.output);writer.begin(export_context);writer.write_rows(rows,export_context);writer.write_issues(issues)
        result=writer.finalize({"counts":{"source":31,"approved":31}},export_context)
        self.verify_checksums(result["path"])
        self.assertEqual(30,sum(result["manifest"]["splits"]["by_profile"]["sft"].values()))
        self.assertEqual(31,result["counts"]["exported"])
        self.assertTrue(os.path.isfile(os.path.join(result["path"],"evaluation","benchmark.jsonl")))
    def test_sweep_stale_staging(self):
        os.makedirs(os.path.join(self.data_dir,package.STAGING_PREFIX+"crashed"))
        os.makedirs(os.path.join(self.data_dir,"keep_me"))
        self.assertEqual(1,package.sweep_stale_staging());self.assertEqual([],self.staging_left());self.assertTrue(os.path.isdir(os.path.join(self.data_dir,"keep_me")))
class UnsafePathTests(PackageTestCase):
    def test_unsafe_rows_are_refused_and_cleaned_up(self):
        bad_paths=[("knowledge/../../escape.jsonl",profiles.RAG),("../escape.jsonl",profiles.RAG),("/knowledge/a.jsonl",profiles.RAG),("C:/knowledge/a.jsonl",profiles.RAG),("knowledge\\a.jsonl",profiles.RAG),("manifest.json",profiles.RAG),("README.md",profiles.RAG),("schemas/record.schema.json",profiles.RAG),("validation/issues.jsonl",profiles.COMPLETE),("tools/tools.jsonl",profiles.RAG),("tools/tools.jsonl",profiles.TOOL),("knowledge/a.json",profiles.RAG),("training/sft/{split}.jsonl",profiles.SFT)]
        for path,profile_id in bad_paths:
            writer=package.PackageWriter(self.output);writer.begin(context())
            file_format="json" if path.endswith(".json") else "jsonl"
            if path=="knowledge/a.json":file_format="jsonl"
            if path=="README.md":file_format="md"
            with self.assertRaises(ValueError,msg=path):writer.write_rows([contracts.OutputRow(profile_id,path,file_format,{"x":1},(rid(1),))])
            self.assertEqual("aborted",writer.state,path);self.assertEqual([],self.staging_left(),path)
        self.assertEqual([],os.listdir(self.output))
    def test_writers_check_paths_themselves(self):
        root=tempfile.mkdtemp(prefix="loya_ai_stage_")
        try:
            for path in ("../x.jsonl","knowledge/../x.jsonl","/x.jsonl","nowhere/x.jsonl",""):
                with self.assertRaises(ValueError):JsonlWriter().open(root,path)
            with self.assertRaises(ValueError):JsonlWriter().open(root,"knowledge/x.json")
            handle=JsonlWriter().open(root,"knowledge/x.jsonl")
            JsonlWriter().close(handle)
            with self.assertRaises(FileExistsError):JsonlWriter().open(root,"knowledge/x.jsonl")
        finally:shutil.rmtree(root,ignore_errors=True)
class ZipAndEncryptionTests(PackageTestCase):
    def test_zip_package(self):
        result=self.build(package.MODE_ZIP)
        self.assertTrue(result["path"].endswith("fake-lab-v1.2.0.zip"));self.assertTrue(zipfile.is_zipfile(result["path"]))
        self.assertEqual(["fake-lab-v1.2.0.zip"],os.listdir(self.output))
        extracted=tempfile.mkdtemp(prefix="loya_ai_unzip_")
        try:
            with zipfile.ZipFile(result["path"]) as archive:
                names=archive.namelist();self.assertEqual([layout.README_FILE,layout.MANIFEST_FILE,layout.CHECKSUMS_FILE],names[:3])
                self.assertTrue(all(layout.is_safe_relative_path(name) for name in names))
                archive.extractall(extracted)
            self.verify_checksums(extracted)
        finally:shutil.rmtree(extracted,ignore_errors=True)
        self.assertEqual([],self.staging_left())
    def test_encrypted_package_round_trip(self):
        result=self.build(package.MODE_ENCRYPTED,password=PASSWORD)
        path=result["path"]
        self.assertTrue(path.endswith(".loyaai"));self.assertTrue(result["encrypted"])
        self.assertTrue(loyabak.is_loyabak(path));self.assertFalse(zipfile.is_zipfile(path))
        with open(path,"rb") as handle:raw=handle.read()
        self.assertNotIn(b"Question 1",raw);self.assertNotIn(b"Fake Lab",raw)
        header=loyabak.read_header(path)
        self.assertEqual(("ai-dataset","password","loya-ai-dataset"),(header["kind"],header["protect"],header["format"]))
        with self.assertRaises(crypto_store.WrongPin):loyabak.unwrap(path,"wrong-password-123")
        data_key=loyabak.unwrap(path,PASSWORD)
        plain=os.path.join(self.data_dir,"opened.zip")
        loyabak.decrypt_to(path,plain,data_key)
        extracted=tempfile.mkdtemp(prefix="loya_ai_unzip_")
        try:
            with zipfile.ZipFile(plain) as archive:archive.extractall(extracted)
            self.verify_checksums(extracted)
            with open(os.path.join(extracted,layout.MANIFEST_FILE),encoding="utf-8") as handle:manifest=json.load(handle)
            self.assertTrue(manifest["encrypted"])
            with open(os.path.join(extracted,layout.README_FILE),encoding="utf-8") as handle:self.assertIn("encrypted LOYA package",handle.read())
        finally:shutil.rmtree(extracted,ignore_errors=True)
        self.assertEqual([],self.staging_left());self.assertEqual(["fake-lab-v1.2.0.loyaai"],os.listdir(self.output))
    def test_encrypted_package_needs_a_real_password(self):
        for password in (None,"","short"):
            with self.assertRaises(ValueError):package.PackageWriter(self.output,package.MODE_ENCRYPTED,password=password).begin(context())
        self.assertEqual([],self.staging_left())
class PinTests(PackageTestCase):
    def test_plain_exports_need_the_pin_when_encryption_at_rest_is_on(self):
        with mock.patch.object(common_db,"encryption_configured",return_value=True),mock.patch.object(security_service,"verify_pin",side_effect=lambda pin:pin=="246810"),mock.patch.object(security_service,"log_audit_event") as audit:
            for mode in (package.MODE_FOLDER,package.MODE_ZIP):
                with self.assertRaises(ValueError) as caught:package.PackageWriter(self.output,mode).begin(context())
                self.assertIn("LOYA password",str(caught.exception))
                with self.assertRaises(ValueError):package.PackageWriter(self.output,mode,pin="000000").begin(context())
            self.assertEqual([],self.staging_left());self.assertEqual([],os.listdir(self.output))
            result=self.build(package.MODE_ZIP,pin="246810")
            self.assertTrue(os.path.isfile(result["path"]))
            self.assertTrue(any(call.args[0]=="plain_export" and call.args[2] for call in audit.call_args_list))
            with mock.patch.object(security_service,"plain_export_allowed") as check:
                self.build(package.MODE_ENCRYPTED,password=PASSWORD,export_context=context(dataset_version="1.2.1"))
                check.assert_not_called()
    def test_plain_exports_need_no_pin_when_encryption_is_off(self):
        with mock.patch.object(security_service,"plain_export_allowed",wraps=security_service.plain_export_allowed) as check:
            self.build()
            check.assert_called_once_with(None,package.PLAIN_EXPORT_WHAT)
class FailureCleanupTests(PackageTestCase):
    def test_crash_in_the_middle_of_writing(self):
        original=JsonlWriter.write
        calls={"count":0}
        def crashing(writer,handle,payload):
            calls["count"]+=1
            if calls["count"]==5:raise OSError("simulated disk failure")
            return original(writer,handle,payload)
        writer=package.PackageWriter(self.output);writer.begin(context())
        self.assertEqual(1,len(self.staging_left()))
        with mock.patch.object(JsonlWriter,"write",crashing):
            with self.assertRaises(OSError):writer.write_rows(sample_rows())
        self.assertEqual("aborted",writer.state);self.assertEqual([],self.staging_left());self.assertEqual([],os.listdir(self.output))
        writer.abort()
        with self.assertRaises(ValueError):writer.write_rows(sample_rows())
    def test_crash_while_building_the_zip(self):
        original=zipfile.ZipFile.write
        calls={"count":0}
        def crashing(archive,*arguments,**options):
            calls["count"]+=1
            if calls["count"]==4:raise OSError("simulated crash")
            return original(archive,*arguments,**options)
        for mode,options in ((package.MODE_ZIP,{}),(package.MODE_ENCRYPTED,{"password":PASSWORD})):
            calls["count"]=0
            writer=package.PackageWriter(self.output,mode,**options);writer.begin(context());writer.write_rows(sample_rows())
            with mock.patch.object(zipfile.ZipFile,"write",crashing):
                with self.assertRaises(OSError):writer.finalize(CALLER)
            self.assertEqual([],self.staging_left(),mode);self.assertEqual([],os.listdir(self.output),mode)
    def test_folder_move_failure_leaves_nothing(self):
        writer=package.PackageWriter(self.output);writer.begin(context());writer.write_rows(sample_rows())
        with mock.patch.object(package.os,"replace",side_effect=OSError("cross device")),mock.patch.object(package.shutil,"copytree",side_effect=lambda source,target:(os.makedirs(os.path.join(target,"knowledge")),open(os.path.join(target,"half.txt"),"w").close(),(_ for _ in ()).throw(OSError("disk full")))):
            with self.assertRaises(OSError):writer.finalize(CALLER)
        self.assertEqual([],self.staging_left());self.assertEqual([],os.listdir(self.output))
    def test_cross_volume_folder_copy(self):
        writer=package.PackageWriter(self.output);writer.begin(context());writer.write_rows(sample_rows())
        real_replace=os.replace
        def replace(source,target):
            if os.path.dirname(os.path.abspath(source))!=os.path.dirname(os.path.abspath(target)):raise OSError("cross device")
            return real_replace(source,target)
        with mock.patch.object(package.os,"replace",side_effect=replace):result=writer.finalize(CALLER)
        self.verify_checksums(result["path"]);self.assertEqual(["fake-lab-v1.2.0"],os.listdir(self.output))
    def test_cancel_and_lock_stop_the_package(self):
        export_context=context()
        writer=package.PackageWriter(self.output);writer.begin(export_context)
        export_context.cancel()
        with self.assertRaises(contracts.ExportCancelled):writer.write_rows(sample_rows(),export_context)
        self.assertEqual([],self.staging_left())
        locked=context(is_locked=lambda:True)
        writer=package.PackageWriter(self.output);writer.begin(locked)
        with self.assertRaises(contracts.ExportLocked):writer.write_rows(sample_rows(),locked)
        self.assertEqual([],self.staging_left());self.assertEqual([],os.listdir(self.output))
class FormatWriterTests(unittest.TestCase):
    def setUp(self):self.root=tempfile.mkdtemp(prefix="loya_ai_stage_")
    def tearDown(self):shutil.rmtree(self.root,ignore_errors=True)
    def write(self,writer,path,payloads):
        handle=writer.open(self.root,path)
        try:
            for payload in payloads:writer.write(handle,payload)
            entry=writer.close(handle)
        except BaseException:
            handle.discard()
            raise
        full=os.path.join(self.root,*path.split("/"))
        self.assertEqual(sha256_file(full),entry.sha256);self.assertEqual(os.path.getsize(full),entry.size_bytes);self.assertEqual(len(payloads),entry.rows)
        with open(full,"rb") as stream:return stream.read()
    def test_jsonl_json_markdown_and_text(self):
        self.assertEqual(b'{"a":1,"b":"caf\xc3\xa9"}\n{"a":2}\n',self.write(JsonlWriter(),"knowledge/a.jsonl",[{"a":1,"b":"cafe\u0301"},{"a":2}]))
        self.assertEqual({"one":1},json.loads(self.write(JsonWriter(),"knowledge/one.json",[{"one":1}])))
        self.assertEqual([1,{"x":[2]},"three"],json.loads(self.write(JsonWriter(),"knowledge/many.json",[1,{"x":[2]},"three"])))
        self.assertEqual(b"# A\n\n# B\n",self.write(MarkdownWriter(),"knowledge/a.md",["# A\r\n","# B"]))
        self.assertEqual(b"one\n\ntwo\n",self.write(TextWriter(),"training/cpt/corpus.txt",["one","two\n\n"]))
        with self.assertRaises(ValueError):self.write(JsonlWriter(),"knowledge/bad.jsonl",[{"x":float("nan")}])
        with self.assertRaises(ValueError):self.write(TextWriter(),"knowledge/bad.txt",[{"not":"text"}])
    def test_optional_formats_without_their_library(self):
        with mock.patch.dict(sys.modules,{"pyarrow":None,"pyarrow.parquet":None}):
            with self.assertRaises(ValueError) as caught:ParquetWriter().open(self.root,"training/cpt/train.parquet")
            self.assertIn("pyarrow",str(caught.exception))
        with mock.patch.dict(sys.modules,{"yaml":None}):
            with self.assertRaises(ValueError) as caught:YamlWriter().open(self.root,"methodology/workflows/a.yaml")
            self.assertIn("PyYAML",str(caught.exception))
        self.assertFalse(os.path.exists(os.path.join(self.root,"training")));self.assertFalse(os.path.exists(os.path.join(self.root,"methodology")))
    def test_optional_formats_with_their_library(self):
        with mock.patch.dict(sys.modules,fake_pyarrow()):
            data=self.write(ParquetWriter(),"training/cpt/train.parquet",[{"text":"a","n":1,"meta":{"k":"v"}},{"text":"b","n":2,"meta":None}])
        self.assertTrue(data.startswith(b"PAR1") and data.endswith(b"PAR1"))
        lines=data[4:-4].split(b"\n")
        self.assertEqual([["text","string"],["n","int64"],["meta","string"]],json.loads(lines[0]))
        self.assertEqual({"text":"a","n":1,"meta":'{"k":"v"}'},json.loads(lines[1]))
        with mock.patch.dict(sys.modules,fake_pyarrow()),mock.patch.object(parquet_writer,"BATCH_ROWS",1):
            writer=ParquetWriter();handle=writer.open(self.root,"training/cpt/other.parquet");writer.write(handle,{"a":1})
            with self.assertRaises(ValueError):writer.write(handle,{"b":2})
            handle.discard()
        with mock.patch.dict(sys.modules,fake_yaml()):
            data=self.write(YamlWriter(),"methodology/workflows/a.yaml",[{"name":"one"},{"name":"two"}])
        self.assertEqual(b'{"name": "one"}\n---\n{"name": "two"}\n',data)
    @unittest.skipUnless(importlib.util.find_spec("pyarrow"),"pyarrow is not installed")
    def test_real_parquet_round_trip(self):
        import pyarrow.parquet as parquet
        self.write(ParquetWriter(),"training/cpt/train.parquet",[{"text":"a","n":1},{"text":"b","n":None}])
        self.assertEqual([{"text":"a","n":1},{"text":"b","n":None}],parquet.read_table(os.path.join(self.root,"training","cpt","train.parquet")).to_pylist())
    @unittest.skipUnless(importlib.util.find_spec("yaml"),"PyYAML is not installed")
    def test_real_yaml_round_trip(self):
        import yaml
        data=self.write(YamlWriter(),"methodology/workflows/a.yaml",[{"name":"one","steps":["a","b"]}])
        self.assertEqual({"name":"one","steps":["a","b"]},yaml.safe_load(data))
    def test_component_paths_resolve(self):
        for file_format in layout.FILE_FORMATS:self.assertIsNotNone(contracts.writer_class(file_format),file_format)
        self.assertIs(package.PackageWriter,profiles.load_component(contracts.PACKAGE_WRITER))
if __name__=="__main__":unittest.main()
