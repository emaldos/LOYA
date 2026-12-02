import contextlib,hashlib,io,os,re,shutil,subprocess,sys,tempfile,unittest
from unittest import mock
from _isolate import ROOT
from _fake_github import FakeGitHub,OTHER_SIGNING_KEY,build_package,patch_updater_for,sign_for_test,test_public_key_text
from Cores.Update import release_signature as signature
from Cores.Update import update_helpers as helpers
from Cores.Update import update_service as service
sys.path.insert(0,os.path.join(ROOT,"tools"))
import sign_release
PACKAGE=b"release package bytes"
NAME="LOYA-NG-v1.0.1.zip"
class SignatureTests(unittest.TestCase):
    def keys(self):return (test_public_key_text(),)
    def test_a_good_signature_passes(self):
        text=sign_for_test(NAME,PACKAGE).decode("ascii")
        self.assertTrue(signature.verify_signature(NAME,hashlib.sha256(PACKAGE).hexdigest(),text,keys=self.keys()))
    def test_another_key_is_refused(self):
        text=sign_for_test(NAME,PACKAGE,OTHER_SIGNING_KEY).decode("ascii")
        with self.assertRaises(signature.SignatureError) as caught:signature.verify_signature(NAME,hashlib.sha256(PACKAGE).hexdigest(),text,keys=self.keys())
        self.assertIn("refused",str(caught.exception))
    def test_another_package_or_name_is_refused(self):
        text=sign_for_test(NAME,PACKAGE).decode("ascii")
        for name,data in ((NAME,b"other bytes"),("LOYA-NG-v1.0.2.zip",PACKAGE)):
            with self.assertRaises(signature.SignatureError):signature.verify_signature(name,hashlib.sha256(data).hexdigest(),text,keys=self.keys())
    def test_garbage_and_missing_keys_are_refused(self):
        sha=hashlib.sha256(PACKAGE).hexdigest()
        for text in ("","not base64 !!","QUJD"):
            with self.assertRaises(signature.SignatureError):signature.verify_signature(NAME,sha,text,keys=self.keys())
        with self.assertRaises(signature.SignatureError) as caught:signature.verify_signature(NAME,sha,sign_for_test(NAME,PACKAGE).decode("ascii"),keys=())
        self.assertIn("no release signing key",str(caught.exception))
    def test_the_shipped_keys_are_public_ed25519_keys_only(self):
        import base64
        for text in signature.RELEASE_PUBLIC_KEYS:self.assertEqual(32,len(base64.b64decode(text,validate=True)))
        pem=re.compile(rb"-----BEGIN (?:ENCRYPTED )?"+b"PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{40,}")
        listed=subprocess.run(["git","ls-files","-z","--cached","--others","--exclude-standard"],cwd=ROOT,capture_output=True,check=True).stdout.decode("utf-8","replace").split("\0")
        for relative in listed:
            path=os.path.join(ROOT,relative)
            if not relative or not os.path.isfile(path) or os.path.getsize(path)>2*1024*1024:continue
            with open(path,"rb") as handle:self.assertIsNone(pem.search(handle.read()),relative)
class SigningToolTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_sign_")
        self.key_path=os.path.join(self.folder,"release.key")
        self.package=os.path.join(self.folder,NAME)
        with open(self.package,"wb") as handle:handle.write(PACKAGE)
    def tearDown(self):shutil.rmtree(self.folder,ignore_errors=True)
    def test_keygen_sign_and_verify(self):
        public=sign_release.create_key_pair(self.key_path,b"test passphrase")
        with open(self.key_path,"rb") as handle:self.assertIn(b"ENCRYPTED PRIVATE KEY",handle.read())
        with self.assertRaises(FileExistsError):sign_release.create_key_pair(self.key_path,b"test passphrase")
        path=sign_release.sign_package(self.package,self.key_path,b"test passphrase",embedded_keys=(public,))
        self.assertEqual(self.package+".sig",path)
        self.assertTrue(sign_release.verify_package(self.package,keys=(public,)))
        with open(self.package,"ab") as handle:handle.write(b"x")
        with self.assertRaises(signature.SignatureError):sign_release.verify_package(self.package,keys=(public,))
    def test_a_key_the_app_does_not_know_signs_nothing(self):
        sign_release.create_key_pair(self.key_path,b"test passphrase")
        with self.assertRaises(ValueError) as caught:sign_release.sign_package(self.package,self.key_path,b"test passphrase",embedded_keys=(test_public_key_text(),))
        self.assertIn("RELEASE_PUBLIC_KEYS",str(caught.exception))
        self.assertFalse(os.path.exists(self.package+".sig"))
    def test_wrong_passphrase_and_unsafe_places_are_refused(self):
        sign_release.create_key_pair(self.key_path,b"test passphrase")
        with self.assertRaises(ValueError):sign_release.load_private_key(self.key_path,b"wrong")
        with self.assertRaises(ValueError):sign_release.create_key_pair(os.path.join(ROOT,"release-test.key"),b"test passphrase")
        self.assertFalse(os.path.exists(os.path.join(ROOT,"release-test.key")))
        with self.assertRaises(ValueError):sign_release.create_key_pair(os.path.join(self.folder,"empty.key"),b"")
    def test_command_line(self):
        with mock.patch.dict(os.environ,{sign_release.PASSPHRASE_VARIABLE:"cli passphrase"}),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(0,sign_release.main(["keygen","--private-key",self.key_path]))
            public=signature.public_key_text(sign_release.load_private_key(self.key_path).public_key())
            with mock.patch.object(signature,"RELEASE_PUBLIC_KEYS",(public,)):
                self.assertEqual(0,sign_release.main(["sign",self.package,"--private-key",self.key_path]))
                self.assertEqual(0,sign_release.main(["verify",self.package]))
            self.assertEqual(1,sign_release.main(["verify",self.package]))
