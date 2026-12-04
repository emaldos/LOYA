import os,socket,sys,time,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import HOST,TeamChatCase,audit_text,wait_for
from Cores import common_db
from Cores.Services.teamchat import store
def bindable(port):
    with socket.socket() as probe:
        if os.name!="nt":probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:
            probe.bind((HOST,port))
            return True
        except OSError:return False
def accepts_connections(port):
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex((HOST,port))==0
class PanicTests(TeamChatCase):
    def paired(self):
        alpha=self.chat();bravo=self.chat(second=True)
        self.alpha_port=self.configure(alpha,"Alpha");self.configure(bravo,"Bravo")
        alpha.enable({"confirm":True});bravo.enable({"confirm":True})
        alpha.test_auto_confirm=bravo.test_auto_confirm=True
        window=alpha.pair_listen_start()
        bravo.pair_connect(HOST,window["port"])
        self.assertTrue(wait_for(lambda:len(alpha.online())==1 and len(bravo.online())==1))
        return alpha,bravo
    def test_panic_closes_the_listener_fast_aborts_sessions_and_wipes_keys(self):
        alpha,bravo=self.paired()
        sessions=[link.session for link in alpha.runtime.links.values()]
        keys=[material for session in sessions for material in session.key_material()]
        self.assertTrue(all(any(material) for material in keys))
        self.assertFalse(bindable(self.alpha_port),"the probe must see the live listener")
        started=time.monotonic()
        result=alpha.panic({})
        self.assertLess(result["closed_ms"],200)
        self.assertTrue(bindable(self.alpha_port),"the chat port is still bound")
        self.assertFalse(accepts_connections(self.alpha_port),"a socket still accepts on the chat port")
        self.assertLess(time.monotonic()-started,5)
        self.assertEqual(1,result["sessions"])
        self.assertTrue(all(session.closed for session in sessions))
        self.assertTrue(all(not any(material) for material in keys))
        self.assertFalse(alpha.running())
        self.assertFalse(alpha.settings_get()["enabled"])
        self.assertTrue(wait_for(lambda:not bravo.online()))
        self.assertIn("teamchat_panic",audit_text())
    def test_panic_without_sessions_frees_the_port_and_pairing_port(self):
        alpha=self.chat()
        port=self.configure(alpha,"Alpha")
        alpha.enable({"confirm":True})
        alpha.pair_listen_start()
        self.assertFalse(bindable(port));self.assertFalse(bindable(port+1))
        result=alpha.panic({})
        self.assertLess(result["closed_ms"],200)
        self.assertTrue(bindable(port));self.assertTrue(bindable(port+1))
    def test_panic_options_forget_identity_and_delete_history(self):
        alpha,bravo=self.paired()
        room=alpha.room_create("adhoc","Ops",members=[bravo.identity.device_id])
        alpha.send(room["uid"],"keep or delete")
        old_device=alpha.identity.device_id
        result=alpha.panic({"forget_identity":True,"delete_history":True,"confirm":"WRONG"})
        self.assertTrue(result["identity_forgotten"]);self.assertFalse(result["history_deleted"])
        self.assertTrue(result["messages"])
        self.assertEqual(1,alpha.db(lambda cur:cur.execute("SELECT COUNT(*) FROM TeamChatMessages WHERE kind='text'").fetchone()[0]))
        self.assertEqual(["needs_pairing"],[peer["state"] for peer in alpha.peers()])
        self.assertIsNone(alpha.db(store.get_secret,store.SECRET_DEVICE_KEY))
        alpha.panic({"delete_history":True,"confirm":"DELETE CHAT"})
        self.assertEqual(0,alpha.db(lambda cur:cur.execute("SELECT COUNT(*) FROM TeamChatMessages").fetchone()[0]))
        alpha.enable({"confirm":True})
        self.assertNotEqual(old_device,alpha.identity.device_id)
    def test_lock_pauses_and_unlock_resumes(self):
        alpha=self.chat()
        port=self.configure(alpha,"Alpha")
        alpha.enable({"confirm":True})
        alpha.stop("locked")
        self.assertFalse(alpha.running())
        self.assertTrue(bindable(port))
        self.assertIsNone(alpha.identity)
        self.assertEqual({},alpha.secret_cache)
        self.assertTrue(alpha.settings_get()["enabled"])
        self.assertIn("teamchat_paused",audit_text())
        common_db.set_locked(True)
        try:self.assertFalse(alpha.start_if_enabled())
        finally:common_db.set_locked(False)
        self.assertTrue(alpha.start_if_enabled())
        self.assertTrue(alpha.running())
        self.assertFalse(bindable(port))
    def test_identity_from_another_install_is_refused(self):
        alpha=self.chat()
        self.configure(alpha,"Alpha")
        alpha.enable({"confirm":True})
        alpha.stop("locked")
        alpha.marker.value="another-install"
        self.assertFalse(alpha.start_if_enabled())
        self.assertIn("another install",alpha.status()["last_error"])
        with self.assertRaises(ValueError):alpha.rotate_identity("nope")
        identity=alpha.rotate_identity("NEW IDENTITY")
        self.assertEqual(alpha.marker.value,alpha.db(store.setting,"install_marker"))
        self.assertTrue(alpha.start_if_enabled())
        self.assertEqual(identity["device_id"],alpha.identity.device_id)
if __name__=="__main__":unittest.main()
