import os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.teamchat import limits,messages,rooms,store
FRAME=messages.FRAME
def record(chat):
    identity=chat.identity
    return {"device_id":identity.device_id,"label":chat.label,"public_key":identity.public_key_b64,"spki_sha256":identity.spki_sha256,"cert_pem":identity.cert_pem}
class RoomTests(TeamChatCase):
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
    def queued(self,chat,device,frame_type):
        return [messages.decode(row["frame_type"],row["body"]) for row in chat.db(store.outbox_rows,device) if row["frame_type"]==frame_type]
    def texts(self,chat,room_uid,kind="text"):return [item["body"] for item in chat.messages(room_uid) if item["kind"]==kind]
    def test_owner_signed_room_state_is_accepted_and_bad_ones_refused(self):
        room=self.alpha.room_create("adhoc","Recon",members=[self.bravo.identity.device_id])
        state=self.queued(self.alpha,self.bravo.identity.device_id,FRAME["ROOM_STATE"])[0]
        self.assertTrue(self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],state))
        self.assertTrue(room["is_owner"]);self.assertFalse(self.bravo.room_view(room["uid"])["is_owner"])
        self.assertEqual("Recon",self.bravo.room_view(room["uid"])["name"])
        forged=dict(state,name="Hijacked",version=5)
        self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],forged)
        self.assertEqual("Recon",self.bravo.room_view(room["uid"])["name"])
        unsigned=dict(state,version=6,sig=sync_crypto.b64(b"\x00"*64))
        self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],unsigned)
        self.assertEqual(1,self.bravo.db(store.room,room["uid"])["version"])
        self.alpha.room_update(room["uid"],{"name":"Recon 2"})
        newer=self.queued(self.alpha,self.bravo.identity.device_id,FRAME["ROOM_STATE"])[-1]
        self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],newer)
        self.assertEqual("Recon 2",self.bravo.room_view(room["uid"])["name"])
        self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],state)
        self.assertEqual("Recon 2",self.bravo.room_view(room["uid"])["name"])
        with self.assertRaises(ValueError):self.bravo.room_update(room["uid"],{"name":"Mine now"})
        forged_owner=rooms.state_body(self.charlie.identity,dict(self.bravo.db(store.room,room["uid"]),owner_device=self.charlie.identity.device_id,version=9),[{"device_id":self.charlie.identity.device_id,"role":"owner"},{"device_id":self.bravo.identity.device_id,"role":"member"}])
        self.deliver(self.bravo,self.charlie,FRAME["ROOM_STATE"],forged_owner)
        self.assertEqual(self.alpha.identity.device_id,self.bravo.db(store.room,room["uid"])["owner_device"])
    def test_non_member_messages_are_dropped(self):
        room=self.alpha.room_create("adhoc","Recon",members=[self.bravo.identity.device_id])
        body=messages.msg_body(messages.new_uid(),room["uid"],"hello from outside","",store.now())
        with self.assertRaises(messages.Malformed):self.deliver(self.alpha,self.charlie,FRAME["MSG"],body)
        self.assertEqual([],self.texts(self.alpha,room["uid"]))
        inside=messages.msg_body(messages.new_uid(),room["uid"],"hello from inside","",store.now())
        self.deliver(self.alpha,self.bravo,FRAME["MSG"],inside)
        self.assertEqual(["hello from inside"],self.texts(self.alpha,room["uid"]))
        replay=self.deliver(self.alpha,self.bravo,FRAME["MSG"],inside)
        self.assertEqual(FRAME["ACK"],replay[0][2])
        self.assertEqual(1,len(self.texts(self.alpha,room["uid"])))
    def test_direct_room_uid_is_stable_on_both_sides(self):
        mine=self.alpha.direct_room(self.bravo.identity.device_id)
        theirs=self.bravo.direct_room(self.alpha.identity.device_id)
        self.assertEqual(mine["uid"],theirs["uid"])
        self.assertEqual((self.bravo.identity.device_id,"Bravo"),(mine["peer_device"],mine["peer_label"]))
        self.assertIn("last_activity_at",mine)
        self.assertEqual(rooms.direct_uid(self.alpha.identity.device_id,self.bravo.identity.device_id),mine["uid"])
        body=messages.msg_body(messages.new_uid(),mine["uid"],"dm","",store.now())
        with self.assertRaises(messages.Malformed):self.deliver(self.charlie,self.bravo,FRAME["MSG"],body)
        fresh=self.chat(second=True)
        fresh.label="Delta";fresh.load_identity(create=True)
        fresh.store_paired(record(self.alpha))
        uid=rooms.direct_uid(self.alpha.identity.device_id,fresh.identity.device_id)
        self.deliver(fresh,self.alpha,FRAME["MSG"],messages.msg_body(messages.new_uid(),uid,"first dm","",store.now()))
        self.assertEqual("direct",fresh.room_view(uid)["kind"])
    def test_leave_and_member_removal(self):
        room=self.alpha.room_create("adhoc","Recon",members=[self.bravo.identity.device_id,self.charlie.identity.device_id])
        for chat in (self.bravo,self.charlie):self.deliver(chat,self.alpha,FRAME["ROOM_STATE"],self.queued(self.alpha,chat.identity.device_id,FRAME["ROOM_STATE"])[0])
        self.bravo.room_leave(room["uid"])
        leave=self.queued(self.bravo,self.alpha.identity.device_id,FRAME["ROOM_LEAVE"])[0]
        actions=self.deliver(self.alpha,self.bravo,FRAME["ROOM_LEAVE"],leave)
        self.assertTrue(any(action[0]=="kick" for action in actions))
        self.assertNotIn(self.bravo.identity.device_id,[item["device_id"] for item in self.alpha.room_view(room["uid"])["members"]])
        self.assertTrue(self.bravo.room_view(room["uid"])["left"])
        with self.assertRaises(ValueError):self.bravo.send(room["uid"],"still here?")
        with self.assertRaises(ValueError):self.alpha.room_leave(room["uid"])
        self.alpha.room_members(room["uid"],remove=[self.charlie.identity.device_id])
        latest=self.queued(self.alpha,self.charlie.identity.device_id,FRAME["ROOM_STATE"])[-1]
        self.deliver(self.charlie,self.alpha,FRAME["ROOM_STATE"],latest)
        self.assertTrue(self.charlie.room_view(room["uid"])["left"])
    def test_project_room_and_limits(self):
        from Cores.Services.projects import store as project_store
        project=project_store.create({"name":"ACME external"})
        room=self.alpha.room_create("project","",project["uid"],[self.bravo.identity.device_id])
        self.assertEqual("ACME external",room["name"])
        self.assertEqual(room["uid"],self.alpha.room_for_project(project["uid"])["uid"])
        with self.assertRaises(ValueError):self.alpha.room_create("project","Again",project["uid"],[])
        with self.assertRaises(ValueError):self.alpha.room_create("adhoc","Bad",members=["tc_00000000000000000000"])
    def test_invite_from_a_direct_chat_uses_the_signed_member_change(self):
        bravo=self.bravo.identity.device_id;charlie=self.charlie.identity.device_id
        direct=self.alpha.direct_room(bravo)
        room=self.alpha.room_create("adhoc","ACME external",members=[charlie])
        self.assertEqual(["You added Charlie to # ACME external"],self.texts(self.alpha,room["uid"],"system"))
        self.alpha.room_members(room["uid"],add=[bravo])
        state=self.queued(self.alpha,bravo,FRAME["ROOM_STATE"])[-1]
        self.assertEqual(2,state["version"])
        self.assertTrue(self.deliver(self.bravo,self.alpha,FRAME["ROOM_STATE"],state))
        self.assertEqual("ACME external",self.bravo.room_view(room["uid"])["name"])
        self.assertFalse(self.bravo.room_view(room["uid"])["is_owner"])
        self.assertIn(bravo,[item["device_id"] for item in self.alpha.room_view(room["uid"])["members"]])
        line="You added Bravo to # ACME external"
        self.assertEqual(["You added Charlie to # ACME external",line],self.texts(self.alpha,room["uid"],"system"))
        self.assertEqual([line],self.texts(self.alpha,direct["uid"],"system"))
        self.assertEqual("local",self.alpha.messages(direct["uid"])[-1]["state"])
        self.assertEqual(0,self.alpha.room_view(direct["uid"])["unread"])
        self.assertEqual([],[row for row in self.alpha.db(store.outbox_rows,bravo) if row["frame_type"]==FRAME["MSG"]])
        self.assertEqual([],self.texts(self.bravo,room["uid"],"system"))
        with self.assertRaises(ValueError):self.bravo.room_members(room["uid"],add=[charlie])
        with self.assertRaises(ValueError):self.alpha.room_members(direct["uid"],add=[charlie])
        self.alpha.room_members(room["uid"],add=[bravo])
        self.assertEqual(2,len(self.texts(self.alpha,room["uid"],"system")))
        self.alpha.room_members(room["uid"],remove=[bravo])
        self.assertEqual("You removed Bravo from # ACME external",self.texts(self.alpha,room["uid"],"system")[-1])
        self.assertEqual([line],self.texts(self.alpha,direct["uid"],"system"))
    def test_invite_respects_the_member_limit(self):
        bravo=self.bravo.identity.device_id;charlie=self.charlie.identity.device_id
        room=self.alpha.room_create("adhoc","Small",members=[charlie])
        before=len(self.queued(self.alpha,bravo,FRAME["ROOM_STATE"]))
        with mock.patch.object(limits,"MEMBERS_MAX",2):
            with self.assertRaises(ValueError):self.alpha.room_members(room["uid"],add=[bravo])
        self.assertEqual(before,len(self.queued(self.alpha,bravo,FRAME["ROOM_STATE"])))
        self.assertNotIn(bravo,[item["device_id"] for item in self.alpha.room_view(room["uid"])["members"]])
        self.assertEqual(1,len(self.texts(self.alpha,room["uid"],"system")))
if __name__=="__main__":unittest.main()
