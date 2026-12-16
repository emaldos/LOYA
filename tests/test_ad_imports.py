import base64,io,json,os,sqlite3,unittest,zipfile
from _isolate import IsolatedData,ROOT
from Cores import common_db,doc_store,target_profiles
from Cores.Services import graph_service as graph
from Cores.Services import scan_import as si
from Cores.Services import targets_service as ts
from Cores.Services.profiles import catalog,import_log
from Cores.Services.profiles.importers import active_directory,bloodhound,kerberos
FOLDER=os.path.join(ROOT,"tests","fixtures","importers","ad")
DOMAIN_SID="S-1-5-21-1111-2222-3333"
def raw(name):
    with open(os.path.join(FOLDER,name),"rb") as handle:return handle.read()
def text(name):return si.read_file(os.path.join(FOLDER,name))
def by_title(records,field,title):return next(item for item in records if item["fields"][field]==title)
def zipped(members):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
        for name,body in members:archive.writestr(name,body)
    return active_directory.binary_text(buffer.getvalue(),si.BINARY_MAX)
def users_json(name="CAROL@DEMO.LOCAL",sid=DOMAIN_SID+"-1300"):return json.dumps({"data":[{"ObjectIdentifier":sid,"Properties":{"name":name,"domain":"DEMO.LOCAL","enabled":True},"Aces":[]}],"meta":{"type":"users","count":1,"version":5}})
class ParserTests(unittest.TestCase):
    def test_each_format_is_detected(self):
        expected={"bloodhound.zip":"bloodhound","bloodhound_users.json":"bloodhound","alice_tgt.kirbi":"kerberos","bob.ccache":"kerberos","svc_sql.keytab":"kerberos","metasploit.xml":"metasploit"}
        for name,fmt in expected.items():self.assertEqual(fmt,si.detect(text(name)),name)
        for fmt in active_directory.FORMATS:self.assertIn(fmt,si.FORMATS);self.assertIn(fmt,si.FORMAT_LABELS)
    def test_bloodhound_zip_fills_the_directory_sections(self):
        batch=si.profile_batch(si.parse(text("bloodhound.zip")))
        records=batch["records"]
        self.assertEqual({"ad_users":4,"ad_groups":3,"ad_computers":2,"ad_domains":1},{key:len(value) for key,value in records.items()})
        alice=by_title(records["ad_users"],"account_name","ALICE@DEMO.LOCAL")
        self.assertEqual({"object_sid":DOMAIN_SID+"-1104"},alice["match"])
        self.assertEqual(["ForceChangePassword: HELPDESK@DEMO.LOCAL"],alice["fields"]["control_from"])
        self.assertEqual("DOMAIN USERS@DEMO.LOCAL",alice["fields"]["primary_group"])
        self.assertNotIn("demo account",json.dumps(batch))
        admins=by_title(records["ad_groups"],"group_name","DOMAIN ADMINS@DEMO.LOCAL")
        self.assertEqual(["BOB@DEMO.LOCAL"],admins["fields"]["members"])
        self.assertEqual(["AddMember: SVC_SQL@DEMO.LOCAL"],admins["fields"]["control_from"])
        workstation=by_title(records["ad_computers"],"computer_name","WS01.DEMO.LOCAL")
        self.assertEqual((["HELPDESK@DEMO.LOCAL"],["BOB@DEMO.LOCAL"]),(workstation["fields"]["local_admins"],workstation["fields"]["sessions"]))
        self.assertEqual(["DCSync: SVC_SYNC@DEMO.LOCAL"],records["ad_domains"][0]["fields"]["control_from"])
        self.assertEqual(["demo.local"],batch["fields"]["identity_policy.ad_domain_fqdns"])
        self.assertEqual("bloodhound",batch["source"])
    def test_every_imported_field_is_in_the_catalog(self):
        for name in ("bloodhound.zip","alice_tgt.kirbi","bob.ccache","svc_sql.keytab"):
            for section,items in si.profile_batch(si.parse(text(name)))["records"].items():
                self.assertIsNotNone(catalog.section(section),section)
                for item in items:
                    for field in list(item["fields"])+list(item["match"]):self.assertIsNotNone(catalog.field(section+"."+field),section+"."+field)
    def test_zip_guards(self):
        good=users_json()
        parsed=si.parse(zipped([("../../evil.json",good),("users.json",good),("readme.txt","hello")]),"bloodhound")
        self.assertEqual(1,parsed["record_count"])
        self.assertEqual(2,len([item for item in parsed["warnings"] if item["path"]=="bloodhound"]))
        with self.assertRaisesRegex(ValueError,"zip bomb"):si.parse(zipped([("users.json",good+" "*(4*1024*1024))]),"bloodhound")
        with self.assertRaisesRegex(ValueError,"more than"):si.parse(zipped([("u%d.json"%index,good) for index in range(bloodhound.ZIP_MEMBERS_MAX+1)]),"bloodhound")
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:archive.writestr("users.json",good)
        data=bytearray(buffer.getvalue())
        for signature,offset in ((b"PK\x03\x04",6),(b"PK\x01\x02",8)):data[data.find(signature)+offset]|=0x1
        with self.assertRaisesRegex(ValueError,"password"):si.parse(active_directory.binary_text(bytes(data),si.BINARY_MAX),"bloodhound")
        with self.assertRaisesRegex(ValueError,"not BloodHound"):si.parse(zipped([("notes.json","{\"a\":1}")]),"bloodhound")
    def test_a_damaged_envelope_is_refused(self):
        envelope=text("bloodhound.zip")
        with self.assertRaises(ValueError):si.parse(envelope[:len(envelope)//2],"bloodhound")
        with self.assertRaises(ValueError):si.parse(active_directory.BINARY_PREFIX+"zip\n!!!!","bloodhound")
        with self.assertRaises(ValueError):si.parse(text("alice_tgt.kirbi"),"bloodhound")
        with self.assertRaises(ValueError):si.parse(text("bloodhound.zip"),"metasploit")
    def test_kerberos_files_give_metadata_and_never_the_key(self):
        kirbi=si.parse(text("alice_tgt.kirbi"))
        ticket=si.profile_batch(kirbi)["records"]["kerberos_tickets"][0]["fields"]
        self.assertEqual(("alice@DEMO.LOCAL","krbtgt/DEMO.LOCAL@DEMO.LOCAL","TGT","aes256-cts-hmac-sha1-96","2026-12-17","2026-12-17 10:00 UTC"),(ticket["client_principal"],ticket["service_principal"],ticket["ticket_type"],ticket["encryption_type"],ticket["valid_until"],ticket["expires_at"]))
        self.assertEqual([{"kind":"other","username":"alice@DEMO.LOCAL (TGT)","secret":"","source":"kerberos"}],[{key:item[key] for key in ("kind","username","secret","source")} for item in kirbi["loot"]])
        cache=si.parse(text("bob.ccache"))
        self.assertEqual(["bob@DEMO.LOCAL to krbtgt/DEMO.LOCAL@DEMO.LOCAL","bob@DEMO.LOCAL to cifs/fs01.demo.local@DEMO.LOCAL"],[item["fields"]["ticket_name"] for item in si.profile_batch(cache)["records"]["kerberos_tickets"]])
        keytab=si.parse(text("svc_sql.keytab"))
        self.assertEqual("MSSQLSvc/sql01.demo.local@DEMO.LOCAL",si.profile_batch(keytab)["records"]["kerberos_tickets"][0]["fields"]["client_principal"])
        for parsed,key in ((kirbi,b"\x11"*32),(cache,b"\x22"*16),(keytab,b"\x33"*16)):
            dumped=json.dumps(parsed)
            for form in (key.hex(),base64.b64encode(key).decode()):self.assertNotIn(form,dumped)
    def test_rubeus_base64_output_is_read(self):
        block=base64.b64encode(raw("alice_tgt.kirbi")).decode()
        output="[*] Action: Ask TGT\n[*] base64(ticket.kirbi):\n\n      "+block[:60]+"\n      "+block[60:]+"\n\n  ServiceName : krbtgt/DEMO.LOCAL\n"
        self.assertEqual("kerberos",si.detect(output))
        self.assertEqual(["alice@DEMO.LOCAL (TGT)"],[item["username"] for item in si.parse(output)["loot"]])
    def test_broken_kerberos_files_raise_value_errors(self):
        for name in ("alice_tgt.kirbi","bob.ccache","svc_sql.keytab"):
            data=raw(name)
            for cut in (5,len(data)//2,len(data)-3):
                kind=active_directory.binary_kind(data)
                with self.assertRaises(ValueError,msg=(name,cut)):kerberos.from_bytes(kind,data[:cut])
    def test_metasploit_export(self):
        parsed=si.parse(text("metasploit.xml"))
        batch=si.profile_batch(parsed)
        self.assertEqual({"192.0.2.10":[88,445],"192.0.2.20":[3389]},{host["ip"]:[row["port"] for row in host["ports"]] for host in parsed["hosts"]})
        finding=batch["records"]["findings"][0]["fields"]
        self.assertIn("CVE-2017-0144",finding["business_impact"])
        notes=[item["fields"]["notes"] for item in batch["records"]["hosts"] if "notes" in item["fields"]]
        self.assertEqual(["ACME Demo Corp domain controller\nsmb.fingerprint: Windows 2022 build 20348"],notes)
        self.assertEqual([("hash","DEMO\\administrator"),("other","hashdump.txt (192.0.2.10)"),("password","DEMO\\alice")],[(item["kind"],item["username"]) for item in parsed["loot"]])
        self.assertNotIn("Winter2026!demo",json.dumps(batch))
        self.assertNotIn("Winter2026!demo",json.dumps(si.without_secrets(parsed)))
        self.assertIn("Winter2026!demo",json.dumps(parsed["loot"]))
    def test_metasploit_refuses_entities(self):
        evil="<?xml version=\"1.0\"?><!DOCTYPE MetasploitV5 [<!ENTITY x SYSTEM \"file:///etc/passwd\">]><MetasploitV5><hosts><host><address>192.0.2.5</address><comments>&x;</comments></host></hosts></MetasploitV5>"
        with self.assertRaises(ValueError):si.parse(evil,"metasploit")
class ImportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,made=ts.Store().create_profile_target("ACME Demo Corp","organization")
        self.assertTrue(ok,message)
        self.target_id=made["id"]
    def tearDown(self):self.iso.stop()
    def run_import(self,name):
        options={"destination":"profile","target_id":self.target_id}
        preview=si.preview(text(name),"auto",ts.Store(),options)
        return preview,si.apply(preview["plan_id"],options,ts.Store())
    def row(self):return ts.Store().get_target(self.target_id)
    def loot_rows(self):
        with common_db.connection() as con:return con.execute("SELECT kind,username,secret,source FROM TargetLoot WHERE target_id=? ORDER BY id",(self.target_id,)).fetchall()
    def test_bloodhound_import_lands_in_the_profile_and_undo_removes_it(self):
        preview,summary=self.run_import("bloodhound.zip")
        self.assertEqual("bloodhound",preview["format"])
        records=self.row()["profile"]["records"]
        self.assertEqual({"ad_users":4,"ad_groups":3,"ad_computers":2,"ad_domains":1},{key:len(records.get(key) or []) for key in ("ad_users","ad_groups","ad_computers","ad_domains")})
        self.run_import("bloodhound.zip")
        self.assertEqual(4,len(self.row()["profile"]["records"]["ad_users"]))
        row=self.row()
        import_log.undo(row,summary["import_id"])
        self.assertEqual([],[record for section in ("ad_users","ad_groups","ad_computers","ad_domains") for record in row["profile"]["records"].get(section) or []])
    def test_kerberos_and_metasploit_imports_fill_loot(self):
        _preview,summary=self.run_import("alice_tgt.kirbi")
        self.assertEqual(1,summary["loot"]["added"])
        stored=self.row()["profile"]["records"]["kerberos_tickets"][0]["fields"]["valid_until"]
        self.assertEqual("2026-12-17",(stored[0] if isinstance(stored,list) else stored)["value"])
        preview,summary=self.run_import("metasploit.xml")
        self.assertEqual(3,preview["loot_count"])
        self.assertEqual(3,summary["loot"]["added"])
        rows=self.loot_rows()
        self.assertEqual([("other","alice@DEMO.LOCAL (TGT)","","kerberos"),("hash","DEMO\\administrator","aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0","metasploit"),("other","hashdump.txt (192.0.2.10)","","metasploit"),("password","DEMO\\alice","Winter2026!demo","metasploit")],[tuple(row) for row in rows])
        self.assertEqual(0,self.run_import("metasploit.xml")[1]["loot"]["added"])
    def test_attack_path_to_domain_admins(self):
        self.run_import("bloodhound.zip")
        from Cores.Services import loot_service
        loot_id=loot_service.add({"kind":"password","username":"DEMO\\alice","secret":"Winter2026!demo","target_id":self.target_id})["item"]["id"]
        result=graph.paths({},"loot:%d"%loot_id,"Domain Admins")
        self.assertTrue(result["reachable"],result["message"])
        best=result["paths"][0]
        self.assertEqual(["logs_in_as","controls","controls"],[step["kind"] for step in best["steps"]])
        self.assertIn("ALICE@DEMO.LOCAL has GenericAll on SVC_SQL@DEMO.LOCAL",best["text"])
        self.assertIn("SVC_SQL@DEMO.LOCAL has AddMember on DOMAIN ADMINS@DEMO.LOCAL",best["text"])
        view=graph.build({})
        kinds={edge["kind"] for edge in view["edges"]}
        self.assertTrue({"member_of","admin_to","has_session","controls","logs_in_as"}<=kinds,kinds)
        self.assertEqual("WS01",next(node for node in view["nodes"] if node["kind"]=="host" and "ws01.demo.local" in node["names"])["label"])
        other=loot_service.add({"kind":"password","username":"OTHERCORP\\alice","secret":"Summer2026!demo","target_id":self.target_id})["item"]["id"]
        self.assertFalse(graph.paths({},"loot:%d"%other,"Domain Admins")["reachable"])
        sessions=graph.paths({},"WS01.DEMO.LOCAL","BOB@DEMO.LOCAL")
        self.assertEqual(["has_session"],[step["kind"] for step in sessions["paths"][0]["steps"]])
class McpImportTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        ok,message,made=ts.Store().create_profile_target("ACME Demo Corp","organization")
        self.assertTrue(ok,message)
        self.target_id=made["id"]
    def tearDown(self):self.iso.stop()
    def call(self,**arguments):
        from Cores.Services import ai_chat_service as chat
        ok,result=chat._call_tool("targets_import_scan",arguments)
        self.assertTrue(ok,result)
        return result
    def test_mcp_imports_binary_and_xml_into_a_profile_without_showing_secrets(self):
        planned=self.call(text=text("bloodhound.zip"),destination="profile",target_id=self.target_id,preview_only=True)
        self.assertEqual("bloodhound",planned["format"])
        done=self.call(text=text("bloodhound.zip"),destination="profile",target_id=self.target_id)
        self.assertEqual(10,done["counts"]["records_new"])
        planned=self.call(text=text("metasploit.xml"),destination="profile",target_id=self.target_id,preview_only=True)
        self.assertEqual(3,planned["loot_count"])
        done=self.call(text=text("metasploit.xml"),destination="profile",target_id=self.target_id)
        self.assertEqual(3,done["loot"]["added"])
        self.assertNotIn("Winter2026!demo",json.dumps(planned)+json.dumps(done))
class DecodeTests(unittest.TestCase):
    def test_text_stays_text_and_large_binaries_are_refused(self):
        self.assertEqual("Nmap scan report for 192.0.2.10\n",si.decode_import(b"Nmap scan report for 192.0.2.10\n"))
        self.assertTrue(si.decode_import(raw("bob.ccache")).startswith(active_directory.BINARY_PREFIX+"ccache\n"))
        with self.assertRaisesRegex(ValueError,"larger than"):si.decode_import(b"PK\x03\x04"+b"\x00"*(si.BINARY_MAX+1))
        self.assertEqual("",active_directory.binary_kind(b"v hello world"))
class FoldTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection() as con:common_db.ensure_schema(con)
    def tearDown(self):self.iso.stop()
    def test_large_groups_are_folded_in_the_view_but_paths_still_use_them(self):
        def entry(value,number=0):return {"id":"v_%012x"%number,"value":value}
        users=[{"id":"r_%012x"%index,"fields":{"account_name":entry("USER%d@DEMO.LOCAL"%index),"object_sid":entry(DOMAIN_SID+"-%d"%(2000+index))}} for index in range(graph.AD_FOLD_MEMBERS+5)]
        group={"id":"r_00000000ffff","fields":{"group_name":entry("DOMAIN USERS@DEMO.LOCAL"),"object_sid":entry(DOMAIN_SID+"-513"),"members":[entry("USER%d@DEMO.LOCAL"%index,index) for index in range(graph.AD_FOLD_MEMBERS+5)]}}
        workspace=target_profiles.active_profile_id()
        doc_store.write_json(target_profiles.profile_targets_json_path(workspace),[{"id":"t_ad","name":"ACME Demo Corp","kind":"organization","engagement_status":"in_progress","status":"not_used","profile":{"fields":{},"records":{"ad_users":users,"ad_groups":[group]},"ports":[]}}])
        view=graph.build({})
        node=next(node for node in view["nodes"] if node["label"]=="DOMAIN USERS@DEMO.LOCAL")
        self.assertEqual(graph.AD_FOLD_MEMBERS+5,node["folded_members"])
        self.assertEqual([],[edge for edge in view["edges"] if edge["kind"]=="member_of"])
        self.assertTrue(graph.paths({},"USER3@DEMO.LOCAL","Domain Users")["reachable"])
if __name__=="__main__":unittest.main()
