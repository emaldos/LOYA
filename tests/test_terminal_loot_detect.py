import base64,json,logging,os,sqlite3,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import terminal_service as terminal
from Cores.Services import targets_service as ts
from Cores.Services import loot_service as loot
H32="8846f7eaee8fb117ad06bdd830b7586c"
SHA512CRYPT="$6$fakesalt$"+"F"*86
NETNTLMV2="fakeuser::EXAMPLE:1122334455667788:"+"a"*32+":"+"0101000000000000"+"b"*40
TGS="$krb5tgs$23$*svc_fake$EXAMPLE.TEST$MSSQLSvc/db01.example.test*$"+"1"*32+"$"+"2"*64
ASREP="$krb5asrep$23$fakeasrep@EXAMPLE.TEST:"+"e"*32+"$"+"f"*64
BCRYPT="$2b$12$"+"E"*53
PATTERN_SAMPLES={
    "password":("smbclient //host/share --password=FakeExamplePw1","",("password","","FakeExamplePw1")),
    "password flag":("mysql -u fakeroot -p FakeExamplePw2","",("password","fakeroot","FakeExamplePw2")),
    "user:password":("curl -u fakealice:FakeExamplePw3 https://example.test","",("password","fakealice","FakeExamplePw3")),
    "user%password":("smbclient //host/c -U fakebob%FakeExamplePw4","",("password","fakebob","FakeExamplePw4")),
    "ntlm hashes":("psexec.py -hashes aad3b435b51404eeaad3b435b51404ee:"+H32+" EXAMPLE/fake@192.0.2.5","",("hash","",H32)),
    "credential":("cat app.conf","api_key=fake_example_key_123\n",("token","","fake_example_key_123")),
    "authorization header":("curl -v https://example.test","> Authorization: Bearer fake.example.bearer\n",("token","","fake.example.bearer")),
    "private key":("cat id_fake","-----BEGIN OPENSSH PRIVATE KEY-----\nFAKEEXAMPLEKEYDATA\n-----END OPENSSH PRIVATE KEY-----\n",("key","","-----BEGIN OPENSSH PRIVATE KEY-----\nFAKEEXAMPLEKEYDATA\n-----END OPENSSH PRIVATE KEY-----")),
    "connection string":("psql","postgresql://fakedb:FakeExamplePw5@192.0.2.9/db\n",("password","fakedb","FakeExamplePw5")),
    "aws secret":("env","AWS_SECRET_ACCESS_KEY=FAKEEXAMPLEAWSSECRET1\n",("token","","FAKEEXAMPLEAWSSECRET1")),
    "password hash":("cat /etc/shadow","fakeroot:"+SHA512CRYPT+":19000:0:99999:7:::\n",("hash","fakeroot",SHA512CRYPT)),
    "aws access key":("cat app.conf","key AKIAIOSFODNN7EXAMPLE\n",("key","","AKIAIOSFODNN7EXAMPLE")),
    "github token":("cat app.conf","token ghp_FakeExampleToken0123456789abcdefABCD\n",("token","","ghp_FakeExampleToken0123456789abcdefABCD")),
    "slack token":("cat app.conf","slack xoxb-fake-example-token-1234\n",("token","","xoxb-fake-example-token-1234")),
    "google api key":("cat app.conf","google AIzaFakeExampleKey0123456789abcdefghijk\n",("key","","AIzaFakeExampleKey0123456789abcdefghijk")),
}
def detect(command,output):return terminal.detect_credentials(output,command)["items"]
def triple(item):return (item["kind"],item["username"],item["secret"])
class DetectionTests(unittest.TestCase):
    def test_every_secret_pattern_kind_is_covered_by_a_sample(self):
        self.assertEqual(sorted(set(label for _rx,label in terminal._SECRET_PATTERNS)),sorted(PATTERN_SAMPLES))
    def test_detection_returns_the_value_for_each_pattern_kind(self):
        for label,(command,output,expected) in PATTERN_SAMPLES.items():
            with self.subTest(label=label):
                items=detect(command,output)
                self.assertIn(expected,[triple(item) for item in items],items)
                self.assertNotIn(expected[2],json.dumps([item["masked"] for item in items]))
    def test_basic_authorization_is_decoded_to_user_and_password(self):
        header=base64.b64encode(b"fakecarol:FakeExamplePw6").decode()
        self.assertEqual([("password","fakecarol","FakeExamplePw6")],[triple(i) for i in detect("curl -v https://example.test","Authorization: Basic "+header+"\n")])
    def test_hash_types_are_identified(self):
        cases={
            "secretsdump.py":("Administrator:500:aad3b435b51404eeaad3b435b51404ee:"+H32+":::\n",("Administrator",H32,"NTLM",1000)),
            "responder":("[SMB] NTLMv2-SSP Hash     : "+NETNTLMV2+"\n",("fakeuser",NETNTLMV2,"NetNTLMv2",5600)),
            "GetUserSPNs.py":(TGS+"\n",("svc_fake",TGS,"Kerberos 5 TGS-REP etype 23",13100)),
            "GetNPUsers.py":(ASREP+"\n",("fakeasrep",ASREP,"Kerberos 5 AS-REP etype 23",18200)),
            "mysql":("fakeadmin|"+BCRYPT+"\n",("",BCRYPT,"bcrypt",3200)),
            "cat /etc/shadow":("fakeroot:"+SHA512CRYPT+":19000:0:99999:7:::\n",("fakeroot",SHA512CRYPT,"sha512crypt",1800)),
        }
        for command,(output,expected) in cases.items():
            with self.subTest(command=command):
                items=detect(command,output)
                self.assertEqual(1,len(items),items)
                item=items[0]
                self.assertEqual("hash",item["kind"])
                self.assertEqual(expected,(item["username"],item["secret"],item["hash_type"],item["hashcat_mode"]))
                self.assertNotIn(item["secret"],item["masked"])
    def test_help_text_placeholders_and_plain_output_find_nothing(self):
        self.assertEqual([],detect("tool --help","  -p PASSWORD   password to use\n  --password PASSWORD\n  -hashes LMHASH:NTHASH\n  password: ********\n  token=<token>\n  api_key=${API_KEY}\n"))
        self.assertEqual([],detect("md5sum file",H32+"  file\n"))
        self.assertEqual([],detect("nmap -p 80,443 192.0.2.5","PORT    STATE SERVICE\n80/tcp  open  http\n443/tcp open  https\n"))
        self.assertEqual([],detect("echo hi","hi\n"))
        self.assertEqual([],detect("",""))
    def test_password_flags_in_output_are_ignored(self):
        self.assertEqual([],detect("cat usage.txt","Use -p yourpassword to log in\n"))
    def test_same_secret_from_command_and_echo_is_listed_once(self):
        command="mysql -u fakeroot -p FakeExamplePw2"
        self.assertEqual(1,len(detect(command,"$ "+command+"\nERROR 1045\n")))
    def test_ansi_codes_are_stripped_before_detection(self):
        self.assertEqual([("token","","fake_example_key_9")],[triple(i) for i in detect("cat x","\x1b[32mtoken=fake_example_key_9\x1b[0m\n")])
    def test_detection_is_capped(self):
        output="".join("token=fake_example_value_%03d\n"%n for n in range(terminal.DETECT_ITEMS_MAX+20))
        self.assertEqual(terminal.DETECT_ITEMS_MAX,len(detect("cat x",output)))
    def test_redaction_is_unchanged_by_capture(self):
        text="mysql -u fakeroot -p FakeExamplePw2 && curl -u fakealice:FakeExamplePw3 https://x"
        captured=[]
        self.assertEqual(terminal.redact_secrets(text),terminal.redact_secrets(text,captured))
        self.assertEqual(sum(f["count"] for f in terminal.redact_secrets(text)[1]),len(captured))
    def test_masking_hides_short_and_long_values(self):
        self.assertEqual("********",terminal.mask_detected_secret("password","abc"))
        self.assertEqual("F********",terminal.mask_detected_secret("password","FakeExamplePw1"))
        self.assertEqual("8846...586c",terminal.mask_detected_secret("hash",H32))
