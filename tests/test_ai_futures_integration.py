import json,os,shutil,sys,tempfile,threading,time,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from _ai_futures_realistic import FAKE_CREDENTIALS,FIRST_NOTE,IMPORTED_PROFILE_ID,LEAK_VALUES,REAL_PROFILE_ID,note_html,note_name,seed_realistic
from test_ai_futures_adapters import ATTACK_FIXTURE,FAST_KDF,PIN
from test_ai_futures_export import PASSWORD,package_bytes,read_json,read_jsonl,run_validator,staging_left
from test_ai_futures_generation import FakeHttp,PROVIDER,pair,preference,reply
from Cores import common_db,loyabak
from Cores.Services import ai_chat_service,attack_index,report_ai
from Cores.Services import security_service as security
from Cores.Services.ai_futures import generation,history,incremental,jobs,layout,models,profiles,registry,saved_profiles,service
from Cores.Services.ai_futures.writers import package
MODES=(package.MODE_FOLDER,package.MODE_ZIP,package.MODE_ENCRYPTED)
SOURCES=tuple(item["key"] for item in service.catalog()["sources"])
ALL_KEYS=list(SOURCES)+[child.key for key in SOURCES for child in registry.children_of(key) if child.readable]
PLAINTEXT_MARKERS=(b"manifest.json",b"knowledge/",b"checksums.sha256",b"Fake lab note")
def settings(folder,**changes):
    value={"sources":list(ALL_KEYS),"include_review":True,"profiles":["complete"],"dataset_name":"Fake integration","output":{"mode":"folder","folder":folder}}
    value.update(changes)
    return value
def registry_keys():return {source.key for source in registry.SOURCES}
class FakeKeyring:
    def __init__(self):self.values={}
    def set_password(self,service_name,user,value):self.values[(service_name,user)]=value
    def get_password(self,service_name,user):return self.values.get((service_name,user))
    def delete_password(self,service_name,user):self.values.pop((service_name,user),None)
