import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import HOST,TeamChatCase,audit_text,wait_for
from Cores.Services import notes_service
from Cores import common_db
from Cores.Services.teamchat import audit,store
TEXT_MARKER="AUDIT-TEXT-MARKER"
NOTE_MARKER="AUDIT-NOTE-BODY-MARKER"
class FakeClock:
    def __init__(self):self.now=1000.0
    def __call__(self):return self.now
class AuditTests(TeamChatCase):
    def test_events_are_written_without_content_or_key_material(self):
        alpha=self.chat();bravo=self.chat(second=True)
        self.configure(alpha,"Alpha");self.configure(bravo,"Bravo")
        alpha.enable({"confirm":True});bravo.enable({"confirm":True})
        alpha.test_auto_confirm=bravo.test_auto_confirm=True
        window=alpha.pair_listen_start()
        pairing=bravo.pair_connect(HOST,window["port"])
        self.assertTrue(wait_for(lambda:len(alpha.online())==1 and len(bravo.online())==1))
        sas=bravo.pair_state(pairing["pair_id"])
        room=alpha.room_create("adhoc","Ops",members=[bravo.identity.device_id])
        self.assertTrue(wait_for(lambda:bravo.rooms()))
        alpha.send(room["uid"],"the password is "+TEXT_MARKER)
        self.assertTrue(wait_for(lambda:any(TEXT_MARKER in item["body"] for item in bravo.messages(room["uid"]))))
        notes_service.save_note(common_db.db_path(),None,"Shared note","","<p>"+NOTE_MARKER+"</p>",[],"")
        note_id=[row for row in notes_service.NotesExport().load() if row["note_name"]=="Shared note"][0]["id"]
        offer=alpha.share_offer(room["uid"],"notes",[note_id])
        self.assertTrue(wait_for(lambda:bravo.db(store.share,offer["uid"]) is not None))
        self.assertEqual("requested",bravo.share_preview(offer["uid"])["state"])
        self.assertTrue(wait_for(lambda:bravo.db(store.share,offer["uid"])["state"]=="ready"))
        bravo.share_apply(offer["uid"],{"0":"Replace"})
        alpha.room_update(room["uid"],{"allow_secrets":True,"confirm":"SHARE SECRETS"})
        alpha.revoke(bravo.identity.device_id)
        text=audit_text()
        for event in ("teamchat_enabled","teamchat_listen","teamchat_pair_started","teamchat_paired","teamchat_connect","teamchat_room","teamchat_share_sent","teamchat_share_received","teamchat_share_imported","teamchat_secrets_optin","teamchat_revoked"):self.assertIn(event,text)
        planted=[TEXT_MARKER,NOTE_MARKER,alpha.db(store.get_secret,store.SECRET_DEVICE_KEY),alpha.db(store.get_secret,store.SECRET_BEACON_KEY),alpha.identity.cert_pem.splitlines()[1]]
        if sas.get("sas"):planted.append(sas["sas"])
        for value in planted:self.assertNotIn(value,text)
        log_dir=common_db.logs_dir()
        for name in os.listdir(log_dir):
            with open(os.path.join(log_dir,name),"r",encoding="utf-8",errors="replace") as handle:content=handle.read()
            for value in planted:self.assertNotIn(value,content)
    def test_unknown_event_and_field_whitelist(self):
        with self.assertRaises(ValueError):audit.log("teamchat_message",body="x")
        self.assertEqual("kind notes",audit.detail("teamchat_share_sent",{"kind":"notes","body":TEXT_MARKER,"payload":TEXT_MARKER}))
    def test_handshake_refusals_are_aggregated(self):
        clock=FakeClock()
        audit._refusals.clear()
        before=audit_text().count("teamchat_handshake_refused")
        self.assertTrue(audit.refused("10.0.0.9","unpaired",clock))
        for _attempt in range(5):self.assertFalse(audit.refused("10.0.0.9","pin mismatch",clock))
        self.assertEqual(before+1,audit_text().count("teamchat_handshake_refused"))
        clock.now+=61
        self.assertTrue(audit.refused("10.0.0.9","unpaired",clock))
        text=audit_text()
        self.assertEqual(before+3,text.count("teamchat_handshake_refused"))
        self.assertIn("count 5",text)
if __name__=="__main__":unittest.main()
