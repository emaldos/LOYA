import json,os,unittest
from _isolate import IsolatedData
import _fake_cve as F
from Cores import common_db
from Cores.Bridge import api
from Cores.Bridge.cve_api import CveAPI
from Cores.Services import cve_service as cve
class PageSizeTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.path=os.path.join(self.dir,"settings.json")
        self._orig=api._settings_path
        api._settings_path=lambda:self.path
        self.write({"theme":"dark"})
        self.targets=api.TargetsAPI();self.cves=CveAPI()
    def tearDown(self):
        api._settings_path=self._orig
        self.iso.stop()
    def write(self,data):
        with open(self.path,"w",encoding="utf-8") as f:json.dump(data,f)
    def stored(self):
        with open(self.path,encoding="utf-8") as f:return json.load(f)
    def test_defaults(self):
        self.assertEqual({"targets":20,"elements":20,"loot":20},self.targets.get_page_sizes())
        self.assertEqual(20,self.cves.get_page_size())
    def test_each_tab_keeps_its_own_size(self):
        self.assertEqual(50,self.targets.set_page_size("loot","50"));self.targets.set_page_size("targets",100);self.cves.set_page_size(10)
        self.assertEqual({"targets":100,"elements":20,"loot":50},self.targets.get_page_sizes())
        self.assertEqual(10,self.cves.get_page_size())
        self.assertEqual("dark",self.stored()["theme"])
    def test_a_failed_write_is_reported(self):
        from unittest import mock
        from Cores import settings_lock
        with mock.patch.object(settings_lock,"write_json",lambda *_arguments:False):
            for tab in ("targets","elements","loot"):
                with self.assertRaises(ValueError):self.targets.set_page_size(tab,50)
        self.assertEqual({"theme":"dark"},self.stored())
    def test_bad_values_are_refused(self):
        for tab,size in (("loot",7),("loot","x"),("loot",None),("other",20),(None,20),([],20)):
            with self.assertRaises(ValueError):self.targets.set_page_size(tab,size)
        for size in (7,"x",None,5000):
            with self.assertRaises(cve.CveError):self.cves.set_page_size(size)
        self.assertEqual({"theme":"dark"},self.stored())
    def test_hand_edited_values_fall_back(self):
        self.write({"loot_page_size":33,"targets_page_size":"50","cve_news_page_size":5})
        self.assertEqual({"targets":20,"elements":20,"loot":20},self.targets.get_page_sizes())
        self.assertEqual(20,self.cves.get_page_size())
class FeedPagesTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        base=cve.parse_nvd(F.nvd_cve())
        with cve._db() as con:
            for i in range(45):
                record=dict(base,id="CVE-2026-%05d"%(10000+i),published="2026-11-%02dT10:00:00.000"%(1+i%28))
                cve._store(con.cursor(),record,"new",cve._now_iso())
            con.commit()
    def tearDown(self):
        common_db.set_locked(False)
        self.iso.stop()
    def ids(self,**filters):
        return [item["id"] for item in cve.feed(filters)["items"]]
    def test_pages_cover_the_feed_once(self):
        pages=[self.ids(limit=20,offset=offset) for offset in (0,20,40)]
        self.assertEqual([20,20,5],[len(page) for page in pages])
        self.assertEqual(45,len({i for page in pages for i in page}))
        self.assertEqual([],self.ids(limit=20,offset=60))
    def test_unread_and_total_count_the_whole_list(self):
        cve.mark_read(self.ids(limit=3))
        out=cve.feed({"limit":10,"offset":20})
        self.assertEqual((45,42,10),(out["total"],out["unread"],len(out["items"])))
    def test_reading_under_unread_only_does_not_shift_the_pages(self):
        first=self.ids(limit=20,unread_only=True);second=self.ids(limit=20,offset=20,unread_only=True)
        opened=first[:5];cve.mark_read(opened)
        self.assertEqual(second[5:],self.ids(limit=20,offset=20,unread_only=True)[:15])
        self.assertEqual(first,self.ids(limit=20,unread_only=True,keep=opened))
        self.assertEqual(second,self.ids(limit=20,offset=20,unread_only=True,keep=opened))
        self.assertEqual(45,cve.feed({"unread_only":True,"keep":opened})["total"])
    def test_keep_only_takes_cve_ids(self):
        cve.mark_all_read()
        for keep in ("x",["1) OR (1=1"],{"a":1},[None,7],None):
            self.assertEqual([],self.ids(unread_only=True,keep=keep))
        self.assertEqual(["CVE-2026-10003"],self.ids(unread_only=True,keep=["cve-2026-10003","junk"]))
        self.assertEqual(45,cve.feed({"keep":["CVE-2026-10003"]})["total"])
    def test_locked_feed_is_refused(self):
        common_db.set_locked(True)
        with self.assertRaises(cve.CveError):cve.feed({"limit":20})
if __name__=="__main__":unittest.main()
