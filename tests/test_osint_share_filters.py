import json,os,sqlite3,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _sync_devices import PASSPHRASE,SyncCase
from _teamchat_devices import TeamChatCase
from Cores import common_db
from Cores.Services import loot_service,notes_service,personal_share,reports_service
from Cores.Services import osint_privacy as privacy
from Cores.Services import targets_service
from Cores.Services.projects import store as project_store
from Cores.Services.scope import store as scope_store
from Cores.Services.sync import payload as sync_payload
from Cores.Services.sync import service as sync_service
from Cores.Services.teamchat import rooms,shares,store
EMAIL="jane.example@example.com"
NAME="Jane Example"
HANDLE="jexample"
NOTE_HTML="<p>Contact "+NAME+" at "+EMAIL+", GitHub "+HANDLE+", scan 10.0.0.5, portal https://acme.example/login</p>"
DOCUMENT={"fields":{"network.ipv4_addresses":["10.0.0.5"]},"records":{"employees":[{"fields":{"full_name":NAME,"work_emails":[EMAIL]}}],"social_accounts":[{"fields":{"platform":"GitHub","account_name":HANDLE,"handle":HANDLE}}]}}
def profile():return {"fields":{"network.ipv4_addresses":[{"id":"v_1","value":"10.0.0.5"}],"identity.account_name":[{"id":"v_2","value":HANDLE}]},"records":{"employees":[{"id":"r_1","fields":{"full_name":[{"value":NAME}]}}],"breaches":[{"id":"r_2","fields":{}}],"documents":[{"id":"r_3","fields":{"title":[{"value":"Annual report"}],"authors":[{"value":NAME}]}}],"hosts":[{"id":"r_4","fields":{"host_name":[{"value":"web01"}]}}]},"element_values":{},"defaults":{},"ports":[],"extra":[],"imports":[]}
def share_of(built):return {"uid":"0"*32,"kind":"profiles","size":built["size"],"sha256":built["sha256"],"secret":built["secret"],"label":built["label"],"counts":built["counts"]}
class Strip(unittest.TestCase):
    def test_personal_sections_go_and_hosts_stay(self):
        clean,removed=privacy.strip_profile(profile())
        text=json.dumps(clean)
        for value in (NAME,HANDLE):self.assertNotIn(value,text)
        self.assertIn("10.0.0.5",text);self.assertIn("web01",text)
        self.assertEqual("documents" not in privacy.personal_sections(),"Annual report" in text)
        self.assertEqual(4,removed)
        self.assertFalse(privacy.has_personal(clean));self.assertTrue(privacy.has_personal(profile()))
    def test_local_personal_data_is_kept_on_update(self):
        incoming,_removed=privacy.strip_profile(profile())
        incoming["records"]["hosts"][0]["fields"]["host_name"]=[{"value":"web02"}]
        merged=privacy.keep_local_personal(incoming,profile())
        self.assertEqual(profile()["records"]["employees"],merged["records"]["employees"])
        self.assertEqual(profile()["records"]["documents"][0]["fields"]["authors"],merged["records"]["documents"][0]["fields"]["authors"])
        self.assertEqual("web02",merged["records"]["hosts"][0]["fields"]["host_name"][0]["value"])
        self.assertEqual(HANDLE,merged["fields"]["identity.account_name"][0]["value"])
class Sync(unittest.TestCase):
    def test_space_flag(self):
        self.assertEqual({"loot":False,"secrets":False,"personal":False},sync_payload.flags({"include":{}}))
        self.assertTrue(sync_payload.flags({"include":{"personal":True}})["personal"])
    def test_personal_needs_its_own_confirmation(self):
        with self.assertRaises(ValueError):sync_service._include({"personal":True})
        with self.assertRaises(ValueError):sync_service._include({"personal":True,"confirm":"SHARE SECRETS"})
        self.assertTrue(sync_service._include({"personal":True,"confirm_personal":"share personal data"})["personal"])
        self.assertFalse(sync_service._include({"personal":False},{"personal":True})["personal"])
    def test_incoming_profiles_are_filtered_without_the_flag(self):
        data={"name":"ACME","kind":"organization","profile":profile()}
        self.assertNotIn(NAME,json.dumps(sync_payload.sanitize_incoming("profile",data)))
        self.assertIn(NAME,json.dumps(sync_payload.sanitize_incoming("profile",data,True)))
