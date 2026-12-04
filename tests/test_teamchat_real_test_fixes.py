import asyncio,os,sys,time,types,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import HOST,TeamChatCase,audit_text,wait_for
import teamchat_testing as testing
from Cores.Services import security_service
from Cores.Services.teamchat import audit,limits,messages,netpolicy,service,shares,store
FRAME=messages.FRAME
WITHHELD="detail withheld"
def record(chat,label):
    identity=chat.identity
    return {"device_id":identity.device_id,"label":label,"public_key":identity.public_key_b64,"spki_sha256":identity.spki_sha256,"cert_pem":identity.cert_pem}
def audit_rows(event):return [row for row in security_service.list_audit_events(1000) if row.get("event")==event]
class AuditOutsideTransaction(TeamChatCase):
    def setUp(self):
        super().setUp()
        self.alpha=self.chat();self.bravo=self.chat(second=True)
        self.alpha.load_identity(create=True);self.bravo.load_identity(create=True)
        self.alpha.store_paired(record(self.bravo,"Bravo"));self.bravo.store_paired(record(self.alpha,"Alpha"))
    def deliver(self,frame_type,body):
        started=time.monotonic()
        actions=self.alpha.db(self.alpha.handle_frame,self.bravo.identity.device_id,frame_type,messages.encode(body))
        return actions,time.monotonic()-started
    def queued(self,frame_type):return [messages.decode(row["frame_type"],row["body"]) for row in self.bravo.db(store.outbox_rows,self.alpha.identity.device_id) if row["frame_type"]==frame_type]
    def test_new_room_from_a_peer_is_fast_and_the_audit_row_keeps_its_detail(self):
        self.bravo.room_create("adhoc","Audit lane",members=[self.alpha.identity.device_id])
        _actions,elapsed=self.deliver(FRAME["ROOM_STATE"],self.queued(FRAME["ROOM_STATE"])[0])
        self.assertLess(elapsed,1.0)
        rows=audit_rows("teamchat_room")
        self.assertTrue(any("joined" in row["detail"] and "Audit lane" in row["detail"] for row in rows),rows)
        self.assertFalse(any(WITHHELD in row["detail"] for row in rows),rows)
    def test_received_share_is_fast_and_the_audit_row_keeps_its_detail(self):
        room=self.bravo.room_create("adhoc","Share lane",members=[self.alpha.identity.device_id])
        self.deliver(FRAME["ROOM_STATE"],self.queued(FRAME["ROOM_STATE"])[0])
        body=shares.offer_body(messages.new_uid(),room["uid"],"notes",{"label":"Two notes","counts":{"notes":2},"secret":False,"size":10,"sha256":"ab"*32},store.now())
        _actions,elapsed=self.deliver(FRAME["SHARE_OFFER"],body)
        self.assertLess(elapsed,1.0)
        rows=audit_rows("teamchat_share_received")
        self.assertTrue(any("Two notes" in row["detail"] for row in rows),rows)
        self.assertFalse(any(WITHHELD in row["detail"] for row in rows),rows)
    def test_held_events_are_dropped_when_the_transaction_fails(self):
        before=len(audit_rows("teamchat_room"))
        def fail(cur):
            audit.log("teamchat_room",action="created",room="Never",labels=[])
            raise ValueError("rolled back")
        with self.assertRaises(ValueError):self.alpha.db(fail)
        self.assertEqual(before,len(audit_rows("teamchat_room")))
        self.alpha.db(lambda cur:audit.log("teamchat_room",action="created",room="Kept",labels=[]))
        self.assertTrue(any("Kept" in row["detail"] for row in audit_rows("teamchat_room")))
class BanClearedByPairing(TeamChatCase):
    def test_limiter_forgive_clears_only_that_address(self):
        limiter=netpolicy.Limiter(testing.FakeClock())
        limiter.ban("192.168.1.9");limiter.ban("192.168.1.10")
        self.assertTrue(limiter.forgive("::ffff:192.168.1.9"))
        self.assertFalse(limiter.banned("192.168.1.9"))
        self.assertTrue(limiter.banned("192.168.1.10"))
        self.assertFalse(limiter.forgive("192.168.1.99"))
    def test_failed_pairing_keeps_the_ban_and_a_good_pairing_clears_it(self):
        alpha=self.chat();bravo=self.chat(second=True)
        self.configure(alpha,"Alpha");self.configure(bravo,"Bravo")
        alpha.enable({"confirm":True});bravo.enable({"confirm":True})
        for chat in (alpha,bravo):chat.runtime.limiter.ban(HOST)
        window=alpha.pair_listen_start()
        failing=bravo.pair_connect(HOST,window["port"])
        def refuse():
            try:
                bravo.pair_confirm(failing["pair_id"],False)
                return True
            except ValueError:return False
        self.assertTrue(wait_for(refuse))
        self.assertTrue(wait_for(lambda:bravo.pair_state(failing["pair_id"])["state"] in ("mismatch","failed")))
        self.assertTrue(alpha.runtime.limiter.banned(HOST))
        self.assertTrue(bravo.runtime.limiter.banned(HOST))
        alpha.test_auto_confirm=bravo.test_auto_confirm=True
        good=bravo.pair_connect(HOST,window["port"])
        self.assertTrue(wait_for(lambda:bravo.pair_state(good["pair_id"])["state"]=="paired"))
        self.assertTrue(wait_for(lambda:len(alpha.online())==1 and len(bravo.online())==1,limits.BAN_SECONDS/30))
        self.assertFalse(alpha.runtime.limiter.banned(HOST))
    def test_re_pair_restarts_a_dialer_that_sleeps_in_backoff(self):
        alpha=self.chat();bravo=self.chat(second=True)
        self.configure(alpha,"Alpha");self.configure(bravo,"Bravo")
        alpha.enable({"confirm":True});bravo.enable({"confirm":True})
        alpha.test_auto_confirm=bravo.test_auto_confirm=True
        first=bravo.pair_connect(HOST,alpha.pair_listen_start()["port"])
        self.assertTrue(wait_for(lambda:bravo.pair_state(first["pair_id"])["state"]=="paired"))
        self.assertTrue(wait_for(lambda:len(alpha.online())==1 and len(bravo.online())==1))
        alpha.runtime._ensure_dialer=lambda device:None
        alpha.revoke(bravo.identity.device_id)
        self.assertTrue(wait_for(lambda:not bravo.online()))
        device=alpha.identity.device_id
        runtime=bravo.runtime
        async def backoff():await asyncio.sleep(limits.RECONNECT_MAX_SECONDS)
        async def install():
            old=runtime.dialers.get(device)
            if old is not None:old.cancel()
            runtime.dialers[device]=runtime.spawn(backoff())
        runtime._threadsafe(install(),5)
        second=bravo.pair_connect(HOST,alpha.pair_listen_start()["port"])
        self.assertTrue(wait_for(lambda:bravo.pair_state(second["pair_id"])["state"]=="paired"))
        started=time.monotonic()
        self.assertTrue(wait_for(lambda:len(alpha.online())==1 and len(bravo.online())==1,limits.RECONNECT_MAX_SECONDS/3))
        self.assertLess(time.monotonic()-started,limits.RECONNECT_MAX_SECONDS/3)
