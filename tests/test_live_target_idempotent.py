import inspect,sqlite3,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Bridge import api,mcp_app_tools,profiles_api
from Cores.Services import targets_service
class _Isolated(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        store=targets_service.Store()
        self.ids=[]
        for name in ("alpha","beta"):
            ok,message,row=store.create_profile_target(name,"host")
            self.assertTrue(ok,message)
            self.ids.append(row["id"])
    def tearDown(self):self.iso.stop()
    def live(self):return [t["id"] for t in targets_service.Store().targets if t.get("status")=="live"]
class StoreTests(_Isolated):
    def test_set_live_twice_keeps_the_target_live(self):
        store=targets_service.Store()
        self.assertEqual((True,"Using"),store.set_live_target(self.ids[0]))
        self.assertEqual((True,"No change"),store.set_live_target(self.ids[0]))
        self.assertEqual([self.ids[0]],self.live())
    def test_set_live_moves_the_live_mark_to_another_target(self):
        store=targets_service.Store()
        store.set_live_target(self.ids[0]);store.set_live_target(self.ids[1])
        self.assertEqual([self.ids[1]],self.live())
    def test_clear_is_its_own_call_and_is_idempotent(self):
        store=targets_service.Store()
        store.set_live_target(self.ids[0])
        self.assertEqual((True,"Cleared"),store.clear_live_target())
        self.assertEqual([],self.live())
        self.assertEqual((True,"No change"),store.clear_live_target())
    def test_unknown_and_missing_ids_are_still_refused(self):
        store=targets_service.Store()
        self.assertEqual((False,"Missing id"),store.set_live_target(""))
        self.assertEqual((False,"Not found"),store.set_live_target("nope"))
class BridgeTests(_Isolated):
    def test_profiles_set_live_twice_stays_live_and_clear_live_clears(self):
        profiles=profiles_api.ProfilesAPI()
        for _ in range(2):
            status={item["id"]:item["status"] for item in profiles.set_live(self.ids[0])}
            self.assertEqual("live",status[self.ids[0]])
        status={item["id"]:item["status"] for item in profiles.clear_live()}
        self.assertEqual({"not_used"},set(status.values()))
        self.assertEqual([],self.live())
    def test_targets_set_live_twice_stays_live_and_clear_live_target_clears(self):
        targets=api.TargetsAPI()
        for _ in range(2):targets.set_live_target(self.ids[1])
        self.assertEqual([self.ids[1]],self.live())
        self.assertEqual({"not_used"},{item["status"] for item in targets.clear_live_target()})
    def test_the_mini_window_has_its_own_clear_call(self):
        mini=api.MiniApi()
        for _ in range(2):mini.set_live_target(self.ids[0])
        self.assertEqual([self.ids[0]],self.live())
        mini.clear_live_target()
        self.assertEqual([],self.live())
    def test_the_mini_profiles_allow_list_gains_no_clear_call(self):
        self.assertNotIn("clear_live",profiles_api.MINI_PROFILE_METHODS)
        self.assertFalse(hasattr(profiles_api.MiniProfilesAPI,"clear_live"))
class McpTests(unittest.TestCase):
    def test_the_tool_says_it_is_idempotent_and_no_tool_clears_the_live_target(self):
        source=inspect.getsource(mcp_app_tools)
        self.assertIn("Calling it for the target that is already live changes nothing",source)
        self.assertNotIn("clear_live",source)
if __name__=="__main__":unittest.main()