class TeamChat(TeamChatCase):
    def make_profile(self):
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization",DOCUMENT,"in_progress")
        self.assertTrue(ok,message)
        return row
    def test_room_flag_is_off_by_default(self):
        con=sqlite3.connect(":memory:")
        con.execute("CREATE TABLE TeamChatSettings(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated_at TEXT NOT NULL)")
        cur=con.cursor()
        self.assertFalse(rooms.allows_personal(cur,"rm_1"))
        rooms.set_allows_personal(cur,"rm_1",True)
        self.assertTrue(rooms.allows_personal(cur,"rm_1"));self.assertFalse(rooms.allows_personal(cur,"rm_2"))
        rooms.set_allows_personal(cur,"rm_1",False)
        self.assertFalse(rooms.allows_personal(cur,"rm_1"))
        self.assertIn(store.PERSONAL_ROOMS_KEY,store.PRIVATE_SETTINGS)
    def test_profile_shares_leave_personal_sections_out(self):
        row=self.make_profile()
        built=shares.build("profiles",[row["id"]],False)
        text=built["payload"].decode("utf-8")
        for value in (EMAIL,NAME,HANDLE):self.assertNotIn(value,text)
        self.assertIn("10.0.0.5",text)
        full=shares.build("profiles",[row["id"]],False,True)
        self.assertIn(EMAIL,full["payload"].decode("utf-8"))
        self.assertNotIn(EMAIL,json.dumps(shares.parse(share_of(full),full["payload"])))
        self.assertIn(EMAIL,json.dumps(shares.parse(share_of(full),full["payload"],True)))
    def test_note_shares_mask_personal_values(self):
        self.make_profile()
        note_id,_count,_action=notes_service.save_note(common_db.db_path(),None,"Recon "+NAME,"Recon",NOTE_HTML,None,"")
        built=shares.build("notes",[note_id],False)
        text=built["payload"].decode("utf-8")
        for value in (EMAIL,NAME,HANDLE):self.assertNotIn(value,text)
        for value in ("10.0.0.5","J. E.","j***@example.com","https://acme.example/login"):self.assertIn(value,text)
        self.assertNotIn(NAME,built["label"])
        full=shares.build("notes",[note_id],False,True)
        self.assertIn(EMAIL,full["payload"].decode("utf-8"))
        received=json.dumps(shares.parse(dict(share_of(full),kind="notes"),full["payload"]))
        for value in (EMAIL,NAME,HANDLE):self.assertNotIn(value,received)
        self.assertIn(EMAIL,json.dumps(shares.parse(dict(share_of(full),kind="notes"),full["payload"],True)))
    def test_finding_shares_mask_personal_values(self):
        self.make_profile()
        entry=reports_service.library_save({"title":"Phishing of "+NAME,"category":"OSINT","severity":"low","description":"<p>"+NAME+" uses "+EMAIL+" and "+HANDLE+" on GitHub.</p>","remediation":"<p>Train staff.</p>"})
        built=shares.build("findings",[entry["uid"]],False)
        text=built["payload"].decode("utf-8")
        for value in (EMAIL,NAME,HANDLE):self.assertNotIn(value,text)
        self.assertIn("Train staff.",text);self.assertIn("low",text)
        full=shares.build("findings",[entry["uid"]],False,True)
        received=json.dumps(shares.parse(dict(share_of(full),kind="findings"),full["payload"]))
        for value in (EMAIL,NAME,HANDLE):self.assertNotIn(value,received)
    def test_osint_loot_stays_out_without_the_opt_in(self):
        row=self.make_profile()
        result=loot_service.add_bulk([{"kind":"password","username":EMAIL,"secret":"Breach2020!","note":"OSINT import"},{"kind":"password","username":"svc_backup","secret":"Winter2026!"},{"kind":"password","username":"jdoe","secret":"Spring2026!","source":"h8mail"}],row["id"])
        ids=result["ids"]
        built=shares.build("loot",ids,True)
        text=built["payload"].decode("utf-8")
        self.assertIn("Winter2026!",text)
        for value in (EMAIL,"Breach2020!","Spring2026!"):self.assertNotIn(value,text)
        self.assertEqual({"loot":1},built["counts"])
        with self.assertRaises(shares.ShareError):shares.build("loot",[ids[0]],True)
        full=shares.build("loot",ids,True,True)
        self.assertIn("Breach2020!",full["payload"].decode("utf-8"))
        share=dict(share_of(full),kind="loot",secret=True)
        received=json.dumps(shares.parse(share,full["payload"]))
        self.assertNotIn("Breach2020!",received);self.assertIn("Winter2026!",received)
        self.assertIn("Breach2020!",json.dumps(shares.parse(share,full["payload"],True)))
