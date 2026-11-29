import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import notes_service as ns
from Cores.Bridge import api
NOTE='<h1 style="text-align: center;" data-collapsed="1">Nmap &amp; <b>co</b></h1><p>intro</p><h2>Using</h2><p>set</p><h2>Using</h2><p>go</p>'
class NotesFoldsTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
        self.note_id=self.api.save(None,"Nmap","",NOTE,[],"")["id"]
    def tearDown(self):
        for module,name,original in self._stubs:setattr(module,name,original)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def _rev(self):return self.api.edit_content(self.note_id)["fold_rev"]
    def _stored(self):return ns.note_by_id(self.note_id)
    def test_a_folded_note_opens_and_stays_open(self):
        self.assertTrue(self.api.set_folds(self.note_id,[])["changed"])
        self.assertNotIn("data-collapsed",self.api.get(self.note_id)["content_html"])
        self.assertNotIn("data-collapsed",self.api.edit_content(self.note_id)["content_html"])
        self.assertEqual(self._stored()["content"],NOTE.replace(' data-collapsed="1"',""))
    def test_only_the_named_heading_is_folded(self):
        self.api.set_folds(self.note_id,[[2,"Using",1]],self._rev())
        content=self._stored()["content"]
        self.assertEqual(content.count("data-collapsed"),1)
        self.assertIn('<h2>Using</h2><p>set</p><h2 data-collapsed="1">Using</h2>',content)
    def test_the_label_ignores_markup_entities_and_spaces(self):
        self.assertFalse(self.api.set_folds(self.note_id,[[1,"Nmap&co",0]])["changed"])
        self.assertEqual(self._stored()["content"],NOTE)
    def test_a_fold_is_not_an_edit(self):
        before=self._stored()
        versions=len(self.api.versions(self.note_id))
        self.api.set_folds(self.note_id,[])
        self.assertEqual(self._stored()["updated_at"],before["updated_at"])
        self.assertEqual(len(self.api.versions(self.note_id)),versions)
        self.assertEqual(self.api.save(self.note_id,"Nmap","",self.api.edit_content(self.note_id)["content_html"],[],"")["action"],"unchanged")
    def test_junk_is_ignored_and_text_is_never_changed(self):
        for junk in (None,"x",5,[None],[[1]],[["1","Using",0]],[[2,5,0]],[[True,"Using",False]],{"a":1}):
            self.api.set_folds(self.note_id,junk)
            self.assertEqual(self._stored()["content"],NOTE.replace(' data-collapsed="1"',""))
    def test_odd_markup_is_left_alone(self):
        for text in ("",'<h1 title="a>b">x</h1>',"<h1>open","</h1>","<h1><h2>x</h1>","<hr><p>h1</p>","<h1x>a</h1x>"):
            self.assertEqual(ns.apply_folds(text,[[1,"x",0],[1,'b">x',0]]).replace(' data-collapsed="1"',""),text)
        self.assertEqual(ns.apply_folds('<H1 DATA-COLLAPSED=1 class="k">T</H1><h3 data-collapsed>S</h3>',[]),'<H1 class="k">T</H1><h3>S</h3>')
    def test_an_unknown_note_is_refused(self):
        for value in (None,""):
            with self.assertRaises(ValueError):self.api.set_folds(value,[])
        with self.assertRaises(ValueError):self.api.set_folds(987654,[])
if __name__=="__main__":unittest.main()