class IntegrationCase(unittest.TestCase):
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
        self.patches=[mock.patch.object(attack_index,"INDEX_PATH",attack_path),mock.patch.object(ai_chat_service,"_open",side_effect=AssertionError("tests never reach the network")),mock.patch.object(saved_profiles,"keyring_module",lambda:None)]
        for patcher in self.patches:patcher.start()
        seed_realistic(self.dir)
        self.output=tempfile.mkdtemp(prefix="loya_test_output_")
        self.pin=PIN if self.encrypted else None
    def tearDown(self):
        for patcher in reversed(self.patches):patcher.stop()
        for job in list(jobs.MANAGER.jobs.values()):
            if job.thread is not None:job.thread.join(60)
        jobs.MANAGER.jobs.clear()
        generation.forget_drafts();service.forget_session_keys();history.forget_unsaved();incremental._trackers.clear()
        security.clear_session_pin();common_db.set_locked(False)
        security._KDF=self.kdf
        shutil.rmtree(self.output,ignore_errors=True)
        self.isolated.stop()
    def approve_everything(self,config):
        for key in SOURCES:
            if registry.decision(key).classification==registry.ELIGIBLE:service.approve_source(config,key)
        for _page in range(50):
            queue=service.review_queue(config,limit=200)
            if not queue["items"]:break
            service.decide(config,[item["id"] for item in queue["items"]],models.REVIEW_APPROVED)
        self.assertEqual(0,service.review_queue(config,limit=200)["total"])
    def note_id(self,number):return models.stable_id("note","db:Notes",str(number))
    def make_drafts(self,config):
        parents=[self.note_id(FIRST_NOTE+1),self.note_id(FIRST_NOTE+2)]
        created=[]
        for kind,text in (("sft",reply(pair("R1","Why does the lab SMB service matter?","The SMB service on port 445 answered and its version must be compared with the advisory."),pair("R2","What does the LDAP check look at?","It checks whether the LDAP service on port 389 allows an anonymous bind."))),("dpo",reply(preference("R1","What should be checked on port 445?","Compare the SMB service version with the advisory before the next step.","Nothing, SMB is always safe.")))):
            fake=FakeHttp(text)
            with mock.patch.object(report_ai,"resolve_provider",lambda probe=True:dict(PROVIDER)),mock.patch.object(ai_chat_service,"_http_post_json",fake):
                shown=generation.preview(config,parents,kind,2)
                result=generation.run(config,parents,kind,2,shown["digest"],True)
            self.assertEqual(1,len(fake.calls))
            for value in LEAK_VALUES:self.assertFalse(value.lower() in json.dumps(fake.calls).lower(),value)
            created+=[item["id"] for item in result["drafts"]]
        self.assertEqual(3,len(created))
        self.assertEqual(3,service.decide(config,created,models.REVIEW_APPROVED)["updated"])
        return created
    def leak_values(self,dataset_key="adhoc"):
        values=[value.encode("utf-8") for value in LEAK_VALUES]
        key=service._session_keys.get(dataset_key)
        if key is not None:values+=[bytes(key).hex().encode("ascii"),bytes(key)]
        return values
    def assert_no_leaks(self,path,dataset_key="adhoc"):
        needles=self.leak_values(dataset_key)
        checked=0
        for name,data in package_bytes(path):
            checked+=1
            lowered=data.lower()
            for value in needles:self.assertFalse(value.lower() in lowered,f"{value!r} leaked into {name}")
            for value in (b"SQLite format 3",b"Note_LOYA_V1")+tuple(chr(character).encode("utf-8") for character in (0x2013,0x2014)):self.assertFalse(value in data,f"{value!r} in {name}")
        self.assertGreater(checked,0)
    def assert_valid(self,path):
        code,report=run_validator(path)
        self.assertEqual(0,code,report if isinstance(report,str) else report["issues"][:10])
        self.assertTrue(report["valid"])
        return report
    def readable(self,result):
        if not result["encrypted"]:return result["path"]
        with open(result["path"],"rb") as handle:raw=handle.read()
        for marker in PLAINTEXT_MARKERS+tuple(self.leak_values()):self.assertFalse(marker in raw,marker)
        self.assertTrue(loyabak.is_loyabak(result["path"]))
        plain=result["path"]+".zip"
        data_key=loyabak.unwrap(result["path"],PASSWORD)
        try:loyabak.decrypt_to(result["path"],plain,data_key)
        finally:data_key.wipe()
        return plain
    def export(self,config,mode):
        folder=tempfile.mkdtemp(dir=self.output)
        result=service.export(dict(config,output={"mode":mode,"folder":folder}),pin=None if mode==package.MODE_ENCRYPTED else self.pin,password=PASSWORD if mode==package.MODE_ENCRYPTED else None)
        self.assertEqual([os.path.basename(result["path"])],os.listdir(folder))
        return result
