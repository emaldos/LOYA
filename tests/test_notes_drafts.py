import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import notes_service as ns
from Cores.Bridge import api
FIRST="<h1>A</h1><p>first</p>"
SECOND="<h1>A</h1><p>second, newer</p>"
class NotesDraftsTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
        self.note_id=self.api.save(None,"N","G",FIRST,[],"t")["id"]
        self.base={"rev":self.api.edit_content(self.note_id).get("text_rev"),"saved_at":""}
    def tearDown(self):
        for module,name,original in self._stubs:setattr(module,name,original)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def _content(self):return ns.note_by_id(self.note_id)["content"]
    def _draft_save(self,base):return self.api.save(self.note_id,"N","G","<h1>A</h1><p>draft text</p>",[],"t","",base)
    def test_a_draft_of_the_stored_text_is_saved_without_a_question(self):
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"same")
        self.assertEqual(self._draft_save(self.base)["action"],"update")
        self.assertIn("draft text",self._content())
    def test_a_draft_that_is_older_than_the_note_is_never_written_silently(self):
        self.api.save(self.note_id,"N","G",SECOND,[],"t")
        state=self.api.draft_state(self.note_id,self.base)
        self.assertEqual(state["state"],"newer")
        self.assertTrue(state["updated_label"])
        answer=self._draft_save(self.base)
        self.assertEqual((answer["action"],answer["id"],answer["rev"]),("newer",self.note_id,state["rev"]))
        self.assertIn("second, newer",self._content())
        self.assertEqual(self._draft_save({"rev":answer["rev"]})["action"],"update")
        self.assertIn("draft text",self._content())
    def test_the_check_is_part_of_the_write(self):
        original=ns.draft_state
        def newer_after_the_check(*args):
            found=original(*args)
            ns.save_note(ns._db_path(),self.note_id,"N","G",SECOND,None,"t")
            return found
        ns.draft_state=newer_after_the_check
        try:
            with self.assertRaises(ns.NoteNewer):self._draft_save(self.base)
        finally:ns.draft_state=original
        self.assertIn("second, newer",self._content())
    def test_a_new_name_group_or_tag_counts_as_a_change_but_a_fold_does_not(self):
        head=ns._fold_headings(self._content())[0]
        folded=ns.apply_folds(self._content(),[[*head["key"],head["nth"]]])
        self.assertNotEqual(folded,self._content())
        ns.save_note(ns._db_path(),self.note_id,"N","G",folded,None,"t",ns.note_fold_rev(self._content()))
        self.assertEqual(self._content(),folded)
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"same")
        for name,group,tags in (("N2","G","t"),("N","G2","t"),("N","G","t,u")):
            ns.save_note(ns._db_path(),self.note_id,name,group,FIRST,None,tags)
            self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"newer",(name,group,tags))
    def test_a_2_0_0_draft_is_compared_by_its_time(self):
        updated=ns.note_by_id(self.note_id)["updated_at"]
        later=str(int(updated[:4])+1)+updated[4:]
        earlier=str(int(updated[:4])-1)+updated[4:]
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":"","saved_at":later})["state"],"same")
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":"","saved_at":earlier})["state"],"newer")
        for base in (None,{},{"rev":5,"saved_at":7},{"saved_at":"junk"},"x"):
            self.assertEqual(self.api.draft_state(self.note_id,base)["state"],"newer",base)
        self.assertEqual(self._draft_save({"saved_at":earlier})["action"],"newer")
        self.assertEqual(self._draft_save({"saved_at":later})["action"],"update")
    def test_a_deleted_note_is_named_missing(self):
        self.api.delete(self.note_id)
        self.assertEqual(self.api.draft_state(self.note_id,self.base)["state"],"missing")
    def test_a_save_answers_with_the_text_it_stored(self):
        answer=self._draft_save(None)
        self.assertEqual(answer["text_rev"],self.api.edit_content(self.note_id)["text_rev"])
        self.assertEqual(self.api.draft_state(self.note_id,{"rev":answer["text_rev"]})["state"],"same")
    def test_a_2_0_0_file_opens_and_a_2_0_1_file_keeps_its_current_draft_there(self):
        ns.save_draft({"note_id":self.note_id,"orig_name":"N","name":"N","group":"G","tags":"","html":"<p>old</p>","cmd_cards":[]})
        self.assertEqual(self.api.draft_get()["html"],"<p>old</p>")
        ns.save_draft({"note_id":None,"name":"B","html":"<p>b</p>","cmd_cards":[],"run":"x:1","seq":4,"base_rev":"r","kept":[{"note_id":7,"name":"A","html":"<p>a</p>"}]})
        raw=ns._read_json(ns._draft_recovery_path())
        shown=raw if isinstance(raw,dict) and (ns._norm(raw.get("name","")) or ns._norm(raw.get("html","")) or raw.get("cmd_cards")) else None
        self.assertEqual((shown["name"],shown["html"]),("B","<p>b</p>"))
    def test_a_draft_that_was_not_written_is_an_error(self):
        original=ns._write_json
        ns._write_json=lambda *a,**k:False
        try:
            with self.assertRaises(ValueError):self.api.draft_save({"name":"x","html":"y"})
        finally:ns._write_json=original
        self.assertTrue(self.api.draft_save({"name":"x","html":"y"}))
        self.assertTrue(self.api.draft_clear())
        self.assertIsNone(self.api.draft_get())
if __name__=="__main__":unittest.main()
