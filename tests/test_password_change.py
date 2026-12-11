import gzip,json,os,secrets,string,tempfile,unittest
from unittest import mock
from _isolate import IsolatedData,ROOT
from Cores import common_db,crypto_store
from Cores.Update import health_check
from Cores.Services import security_service as sec
from Cores.Services import password_leak_service as leak
from tools import build_password_filter
SHORT="48219376"
LONG="blue-otter-harbor"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
FAKE_WORDS=["123456","password","iloveyou","princess","rockyou","abc123","nicole","daniel","babygirl","monkey"]
NOT_LISTED="Fixed-Test-Phrase-LOYA-7q!Vr2@zT6"
def random_password(length=20):
    alphabet=string.ascii_letters+string.digits+string.punctuation
    return "".join(secrets.choice(alphabet) for _ in range(length))
class DataCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.settings=os.path.join(self.dir,"settings.json")
        self._settings_path=health_check.settings_path
        health_check.settings_path=lambda:self.settings
        self._kdf=sec._KDF;sec._KDF=FAST_KDF
        self._warning=dict(sec._SHORT_PASSWORD_WARNING)
        sec._SHORT_PASSWORD_WARNING.update(pending=False,shown=False)
        sec.clear_session_pin();common_db.set_locked(False);sec._MCP_RESUME_PORT=None
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",("n","secret-note-body"))
    def tearDown(self):
        sec.clear_session_pin();common_db.set_locked(False);sec._KDF=self._kdf
        sec._SHORT_PASSWORD_WARNING.update(self._warning)
        health_check.settings_path=self._settings_path
        self.iso.stop()
    def data_files(self):
        found={}
        for folder,_,names in os.walk(self.dir):
            for name in names:
                path=os.path.join(folder,name)
                with open(path,"rb") as handle:found[path]=handle.read()
        return found
    def encrypt_with_short_password(self):
        with mock.patch.object(sec,"ENC_MIN_PIN",6):
            ok,message=sec.set_protection("encrypted",None,SHORT)
        self.assertTrue(ok,message)
        sec.lock_now("test")
class MinimumTests(DataCase):
    def test_new_password_needs_ten_with_encryption(self):
        self.assertEqual(10,sec.ENC_MIN_PIN)
        self.assertEqual(4,sec.MIN_PIN)
        ok,message=sec.set_protection("encrypted",None,"abcdefghi")
        self.assertFalse(ok);self.assertIn("10",message);self.assertIn("password",message)
        self.assertEqual("off",sec.protection_level())
        ok,message=sec.set_protection("encrypted",None,"abcdefghij")
        self.assertTrue(ok,message)
        self.assertFalse(sec.set_pin("short-pw9","abcdefghij")[0])
        self.assertEqual((True,"Password updated."),sec.set_pin(LONG,"abcdefghij"))
    def test_password_lock_keeps_the_plain_minimum(self):
        ok,message=sec.set_protection("pin",None,"4821")
        self.assertTrue(ok,message)
        self.assertIn("Password lock is on",message)
    def test_turning_encryption_on_with_a_short_password_asks_for_a_longer_one(self):
        self.assertTrue(sec.set_protection("pin",None,SHORT)[0])
        ok,message=sec.set_protection("encrypted",SHORT,None)
        self.assertFalse(ok);self.assertIn("at least 10",message)