class SaveTests(unittest.TestCase):
    SECRET="FakeExamplePw2"
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=ts.Store();store.add_key("IPv4",0)
        store.upsert_target(None,"fake-dc","live",{"IPv4":"192.0.2.5"})
        self.tid=next(t["id"] for t in ts.Store().targets if t["name"]=="fake-dc")
        from Cores.Bridge import api
        self.api=api.Api()
    def tearDown(self):
        common_db.set_locked(False);self.iso.stop()
    def files_contain(self,needle):
        for root,_dirs,files in os.walk(self.dir):
            for name in files:
                with open(os.path.join(root,name),"rb") as handle:
                    if needle.encode() in handle.read():return name
        return None
    def test_nothing_is_stored_until_the_save_click(self):
        terminal.start_job("job-fake-1","tab-1","cat notes.txt")
        items=self.api.terminal.detect_credentials("$ cat notes.txt\npassword: "+self.SECRET+"\n","cat notes.txt")["items"]
        terminal.finish_job("job-fake-1",0,"",100)
        self.assertEqual([self.SECRET],[i["secret"] for i in items])
        self.assertEqual([],loot.list_loot())
        self.assertIsNone(self.files_contain(self.SECRET))
        self.assertNotIn(self.SECRET,json.dumps(terminal.get_job("job-fake-1")))
    def test_save_stores_with_target_source_and_hash_type_and_dedupes(self):
        command="mysql -u fakeroot -p "+self.SECRET+" && cat /etc/shadow"
        items=self.api.terminal.detect_credentials("fakeroot:"+SHA512CRYPT+":19000:0:99999:7:::\n",command)["items"]
        self.assertEqual(2,len(items))
        res=self.api.loot.add_detected(items,self.tid,command)
        self.assertEqual((2,0),(res["added"],res["duplicates"]))
        self.assertNotIn(self.SECRET,json.dumps(res))
        stored=sorted(loot.list_loot(target_id=self.tid,reveal=True),key=lambda row:row["kind"])
        self.assertEqual([("hash","fakeroot",SHA512CRYPT,"sha512crypt",1800),("password","fakeroot",self.SECRET,"",None)],[(r["kind"],r["username"],r["secret"],r["hash_type"],r["hashcat_mode"]) for r in stored])
        self.assertTrue(all(r["source"].startswith("Terminal: mysql -u fakeroot -p [redacted]") for r in stored),[r["source"] for r in stored])
        self.assertTrue(all(self.SECRET not in r["source"] for r in stored))
        again=self.api.loot.add_detected(items[:1],self.tid,command)
        self.assertEqual((0,1),(again["added"],again["duplicates"]))
        self.assertEqual(2,len(loot.list_loot()))
    def test_a_bad_target_saves_nothing(self):
        items=detect("cat x","password: "+self.SECRET+"\n")
        with self.assertRaises(ValueError):self.api.loot.add_detected(items,"no-such-target","cat x")
        with self.assertRaises(ValueError):self.api.loot.add_detected([],self.tid,"cat x")
        with self.assertRaises(ValueError):self.api.loot.add_detected([{"kind":"password","secret":"FakeExample7"},{"kind":"nonsense","secret":"FakeExample8"}],self.tid,"cat x")
        self.assertEqual([],loot.list_loot())
    def test_values_never_reach_logs_or_the_audit(self):
        records=[]
        class Collect(logging.Handler):
            def emit(self,record):records.append(record.getMessage())
        handler=Collect(level=logging.DEBUG);root=logging.getLogger();previous=root.level
        root.addHandler(handler);root.setLevel(logging.DEBUG)
        from Cores.Services import security_service
        audits=[]
        original=security_service.log_audit_event
        def capture(*args,**kwargs):
            audits.append(json.dumps([str(a) for a in args]+[str(v) for v in kwargs.values()]))
            return original(*args,**kwargs)
        try:
            with mock.patch.object(security_service,"log_audit_event",side_effect=capture):
                command="mysql -u fakeroot -p "+self.SECRET
                terminal.start_job("job-fake-2","tab-1",command)
                items=self.api.terminal.detect_credentials("$ "+command+"\n",command)["items"]
                self.api.loot.add_detected(items,self.tid,command)
                terminal.finish_job("job-fake-2",0,"",10)
        finally:
            root.removeHandler(handler);root.setLevel(previous)
        self.assertTrue(audits)
        self.assertFalse([a for a in audits if self.SECRET in a],audits)
        self.assertFalse([r for r in records if self.SECRET in r],records)
        for folder,_dirs,files in os.walk(self.dir):
            for name in files:
                if name.endswith((".json",".jsonl",".log",".txt")):
                    with open(os.path.join(folder,name),encoding="utf-8",errors="replace") as handle:self.assertNotIn(self.SECRET,handle.read(),name)
    def test_new_bridge_methods_are_refused_while_locked(self):
        from Cores.Bridge import api
        common_db.set_locked(True)
        locked=api.Api()
        with self.assertRaises(ValueError):locked.terminal.detect_credentials("password: "+self.SECRET,"cat x")
        with self.assertRaises(ValueError):locked.loot.add_detected([{"kind":"password","secret":self.SECRET}],"","cat x")
        common_db.set_locked(False)
        self.assertEqual([],loot.list_loot())
if __name__=="__main__":unittest.main()
