import json,os,re,sqlite3,unittest
from _isolate import ROOT,IsolatedData
from Cores import common_db,recycle_bin,secret_keys
from Cores.Services import targets_service as ts
from Cores.Services import loot_service as loot
from Cores.Services import hash_identify as hid
from Cores.Services import ai_service as ai
from Cores.Services import ai_chat_service as chat
from Cores.Bridge import mcp_app_tools as app
H32="8846f7eaee8fb117ad06bdd830b7586c"
SAMPLES={
    "NTLM":("Administrator:500:aad3b435b51404eeaad3b435b51404ee:"+H32+":::",1000),
    "NetNTLMv2":("alice::CORP:1122334455667788:"+"a"*32+":"+"0101000000000000"+"b"*40,5600),
    "NetNTLMv1":("alice::CORP:"+"c"*48+":"+"d"*48+":1122334455667788",5500),
    "Kerberos 5 AS-REP etype 23":("$krb5asrep$23$alice@CORP.EXAMPLE.COM:"+"e"*32+"$"+"f"*64,18200),
    "Kerberos 5 TGS-REP etype 23":("$krb5tgs$23$*svc_sql$CORP.EXAMPLE.COM$MSSQLSvc/db01.example.com*$"+"1"*32+"$"+"2"*64,13100),
    "MD5":("5f4dcc3b5aa765d61d8327deb882cf99",0),
    "SHA1":("5baa61e4c9b93f3f0682250b6cf8331b7ee68fd8",100),
    "SHA2-256":("5e884898da28047151d0e56f8dc6292773603d0d6aabbdd62a11ef721d1542d8",1400),
    "SHA2-512":("b109f3bbbc244eb82441917ed06d618b9008dd09b3befd1b5e07394c706a8bb980b1d7785e5976ec049b46df5f1326af5a2ea6d103fd07c95385ffab0cacbc86",1700),
    "bcrypt":("$2b$12$"+"A"*53,3200),
    "sha512crypt":("$6$saltsalt$"+"B"*86,1800),
    "md5crypt":("$1$saltsalt$"+"C"*22,500),
    "MSSQL (2005)":("0x0100"+"3"*48,132),
    "MSSQL (2012, 2014)":("0x0200"+"4"*136,1731),
    "MySQL4.1/MySQL5":("*"+"5"*40,300),
    "Domain Cached Credentials 2 (DCC2, MS Cache 2)":("$DCC2$10240#alice#"+"6"*32,2100),
}
OLD_RX={
    "mcp_app_tools":r"pass|pwd|secret|token|hash|ntlm|cookie|cred|api[ _-]?key|private[ _-]?key|ssh[ _-]?key|session[ _-]?(id|key)|bearer",
    "flow_service":r"pass|pwd|secret|token|hash|ntlm|cookie|cred|api[ _-]?key|private[ _-]?key|ssh[ _-]?key|session[ _-]?(id|key)|bearer",
    "dashboard_service":r"pass|secret|token|hash|key|cred|cookie|session|private|otp|pin",
    "report_export":r"pass|pwd|secret|token|hash|key|cred|cookie|session|private|otp|pin|user|login",
    "reports_service scope":r"pass|pwd|secret|token|hash|cred|cookie|key|user|login",
    "reports_service target":r"pass|pwd|secret|token|hash|key|cred|cookie|session|private|otp|pin|user|login",
    "targets.js":r"pass|secret|token|hash|key|cred|cookie|session|private|otp|pin",
}
KEYS=["Password","pwd","NTLM","NT_Hash","Api_Key","api key","Private_Key","SSH_Key","Session_ID","session","Bearer","Cookie","Creds","Token","Secret","PIN","OTP","Username","login","IPv4","URL","Domain","Ports","Host","Wordlist","DC_IP","Interface","Output"]
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=ts.Store();store.add_key("IPv4",0)
        store.upsert_target(None,"dc01","not_used",{"IPv4":"192.0.2.5"})
        self.tid=next(t["id"] for t in ts.Store().targets if t["name"]=="dc01")
    def tearDown(self):
        common_db.set_locked(False);ai.revoke_session_grant();self.iso.stop()