class Masking(unittest.TestCase):
    def terms(self):return personal_share.Terms().add_profile({"fields":{"identity.account_name":[{"value":HANDLE}],"company.main_phone_numbers":[{"value":"+1 555 010 9999"}]},"records":{"employees":[{"fields":{"full_name":[{"value":NAME}],"work_account_names":["admin"]}}]}})
    def test_text_html_and_tree(self):
        masker=personal_share.Masker(self.terms())
        self.assertEqual("J. E. at j***@example.com, j*** and +1 555 01* ****",masker.plain(NAME+" at "+EMAIL+", "+HANDLE+" and +1 555 010 9999"))
        html='<p><a href="mailto:'+EMAIL+'" title="'+HANDLE+'">'+NAME+'</a> on <img src="data:image/png;base64,QUJDamV4YW1wbGU="></p>'
        out=masker.html(html)
        self.assertNotIn(EMAIL,out);self.assertNotIn(NAME,out);self.assertIn('title="'+HANDLE+'"',out);self.assertIn("QUJDamV4YW1wbGU=",out)
        self.assertEqual("admin login on 10.0.0.5",masker.plain("admin login on 10.0.0.5"))
        tree=masker.tree({"uid":HANDLE,"title":NAME,"items":[{"note":EMAIL,"severity":"high"}]})
        self.assertEqual({"uid":HANDLE,"title":"J. E.","items":[{"note":"j***@example.com","severity":"high"}]},tree)
        self.assertEqual(masker.plain(masker.plain(NAME+" "+EMAIL)),masker.plain(NAME+" "+EMAIL))
    def test_restore_puts_local_values_back(self):
        masker=personal_share.Masker(self.terms())
        local="<p>"+NAME+" at "+EMAIL+"</p>"
        incoming=masker.html(local)+"<p>new line</p>"
        self.assertEqual(local+"<p>new line</p>",personal_share.restore(incoming,local,masker))
    def test_loot_and_scope_rules(self):
        self.assertTrue(personal_share.is_osint_loot({"note":"OSINT import"}))
        self.assertTrue(personal_share.is_osint_loot({"source":"theHarvester"}))
        self.assertTrue(personal_share.is_osint_loot({"id":7,"source":"manual"},{"7"}))
        self.assertFalse(personal_share.is_osint_loot({"source":"secretsdump","note":"DC01"}))
        scope={"rules":[{"mode":"include","type":"email","value":EMAIL,"note":""},{"mode":"include","type":"email","value":"*@example.com","note":"ask "+EMAIL},{"mode":"include","type":"username","value":HANDLE,"note":""},{"mode":"include","type":"host","value":"web01.example.com","note":""}],"windows":[],"settings":{}}
        clean,removed=personal_share.scope_without_identities(scope,personal_share.Masker())
        self.assertEqual(2,removed)
        self.assertEqual(["*@example.com","web01.example.com"],[rule["value"] for rule in clean["rules"]])
        self.assertNotIn(EMAIL,json.dumps(clean))
        kept=personal_share.scope_keep_local_identities(clean,scope)
        self.assertEqual(sorted(rule["value"] for rule in scope["rules"]),sorted(rule["value"] for rule in kept["rules"]))
