import unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores.Services.osint import held,model
ITEM={"reason":"personal","kind":"value","label":"someone@gmail.com","type":"email","batch":{"fields":{"company.business_emails":["someone@gmail.com"]}}}
class HeldTests(OsintCase):
    def test_add_list_counts_take_drop(self):
        result=held.add_many(self.workspace_id,self.target_id,[ITEM,dict(ITEM,reason="nonsense"),dict(ITEM,label=""),"junk"],"spiderfoot","i_000000000001")
        self.assertEqual({"held":1,"dropped":3},result)
        items=held.list_for(self.workspace_id,self.target_id)
        self.assertEqual(1,len(items))
        item=items[0]
        self.assertEqual(("personal","someone@gmail.com","spiderfoot",True),(item["reason"],item["label"],item["source"],item["keepable"]))
        self.assertNotIn("batch",item)
        self.assertEqual({"total":1,"by_reason":{"personal":1}},held.counts(self.workspace_id,self.target_id))
        with model.connection() as con:
            taken=held.take(self.workspace_id,self.target_id,[item["id"]],con)
            self.assertEqual({"fields":{"company.business_emails":["someone@gmail.com"]}},taken[0]["batch"])
            self.assertEqual(1,held.drop(self.workspace_id,self.target_id,[item["id"]],con))
        self.assertEqual([],held.list_for(self.workspace_id,self.target_id))
    def test_items_expire(self):
        held.add_many(self.workspace_id,self.target_id,[ITEM])
        with mock.patch.object(model,"now",lambda:"2999-01-01T00:00:00+00:00"):
            self.assertEqual([],held.list_for(self.workspace_id,self.target_id))
            self.assertEqual(1,held.purge_expired())
        self.assertEqual(0,held.counts(self.workspace_id,self.target_id)["total"])
    def test_expiry_follows_the_setting(self):
        with mock.patch.object(model,"settings",lambda:dict(model.SETTINGS_DEFAULTS,held_days=2)):held.add_many(self.workspace_id,self.target_id,[ITEM])
        item=held.list_for(self.workspace_id,self.target_id)[0]
        self.assertLess(item["expires_at"],model.later(3))
        self.assertGreater(item["expires_at"],model.later(1))
    def test_cap_and_payload_limit(self):
        original=held.HELD_MAX
        held.HELD_MAX=2
        try:self.assertEqual({"held":2,"dropped":1},held.add_many(self.workspace_id,self.target_id,[ITEM,ITEM,ITEM]))
        finally:held.HELD_MAX=original
        self.assertIsNone(held.clean_item(dict(ITEM,batch={"fields":{"company.business_emails":["x"*70000]}})))
if __name__=="__main__":unittest.main()
