import json,os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _teamchat_devices import TeamChatCase
from Cores.Bridge import mcp_teamchat_tools
from Cores.Services import ai_service
from Cores.Services.teamchat import messages,service,store
MARKER="SECRET-CHAT-MARKER"
class PermissionTests(unittest.TestCase):
    def test_permission_is_sensitive_and_denied_by_default(self):
        self.assertEqual(["teamchat_summary"],ai_service.PERMISSION_TOOL_MAP["teamchat_read"])
        self.assertEqual(("Team chat","Read"),ai_service.PERMISSION_LABELS["teamchat_read"])
        self.assertIn("teamchat_read",ai_service._SENSITIVE_PERMISSION_KEYS)
        self.assertEqual("deny",ai_service._DEFAULT_LEVELS["teamchat_read"])
        self.assertEqual("ask",ai_service.preset_levels("full")["teamchat_read"])
        self.assertEqual("deny",ai_service.preset_levels("read_only")["teamchat_read"])
        self.assertEqual("deny",ai_service.preset_levels("assistant")["teamchat_read"])
        mcp_teamchat_tools.register_permissions()
        self.assertEqual(["teamchat_summary"],ai_service.PERMISSION_TOOL_MAP["teamchat_read"])
        self.assertEqual(["teamchat_summary"],mcp_teamchat_tools.all_tool_names())
    def test_only_one_tool_and_no_write_tool(self):
        names=[]
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    names.append(function.__name__)
                    return function
                return wrap
        mcp_teamchat_tools.register(Server(),lambda name,arguments:None)
        self.assertEqual(["teamchat_summary"],names)
class SummaryTests(TeamChatCase):
    def test_summary_has_counts_only(self):
        alpha=self.chat();bravo=self.chat(second=True)
        for chat in (alpha,bravo):chat.load_identity(create=True)
        alpha.store_paired({"device_id":bravo.identity.device_id,"label":"Bravo "+MARKER,"public_key":bravo.identity.public_key_b64,"spki_sha256":bravo.identity.spki_sha256,"cert_pem":bravo.identity.cert_pem,"address":"10.9.8.7","port":47820})
        room=alpha.room_create("adhoc","Ops room",members=[bravo.identity.device_id])
        alpha.send(room["uid"],"text "+MARKER)
        share_uid=messages.new_uid()
        alpha.db(lambda cur:(store.insert_share(cur,share_uid,share_uid,"in","notes","label "+MARKER,{"notes":1},False,10,"0"*64,None,"offered"),store.insert_message(cur,share_uid,room["uid"],bravo.identity.device_id,"share","label "+MARKER,share_uid,"","t","received")))
        result=mcp_teamchat_tools.summary_result(alpha)
        text=json.dumps(result)
        for forbidden in (MARKER,"10.9.8.7",bravo.identity.spki_sha256[:16],bravo.identity.device_id,alpha.identity.device_id,"fingerprint"):self.assertNotIn(forbidden,text)
        self.assertEqual(1,result["paired_devices"])
        self.assertEqual({"notes":1},result["pending_shares"])
        self.assertEqual([{"name":"Ops room","kind":"adhoc","project_uid":"","members":2,"unread":1}],[{key:value for key,value in room.items() if key!="last_activity"} for room in result["rooms"]])
        self.assertFalse(result["enabled"])
    def test_bridge_returns_no_key_material(self):
        from Cores.Bridge.teamchat_api import TeamChatAPI
        alpha=self.chat();bravo=self.chat(second=True)
        for chat in (alpha,bravo):chat.load_identity(create=True)
        alpha.store_paired({"device_id":bravo.identity.device_id,"label":"Bravo","public_key":bravo.identity.public_key_b64,"spki_sha256":bravo.identity.spki_sha256,"cert_pem":bravo.identity.cert_pem,"beacon_key":"QkVBQ09O"})
        api=TeamChatAPI(alpha)
        secrets_=[alpha.db(store.get_secret,store.SECRET_DEVICE_KEY),alpha.db(store.get_secret,store.SECRET_BEACON_KEY),"BEGIN CERTIFICATE",bravo.identity.public_key_b64,"QkVBQ09O",alpha.db(store.setting,"install_marker")]
        text=json.dumps([api.settings_get(),api.identity(),api.peers(),api.status(),api.available(),api.poll(0),api.rooms()],default=str)
        for value in secrets_:self.assertNotIn(value,text)
        self.assertEqual(alpha.identity.device_id,api.identity()["device_id"])
    def test_ai_never_reaches_chat_content_through_search(self):
        from Cores.Services import search_service
        alpha=self.chat();alpha.load_identity(create=True)
        room=alpha.room_create("adhoc","Solo")
        alpha.send(room["uid"],"needle "+MARKER)
        found=json.dumps(search_service.search(MARKER) if hasattr(search_service,"search") else [],default=str)
        self.assertNotIn(MARKER,found)
if __name__=="__main__":unittest.main()
