import json,unittest
from _loot_fixture import LootCase,SECRET_ALICE
from Cores import recycle_bin
from Cores.Services import loot_service as loot
from Cores.Services import loot_checks as checks
class RecordManyTests(LootCase):
    def item(self,**fields):
        base={"loot_id":self.alice,"host":"192.0.2.5","service":"smb","port":445,"result":"success","checked_at":"2026-12-01T10:00:00Z"}
        base.update(fields);return base
    def test_upsert_counts_and_newer_wins(self):
        first=checks.record_many(self.workspace,[self.item(),self.item(host="192.0.2.10",result="fail")],"netexec","imp-1")
        self.assertEqual({"added":2,"updated":0,"skipped":0},first)
        self.assertEqual({"added":0,"updated":0,"skipped":2},checks.record_many(self.workspace,[self.item(),self.item(host="192.0.2.10",result="fail")],"netexec"))
        newer=checks.record_many(self.workspace,[self.item(result="admin",checked_at="2026-12-02T09:00:00+00:00")],"netexec")
        self.assertEqual({"added":0,"updated":1,"skipped":0},newer)
        older=checks.record_many(self.workspace,[self.item(result="fail",checked_at="2026-11-01T09:00:00Z")],"netexec")
        self.assertEqual({"added":0,"updated":0,"skipped":1},older)
        rows=checks.checks_of(self.alice)
        smb=next(row for row in rows if row["host"]=="192.0.2.5")
        self.assertEqual("admin",smb["result"]);self.assertTrue(smb["admin"]);self.assertEqual("imp-1",smb["import_id"]);self.assertEqual("netexec",smb["source"])
    def test_unique_key_includes_empty_port(self):
        checks.record_many(self.workspace,[self.item(port=None),self.item(port="")],"manual")
        checks.record_many(self.workspace,[self.item(port=None,result="fail",checked_at="2026-12-03T00:00:00Z")],"manual")
        with self.db() as con:rows=con.execute("SELECT result,port FROM LootChecks WHERE loot_id=?",(self.alice,)).fetchall()
        self.assertEqual([("fail",None)],rows)
    def test_host_is_normalized_and_matched_to_profiles(self):
        checks.record_many(self.workspace,[self.item(host="FILES01.corp.example.com."),self.item(host="192.0.2.10"),self.item(host="[2001:DB8::1]"),self.item(host="192.0.2.20",service="winrm",port=5985)],"netexec")
        rows={(row["host"],row["service"]):row for row in checks.checks_of(self.alice)}
        self.assertEqual((self.dc,"h_files"),(rows[("files01.corp.example.com","smb")]["target_id"],rows[("files01.corp.example.com","smb")]["host_record_id"]))
        self.assertEqual((self.dc,"h_files"),(rows[("192.0.2.20","winrm")]["target_id"],rows[("192.0.2.20","winrm")]["host_record_id"]))
        self.assertEqual((self.web,""),(rows[("192.0.2.10","smb")]["target_id"],rows[("192.0.2.10","smb")]["host_record_id"]))
        self.assertEqual("",rows[("2001:db8::1","smb")]["target_id"])
        self.assertEqual("web01",rows[("192.0.2.10","smb")]["target_name"])
    def test_invalid_items_and_foreign_loot_are_skipped(self):
        bad=[self.item(result="pwned"),self.item(host="two words"),self.item(port=70000),self.item(service="smb;rm"),self.item(loot_id=999999),self.item(checked_at="yesterday"),"not a dict"]
        self.assertEqual({"added":0,"updated":0,"skipped":len(bad)},checks.record_many(self.workspace,bad,"netexec"))
        with self.assertRaises(ValueError):checks.record_many(self.workspace,[self.item()],"hydra")
        with self.assertRaises(ValueError):checks.record_many(self.workspace,[self.item()]*(checks.RECORD_MANY_MAX+1),"netexec")
    def test_result_validation_on_single_add(self):
        for fields in ({"result":"owned"},{"port":0},{"host":""},{"loot_id":"x"}):
            with self.assertRaises(ValueError):checks.add_check(self.item(**fields))
        saved=checks.add_check(self.item(result="success",admin=True))
        self.assertTrue(saved["admin"]);self.assertEqual("manual",saved["source"]);self.assertEqual("added",saved["outcome"])
        failed=checks.add_check(self.item(result="fail",admin=True))
        self.assertFalse(failed["admin"]);self.assertEqual("updated",failed["outcome"])
    def test_every_result_kind_is_accepted(self):
        items=[self.item(service="s%d"%index,result=result) for index,result in enumerate(checks.RESULTS)]
        self.assertEqual(len(checks.RESULTS),checks.record_many(self.workspace,items,"import")["added"])
    def test_update_and_delete(self):
        first=checks.add_check(self.item())
        second=checks.add_check(self.item(service="winrm",port=5985))
        changed=checks.update_check(first["id"],{"result":"locked","note":"three tries"})
        self.assertEqual(("locked","three tries"),(changed["result"],changed["note"]))
        with self.assertRaises(ValueError):checks.update_check(second["id"],{"service":"smb","port":445})
        moved=checks.update_check(second["id"],{"host":"192.0.2.10"})
        self.assertEqual(self.web,moved["target_id"])
        self.assertTrue(checks.delete_check(first["id"]))
        with self.assertRaises(ValueError):checks.delete_check(first["id"])
        self.assertEqual([second["id"]],[row["id"] for row in checks.checks_of(self.alice)])
    def test_for_graph_lists_success_edges_only(self):
        checks.record_many(self.workspace,[self.item(),self.item(host="192.0.2.10",result="fail"),self.item(loot_id=self.admin,host="192.0.2.10",result="admin")],"netexec")
        edges=checks.for_graph(self.workspace,None)
        self.assertEqual({(self.alice,"192.0.2.5",False),(self.admin,"192.0.2.10",True)},{(edge["loot_id"],edge["host"],edge["admin"]) for edge in edges})
        self.assertEqual([self.admin],[edge["loot_id"] for edge in checks.for_graph(self.workspace,[self.web])])
        self.assertNotIn(SECRET_ALICE,json.dumps(edges))