class MigrationTests(unittest.TestCase):
    def setUp(self):self.iso=IsolatedData();self.dir=self.iso.start()
    def tearDown(self):self.iso.stop()
    def test_old_database_gets_the_loot_table(self):
        path=common_db.db_path()
        con=sqlite3.connect(path);con.execute("CREATE TABLE Notes(id INTEGER PRIMARY KEY AUTOINCREMENT,note_name TEXT,group_name TEXT,tags TEXT,content TEXT,created_at TEXT,updated_at TEXT)");con.execute("PRAGMA user_version=18");con.commit();con.close()
        con=sqlite3.connect(path);common_db.ensure_schema(con)
        cols=[r[1] for r in con.execute("PRAGMA table_info(TargetLoot)")]
        version=con.execute("PRAGMA user_version").fetchone()[0]
        recorded=[r[0] for r in con.execute("SELECT version FROM SchemaMigrations")]
        con.close()
        self.assertGreaterEqual(common_db.DB_SCHEMA_VERSION,19);self.assertEqual(common_db.DB_SCHEMA_VERSION,version);self.assertIn(19,recorded)
        self.assertEqual(["id","profile_id","target_id","kind","username","secret","hash_type","hashcat_mode","source","note","verified","created_at","updated_at"],cols)
class HashIdentifyTests(unittest.TestCase):
    def test_every_listed_format(self):
        for name,(sample,mode) in SAMPLES.items():
            found=hid.identify(sample)
            self.assertTrue(found,name)
            self.assertIn((name,mode),[(c["name"],c["hashcat_mode"]) for c in found],name)
    def test_prefixed_formats_are_high_and_first(self):
        for name in ("bcrypt","NetNTLMv2","Kerberos 5 TGS-REP etype 23","sha512crypt"):
            top=hid.best(SAMPLES[name][0])
            self.assertEqual((name,"high"),(top["name"],top["confidence"]))
    def test_raw_md5_length_is_ambiguous_and_hint_ranks_ntlm(self):
        names=[c["name"] for c in hid.identify(H32)]
        self.assertEqual(["NTLM","MD5"],names[:2]);self.assertEqual("medium",hid.best(H32)["confidence"])
        self.assertEqual(("NTLM","high"),(hid.best(H32,"secretsdump output")["name"],hid.best(H32,"secretsdump output")["confidence"]))
        self.assertEqual("medium",hid.best(H32,"downloaded")["confidence"])
    def test_pwdump_line_splits_user_and_nt_hash(self):
        top=hid.best(SAMPLES["NTLM"][0])
        self.assertEqual(("Administrator",H32,"high"),(top["username"],top["value"],top["confidence"]))
    def test_not_a_hash(self):
        for text in ("","Winter2024!","hello world","x"*70000):self.assertEqual([],hid.identify(text))
class LootServiceTests(_Isolated):
    def test_add_identifies_and_dedupes(self):
        first=loot.add({"target_id":self.tid,"secret":SAMPLES["NTLM"][0],"source":"secretsdump"})
        item=first["item"]
        self.assertFalse(first["duplicate"])
        self.assertEqual(("hash","Administrator","NTLM",1000,"dc01"),(item["kind"],item["username"],item["hash_type"],item["hashcat_mode"],item["target_name"]))
        self.assertEqual("",item["secret"]);self.assertTrue(item["has_secret"])
        self.assertEqual(H32,loot.reveal(item["id"]))
        again=loot.add({"target_id":self.tid,"kind":"hash","username":"administrator","secret":H32.upper(),"note":"from SAM"})
        self.assertTrue(again["duplicate"]);self.assertEqual(item["id"],again["item"]["id"]);self.assertEqual("from SAM",again["item"]["note"])
        other=loot.add({"target_id":"","kind":"hash","username":"Administrator","secret":H32})
        self.assertFalse(other["duplicate"],"the same hash on another target (or none) is its own entry")
        self.assertEqual(2,len(loot.list_loot()));self.assertEqual(1,len(loot.list_loot(target_id=self.tid)));self.assertEqual(1,len(loot.list_loot(target_id="")))
    def test_kinds_validation_and_filters(self):
        loot.add({"username":"alice","secret":"Winter2024!","target_id":self.tid})
        loot.add({"username":"bob"})
        loot.add({"secret":"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.c2ln"})
        self.assertEqual({"password","username","token"},{i["kind"] for i in loot.list_loot()})
        self.assertEqual(["alice"],[i["username"] for i in loot.list_loot(kind="password")])
        self.assertEqual(["bob"],[i["username"] for i in loot.list_loot(query="BOB")])
        for bad in ({},{"kind":"bogus","secret":"x"},{"secret":"x","target_id":"nope"},{"secret":"x"*70000},{"secret":"x","kind":"hash","hashcat_mode":"abc"}):
            with self.assertRaises(ValueError):loot.add(bad)
    def test_update_verify_and_recycle_bin(self):
        item=loot.add({"username":"alice","secret":"Winter2024!","target_id":self.tid})["item"]
        self.assertTrue(loot.set_verified(item["id"],True)["verified"])
        changed=loot.update(item["id"],{"kind":"hash","secret":"5f4dcc3b5aa765d61d8327deb882cf99"})
        self.assertEqual(("hash","NTLM"),(changed["kind"],changed["hash_type"]))
        loot.add({"username":"bob","secret":"x"})
        with self.assertRaises(ValueError):loot.update(item["id"],{"kind":"password","username":"bob","secret":"x","target_id":""})
        loot.delete(item["id"])
        self.assertEqual(["bob"],[i["username"] for i in loot.list_loot()])
        entry=recycle_bin.list_entries(entity_type="loot")[0]
        self.assertEqual("Loot",recycle_bin.TYPE_LABELS["loot"])
        self.assertTrue(recycle_bin.restore_entry(entry["id"])[0])
        back=loot.get(item["id"],True)
        self.assertEqual(("alice","5f4dcc3b5aa765d61d8327deb882cf99",True),(back["username"],back["secret"],back["verified"]))
    def test_loot_lives_in_the_main_database_only(self):
        loot.add({"username":"alice","secret":"Winter2024!"})
        for root,_dirs,files in os.walk(self.dir):
            for name in files:
                if name.endswith((".json",".jsonl",".log")):
                    with open(os.path.join(root,name),encoding="utf-8",errors="replace") as handle:self.assertNotIn("Winter2024!",handle.read(),name)
        from Cores.Services import work_export
        self.assertEqual(work_export.MACHINE,work_export.CLASSIFICATION["db:TargetLoot"]["class"])
    def test_bridge_never_lists_secrets(self):
        from Cores.Bridge import api
        bridge=api.Api().loot
        item=bridge.add({"username":"alice","secret":"Winter2024!"})["item"]
        self.assertNotIn("Winter2024!",json.dumps(bridge.list({})))
        self.assertEqual("Winter2024!",bridge.reveal(item["id"]))
        self.assertEqual(("NTLM",1000),(bridge.identify(H32)[0]["name"],bridge.identify(H32)[0]["hashcat_mode"]))
        common_db.set_locked(True)
        with self.assertRaises(ValueError):api.Api().loot.list({})
