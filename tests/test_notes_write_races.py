import os,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,crypto_store,db_driver
from Cores.Services import commands_service,notes_service as ns,settings_service,targets_service
OLD={"cmd_note_title":"Scan","category":"c","sub_category":"s","description":"d","tags":"web","command":"nmap {ip}"}
NEW=dict(OLD,command="nmap -A {ip}")
def card(item):return '<img src="cmdcard:'+commands_service._encode_cmd_data(item)+'">'
BASE="<h1>A</h1><p>old {ip}</p>"+card(OLD)
NEWER="<h1>A</h1><p>NEW TEXT {ip}</p>"+card(OLD)
class NotesWriteRaceTest(unittest.TestCase):
    encrypted=False
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.patches=[mock.patch.object(ns,"_abs",lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p)))]
        if self.encrypted:
            self.patches.append(mock.patch.object(common_db,"encryption_configured",return_value=True))
            common_db.set_session_key(crypto_store.DataKey(os.urandom(32)))
        for patch in self.patches:patch.start()
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.path=common_db.db_path()
        self.note=ns.save_note(self.path,None,"N","G",BASE,None,"")[0]
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            if not con.execute("SELECT 1 FROM Commands WHERE command=?",(OLD["command"],)).fetchone():con.execute("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command) VALUES(?,?,?,?,?,?,?,?)",(self.note,"N",*OLD.values()))
        if self.encrypted:self.assertEqual(db_driver.file_kind(self.path),"encrypted")
    def tearDown(self):
        for patch in self.patches:patch.stop()
        common_db.set_session_key(None)
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def only_notes(self):
        with common_db.connection() as con:
            for table in ("Commands","CommandsNotes"):con.execute("DELETE FROM "+table)
    def content(self):return ns.note_by_id(self.note)["content"]
    def free(self):
        con=common_db.connect(self.path,timeout=0)
        try:
            con.execute("BEGIN IMMEDIATE");con.rollback()
            return True
        except db_driver.OperationalError:return False
        finally:con.close()
    def between(self,owner,name,work,other):
        state={"armed":True,"ran":False,"seen":False};original=getattr(owner,name)
        def step(*arguments,**keywords):
            if state["armed"]:
                state["armed"]=False;state["seen"]=True
                if self.free():
                    other();state["ran"]=True
            return original(*arguments,**keywords)
        with mock.patch.object(owner,name,step):result=work()
        self.assertTrue(state["seen"],"the step between the read and the write was not reached")
        if not state["ran"]:other()
        return result
    def save(self):ns.save_note(self.path,self.note,"N","G",NEWER,None,"")
    def fold(self):ns.set_note_folds(self.path,self.note,[[1,"A",0]])
    def test_renaming_a_tag_keeps_a_save(self):
        self.only_notes()
        tags=settings_service.TagManager()
        self.between(settings_service.TagManager,"_update_note_html",lambda:tags.update_tags("rename",["web"],"http",include_linked=True),self.save)
        self.assertIn("NEW TEXT",self.content())
    def test_merging_tags_keeps_a_fold(self):
        self.only_notes()
        tags=settings_service.TagManager()
        self.between(settings_service.TagManager,"_update_note_html",lambda:tags.update_tags("merge",["web"],"http",include_linked=True),self.fold)
        self.assertIn('data-collapsed="1"',self.content())
        self.assertNotIn(card(OLD),self.content())
    def test_renaming_a_tag_keeps_the_tags_of_a_save(self):
        ns.save_note(self.path,self.note,"N","G",BASE,None,"web")
        tags=settings_service.TagManager()
        def other():ns.save_note(self.path,self.note,"N","G",NEWER,None,"web,added")
        self.only_notes()
        self.between(settings_service.TagManager,"_apply_change",lambda:tags.update_tags("rename",["web"],"http"),other)
        self.assertIn("added",ns.note_by_id(self.note)["tags"])
    def test_renaming_a_placeholder_keeps_a_save(self):
        self.only_notes()
        self.between(targets_service._elements,"rename_in_markup",lambda:targets_service._rename_placeholders_db(self.path,["ip"],"host"),self.save)
        self.assertIn("NEW TEXT",self.content())
    def test_renaming_a_placeholder_keeps_a_fold(self):
        self.only_notes()
        self.between(targets_service._elements,"rename_in_markup",lambda:targets_service._rename_placeholders_db(self.path,["ip"],"host"),self.fold)
        self.assertIn('data-collapsed="1"',self.content());self.assertIn("{host}",self.content())
    def test_changing_a_linked_command_keeps_a_save(self):
        self.only_notes()
        result=self.between(commands_service,"_rewrite_card_tokens",lambda:commands_service._update_linked_command(self.path,dict(OLD,id="gone",note_name="N"),NEW),self.save)
        self.assertTrue(result);self.assertIn("NEW TEXT",self.content())
    def test_changing_a_linked_command_keeps_a_fold(self):
        self.only_notes()
        self.between(commands_service,"_rewrite_card_tokens",lambda:commands_service._update_linked_command(self.path,dict(OLD,id="gone",note_name="N"),NEW),self.fold)
        self.assertIn('data-collapsed="1"',self.content());self.assertNotIn(card(OLD),self.content())
    def test_the_write_lock_is_held_from_the_first_read_of_the_commands(self):
        held=[];columns=commands_service._table_cols
        def watched(cur,table):
            held.append((table,not self.free()));return columns(cur,table)
        with mock.patch.object(commands_service,"_table_cols",watched):commands_service._update_linked_command(self.path,OLD,NEW)
        self.assertEqual([("Commands",True),("Notes",True)],held[-2:])
    def test_the_work_is_still_done_without_a_race(self):
        self.assertTrue(commands_service._update_linked_command(self.path,OLD,NEW))
        self.assertNotIn(card(OLD),self.content())
        self.assertEqual(1,settings_service.TagManager().update_tags("rename",["web"],"http",include_linked=True)["notes"])
        result=targets_service._rename_placeholders_db(self.path,["ip"],"host")
        self.assertEqual(1,result["notes"]);self.assertGreaterEqual(result["commands"],1)
        self.assertIn("old {host}",self.content())
    def test_a_database_that_stays_busy_changes_nothing(self):
        before=self.content()
        holder=common_db.connect(self.path,timeout=0);connect=common_db.connect
        holder.execute("BEGIN IMMEDIATE")
        try:
            with mock.patch.object(common_db,"connect",lambda path=None,timeout=5,**keywords:connect(path,timeout=0,**keywords)):
                self.assertFalse(commands_service._update_linked_command(self.path,OLD,NEW))
                self.assertEqual({"commands":0,"commands_notes":0,"notes":0},targets_service._rename_placeholders_db(self.path,["ip"],"host"))
                with self.assertRaises(db_driver.OperationalError):settings_service.TagManager().update_tags("rename",["web"],"http",include_linked=True)
        finally:
            holder.rollback();holder.close()
        self.assertEqual(before,self.content())
@unittest.skipUnless(db_driver.has_sqlcipher(),"sqlcipher3 not installed")
class NotesWriteRaceEncryptedTest(NotesWriteRaceTest):
    encrypted=True
if __name__=="__main__":unittest.main()
