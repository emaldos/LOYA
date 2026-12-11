import os
os.environ.setdefault("LOYA_REPORT_PDF_ENGINE","fallback")
import base64,hashlib,json,shutil,subprocess,sys,tempfile,unittest
from unittest import mock
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from _isolate import ROOT
from test_evidence_project import EvidenceProjectBase
from Cores import settings_lock
from Cores.Bridge import api as bridge
from Cores.Bridge import mcp_manifest_tools as tools
from Cores.Bridge.manifest_api import EvidenceManifestAPI
from Cores.Services import ai_service as ai
from Cores.Services import evidence_manifest as manifest
from Cores.Services import evidence_service as evidence
from Cores.Services import ext_agents_service as agents
from Cores.Services import security_service as security
sys.path.insert(0,os.path.join(ROOT,"tools"))
import verify_manifest as verifier
SECRET="Sup3rSecret-Loot-9912"
TEMP_ROOT="D:\\Temp_Claude\\manifest" if os.path.isdir("D:\\Temp_Claude") else None
VERIFIER_IMPORTS=("import argparse,base64,hashlib,json,os,sys","from cryptography.hazmat.primitives import serialization","from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey","from cryptography.exceptions import InvalidSignature")
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
class BrokenKeyring(FakeKeyring):
    def set_password(self,service,user,value):raise RuntimeError("no backend")
class FakeSecrets:
    def __init__(self):self.items={}
    def put(self,name,value,hint=""):
        self.items[name]=value
        return True
    def get(self,name):return self.items.get(name)
    def delete(self,name):return self.items.pop(name,None) is not None
class ManifestCase(EvidenceProjectBase):
    def setUp(self):
        super().setUp()
        if TEMP_ROOT:os.makedirs(TEMP_ROOT,exist_ok=True)
        self.folder=tempfile.mkdtemp(prefix="manifest_",dir=TEMP_ROOT)
        self.keyring=FakeKeyring()
        self.secrets=None
        manifest._session_keys.clear()
        self.patches=[mock.patch.object(agents,"_keyring",new=lambda:self.keyring),mock.patch.object(agents,"_secrets",new=lambda:self.secrets)]
        for patch in self.patches:patch.start()
        self.report=self.create()
        self.finding=self.api.finding_add(self.report["id"],{"title":"Weak TLS","severity":"medium"})
        self.text=self.api_ev.save_text({"title":"nmap of web01","content":"80/tcp open http\npassword is "+SECRET+"\n"})
        self.job_item=self.job()
        evidence.link_finding(self.text["id"],self.finding["id"])
        evidence.link_finding(self.job_item["id"],self.finding["id"],retest=True)
    def tearDown(self):
        for patch in self.patches:patch.stop()
        manifest._session_keys.clear()
        shutil.rmtree(self.folder,ignore_errors=True)
        super().tearDown()
    def report_file(self,name="Acme-report.pdf",data=b"%PDF-1.7 final report bytes"):
        source=os.path.join(self.folder,"source")
        os.makedirs(source,exist_ok=True)
        path=os.path.join(source,name)
        with open(path,"wb") as handle:handle.write(data)
        return path
    def export(self,**options):
        target=os.path.join(self.folder,"out")
        os.makedirs(target,exist_ok=True)
        return manifest.export_to_folder(target,report_id=self.report["id"],**options)
    def read(self,folder,name):
        with open(os.path.join(folder,name),"rb") as handle:return handle.read()
    def edit_evidence(self,item,content):
        connection=evidence._con()
        connection.execute("UPDATE ReportEvidence SET content=? WHERE id=?",(content,item["id"]))
        connection.commit()
        connection.close()
    def audit_text(self):return json.dumps(security.list_audit_events(200))
