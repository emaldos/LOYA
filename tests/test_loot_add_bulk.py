import time,unittest
from unittest import mock
from _loot_fixture import LootCase,SECRET_HASH
from Cores.Services import loot_service as loot
class AddBulkTests(LootCase):
    def test_twenty_thousand_items_in_one_transaction_keep_input_order(self):
        items=[{"username":"user%05d"%index,"secret":"Pass-%05d!"%index,"kind":"password"} for index in range(loot.ADD_BULK_MAX)]
        real=loot._db
        opened=[]
        def counting():
            opened.append(1)
            return real()
        started=time.time()
        with mock.patch.object(loot,"_db",counting):result=loot.add_bulk(items,self.dc,"secretsdump",import_id="imp-9")
        self.assertEqual(1,len(opened))
        self.assertLess(time.time()-started,120)
        self.assertEqual((loot.ADD_BULK_MAX,0,0),(result["added"],result["duplicates"],result["invalid"]))
        self.assertEqual(loot.ADD_BULK_MAX,len(result["ids"]))
        self.assertEqual(sorted(result["ids"]),result["ids"])
        with self.db() as con:
            first=con.execute("SELECT username,target_id,source FROM TargetLoot WHERE id=?",(result["ids"][0],)).fetchone()
            last=con.execute("SELECT username FROM TargetLoot WHERE id=?",(result["ids"][-1],)).fetchone()
        self.assertEqual(("user00000",self.dc,"secretsdump"),first);self.assertEqual(("user19999",),last)
        self.assertEqual("imp-9",result["import_id"])
    def test_over_the_cap_is_refused(self):
        with self.assertRaises(ValueError):loot.add_bulk([{"username":"x"}]*(loot.ADD_BULK_MAX+1))
        with self.assertRaises(ValueError):loot.add_bulk([])
    def test_dedupe_like_add_within_and_across_batches(self):
        items=[{"username":"alice","secret":"Winter2026!alice","kind":"password","target_id":self.dc},{"username":"carol","secret":"Spring!","kind":"password"},{"username":"CAROL","secret":"Spring!","kind":"password","note":"from potfile"},{"username":"Administrator","secret":SECRET_HASH.upper(),"kind":"hash"}]
        result=loot.add_bulk(items,"","import")
        self.assertEqual((1,3),(result["added"],result["duplicates"]))
        self.assertEqual(self.alice,result["ids"][0]);self.assertEqual(result["ids"][1],result["ids"][2]);self.assertEqual(self.admin,result["ids"][3])
        self.assertEqual("from potfile",loot.get(result["ids"][1])["note"])
    def test_invalid_items_keep_their_place(self):
        result=loot.add_bulk([{"username":"dave","secret":"pw1"},{},{"username":"erin","target_id":"missing-target"},{"username":"frank","kind":"weird"},{"username":"gina"}])
        self.assertEqual(3,result["invalid"]);self.assertEqual(2,result["added"])
        self.assertIsNone(result["ids"][1]);self.assertIsNone(result["ids"][2]);self.assertIsNone(result["ids"][3])
        self.assertEqual([1,2,3],[error["index"] for error in result["errors"]])
        self.assertIsInstance(result["ids"][0],int);self.assertIsInstance(result["ids"][4],int)
    def test_per_item_target_and_source_override_the_defaults(self):
        result=loot.add_bulk([{"username":"hank","target_id":self.web,"source":"responder"},{"username":"ivy"}],self.dc,"kerbrute")
        rows=loot.items_by_ids(result["ids"])
        self.assertEqual([(self.web,"responder"),(self.dc,"kerbrute")],[(row["target_id"],row["source"]) for row in rows])
class FindBySecretTests(LootCase):
    def test_matches_by_value_without_returning_secrets(self):
        found=loot.find_by_secret(self.workspace,[SECRET_HASH.upper(),"Winter2026!alice","not-stored",""])
        self.assertEqual({SECRET_HASH.upper():[self.admin],"Winter2026!alice":[self.alice]},found)
        self.assertEqual({},loot.find_by_secret(self.workspace,["nothing"]))
        self.assertEqual({},loot.find_by_secret(self.workspace,None))
    def test_other_workspaces_do_not_match(self):
        from Cores.Services import targets_service as ts
        ts.create_profile("Other")
        other_id=next(p["id"] for p in ts.list_profiles() if p.get("name")=="Other")
        self.assertEqual({},loot.find_by_secret(other_id,[SECRET_HASH]))
if __name__=="__main__":unittest.main()