class EndToEndTests(IntegrationCase):
    def test_every_profile_in_every_mode_is_valid_and_leak_free(self):
        config=settings(self.output)
        self.approve_everything(config)
        drafts=self.make_drafts(config)
        rows={}
        for profile_id in profiles.PROFILE_IDS:
            for mode in MODES:
                with self.subTest(profile=profile_id,mode=mode):
                    result=self.export(dict(config,profiles=[profile_id],dataset_name="Fake "+profile_id),mode)
                    self.assertEqual(mode==package.MODE_ENCRYPTED,result["encrypted"])
                    if mode!=package.MODE_ENCRYPTED:self.assertTrue(result["validation"]["valid"],result["validation"]["issues"])
                    path=self.readable(result)
                    self.assert_valid(path);self.assert_no_leaks(path)
                    manifest=json.loads(dict(package_bytes(path))["manifest.json" if mode!=package.MODE_FOLDER else layout.MANIFEST_FILE])
                    self.assertEqual(list(profiles.expand([profile_id])),manifest["profiles"])
                    self.assertEqual(result["counts"],manifest["counts"])
                    rows[(profile_id,mode)]=sum(item["rows"] for item in manifest["files"] if item["profile"])
                    self.assertEqual([],staging_left(self.dir))
        for profile_id in profiles.PROFILE_IDS:
            self.assertGreater(rows[(profile_id,package.MODE_FOLDER)],0,profile_id)
            self.assertEqual(rows[(profile_id,package.MODE_FOLDER)],rows[(profile_id,package.MODE_ZIP)],profile_id)
            self.assertEqual(rows[(profile_id,package.MODE_FOLDER)],rows[(profile_id,package.MODE_ENCRYPTED)],profile_id)
        complete=self.export(dict(config,dataset_name="Fake drafts",profiles=["sft","dpo","evaluation"]),package.MODE_FOLDER)
        provenance={item["record_id"]:item for item in read_jsonl(complete["path"],"metadata","provenance.jsonl")}
        for draft_id in drafts:
            self.assertIn(draft_id,provenance)
            self.assertEqual(models.ORIGIN_AI_DRAFT,provenance[draft_id]["origin"])
        dpo_rows=[row for split in layout.SPLITS if os.path.isfile(os.path.join(complete["path"],"training","dpo",split+".jsonl")) for row in read_jsonl(complete["path"],"training","dpo",split+".jsonl")]
        self.assertIn("Compare the SMB service version with the advisory before the next step.",json.dumps(dpo_rows))
    def test_sa_270_packages_carry_registry_keys_not_profile_or_session_ids(self):
        config=settings(self.output)
        self.approve_everything(config)
        result=self.export(config,package.MODE_FOLDER)
        known=registry_keys()
        found=set()
        for name,data in package_bytes(result["path"]):
            for value in (REAL_PROFILE_ID,IMPORTED_PROFILE_ID,"Profiles/p1/","ai_sessions/s1"):self.assertFalse(value.encode("utf-8") in data,f"{value} in {name}")
            if not name.endswith(".jsonl"):continue
            for line in data.decode("utf-8").splitlines():
                row=json.loads(line)
                for holder in (row,row.get("source") if isinstance(row.get("source"),dict) else {},row.get("metadata") if isinstance(row.get("metadata"),dict) else {}):
                    value=holder.get("source_key") if "source_key" in holder else holder.get("key") if holder is not row else None
                    if isinstance(value,str) and value:
                        found.add(value);self.assertIn(value,known,name)
        self.assertIn("doc:Profiles/*/target_values.json",found)
        self.assertIn("doc:ai_sessions/*.json",found)
    def test_integration_notes_points_reach_the_package(self):
        with common_db.connection() as connection:connection.execute("UPDATE Notes SET archived_at='2026-02-03T10:00:00Z',archived_reason='manual' WHERE id=?",(FIRST_NOTE+5,))
        config=settings(self.output,include_utilities=True,options={"cve_scope":"referenced","evidence_max_chars":200,"excluded_licenses":["mitre-attack"]})
        self.approve_everything(config)
        result=self.export(config,package.MODE_FOLDER)
        path=result["path"]
        self.assert_valid(path);self.assert_no_leaks(path)
        self.assertGreater(result["streamed_rows"],0)
        names={item["path"] for item in read_json(path,layout.MANIFEST_FILE)["files"]}
        for name in ("schemas/record.schema.json","schemas/rag.document.schema.json","schemas/rag.chunk.schema.json","schemas/sft.example.schema.json","schemas/cpt.text.schema.json","schemas/dpo.pair.schema.json","metadata/provenance.jsonl","metadata/relationships.jsonl","metadata/taxonomy.json","metadata/sources.json","metadata/licenses.json","validation/issues.jsonl","validation/validation_report.json","validation/statistics.json"):self.assertIn(name,names)
        for name in package.UTILITY_FILES:
            with open(os.path.join(path,"utilities",name),"rb") as copied,open(os.path.join(ROOT,"tools","ai_futures",name),"rb") as original:self.assertEqual(original.read(),copied.read(),name)
        with open(os.path.join(path,"utilities","validate_dataset.py"),encoding="utf-8") as handle:utility=handle.read()
        for constant in ("MEMBER_READ_MAX_BYTES=64*1024*1024","LINE_MAX_BYTES=16*1024*1024","ZIP_RATIO_MAX=200"):self.assertIn(constant,utility)
        relationships={item["type"] for item in read_jsonl(path,"metadata","relationships.jsonl")}
        for relationship_type in ("links_to","uses_command","tied_to_target","references_cve","observed_on"):self.assertIn(relationship_type,relationships)
        codes={item["code"] for item in read_jsonl(path,"validation","issues.jsonl")}
        self.assertTrue(any(code.startswith("source_skipped_") for code in codes),codes)
        provenance={item["record_id"]:item for item in read_jsonl(path,"metadata","provenance.jsonl")}
        self.assertNotIn(self.note_id(FIRST_NOTE+5),provenance)
        self.assertIn(self.note_id(FIRST_NOTE+6),provenance)
        with open(os.path.join(path,"vulnerabilities","vulnerabilities.jsonl"),encoding="utf-8") as handle:vulnerabilities=handle.read()
        self.assertIn("CVE-2025-10000",vulnerabilities);self.assertNotIn("CVE-2024-20039",vulnerabilities)
        self.assertFalse(any("mitre-attack" in item.get("licenses",[]) for item in provenance.values()))
        self.assertIn("license_excluded",codes)
        for row in read_jsonl(path,"evidence","evidence.jsonl"):self.assertLessEqual(len(row.get("content") or ""),200)
        record_splits={}
        for name in names:
            if not name.startswith("training/") or name.count("/")!=2 or not name.endswith(".jsonl"):continue
            split=os.path.splitext(os.path.basename(name))[0]
            for row in read_jsonl(path,*name.split("/")):
                record_id=(row.get("metadata") or {}).get("source_record_id")
                if record_id:record_splits.setdefault(record_id,set()).add(split)
        self.assertTrue(record_splits)
        self.assertEqual([],[record_id for record_id,splits in record_splits.items() if len(splits)>1])
    def test_incremental_export_through_a_saved_profile(self):
        base=settings(self.output,profiles=["rag","sft","tool"])
        saved=saved_profiles.save_profile("Fake integration profile",base)
        dataset_key=saved["dataset_key"]
        self.assertEqual(saved_profiles.STORE_ENCRYPTED if self.encrypted else saved_profiles.STORE_SESSION,saved["key_store"])
        config=dict(saved["settings"],output={"mode":"folder","folder":self.output})
        self.approve_everything(config)
        first=incremental.start_from_profile(saved["id"],{"output":{"mode":"folder","folder":self.output}},pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,first["state"],first["message"])
        self.assertIsNone(first["result"]["changes"])
        self.assert_valid(first["result"]["path"]);self.assert_no_leaks(first["result"]["path"],dataset_key)
        with common_db.connection() as connection:
            connection.execute("UPDATE Notes SET content=? WHERE id=?",(note_html(FIRST_NOTE+3)+"<p>Changed for the second export.</p>",FIRST_NOTE+3))
            connection.execute("DELETE FROM Notes WHERE id=?",(FIRST_NOTE+4,))
            connection.execute("DELETE FROM Commands WHERE note_id=?",(FIRST_NOTE+4,))
        service.decide(config,[self.note_id(FIRST_NOTE+3)],models.REVIEW_APPROVED)
        second=incremental.start_from_profile(saved["id"],{"output":{"mode":"zip","folder":self.output}},pin=self.pin,wait=True)
        self.assertEqual(jobs.DONE,second["state"],second["message"])
        changes=second["result"]["changes"]
        self.assertEqual(first["result"]["dataset_version"],changes["base_version"])
        self.assertEqual("1.0.1",second["result"]["dataset_version"])
        self.assertGreaterEqual(changes["changed"],1);self.assertGreaterEqual(changes["deleted"],1);self.assertEqual(0,changes["added"])
        self.assert_valid(second["result"]["path"]);self.assert_no_leaks(second["result"]["path"],dataset_key)
        with zipfile.ZipFile(second["result"]["path"]) as archive:
            deletions=[json.loads(line) for line in archive.read("metadata/deletions.jsonl").decode("utf-8").splitlines() if line.strip()]
            provenance=[json.loads(line) for line in archive.read("metadata/provenance.jsonl").decode("utf-8").splitlines() if line.strip()]
        self.assertIn(self.note_id(FIRST_NOTE+4),{item["record_id"] for item in deletions})
        self.assertEqual("changed",{item["record_id"]:item.get("change") for item in provenance}[self.note_id(FIRST_NOTE+3)])
        entries=history.list_history(dataset_key)["items"]
        self.assertEqual(["1.0.1","1.0.0"],[item["dataset_version"] for item in entries])
        stored=json.dumps(entries)+json.dumps(history.history_entry(entries[0]["export_id"]))
        for value in LEAK_VALUES:self.assertFalse(value in stored,value)
        first_splits={item["record_id"]:item.get("split") for item in read_jsonl(first["result"]["path"],"metadata","provenance.jsonl")}
        self.assertTrue(first_splits)
