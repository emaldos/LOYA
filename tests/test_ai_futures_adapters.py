import base64,hashlib,json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver,doc_store
from Cores.Services import attack_index,cve_index
from Cores.Services import security_service as security
from Cores.Services.ai_futures import contracts,models,profiles,registry
from Cores.Services.ai_futures.adapters import ai_chats,attachments,base,builtin,chains,commands,cve,evidence,notes,quick_space,reports,targets
KEY=b"fake-test-pseudonym-key-0001"
OTHER_KEY=b"fake-test-pseudonym-key-0002"
PIN="4821937650"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
TARGET_NAME="fake-target-web01.example.com"
TARGET_VALUE="192.0.2.45"
TARGET_PASSWORD="FakeTargetPassw0rd-test"
TARGET_IDS=("tgt-fake-0001","tgt-fake-0002")
LOOT_USER="fake-loot-user"
LOOT_SECRET="FakeLootSecret-test-9911"
PROFILE_NAME="Fake Client Profile"
CLIENT_NAME="Fake Client Corp"
SCRIPT_BODY="FAKE_SCRIPT_BODY_test"
FORBIDDEN=(TARGET_NAME,TARGET_VALUE,TARGET_PASSWORD,LOOT_USER,LOOT_SECRET,PROFILE_NAME,CLIENT_NAME,SCRIPT_BODY)+TARGET_IDS
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
ADAPTERS=sorted({source.adapter for source in registry.SOURCES if source.adapter})
ATTACK_FIXTURE={"name":"fake","attack_version":"99.1","modified":"2026-01-02T03:04:05.000Z","source":"https://example.com/stix.json","notice":"fake notice","techniques":[{"id":"T1110","name":"Brute Force","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1110"},{"id":"T1110.003","name":"Password Spraying","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1110/003"},{"id":"T1558.003","name":"Kerberoasting","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1558/003"},{"id":"bad","name":"Broken"}]}
def link_token(note_id,note_name):return base64.urlsafe_b64encode(json.dumps({"note_id":note_id,"note_name":note_name,"note":note_name}).encode("utf-8")).decode("ascii").rstrip("=")
def full_context(include_review=True,pseudonym_key=KEY,source_keys=None,**changes):
    keys=tuple(source.key for source in registry.SOURCES if source.readable) if source_keys is None else source_keys
    return contracts.ExportContext(export_id="test-export",source_keys=keys,include_review=include_review,pseudonym_key=pseudonym_key,**changes)
def adapter(path):return profiles.load_component(path)()
def run_all(context):
    out={}
    for path in ADAPTERS:
        instance=adapter(path)
        out[path]=list(instance.iter_records(context))
    return out
def flat(results):return [record for records in results.values() for record in records]
def strings(value):
    if isinstance(value,dict):
        for name,item in value.items():
            yield str(name)
            yield from strings(item)
    elif isinstance(value,(list,tuple)):
        for item in value:yield from strings(item)
    elif isinstance(value,str):yield value
def by_type(results,record_type):return [record for record in flat(results) if record.record_type==record_type]
def relation(record,relationship_type):return [item for item in record.relationships if item["type"]==relationship_type]
def tree_hashes(root):
    out={}
    for folder,_folders,files in os.walk(root):
        for name in files:
            path=os.path.join(folder,name)
            with open(path,"rb") as handle:out[os.path.relpath(path,root)]=hashlib.sha256(handle.read()).hexdigest()
    return out
