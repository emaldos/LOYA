import os,re,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from Cores.Services import notes_service as ns
from Cores.Bridge import api
SEVEN="a,b,c,d,e,f,g"
def card(tags,command="nmap {IP}",title="Scan",cid=""):
    data={"cmd_note_title":title,"category":"Recon","sub_category":"Nmap","description":"","tags":tags,"command":command}
    if cid:data["cid"]=cid
    return "<p>x</p>"+ns._cmd_card_token_html(data)
class NotesCmdTagsTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.api=api.NotesAPI()
    def tearDown(self):
        for module,name,original in self._stubs:setattr(module,name,original)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def _old_note(self,html=None,name="Old"):
        return ns.save_note(ns._db_path(),None,name,"",html or card(SEVEN),None,"")[0]
    def _tags(self,note_id):return [c["tags"] for c in ns._load_note_commands(ns._db_path(),note_id=note_id)]
    def _edit(self,note_id,change=None):
        data=self.api.edit_content(note_id)
        cards=[dict(c) for c in data["commands"]]
        html=re.sub(r'<div class="cmd-card cmd-card-embed.*?</div>(?=<p|$)',"",data["content_html"],flags=re.S)+"".join(f'<span class="cmd-card-marker" data-cid="{c["cid"]}"></span>' for c in cards)
        for c in cards:
            if change:change(c)
        return self.api.save(note_id,data["note_name"],"",html,cards,"")
    def test_the_limit_is_one_constant_and_the_same_in_javascript(self):
        self.assertEqual(ns.CMD_BLOCK_TAGS_MAX,5)
        with open(os.path.join(ROOT,"UI","js","pages","notes_editor_core.js"),encoding="utf-8") as handle:self.assertIn(f"const CMD_TAGS_MAX={ns.CMD_BLOCK_TAGS_MAX}\n",handle.read())
    def test_five_tags_are_fine(self):
        note_id=self.api.save(None,"N","",card("a,b,c,d,e"),[],"")["id"]
        self.assertEqual(self._tags(note_id),["a,b,c,d,e"])
    def test_repeated_and_empty_tags_do_not_count(self):
        self.api.save(None,"N","",card("a, A ,b,,c;d,e, "),[],"")
    def test_a_new_block_with_six_tags_is_refused_with_a_clear_message(self):
        with self.assertRaises(ValueError) as caught:self.api.save(None,"N","",card("a,b,c,d,e,f"),[],"")
        self.assertEqual(str(caught.exception),'The command block "Scan" has 6 tags. A command block can have at most 5.')
        self.assertIsNone(next((n for n in self.api.list() if n["note_name"]=="N"),None))
    def test_the_editor_cards_are_checked_too(self):
        marker='<p>t</p><span class="cmd-card-marker" data-cid="new-1"></span>'
        block={"cid":"new-1","cmd_note_title":"T","category":"c","sub_category":"s","command":"id","tags":"1;2;3;4;5;6"}
        with self.assertRaises(ValueError):self.api.save(None,"N","",marker,[block],"")
        self.api.save(None,"N","",marker,[dict(block,tags="1;2;3;4;5")],"")
    def test_legacy_text_blocks_are_checked(self):
        with self.assertRaises(ValueError):self.api.save(None,"N","","<p>&lt;C [Category: R, Tags: a;b;c;d;e;f]&gt;id&lt;/C&gt;</p>",[],"")
    def test_tags_given_as_a_list_are_counted(self):
        token=ns._encode_cmd_data({"command":"id","cid":"x","tags":["a","b","c","d","e","f"]})
        with self.assertRaises(ValueError):self.api.save(None,"N","",f'<p>x</p><img src="cmdcard:{token}">',[],"")
    def test_a_second_card_with_a_known_cid_does_not_slip_through(self):
        with self.assertRaises(ValueError):self.api.save(None,"N","",card("a",cid="same")+card(SEVEN,command="id",cid="same"),[],"")
    def test_append_and_the_block_builder(self):
        note_id=self.api.save(None,"N","",card("a"),[],"")["id"]
        with self.assertRaises(ValueError):self.api.append(note_id,card(SEVEN,command="id"))
        self.assertEqual(self._tags(note_id),["a"])
        with self.assertRaises(ValueError):self.api.command_block_html("T","c","s","id",SEVEN)
        self.assertIn("cmdcard:",self.api.command_block_html("T","c","s","id","a,b,c,d,e"))
    def test_an_old_block_keeps_its_tags_when_the_note_is_saved(self):
        note_id=self._old_note()
        self._edit(note_id)
        self.assertEqual(self._tags(note_id),[SEVEN])
        self._edit(note_id,lambda c:c.update(command="nmap -sV {IP}",description="changed"))
        self.assertEqual(self._tags(note_id),[SEVEN])
    def test_an_old_block_may_lose_tags_but_never_gain_one(self):
        note_id=self._old_note()
        with self.assertRaises(ValueError):self._edit(note_id,lambda c:c.update(tags=SEVEN+",h"))
        with self.assertRaises(ValueError):self._edit(note_id,lambda c:c.update(tags="a,b,c,d,e,z"))
        self.assertEqual(self._tags(note_id),[SEVEN])
        self._edit(note_id,lambda c:c.update(tags="a,b,c,d,e,f"))
        self.assertEqual(self._tags(note_id),["a,b,c,d,e,f"])
        with self.assertRaises(ValueError):self._edit(note_id,lambda c:c.update(tags=SEVEN))
    def test_an_old_block_does_not_allow_a_second_one(self):
        note_id=self._old_note()
        with self.assertRaises(ValueError):self.api.append(note_id,card(SEVEN,command="second"))
        self.api.append(note_id,"<p>just text</p>")
        self.assertEqual(self._tags(note_id),[SEVEN])
    def test_two_old_blocks_are_matched_each_to_its_own(self):
        note_id=self._old_note(card("a,b,c,d,e,f",command="one")+card(SEVEN,command="two"))
        self._edit(note_id)
        self.assertEqual(sorted(self._tags(note_id)),["a,b,c,d,e,f",SEVEN])
    def test_a_note_deleted_while_it_was_open_can_still_be_saved(self):
        note_id=self._old_note()
        html=ns.note_by_id(note_id)["content"]
        ns._delete_note(ns._db_path(),"Old")
        self.assertEqual(self.api.save(note_id,"Old","",html,[],"")["action"],"insert")
    def test_import_and_history_restore_do_not_drop_tags(self):
        note_id=self._old_note()
        ns.save_note(ns._db_path(),note_id,"Old","","<p>gone</p>",None,"")
        self.assertEqual(self._tags(note_id),[])
        versions=self.api.versions(note_id)
        self.api.restore_version(note_id,versions[-1]["id"])
        self.assertEqual(self._tags(note_id),[SEVEN])
        porter=next(value for value in vars(ns).values() if isinstance(value,type) and hasattr(value,"apply_plan"))()
        row={"note_name":"Imported","group_name":"","tags":"","content":card(SEVEN),"created_at":"","updated_at":""}
        plan=porter.build_plan([row],[])
        porter.apply_plan(plan,{})
        imported=next((n for n in self.api.list() if n["note_name"]=="Imported"),None)
        self.assertIsNotNone(imported)
        self.assertEqual(self._tags(imported["id"]),[SEVEN])
    def test_editing_a_linked_command_follows_the_same_limit(self):
        note_id=self._old_note(card("a,b"))
        commands=api.CommandsAPI()
        old=next(c for c in commands.list() if c.get("src")=="Commands")
        with self.assertRaises(ValueError) as caught:commands.update_linked(old,dict(old,tags=SEVEN))
        self.assertIn("at most 5",str(caught.exception))
        self.assertEqual(self._tags(note_id),["a,b"])
        self.assertTrue(commands.update_linked(old,dict(old,tags="a,b,c,d,e")))
        self.assertEqual(self._tags(note_id),["a,b,c,d,e"])
if __name__=="__main__":unittest.main()