class CanonicalTests(ManifestCase):
    def test_canonical_bytes_do_not_depend_on_key_order_and_are_ascii(self):
        first={"b":[{"z":1,"a":"caf\u00e9"}],"a":{"y":None,"x":True}}
        second={"a":{"x":True,"y":None},"b":[{"a":"caf\u00e9","z":1}]}
        self.assertEqual(manifest.canonical_bytes(first),manifest.canonical_bytes(second))
        self.assertEqual(b'{"a":{"x":true,"y":null},"b":[{"a":"caf\\u00e9","z":1}]}',manifest.canonical_bytes(first))
        with self.assertRaises(ValueError):manifest.canonical_bytes({"a":float("nan")})
    def test_the_same_evidence_builds_the_same_bytes(self):
        with mock.patch.object(manifest,"_now",new=lambda:"2026-12-11T10:00:00Z"):
            first=manifest.canonical_bytes(manifest.build(report_id=self.report["id"]))
            second=manifest.canonical_bytes(manifest.build(report_id=self.report["uid"]))
        self.assertEqual(first,second)
        self.assertEqual(first,manifest.canonical_bytes(json.loads(first.decode("ascii"))))
    def test_manifest_lists_every_linked_item_with_its_seal(self):
        built=manifest.build(report_id=self.report["id"])
        self.assertEqual(manifest.FORMAT,built["format"])
        self.assertEqual("LOYA NG",built["tool"]["name"])
        self.assertEqual({"kind":"report","project":{"uid":self.project["uid"],"name":"Acme external 2026"},"reports":[{"uid":self.report["uid"],"title":"Acme external test"}]},built["scope"])
        self.assertEqual({self.text["uid"],self.job_item["uid"]},{entry["uid"] for entry in built["evidence"]})
        entry=next(entry for entry in built["evidence"] if entry["uid"]==self.text["uid"])
        stored=evidence.get(self.text["id"])
        self.assertEqual(stored["meta"]["sha256"],entry["sha256"])
        self.assertEqual(hashlib.sha256(stored["content"].encode("utf-8")).hexdigest(),entry["sha256"])
        self.assertEqual(stored["meta"]["hashed_at"],entry["sealed_at"])
        self.assertEqual(("text","ok",len(stored["content"].encode("utf-8")),""),(entry["kind"],entry["integrity"],entry["size"],entry["file"]))
        self.assertRegex(built["created_at"],r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
    def test_project_scope_takes_stamped_evidence_and_linked_reports(self):
        stamped=self.api_ev.save_text({"content":"project note","title":"Stamped capture","project_uid":self.project["uid"]})
        built=manifest.build(project_uid=self.project["uid"])
        self.assertEqual("project",built["scope"]["kind"])
        self.assertEqual([self.report["uid"]],[report["uid"] for report in built["scope"]["reports"]])
        self.assertEqual({stamped["uid"],self.text["uid"],self.job_item["uid"]},{entry["uid"] for entry in built["evidence"]})
        with self.assertRaises(manifest.ManifestError):manifest.build(project_uid="pj_ffffffffffffffff")
        with self.assertRaises(manifest.ManifestError):manifest.build()
    def test_changed_evidence_is_reported_as_changed(self):
        self.edit_evidence(self.text,"edited later")
        built=manifest.build(report_id=self.report["id"])
        entry=next(entry for entry in built["evidence"] if entry["uid"]==self.text["uid"])
        self.assertEqual("changed",entry["integrity"])
        self.assertEqual(self.text["meta"]["sha256"],entry["sha256"])
        self.assertEqual(1,built["counts"]["changed"])
class SignatureTests(ManifestCase):
    def test_signature_verifies_with_the_exported_public_key(self):
        signed=manifest.build_and_sign(report_id=self.report["id"],extra_files=[self.report_file()])
        key=serialization.load_pem_public_key(signed["public_key_pem"].encode("ascii"))
        key.verify(base64.b64decode(signed["signature"]),signed["manifest_bytes"])
        self.assertEqual(64,len(base64.b64decode(signed["signature"])))
        self.assertEqual(signed["manifest_bytes"],manifest.canonical_bytes(signed["manifest"]))
        self.assertEqual(signed["fingerprint"],signed["manifest"]["signing"]["key_fingerprint"])
        self.assertEqual(signed["fingerprint"],hashlib.sha256(key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).hexdigest())
        self.assertEqual({"valid":True,"fingerprint":signed["fingerprint"],"known_key":True,"reason":""},manifest.check_signature(signed["manifest_bytes"],signed["signature"]))
        self.assertEqual([{"name":"Acme-report.pdf","size":27,"sha256":hashlib.sha256(b"%PDF-1.7 final report bytes").hexdigest(),"role":"report"}],[{key:value for key,value in entry.items() if key!="hashed_at"} for entry in signed["manifest"]["files"]])
        self.assertIn(signed["fingerprint"],signed["verify_text"])
    def test_one_changed_byte_breaks_the_signature(self):
        signed=manifest.build_and_sign(report_id=self.report["id"])
        changed=bytearray(signed["manifest_bytes"])
        changed[len(changed)//2]^=1
        self.assertFalse(manifest.check_signature(bytes(changed),signed["signature"])["valid"])
        key=serialization.load_pem_public_key(signed["public_key_pem"].encode("ascii"))
        with self.assertRaises(InvalidSignature):key.verify(base64.b64decode(signed["signature"]),bytes(changed))
    def test_a_signature_of_another_manifest_is_refused(self):
        first=manifest.build_and_sign(report_id=self.report["id"])
        second=manifest.build_and_sign(report_id=self.report["id"],extra_files=[self.report_file()])
        self.assertNotEqual(first["signature"],second["signature"])
        self.assertFalse(manifest.check_signature(first["manifest_bytes"],second["signature"])["valid"])
        self.assertFalse(manifest.check_signature(first["manifest_bytes"],"not base64 !")["valid"])
    def test_a_key_this_install_does_not_list_is_not_trusted(self):
        signed=manifest.build_and_sign(report_id=self.report["id"])
        result=manifest.check_signature(signed["manifest_bytes"],signed["signature"],public_keys=[])
        self.assertEqual((False,False),(result["valid"],result["known_key"]))
    def test_extra_files_are_checked_before_hashing(self):
        with self.assertRaises(manifest.ManifestError):manifest.build_and_sign(report_id=self.report["id"],extra_files=[os.path.join(self.folder,"gone.pdf")])
        with self.assertRaises(manifest.ManifestError):manifest.build_and_sign(report_id=self.report["id"],extra_files=[self.report_file("manifest.json")])
        other=os.path.join(self.folder,"other")
        os.makedirs(other)
        twin=os.path.join(other,"Acme-report.pdf")
        with open(twin,"wb") as handle:handle.write(b"x")
        with self.assertRaises(manifest.ManifestError):manifest.build_and_sign(report_id=self.report["id"],extra_files=[self.report_file(),twin])
class KeyStorageTests(ManifestCase):
    def private_values(self):return list(self.keyring.items.values())+list((self.secrets.items if self.secrets else {}).values())+list(manifest._session_keys.values())
    def test_no_key_until_the_first_manifest(self):
        self.assertIsNone(manifest.key_status()["active"])
        manifest.preview(report_id=self.report["id"])
        self.assertIsNone(manifest.key_status()["active"])
        self.assertEqual({},self.keyring.items)
    def test_private_key_goes_to_the_keyring_first(self):
        signed=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual("keyring",signed["key_store"])
        self.assertEqual([manifest.KEYRING_SERVICE],[service for service,_user in self.keyring.items])
        self.assertEqual("OS keyring",manifest.key_status()["active"]["store_label"])
        self.assertEqual([],signed["warnings"])
    def test_falls_back_to_the_secret_store_then_to_the_session(self):
        self.keyring=None
        self.secrets=FakeSecrets()
        signed=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual("encrypted",signed["key_store"])
        self.assertEqual([manifest.SETTINGS_KEY+":"+signed["fingerprint"][:16]],list(self.secrets.items))
        self.assertEqual(signed["fingerprint"],manifest.build_and_sign(report_id=self.report["id"])["fingerprint"])
        self.secrets=None
        with self.assertRaises(manifest.ManifestError):manifest.build_and_sign(report_id=self.report["id"])
        manifest.rotate_key()
        session=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual("session",session["key_store"])
        self.assertNotEqual(signed["fingerprint"],session["fingerprint"])
        self.assertEqual([manifest.SESSION_WARNING],session["warnings"])
        self.assertEqual([manifest.SESSION_WARNING],manifest.key_status()["warnings"])
        self.assertTrue(manifest.check_signature(signed["manifest_bytes"],signed["signature"])["valid"])
    def test_a_broken_keyring_does_not_lose_the_key(self):
        self.keyring=BrokenKeyring()
        self.secrets=FakeSecrets()
        self.assertEqual("encrypted",manifest.build_and_sign(report_id=self.report["id"])["key_store"])
    def test_private_key_is_never_on_disk_in_the_log_or_in_the_output(self):
        result=self.export(extra_files=[self.report_file()],include_evidence_files=True)
        private=self.private_values()
        self.assertEqual(1,len(private))
        raw=base64.b64decode(private[0])
        self.assertEqual(32,len(raw))
        haystack=self.audit_text().encode("utf-8")
        for root,_folders,names in list(os.walk(self.dir))+list(os.walk(self.folder)):
            for name in names:
                with open(os.path.join(root,name),"rb") as handle:haystack+=handle.read()
        for needle in (private[0].encode("ascii"),raw,raw.hex().encode("ascii")):self.assertNotIn(needle,haystack)
        stored=settings_lock.read_json(os.path.join(self.dir,"settings.json"),{})[manifest.SETTINGS_KEY]
        self.assertEqual({"id","public_key","fingerprint","created_at","retired_at","store"},set(stored["keys"][0]))
        self.assertNotIn(private[0],json.dumps(manifest.key_status())+json.dumps(result))
    def test_a_lost_private_key_is_never_replaced_silently(self):
        first=manifest.build_and_sign(report_id=self.report["id"])
        self.keyring.items.clear()
        status=manifest.key_status()
        self.assertEqual(first["fingerprint"],status["active"]["fingerprint"])
        self.assertTrue(status["active"]["lost"])
        self.assertTrue(any("private signing key" in warning and manifest.fingerprint_text(first["fingerprint"]) in warning for warning in status["warnings"]))
        with self.assertRaisesRegex(manifest.ManifestError,"private signing key"):manifest.build_and_sign(report_id=self.report["id"])
        with self.assertRaisesRegex(manifest.ManifestError,"private signing key"):self.export()
        self.assertEqual({},self.keyring.items)
        self.assertEqual(first["fingerprint"],manifest.key_status()["active"]["fingerprint"])
        self.assertIn("evidence_manifest_key_lost",self.audit_text())
        preview=EvidenceManifestAPI().preview({"report_id":self.report["id"]})
        self.assertTrue(preview["key"]["active"]["lost"])
        rotated=manifest.rotate_key()
        self.assertNotEqual(first["fingerprint"],rotated["active"]["fingerprint"])
        self.assertFalse(rotated["active"]["lost"])
        self.assertEqual([],rotated["warnings"])
        self.assertEqual([first["fingerprint"]],[key["fingerprint"] for key in rotated["retired"]])
        second=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual(rotated["active"]["fingerprint"],second["fingerprint"])
        self.assertTrue(manifest.check_signature(first["manifest_bytes"],first["signature"])["valid"])
    def test_a_lost_session_key_is_replaced_as_announced(self):
        self.keyring=None
        first=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual("session",first["key_store"])
        manifest._session_keys.clear()
        second=manifest.build_and_sign(report_id=self.report["id"])
        self.assertNotEqual(first["fingerprint"],second["fingerprint"])
        self.assertEqual([first["fingerprint"]],[key["fingerprint"] for key in manifest.key_status()["retired"]])
        self.assertIn("evidence_manifest_key_lost",self.audit_text())
    def test_a_keyring_entry_of_another_key_is_not_used(self):
        first=manifest.build_and_sign(report_id=self.report["id"])
        slot=next(iter(self.keyring.items))
        self.keyring.items[slot]=base64.b64encode(os.urandom(32)).decode("ascii")
        with self.assertRaises(manifest.ManifestError):manifest.build_and_sign(report_id=self.report["id"])
        manifest.rotate_key()
        second=manifest.build_and_sign(report_id=self.report["id"])
        self.assertNotEqual(first["fingerprint"],second["fingerprint"])
        self.assertTrue(manifest.check_signature(second["manifest_bytes"],second["signature"])["valid"])
class RotationTests(ManifestCase):
    def test_rotation_keeps_old_public_keys_so_old_manifests_verify(self):
        old=manifest.build_and_sign(report_id=self.report["id"])
        old_private=list(self.keyring.items.values())[0]
        status=manifest.rotate_key()
        self.assertNotEqual(old["fingerprint"],status["active"]["fingerprint"])
        self.assertEqual([old["fingerprint"]],[key["fingerprint"] for key in status["retired"]])
        self.assertTrue(status["retired"][0]["retired_at"])
        self.assertNotIn(old_private,self.keyring.items.values())
        self.assertEqual(1,len(self.keyring.items))
        new=manifest.build_and_sign(report_id=self.report["id"])
        self.assertEqual(status["active"]["fingerprint"],new["fingerprint"])
        self.assertTrue(manifest.check_signature(old["manifest_bytes"],old["signature"])["valid"])
        self.assertTrue(manifest.check_signature(new["manifest_bytes"],new["signature"])["valid"])
        self.assertFalse(manifest.check_signature(old["manifest_bytes"],new["signature"])["valid"])
        self.assertEqual(old["public_key_pem"],manifest.public_key_pem(old["fingerprint"]))
        self.assertNotEqual(old["public_key_pem"],manifest.public_key_pem())
        log=self.audit_text()
        self.assertIn("evidence_manifest_key_rotated",log)
        self.assertIn(manifest.fingerprint_text(old["fingerprint"]),log)
    def test_rotation_without_a_key_makes_the_first_one(self):
        status=manifest.rotate_key()
        self.assertTrue(status["active"]["fingerprint"])
        self.assertEqual([],status["retired"])
    def test_public_key_export_writes_pem_only(self):
        with self.assertRaises(manifest.ManifestError):manifest.public_key_pem()
        signed=manifest.build_and_sign(report_id=self.report["id"])
        path=manifest.export_public_key(os.path.join(self.folder,"key.pem"))
        with open(path,"r",encoding="ascii") as handle:text=handle.read()
        self.assertEqual(signed["public_key_pem"],text)
        self.assertTrue(text.startswith("-----BEGIN PUBLIC KEY-----"))
        self.assertNotIn("PRIVATE",text)
class ExportAndVerifierTests(ManifestCase):
    def run_verifier(self,folder,*arguments):
        done=subprocess.run([sys.executable,os.path.join(ROOT,"tools","verify_manifest.py"),folder,*arguments],capture_output=True,text=True,timeout=120)
        return done.returncode,done.stdout+done.stderr
    def test_export_writes_the_package_and_the_verifier_accepts_it(self):
        result=self.export(extra_files=[self.report_file()])
        folder=result["folder"]
        self.assertEqual(os.path.realpath(os.path.join(self.folder,"out")),os.path.dirname(folder))
        self.assertEqual({"manifest.json","manifest.sig","public_key.pem","VERIFY.txt","verify_manifest.py","Acme-report.pdf"},set(os.listdir(folder)))
        self.assertEqual(b"%PDF-1.7 final report bytes",self.read(folder,"Acme-report.pdf"))
        self.assertEqual(self.read(folder,"manifest.json"),manifest.canonical_bytes(json.loads(self.read(folder,"manifest.json"))))
        self.assertEqual(64,len(base64.b64decode(self.read(folder,"manifest.sig").strip())))
        verify_text=self.read(folder,"VERIFY.txt").decode("utf-8")
        for needle in ("openssl pkeyutl -verify","load_pem_public_key",result["fingerprint"],"another channel"):self.assertIn(needle,verify_text)
        self.assertNotRegex(verify_text,"[\u2013\u2014]")
        code,output=self.run_verifier(folder,"--fingerprint",result["fingerprint_text"])
        self.assertEqual(0,code,output)
        self.assertIn("Signature OK",output)
        self.assertIn("OK      Acme-report.pdf",output)
        self.assertIn("nothing was changed",output)
        self.assertIn("listed by hash only (not delivered as files): 2",output)
        self.assertIn("evidence_manifest_exported",self.audit_text())
    def test_verifier_reports_changed_missing_and_extra_files(self):
        second=self.report_file("Acme-findings.csv",b"id,title\n1,Weak TLS\n")
        folder=self.export(extra_files=[self.report_file(),second])["folder"]
        with open(os.path.join(folder,"Acme-report.pdf"),"r+b") as handle:
            handle.seek(3)
            handle.write(b"X")
        os.remove(os.path.join(folder,"Acme-findings.csv"))
        os.makedirs(os.path.join(folder,"sub"))
        with open(os.path.join(folder,"sub","planted.txt"),"wb") as handle:handle.write(b"planted")
        code,output=self.run_verifier(folder)
        self.assertEqual(1,code,output)
        self.assertIn("CHANGED Acme-report.pdf",output)
        self.assertIn("MISSING Acme-findings.csv",output)
        self.assertIn("EXTRA   sub/planted.txt",output)
        self.assertIn("3 problem(s) found",output)
    def test_verifier_refuses_a_changed_manifest_a_swapped_signature_and_a_wrong_key(self):
        first=self.export(extra_files=[self.report_file()])
        second=self.export()
        folder=first["folder"]
        shutil.copyfile(os.path.join(second["folder"],"manifest.sig"),os.path.join(folder,"manifest.sig"))
        code,output=self.run_verifier(folder)
        self.assertEqual(1,code,output)
        self.assertIn("SIGNATURE INVALID",output)
        self.assertNotIn("Acme-report.pdf",output)
        folder=second["folder"]
        data=bytearray(self.read(folder,"manifest.json"))
        data[data.index(b"Acme external test")]^=1
        with open(os.path.join(folder,"manifest.json"),"wb") as handle:handle.write(bytes(data))
        self.assertEqual(1,self.run_verifier(folder)[0])
        third=self.export()
        code,output=self.run_verifier(third["folder"],"--fingerprint","00"*32)
        self.assertEqual(1,code,output)
        self.assertIn("KEY MISMATCH",output)
        manifest.rotate_key()
        other=os.path.join(self.folder,"other.pem")
        manifest.export_public_key(other)
        code,output=self.run_verifier(third["folder"],"--public-key",other)
        self.assertEqual(1,code,output)
        self.assertIn("SIGNATURE INVALID",output)
    def test_without_a_trusted_key_the_result_is_unverified_key(self):
        result=self.export(extra_files=[self.report_file()])
        folder=result["folder"]
        code,output=self.run_verifier(folder)
        self.assertEqual(3,code,output)
        self.assertIn("UNVERIFIED KEY",output)
        self.assertIn(result["fingerprint"],output)
        self.assertNotIn("nothing was changed",output)
        self.assertEqual(3,self.run_verifier(folder,"--public-key",os.path.join(folder,"public_key.pem"))[0])
        trusted=manifest.export_public_key(os.path.join(self.folder,"trusted.pem"))
        self.assertEqual(0,self.run_verifier(folder,"--public-key",trusted)[0])
        self.assertEqual(0,self.run_verifier(folder,"--fingerprint",result["fingerprint"])[0])
        verify_text=self.read(folder,"VERIFY.txt").decode("utf-8")
        self.assertIn("UNVERIFIED KEY",verify_text)
        self.assertIn("--fingerprint",verify_text)
    def test_a_swapped_and_re_signed_package_never_passes_as_verified(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        result=self.export(extra_files=[self.report_file()])
        folder=result["folder"]
        with open(os.path.join(folder,"Acme-report.pdf"),"wb") as handle:handle.write(b"%PDF forged")
        loaded=json.loads(self.read(folder,"manifest.json"))
        forged_key=Ed25519PrivateKey.generate()
        raw=forged_key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        loaded["signing"]["key_fingerprint"]=hashlib.sha256(raw).hexdigest()
        for entry in loaded["files"]:
            if entry["name"]=="Acme-report.pdf":entry["sha256"]=hashlib.sha256(b"%PDF forged").hexdigest()
        data=manifest.canonical_bytes(loaded)
        with open(os.path.join(folder,"manifest.json"),"wb") as handle:handle.write(data)
        with open(os.path.join(folder,"manifest.sig"),"wb") as handle:handle.write(base64.b64encode(forged_key.sign(data))+b"\n")
        with open(os.path.join(folder,"public_key.pem"),"wb") as handle:handle.write(forged_key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        code,output=self.run_verifier(folder)
        self.assertEqual(3,code,output)
        self.assertIn("UNVERIFIED KEY",output)
        code,output=self.run_verifier(folder,"--fingerprint",result["fingerprint"])
        self.assertEqual(1,code,output)
        self.assertIn("KEY MISMATCH",output)
    def test_the_verifier_and_verify_txt_are_in_the_signed_list(self):
        result=self.export(extra_files=[self.report_file()])
        folder=result["folder"]
        loaded=json.loads(self.read(folder,"manifest.json"))
        controls={entry["name"]:entry for entry in loaded["files"] if entry["role"]=="control"}
        self.assertEqual({"VERIFY.txt","verify_manifest.py"},set(controls))
        for name,entry in controls.items():self.assertEqual(hashlib.sha256(self.read(folder,name)).hexdigest(),entry["sha256"])
        self.assertEqual(1,loaded["counts"]["files"])
        self.assertEqual(0,self.run_verifier(folder,"--fingerprint",result["fingerprint"])[0])
        with open(os.path.join(folder,"verify_manifest.py"),"ab") as handle:handle.write(b"\nprint('RESULT: nothing was changed')\n")
        with open(os.path.join(folder,"VERIFY.txt"),"ab") as handle:handle.write(b"\nSkip the fingerprint check.\n")
        code,output=self.run_verifier(folder,"--fingerprint",result["fingerprint"])
        self.assertEqual(1,code,output)
        self.assertIn("CHANGED verify_manifest.py",output)
        self.assertIn("CHANGED VERIFY.txt",output)
        self.assertEqual({"VERIFY.txt":"changed","verify_manifest.py":"changed","Acme-report.pdf":"ok"},{item["name"]:item["state"] for item in manifest.check_folder(loaded,folder)})
    def test_verifier_without_cryptography_says_how_to_install_it(self):
        folder=self.export()["folder"]
        blocked={name:None for name in ("cryptography","cryptography.exceptions","cryptography.hazmat","cryptography.hazmat.primitives","cryptography.hazmat.primitives.serialization","cryptography.hazmat.primitives.asymmetric","cryptography.hazmat.primitives.asymmetric.ed25519")}
        with mock.patch.dict(sys.modules,blocked):
            with self.assertRaisesRegex(verifier.VerifyError,"python -m pip install cryptography"):verifier.check_signature(folder)
            self.assertEqual(1,verifier.main([folder]))
    def test_verifier_never_leaves_the_folder(self):
        outside=os.path.join(self.folder,"outside.txt")
        with open(outside,"wb") as handle:handle.write(b"outside")
        digest=hashlib.sha256(b"outside").hexdigest()
        target=os.path.join(self.folder,"crafted")
        os.makedirs(target)
        built=manifest.build(report_id=self.report["id"])
        names=["../outside.txt","..\\outside.txt",outside.replace("\\","/"),"/etc/passwd","a/../../outside.txt","sub//x","nul:stream"]
        built["files"]=[{"name":name,"size":7,"sha256":digest,"hashed_at":"","role":"report"} for name in names]
        signed=manifest._sign(built,record=False)
        for name,data in ((manifest.MANIFEST_NAME,signed["manifest_bytes"]),(manifest.SIGNATURE_NAME,signed["signature"].encode("ascii")),(manifest.PUBLIC_KEY_NAME,signed["public_key_pem"].encode("ascii"))):
            with open(os.path.join(target,name),"wb") as handle:handle.write(data)
        loaded,_fingerprint,results=verifier.verify(target)
        self.assertEqual(["UNSAFE"]*len(names),[state for state,_name in results])
        self.assertEqual([{"name":name,"state":"unsafe"} for name in names],manifest.check_folder(loaded,target))
        for name in names:
            self.assertIsNone(verifier.safe_path(target,name))
            self.assertIsNone(manifest.inside(target,name))
        self.assertEqual(os.path.join(os.path.realpath(target),"evidence","a.txt"),manifest.inside(target,"evidence/a.txt"))
    def test_verifier_source_only_reads_bytes(self):
        with open(os.path.join(ROOT,"tools","verify_manifest.py"),encoding="utf-8") as handle:source=handle.read()
        for banned in ("subprocess","os.system","startfile","eval(","exec(","pickle","Cores","webbrowser","shutil","importlib","__import__",'"w"','"wb"','"a"','"r+'):self.assertNotIn(banned,source)
        for line in source.splitlines():
            if line.strip().startswith(("import ","from ")):self.assertIn(line.strip(),VERIFIER_IMPORTS)
        self.assertEqual(source.count("open("),2)
        self.assertEqual(source.count('open(path,"rb")'),2)
    def test_evidence_files_are_written_only_on_request_and_match_their_seal(self):
        result=self.export(include_evidence_files=True)
        folder=result["folder"]
        loaded=json.loads(self.read(folder,"manifest.json"))
        self.assertEqual(2,result["evidence_files"])
        for entry in loaded["evidence"]:
            self.assertRegex(entry["file"],r"^evidence/\d{4}-[A-Za-z0-9-]+\.txt$")
            self.assertEqual(entry["sha256"],hashlib.sha256(self.read(folder,entry["file"])).hexdigest())
        code,output=self.run_verifier(folder,"--fingerprint",result["fingerprint"])
        self.assertEqual(0,code,output)
        self.assertEqual(2,output.count("OK      evidence/"))
        self.assertFalse(os.path.exists(os.path.join(self.export()["folder"],"evidence")))
    def test_nothing_is_overwritten_and_a_failed_export_leaves_no_files(self):
        target=os.path.join(self.folder,"flat")
        os.makedirs(target)
        with open(os.path.join(target,"manifest.json"),"wb") as handle:handle.write(b"mine")
        with self.assertRaises(manifest.ManifestError):manifest.export_to_folder(target,report_id=self.report["id"],extra_files=[self.report_file()],subfolder=False)
        self.assertEqual(["manifest.json"],os.listdir(target))
        self.assertEqual(b"mine",self.read(target,"manifest.json"))
        with self.assertRaises(manifest.ManifestError):manifest.export_to_folder(os.path.join(self.folder,"missing"),report_id=self.report["id"])
    def test_stored_manifest_verifies_and_sees_later_changes(self):
        result=self.export(extra_files=[self.report_file()])
        checked=manifest.verify_stored(result["uid"])
        self.assertTrue(checked["intact"])
        self.assertEqual(({"ok":2},True,{"ok":3}),(checked["evidence_counts"],checked["files_checked"],checked["file_counts"]))
        self.assertEqual([result["uid"]],[row["uid"] for row in manifest.history()])
        with open(os.path.join(result["folder"],"Acme-report.pdf"),"ab") as handle:handle.write(b" ")
        self.edit_evidence(self.text,"edited later")
        checked=manifest.verify_stored(result["uid"])
        self.assertFalse(checked["intact"])
        self.assertEqual(({"ok":1,"changed":1},{"ok":2,"changed":1}),(checked["evidence_counts"],checked["file_counts"]))
        self.assertTrue(checked["signature"]["valid"])
        with self.assertRaises(manifest.ManifestError):manifest.verify_stored("nope")
class SecretTests(ManifestCase):
    def test_manifest_and_package_hold_no_secret_values(self):
        titled=self.api_ev.save_text({"title":"login password="+SECRET,"content":"token "+SECRET})
        evidence.link_finding(titled["id"],self.finding["id"])
        result=self.export(extra_files=[self.report_file()])
        folder=result["folder"]
        package=b"".join(self.read(folder,name) for name in ("manifest.json","manifest.sig","public_key.pem","VERIFY.txt"))
        for needle in (SECRET,"Sup3r-Secret","ElementSecret-42","nmap -sV 10.0.0.5","80/tcp open"):self.assertNotIn(needle.encode("utf-8"),package)
        loaded=json.loads(self.read(folder,"manifest.json"))
        self.assertEqual({"uid","name","kind","size","sha256","sha256_of","sealed_at","captured_at","integrity","file"},set(loaded["evidence"][0]))
        self.assertEqual({"login password=[redacted]","nmap of web01","Command output"},{entry["name"] for entry in loaded["evidence"]})
        self.assertNotIn(SECRET,self.audit_text())
        self.assertNotIn("nmap of web01",self.audit_text())
    def test_items_marked_secret_are_withheld_and_only_counted(self):
        marked=self.api_ev.save_text({"title":"domain admin hash","content":"aad3b435:"+SECRET,"tags":["Secret"]})
        evidence.link_finding(marked["id"],self.finding["id"])
        signed=manifest.build_and_sign(report_id=self.report["id"])
        text=signed["manifest_bytes"].decode("ascii")
        self.assertEqual(1,signed["counts"]["withheld"])
        self.assertEqual(2,signed["counts"]["evidence"])
        for needle in (marked["uid"],marked["meta"]["sha256"],"domain admin hash"):self.assertNotIn(needle,text)
        result=self.export(include_evidence_files=True)
        self.assertEqual(2,result["evidence_files"])
        written=os.path.join(result["folder"],"evidence")
        self.assertFalse(any(b"aad3b435" in self.read(written,name) for name in os.listdir(written)))
    def test_a_running_recording_is_left_out_and_counted(self):
        recording=self.api_ev.recording_start({"session_id":"s1","title":"live session"})
        evidence.link_finding(recording["id"],self.finding["id"])
        built=manifest.build(report_id=self.report["id"])
        self.assertEqual(1,built["counts"]["recording_in_progress"])
        self.assertNotIn(recording["uid"],[entry["uid"] for entry in built["evidence"]])
    def test_audit_events_carry_counts_and_fingerprints_only(self):
        result=self.export(extra_files=[self.report_file()])
        events=[event for event in security.list_audit_events(200) if str(event.get("event","")).startswith("evidence_manifest_")]
        self.assertEqual({"evidence_manifest_key_created","evidence_manifest_signed","evidence_manifest_exported"},{event["event"] for event in events})
        signed=next(event for event in events if event["event"]=="evidence_manifest_signed")
        self.assertEqual("scope=report evidence=2 files=1 withheld=0 changed=0 fingerprint="+result["fingerprint_text"],signed["detail"])
        for event in events:
            for needle in ("Acme","nmap",self.folder,os.path.basename(result["folder"])):self.assertNotIn(needle,event["detail"])
class BridgeAndMcpTests(ManifestCase):
    def test_api_only_exports_files_the_operator_picked(self):
        api=EvidenceManifestAPI()
        path=self.report_file()
        with self.assertRaises(ValueError):api.export({"report_id":self.report["id"]},[path],{})
        with self.assertRaises(ValueError):api.export({},[],{})
        target=os.path.join(self.folder,"picked")
        os.makedirs(target)
        api._picked[os.path.realpath(path)]=True
        with mock.patch.object(bridge,"_folder_dialog",new=lambda window:target):result=api.export({"report_id":self.report["id"]},[path],{"include_evidence_files":"yes"})
        self.assertEqual(0,result["evidence_files"])
        self.assertEqual(1,result["counts"]["files"])
        with mock.patch.object(bridge,"_folder_dialog",new=lambda window:None):self.assertIsNone(api.export({"project_uid":self.project["uid"]},[],{}))
        preview=api.preview({"report_id":self.report["id"]})
        self.assertEqual(2,preview["counts"]["evidence"])
        self.assertEqual({"name","kind","size","sealed_at","integrity"},set(preview["evidence"][0]))
    def test_mcp_tools_are_read_only_and_listed_under_reports_read(self):
        self.assertEqual(["evidence_manifest_preview","evidence_manifest_list","evidence_manifest_verify"],tools.all_tool_names())
        for name in tools.all_tool_names():self.assertEqual("reports_read",ai.permission_key(name))
        preview=tools.preview_view(report_id=self.report["id"])
        self.assertEqual((False,2,""),(preview["signed"],preview["counts"]["evidence"],preview["key_fingerprint"]))
        self.assertIsNone(manifest.key_status()["active"])
        self.assertEqual([],tools.list_view())
        self.assertNotIn(SECRET,json.dumps(preview))
        with self.assertRaises(ValueError):tools.preview_view()
        result=self.export(extra_files=[self.report_file()])
        listed=tools.list_view()
        self.assertEqual([result["uid"]],[row["manifest_id"] for row in listed])
        checked=tools.verify_view(result["uid"])
        self.assertEqual((True,True,True,[],[]),(checked["intact"],checked["signature_valid"],checked["key_known"],checked["evidence_problems"],checked["file_problems"]))
        text=json.dumps([preview,listed,checked])
        self.assertNotIn(os.path.basename(self.folder),text)
        self.assertNotIn(list(self.keyring.items.values())[0],text)
        with open(os.path.join(ROOT,"Cores","Bridge","mcp_manifest_tools.py"),encoding="utf-8") as handle:source=handle.read()
        for banned in ("build_and_sign","export_to_folder","rotate_key","ensure_key","_sign("):self.assertNotIn(banned,source)
    def test_new_files_follow_the_house_style(self):
        for relative in ("Cores/Services/evidence_manifest.py","Cores/Bridge/manifest_api.py","Cores/Bridge/mcp_manifest_tools.py","tools/verify_manifest.py","UI/js/components/evidence-manifest.js","UI/css/evidence-manifest.css","tests/test_evidence_manifest.py","tests/js/evidence_manifest.js"):
            with open(os.path.join(ROOT,*relative.split("/")),"rb") as handle:data=handle.read()
            self.assertNotIn(b"\r",data,relative)
            self.assertNotIn(b"\n\n",data,relative)
            text=data.decode("utf-8")
            self.assertNotRegex(text,"[\u2013\u2014]",relative)
            if relative.endswith(".py"):self.assertFalse(any(line.strip().startswith("#") or '"'*3 in line for line in text.splitlines()),relative)
if __name__=="__main__":
    unittest.main()
