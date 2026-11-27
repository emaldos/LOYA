import os,sys,unittest,re,zipfile,tempfile,shutil
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import target_profiles
from Cores.Services import notes_service as ns
from Cores.Services import targets_service as ts
from Cores.Services import report_service as rs
from Cores.Bridge import api
class NotesIndexTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._semantic_svc,"remove_note",api._semantic_svc.remove_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for mod,name,_ in self._stubs:setattr(mod,name,lambda *a,**k:0)
        self.notes=api.NotesAPI()
        self.work=tempfile.mkdtemp()
    def tearDown(self):
        shutil.rmtree(self.work,ignore_errors=True)
        for mod,name,fn in self._stubs:setattr(mod,name,fn)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def note(self,name,group="",tags=""):
        return self.notes.save(None,name,group,f"<p>{name} body</p>",[],tags)["id"]
    def listed(self,html_text):
        block=re.search(r'<div class="note-index".*?</div>',html_text,re.S)
        self.assertIsNotNone(block,html_text)
        return re.findall(r'<li><a [^>]*>(.*?)</a></li>',block.group(0))
    def stored(self,nid):
        return next(n for n in ns._load_notes(ns._db_path()) if n["id"]==nid)["content"]
    def test_group_index_lists_the_group_and_updates_when_a_note_is_added(self):
        self.note("Kerberoasting","AD");self.note("ASREP","AD");self.note("Sub","AD/Child");self.note("Web","Web")
        created=self.notes.create_index("group","AD")
        self.assertEqual("Index: AD",created["note_name"])
        got=self.notes.get(created["id"])
        self.assertEqual(["ASREP","Kerberoasting","Sub"],self.listed(got["content_html"]))
        self.assertIn('data-note-id="',got["content_html"])
        self.note("DCSync","AD")
        self.assertEqual(["ASREP","DCSync","Kerberoasting","Sub"],self.listed(self.notes.get(created["id"])["content_html"]))
    def test_tag_index(self):
        self.note("One","",tags="web, linux");self.note("Two","",tags="Web");self.note("Three","",tags="ad")
        created=self.notes.create_index("tag","web")
        self.assertEqual("Index: #web",created["note_name"])
        self.assertEqual(["One","Two"],self.listed(self.notes.get(created["id"])["content_html"]))
    def test_target_index(self):
        store=ts.Store();store.upsert_target(None,"web01","not_used",{})
        tid=ts.Store().targets[0]["id"]
        first=self.note("One");self.note("Two");third=self.note("Three")
        self.notes.set_targets(first,[tid]);self.notes.set_targets(third,[tid])
        created=self.notes.create_index("target","web01")
        got=self.notes.get(created["id"])["content_html"]
        self.assertEqual(["One","Three"],self.listed(got))
        self.assertIn("Notes tied to web01",got)
        self.assertIn(f'data-rule="target:{target_profiles.DEFAULT_PROFILE_ID}/{tid}"',self.stored(created["id"]))
    def test_hand_picked_index_keeps_the_order_and_drops_deleted_notes(self):
        a=self.note("Alpha");b=self.note("Bravo");c=self.note("Charlie")
        created=self.notes.create_index("notes",[c,a,b])
        self.assertEqual(["Charlie","Alpha","Bravo"],self.listed(self.notes.get(created["id"])["content_html"]))
        self.assertTrue(self.notes.delete(a))
        self.assertEqual(["Charlie","Bravo"],self.listed(self.notes.get(created["id"])["content_html"]))
    def test_block_survives_save_and_the_sanitiser(self):
        self.note("Kerberoasting","AD")
        block=self.notes.index_block("group","AD")
        self.assertEqual("group:AD",block["rule"])
        self.assertIn('contenteditable="false"',block["html"])
        saved=self.notes.save(None,"My index","",'<p>Intro</p>'+block["html"]+'<p>outro</p><script>x()</script>',[],"")
        content=self.stored(saved["id"])
        self.assertIn('<div class="note-index" data-rule="group:AD"><p class="note-index-title">Notes in the group AD</p>',content)
        self.assertNotIn("contenteditable",content)
        self.assertNotIn("<script",content)
        self.assertIn("<p>outro</p>",content)
        edit=self.notes.edit_content(saved["id"])["content_html"]
        self.assertIn('contenteditable="false"',edit)
        self.assertEqual(["Kerberoasting"],self.listed(edit))
        resaved=self.notes.save(saved["id"],"My index","",edit,[],"")
        self.assertEqual("unchanged",resaved["action"])
    def test_hand_edits_inside_the_block_are_replaced_by_the_rule(self):
        self.note("Kerberoasting","AD")
        saved=self.notes.save(None,"My index","",'<div class="note-index" data-rule="group:AD"><ul class="note-index-list"><li>typed by hand</li></ul></div>',[],"")
        self.assertNotIn("typed by hand",self.stored(saved["id"]))
        self.assertEqual(["Kerberoasting"],self.listed(self.stored(saved["id"])))
    def test_index_does_not_list_itself(self):
        self.note("Kerberoasting","AD")
        created=self.notes.create_index("group","AD")
        self.assertEqual(["Kerberoasting"],self.listed(self.notes.get(created["id"])["content_html"]))
        self.assertEqual(["Kerberoasting"],self.listed(self.notes.edit_content(created["id"])["content_html"]))
    def test_bad_rules(self):
        with self.assertRaises(ValueError):self.notes.index_block("tag","")
        with self.assertRaises(ValueError):self.notes.index_block("target","nope")
        with self.assertRaises(ValueError):self.notes.index_block("notes",[])
        with self.assertRaises(ValueError):self.notes.index_block("color","red")
        self.assertIsNone(ns.parse_index_rule("javascript:alert(1)"))
        self.assertIn("Index rule not understood",ns.render_index_blocks('<div class="note-index" data-rule="bogus"></div>',[]))
    def test_graph_has_edges_from_the_index(self):
        a=self.note("Kerberoasting","AD")
        created=self.notes.create_index("group","AD")
        graph=ns.note_link_graph()
        self.assertTrue(next(n for n in graph["nodes"] if n["id"]==created["id"])["index"])
        self.assertIn({"source":created["id"],"target":a,"index":True},graph["edges"])
        b=self.note("Later","AD")
        self.assertIn((created["id"],b),[(e["source"],e["target"]) for e in ns.note_link_graph()["edges"]])
    def test_exports_render_the_list_as_plain_links(self):
        self.note("Kerberoasting","AD")
        created=self.notes.create_index("group","AD")
        self.note("Later","AD")
        ne=ns.NotesExport()
        out=os.path.join(self.work,"notes.zip")
        ne.export_markdown_zip(out,ne.load())
        with zipfile.ZipFile(out) as zf:text=zf.read("Index_ AD.md").decode("utf-8")
        self.assertIn("[[Kerberoasting]]",text)
        self.assertIn("[[Later]]",text)
        report=rs.load_notes_for_report([created["id"]])[0]["content"]
        self.assertEqual(["Kerberoasting","Later"],self.listed(report))
        self.assertIn('href="notelink:',report)
if __name__=="__main__":unittest.main()