class ShortPasswordWarningTests(DataCase):
    def test_a_short_existing_password_still_unlocks(self):
        self.encrypt_with_short_password()
        self.assertTrue(sec.is_locked())
        ok,message=sec.unlock(SHORT)
        self.assertTrue(ok,message)
        self.assertFalse(sec.is_locked())
    def test_the_flag_is_one_boolean_shown_once(self):
        self.encrypt_with_short_password()
        from Cores.Bridge.api import SecurityAPI
        api=SecurityAPI()
        before=self.data_files()
        self.assertTrue(api.unlock(SHORT))
        self.assertIs(True,api.short_password_warning())
        self.assertIs(False,api.short_password_warning(),"once per app start")
        sec.lock_now("test")
        self.assertTrue(api.unlock(SHORT))
        self.assertIs(False,api.short_password_warning(),"never again after it was shown")
        self.assertEqual({"pending":False,"shown":True},sec._SHORT_PASSWORD_WARNING)
        after=self.data_files()
        for path,content in after.items():
            if path in before and before[path]==content:continue
            self.assertNotIn(SHORT.encode("utf-8"),content,path)
            self.assertNotIn(b"short",content.lower(),path)
    def test_no_warning_before_an_unlock_or_for_a_long_password(self):
        self.assertIs(False,sec.take_short_password_warning())
        self.assertTrue(sec.set_protection("encrypted",None,LONG)[0])
        sec.lock_now("test")
        self.assertTrue(sec.unlock(LONG)[0])
        self.assertIs(False,sec.note_unlock_password(LONG))
        self.assertIs(False,sec.take_short_password_warning())
    def test_no_warning_without_encryption(self):
        self.assertTrue(sec.set_protection("pin",None,"4821")[0])
        self.assertIs(False,sec.note_unlock_password("4821"))
        self.assertIs(False,sec.take_short_password_warning())
    def test_a_wrong_password_sets_nothing(self):
        self.encrypt_with_short_password()
        from Cores.Bridge.api import SecurityAPI
        with self.assertRaises(ValueError):SecurityAPI().unlock("wrong-password")
        self.assertIs(False,sec.take_short_password_warning())
class LeakFilterTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_leak_")
        self.wordlist=os.path.join(self.folder,"words.txt")
        with open(self.wordlist,"wb") as handle:handle.write(("\r\n".join(FAKE_WORDS)+"\n").encode("latin-1")+"caf\xe9\n".encode("latin-1"))
        self.filter=os.path.join(self.folder,"words.bloom")
        self.bloom=build_password_filter.build(self.wordlist,self.filter,1000,0.001)
    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder,True)
    def test_the_filter_file_loads_with_its_header(self):
        loaded=leak.read_filter(self.filter)
        self.assertEqual((self.bloom.bit_count,self.bloom.hash_count,len(FAKE_WORDS)+1),(loaded.bit_count,loaded.hash_count,loaded.entry_count))
        with open(self.filter,"rb") as handle:header=json.loads(handle.readline())
        self.assertEqual({"format":"loya-bloom","version":1,"digest":"sha256","bits":loaded.bit_count,"hashes":loaded.hash_count,"entries":len(FAKE_WORDS)+1},header)
        with open(self.filter,"rb") as handle:body=handle.read()
        for word in FAKE_WORDS:self.assertNotIn(word.encode("latin-1"),body)
    def test_listed_words_hit_and_random_ones_do_not(self):
        with mock.patch.object(leak,"FILTER_PATH",self.filter),mock.patch.dict(leak._filter_state,{"loaded":False,"filter":None}),mock.patch.object(leak,"full_list_path",return_value=""):
            for word in ("123456","password","iloveyou"):self.assertEqual({"in_list":True,"source":"built-in"},leak.check_password(word))
            self.assertTrue(leak.check_password("caf\xe9")["in_list"],"a latin-1 line matches")
            self.assertEqual({"in_list":False,"source":"built-in"},leak.check_password(NOT_LISTED))
            self.assertEqual({"in_list":False,"source":"built-in"},leak.check_password(""))
    def test_full_list_is_used_when_configured(self):
        with mock.patch.object(leak,"FILTER_PATH",os.path.join(self.folder,"missing.bloom")),mock.patch.dict(leak._filter_state,{"loaded":False,"filter":None}),mock.patch.object(leak,"configured_list_path",return_value=self.wordlist):
            self.assertEqual({"in_list":True,"source":"full list"},leak.check_password("babygirl"))
            self.assertEqual({"in_list":False,"source":"full list"},leak.check_password(random_password()))
    def test_a_gzip_list_streams_too(self):
        packed=os.path.join(self.folder,"words.txt.gz")
        with open(self.wordlist,"rb") as source,gzip.open(packed,"wb") as target:target.write(source.read())
        self.assertEqual((True,True),leak.full_list_contains(packed,"monkey"))
        self.assertEqual((False,True),leak.full_list_contains(packed,random_password()))
    def test_the_time_limit_stops_the_scan(self):
        found,finished=leak.full_list_contains(self.wordlist,random_password(),seconds=-1)
        self.assertEqual((False,False),(found,finished))
        with mock.patch.object(leak,"FILTER_PATH",os.path.join(self.folder,"missing.bloom")),mock.patch.dict(leak._filter_state,{"loaded":False,"filter":None}),mock.patch.object(leak,"configured_list_path",return_value=self.wordlist),mock.patch.object(leak,"FULL_LIST_SECONDS",-1):
            self.assertEqual({"in_list":False,"source":"built-in"},leak.check_password(NOT_LISTED))
    def test_the_kali_paths_are_checked(self):
        self.assertEqual(("/usr/share/wordlists/rockyou.txt","/usr/share/wordlists/rockyou.txt.gz"),leak.SYSTEM_LIST_PATHS)