class LootMcpTests(_Isolated):
    def call(self,tool,**args):
        ok,res=chat._call_tool(tool,args)
        if not ok:raise AssertionError(f"{tool} failed: {res}")
        return res
    def test_masked_unless_targets_secrets_allows(self):
        added=self.call("loot_add",username="alice",secret="Winter2024!",target_id=self.tid,source="hydra")
        self.assertEqual(app.MASK,added["item"]["secret"]);self.assertFalse(added["duplicate"])
        listed=self.call("loot_list")
        self.assertNotIn("Winter2024!",json.dumps(listed));self.assertEqual(1,listed["total"])
        ok,res=chat._call_tool("loot_list",{"reveal":True})
        self.assertFalse(ok);self.assertIn("Deny",str(res))
        ai.set_permission_levels({"targets_secrets":"allow"})
        self.assertIn("Winter2024!",json.dumps(self.call("loot_list",reveal=True)))
        self.assertNotIn("Winter2024!",json.dumps(self.call("loot_list")))
        self.assertIn("targets",app.ui_events)
    def test_recycle_list_hides_loot_secrets(self):
        item=loot.add({"username":"alice","secret":"Winter2024!"})["item"]
        loot.delete(item["id"])
        self.assertNotIn("Winter2024!",json.dumps(self.call("recycle_list")))
