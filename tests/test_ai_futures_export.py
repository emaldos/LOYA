import json,os,shutil,subprocess,sys,tempfile,threading,time,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from test_ai_futures_adapters import ATTACK_FIXTURE,FAST_KDF,FORBIDDEN,PIN,seed
from Cores import common_db,crypto_store,hidden_process,loyabak
from Cores.Services import attack_index,cve_index
from Cores.Services import security_service as security
from Cores.Services.ai_futures import contracts,jobs,layout,models,profiles,registry,service
from Cores.Services.ai_futures.writers import package
VALIDATOR=os.path.join(ROOT,"tools","ai_futures","validate_dataset.py")
PASSWORD="fake-test-dataset-password"
EXTRA_FORBIDDEN=("Fake Author","fake@example.com","sess-fake","fake-job","/home/fake","fake-client","fake-watch","fake-provider","Fake Client Corp")
ALL_SOURCES=tuple(item["key"] for item in service.catalog()["sources"])
def full_config(folder,**changes):
    value={"sources":list(ALL_SOURCES)+[child.key for key in ALL_SOURCES for child in registry.children_of(key) if child.readable],"include_review":True,"profiles":["complete"],"output":{"mode":"folder","folder":folder}}
    value.update(changes)
    return value
def read_jsonl(*parts):
    with open(os.path.join(*parts),encoding="utf-8") as handle:return [json.loads(line) for line in handle if line.strip()]
def read_json(*parts):
    with open(os.path.join(*parts),encoding="utf-8") as handle:return json.load(handle)
def run_validator(path):
    completed=subprocess.run([hidden_process.console_python(sys.executable),"-I",VALIDATOR,path,"--json","--max-issues","0"],capture_output=True,text=True,encoding="utf-8",timeout=300,creationflags=hidden_process.hidden_process_flags(),cwd=os.path.dirname(path))
    return completed.returncode,json.loads(completed.stdout) if completed.stdout.strip().startswith("{") else completed.stdout+completed.stderr
def package_bytes(path):
    if os.path.isdir(path):
        for folder,_folders,files in os.walk(path):
            for name in files:
                with open(os.path.join(folder,name),"rb") as handle:yield os.path.relpath(os.path.join(folder,name),path),handle.read()
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():yield name,archive.read(name)
    else:
        with open(path,"rb") as handle:yield os.path.basename(path),handle.read()
def staging_left(data_dir):return [name for name in os.listdir(data_dir) if name.startswith(package.STAGING_PREFIX)]
class ExportCase(unittest.TestCase):
    encrypted=False
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        self.kdf=security._KDF;security._KDF=FAST_KDF
        security.clear_session_pin();common_db.set_locked(False)
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        if self.encrypted:
            done,message=security.set_encryption(True,new_pin=PIN)
            self.assertTrue(done,message)
        attack_path=os.path.join(self.dir,"attack-fixture.json")
        with open(attack_path,"w",encoding="utf-8") as handle:json.dump(ATTACK_FIXTURE,handle)
        self.attack_patch=mock.patch.object(attack_index,"INDEX_PATH",attack_path);self.attack_patch.start()
        seed(self.dir)
        self.output=tempfile.mkdtemp(prefix="loya_test_output_")
        self.pin=PIN if self.encrypted else None
    def tearDown(self):
        self.attack_patch.stop()
        for job in list(jobs.MANAGER.jobs.values()):
            if job.thread is not None:job.thread.join(30)
        jobs.MANAGER.jobs.clear()
        service.forget_session_keys()
        security.clear_session_pin();common_db.set_locked(False)
        security._KDF=self.kdf
        shutil.rmtree(self.output,ignore_errors=True)
        self.isolated.stop()
    def approve_everything(self,config):
        for key in ALL_SOURCES:
            if registry.decision(key).classification==registry.ELIGIBLE:service.approve_source(config,key)
        queue=service.review_queue(config,limit=200)
        if queue["items"]:service.decide(config,[item["id"] for item in queue["items"]],models.REVIEW_APPROVED)
        self.assertEqual(0,service.review_queue(config,limit=200)["total"])
    def assert_no_leaks(self,path,extra=()):
        key=service._session_keys.get("adhoc")
        secrets_to_find=[value.encode("utf-8") for value in FORBIDDEN+EXTRA_FORBIDDEN+tuple(extra)]
        if key is not None:secrets_to_find+=[bytes(key).hex().encode("ascii"),bytes(key)]
        checked=0
        for name,data in package_bytes(path):
            checked+=1
            lowered=data.lower()
            for value in secrets_to_find:self.assertNotIn(value.lower(),lowered,f"{value!r} leaked into {name}")
            self.assertNotIn(b"Note_LOYA_V1",data,name);self.assertNotIn(b"SQLite format 3",data,name)
            if not name.endswith(layout.PACKAGE_ENCRYPTED_EXTENSION):self.assertNotIn(chr(0x2014).encode("utf-8"),data,name);self.assertNotIn(chr(0x2013).encode("utf-8"),data,name)
        self.assertGreater(checked,0)
    def assert_valid(self,path):
        code,report=run_validator(path)
        self.assertEqual(0,code,report if isinstance(report,str) else report["issues"][:10])
        self.assertTrue(report["valid"]);self.assertEqual([],report["issues"])
        return report
    def export(self,config,**keywords):
        return service.export(config,pin=self.pin,**keywords)