def seed(data_dir):
    graph={"schema":2,"settings":{},"nodes":[{"id":"n1","type":"start","title":"Start","config":{"trigger":"manual"}},{"id":"n2","type":"command","title":"Roast","config":{"commands":[{"text":"GetUserSPNs.py {Domain}/{User} -request","command_id":1,"src":"Commands","label":""}],"mode":"sequence","stop_on_fail":True}},{"id":"n3","type":"script","title":"Parse","config":{"language":"python","code":"print('"+SCRIPT_BODY+"')\nprint(2)"}},{"id":"n4","type":"http","title":"Probe","config":{"url":"https://"+TARGET_VALUE+"/","method":"GET"}},{"id":"n5","type":"input_target","title":"Target","config":{"name":TARGET_NAME,"var":"target"}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"n2"},{"id":"e2","from":"n2","port":"success","to":"n3"}]}
    finding_data={"cwe":"CWE-89","owasp":"A03:2021 Injection","references":["https://owasp.org/www-community/attacks/SQL_Injection","not a url"],"affected":[{"target_id":TARGET_IDS[0],"name":TARGET_NAME,"value":TARGET_VALUE}],"description":"<p>The login form builds SQL from input.</p>","impact":"<p>Data can be read.</p>","likelihood":"high","steps":"<ol><li>Send a quote.</li></ol>","remediation":"<p>Use prepared statements.</p>","evidence":[{"evidence_uid":"ev1","asset_uid":"","caption":"Fake scan output"},{"evidence_uid":"","asset_uid":"rptasset:as1","caption":"Fake screenshot"}],"tags":["web","sqli"],"retest_notes":"Retest planned.","source":{"kind":"library","ref":"lib1"},"cves":[{"id":"CVE-2024-1234","epss":0.42,"kev":True,"cvss_version":"3.1"},{"id":"cve-2023-0001","epss":0.1},{"id":"bogus"}],"attack":[{"id":"T1110.003","name":"Password Spraying","tactics":["Credential Access"],"url":"https://attack.mitre.org/techniques/T1110/003"}]}
    snapshot={"v":1,"title":"Fake engagement report","status":"draft","template_id":"internal_network","profile_id":"default","meta":{"client":CLIENT_NAME,"report_type":"Internal Network Penetration Test"},"branding":{"company":"Fake"},"options":{},"sections":[{"uid":"sec1","kind":"executive_summary","title":"Summary","content":"<p>Summary</p>","position":0,"hidden":False}],"findings":[dict(finding_data,uid="f1",title="SQL Injection",severity="critical",targets=[{"target_id":TARGET_IDS[0],"name":TARGET_NAME}])],"targets":[{"name":TARGET_NAME,"target_id":TARGET_IDS[0],"snapshot":{"IPv4":TARGET_VALUE}}]}
    index_note='<div class="note-index" data-rule="group:AD"><p class="note-index-title">Notes in the group AD</p></div><p>between</p><div class="note-index" data-rule="target:default/'+TARGET_IDS[0]+'"><p class="note-index-title">Notes tied to '+TARGET_NAME+'</p><ul class="note-index-list"></ul></div>'
    with common_db.connection() as connection:
        common_db.ensure_schema(connection)
        cursor=connection.cursor()
        cursor.executemany("INSERT INTO Notes(id,note_name,group_name,tags,content,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",[(1,"Kerberoasting","AD/Kerberos","kerberos, ad",'<p>Request a TGS, see CVE-2020-1472 and T1558.003 and T9999. Next <a href="notelink:'+link_token(2,"SPN scan")+'">SPN scan</a> and [[Password Spraying]] and [[Missing note]].</p>',"2026-01-02T10:00:00+00:00","2026-01-03 11:00:00"),(2,"SPN scan","AD/Kerberos","","<p>List SPNs.</p>","2026-01-02T10:00:00Z",None),(3,"Password Spraying","AD","ad","<p>Spray.</p>",None,None),(4,"AD index","","",index_note,None,None),(5,None,None,None,None,"not a date",None)])
        cursor.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(1,'default',?)",(TARGET_IDS[0],))
        cursor.execute("INSERT INTO NotesHistory(note_id,note_name,group_name,content,action,action_at) VALUES(1,'Kerberoasting','AD/Kerberos','<p>old</p>','update','2026-01-01T09:00:00Z')")
        cursor.execute("INSERT INTO Commands(id,note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,command_type,noise_level,created_at,updated_at) VALUES(1,1,'Kerberoasting','Roast','AD','Kerberos','Request TGS tickets','kerberos','GetUserSPNs.py {Domain}/{User} -dc-ip {IPv4} -request','tool','normal',NULL,NULL)")
        cursor.execute("INSERT INTO Commands(id,note_id,command) VALUES(2,1,'   ')")
        cursor.execute("INSERT INTO CommandsNotes(id,note_name,category,sub_category,command,tags,description,command_type,noise_level) VALUES(1,'Recon','Recon','Scanning','nmap -sV -p {Ports} {IPv4}','nmap;recon','Service scan','tool','noisy')")
        cursor.execute("INSERT INTO CommandsHistory(cmd_id,note_id,note_name,command,action,action_at) VALUES(1,1,'Kerberoasting','GetUserSPNs.py {Domain}/{User}','update','2026-01-01')")
        cursor.execute("INSERT INTO CommandsNotesHistory(cmd_id,note_name,command,action,action_at) VALUES(1,'Recon','nmap -sV {IPv4}','delete','2026-01-01')")
        cursor.execute("INSERT INTO Playbooks(id,name,caller,created_at,updated_at) VALUES(1,'AD roast','roast','2026-01-01','2026-01-02')")
        cursor.execute("INSERT INTO PlaybookSteps(playbook_id,command_id,command_src,position) VALUES(1,1,'CommandsNotes',0)")
        cursor.execute("INSERT INTO ChainGraphs(playbook_id,graph,schema_version,ai_made,ai_reviewed,ai_client,created_at,updated_at) VALUES(1,?,2,0,1,'fake-client',NULL,NULL)",(json.dumps(graph),))
        cursor.execute("INSERT INTO Reports(id,uid,title,status,template_id,profile_id,meta,branding,options,created_at,updated_at) VALUES(1,'rpt1','Fake engagement report','draft','internal_network','default',?,'{}','{}','2026-01-01','2026-01-02')",(json.dumps({"client":CLIENT_NAME,"client_contact":"fake@example.com","report_type":"Internal Network Penetration Test","methodology":"PTES","authors":"Fake Author"}),))
        cursor.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position,hidden,options) VALUES(1,'sec1','executive_summary','Summary','<p>Summary</p>',0,0,'{}')")
        cursor.execute("INSERT INTO ReportSections(report_id,uid,kind,title,content,position,hidden) VALUES(99,'orphan','custom','Orphan','',0,0)")
        cursor.execute("INSERT INTO ReportFindings(id,report_id,uid,position,title,severity,cvss_vector,cvss_score,status,data,created_at,updated_at) VALUES(1,1,'f1',0,'SQL Injection','critical','CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H',9.8,'open',?,'2026-01-01','2026-01-02')",(json.dumps(finding_data),))
        cursor.execute("INSERT INTO ReportFindings(id,report_id,uid,position,title,severity,status,data) VALUES(2,1,'f2',1,'Broken data','bogus','open','not json')")
        cursor.execute("INSERT INTO ReportTargets(report_id,uid,target_id,profile_id,name,snapshot,allowed_secret_keys,position) VALUES(1,'rt1',?,'default',?,?,'[\"Password\"]',0)",(TARGET_IDS[0],TARGET_NAME,json.dumps({"IPv4":TARGET_VALUE,"Password":TARGET_PASSWORD})))
        cursor.execute("INSERT INTO ReportFindingTargets(finding_id,report_target_uid,keys,position) VALUES(1,'rt1','[\"IPv4\"]',0)")
        cursor.execute("INSERT INTO FindingLibrary(uid,title,category,severity,cvss_vector,cvss_score,data) VALUES('lib1','SQL Injection','Web Application','critical','CVSS:4.0/AV:N/AC:L/AT:N/PR:N/UI:N/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N',9.3,?)",(json.dumps({"cwe":"CWE-89","owasp":"A03:2021","description":"<p>Generic SQLi.</p>","tags":["web"]}),))
        cursor.execute("INSERT INTO ReportTemplates(uid,name,description,data) VALUES('tplr1','Fake template','A test template',?)",(json.dumps({"sections":[{"kind":"scope","title":"Scope","content":"<p>{{client}} scope</p>","hidden":False},{"kind":"custom","title":"Hidden","content":"","hidden":True}],"meta":{"report_type":"Web","rules_of_engagement":"Test only","client":CLIENT_NAME},"options":{"logo":"fake"}}),))
        cursor.execute("INSERT INTO ReportVersions(report_id,label,snapshot,created_at) VALUES(1,'Draft 1',?,'2026-01-05T10:00:00Z')",(json.dumps(snapshot),))
        cursor.execute("INSERT INTO ReportEvidence(uid,kind,title,source,session_id,profile_id,target,command,exit_code,cwd,started_at,ended_at,content,meta,created_at) VALUES('ev1','command','Fake scan','terminal','sess-fake','default',?,'nmap -sV {IPv4}',0,'/home/fake/'||?,'2026-01-01T10:00:00Z','2026-01-01T10:01:00Z','445/tcp open microsoft-ds',?,'2026-01-01T10:02:00Z')",(TARGET_NAME,TARGET_VALUE,json.dumps({"redacted":2,"notes":"SMB is open.","tags":["smb"],"job_key":"fake-job","session_label":TARGET_NAME})))
        cursor.execute("INSERT INTO ReportEvidence(uid,kind,title,content,meta,created_at) VALUES('ev2','recording','Raw session',?,'{}','2026-01-01')",("raw "+TARGET_VALUE,))
        cursor.execute("INSERT INTO ReportAssets(uid,name,mime,data,width,height,sha256,created_at) VALUES('as1','shot.png','image/png',?,1,1,'abc','2026-01-01')",(TARGET_VALUE.encode("utf-8"),))
        cursor.execute("INSERT INTO CveRecords(cve_id,data,published,modified,severity,score,kev,epss,search,source,fetched_at,watch_hit,is_read) VALUES('CVE-2024-1234',?,'2024-02-01','2024-03-01','critical',9.8,1,0.42,'fake search','nvd','2026-01-01','fake-watch',1)",(json.dumps({"id":"CVE-2024-1234","title":"Fake SQL injection in Example CMS","description":"A fake test CVE.","cvss":{"v31":{"version":"3.1","vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H","score":9.8,"severity":"critical"},"v40":None,"v2":{"version":"2.0","vector":"AV:N/AC:L/Au:N/C:P/I:P/A:P","score":7.5,"severity":"high"}},"cwes":[{"id":"CWE-89","name":"SQL Injection"}],"references":[{"url":"https://example.com/advisory","tags":["vendor"]}],"affected":[{"vendor":"Example","product":"CMS","versions":"before 2.0"}],"sources":["NVD","CISA KEV"]}),))
        cursor.execute("INSERT INTO CveRecords(cve_id,data,fetched_at) VALUES('NOT-A-CVE','{broken','2026-01-01')")
        cursor.execute("INSERT INTO CveKev(cve_id,data,date_added,seen_at) VALUES('CVE-2024-1234',?,'2024-02-02','2026-01-01')",(json.dumps({"in_kev":True,"due_date":"2024-03-01","required_action":"Patch it.","name":"Example CMS SQLi"}),))
        cursor.execute("INSERT INTO TargetLoot(profile_id,target_id,kind,username,secret,source,note,created_at,updated_at) VALUES('default',?,'password',?,?,'manual','fake','2026-01-01','2026-01-01')",(TARGET_IDS[0],LOOT_USER,LOOT_SECRET))
    write=lambda relative,value:doc_store.write_json(os.path.join(data_dir,*relative.split("/")),value)
    write("profiles.json",[{"id":"default","name":"Default","active":True},{"id":"p1","name":PROFILE_NAME,"active":False}])
    write("Targets.json",[{"id":TARGET_IDS[0],"name":TARGET_NAME,"status":"live","values":{"IPv4":TARGET_VALUE,"Password":TARGET_PASSWORD},"services":[{"port":445,"proto":"tcp","service":"microsoft-ds","version":"Samba 4.x","state":"open"},{"port":"bad"}]},{"name":"no id target","services":[{"port":80}]},"junk"])
    write("Targes.json",[{"id":"old-target","name":"old","services":[{"port":21}]}])
    write("target_values.json",{"IPv4":{"priority":1},"Password":{"priority":2,"manual":True},"":{"priority":3}})
    write("Profiles/p1/target_values.json",["Domain",{"key":"User","priority":4},{"key":7},None])
    write("Profiles/p1/Targets.json",[{"id":TARGET_IDS[1],"name":TARGET_NAME+".p1","values":{"Domain":"fake.example.com"},"services":[{"port":88,"proto":"tcp","service":"kerberos-sec","version":""}]}])
    write("notes_templates.json",[{"id":"tpl1","name":"Recon template","content_html":"<h2>Recon</h2>","extra":"dropped"},"junk",{"name":"No id"}])
    write("QuicSpace.json",{"html":"<p>scratch pad</p>","text":"scratch pad","wrap":True})
    write("ai_sessions/index.json",[{"id":"s1","title":"Kerberos help","provider_kind":"fake-provider"}])
    write("ai_sessions/s1.json",{"id":"s1","title":"Kerberos help","provider_kind":"fake-provider","created_at":"2026-01-01T10:00:00+00:00","updated_at":"2026-01-01T10:05:00+00:00","messages":[{"role":"user","content":"How does kerberoasting work?","display":"x"},{"role":"assistant","content":"It requests service tickets.","provider":"fake"},{"role":"tool","content":None},"junk"]})
    write("ai_sessions/s2.json",["not","a","chat"])
    attachments_dir=os.path.join(data_dir,"Attachments","1");os.makedirs(attachments_dir,exist_ok=True)
    os.makedirs(os.path.join(data_dir,"Attachments","_pending"),exist_ok=True)
    os.makedirs(os.path.join(data_dir,"NoteImages"),exist_ok=True)
    session_key=common_db.session_key() if common_db.encryption_configured() else None
    for folder,name,blob in (("Attachments/1","aaaa1111.txt",b"fake nmap output for test"),("Attachments/1","bbbb2222.png",PNG),("Attachments/1","cccc3333.exe",b"MZfake"),("Attachments/1","eeee5555.bin",b"\x00\x01"),("Attachments/_pending","dddd4444.txt",b"pending "+TARGET_VALUE.encode("utf-8")),("NoteImages","legacy.png",PNG),("NoteImages","legacy.svg",b"<svg/>")):
        with open(os.path.join(data_dir,*folder.split("/"),name),"wb") as handle:handle.write(crypto_store.encrypt_bytes(blob,session_key) if session_key is not None and folder.startswith("Attachments") else blob)
    index_path=cve_index.index_path()
    connection=cve_index.create(index_path)
    cve_index.insert_rows(connection,[{"id":cve_index.id_to_int("CVE-2024-1234"),"pub":20240201,"mod":20240301,"state":0,"sev":4,"score":98,"ver":31,"vec":"AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H","cwe":"89,79","kev":1,"title":"Fake indexed CVE","vp":"Example CMS"},{"id":cve_index.id_to_int("CVE-2023-0001"),"pub":20230101,"mod":0,"state":0,"sev":2,"score":None,"ver":0,"vec":"","cwe":"","kev":0,"title":"","vp":""},{"id":cve_index.id_to_int("CVE-2022-0002"),"pub":20220101,"mod":0,"state":1,"sev":0,"score":None,"ver":0,"vec":"","cwe":"","kev":0,"title":"Rejected","vp":""}])
    connection.commit();connection.close()