class LootViewTests(_Isolated):
    def test_csv_escapes_formulas_and_hides_secrets_unless_asked(self):
        bad=loot.add({"username":"=HYPERLINK(\"http://example.com\")","secret":"+cmd|' /C calc'!A0","source":"@SUM(1)","note":"  -2+3","target_id":self.tid})["item"]
        plain=loot.add({"username":"bob","secret":"Winter2024!"})["item"]
        items=loot.items_by_ids([bad["id"],plain["id"]],True)
        rows=list(__import__("csv").reader(loot.csv_text(items,True).splitlines()))
        self.assertEqual(list(loot.CSV_COLUMNS),rows[0])
        self.assertEqual(("dc01","'=HYPERLINK(\"http://example.com\")","'+cmd|' /C calc'!A0","'@SUM(1)","'-2+3"),(rows[1][0],rows[1][2],rows[1][3],rows[1][6],rows[1][7]))
        self.assertEqual(("bob","Winter2024!"),(rows[2][2],rows[2][3]))
        hidden=loot.csv_text(loot.items_by_ids([plain["id"]]),False)
        self.assertNotIn("Winter2024!",hidden);self.assertIn("[hidden]",hidden)
        for value in ("=1","+1","-1","@x","\tx","\rx","|x","%x"," =1"):self.assertTrue(loot.csv_cell(value).startswith("'"),value)
        self.assertEqual("10.0.0.5",loot.csv_cell("10.0.0.5"))
    def test_export_through_the_bridge_needs_the_pin_when_encrypted(self):
        from Cores.Bridge import api
        from Cores.Bridge import loot_api
        item=loot.add({"username":"bob","secret":"Winter2024!"})["item"]
        out=os.path.join(self.dir,"loot.csv")
        saved=api._save_dialog
        api._save_dialog=lambda window,label,ext,default:out
        configured=common_db.encryption_configured
        try:
            bridge=loot_api.LootAPI()
            self.assertEqual(1,bridge.export_csv([item["id"]],False)["count"])
            with open(out,encoding="utf-8-sig") as handle:self.assertNotIn("Winter2024!",handle.read())
            common_db.encryption_configured=lambda:True
            with self.assertRaises(ValueError):bridge.export_csv([item["id"]],True,None)
            self.assertEqual(1,bridge.export_csv([item["id"]],False)["count"])
            common_db.encryption_configured=configured
            bridge.export_csv([item["id"]],True)
            with open(out,encoding="utf-8-sig") as handle:self.assertIn("Winter2024!",handle.read())
            api._save_dialog=lambda window,label,ext,default:None
            self.assertIsNone(bridge.export_csv([item["id"]],False))
            with self.assertRaises(ValueError):bridge.export_csv([],False)
        finally:
            api._save_dialog=saved;common_db.encryption_configured=configured
    def test_add_to_report_as_credential_callouts(self):
        from Cores.Services import reports_service
        report=reports_service.create_report({"title":"ACME"})
        first=loot.add({"target_id":self.tid,"secret":SAMPLES["NTLM"][0],"source":"secretsdump","verified":True})["item"]
        second=loot.add({"username":"<script>x</script>","secret":"Winter2024!"})["item"]
        res=loot.add_to_report(report["id"],[first["id"],second["id"]])
        self.assertEqual(2,res["count"])
        section=next(s for s in reports_service.get_report(report["id"])["sections"] if s["id"]==res["section_id"])
        content=section["content"]
        self.assertEqual("Credentials",section["title"])
        self.assertEqual(2,content.count('data-callout="credential"'))
        self.assertIn("NTLM (hashcat 1000)",content);self.assertIn("dc01",content);self.assertIn("Administrator",content)
        self.assertNotIn("<script>",content)
        self.assertRegex(content,r'class="(note-secret|rpt-redact)"[^>]*>8846f7eaee8fb117ad06bdd830b7586c<')
        with self.assertRaises(ValueError):loot.add_to_report(report["id"],[])
class SharedSecretKeysTests(unittest.TestCase):
    def test_every_caller_masks_at_least_what_it_masked_before(self):
        from Cores.Services import flow_service,dashboard_service,report_export,reports_service
        new={"mcp_app_tools":app._SECRET_KEY_RX,"flow_service":flow_service._SECRET_KEY_RX,"dashboard_service":dashboard_service._SECRET_KEY_RX,"report_export":report_export._SECRET_KEY_RX,"reports_service scope":reports_service._SCOPE_SECRET_KEY_RE,"reports_service target":reports_service._TARGET_SECRET_KEY_RE}
        for name,rx in new.items():
            self.assertIn(rx,(secret_keys.SECRET_KEY_RX,secret_keys.IDENTITY_KEY_RX),name)
            old=re.compile(OLD_RX[name],re.I)
            for key in KEYS:
                if old.search(key):self.assertTrue(rx.search(key),f"{name} stopped masking {key}")
        for key in ("IPv4","URL","Domain","Ports","Host","Wordlist","DC_IP","Interface","Output"):
            self.assertFalse(secret_keys.is_identity_or_secret_key(key),key)
        for key in ("Password","PIN","NTLM","Bearer","Api_Key","Session_ID"):self.assertTrue(secret_keys.is_secret_key(key),key)
        self.assertFalse(secret_keys.is_secret_key("Username"));self.assertTrue(secret_keys.is_identity_or_secret_key("Username"))
    def test_javascript_copies_match_the_shared_list(self):
        def read(*parts):
            with open(os.path.join(ROOT,*parts),encoding="utf-8") as handle:return handle.read()
        self.assertIn("const TGT_SECRET_RX=/"+secret_keys.SECRET_KEY_PATTERN+"/i",read("UI","js","pages","targets.js"))
        self.assertIn("const LIVE_BADGE_SECRET_RX=/"+secret_keys.SECRET_KEY_PATTERN+"/i",read("UI","js","components","live-target-badge.js"))
        for parts in (("UI","js","pages","reporting_targets.js"),("UI","js","pages","reporting_findings.js")):
            self.assertIn("const SECRET_KEY_RX=/"+secret_keys.IDENTITY_KEY_PATTERN+"/i",read(*parts),parts[-1])
        self.assertIn("!/"+secret_keys.IDENTITY_KEY_PATTERN+"/i.test(k)",read("UI","js","pages","reporting.js"))
if __name__=="__main__":unittest.main()