class SyncOther(SyncCase):
    devices=("a","b","c")
    def seed(self,personal):
        self.use("a")
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization",DOCUMENT,"in_progress")
        self.assertTrue(ok,message)
        self.target=row["id"]
        self.note,_count,_action=notes_service.save_note(common_db.db_path(),None,"Recon notes","Recon",NOTE_HTML,None,"")
        self.report=reports_service.create_report({"title":"Acme external","findings":[{"title":"Staff exposure of "+NAME,"severity":"low","description":"<p>"+NAME+" uses "+EMAIL+" as "+HANDLE+".</p>"}]})
        self.project=project_store.create({"name":"Acme 2026","target_ids":[self.target]})
        project_store.link(self.project["id"],[{"kind":"report","ref":self.report["uid"]},{"kind":"note","ref":str(self.note)}])
        scope_store.save("project",self.project["uid"],{"rules":[{"mode":"include","type":"email","value":EMAIL},{"mode":"include","type":"email","value":"*@example.com"},{"mode":"include","type":"username","value":HANDLE},{"mode":"include","type":"host","value":"web01.example.com"}]})
        loot_service.add_bulk([{"kind":"password","username":EMAIL,"secret":"Breach2020!","note":"OSINT import"},{"kind":"password","username":"svc_backup","secret":"Winter2026!"}],self.target)
        options={"device_label":"Alice","loot":True,"secrets":True,"confirm":"SHARE SECRETS"}
        if personal:options.update({"personal":True,"confirm_personal":"SHARE PERSONAL DATA"})
        self.space=sync_service.create(self.project["id"],self.share,PASSPHRASE,options)
    def received(self):
        project=project_store.by_uid(self.project["uid"])
        notes=[row for row in notes_service.NotesExport().load()]
        report=reports_service.get_report(self.report["uid"])
        loot=loot_service.list_loot(reveal=True)
        rules=scope_store.get("project",self.project["uid"])["rules"]
        return project,json.dumps({"notes":notes,"report":report,"loot":loot,"rules":rules},default=str)
    def assert_clean(self,text):
        for value in (EMAIL,NAME,HANDLE,"Breach2020!"):self.assertNotIn(value,text)
        for value in ("Winter2026!","web01.example.com","*@example.com","10.0.0.5"):self.assertIn(value,text)
    def test_sender_filters_without_the_opt_in(self):
        self.seed(False)
        _project,records=sync_payload.collect(sync_service.space_for_project(self.project["id"]))
        self.assert_clean(json.dumps([record["data"] for record in records.values() if record["kind"]!="profile"]))
        self.use("b")
        sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob","loot":True,"secrets":True,"confirm":"SHARE SECRETS","personal":True,"confirm_personal":"SHARE PERSONAL DATA"})
        _project,text=self.received()
        self.assert_clean(text)
    def test_receiver_filters_without_the_opt_in(self):
        self.seed(True)
        self.use("b")
        sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob","loot":True,"secrets":True,"confirm":"SHARE SECRETS"})
        _project,text=self.received()
        self.assert_clean(text)
        self.use("c")
        sync_service.join(self.share,PASSPHRASE,{"device_label":"Carol","loot":True,"secrets":True,"confirm":"SHARE SECRETS","personal":True,"confirm_personal":"SHARE PERSONAL DATA"})
        _project,text=self.received()
        for value in (EMAIL,NAME,HANDLE,"Breach2020!"):self.assertIn(value,text)
    def test_a_masked_edit_keeps_the_local_personal_values(self):
        self.seed(False)
        self.use("b")
        sync_service.join(self.share,PASSPHRASE,{"device_label":"Bob","loot":True,"secrets":True,"confirm":"SHARE SECRETS"})
        note_b=next(row for row in notes_service.NotesExport().load() if row["note_name"]=="Recon notes")
        notes_service.save_note(common_db.db_path(),note_b["id"],"Recon notes","Recon",note_b["content"]+"<p>bob was here</p>",None,"")
        project_b=project_store.by_uid(self.project["uid"])
        scope_store.save("project",self.project["uid"],{"rules":scope_store.get("project",self.project["uid"])["rules"]+[{"mode":"include","type":"host","value":"web02.example.com"}]})
        sync_service.sync_now(sync_service.space_for_project(project_b["id"])["id"])
        self.use("a")
        result=sync_service.sync_now(self.space["id"])
        self.assertEqual(0,result["conflicts"])
        content=next(row for row in notes_service.NotesExport().load() if row["note_name"]=="Recon notes")["content"]
        self.assertIn("bob was here",content);self.assertIn(EMAIL,content);self.assertIn(NAME,content);self.assertIn(HANDLE,content)
        values=[rule["value"] for rule in scope_store.get("project",self.project["uid"])["rules"]]
        self.assertIn(EMAIL,values);self.assertIn(HANDLE,values);self.assertIn("web02.example.com",values)
    def test_incoming_records_are_filtered(self):
        masked=sync_payload.sanitize_incoming("note",{"name":NAME,"content":NOTE_HTML})
        self.assertNotIn(EMAIL,json.dumps(masked))
        self.assertIn(EMAIL,json.dumps(sync_payload.sanitize_incoming("note",{"name":NAME,"content":NOTE_HTML},True)))
        scope=sync_payload.sanitize_incoming("scope",{"value":{"rules":[{"mode":"include","type":"email","value":EMAIL},{"mode":"include","type":"host","value":"web01.example.com"}]}})
        self.assertEqual(["web01.example.com"],[rule["value"] for rule in scope["value"]["rules"]])
        self.assertTrue(sync_payload.drops_loot({"note":"OSINT import","username":EMAIL},False))
        self.assertFalse(sync_payload.drops_loot({"note":"OSINT import","username":EMAIL},True))
if __name__=="__main__":unittest.main()
