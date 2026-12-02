import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores import common_db
from Cores.Services import commands_service,loot_service,notes_service,reports_service,targets_service
from Cores.Services.teamchat import messages,rooms,shares,store
FRAME=messages.FRAME
PASSWORD_MARKER="hunter2-teamchat"
def share_of(kind,built,uid="0"*32):return {"uid":uid,"kind":kind,"size":built["size"],"sha256":built["sha256"],"secret":built["secret"],"label":built["label"],"counts":built["counts"]}
class ShareBuildTests(TeamChatCase):
    def make_profile(self):
        store_=targets_service.Store()
        ok,message,row=store_.create_profile_target("ACME","organization",{"fields":{"network.ipv4_addresses":["10.0.0.5"]},"element_values":{"Password":[PASSWORD_MARKER],"RHOST":["10.0.0.5"]}},"in_progress")
        self.assertTrue(ok,message)
        return row
    def test_profile_share_previews_and_merges_without_secrets(self):
        row=self.make_profile()
        built=shares.build("profiles",[row["id"]],False)
        self.assertFalse(built["secret"])
        self.assertNotIn(PASSWORD_MARKER,built["payload"].decode("utf-8"))
        with_secrets=shares.build("profiles",[row["id"]],True)
        self.assertTrue(with_secrets["secret"])
        self.assertIn(PASSWORD_MARKER,with_secrets["payload"].decode("utf-8"))
        share=share_of("profiles",built)
        preview=shares.preview(share,built["payload"],"Bravo")
        self.assertEqual(1,len(preview["plan"]["dups"]))
        result=shares.apply(share,built["payload"],{"0":"Merge"},"Bravo")
        self.assertEqual(1,result["merged"])
        stripped=shares.parse(share_of("profiles",with_secrets) | {"secret":False},with_secrets["payload"])
        self.assertNotIn(PASSWORD_MARKER,json.dumps(stripped))
    def test_notes_html_is_sanitized(self):
        notes_service.save_note(common_db.db_path(),None,"Recon notes","Ops","<p>clean</p>",[],"")
        note_id=[row for row in notes_service.NotesExport().load() if row["note_name"]=="Recon notes"][0]["id"]
        built=shares.build("notes",[note_id],False)
        evil={"Notes":[{"note_name":"Evil","group_name":"","tags":"","content":"<p onclick=\"alert(1)\">x</p><script>alert(2)</script><img src=x onerror=alert(3)><!-- unterminated"}]}
        payload=messages.encode(evil)
        share={"uid":"1"*32,"kind":"notes","size":len(payload),"sha256":__import__("hashlib").sha256(payload).hexdigest(),"secret":False}
        plan=shares.preview(share,payload,"Bravo")["plan"]
        content=plan["new"][0]["content"]
        for bad in ("<script","onclick","onerror","<!--"):self.assertNotIn(bad,content)
        shares.apply(share,payload,{},"Bravo")
        stored=[row for row in notes_service.NotesExport().load() if row["note_name"]=="Evil"][0]["content"]
        for bad in ("<script","onclick","onerror"):self.assertNotIn(bad,stored)
        self.assertEqual(1,len(shares.preview(share_of("notes",built),built["payload"],"Bravo")["plan"]["dups"]))
    def test_commands_and_chains_preview(self):
        commands_service._insert_cmd(common_db.db_path(),"Recon","nmap","","nmap -sV 10.0.0.5","","","scan","normal")
        command_id=[row for row in commands_service.CommandsExport().load() if row["command"].startswith("nmap")][0]["id"]
        built=shares.build("commands",[command_id],False)
        self.assertEqual(1,len(shares.preview(share_of("commands",built),built["payload"],"Bravo")["plan"]["dups"]))
        from Cores.Services import playbooks_service
        chain=playbooks_service.create_playbook("Recon chain")
        chain_id=chain["id"] if isinstance(chain,dict) else int(chain)
        built=shares.build("chains",[chain_id],False)
        plan=shares.preview(share_of("chains",built),built["payload"],"Bravo")["plan"]
        self.assertEqual(1,plan["chain_conflicts"])
    def test_findings_library_only(self):
        reports_service.library_save({"title":"SMB signing off","severity":"medium","description":"<p>desc</p><script>bad()</script>"})
        entry=[row for row in reports_service.library_list() if row["title"]=="SMB signing off"][0]
        built=shares.build("findings",[entry["id"]],False)
        plan=shares.preview(share_of("findings",built),built["payload"],"Bravo")["plan"]
        self.assertEqual(1,plan["dups"])
        report={"format":"loya-report","report":{"title":"x","sections":[],"findings":[]}}
        payload=messages.encode(report)
        share={"uid":"2"*32,"kind":"findings","size":len(payload),"sha256":__import__("hashlib").sha256(payload).hexdigest(),"secret":False}
        with self.assertRaises(shares.ShareError):shares.preview(share,payload,"Bravo")
        evil=messages.encode({"format":"loya-report-library","version":1,"entries":[{"title":"New one","description":"<script>bad()</script><p>ok</p>"}]})
        share={"uid":"3"*32,"kind":"findings","size":len(evil),"sha256":__import__("hashlib").sha256(evil).hexdigest(),"secret":False}
        shares.apply(share,evil,{},"Bravo")
        saved=reports_service.library_get([row for row in reports_service.library_list() if row["title"]=="New one"][0]["id"])
        self.assertNotIn("<script",saved["description"])
    def test_loot_needs_secrets_and_preview_hides_them(self):
        added=loot_service.add({"kind":"password","username":"admin","secret":PASSWORD_MARKER})
        with self.assertRaises(shares.ShareError):shares.build("loot",[added["item"]["id"]],False)
        built=shares.build("loot",[added["item"]["id"]],True)
        self.assertTrue(built["secret"])
        self.assertNotIn("admin",built["label"])
        preview=shares.preview(share_of("loot",built),built["payload"],"Bravo")
        self.assertNotIn(PASSWORD_MARKER,json.dumps(preview))
        self.assertEqual("admin",preview["plan"]["items"][0]["username"])
        with self.assertRaises(shares.ShareError):shares.parse(share_of("loot",built)|{"secret":False},built["payload"])
    def test_payload_checksum_size_depth_and_node_caps(self):
        built=shares.build("notes",[self.note()],False)
        share=share_of("notes",built)
        with self.assertRaises(shares.ShareError):shares.parse(dict(share,sha256="f"*64),built["payload"])
        with self.assertRaises(shares.ShareError):shares.parse(dict(share,size=share["size"]+1),built["payload"])
        deep=b"{\"Notes\":"+b"["*100+b"]"*100+b"}"
        with self.assertRaises(shares.ShareError):shares.parse({"kind":"notes","size":len(deep),"sha256":__import__("hashlib").sha256(deep).hexdigest(),"secret":False},deep)
        wide=messages.encode({"Notes":[[0]*1000 for _ in range(250)]})
        with self.assertRaises(shares.ShareError):shares.parse({"kind":"notes","size":len(wide),"sha256":__import__("hashlib").sha256(wide).hexdigest(),"secret":False},wide)
    def note(self):
        notes_service.save_note(common_db.db_path(),None,"Cap note","","<p>x</p>",[],"")
        return [row for row in notes_service.NotesExport().load() if row["note_name"]=="Cap note"][0]["id"]