class PlainExportTests(ExportCase):
    def test_every_profile_writes_a_valid_package_without_leaks(self):
        config=full_config(self.output)
        self.approve_everything(config)
        rows={}
        for profile_id in profiles.PROFILE_IDS:
            with self.subTest(profile_id):
                result=self.export(dict(config,profiles=[profile_id],dataset_name="Fake "+profile_id))
                self.assertEqual(os.path.join(os.path.realpath(self.output),f"fake-{profile_id}-v1.0.0"),result["path"])
                self.assertTrue(result["validation"]["valid"],result["validation"]["issues"])
                self.assert_valid(result["path"])
                self.assert_no_leaks(result["path"])
                manifest=read_json(result["path"],layout.MANIFEST_FILE)
                self.assertEqual(profiles.expand([profile_id]),tuple(manifest["profiles"]))
                self.assertEqual(result["counts"],manifest["counts"])
                rows[profile_id]=sum(item["rows"] for item in manifest["files"] if item["profile"] in profiles.expand([profile_id]))
                self.assertTrue(os.path.isfile(os.path.join(result["path"],"schemas","record.schema.json")))
                self.assertFalse(os.path.exists(os.path.join(result["path"],layout.UTILITIES_DIR)))
                self.assertEqual([],staging_left(self.dir))
        for profile_id in ("rag","sft","cpt","tool","evidence","methodology","vulnerability","reporting","evaluation","complete"):self.assertGreater(rows[profile_id],0,profile_id)
    def test_complete_package_counts_metadata_schemas_and_validation_files(self):
        config=full_config(self.output,dataset_name="Fake Complete",dataset_version="1.2.3",options={"cve_scope":"all","sft":{"frameworks":["sharegpt","alpaca"]},"cpt":{"frameworks":["text_only"]}})
        self.approve_everything(config)
        result=self.export(config)
        path=result["path"]
        self.assert_valid(path);self.assert_no_leaks(path)
        with open(os.path.join(path,layout.MANIFEST_FILE),encoding="utf-8") as handle:manifest=json.load(handle)
        entries={item["path"]:item for item in manifest["files"]}
        for name in ("metadata/provenance.jsonl","metadata/relationships.jsonl","metadata/taxonomy.json","metadata/sources.json","metadata/licenses.json","validation/issues.jsonl","validation/validation_report.json","validation/statistics.json","schemas/rag.document.schema.json","schemas/rag.chunk.schema.json","schemas/sft.example.schema.json","schemas/cpt.text.schema.json","schemas/dpo.pair.schema.json","training/sft/sharegpt/train.jsonl"):self.assertIn(name,entries)
        self.assertEqual("schemas/rag.chunk.schema.json",entries["knowledge/chunks.jsonl"]["schema"])
        self.assertEqual("schemas/sft.example.schema.json",entries["training/sft/train.jsonl"]["schema"])
        self.assertNotIn("schema",entries["training/sft/sharegpt/train.jsonl"])
        counts=manifest["counts"]
        self.assertEqual(counts["source"],counts["approved"]+counts["skipped"]+counts["quarantined"])
        self.assertGreater(counts["exported"],0);self.assertLessEqual(counts["exported"],counts["approved"])
        keys=[item["key"] for item in manifest["sources"]]
        self.assertIn("db:Notes",keys);self.assertNotIn("db:TargetLoot",keys)
        self.assertTrue(set(manifest["licenses"])<=set(registry.LICENSES));self.assertIn("mitre-attack",manifest["licenses"])
        provenance=read_jsonl(path,"metadata","provenance.jsonl")
        self.assertEqual(counts["approved"],len(provenance))
        self.assertTrue(all(models.is_record_id(item["record_id"]) and item["source_key"] in registry.BY_KEY for item in provenance))
        issues=read_jsonl(path,"validation","issues.jsonl")
        codes={item["code"] for item in issues}
        self.assertTrue(any(code.startswith("source_skipped_") for code in codes),codes)
        self.assertTrue(all(contracts.Issue(item["code"],item["severity"],item["message"]) for item in issues))
        report=read_json(path,"validation","validation_report.json")
        self.assertEqual(len(issues),report["issues"]["total"])
        relationships=read_jsonl(path,"metadata","relationships.jsonl")
        targets=[item["target"] for item in relationships if item["type"]=="tied_to_target"]
        self.assertTrue(targets and all(item.startswith("target:t-") for item in targets))
    def test_zip_package_with_utilities(self):
        config=full_config(self.output,profiles=["rag","evaluation","sft"],include_utilities=True,output={"mode":"zip","folder":self.output})
        self.approve_everything(config)
        result=self.export(config)
        self.assertTrue(result["path"].endswith(".zip"));self.assertTrue(zipfile.is_zipfile(result["path"]))
        with zipfile.ZipFile(result["path"]) as archive:names=set(archive.namelist())
        for name in package.UTILITY_FILES:self.assertIn("utilities/"+name,names)
        self.assertEqual(["loya-dataset-v1.0.0.zip"],os.listdir(self.output))
        self.assert_valid(result["path"]);self.assert_no_leaks(result["path"])
        report=service.validate_package(result["path"])
        self.assertTrue(report["valid"]);self.assertEqual(0,report["exit_code"])
    def test_split_assignments_follow_scenarios_across_profiles(self):
        config=full_config(self.output,profiles=["sft","cpt","dpo","evaluation","rag"])
        self.approve_everything(config)
        result=self.export(config)
        seen={}
        for folder,_folders,files in os.walk(os.path.join(result["path"],"training")):
            for name in files:
                if not name.endswith(".jsonl"):continue
                split=name.split(".",1)[0]
                for row in read_jsonl(folder,name):
                    record_id=(row.get("metadata") or {}).get("source_record_id")
                    if record_id:seen.setdefault(record_id,set()).add(split)
        self.assertTrue(seen)
        self.assertTrue(all(len(splits)==1 for splits in seen.values()),seen)
        benchmark=read_jsonl(result["path"],"evaluation","benchmark.jsonl") if os.path.exists(os.path.join(result["path"],"evaluation","benchmark.jsonl")) else []
        benchmark_ids={record_id for row in benchmark for record_id in (row.get("source_record_ids") or (row.get("metadata") or {}).get("source_record_ids") or [])}
        self.assertFalse(benchmark_ids&set(seen))
    def test_preview_is_sanitized_and_bounded(self):
        config=full_config(self.output)
        report=service.preview(config,5)
        self.assertGreater(report["sampled"],0)
        self.assertLessEqual(max(sum(1 for item in report["records"] if item["source_key"]==key) for key in ALL_SOURCES),5)
        text=json.dumps(report,ensure_ascii=False)
        for value in FORBIDDEN+EXTRA_FORBIDDEN:self.assertNotIn(value,text)
        for item in report["records"]:
            if item["decision"]!=contracts.ACCEPT:
                self.assertNotIn("title",item);self.assertNotIn("excerpt",item)
            else:self.assertLessEqual(len(item["excerpt"]),service.EXCERPT_CHARS)
        self.assertIn("db:Notes",report["estimates"])
        self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
    def test_review_decisions_gate_the_export(self):
        config=full_config(self.output,sources=["db:Notes","db:NoteTargets","db:ReportFindings","db:ReportTargets","db:ReportFindingTargets"],profiles=["evidence","rag"])
        queue=service.review_queue(config,limit=50)
        self.assertTrue(queue["items"]);self.assertEqual(queue["total"],len(queue["items"]))
        finding=[item for item in queue["items"] if item["record_type"]=="finding"][0]
        self.assertEqual({"updated":1,"missing":[],"refused":0,"truncated":False},service.decide(config,[finding["id"]],models.REVIEW_REJECTED))
        self.assertEqual(1,service.review_counts()["rejected"])
        result=self.export(dict(config,dataset_version="1.0.1"))
        self.assertEqual(0,result["counts"]["approved"]);self.assertEqual(0,result["counts"]["exported"])
        self.assertTrue(result["validation"]["valid"])
        with self.assertRaises(ValueError):service.approve_source(config,"db:ReportFindings")
        self.assertGreater(service.approve_source(config,"db:Notes")["approved"],0)
        self.assertEqual(1,service.decide(config,[finding["id"]],models.REVIEW_APPROVED)["updated"])
        result=self.export(dict(config,dataset_version="1.0.2"))
        self.assertGreaterEqual(result["counts"]["approved"],6)
        with open(os.path.join(result["path"],"evidence","evidence.jsonl"),encoding="utf-8") as handle:self.assertIn(finding["id"],handle.read())
        self.assert_valid(result["path"]);self.assert_no_leaks(result["path"])
        self.assertGreater(service.forget_reviews("adhoc")["forgotten"],0)
        self.assertEqual(0,sum(service.review_counts().values()))
    def test_target_observation_ids_stay_stable_inside_one_session(self):
        config=full_config(self.output,sources=["derived:Targets.json#services","derived:Profiles/*/Targets.json#services"],profiles=["evidence"])
        first=service.review_queue(config)["items"];second=service.review_queue(config)["items"]
        self.assertTrue(first)
        self.assertEqual([item["id"] for item in first],[item["id"] for item in second])
        self.assertEqual(len(first),service.decide(config,[item["id"] for item in first],models.REVIEW_APPROVED)["updated"])
        result=self.export(config)
        self.assertEqual(len(first),result["counts"]["approved"])
        jobs.on_app_lock()
        self.assertEqual({},service._session_keys)
        self.assertNotEqual({item["id"] for item in first},{item["id"] for item in service.review_queue(config)["items"]})
    def test_existing_package_and_bad_folders_fail_before_any_work(self):
        config=full_config(self.output,profiles=["rag"])
        os.makedirs(os.path.join(self.output,"loya-dataset-v1.0.0"))
        with self.assertRaises(ValueError) as caught:self.export(config)
        self.assertIn("already exists",str(caught.exception))
        self.assertEqual([],staging_left(self.dir))
        with self.assertRaises(ValueError):service.export(dict(config,output={"mode":"folder","folder":os.path.join(self.dir,"inside")}))
    def test_converter_error_cleans_up_and_hides_details(self):
        config=full_config(self.output,profiles=["rag","tool"])
        self.approve_everything(config)
        from Cores.Services.ai_futures.converters import tool
        with mock.patch.object(tool.ToolConverter,"convert",side_effect=RuntimeError("fake-target-web01.example.com exploded")):
            snapshot=jobs.start(config,wait=True)
        snapshot=jobs.poll(snapshot["job_id"])
        self.assertEqual(jobs.FAILED,snapshot["state"]);self.assertNotIn("fake-target",snapshot["message"]);self.assertIn("RuntimeError",snapshot["message"])
        self.assertIsNone(snapshot["result"])
        self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
    def test_row_and_memory_limits_stop_the_export_cleanly(self):
        config=full_config(self.output,profiles=["rag"])
        self.approve_everything(config)
        for limits,word in (({"max_rows":5},"rows"),({"max_records":3},"records"),({"max_memory_mb":16},"memory")):
            with self.subTest(limits):
                if word=="memory":
                    with mock.patch.object(service.ExportRun,"row_bytes",return_value=17*1024*1024):
                        snapshot=jobs.start(dict(config,limits=limits),wait=True)
                else:snapshot=jobs.start(dict(config,limits=limits),wait=True)
                self.assertEqual(jobs.FAILED,snapshot["state"] if snapshot["state"] in jobs.FINISHED_STATES else jobs.poll(snapshot["job_id"])["state"])
                self.assertIn(word,jobs.poll(snapshot["job_id"])["message"])
                self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
    def test_job_runs_off_the_calling_thread_and_can_be_cancelled(self):
        config=full_config(self.output,profiles=["rag","tool","vulnerability"])
        self.approve_everything(config)
        reached=threading.Event();release=threading.Event();captured={}
        original=service.ExportRun.write
        def gated(run):
            captured["run"]=run;captured["key"]=run.context.pseudonym_key;captured["thread"]=threading.current_thread()
            reached.set();release.wait(30)
            return original(run)
        with mock.patch.object(service.ExportRun,"write",gated):
            started=time.monotonic()
            snapshot=jobs.start(config)
            self.assertLess(time.monotonic()-started,10)
            self.assertIn(snapshot["state"],(jobs.STARTING,jobs.RUNNING))
            self.assertTrue(reached.wait(60))
            self.assertIsNot(threading.current_thread(),captured["thread"])
            self.assertTrue(jobs.poll()["active"])
            with self.assertRaises(ValueError):jobs.start(dict(config,dataset_version="9.9.9"))
            self.assertTrue(jobs.cancel()["cancelled"])
            self.assertEqual(jobs.CANCELLING,jobs.poll()["state"])
            release.set()
            final=jobs.wait(snapshot["job_id"],60)
        self.assertEqual(jobs.CANCELLED,final["state"]);self.assertFalse(final["active"])
        self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
        self.assertEqual(b"",captured["run"].context.pseudonym_key);self.assertEqual(bytes(len(captured["key"])),bytes(captured["key"]))
        self.assertEqual([],captured["run"].held)
        self.assertIsNone(captured["run"].restricted._loaded)
    def test_listeners_get_a_summary_without_secrets(self):
        config=full_config(self.output,profiles=["sft"])
        self.approve_everything(config)
        received=[]
        jobs.add_listener(received.append)
        try:jobs.start(config,wait=True)
        finally:jobs.remove_listener(received.append)
        self.assertEqual(1,len(received))
        summary=received[0]
        self.assertEqual(jobs.DONE,summary["state"]);self.assertTrue(summary["split_assignments"])
        self.assertTrue(set(summary["split_assignments"].values())<=set(layout.SPLITS))
        self.assertTrue(summary["result"]["validation"]["valid"])
        text=json.dumps(summary)
        for value in FORBIDDEN:self.assertNotIn(value,text)
        self.assertNotIn("pseudonym",text)