class AdapterCase(unittest.TestCase):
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
    def tearDown(self):
        self.attack_patch.stop()
        security.clear_session_pin();common_db.set_locked(False)
        security._KDF=self.kdf
        self.isolated.stop()
class RegistryCoverageTests(unittest.TestCase):
    def test_every_registry_adapter_exists(self):
        for source in registry.SOURCES:
            if not source.adapter:continue
            with self.subTest(source.key):
                cls=profiles.load_component(source.adapter)
                self.assertIsNotNone(cls,source.adapter)
                self.assertTrue(issubclass(cls,contracts.SourceAdapter))
                self.assertIn(source.key,cls.source_keys)
                self.assertTrue(set(source.record_types)<=set(cls.record_types))
                self.assertEqual(cls,contracts.adapter_class(source.key))
    def test_child_sources_are_read_by_the_parent_adapter(self):
        for source in registry.SOURCES:
            if source.parent and source.readable:
                with self.subTest(source.key):self.assertIn(source.key,profiles.load_component(registry.decision(source.parent).adapter).source_keys)
class AdapterTests(AdapterCase):
    def test_every_record_is_valid_and_pending(self):
        results=run_all(full_context())
        for path,records in results.items():
            for record in records:
                with self.subTest(record.id):
                    self.assertEqual([],models.validate_record(record))
                    self.assertEqual("pending",record.review_status)
                    self.assertEqual(path,record.source["adapter"])
                    self.assertTrue(registry.is_readable(record.source["key"],True),record.source["key"])
                    self.assertEqual(record.id,models.stable_id(record.record_type,record.source["key"],record.source["natural_key"]))
                    self.assertEqual(record.content_hash,models.content_hash(record))
        counts={record_type:len(by_type(results,record_type)) for record_type in models.RECORD_TYPES}
        self.assertEqual({"note":5,"note_revision":1,"note_template":2,"command":2,"command_revision":2,"quick_space_item":1,"finding":2,"finding_template":1+len(builtin._report_templates.LIBRARY),"report":1,"report_section":1,"report_template":1+len(builtin._report_templates.BUILTIN),"report_revision":1,"evidence":1,"evidence_asset":1,"attachment_derivative":3,"cve":3,"attack_technique":3,"target_element":4+len(targets._element_rules.ELEMENT_MEANINGS),"target_observation":2,"chain":1+len(builtin._flow_demos.DEMOS),"ai_chat":1,"generated_example":0},counts)
    def test_no_target_values_loot_or_denied_fields_in_any_record(self):
        for record in flat(run_all(full_context())):
            for value in strings(record.to_dict()):
                for secret in FORBIDDEN:self.assertNotIn(secret.lower(),value.lower(),(record.id,secret))
                for denied in ("fake-watch","fake search","fake-job","sess-fake","fake@example.com","Fake Author","fake-provider","fake-client","rules_of_engagement\":\"Test"):self.assertNotIn(denied,value,(record.id,denied))
    def test_stable_ids_and_hashes_across_runs(self):
        first={record.id:record.content_hash for record in flat(run_all(full_context()))}
        second={record.id:record.content_hash for record in flat(run_all(full_context()))}
        self.assertEqual(first,second)
        other=flat(run_all(full_context(pseudonym_key=OTHER_KEY)))
        changed={record.id for record in other if record.id not in first}
        self.assertEqual({"target_observation"},{identifier.split(":",1)[0] for identifier in changed})
        self.assertEqual(models.stable_id("note","db:Notes","1"),next(record.id for record in other if record.title=="Kerberoasting" and record.record_type=="note"))
    def test_sources_are_never_changed(self):
        before=tree_hashes(self.dir)
        run_all(full_context())
        for path in ADAPTERS:adapter(path).count_records(full_context())
        self.assertEqual(before,tree_hashes(self.dir))
    def test_notes_keep_links_indexes_targets_and_commands(self):
        context=full_context()
        records={record.source["natural_key"]:record for record in notes.NotesAdapter().iter_records(context)}
        note=records["1"];pseudonym=context.target_entity("default",TARGET_IDS[0])
        self.assertEqual(["AD","Kerberos"],note.category_path);self.assertEqual(["kerberos","ad"],note.tags);self.assertEqual("html",note.content_format)
        self.assertEqual({notes.note_record_id(2),notes.note_record_id(3)},{item["target"] for item in relation(note,"links_to")})
        self.assertEqual([pseudonym],[item["target"] for item in relation(note,"tied_to_target")])
        self.assertEqual([base.record_key("command","db:Commands","1"),base.record_key("command","db:Commands","2")],[item["target"] for item in relation(note,"uses_command")])
        self.assertEqual(["cve:CVE-2020-1472"],[item["target"] for item in relation(note,"references_cve")])
        self.assertEqual(["attack:T1558.003"],[item["target"] for item in relation(note,"maps_to_attack")])
        self.assertEqual("2026-01-02T10:00:00Z",note.created_at);self.assertEqual("2026-01-03T11:00:00",note.updated_at)
        index=records["4"]
        self.assertTrue(index.attributes["index_note"])
        group={item["target"] for item in relation(index,"indexes") if item["attributes"]["rule"]=="group"}
        self.assertEqual({notes.note_record_id(1),notes.note_record_id(2),notes.note_record_id(3)},group)
        tied=[item for item in relation(index,"indexes") if item["attributes"]["rule"]=="target"]
        self.assertEqual([(notes.note_record_id(1),pseudonym)],[(item["target"],item["attributes"]["target_entity"]) for item in tied])
        self.assertIn('data-rule="target:'+pseudonym+'"',index.content);self.assertNotIn("note-index-title",index.content);self.assertIn("<p>between</p>",index.content)
        self.assertEqual("Untitled",records["5"].title);self.assertIsNone(records["5"].created_at)
    def test_note_relationships_follow_the_selection(self):
        context=full_context(source_keys=("db:Notes",))
        note=next(record for record in notes.NotesAdapter().iter_records(context) if record.source["natural_key"]=="1")
        self.assertEqual([],relation(note,"uses_command"));self.assertTrue(relation(note,"tied_to_target"))
    def test_revisions_templates_and_commands(self):
        context=full_context()
        revision=next(iter(notes.NoteRevisionsAdapter().iter_records(context)))
        self.assertEqual([{"type":"revision_of","target":notes.note_record_id(1),"attributes":{"action":"update"}}],revision.relationships)
        templates=list(notes.NoteTemplatesAdapter().iter_records(context))
        self.assertEqual(["tpl1","position:2"],[record.source["natural_key"] for record in templates])
        self.assertEqual({"malformed_row":1},self.adapter_skips(notes.NoteTemplatesAdapter,context))
        command=next(iter(commands.CommandsAdapter().iter_records(context)))
        self.assertEqual("Roast",command.title);self.assertEqual(["AD","Kerberos"],command.category_path)
        self.assertEqual(["Domain","User","IPv4"],command.attributes["placeholders"])
        self.assertEqual("GetUserSPNs.py {Domain}/{User} -dc-ip {IPv4} -request",command.attributes["command"]);self.assertEqual(("tool","normal","Request TGS tickets"),(command.attributes["command_type"],command.attributes["noise_level"],command.attributes["description"]))
        self.assertEqual([notes.note_record_id(1)],[item["target"] for item in relation(command,"part_of")])
        library=next(iter(commands.CommandLibraryAdapter().iter_records(context)))
        self.assertEqual(["nmap","recon"],library.tags);self.assertEqual("noisy",library.attributes["noise_level"])
        revisions={record.source["key"]:record for record in commands.CommandRevisionsAdapter().iter_records(context)}
        self.assertEqual(base.record_key("command","db:Commands","1"),relation(revisions["db:CommandsHistory"],"revision_of")[0]["target"])
        self.assertEqual(base.record_key("command","db:CommandsNotes","1"),relation(revisions["db:CommandsNotesHistory"],"revision_of")[0]["target"])
    def adapter_skips(self,cls,context):
        instance=cls();list(instance.iter_records(context))
        return instance.skipped
    def test_findings_keep_vulnerability_links_and_pseudonymous_targets(self):
        context=full_context()
        findings={record.source["natural_key"]:record for record in reports.FindingsAdapter().iter_records(context)}
        finding=findings["rpt1/f1"]
        self.assertEqual(reports.finding_record_id("rpt1","f1"),finding.id)
        self.assertEqual("critical",finding.severity)
        self.assertEqual([{"version":"3.1","vector":"CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H","score":9.8}],finding.scores["cvss"])
        self.assertEqual({"score":0.42,"basis":"max_of_cves","cve_ids":["CVE-2024-1234","CVE-2023-0001"]},finding.scores["epss"]);self.assertTrue(finding.scores["kev"])
        cves={item["target"]:item.get("attributes",{}) for item in relation(finding,"references_cve")}
        self.assertEqual({"cve:CVE-2024-1234":{"epss":0.42,"kev":True,"cvss_version":"3.1"},"cve:CVE-2023-0001":{"epss":0.1,"kev":False}},cves)
        self.assertEqual([{"type":"maps_to_attack","target":"attack:T1110.003","attributes":{"tactics":["Credential Access"]}}],relation(finding,"maps_to_attack"))
        self.assertEqual(["cwe:CWE-89"],[item["target"] for item in relation(finding,"has_cwe")]);self.assertEqual(["owasp:A03:2021"],[item["target"] for item in relation(finding,"has_owasp")])
        self.assertEqual([context.target_entity("default",TARGET_IDS[0])],[item["target"] for item in relation(finding,"affects_target")])
        self.assertEqual([{"type":"part_of","target":reports.report_record_id("rpt1"),"attributes":{"position":0}}],relation(finding,"part_of"))
        self.assertEqual([base.record_key("finding_template","db:FindingLibrary","lib1")],[item["target"] for item in relation(finding,"derived_from")])
        self.assertIn("<h2>Remediation</h2><p>Use prepared statements.</p>",finding.content)
        self.assertEqual(("<p>Use prepared statements.</p>","<p>Data can be read.</p>","open"),(finding.attributes["remediation"],finding.attributes["impact"],finding.attributes["status"]))
        self.assertIn({"kind":"url","value":"not a url"},finding.references)
        self.assertIsNone(findings["rpt1/f2"].severity);self.assertIsNone(findings["rpt1/f2"].scores)
    def test_reports_sections_templates_and_revisions(self):
        context=full_context()
        report=next(iter(reports.ReportsAdapter().iter_records(context)))
        self.assertEqual({"title":"Fake engagement report","status":"draft","report_type":"Internal Network Penetration Test","methodology":"PTES"},json.loads(report.content))
        self.assertEqual([base.record_key("report_template","builtin:report_templates.BUILTIN","internal_network")],[item["target"] for item in relation(report,"derived_from")])
        sections=list(reports.ReportSectionsAdapter().iter_records(context))
        self.assertEqual(["rpt1/sec1"],[record.source["natural_key"] for record in sections])
        self.assertEqual({"kind":"executive_summary","hidden":False,"position":0},sections[0].attributes)
        template=next(iter(reports.ReportTemplatesAdapter().iter_records(context)))
        self.assertEqual("Test only",template.attributes["rules_of_engagement"]);self.assertEqual([1],template.attributes["hidden_sections"])
        self.assertEqual([{"kind":"scope","title":"Scope","content":"<p>{{client}} scope</p>","hidden":False},{"kind":"custom","title":"Hidden","content":"","hidden":True}],template.attributes["sections"])
        revision=next(iter(reports.ReportRevisionsAdapter().iter_records(context)))
        self.assertEqual(reports.report_record_id("rpt1"),relation(revision,"revision_of")[0]["target"])
        snapshot=json.loads(revision.content)
        self.assertNotIn("targets",snapshot);self.assertNotIn("affected",snapshot["findings"][0]);self.assertNotIn("client",snapshot["meta"])
        self.assertIn("cve:CVE-2024-1234",[item["target"] for item in relation(revision,"references_cve")])
        library=next(iter(reports.FindingLibraryAdapter().iter_records(context)))
        self.assertEqual("4.0",library.scores["cvss"][0]["version"]);self.assertEqual(["Web Application"],library.category_path)
    def test_evidence_and_assets(self):
        context=full_context()
        items=list(evidence.EvidenceAdapter().iter_records(context))
        self.assertEqual(["ev1"],[record.source["natural_key"] for record in items])
        item=items[0]
        self.assertEqual("observed",item.assessment);self.assertEqual("SMB is open.",item.interpretation);self.assertEqual(["smb"],item.tags)
        self.assertEqual([{"type":"evidence_for","target":reports.finding_record_id("rpt1","f1"),"attributes":{"caption":"Fake scan output"}}],item.relationships)
        self.assertEqual("command_run",item.observations[0]["kind"]);self.assertEqual(0,item.attributes["exit_code"]);self.assertEqual(2,item.attributes["redacted"])
        self.assertEqual(("command","nmap -sV {IPv4}","2026-01-01T10:00:00Z"),(item.attributes["kind"],item.attributes["command"],item.attributes["started_at"]))
        asset=next(iter(evidence.EvidenceAssetsAdapter().iter_records(context)))
        self.assertEqual("Fake screenshot",asset.content);self.assertEqual("caption_only",asset.attributes["derivative"])
        self.assertEqual([reports.finding_record_id("rpt1","f1")],[item["target"] for item in relation(asset,"evidence_for")])
    def test_chains_are_declarative(self):
        context=full_context()
        chain=next(iter(chains.ChainsAdapter().iter_records(context)))
        body=json.loads(chain.content)
        self.assertFalse(chain.attributes["executable"]);self.assertEqual(1,chain.attributes["step_count"])
        self.assertEqual(body["graph"],chain.attributes["graph"]);self.assertEqual(body["steps"],chain.attributes["steps"])
        self.assertEqual([(base.record_key("command","db:CommandsNotes","1"),0),(base.record_key("command","db:Commands","1"),1)],[(item["target"],item["attributes"]["position"]) for item in relation(chain,"uses_command")])
        script=next(node for node in body["graph"]["nodes"] if node["type"]=="script")
        self.assertEqual({"language":"python","lines":2,"executable":False},script["script"])
        self.assertEqual("roast",body["caller"])
        demos=list(builtin.FlowDemosAdapter().iter_records(context))
        self.assertEqual(len(builtin._flow_demos.DEMOS),len(demos));self.assertTrue(all(record.source["origin"]=="builtin" for record in demos))
    def test_cve_and_attack_records(self):
        context=full_context()
        records=list(cve.CveRecordsAdapter().iter_records(context))
        self.assertEqual(["cve:CVE-2024-1234"],[record.entity_id for record in records])
        record=records[0]
        self.assertEqual(["3.1","2.0"],[entry["version"] for entry in record.scores["cvss"]])
        self.assertEqual({"score":0.42,"basis":"cve","cve_ids":["CVE-2024-1234"]},record.scores["epss"]);self.assertTrue(record.scores["kev"])
        self.assertEqual(["cve-terms","nvd-terms","cisa-kev","first-epss"],record.source["licenses"]);self.assertEqual("Patch it.",record.attributes["kev"]["required_action"])
        self.assertEqual((["Example CMS"],"2024-02-01"),(record.attributes["products"],record.attributes["published"]))
        self.assertEqual({"invalid_cve_id":1},self.adapter_skips(cve.CveRecordsAdapter,context))
        indexed=list(cve.CveIndexAdapter().iter_records(context))
        self.assertEqual(["cve:CVE-2023-0001","cve:CVE-2024-1234"],[item.entity_id for item in indexed])
        self.assertEqual(2,cve.CveIndexAdapter().count_records(context))
        self.assertEqual("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H",indexed[1].scores["cvss"][0]["vector"]);self.assertEqual(["CWE-89","CWE-79"],[item["value"] for item in indexed[1].references])
        self.assertEqual((["Example CMS"],"2024-02-01","published"),(indexed[1].attributes["products"],indexed[1].attributes["published"],indexed[1].attributes["status"]))
        techniques=list(cve.AttackTechniquesAdapter().iter_records(context))
        self.assertEqual(["attack:T1110","attack:T1110.003","attack:T1558.003"],[item.entity_id for item in techniques])
        self.assertEqual("99.1",techniques[0].source["version"]);self.assertEqual(["mitre-attack"],techniques[0].source["licenses"]);self.assertEqual("T1110",techniques[1].attributes["parent"]["id"])
    def test_targets_give_elements_and_pseudonymous_observations(self):
        context=full_context()
        elements=list(targets.TargetElementsAdapter().iter_records(context))
        self.assertEqual([("doc:target_values.json","IPv4"),("doc:target_values.json","Password"),("doc:Profiles/p1/target_values.json","Domain"),("doc:Profiles/p1/target_values.json","User")],[(record.source["key"],record.source["natural_key"]) for record in elements])
        self.assertEqual("IP address",elements[0].attributes["meaning"]);self.assertTrue(elements[1].attributes["manual"])
        observations=list(targets.TargetObservationsAdapter().iter_records(context))
        expected=[context.target_entity("default",TARGET_IDS[0]),context.target_entity("p1",TARGET_IDS[1])]
        self.assertEqual(expected,[record.relationships[0]["target"] for record in observations])
        self.assertEqual(expected,[record.source["natural_key"] for record in observations])
        self.assertEqual("445/tcp microsoft-ds Samba 4.x",observations[0].content);self.assertEqual({"port":445,"protocol":"tcp","service":"microsoft-ds","version":"Samba 4.x"},observations[0].observations[0]["attributes"])
        meanings=list(targets.ElementMeaningsAdapter().iter_records(context))
        self.assertEqual("{IPv4}",meanings[0].title)
    def test_old_targets_file_is_read_only_without_the_new_one(self):
        doc_store.remove(os.path.join(self.dir,"Targets.json"))
        context=full_context()
        observations=list(targets.TargetObservationsAdapter().iter_records(context))
        self.assertEqual([context.target_entity("default","old-target"),context.target_entity("p1",TARGET_IDS[1])],[record.source["natural_key"] for record in observations])
    def test_quick_space_chats_and_attachments(self):
        context=full_context()
        space=list(quick_space.QuickSpaceAdapter().iter_records(context))
        self.assertEqual([("<p>scratch pad</p>","html")],[(record.content,record.content_format) for record in space])
        chats=list(ai_chats.AiChatsAdapter().iter_records(context))
        self.assertEqual(["s1"],[record.source["natural_key"] for record in chats])
        self.assertEqual([{"role":"user","content":"How does kerberoasting work?"},{"role":"assistant","content":"It requests service tickets."}],json.loads(chats[0].content))
        self.assertEqual("doc:ai_sessions/s1.json",chats[0].source["key"])
        files={record.source["natural_key"]:record for record in attachments.AttachmentDerivativesAdapter().iter_records(context)}
        self.assertEqual({"1/aaaa1111.txt","1/bbbb2222.png","legacy.png"},set(files))
        self.assertEqual("fake nmap output for test",files["1/aaaa1111.txt"].content);self.assertEqual("",files["1/bbbb2222.png"].content)
        self.assertEqual([notes.note_record_id(1)],[item["target"] for item in relation(files["1/aaaa1111.txt"],"part_of")])
    def test_builtin_content(self):
        context=full_context()
        templates=list(builtin.BuiltinReportTemplatesAdapter().iter_records(context))
        self.assertTrue(all(record.source["licenses"]==["loya-community"] for record in templates))
        library={record.source["natural_key"]:record for record in builtin.BuiltinFindingLibraryAdapter().iter_records(context)}
        sqli=library["builtin-sqli"]
        self.assertEqual(["cwe:CWE-89"],[item["target"] for item in relation(sqli,"has_cwe")]);self.assertEqual("3.1",sqli.scores["cvss"][0]["version"])
    def test_selection_and_review_rules(self):
        self.assertEqual([],flat(run_all(full_context(source_keys=()))))
        with self.assertRaises(registry.SourceDenied):list(reports.FindingsAdapter().iter_records(full_context(include_review=False)))
        eligible=contracts.ExportContext(export_id="eligible",source_keys=tuple(source.key for source in registry.SOURCES if source.classification==registry.ELIGIBLE),pseudonym_key=KEY)
        for path in ADAPTERS:
            instance=adapter(path)
            if all(registry.decision(key).classification==registry.ELIGIBLE for key in instance.source_keys):
                for record in instance.iter_records(eligible):self.assertEqual(registry.ELIGIBLE,registry.decision(record.source["key"]).classification)
            else:
                with self.assertRaises(registry.SourceDenied):list(instance.iter_records(eligible))
        self.assertEqual(5,len(list(notes.NotesAdapter().iter_records(full_context(include_review=False,source_keys=("db:Notes",))))))
    def test_cancel_and_lock_stop_the_read(self):
        context=full_context();context.cancel()
        with self.assertRaises(contracts.ExportCancelled):list(notes.NotesAdapter().iter_records(context))
        context=full_context(is_locked=lambda:True)
        with self.assertRaises(contracts.ExportLocked):list(cve.CveIndexAdapter().iter_records(context))
        context=full_context();seen=[]
        with self.assertRaises(contracts.ExportCancelled):
            for record in notes.NotesAdapter().iter_records(context):
                seen.append(record)
                if len(seen)==2:context.cancel()
        self.assertEqual(2,len(seen))
        progress=[]
        list(notes.NotesAdapter().iter_records(full_context(progress=lambda stage,done,total:progress.append((stage,done,total)))))
        self.assertEqual(("read",5,None),progress[-1])
    def test_missing_pseudonym_key_is_a_readable_error(self):
        with self.assertRaises(ValueError):list(notes.NotesAdapter().iter_records(full_context(pseudonym_key=b"")))
@unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
class EncryptedAdapterTests(AdapterCase):
    encrypted=True
    def test_records_match_the_plain_install(self):
        self.assertTrue(common_db.encryption_configured())
        self.assertFalse(os.path.exists(os.path.join(self.dir,"Targets.json")))
        records=flat(run_all(full_context()))
        self.assertEqual(1,len([record for record in records if record.record_type=="ai_chat"]))
        self.assertIn("fake nmap output for test",[record.content for record in records if record.record_type=="attachment_derivative"])
        for record in records:
            self.assertEqual([],models.validate_record(record))
            for value in strings(record.to_dict()):
                for secret in FORBIDDEN:self.assertNotIn(secret.lower(),value.lower(),(record.id,secret))
        plain=IsolatedData();plain_dir=plain.start()
        try:
            common_db.set_session_key(None)
            with common_db.connection() as connection:common_db.ensure_schema(connection)
            seed(plain_dir)
            plain_records=flat(run_all(full_context()))
        finally:plain.stop()
        self.assertEqual({record.id:record.content_hash for record in plain_records},{record.id:record.content_hash for record in records})
    def test_sources_are_never_changed_while_encrypted(self):
        before=tree_hashes(self.dir)
        run_all(full_context())
        self.assertEqual(before,tree_hashes(self.dir))
    def test_locked_install_refuses_to_read(self):
        security.lock_now("test")
        with self.assertRaises(common_db.DatabaseLocked):list(notes.NotesAdapter().iter_records(full_context()))
if __name__=="__main__":unittest.main()