class ShareSecretRuleTests(TeamChatCase):
    def setUp(self):
        super().setUp()
        self.alpha=self.chat();self.bravo=self.chat(second=True)
        for chat in (self.alpha,self.bravo):chat.load_identity(create=True)
        for chat,other in ((self.alpha,self.bravo),(self.bravo,self.alpha)):chat.store_paired({"device_id":other.identity.device_id,"label":"peer","public_key":other.identity.public_key_b64,"spki_sha256":other.identity.spki_sha256,"cert_pem":other.identity.cert_pem})
        self.room=self.alpha.room_create("adhoc","Loot room",members=[self.bravo.identity.device_id])
        state=[messages.decode(row["frame_type"],row["body"]) for row in self.alpha.db(store.outbox_rows,self.bravo.identity.device_id)][0]
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["ROOM_STATE"],messages.encode(state))
        self.loot=loot_service.add({"kind":"password","username":"svc","secret":PASSWORD_MARKER})["item"]["id"]
    def presence(self,sender,receiver):
        body=sender.db(lambda cur:__import__("Cores.Services.teamchat.presence",fromlist=["body"]).body(cur,sender.identity,receiver.identity.device_id,"online"))
        receiver.db(receiver.handle_frame,sender.identity.device_id,FRAME["PRESENCE"],messages.encode(body))
    def test_secret_share_needs_both_opt_ins(self):
        with self.assertRaises(ValueError):self.alpha.share_offer(self.room["uid"],"loot",[self.loot])
        with self.assertRaises(ValueError):self.alpha.room_update(self.room["uid"],{"allow_secrets":True})
        self.alpha.room_update(self.room["uid"],{"allow_secrets":True,"confirm":"SHARE SECRETS"})
        with self.assertRaises(ValueError):self.alpha.share_offer(self.room["uid"],"loot",[self.loot])
        self.bravo.room_update(self.room["uid"],{"allow_secrets":True,"confirm":"share secrets"})
        self.presence(self.bravo,self.alpha)
        offer=self.alpha.share_offer(self.room["uid"],"loot",[self.loot])
        self.assertTrue(offer["secret"])
        body=[messages.decode(row["frame_type"],row["body"]) for row in self.alpha.db(store.outbox_rows,self.bravo.identity.device_id) if row["frame_type"]==FRAME["SHARE_OFFER"]][0]
        self.bravo.room_update(self.room["uid"],{"allow_secrets":False})
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["SHARE_OFFER"],messages.encode(body))
        self.assertIsNone(self.bravo.db(store.share,offer["uid"]))
        self.bravo.room_update(self.room["uid"],{"allow_secrets":True,"confirm":"SHARE SECRETS"})
        self.bravo.db(self.bravo.handle_frame,self.alpha.identity.device_id,FRAME["SHARE_OFFER"],messages.encode(body))
        self.assertEqual("offered",self.bravo.db(store.share,offer["uid"])["state"])
        self.bravo.room_update(self.room["uid"],{"allow_secrets":False})
        self.presence(self.bravo,self.alpha)
        actions=self.alpha.db(self.alpha.handle_frame,self.bravo.identity.device_id,FRAME["SHARE_REQUEST"],messages.encode({"uid":offer["uid"],"from":self.bravo.identity.device_id}))
        self.assertEqual([],actions)
    def test_profiles_drop_secrets_when_not_everyone_opted_in(self):
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization",{"element_values":{"Password":[PASSWORD_MARKER]}},"in_progress")
        self.assertTrue(ok,message)
        offer=self.alpha.share_offer(self.room["uid"],"profiles",[row["id"]],{"include_secrets":True})
        self.assertFalse(offer["secret"])
        self.assertTrue(offer["secrets_left_out"])
        payload=self.alpha.db(store.share_payload,offer["uid"])
        self.assertNotIn(PASSWORD_MARKER,payload.decode("utf-8"))
if __name__=="__main__":unittest.main()
