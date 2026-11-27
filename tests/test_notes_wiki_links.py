import os,sys,unittest,zipfile,tempfile,shutil,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores.Services import notes_service as ns
from Cores.Bridge import api
class NotesWikiLinksTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._semantic_svc,"remove_note",api._semantic_svc.remove_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for mod,name,_ in self._stubs:setattr(mod,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
        self.work=tempfile.mkdtemp()
    def tearDown(self):
        shutil.rmtree(self.work,ignore_errors=True)
        for mod,name,fn in self._stubs:setattr(mod,name,fn)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def link_names(self,content):
        return [ns._decode_note_link_data(t)["note_name"] for t in re.findall(r'notelink:([A-Za-z0-9_-]+)',content)]
    def test_markdown_import_reads_wiki_links(self):
        html_out=ns._markdown_to_html("See [[Kerberoasting]] and [[AS-REP roasting|the other one]].")
        self.assertEqual(self.link_names(html_out),["Kerberoasting","AS-REP roasting"])
        self.assertIn(">Kerberoasting</a>",html_out)
        self.assertIn(">the other one</a>",html_out)
    def test_markdown_import_leaves_bash_tests_and_code_alone(self):
        html_out=ns._markdown_to_html("if [[ -f /etc/passwd ]]; then echo\n\n`[[Kerberoasting]]`")
        self.assertNotIn("notelink:",html_out)
        self.assertIn("[[ -f /etc/passwd ]]",html_out)
        self.assertIn("<code>[[Kerberoasting]]</code>",html_out)
    def test_markdown_import_keeps_underscores_in_names(self):
        html_out=ns._markdown_to_html("[[my_note_name]] and _italic_")
        self.assertEqual(self.link_names(html_out),["my_note_name"])
        self.assertIn("<i>italic</i>",html_out)
    def test_imported_link_resolves_on_save_and_render(self):
        target=self.api.save(None,"Kerberoasting","AD","<p>tgs</p>",[],"")
        src=self.api.save(None,"Index","AD",ns._markdown_to_html("go to [[kerberoasting]]"),[],"")
        notes=ns._load_notes(ns._db_path())
        stored=next(n for n in notes if n["id"]==src["id"])["content"]
        data=ns._decode_note_link_data(re.search(r'notelink:([A-Za-z0-9_-]+)',stored).group(1))
        self.assertEqual(data["note_id"],target["id"])
        got=self.api.get(src["id"])
        self.assertIn(f'data-note-id="{target["id"]}"',got["content_html"])
        edges=ns.note_link_graph()["edges"]
        self.assertIn((src["id"],target["id"]),[(e["source"],e["target"]) for e in edges])
    def test_markdown_round_trip_keeps_links(self):
        target=self.api.save(None,"Kerberoasting","AD","<p>tgs</p>",[],"")
        token=self.api.link_token(target["id"],"Kerberoasting")
        self.api.save(None,"Index","AD",f'<p>see <a href="notelink:{token}">Kerberoasting</a> and <a href="notelink:{token}">roast</a></p>',[],"")
        ne=ns.NotesExport()
        out=os.path.join(self.work,"notes.zip")
        ne.export_markdown_zip(out,ne.load())
        with zipfile.ZipFile(out) as zf:
            text=zf.read("Index.md").decode("utf-8")
            zf.extractall(os.path.join(self.work,"md"))
        self.assertIn("[[Kerberoasting]]",text)
        self.assertIn("[[Kerberoasting|roast]]",text)
        rows=ne.parse_markdown_folder(os.path.join(self.work,"md"))
        index=next(r for r in rows if r["note_name"]=="Index.md" or r["note_name"]=="Index")
        self.assertEqual(self.link_names(index["content"]),["Kerberoasting","Kerberoasting"])
        self.assertIn(">roast</a>",index["content"])
    def test_link_token_for_a_name_only(self):
        data=ns._decode_note_link_data(self.api.link_token(None,"New page"))
        self.assertIsNone(data["note_id"])
        self.assertEqual(data["note_name"],"New page")
if __name__=="__main__":unittest.main()