class RecycleBinTests(LootCase):
    def test_bin_round_trip_keeps_checks(self):
        checks.record_many(self.workspace,[{"loot_id":self.alice,"host":"192.0.2.5","service":"smb","port":445,"result":"admin","note":"local admin"},{"loot_id":self.alice,"host":"192.0.2.10","service":"ssh","result":"fail"}],"netexec")
        loot.delete(self.alice)
        with self.db() as con:
            self.assertEqual(0,con.execute("SELECT COUNT(*) FROM LootChecks WHERE loot_id=?",(self.alice,)).fetchone()[0])
            payload=json.loads(con.execute("SELECT payload FROM RecycleBin WHERE entity_type='loot' ORDER BY id DESC").fetchone()[0])
        self.assertEqual(2,len(payload["checks"]));self.assertEqual(self.alice,payload["loot"]["id"])
        with self.db() as con:entry_id=con.execute("SELECT id FROM RecycleBin WHERE entity_type='loot' ORDER BY id DESC").fetchone()[0]
        result=recycle_bin.restore_entry(entry_id)
        self.assertTrue(result[0] if isinstance(result,tuple) else result,result)
        restored=checks.checks_of(self.alice)
        self.assertEqual({("192.0.2.5","admin","local admin"),("192.0.2.10","fail","")},{(row["host"],row["result"],row["note"]) for row in restored})
    def test_restore_into_a_new_id_moves_the_checks(self):
        checks.add_check({"loot_id":self.alice,"host":"192.0.2.5","result":"success"})
        loot.delete(self.alice)
        with self.db() as con:
            payload=json.loads(con.execute("SELECT payload FROM RecycleBin WHERE entity_type='loot' ORDER BY id DESC").fetchone()[0])
        payload["loot"]["id"]=self.admin
        with self.db() as con:
            new_id=loot.restore_from_bin(con.cursor(),payload)
            con.commit()
        self.assertNotEqual(self.admin,new_id)
        self.assertEqual(["192.0.2.5"],[row["host"] for row in checks.checks_of(new_id)])
if __name__=="__main__":unittest.main()