class EncryptedExportTests(ExportCase):
    encrypted=True
    def test_readable_copies_need_the_pin_and_encrypted_packages_need_a_password(self):
        config=full_config(self.output,profiles=["rag","vulnerability","evidence"])
        self.approve_everything(config)
        self.assertTrue(service.validate_config(config)["needs_pin"])
        for pin in (None,"000000"):
            with self.subTest(pin=pin):
                with self.assertRaises(ValueError):service.export(config,pin=pin)
                self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
        events=[item for item in security.list_audit_events(50) if item.get("event")=="plain_export" or item.get("kind")=="plain_export" or "plain_export" in json.dumps(item)]
        self.assertTrue(events)
        result=service.export(config,pin=PIN)
        self.assert_valid(result["path"]);self.assert_no_leaks(result["path"])
        encrypted=dict(config,dataset_version="1.0.1",output={"mode":"encrypted","folder":self.output})
        for password in (None,"short"):
            with self.assertRaises(ValueError):service.export(encrypted,password=password)
        result=service.export(encrypted,password=PASSWORD)
        self.assertTrue(result["encrypted"]);self.assertIsNone(result["validation"])
        self.assertTrue(result["path"].endswith(layout.PACKAGE_ENCRYPTED_EXTENSION));self.assertTrue(loyabak.is_loyabak(result["path"]))
        self.assert_no_leaks(result["path"],("knowledge/documents","manifest.json"))
        data_key=loyabak.unwrap(result["path"],PASSWORD)
        plain=os.path.join(self.output,"decrypted.zip")
        try:loyabak.decrypt_to(result["path"],plain,data_key)
        finally:data_key.wipe()
        self.assert_valid(plain);self.assert_no_leaks(plain)
        self.assertEqual([],staging_left(self.dir))
    def test_app_lock_mid_run_stops_the_job_and_wipes_secrets(self):
        config=full_config(self.output,profiles=["rag","sft","vulnerability"])
        self.approve_everything(config)
        reached=threading.Event();release=threading.Event();captured={}
        original=service.ExportRun.quality
        def gated(run):
            captured["run"]=run;captured["key"]=run.context.pseudonym_key
            reached.set();release.wait(30)
            return original(run)
        with mock.patch.object(service.ExportRun,"quality",gated):
            snapshot=jobs.start(config,pin=PIN)
            self.assertTrue(reached.wait(60))
            self.assertTrue(security.lock_now("test"))
            self.assertTrue(common_db.is_locked())
            self.assertEqual("LOYA was locked, so the export is stopping.",jobs.poll()["message"])
            self.assertEqual({},service._session_keys)
            release.set()
            final=jobs.wait(snapshot["job_id"],60)
        self.assertEqual(jobs.LOCKED,final["state"]);self.assertIsNone(final["result"])
        self.assertEqual([],os.listdir(self.output));self.assertEqual([],staging_left(self.dir))
        run=captured["run"]
        self.assertEqual(b"",run.context.pseudonym_key);self.assertEqual(bytes(len(captured["key"])),bytes(captured["key"]))
        self.assertEqual([],run.held);self.assertIsNone(run.restricted._loaded);self.assertIsNone(run.writer.password);self.assertIsNone(run.writer.pin)
        with self.assertRaises(ValueError):jobs.start(dict(config,dataset_version="1.0.9"),pin=PIN)
        with self.assertRaises(Exception):service.preview(config)
        done,message=security.unlock(PIN)
        self.assertTrue(done,message)
