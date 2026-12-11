import unittest
from _osint_fixture import OsintCase
from Cores.Services.osint import links,model
A="rec:employees:r_aaaaaaaaaaaa"
B="rec:domains:r_bbbbbbbbbbbb"
C="rec:hosts:r_cccccccccccc"
class LinkTests(OsintCase):
    def test_add_upserts_and_lists(self):
        first=links.add(self.workspace_id,self.target_id,A,B,"owns_domain","low","first note")
        self.assertEqual(("stored","low","first note"),(first["origin"],first["confidence"],first["note"]))
        again=links.add(self.workspace_id,self.target_id,A,B,"owns_domain","high")
        self.assertEqual((first["id"],"high","first note"),(again["id"],again["confidence"],again["note"]))
        self.assertEqual(1,len(links.list_for(self.workspace_id,self.target_id)))
    def test_symmetric_links_are_stored_once(self):
        one=links.add(self.workspace_id,self.target_id,B,A,"related_to")
        two=links.add(self.workspace_id,self.target_id,A,B,"related_to")
        self.assertEqual(one["id"],two["id"])
        self.assertEqual((B,A),(one["from"],one["to"]))
    def test_validation(self):
        for args in ((A,A,"related_to"),(A,"bad ref","related_to"),(A,B,"likes")):
            with self.assertRaises(ValueError):links.add(self.workspace_id,self.target_id,*args)
        with self.assertRaises(ValueError):links.add(self.workspace_id,self.target_id,A,B,"related_to","certain")
    def test_remove_replace_prune_and_scope(self):
        first=links.add(self.workspace_id,self.target_id,A,B,"owns_domain")
        links.add(self.workspace_id,self.target_id,C,B,"resolves_to")
        links.add(self.workspace_id,"other_target",A,B,"owns_domain")
        with model.connection() as con:
            self.assertEqual(1,links.replace_ref(self.workspace_id,self.target_id,C,A,con))
            self.assertEqual(2,links.prune(self.workspace_id,self.target_id,{A},con))
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
        self.assertFalse(links.remove(self.workspace_id,self.target_id,first["id"]))
        self.assertEqual(1,len(links.list_for(self.workspace_id,"other_target")))
    def test_replace_drops_self_links(self):
        links.add(self.workspace_id,self.target_id,A,C,"same_as")
        with model.connection() as con:links.replace_ref(self.workspace_id,self.target_id,C,A,con)
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
    def test_cap(self):
        original=links.LINKS_MAX
        links.LINKS_MAX=1
        try:
            links.add(self.workspace_id,self.target_id,A,B,"owns_domain")
            with self.assertRaises(ValueError):links.add(self.workspace_id,self.target_id,A,C,"owns_domain")
        finally:links.LINKS_MAX=original
if __name__=="__main__":unittest.main()
