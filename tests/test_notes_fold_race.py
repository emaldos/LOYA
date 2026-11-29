import os,sys,threading,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver
from Cores.Services import notes_service as ns
from Cores.Bridge import api
BASE="<h1>A</h1><p>old</p><h1>B</h1><p>b</p>"
NEWER="<h1>A</h1><p>NEW TEXT</p><h1>B</h1><p>b</p>"
TWINS="<h2>Using</h2><p>first</p><h2>Using</h2><p>second</p>"
class NotesFoldRaceTest(unittest.TestCase):
    encrypted=False
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.patches=[]
        if self.encrypted:
            self.patches.append(mock.patch.object(common_db,"encryption_configured",return_value=True))
            for patch in self.patches:patch.start()
            common_db.set_session_key(crypto_store.DataKey(os.urandom(32)))
        self.dbp=ns._db_path()
        self.api=api.NotesAPI()
        self.note_id=ns.save_note(self.dbp,None,"N","G",BASE,None,"")[0]
        if self.encrypted:self.assertEqual(db_driver.file_kind(self.dbp),"encrypted")
    def tearDown(self):
        for patch in self.patches:patch.stop()
        common_db.set_session_key(None)
        for module,name,original in self._stubs:setattr(module,name,original)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def _content(self,note_id=None):return ns.note_by_id(note_id or self.note_id)["content"]
    def _rev(self):return ns.note_fold_rev(self._content())
    def _free(self):
        con=common_db.connect(self.dbp,timeout=0)
        try:
            con.execute("BEGIN IMMEDIATE");con.rollback()
            return True
        except db_driver.OperationalError:return False
        finally:con.close()
    def _between_read_and_write(self,write):
        state={"armed":True,"ran":False}
        original=ns._FOLD_HEADING_RX
        class Scanner:
            def finditer(_self,text):
                if state["armed"]:
                    state["armed"]=False
                    if self._free():
                        write()
                        state["ran"]=True
                return original.finditer(text)
        def run(work):
            with mock.patch.object(ns,"_FOLD_HEADING_RX",Scanner()):result=work()
            if not state["ran"]:write()
            return result
        return run
    def test_a_save_between_the_read_and_the_write_of_a_fold_is_kept(self):
        run=self._between_read_and_write(lambda:ns.save_note(self.dbp,self.note_id,"N","G",NEWER,None,""))
        run(lambda:ns.set_note_folds(self.dbp,self.note_id,[[1,"B",0]]))
        self.assertIn("NEW TEXT",self._content())
        self.assertIn('<h1 data-collapsed="1">B</h1>',self._content())
    def test_a_fold_between_the_read_and_the_write_of_a_save_is_kept(self):
        ns.set_note_folds(self.dbp,self.note_id,[[1,"A",0]])
        run=self._between_read_and_write(lambda:ns.set_note_folds(self.dbp,self.note_id,[[1,"A",0],[1,"B",0]]))
        run(lambda:ns.save_note(self.dbp,self.note_id,"N","G",NEWER,None,""))
        self.assertEqual(self._content(),NEWER.replace("<h1>",'<h1 data-collapsed="1">'))
    def test_edited_equal_headings_go_by_position_only_while_the_order_is_the_same(self):
        ns.save_note(self.dbp,self.note_id,"N","G",TWINS,None,"")
        ns.set_note_folds(self.dbp,self.note_id,[[2,"Using",0]],self._rev())
        ns.save_note(self.dbp,self.note_id,"N","G","<h2>Using</h2><p>first edited</p><h2>Using</h2><p>second edited</p>",None,"")
        self.assertEqual(self._content(),'<h2 data-collapsed="1">Using</h2><p>first edited</p><h2>Using</h2><p>second edited</p>')
        ns.save_note(self.dbp,self.note_id,"N","G","<h2>Using</h2><p>x</p><h1>Between</h1><p>m</p><h2>Using</h2><p>y</p>",None,"")
        self.assertNotIn("data-collapsed",self._content())
    def test_an_append_between_the_read_and_the_write_of_a_fold_is_kept(self):
        run=self._between_read_and_write(lambda:self.api.append(self.note_id,"<p>appended</p>"))
        run(lambda:self.api.set_folds(self.note_id,[[1,"B",0]]))
        self.assertIn("appended",self._content())
        self.assertIn('<h1 data-collapsed="1">B</h1>',self._content())
    def test_threads_released_together_lose_nothing(self):
        for number in range(12):
            barrier=threading.Barrier(2)
            errors=[]
            def guarded(work):
                try:
                    barrier.wait()
                    work()
                except Exception as error:errors.append(error)
            text=f"<h1>A</h1><p>save {number}</p><h1>B</h1><p>b</p>"
            wanted=[[1,"B",0]] if number%2 else []
            threads=[threading.Thread(target=guarded,args=(work,)) for work in (lambda:ns.save_note(self.dbp,self.note_id,"N","G",text,None,""),lambda:ns.set_note_folds(self.dbp,self.note_id,wanted))]
            for thread in threads:thread.start()
            for thread in threads:thread.join()
            self.assertEqual(errors,[])
            self.assertIn(f"save {number}<",self._content())
            self.assertEqual("data-collapsed" in self._content(),bool(wanted))
    def test_a_save_taken_before_a_fold_does_not_undo_it(self):
        html=self.api.edit_content(self.note_id)["content_html"].replace("old","edited")
        self.api.set_folds(self.note_id,[[1,"B",0]])
        self.assertEqual(self.api.save(self.note_id,"N","G",html,[],"")["action"],"update")
        self.assertEqual(self._content(),'<h1>A</h1><p>edited</p><h1 data-collapsed="1">B</h1><p>b</p>')
    def test_a_save_taken_before_a_section_was_opened_does_not_fold_it_again(self):
        self.api.set_folds(self.note_id,[[1,"A",0]])
        stale=self.api.edit_content(self.note_id)
        self.api.set_folds(self.note_id,[])
        self.api.save(self.note_id,"N","G",stale["content_html"].replace("old","edited"),[],"",stale["fold_rev"])
        self.assertEqual(self._content(),BASE.replace("old","edited"))
    def test_the_fold_is_not_misplaced_when_the_save_adds_a_heading(self):
        html=self._content()
        ns.set_note_folds(self.dbp,self.note_id,[[1,"B",0]])
        ns.save_note(self.dbp,self.note_id,"N","G","<h1>New</h1><p>n</p>"+html,None,"")
        self.assertEqual(self._content(),'<h1>New</h1><p>n</p><h1>A</h1><p>old</p><h1 data-collapsed="1">B</h1><p>b</p>')
    def test_equal_headings_keep_their_own_fold_when_they_change_places(self):
        ns.save_note(self.dbp,self.note_id,"N","G",TWINS,None,"")
        ns.set_note_folds(self.dbp,self.note_id,[[2,"Using",0]],self._rev())
        ns.save_note(self.dbp,self.note_id,"N","G","<h2>Using</h2><p>second</p><h2>Using</h2><p>first</p>",None,"")
        self.assertEqual(self._content(),'<h2>Using</h2><p>second</p><h2 data-collapsed="1">Using</h2><p>first</p>')
    def test_a_new_equal_heading_does_not_take_over_a_fold(self):
        ns.save_note(self.dbp,self.note_id,"N","G",TWINS,None,"")
        ns.set_note_folds(self.dbp,self.note_id,[[2,"Using",0]],self._rev())
        ns.save_note(self.dbp,self.note_id,"N","G","<h2>Using</h2><p>brand new</p>"+TWINS,None,"")
        self.assertEqual(self._content(),'<h2>Using</h2><p>brand new</p><h2 data-collapsed="1">Using</h2><p>first</p><h2>Using</h2><p>second</p>')
    def test_the_editor_that_knows_the_stored_folds_decides(self):
        rev=self._rev()
        self.api.save(self.note_id,"N","G",BASE.replace("<h1>A",'<h1 data-collapsed="1">A'),[],"",rev)
        self.assertIn('<h1 data-collapsed="1">A</h1>',self._content())
        self.api.save(self.note_id,"N","G",BASE,[],"",self._rev())
        self.assertNotIn("data-collapsed",self._content())
    def test_a_fold_never_makes_a_later_save_fail(self):
        stale=self.api.edit_content(self.note_id)
        for wanted in ([[1,"A",0]],[],[[1,"B",0]]):self.api.set_folds(self.note_id,wanted)
        saved=self.api.save(self.note_id,"N","G",stale["content_html"],[],"",stale["fold_rev"])
        self.assertEqual(saved["action"],"unchanged")
        self.assertEqual(saved["fold_rev"],self._rev())
        self.assertEqual(self.api.save(self.note_id,"N","G",NEWER,[],"",stale["fold_rev"])["action"],"update")
    def test_the_revision_a_save_returns_is_of_what_it_stored(self):
        saved=self.api.save(self.note_id,"N","G",NEWER,[],"")
        self.assertEqual(saved["fold_rev"],self._rev())
        self.assertEqual(self.api.save(None,"New","G","<h1>x</h1><p>y</p>",[],"")["fold_rev"],ns.note_fold_rev("<h1>x</h1><p>y</p>"))
    def test_only_what_still_matches_is_applied_and_the_result_says_so(self):
        ns.save_note(self.dbp,self.note_id,"N","G",TWINS+BASE,None,"")
        rev=self._rev();outline=[[2,"Using"],[2,"Using"],[1,"A"],[1,"B"]]
        ns.save_note(self.dbp,self.note_id,"N","G","<h2>Using</h2><p>zero</p>"+TWINS+BASE.replace("<h1>B","<h1>Renamed"),None,"")
        result=self.api.set_folds(self.note_id,[[2,"Using",0],[1,"A",0],[1,"B",0]],rev,outline)
        self.assertEqual((result["changed"],result["exact"],result["same"]),(True,False,False))
        self.assertEqual(result["skipped"],4)
        self.assertEqual(self._content().count("data-collapsed"),1)
        self.assertIn('<h1 data-collapsed="1">A</h1>',self._content())
        self.assertEqual(result["rev"],self._rev())
    def test_headings_the_client_never_saw_keep_their_state(self):
        rev=self._rev()
        ns.save_note(self.dbp,self.note_id,"N","G",BASE+'<h1 data-collapsed="1">C</h1><p>c</p>',None,"")
        self.assertEqual(self.api.set_folds(self.note_id,[[1,"A",0]],rev,[[1,"A"],[1,"B"]])["skipped"],0)
        self.assertEqual(self._content(),'<h1 data-collapsed="1">A</h1><p>old</p><h1>B</h1><p>b</p><h1 data-collapsed="1">C</h1><p>c</p>')
    def test_equal_headings_are_placed_exactly_only_on_the_same_text(self):
        ns.save_note(self.dbp,self.note_id,"N","G",TWINS,None,"")
        rev=self._rev();outline=[[2,"Using"],[2,"Using"]]
        self.assertEqual(self.api.set_folds(self.note_id,[[2,"Using",1]],rev,outline,False)["skipped"],2)
        self.assertNotIn("data-collapsed",self._content())
        self.assertTrue(self.api.set_folds(self.note_id,[[2,"Using",1]],rev,outline)["exact"])
        self.assertIn('second',self._content().split("data-collapsed")[1])
        self.assertEqual(self.api.set_folds(self.note_id,[],rev,outline)["skipped"],0)
        self.assertNotIn("data-collapsed",self._content())
    def test_restoring_a_version_keeps_the_folds_of_now(self):
        ns.save_note(self.dbp,self.note_id,"N","G",NEWER,None,"")
        self.api.set_folds(self.note_id,[[1,"B",0]])
        oldest=self.api.versions(self.note_id)[-1]["id"]
        self.api.restore_version(self.note_id,oldest)
        self.assertEqual(self._content(),BASE.replace("<h1>B",'<h1 data-collapsed="1">B'))
    def test_restoring_a_version_does_not_bring_back_an_old_name(self):
        ns.save_note(self.dbp,self.note_id,"N","G",NEWER,None,"")
        oldest=self.api.versions(self.note_id)[-1]["id"]
        original=ns.prepare_note_html;state={"armed":True}
        def prepare(*args,**named):
            if state["armed"]:
                state["armed"]=False
                ns.save_note(self.dbp,self.note_id,"Renamed","H",NEWER,None,"t")
            return original(*args,**named)
        with mock.patch.object(ns,"prepare_note_html",prepare):self.api.restore_version(self.note_id,oldest)
        note=ns.note_by_id(self.note_id)
        self.assertEqual((note["note_name"],note["group_name"],note["tags"],note["content"]),("Renamed","H","t",BASE))
    def _append_with(self,write):
        original=ns.prepare_note_html;state={"armed":True}
        def prepare(*args,**named):
            if state["armed"]:
                state["armed"]=False
                write()
            return original(*args,**named)
        with mock.patch.object(ns,"prepare_note_html",prepare):self.api.append(self.note_id,"<p>appended</p>")
    def test_an_append_never_overwrites_a_save(self):
        self._append_with(lambda:ns.save_note(self.dbp,self.note_id,"Renamed","G",NEWER,None,""))
        self.assertEqual(self._content(),NEWER+"<p>appended</p>")
        self.assertEqual(ns.note_by_id(self.note_id)["note_name"],"Renamed")
        self.assertEqual(self._content().count("appended"),1)
    def test_an_append_never_undoes_a_fold(self):
        self._append_with(lambda:ns.set_note_folds(self.dbp,self.note_id,[[1,"B",0]]))
        self.assertEqual(self._content(),BASE.replace("<h1>B",'<h1 data-collapsed="1">B')+"<p>appended</p>")
    def test_an_append_to_a_note_that_is_gone_is_refused(self):
        with self.assertRaises(ValueError):self._append_with(lambda:ns._delete_note(self.dbp,"N"))
        self.assertEqual(self.api.list(),[])
    def test_a_note_that_never_stops_changing_ends_in_an_error_not_in_a_loop(self):
        original=ns.prepare_note_html;count=[0]
        def prepare(*args,**named):
            count[0]+=1
            ns.save_note(self.dbp,self.note_id,"N","G",BASE+f"<p>{count[0]}</p>",None,"")
            return original(*args,**named)
        with mock.patch.object(ns,"prepare_note_html",prepare),mock.patch.object(ns,"_retry_pause",lambda attempt:None):
            with self.assertRaises(ns.NoteChanged):self.api.append(self.note_id,"<p>appended</p>")
        self.assertEqual(count[0],ns._NOTE_RETRIES)
        self.assertNotIn("appended",self._content())
    def test_moving_the_files_of_a_new_note_keeps_what_was_added_meanwhile(self):
        attachment="abcdef0123456789"
        pending=os.path.join(ns._attachments_pending_dir(),attachment+".png")
        with open(pending,"wb") as handle:handle.write(b"x")
        html=f'<p>pic</p><figure class="note-embed" data-attachment-id="{attachment}"><img src="{ns._file_url(pending)}"></figure>'
        original=ns.replace_saved_content
        def replace(dbp,note_id,*rest):
            self.api.append(note_id,"<p>added meanwhile</p>")
            return original(dbp,note_id,*rest)
        with mock.patch.object(ns,"replace_saved_content",replace):note_id=self.api.save(None,"Pic","",html,[],"")["id"]
        self.assertIn("added meanwhile",self._content(note_id))
        self.assertNotIn("_pending",self._content(note_id))
        self.assertIn(ns._file_url(os.path.join(ns._attachments_note_dir(note_id),attachment+".png")),self._content(note_id))
    def test_a_save_is_one_transaction_from_the_note_to_its_commands(self):
        token=ns._cmd_card_token_html({"cmd_note_title":"T","category":"c","sub_category":"s","command":"id","tags":""})
        original=ns._sync_commands;seen=[]
        original_schema=ns._ensure_cmd_schema
        def schema(con):
            held=not self._free()
            original_schema(con)
            if held:seen.append(self._free())
        def sync(*args):
            with mock.patch.object(ns,"_ensure_cmd_schema",schema):
                seen.append(self._free())
                return original(*args)
        with mock.patch.object(ns,"_sync_commands",sync):ns.save_note(self.dbp,self.note_id,"N","G",NEWER+token,None,"")
        self.assertEqual(set(seen),{False})
        self.assertEqual(len(ns._load_note_commands(self.dbp,note_id=self.note_id)),1)
    def test_parallel_appends_all_arrive(self):
        barrier=threading.Barrier(12);errors=[]
        def append(number):
            barrier.wait()
            try:self.api.append(self.note_id,f"<p>append {number} end</p>")
            except Exception as error:errors.append(str(error))
        threads=[threading.Thread(target=append,args=(number,)) for number in range(12)]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        self.assertEqual(errors,[])
        self.assertEqual([number for number in range(12) if f"append {number} end" not in self._content()],[])
    def test_an_append_waits_out_a_long_row_of_other_saves(self):
        original=ns.prepare_note_html;count=[0];pauses=[]
        def prepare(*args,**named):
            if count[0]<40:
                count[0]+=1
                ns.save_note(self.dbp,self.note_id,"N","G",BASE+f"<p>{count[0]}</p>",None,"")
            return original(*args,**named)
        with mock.patch.object(ns,"prepare_note_html",prepare),mock.patch.object(ns.time,"sleep",pauses.append):self.api.append(self.note_id,"<p>appended</p>")
        self.assertEqual(self._content(),BASE+"<p>40</p><p>appended</p>")
        self.assertEqual(len(pauses),40)
        self.assertTrue(all(0<pause<=0.06 for pause in pauses),pauses)
    def test_an_append_on_a_locked_app_says_locked(self):
        common_db.set_locked(True)
        try:
            with self.assertRaises(Exception) as caught:self.api.append(self.note_id,"<p>x</p>")
        finally:common_db.set_locked(False)
        self.assertIn("locked",str(caught.exception).lower())
        self.assertNotIn("not found",str(caught.exception).lower())
    def test_a_draft_that_was_kept_behind_another_one_is_never_lost(self):
        kept={"note_id":7,"name":"A","html":"<p>a</p>","cmd_cards":[]}
        ns.save_draft({"note_id":None,"name":"B","html":"<p>b</p>","cmd_cards":[],"kept":[kept]})
        self.assertEqual(ns.load_draft()["kept"],[kept])
        ns.save_draft({"note_id":None,"name":"","html":"","cmd_cards":[],"kept":[kept,kept]})
        found=ns.load_draft()
        self.assertEqual((found["name"],found["note_id"],found["kept"]),("A",7,[kept]))
        for junk in ("x",5,{},["x"]):
            ns.save_draft({"name":"","html":"","kept":junk})
            self.assertIsNone(ns.load_draft())
    def test_two_preferences_written_together_are_both_kept(self):
        barrier=threading.Barrier(2)
        def write(key):
            barrier.wait()
            ns.set_editor_pref(key,True)
        threads=[threading.Thread(target=write,args=(key,)) for key in ("editor_toolbar_more","editor_outline")]
        for thread in threads:thread.start()
        for thread in threads:thread.join()
        ns._SETTINGS_CACHE=None
        prefs=ns.editor_prefs()
        self.assertIs(prefs["editor_toolbar_more"],True);self.assertIs(prefs["editor_outline"],True)
@unittest.skipUnless(db_driver.has_sqlcipher(),"needs sqlcipher3")
class NotesFoldRaceEncryptedTest(NotesFoldRaceTest):
    encrypted=True
if __name__=="__main__":unittest.main()