class LargeDatasetTests(unittest.TestCase):
    NOTES=150
    CVES=2000
    def setUp(self):
        self.isolated=IsolatedData();self.dir=self.isolated.start()
        common_db.set_locked(False)
        with common_db.connection() as connection:
            common_db.ensure_schema(connection)
            connection.executemany("INSERT INTO Notes(id,note_name,group_name,tags,content) VALUES(?,?,?,?,?)",[(number,f"Fake test note {number}","Lab/Test","test",f"<h2>Step {number}</h2><p>Check service {number} on the example host and review banner {number * 7} before step {number * 13}.</p><pre><code>nmap -sV -p {number} {{IPv4}}</code></pre>") for number in range(1,self.NOTES+1)])
        connection=cve_index.create(cve_index.index_path())
        cve_index.insert_rows(connection,[{"id":cve_index.id_to_int(f"CVE-2023-{10000+number}"),"pub":20230101+number%28,"mod":0,"state":0,"sev":3,"score":75,"ver":31,"vec":"AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:N/A:N","cwe":"79","kev":0,"title":f"Fake test CVE {number} in Example product","vp":"Example Product"} for number in range(self.CVES)])
        connection.commit();connection.close()
        self.output=tempfile.mkdtemp(prefix="loya_test_output_")
    def tearDown(self):
        service.forget_session_keys()
        shutil.rmtree(self.output,ignore_errors=True)
        self.isolated.stop()
    def test_large_dataset_streams_cves_within_time_and_memory_bounds(self):
        import tracemalloc
        config={"sources":["db:Notes","cveindex:cve"],"profiles":["tool","vulnerability"],"output":{"mode":"zip","folder":self.output}}
        self.assertEqual(self.NOTES,service.approve_source(config,"db:Notes")["approved"])
        self.assertEqual(self.CVES,service.approve_source(config,"cveindex:cve")["approved"])
        started=time.monotonic()
        tracemalloc.start()
        try:
            result=service.export(config)
            peak=tracemalloc.get_traced_memory()[1]
        finally:tracemalloc.stop()
        elapsed=time.monotonic()-started
        self.assertLess(elapsed,600)
        self.assertLess(peak,400*1024*1024)
        self.assertEqual(self.NOTES+self.CVES,result["counts"]["approved"]);self.assertGreaterEqual(result["counts"]["exported"],self.CVES)
        self.assertEqual(self.CVES,result["streamed_rows"])
        self.assertLessEqual(result["held_rows_peak"],self.NOTES*2+1)
        self.assertTrue(result["validation"]["valid"],result["validation"]["issues"])
        code,report=run_validator(result["path"])
        self.assertEqual(0,code)
        self.assertEqual([],staging_left(self.dir))
if __name__=="__main__":unittest.main()
