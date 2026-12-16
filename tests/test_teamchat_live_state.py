import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores.Services.teamchat import messages,outbox,store
FRAME=messages.FRAME
PAST="2000-01-01T00:00:00Z"
def record(chat):
    identity=chat.identity
    return {"device_id":identity.device_id,"label":chat.label,"public_key":identity.public_key_b64,"spki_sha256":identity.spki_sha256,"cert_pem":identity.cert_pem}
class LiveStateTests(TeamChatCase):
    def setUp(self):
        super().setUp()
        self.alpha=self.chat();self.bravo=self.chat(second=True);self.charlie=self.chat(second=True)
        for chat,label in ((self.alpha,"Alpha"),(self.bravo,"Bravo"),(self.charlie,"Charlie")):
            chat.label=label
            chat.load_identity(create=True)
        for chat in (self.alpha,self.bravo,self.charlie):
            for other in (self.alpha,self.bravo,self.charlie):
                if other is not chat:chat.store_paired(record(other))
    def deliver(self,receiver,sender,frame_type,body):
        return receiver.db(receiver.handle_frame,sender.identity.device_id,frame_type,messages.encode(body) if isinstance(body,dict) else body)
    def events(self,chat,kind):return [item for item in chat.poll(0)["events"] if item["type"]==kind]
    def texts(self,chat,room_uid,kind="text"):return [item["body"] for item in chat.messages(room_uid) if item["kind"]==kind]
    def expire_outbox(self,chat):chat.db(lambda cur:cur.execute("UPDATE TeamChatOutbox SET expires_at=?",(PAST,)).rowcount)
    def test_sent_state_event_names_the_room(self):
        bravo=self.bravo.identity.device_id
        room_uid=self.alpha.direct_room(bravo)["uid"]
        sent=self.alpha.send(room_uid,"hello")
        self.assertEqual("queued",sent["state"])
        rows=self.alpha.db(store.outbox_rows,bravo)
        self.assertEqual([sent["uid"]],self.alpha.db(self.alpha.mark_sent,rows))
        found=[item for item in self.events(self.alpha,"message_state") if item["uid"]==sent["uid"]]
        self.assertEqual([("sent",room_uid)],[(item["state"],item.get("room")) for item in found])
    def test_delivery_receipt_names_the_room_and_the_new_state(self):
        bravo=self.bravo.identity.device_id
        room_uid=self.alpha.direct_room(bravo)["uid"]
        sent=self.alpha.send(room_uid,"hello")
        self.deliver(self.alpha,self.bravo,FRAME["ACK"],{"uids":[sent["uid"]]})
        found=[item for item in self.events(self.alpha,"receipt") if item.get("uid")==sent["uid"]]
        self.assertEqual(1,len(found))
        self.assertEqual((room_uid,"delivered",{"total":1,"delivered":1,"read":0}),(found[0]["room"],found[0]["state"],found[0]["receipts"]))
    def test_group_delivery_receipts_count_up_until_everyone_has_it(self):
        bravo=self.bravo.identity.device_id;charlie=self.charlie.identity.device_id
        room=self.alpha.room_create("adhoc","Recon",members=[bravo,charlie])
        sent=self.alpha.send(room["uid"],"hello all")
        self.alpha.db(self.alpha.mark_sent,self.alpha.db(store.outbox_rows,bravo))
        self.deliver(self.alpha,self.bravo,FRAME["ACK"],{"uids":[sent["uid"]]})
        self.deliver(self.alpha,self.charlie,FRAME["ACK"],{"uids":[sent["uid"]]})
        found=[item for item in self.events(self.alpha,"receipt") if item.get("uid")==sent["uid"]]
        self.assertEqual([("sent",1),("delivered",2)],[(item["state"],item["receipts"]["delivered"]) for item in found])
    def test_read_receipt_lists_the_messages_it_changed(self):
        bravo=self.bravo.identity.device_id
        self.alpha.settings_set({"read_receipts":True})
        room_uid=self.alpha.direct_room(bravo)["uid"]
        first=self.alpha.send(room_uid,"one");second=self.alpha.send(room_uid,"two")
        for item in (first,second):self.deliver(self.alpha,self.bravo,FRAME["ACK"],{"uids":[item["uid"]]})
        self.deliver(self.alpha,self.bravo,FRAME["READ"],{"room":room_uid,"up_to":first["uid"]})
        self.deliver(self.alpha,self.bravo,FRAME["READ"],{"room":room_uid,"up_to":second["uid"]})
        self.deliver(self.alpha,self.bravo,FRAME["READ"],{"room":room_uid,"up_to":second["uid"]})
        found=[item for item in self.events(self.alpha,"receipt") if "read_up_to" in item]
        self.assertEqual([[first["uid"]],[second["uid"]]],[[entry["uid"] for entry in item["read"]] for item in found])
        self.assertTrue(all(item["room"]==room_uid and entry["receipts"]=={"total":1,"delivered":1,"read":1} for item in found for entry in item["read"]))
        self.assertEqual([1,1],[item["receipts"]["read"] for item in self.alpha.messages(room_uid) if item["kind"]=="text"])
    def test_expired_message_state_names_the_room(self):
        bravo=self.bravo.identity.device_id
        room_uid=self.alpha.direct_room(bravo)["uid"]
        sent=self.alpha.send(room_uid,"never arrives")
        self.expire_outbox(self.alpha)
        self.assertEqual([(sent["uid"],room_uid)],self.alpha.db(outbox.expire_states))
        second=self.alpha.send(room_uid,"also late")
        self.expire_outbox(self.alpha)
        self.alpha.prune()
        found=[item for item in self.events(self.alpha,"message_state") if item["uid"]==second["uid"]]
        self.assertEqual([("failed",room_uid)],[(item["state"],item.get("room")) for item in found])
    def test_added_member_line_is_written_in_the_room_only(self):
        bravo=self.bravo.identity.device_id;charlie=self.charlie.identity.device_id
        direct_bravo=self.alpha.direct_room(bravo);direct_charlie=self.alpha.direct_room(charlie)
        room=self.alpha.room_create("adhoc","ACME external",members=[charlie])
        self.alpha.room_members(room["uid"],add=[bravo])
        self.assertEqual(["You added Charlie to # ACME external","You added Bravo to # ACME external"],self.texts(self.alpha,room["uid"],"system"))
        self.assertEqual([],self.texts(self.alpha,direct_bravo["uid"],"system"))
        self.assertEqual([],self.texts(self.alpha,direct_charlie["uid"],"system"))
        lines=[item for item in self.events(self.alpha,"message") if item.get("message") and item["message"]["kind"]=="system"]
        self.assertEqual([room["uid"],room["uid"]],[item["room"] for item in lines])
if __name__=="__main__":unittest.main()
