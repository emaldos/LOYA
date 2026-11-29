import json,os,threading,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import settings_lock
from Cores.Bridge import api,mcp_app_tools
from Cores.Services import ai_chat_service,ai_service,dashboard_service,search_service,terminal_service
class WatchedLock:
    def __init__(self,lock):
        self.lock=lock;self.depth=0
    def __enter__(self):
        self.lock.acquire();self.depth+=1
        return self
    def __exit__(self,*_details):
        self.depth-=1;self.lock.release()
class FavoritesTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.path=os.path.join(self.dir,"settings.json")
        self.write({"theme":"dark","mini_window":{"w":500,"favorites":["Commands:1"],"favorites_only":True}})
        self.search=api.SearchAPI()
    def tearDown(self):
        ai_service.revoke_session_grant()
        self.iso.stop()
    def write(self,data):
        with open(self.path,"w",encoding="utf-8") as f:json.dump(data,f)
    def stored(self):
        with open(self.path,encoding="utf-8") as f:return json.load(f)
    def test_one_star_changes_only_that_star(self):
        self.assertEqual({"favorites":["Commands:1","CommandsNotes:2"],"favorites_only":True},self.search.set_favorite("CommandsNotes:2",True))
        self.assertEqual({"favorites":["CommandsNotes:2"],"favorites_only":True},self.search.set_favorite("Commands:1",False))
        self.assertEqual({"theme":"dark","mini_window":{"w":500,"favorites":["CommandsNotes:2"],"favorites_only":True}},self.stored())
    def test_a_repeated_change_is_harmless(self):
        for _time in range(2):self.assertEqual(["Commands:1"],self.search.set_favorite("Commands:1",True)["favorites"])
        for _time in range(2):self.assertEqual([],self.search.set_favorite("Commands:1",False)["favorites"])
    def test_the_filter_changes_only_the_filter(self):
        self.assertEqual({"favorites":["Commands:1"],"favorites_only":False},self.search.set_favorites_only(False))
        self.assertEqual({"theme":"dark","mini_window":{"w":500,"favorites":["Commands:1"],"favorites_only":False}},self.stored())
    def test_bad_keys_are_refused_and_bad_stored_data_is_repaired(self):
        for key in ("","  ",None,"x"*4001):
            with self.assertRaises(ValueError):self.search.set_favorite(key,True)
        for broken in ({"mini_window":"text"},{"mini_window":{"favorites":"text"}},{"mini_window":{"favorites":[None,""," "]}},{}):
            self.write(broken)
            self.assertIn("Commands:3",self.search.set_favorite("Commands:3",True)["favorites"])
    def test_every_change_reads_and_writes_under_the_settings_lock(self):
        watched=WatchedLock(threading.RLock());seen=[]
        read,write=settings_lock.read_json,settings_lock.write_json
        def read_json(*arguments):
            seen.append(("read",watched.depth));return read(*arguments)
        def write_json(*arguments):
            seen.append(("write",watched.depth));return write(*arguments)
        with mock.patch.object(settings_lock,"SETTINGS_LOCK",watched),mock.patch.object(settings_lock,"read_json",read_json),mock.patch.object(settings_lock,"write_json",write_json):
            for change in (lambda:self.search.set_favorite("Commands:2",True),lambda:self.search.set_favorites_only(False),lambda:self.search.set_favorites(["Commands:4"],True)):
                del seen[:]
                change()
                self.assertEqual([("read",1),("write",1)],seen)
        self.assertEqual({"favorites":["Commands:4"],"favorites_only":True},self.search.favorites())
    def test_stars_from_many_threads_are_all_kept(self):
        keys=[f"Commands:{number}" for number in range(2,42)]
        threads=[threading.Thread(target=self.search.set_favorite,args=(key,True)) for key in keys]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual(set(keys)|{"Commands:1"},set(self.search.favorites()["favorites"]))
    def test_a_failed_write_is_reported_and_changes_nothing(self):
        before=self.stored()
        with mock.patch.object(settings_lock,"write_json",lambda *_arguments:False),mock.patch.object(search_service,"_write_json",lambda *_arguments:False):
            for change in (lambda:self.search.set_favorite("Commands:2",True),lambda:self.search.set_favorites_only(False),lambda:self.search.set_favorites([],False)):
                with self.assertRaises(ValueError):change()
            commands=api.CommandsAPI()
            for change in (lambda:commands.set_fill_live(False),lambda:commands.set_page_size(50)):
                with self.assertRaises(ValueError):change()
        self.assertEqual(before,self.stored())
    def test_a_star_made_while_the_ai_tool_runs_is_kept(self):
        ai_service.set_permission_levels({"quickrun_edit":"allow"})
        original=api.SearchAPI.favorites;starred=[]
        def favorites(search):
            result=original(search)
            if not starred:
                starred.append(True)
                search_service.save_favorites(result["favorites"]+["Commands:99"],result["favorites_only"])
            return result
        search_service.save_favorites(["Commands:1"],True)
        with mock.patch.object(api.SearchAPI,"favorites",favorites):
            ok,result=ai_chat_service._call_tool("quickrun_favorite_set",{"key":"CommandsNotes:7"})
            self.assertTrue(ok,result)
            favorites(api.SearchAPI())
        stored=set(self.search.favorites()["favorites"])
        self.assertTrue({"Commands:1","Commands:99","CommandsNotes:7"}<=stored,stored)
    def test_the_ai_tool_makes_one_call_that_changes_the_list(self):
        ai_service.set_permission_levels({"quickrun_edit":"allow"})
        writes=[]
        original=settings_lock.write_json
        def write_json(path,data):
            if os.path.basename(path)=="settings.json":writes.append(json.loads(json.dumps(data.get("mini_window"))))
            return original(path,data)
        with mock.patch.object(settings_lock,"write_json",write_json),mock.patch.object(api.SearchAPI,"favorites",side_effect=AssertionError("read outside the lock")),mock.patch.object(api.SearchAPI,"set_favorites",side_effect=AssertionError("whole list written")):
            ok,result=ai_chat_service._call_tool("quickrun_favorite_set",{"key":"CommandsNotes:7","favorite":True})
        self.assertTrue(ok,result)
        self.assertIn("quickrun",mcp_app_tools.ui_events)
        self.assertEqual(["Commands:1","CommandsNotes:7"],result["favorites"])
        self.assertEqual([["Commands:1","CommandsNotes:7"]],[item["favorites"] for item in writes])
    def test_the_dashboard_writes_settings_under_the_same_lock(self):
        self.assertIs(settings_lock.SETTINGS_LOCK,dashboard_service._settings_lock)
        self.assertIs(settings_lock.SETTINGS_LOCK,terminal_service._settings_lock)
    def test_a_star_made_during_a_dashboard_save_is_kept(self):
        original=dashboard_service._write_settings
        finished=[]
        def write(data):
            def star():
                if settings_lock.SETTINGS_LOCK.acquire(blocking=False):
                    try:self.search.set_favorites(["Commands:1","Commands:50"],True)
                    finally:settings_lock.SETTINGS_LOCK.release()
                    finished.append(True)
            thread=threading.Thread(target=star);thread.start();thread.join()
            original(data)
        with mock.patch.object(dashboard_service,"_write_settings",write):dashboard_service.save_layout([])
        if not finished:self.search.set_favorites(["Commands:1","Commands:50"],True)
        self.assertEqual(["Commands:1","Commands:50"],self.search.favorites()["favorites"])
    def test_the_mini_window_has_the_same_calls(self):
        mini=api.MiniApi()
        self.assertEqual(["Commands:1","Commands:8"],mini.search.set_favorite("Commands:8",True)["favorites"])
        self.assertEqual(["Commands:1","Commands:8"],mini.settings()["favorites"])
        self.assertFalse(mini.search.set_favorites_only(False)["favorites_only"])
        self.assertFalse(mini.settings()["favorites_only"])
if __name__=="__main__":unittest.main()