class EncryptedEndToEndTests(EndToEndTests):
    encrypted=True
class AuditTests(IntegrationCase):
    def test_every_ai_futures_bridge_method_is_refused_while_locked(self):
        from Cores.Bridge import api
        bridge=api.Api()
        names=[name for name in dir(type(bridge.aiFutures)) if not name.startswith("_") and callable(getattr(type(bridge.aiFutures),name))]
        self.assertGreaterEqual(len(names),28)
        common_db.set_locked(True)
        for name in names:
            if name=="bind":continue
            with self.subTest(name):
                with self.assertRaises(ValueError) as caught:getattr(bridge.aiFutures,name)()
                self.assertIn("locked",str(caught.exception))
        self.assertEqual(False,getattr(bridge.aiFutures.bind,"_serializable",True))
    def test_sa_271_stale_staging_is_swept_when_the_bridge_starts(self):
        from Cores.Bridge.ai_futures_api import AiFuturesAPI
        jobs.MANAGER.swept=False
        stale=tempfile.mkdtemp(prefix=package.STAGING_PREFIX,dir=self.dir)
        with open(os.path.join(stale,"chunks.jsonl"),"w",encoding="utf-8") as handle:handle.write("plaintext dataset row\n")
        other=os.path.join(self.dir,"keep-me");os.makedirs(other)
        bridge=AiFuturesAPI()
        bridge._sweeper.join(30)
        self.assertFalse(os.path.exists(stale));self.assertTrue(os.path.isdir(other))
        self.assertTrue(jobs.MANAGER.swept)
    def test_sa_272_a_lock_while_packaging_removes_the_output(self):
        config=settings(self.output,profiles=["rag"])
        self.approve_everything(config)
        cases=[(mode,"_publish") for mode in MODES]+[(mode,"_publish_member") for mode in (package.MODE_ZIP,package.MODE_ENCRYPTED)]
        for number,(mode,step) in enumerate(cases):
            with self.subTest(mode=mode,step=step):
                folder=tempfile.mkdtemp(dir=self.output)
                original=getattr(package.PackageWriter,step)
                calls={"count":0}
                def locking(writer,*arguments):
                    calls["count"]+=1
                    if step=="_publish_member" and calls["count"]==3:common_db.set_locked(True)
                    result=original(writer,*arguments)
                    if step=="_publish":common_db.set_locked(True)
                    return result
                with mock.patch.object(package.PackageWriter,step,locking):
                    snapshot=jobs.start(dict(config,dataset_version="1.0."+str(number),output={"mode":mode,"folder":folder}),pin=None if mode==package.MODE_ENCRYPTED else self.pin,password=PASSWORD if mode==package.MODE_ENCRYPTED else None)
                    final=jobs.wait(snapshot["job_id"],120)
                common_db.set_locked(False)
                self.assertGreaterEqual(calls["count"],1)
                self.assertEqual(jobs.LOCKED,final["state"],final["message"])
                self.assertIsNone(final["result"])
                self.assertEqual([],os.listdir(folder))
                self.assertEqual([],staging_left(self.dir))
    def test_sa_274_archived_rows_never_reach_a_package(self):
        stamp="2026-02-03T10:00:00Z"
        with common_db.connection() as connection:
            connection.execute("UPDATE Notes SET archived_at=?,archived_reason='manual' WHERE id=?",(stamp,FIRST_NOTE+5))
            connection.execute("UPDATE Commands SET archived_at=? WHERE note_id=?",(stamp,FIRST_NOTE+6))
            connection.execute("UPDATE Reports SET archived_at=? WHERE uid='rpt-lab'",(stamp,))
            command_id=connection.execute("SELECT id FROM Commands WHERE note_id=?",(FIRST_NOTE+6,)).fetchone()[0]
        config=settings(self.output)
        self.approve_everything(config)
        result=self.export(config,package.MODE_FOLDER)
        provenance={item["record_id"] for item in read_jsonl(result["path"],"metadata","provenance.jsonl")}
        self.assertNotIn(self.note_id(FIRST_NOTE+5),provenance)
        self.assertNotIn(models.stable_id("command","db:Commands",str(command_id)),provenance)
        self.assertIn(self.note_id(FIRST_NOTE+6),provenance)
        self.assertNotIn(models.stable_id("report","db:Reports","rpt-lab"),provenance)
        for name,data in package_bytes(result["path"]):
            for value in (" build "+str(FIRST_NOTE+5)+".","Fake lab finding","Fake lab assessment"):self.assertFalse(value.encode("utf-8") in data,f"{value} in {name}")
        codes={item["code"] for item in read_jsonl(result["path"],"validation","issues.jsonl")}
        self.assertIn("source_skipped_row_filtered",codes)
    def test_sa_273_quality_checks_stay_fast_on_templated_rows(self):
        from Cores.Services.ai_futures import contracts
        from Cores.Services.ai_futures.quality import dedupe,leakage,splits
        def text(number):return f"Check the smb service on port 445 of the lab host, it answered with banner Example build {number} and the signing flag was not required on step {number % 7}."
        def answer(number):return f"Apply remediation plan {number} to the lab smb host and require signing on every member server."
        guarded=[contracts.OutputRow("rag","knowledge/chunks.jsonl","jsonl",{"text":text(number)+" "+answer(number)},("note:"+format(number,"024x"),),split="train") for number in range(4000)]
        benchmarks=[contracts.OutputRow("evaluation","evaluation/{split}.jsonl","jsonl",{"question":f"What should happen on step {number}?","expected_answer":answer(number*2) if number%2 else f"Unique answer {number} about lab banner number {number} only."},("note:"+format(100000+number,"024x"),),split="test") for number in range(2000)]
        rows=guarded+benchmarks
        started=time.monotonic()
        leaks=leakage.LeakageCheck().find(rows)
        list(dedupe.DuplicateCheck().find(guarded))
        splits.GroupedSplitter().assign([contracts.OutputRow("sft","training/sft/{split}.jsonl","jsonl",row.payload,row.record_ids) for row in guarded])
        self.assertLess(time.monotonic()-started,30)
        answers={(leak.index,leak.other) for leak in leaks if leak.code=="evaluation_answer_in_rag"}
        self.assertEqual({(number*2,len(guarded)+number) for number in range(1,2000,2)},answers)
    def test_sa_275_excluded_licenses_leave_every_profile(self):
        config=settings(self.output)
        self.approve_everything(config)
        full=self.export(dict(config,dataset_name="Fake licenses all"),package.MODE_FOLDER)
        before={item["record_id"]:item for item in read_jsonl(full["path"],"metadata","provenance.jsonl")}
        blocked={"mitre-attack","cisa-kev"}
        dropped={record_id for record_id,item in before.items() if blocked&set(item.get("licenses") or [])}
        self.assertTrue(dropped)
        result=self.export(dict(config,dataset_name="Fake licenses",options={"excluded_licenses":sorted(blocked)}),package.MODE_FOLDER)
        self.assert_valid(result["path"])
        provenance={item["record_id"]:item for item in read_jsonl(result["path"],"metadata","provenance.jsonl")}
        self.assertEqual(set(before)-dropped,set(provenance))
        listed={item["id"] for item in read_json(result["path"],"metadata","licenses.json")["licenses"]}
        self.assertFalse(blocked&listed)
        for name,data in package_bytes(result["path"]):
            if name.endswith(".jsonl") and not name.startswith(("validation","metadata")):
                for record_id in dropped:self.assertFalse(record_id.encode("ascii") in data,f"{record_id} in {name}")
        counts=result["counts"]
        self.assertEqual(counts["source"],counts["approved"]+counts["skipped"]+counts["quarantined"])
        self.assertEqual(len(dropped),full["counts"]["approved"]-counts["approved"])
        self.assertIn("license_excluded",{item["code"] for item in read_jsonl(result["path"],"validation","issues.jsonl")})
    def test_sa_276_the_memory_limit_counts_what_the_export_really_holds(self):
        import tracemalloc
        from Cores.Services.ai_futures import contracts
        normalized=service.normalize_config(settings(self.output,profiles=["sft"]),require_output=False)
        run=service.ExportRun(normalized,service.build_context(normalized,bytearray(32)))
        tracemalloc.start()
        try:
            before=tracemalloc.get_traced_memory()[0]
            for number in range(3000):
                payload={"messages":[{"role":"user","content":f"How is the smb service on port 445 checked in step {number}?"},{"role":"assistant","content":f"Run the version scan for step {number}, compare the banner with the advisory and record the result."}],"metadata":{"task":"command_purpose","source_record_id":"note:"+format(number,"024x"),"record_type":"note","source_key":"db:Notes","origin":"user","licenses":["user-content"],"content_hash":"sha256:"+format(number,"064x"),"answer_source":"command.description","title":f"Fake lab note {number}","tags":["lab","smb"]}}
                run.hold(contracts.OutputRow("sft","training/sft/{split}.jsonl","jsonl",payload,("note:"+format(number,"024x"),),"",None,None),"scenario:"+str(number))
            held=tracemalloc.get_traced_memory()[0]-before
        finally:tracemalloc.stop()
        self.assertEqual(3000,len(run.held))
        self.assertGreaterEqual(run.held_bytes,held,(run.held_bytes,held))
        self.assertEqual(2048,service.DEFAULT_LIMITS["max_memory_mb"])
    def test_sanitizer_reads_the_whole_note_in_linear_time(self):
        from Cores.Services.ai_futures.processors import sanitize
        cleaning=sanitize.Cleaning()
        self.assertEqual("<p>a</p> tail <b>x</b>",cleaning.html("<p>a</p><script>alert(1)</script> tail <b>x</b>"))
        for payload in ("<a "+"\"x\""*200000,"<"*400000,"<script>"*100000,"<p>ok</p><img src=x onerror="+"a"*400000):
            started=time.monotonic()
            sanitize.Cleaning().html(payload)
            self.assertLess(time.monotonic()-started,5,payload[:10])
class EncryptedAuditTests(AuditTests):
    encrypted=True
if __name__=="__main__":unittest.main()