@unittest.skipUnless(os.path.isfile(leak.FILTER_PATH),"the built-in rockyou filter is not built yet (tools/build_password_filter.py)")
class BuiltInFilterTests(unittest.TestCase):
    def test_the_shipped_filter_loads(self):
        bloom=leak.read_filter(leak.FILTER_PATH)
        self.assertEqual(1000000,bloom.entry_count)
        self.assertLess(os.path.getsize(leak.FILTER_PATH),2600000)
    def test_common_passwords_are_in_it(self):
        bloom=leak.read_filter(leak.FILTER_PATH)
        for word in ("123456","password","iloveyou"):self.assertTrue(bloom.contains(word.encode("utf-8")),word)
        self.assertFalse(bloom.contains(NOT_LISTED.encode("utf-8")))
class LeakBridgeTests(DataCase):
    def test_the_bridge_returns_only_the_boolean_and_source_and_writes_nothing(self):
        folder=tempfile.mkdtemp(prefix="loya_leak_list_",dir=self.dir)
        wordlist=os.path.join(folder,"list.txt")
        with open(wordlist,"wb") as handle:handle.write(b"hunter2\nzq-loya-fake-entry-7731\n")
        from Cores.Bridge.api import SecurityAPI
        api=SecurityAPI()
        self.assertEqual(wordlist,leak.set_list_path(wordlist)["list_path"])
        self.assertEqual(wordlist,api.leak_list_settings()["full_list"])
        audit_before=sec.list_audit_events(500)
        before=self.data_files()
        result=api.password_leak_check("zq-loya-fake-entry-7731")
        self.assertEqual({"in_list":True,"source":"full list"},result)
        self.assertEqual({"in_list":False,"source":"full list"},api.password_leak_check("zq-loya-not-listed-5521"))
        self.assertEqual(before,self.data_files(),"a check writes nothing to the Data folder")
        self.assertEqual(audit_before,sec.list_audit_events(500),"a check is never audited")
        with open(self.settings,"r",encoding="utf-8") as handle:stored=json.load(handle)
        self.assertEqual({"list_path":wordlist},stored["password_check"],"only the path is stored")
        self.assertEqual("",api.clear_leak_list()["list_path"])
    def test_a_missing_list_file_is_refused(self):
        with self.assertRaises(ValueError):leak.set_list_path(os.path.join(self.dir,"nope.txt"))
    def test_the_check_is_open_only_while_unlocked(self):
        from Cores.Bridge import api as bridge
        self.assertNotIn("password_leak_check",bridge._LOCK_OPEN["security"])
        self.assertNotIn("short_password_warning",bridge._LOCK_OPEN["security"])
if __name__=="__main__":
    unittest.main()