class UpdaterSignatureTests(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.mkdtemp(prefix="loya_upd_sig_")
        os.makedirs(os.path.join(self.root,"Cores","Update"))
        os.makedirs(os.path.join(self.root,"Data"))
        with open(os.path.join(self.root,"Cores","Update","CurrentVersion.info"),"w") as handle:handle.write("1.0.0\n")
        self.root_patch=mock.patch.object(helpers,"root_dir",lambda:__import__("pathlib").Path(self.root))
        self.root_patch.start()
        self.fake=FakeGitHub().start()
        self.undo=patch_updater_for(self.fake,helpers)
    def tearDown(self):
        self.undo();self.fake.stop()
        self.root_patch.stop()
        shutil.rmtree(self.root,ignore_errors=True)
    def stage_folder(self):return os.path.join(self.root,"Backups","PendingUpdate","v1.0.1")
    def assert_refused(self,expected):
        with self.assertRaises(service.UpdateError) as caught:service.stage_update(timeout=5)
        self.assertEqual("signature",caught.exception.kind)
        self.assertIn(expected,str(caught.exception))
        self.assertEqual("",service.get_update_state()["staged_version"])
        folder=self.stage_folder()
        self.assertEqual([],[name for name in (os.listdir(folder) if os.path.isdir(folder) else []) if name.endswith((".zip",".sig"))])
    def test_a_signed_release_is_staged_with_its_signature(self):
        package=build_package("1.0.1")
        self.fake.publish("1.0.1",package)
        out=service.stage_update(timeout=5)
        self.assertTrue(os.path.isfile(out["package"]["path"]+".sig"))
        self.assertTrue(signature.check_staged_signature(out["package"]["path"],NAME,out["package"]["sha256"]))
    def test_an_unsigned_release_is_refused(self):
        self.fake.publish("1.0.1",build_package("1.0.1"),signature=False)
        self.assert_refused("not signed")
    def test_a_release_signed_by_another_key_is_refused(self):
        self.fake.publish("1.0.1",build_package("1.0.1"),signature="other")
        self.assert_refused("does not match")
    def test_a_build_without_a_key_refuses_every_update(self):
        self.fake.publish("1.0.1",build_package("1.0.1"))
        with mock.patch.object(signature,"RELEASE_PUBLIC_KEYS",()):self.assert_refused("no release signing key")
    def test_a_staged_package_with_a_changed_signature_is_discarded(self):
        self.fake.publish("1.0.1",build_package("1.0.1"))
        out=service.stage_update(timeout=5)
        with open(out["package"]["path"]+".sig","w") as handle:handle.write(sign_for_test(NAME,b"other").decode("ascii"))
        result=service.launch_staged_update()
        self.assertFalse(result["ok"])
        self.assertIn("signature",result["error"])
        self.assertFalse(os.path.isdir(self.stage_folder()))
    def test_without_the_crypto_package_the_staged_check_trusts_the_first_check(self):
        self.fake.publish("1.0.1",build_package("1.0.1"))
        out=service.stage_update(timeout=5)
        with mock.patch.object(signature,"_public_keys",side_effect=signature.CryptoUnavailable("missing")):
            self.assertFalse(signature.check_staged_signature(out["package"]["path"],NAME,out["package"]["sha256"]))
        os.remove(out["package"]["path"]+".sig")
        with self.assertRaises(service.UpdateError):signature.check_staged_signature(out["package"]["path"],NAME,out["package"]["sha256"])
if __name__=="__main__":unittest.main()