class OwnMessagesAfterNewIdentity(TeamChatCase):
    def test_messages_from_older_identities_stay_own(self):
        chat=self.chat()
        chat.load_identity(create=True)
        room=chat.room_create("adhoc","Solo")
        first=chat.send(room["uid"],"before rotation")
        old_device=chat.identity.device_id
        chat.rotate_identity("NEW IDENTITY")
        self.assertNotEqual(old_device,chat.identity.device_id)
        later=chat.room_create("adhoc","Solo again")
        second=chat.send(later["uid"],"after rotation")
        chat.forget_identity()
        chat.load_identity(create=True)
        for room_uid,uid in ((room["uid"],first["uid"]),(later["uid"],second["uid"])):
            row=[item for item in chat.messages(room_uid) if item["uid"]==uid][0]
            self.assertTrue(row["own"])
            self.assertEqual("You",row["sender_label"])
            self.assertTrue(all(item["own"] for item in chat.search(room_uid,"rotation")))
            self.assertEqual(0,chat.poll(0)["unread"].get(room_uid,0))
        self.assertNotIn("past_device_ids",chat.settings_get())
        self.assertIn(old_device,chat.db(store.past_devices))
class BindClassification(TeamChatCase):
    ENTRIES=[{"name":"eth0","description":"Intel","address":"192.168.56.20","prefix":24},{"name":"Ethernet 3","description":"Carrier uplink","address":"100.72.4.9","prefix":10},{"name":"tun0","description":"OpenVPN","address":"10.8.0.6","prefix":24},{"name":"wan","description":"Uplink","address":"8.8.4.4","prefix":24}]
    def entries(self):
        out=[]
        for entry in self.ENTRIES:
            item=dict(entry,family="ipv4",scope="",profile="",assumed_prefix=False)
            item["vpn"]=netpolicy.vpn_like(item)
            item["cgnat"]=netpolicy.is_cgnat(netpolicy.parse(item["address"])[0])
            item["allowed"]=netpolicy.in_allowed_range(netpolicy.parse(item["address"])[0]) or item["cgnat"]
            out.append(item)
        return out
    def test_policy_classes(self):
        self.assertEqual({"bind":"ok","bind_reason":""},netpolicy.bind_class("192.168.56.20",{"name":"eth0"}))
        self.assertEqual({"bind":"confirm","bind_reason":"carrier grade NAT"},netpolicy.bind_class("100.72.4.9",{"name":"Ethernet 3"}))
        self.assertEqual("confirm",netpolicy.bind_class("10.8.0.6",{"name":"tun0"})["bind"])
        self.assertEqual({"bind":"refused","bind_reason":"public address"},netpolicy.bind_class("8.8.4.4",{"name":"wan"}))
        self.assertEqual("refused",netpolicy.bind_class("0.0.0.0")["bind"])
    def test_bridge_lists_the_class_and_the_backend_agrees(self):
        entries=self.entries()
        chat=service.TeamChat(None,core={"netif":types.SimpleNamespace(interfaces=lambda include_profile=True:[dict(item) for item in entries])})
        listed={item["address"]:item for item in chat.interfaces()}
        self.assertEqual(["ok","confirm","confirm","refused"],[listed[item["address"]]["bind"] for item in entries])
        for address,item in listed.items():
            if item["bind"]=="refused":
                with self.assertRaises(ValueError):chat.settings_set({"bind_address":address,"confirm":"BIND VPN"})
                continue
            if item["bind"]=="confirm":
                with self.assertRaises(ValueError):chat.settings_set({"bind_address":address})
            self.assertEqual(address,chat.settings_set({"bind_address":address,"confirm":"BIND VPN" if item["bind"]=="confirm" else ""})["bind_address"])
if __name__=="__main__":unittest.main()
