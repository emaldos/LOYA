import os,shutil,sqlite3,sys,tempfile,unittest
from contextlib import closing
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,doc_store,note_order,recycle_bin
from Cores.Bridge import api
from Cores.Services import notes_service as ns,work_export,work_import
PNG="data:image/png;base64,iVBORw0KGgo="
class Base(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        self.reset()
        common_db.set_locked(False)
        self._stubs=[(api._semantic_svc,"index_note"),(api._semantic_svc,"remove_note"),(api._semantic_svc,"remove_notes"),(api._targets_svc,"auto_add_target_values")]
        self._stubs=[(module,name,getattr(module,name)) for module,name in self._stubs]
        for module,name,_ in self._stubs:setattr(module,name,lambda *a,**k:0)
        self.api=api.NotesAPI();self.api._sidebar_targets=lambda:[]
        self.bin=api.RecycleBinAPI()
    def tearDown(self):
        common_db.set_locked(False)
        for module,name,fn in self._stubs:setattr(module,name,fn)
        ns._abs=self._abs
        self.reset()
        self.iso.stop()
    def reset(self):
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        ns._SB_META_CACHE.clear();ns._SB_TEXT_CACHE.clear()
    def note(self,name,group="",html="<p>body</p>",tags=""):return self.api.save(None,name,group,html,[],tags)["id"]
    def names(self,group=""):
        rows=[row for row in self.api.sidebar(True)["notes"] if row["group_name"].lower()==group.lower()]
        placed=sorted((row for row in rows if row["position"] is not None),key=lambda row:(row["position"],row["id"]))
        return [row["note_name"] for row in placed+sorted((row for row in rows if row["position"] is None),key=lambda row:row["id"])]
    def groups(self,parent=""):
        data=self.api.sidebar(True);nested=data["prefs"]["nested"];order=data["group_order"]
        names=list(data["groups"])+[row["group_name"] for row in data["notes"]]
        nodes=note_order.siblings_of(note_order.tree_nodes(names,nested),parent)
        return [node["name"] for node in sorted(nodes,key=lambda node:(order.get(node["key"]) is None,order.get(node["key"]) or 0))]
    def rows(self,sql,*args):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            return con.execute(sql,args).fetchall()
    def manual(self,*args):return self.api.start_manual_order(*args)
class AssignTests(unittest.TestCase):
    def test_one_move_writes_one_row(self):
        values=[(index+1)*note_order.GAP for index in range(2000)]
        moved=values[:];moved.insert(3,moved.pop(1500))
        changes=note_order.assign(moved)
        self.assertEqual([3],list(changes))
        self.assertTrue(moved[2]<changes[3]<moved[4])
    def test_nothing_changes_when_the_order_is_already_right(self):self.assertEqual({},note_order.assign([1,2,3]))
    def test_ends_and_empty_positions(self):
        self.assertEqual({0:1024.0,1:2048.0},note_order.assign([None,None]))
        self.assertEqual({2:1034.0},note_order.assign([1,10,None]))
        self.assertEqual({0:-1014.0},note_order.assign([None,10]))
        self.assertEqual({},note_order.assign([]))
    def test_a_used_up_gap_renumbers_the_list(self):
        changes=note_order.assign([1.0,None,1.0+1e-9])
        self.assertEqual({0:1024.0,1:2048.0,2:3072.0},changes)
    def test_many_inserts_at_the_same_place_stay_in_order(self):
        order=[1024.0,2048.0]
        for _ in range(200):
            order.insert(1,None)
            for index,value in note_order.assign(order).items():order[index]=value
            self.assertEqual(sorted(set(order)),order)
    def test_bad_positions_are_ignored(self):
        self.assertEqual([None]*6,[note_order.clean_position(value) for value in ("5",None,True,float("nan"),float("inf"),1e300)])
        self.assertEqual({0:1024.0,1:2048.0},note_order.assign([float("nan"),"x"]))
    def test_natural_key(self):self.assertEqual(["Note 2","note 10","Note 100"],sorted(["Note 100","note 10","Note 2"],key=note_order.natural_key))
class SchemaTests(Base):
    def test_step_31(self):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            self.assertIn(31,[row[0] for row in con.execute("SELECT version FROM SchemaMigrations")])
            self.assertEqual(["note_id","position"],[row[1] for row in con.execute("PRAGMA table_info(NoteOrder)")])
            self.assertEqual(["id","scope","group_key","position"],[row[1] for row in con.execute("PRAGMA table_info(NoteGroupOrder)")])
    def test_a_2_0_0_database_opens_unchanged(self):
        path=os.path.join(self.dir,"old.db")
        with closing(sqlite3.connect(path)) as con:
            common_db.ensure_schema(con)
            con.execute("DROP TABLE NoteOrder");con.execute("DROP TABLE NoteGroupOrder")
            con.execute("DELETE FROM SchemaMigrations WHERE version>=31");con.execute("PRAGMA user_version=30")
            con.execute("INSERT INTO Notes(note_name,group_name,content,created_at,updated_at) VALUES('old','G','x','1','2')");con.commit()
            before=con.execute("SELECT * FROM Notes").fetchall()
        with closing(sqlite3.connect(path)) as con:
            common_db.ensure_schema(con)
            self.assertEqual(before,con.execute("SELECT * FROM Notes").fetchall())
            self.assertEqual([],con.execute("SELECT * FROM NoteOrder").fetchall())
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
class NoteOrderTests(Base):
    def setUp(self):
        super().setUp()
        self.a,self.b,self.c,self.d=[self.note(name,"G") for name in ("A","B","C","D")]
    def test_reorder_and_restart(self):
        ns.reorder_notes("G",[self.d,self.b,self.a,self.c])
        self.assertEqual(["D","B","A","C"],self.names("G"))
        self.reset()
        self.assertEqual(["D","B","A","C"],self.names("G"))
    def test_group_name_case_does_not_matter(self):
        ns.reorder_notes("  g ",[self.b,self.a]);self.assertEqual(["B","A","C","D"],self.names("G"))
    def test_missing_ids_keep_their_order_after_the_given_ones(self):
        ns.reorder_notes("G",[self.d,self.c,self.b,self.a])
        ns.reorder_notes("G",[self.a,self.c])
        self.assertEqual(["A","C","D","B"],self.names("G"))
    def test_unknown_repeated_and_foreign_ids_are_refused_and_change_nothing(self):
        other=self.note("Other","H")
        ns.reorder_notes("G",[self.b,self.a])
        for ids in ([self.a,999],[self.a,self.a],[other],["x"],[True],[None]):
            with self.assertRaises(ValueError):ns.reorder_notes("G",ids)
        self.assertEqual(["B","A","C","D"],self.names("G"))
    def test_ungrouped_notes_have_an_order_too(self):
        x,y=self.note("X"),self.note("Y")
        ns.reorder_notes("",[y,x]);self.assertEqual(["Y","X"],self.names(""))
    def test_place_moves_one_note(self):
        self.manual()
        before=dict(self.rows("SELECT note_id,position FROM NoteOrder"))
        changed=self.api.place_note(self.d,self.a,False)
        self.assertEqual([self.d],list(changed))
        self.assertEqual(["D","A","B","C"],self.names("G"))
        after=dict(self.rows("SELECT note_id,position FROM NoteOrder"))
        self.assertEqual([self.d],[key for key in after if after[key]!=before[key]])
        self.api.place_note(self.d,self.b,True)
        self.assertEqual(["A","B","D","C"],self.names("G"))
        with self.assertRaises(ValueError):self.api.place_note(self.a,self.note("Other","H"),True)
        with self.assertRaises(ValueError):self.api.place_note(999,self.a,True)
    def test_a_reorder_does_not_count_as_an_edit(self):
        before=self.rows("SELECT * FROM Notes")
        ns.reorder_notes("G",[self.d,self.a])
        self.assertEqual(before,self.rows("SELECT * FROM Notes"))
    def test_new_notes_go_last_in_manual_order(self):
        self.manual()
        self.note("AAA first by name","G")
        self.assertEqual(["A","B","C","D","AAA first by name"],self.names("G"))
        self.note("AA","G")
        self.assertEqual(["A","B","C","D","AAA first by name","AA"],self.names("G"))
    def test_several_new_notes_at_once_go_last_in_the_order_they_came(self):
        self.manual()
        for name in ("Zed","Aaa","Mid"):self.note(name,"G")
        self.assertEqual(["A","B","C","D","Zed","Aaa","Mid"],self.names("G"))
    def test_starting_manual_takes_the_order_on_screen(self):
        self.manual([self.c,self.a,self.d,self.b],["G"])
        self.assertEqual(["C","A","D","B"],self.names("G"))
        self.assertIs(True,self.api.sidebar_prefs()["manual"])
    def test_starting_manual_again_keeps_the_saved_order(self):
        ns.reorder_notes("G",[self.d,self.c,self.b,self.a])
        self.manual([self.a,self.b,self.c,self.d],["G"])
        self.assertEqual(["D","C","B","A"],self.names("G"))
    def test_nothing_is_written_before_manual_order_is_used(self):
        self.api.sidebar()
        self.assertEqual([],self.rows("SELECT * FROM NoteOrder"));self.assertEqual([],self.rows("SELECT * FROM NoteGroupOrder"))
    def test_a_refresh_in_manual_order_writes_only_what_is_missing(self):
        self.manual();self.api.sidebar()
        self.assertFalse(note_order.needs_sync(common_db.connect().cursor(),["G"],True))
        before=self.rows("SELECT * FROM NoteOrder")
        self.api.sidebar()
        self.assertEqual(before,self.rows("SELECT * FROM NoteOrder"))
    def test_order_survives_rename_edit_archive_and_unarchive(self):
        ns.reorder_notes("G",[self.d,self.b,self.a,self.c])
        self.api.save(self.b,"Zulu","G","<p>edited</p>",[],"")
        api.ArchiveAPI().archive("notes",[self.a])
        self.api.place_note(self.c,self.d,False)
        api.ArchiveAPI().unarchive("notes",[self.a])
        self.assertEqual(["C","D","Zulu","A"],self.names("G"))
        self.api.rename_group("G","Renamed")
        self.assertEqual(["C","D","Zulu","A"],self.names("Renamed"))
    def test_a_moved_note_goes_last_in_its_new_group(self):
        x=self.note("X","H");y=self.note("Y","H")
        ns.reorder_notes("H",[y,x]);ns.reorder_notes("G",[self.d,self.a])
        self.api.move_note(self.d,"H");self.manual()
        self.assertEqual(["Y","X","D"],self.names("H"));self.assertEqual(["A","B","C"],self.names("G"))
        self.api.save(self.a,"A","H","<p>body</p>",[],"")
        self.assertEqual(["Y","X","D","A"],self.names("H"))
    def test_renaming_a_group_into_another_appends_its_notes_in_order(self):
        x=self.note("X","H");y=self.note("Y","H")
        ns.reorder_notes("H",[y,x]);ns.reorder_notes("G",[self.d,self.c,self.b,self.a])
        self.api.rename_group("H","G")
        self.assertEqual(["D","C","B","A","Y","X"],self.names("G"))
    def test_delete_and_restore_puts_a_note_back_in_its_place(self):
        ns.reorder_notes("G",[self.d,self.b,self.a,self.c])
        self.api.delete(self.b)
        self.assertEqual([],self.rows("SELECT * FROM NoteOrder WHERE note_id=?",self.b))
        self.bin.restore(self.bin.list("note")[0]["id"])
        self.assertEqual(["D","B","A","C"],self.names("G"))
    def test_locked_app_refuses(self):
        common_db.set_locked(True)
        for call in (lambda:ns.reorder_notes("G",[self.a]),lambda:ns.reorder_groups("",["G"]),lambda:ns.place_note(self.a,self.b),lambda:ns.place_group("G","H"),lambda:ns.move_group("G",""),lambda:ns.start_manual_order()):
            with self.assertRaises(common_db.DatabaseLocked):call()
    def test_2000_notes(self):
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            con.executemany("INSERT INTO Notes(note_name,group_name,content) VALUES(?,'Big','x')",[(f"n{index:04d}",) for index in range(2000)])
        ids=[row[0] for row in self.rows("SELECT id FROM Notes WHERE group_name='Big' ORDER BY id")]
        self.manual(ids,["Big"])
        with mock.patch.object(note_order,"write_note_rows",wraps=note_order.write_note_rows) as write:
            self.assertEqual([ids[1999]],list(self.api.place_note(ids[1999],ids[0],False)))
            self.assertEqual(1,write.call_count)
        self.assertEqual([ids[1999],ids[0],ids[1]],[row[0] for row in self.rows("SELECT note_id FROM NoteOrder JOIN Notes ON id=note_id WHERE group_name='Big' ORDER BY position LIMIT 3")])
class GroupOrderTests(Base):
    def setUp(self):
        super().setUp()
        for name in ("Alpha","Beta","Gamma"):self.api.create_group(name)
        self.n=self.note("N","Beta/One");self.m=self.note("M","Beta/Two")
    def test_reorder_top_level_and_restart(self):
        ns.reorder_groups("",["Gamma","Alpha","Beta"])
        self.assertEqual(["Gamma","Alpha","Beta"],self.groups())
        self.reset()
        self.assertEqual(["Gamma","Alpha","Beta"],self.groups())
    def test_reorder_sub_groups_by_full_name_or_label(self):
        ns.reorder_groups("Beta",["Beta/Two","Beta/One"])
        self.assertEqual(["Beta/Two","Beta/One"],self.groups("beta"))
        ns.reorder_groups(" beta ",["one"])
        self.assertEqual(["Beta/One","Beta/Two"],self.groups("beta"))
    def test_the_set_must_match(self):
        ns.reorder_groups("",["Gamma"])
        self.assertEqual(["Gamma","Alpha","Beta"],self.groups())
        for parent,names in (("",["Nope"]),("",["Alpha","ALPHA"]),("",["Beta/One"]),("Beta",["Alpha"]),("Nope",["Alpha"]),("",[""])):
            with self.assertRaises(ValueError):ns.reorder_groups(parent,names)
        self.assertEqual(["Gamma","Alpha","Beta"],self.groups())
    def test_place_group(self):
        self.manual()
        order=self.api.place_group("Gamma","alpha",False)
        self.assertEqual(["Gamma","Alpha","Beta"],self.groups());self.assertIn("gamma",order)
        with self.assertRaises(ValueError):self.api.place_group("Gamma","Beta/One",True)
    def test_a_group_that_only_holds_sub_groups_can_be_ordered(self):
        self.note("V","Virtual/Child")
        ns.reorder_groups("",["Virtual","Alpha"])
        self.assertEqual(["Virtual","Alpha","Beta","Gamma"],self.groups())
    def test_new_groups_go_last(self):
        self.manual();self.api.create_group("AAA")
        self.assertEqual(["Alpha","Beta","Gamma","AAA"],self.groups())
        self.note("S","Beta/Aaa")
        self.assertEqual(["Beta/One","Beta/Two","Beta/Aaa"],self.groups("beta"))
    def test_rename_keeps_the_place_of_a_group_and_of_its_sub_groups(self):
        ns.reorder_groups("",["Gamma","Beta","Alpha"]);ns.reorder_groups("Beta",["Beta/Two","Beta/One"])
        for old,new in (("Beta/One","Zeta/One"),("Beta/Two","Zeta/Two"),("Beta","Zeta")):self.api.rename_group(old,new)
        self.assertEqual(["Gamma","Zeta","Alpha"],self.groups());self.assertEqual(["Zeta/Two","Zeta/One"],self.groups("zeta"))
        self.assertEqual([],self.rows("SELECT * FROM NoteGroupOrder WHERE group_key LIKE 'beta%'"))
    def test_the_flat_list_has_its_own_order(self):
        ns.reorder_groups("",["Gamma","Beta","Alpha"])
        ns.reorder_groups("",["Beta/Two","Gamma","Beta/One","Alpha"],False)
        self.api.set_sidebar_pref("nested",False)
        self.assertEqual(["Beta/Two","Gamma","Beta/One","Alpha","Beta"],self.groups())
        self.api.set_sidebar_pref("nested",True)
        self.assertEqual(["Gamma","Beta","Alpha"],self.groups())
    def test_move_into_a_group_moves_everything_under_it(self):
        self.api.set_group_style("Beta","#37b24d","star");self.api.set_group_collapsed("Beta/One",True)
        ns.reorder_notes("Beta/One",[self.n]);ns.reorder_groups("Beta",["Beta/Two","Beta/One"])
        result=self.api.move_group("Beta","Gamma")
        self.assertEqual({"group":"Gamma/Beta","changed":2},result)
        data=self.api.sidebar()
        self.assertEqual({"N":"Gamma/Beta/One","M":"Gamma/Beta/Two"},{row["note_name"]:row["group_name"] for row in data["notes"]})
        self.assertEqual({"gamma/beta":{"color":"#37b24d","icon":"star"}},data["prefs"]["group_styles"])
        self.assertIn("gamma/beta/one",data["collapsed"])
        self.assertEqual(["Gamma/Beta/Two","Gamma/Beta/One"],self.groups("gamma/beta"))
        self.assertIn("Gamma/Beta",data["groups"]);self.assertNotIn("Beta",data["groups"])
    def test_move_out_to_a_place_among_the_top_level(self):
        self.api.move_group("Beta/One","","Alpha",True)
        self.assertEqual(["Alpha","One","Beta","Gamma"],self.groups())
        self.assertEqual("One",self.api.get(self.n)["group_name"])
    def test_moves_that_make_no_sense_are_refused(self):
        self.api.create_group("Gamma/Beta")
        for args in (("Beta","Beta"),("Beta","Beta/One"),("Beta","Gamma"),("Beta","Nope"),("Nope","Alpha"),("","Alpha")):
            with self.assertRaises(ValueError,msg=args):self.api.move_group(*args)
        self.assertEqual("Beta/One",self.api.get(self.n)["group_name"])
    def test_a_failed_move_changes_nothing(self):
        before=(self.rows("SELECT * FROM Notes"),ns._load_notes_meta())
        with mock.patch.object(ns,"_write_json",return_value=False),self.assertRaises(ValueError):self.api.move_group("Beta","Gamma")
        self.assertEqual(before,(self.rows("SELECT * FROM Notes"),ns._load_notes_meta()))
class DeleteGroupTests(Base):
    def fill(self):
        self.api.create_group("CTF");self.api.create_group("CTF/Empty");self.api.create_group("Other")
        card=self.api.command_block_html("Scan","Recon","","nmap {IP}")
        self.attachment=self.api.insert_attachment("a.png",PNG)
        figure=f'<figure class="note-embed" data-attachment-id="{self.attachment["id"]}"><img src="{self.attachment["url"]}"></figure>'
        self.a=self.note("A","CTF","<p>text</p>"+card+figure,"web, linux")
        self.b=self.note("B","ctf","<p>b</p>")
        self.c=self.note("C","CTF/HTB/Deep","<p>c</p>")
        self.d=self.note("D","CTF/HTB/Deep","<p>d</p>")
        self.keep=self.note("Keep","CTFs","<p>keep</p>")
        self.api.set_pinned(self.c,"C",True)
        api.ArchiveAPI().archive("notes",[self.d])
        with common_db.connection() as con:con.execute("INSERT INTO NoteTargets(note_id,profile_id,target_id) VALUES(?,?,?)",(self.a,"default","t1"))
        self.api.set_group_style("CTF","#37b24d","star");self.api.set_group_style("CTF/HTB","#1c7ed6","")
        ns.reorder_notes("CTF",[self.b,self.a]);ns.reorder_notes("CTF/HTB/Deep",[self.d,self.c])
        ns.reorder_groups("",["Other","CTF","CTFs"])
    def state(self):return (self.rows("SELECT * FROM Notes ORDER BY id"),self.rows("SELECT * FROM Commands ORDER BY id"),self.rows("SELECT * FROM NoteTargets"),self.rows("SELECT * FROM NoteOrder"),self.rows("SELECT * FROM NoteGroupOrder"),self.rows("SELECT * FROM RecycleBin"),ns._load_notes_meta())
    def test_the_plan_says_what_will_go(self):
        self.fill()
        plan=self.api.delete_group_plan("ctf")
        self.assertEqual(("CTF",4,1,1,False),(plan["group"],plan["notes"],plan["archived"],plan["pinned"],plan["empty"]))
        self.assertEqual({"CTF/HTB","CTF/HTB/Deep","CTF/Empty"},set(plan["subgroups"]))
        self.assertEqual({self.a,self.b,self.c,self.d},set(plan["note_ids"]))
    def test_the_server_checks_the_word(self):
        self.fill();before=self.state()
        for word in ("","confirm","Confirm","CONFORM","CONFIRM!","yes",None,True,["CONFIRM"]):
            with self.assertRaises(ValueError,msg=repr(word)) as caught:ns.delete_group("CTF",word)
            self.assertIn("4 notes (1 archived, 1 pinned) and 3 sub groups",str(caught.exception))
        with self.assertRaises(ValueError):ns.delete_group("CTF")
        with self.assertRaises(ValueError):self.api.delete_group("CTF")
        self.assertEqual(before,self.state())
        self.assertEqual(4,self.api.delete_group("CTF","  CONFIRM ")["notes"])
    def test_everything_goes_to_the_recycle_bin_and_back(self):
        self.fill()
        folder=os.path.join(ns._attachments_root(),str(self.a))
        result=self.api.delete_group("CTF","CONFIRM")
        self.assertEqual({self.a,self.b,self.c,self.d},set(result["note_ids"]))
        self.assertEqual(["Keep"],[row["note_name"] for row in self.api.sidebar(True)["notes"]])
        self.assertEqual(["Other"],self.api.sidebar()["groups"]);self.assertEqual({},self.api.sidebar_prefs()["group_styles"])
        self.assertEqual(([],[],[]),(self.rows("SELECT * FROM Commands"),self.rows("SELECT * FROM NoteTargets"),self.api.sidebar()["pinned"]))
        self.assertTrue(os.path.isdir(folder),"attachments wait for a restore")
        self.assertEqual({"A","B","C","D"},{row["label"] for row in self.bin.list("note")})
        self.assertEqual(["CTF/Empty"],[row["label"] for row in self.bin.list("note_group")])
        done=self.bin.restore_many([row["id"] for row in self.bin.list()])
        self.assertEqual((5,[]),(done["ok"],done["failed"]))
        rows={row["note_name"]:row for row in self.api.sidebar(True)["notes"]}
        self.assertEqual({"A":"CTF","B":"ctf","C":"CTF/HTB/Deep","D":"CTF/HTB/Deep","Keep":"CTFs"},{name:row["group_name"] for name,row in rows.items()})
        self.assertEqual((True,False),(rows["D"]["archived"],rows["A"]["archived"]))
        self.assertEqual(["B","A"],self.names("CTF"));self.assertEqual(["D","C"],self.names("CTF/HTB/Deep"))
        self.assertEqual(["Other","CTF","CTFs"],self.groups())
        back=self.api.get(rows["A"]["id"])
        self.assertEqual(("web, linux",["nmap {IP}"]),(back["tags"],[cmd["command"] for cmd in back["commands"]]))
        self.assertIn("<img",back["content_html"])
        self.assertEqual([("default","t1")],self.rows("SELECT profile_id,target_id FROM NoteTargets WHERE note_id=?",rows["A"]["id"]))
        self.assertTrue({"CTF","CTF/Empty"}<=set(self.api.sidebar()["groups"]))
        self.assertEqual({"ctf":{"color":"#37b24d","icon":"star"},"ctf/htb":{"color":"#1c7ed6","icon":""}},self.api.sidebar_prefs()["group_styles"])
    def test_restoring_one_note_brings_its_group_back(self):
        self.fill();self.api.delete_group("CTF","CONFIRM")
        self.bin.restore(next(row["id"] for row in self.bin.list() if row["label"]=="C"))
        self.assertEqual({"C":"CTF/HTB/Deep","Keep":"CTFs"},{row["note_name"]:row["group_name"] for row in self.api.list()})
        self.assertIn("CTF",self.api.sidebar()["groups"]);self.assertEqual(["Other","CTF","CTFs"],self.groups())
        self.assertNotIn("CTF/Empty",self.api.sidebar()["groups"])
    def test_all_or_nothing_when_a_note_fails(self):
        self.fill();before=self.state();real=ns._recycle_note;calls=[]
        def broken(*args,**kwargs):
            calls.append(1)
            if len(calls)==3:raise RuntimeError("disk full")
            return real(*args,**kwargs)
        with mock.patch.object(ns,"_recycle_note",broken),self.assertRaises(RuntimeError):ns.delete_group("CTF","CONFIRM")
        self.assertEqual(3,len(calls));self.assertEqual(before,self.state())
        self.assertIn("ctf",self.api.sidebar_prefs()["group_styles"])
    def test_all_or_nothing_when_the_group_list_cannot_be_saved(self):
        self.fill();before=self.state()
        with mock.patch.object(ns,"_write_json",return_value=False),self.assertRaises(ValueError):ns.delete_group("CTF","CONFIRM")
        self.assertEqual(before,self.state())
    def test_all_or_nothing_when_the_commit_fails(self):
        self.fill();before=self.state();real=ns._commit_with_meta
        class Broken:
            def __init__(self,con):self.con=con
            def commit(self):raise sqlite3.OperationalError("disk I/O error")
            def execute(self,*args):return self.con.execute(*args)
        with mock.patch.object(ns,"_commit_with_meta",lambda con,meta,old:real(Broken(con),meta,old)),self.assertRaises(sqlite3.OperationalError):ns.delete_group("CTF","CONFIRM")
        self.assertEqual(before,self.state())
    def test_a_group_that_changed_since_the_dialog_is_not_deleted(self):
        self.fill();token=self.api.delete_group_plan("CTF")["token"]
        late=self.note("Late","CTF/HTB");before=self.state()
        with self.assertRaises(ValueError) as caught:self.api.delete_group("CTF","CONFIRM",token)
        self.assertIn("changed",str(caught.exception));self.assertEqual(before,self.state())
        self.assertIn(late,self.api.delete_group("CTF","CONFIRM",self.api.delete_group_plan("CTF")["token"])["note_ids"])
    def test_an_empty_group_needs_no_word(self):
        self.api.create_group("Spare")
        plan=self.api.delete_group_plan("Spare")
        self.assertTrue(plan["empty"])
        self.assertEqual(0,self.api.delete_group("Spare","",plan["token"])["notes"])
        self.assertEqual(([],[]),(self.api.sidebar()["groups"],self.bin.list()))
    def test_a_group_with_only_empty_sub_groups_needs_the_word(self):
        self.api.create_group("Root");self.api.create_group("Root/Child")
        with self.assertRaises(ValueError):self.api.delete_group("Root")
        self.api.delete_group("Root","CONFIRM")
        self.assertEqual([],self.api.sidebar()["groups"])
        self.bin.restore_many([row["id"] for row in self.bin.list()])
        self.assertEqual({"Root","Root/Child"},set(self.api.sidebar()["groups"]))
    def test_an_archived_note_makes_a_group_not_empty(self):
        note=self.note("Hidden","Vault");api.ArchiveAPI().archive("notes",[note])
        with self.assertRaises(ValueError):self.api.delete_group("Vault")
        self.assertEqual(1,self.api.delete_group_plan("Vault")["archived"])
    def test_slash_names_stay_apart_when_nesting_is_off(self):
        self.note("One","TCP");self.note("Two","TCP/IP")
        self.api.set_sidebar_pref("nested",False)
        plan=self.api.delete_group_plan("TCP")
        self.assertEqual((1,[]),(plan["notes"],plan["subgroups"]))
        self.api.delete_group("TCP","CONFIRM")
        self.assertEqual(["Two"],[row["note_name"] for row in self.api.list()])
        self.note("Again","TCP");self.api.set_sidebar_pref("nested",True)
        self.assertEqual(2,self.api.delete_group_plan("TCP")["notes"])
    def test_a_prefix_is_not_a_parent(self):
        self.note("One","CTF");self.note("Two","CTFs");self.note("Three","CTF 2/A")
        self.assertEqual(1,self.api.delete_group_plan("CTF")["notes"])
    def test_ungrouped_and_unknown_groups_are_refused(self):
        self.note("Loose","")
        for name in ("","  ","__ungrouped__","Nope",None):
            with self.assertRaises(ValueError,msg=repr(name)):ns.delete_group(name,"CONFIRM")
        self.assertEqual(1,len(self.api.list()))
    def test_locked(self):
        self.fill();common_db.set_locked(True)
        with self.assertRaises(common_db.DatabaseLocked):ns.delete_group("CTF","CONFIRM")
        with self.assertRaises(common_db.DatabaseLocked):ns.group_delete_plan("CTF")
        common_db.set_locked(False)
        self.assertEqual(5,len(self.api.list(True)))
    def test_a_draft_of_a_deleted_note_saves_as_a_new_note(self):
        self.fill();self.api.draft_save({"note_id":self.a,"name":"A","group":"CTF","html":"<p>unsaved</p>"})
        self.api.delete_group("CTF","CONFIRM")
        draft=self.api.draft_get()
        self.assertEqual("<p>unsaved</p>",draft["html"])
        saved=self.api.save(draft["note_id"],draft["name"],draft["group"],draft["html"],[],"")
        self.assertIn("unsaved",self.api.get(saved["id"])["content_html"])
    def test_the_search_index_forgets_the_notes(self):
        self.fill()
        with mock.patch.object(api._semantic_svc,"remove_notes") as forget:self.api.delete_group("CTF","CONFIRM")
        self.assertEqual({self.a,self.b,self.c,self.d},set(forget.call_args[0][0]))
class EncryptedTests(Base):
    def test_delete_and_restore_with_encryption_at_rest(self):
        from Cores import crypto_store,db_driver
        if db_driver._sqlcipher is None:self.skipTest("sqlcipher3 is not installed")
        with mock.patch.object(common_db,"encryption_configured",return_value=True):
            common_db.set_session_key(crypto_store.DataKey(os.urandom(32)))
            try:
                note=self.note("Secret","Vault");self.api.create_group("Vault");self.api.create_group("Stay")
                self.assertTrue(doc_store.active(ns._notes_meta_path()))
                with mock.patch.object(doc_store,"put_raw",side_effect=RuntimeError("no")),self.assertRaises(RuntimeError):ns.delete_group("Vault","CONFIRM")
                self.assertEqual([note],[row["id"] for row in self.api.list()])
                self.api.delete_group("Vault","CONFIRM")
                self.assertEqual((["Stay"],[]),(ns._load_notes_meta()["groups"],self.api.list()))
                self.bin.restore(self.bin.list()[0]["id"])
                self.assertEqual({"Stay","Vault"},set(ns._load_notes_meta()["groups"]))
                self.assertEqual("Vault",self.api.list()[0]["group_name"])
                self.assertFalse(os.path.exists(ns._notes_meta_path()))
            finally:common_db.set_session_key(None)
class ExportTests(Base):
    def build(self):
        ids=[self.note(name,"G") for name in ("A","B","C")]
        ns.reorder_notes("G",[ids[2],ids[0],ids[1]])
        for name in ("X","Y"):self.api.create_group(name)
        ns.reorder_groups("",["Y","G","X"])
        path=os.path.join(self.dir,"work.zip")
        work_export.build_zip(path)
        return path
    def test_the_order_is_classified_as_content(self):
        for table in ("NoteOrder","NoteGroupOrder"):
            self.assertIn(table,work_export.CONTENT_TABLES);self.assertIn(table,work_import._CONTENT_TABLES)
    def test_replace_keeps_the_order(self):
        path=self.build()
        ns.reorder_notes("G",[]);self.api.create_group("AAA");self.note("New","G")
        work_import.apply(path,"replace")
        self.reset()
        self.assertEqual(["C","A","B"],self.names("G"));self.assertEqual(["Y","G","X"],self.groups())
        self.assertEqual(3,len(self.rows("SELECT * FROM NoteOrder")))
    def test_merge_keeps_the_order_after_what_is_here(self):
        path=self.build()
        with open(path,"rb") as handle:data=handle.read()
        self.iso.stop();self.dir=self.iso.start();self.reset()
        keep=os.path.join(self.dir,"work.zip")
        with open(keep,"wb") as handle:handle.write(data)
        z,y=self.note("Z","G"),self.note("Y","G")
        ns.reorder_notes("G",[z,y]);self.api.create_group("Local");ns.reorder_groups("",["Local","G"])
        work_import.apply(keep,"merge")
        self.reset()
        self.assertEqual(["Z","Y","C","A","B"],self.names("G"));self.assertEqual(["Local","G","Y","X"],self.groups())
    def test_bad_positions_in_an_import_are_dropped(self):
        path=self.build()
        with common_db.connection() as con:con.execute("UPDATE NoteOrder SET position='<x>'");con.execute("UPDATE NoteGroupOrder SET position=9e999")
        work_export.build_zip(path)
        work_import.apply(path,"replace");self.reset()
        self.assertEqual([],self.rows("SELECT * FROM NoteOrder"));self.assertEqual([],self.rows("SELECT * FROM NoteGroupOrder"))
    def test_a_loyabak_backup_keeps_the_order(self):
        from Cores import backup_password,crypto_store
        from Cores.Update import backup_restore
        self.build()
        real=crypto_store.wrap_dek;fast={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
        with mock.patch.object(backup_password,"_keyring",lambda:None),mock.patch.object(crypto_store,"wrap_dek",lambda dek,pin,kdf=None:real(dek,pin,kdf or fast)):
            out=tempfile.mkdtemp(prefix="loya_order_");self.addCleanup(shutil.rmtree,out,True)
            path=backup_restore.create_data_backup(out_dir=out,password="order-backup-1")
            ns.reorder_notes("G",[row[0] for row in self.rows("SELECT id FROM Notes ORDER BY id")]);ns.reorder_groups("",["X","G","Y"])
            ok,message=backup_restore.restore_data_backup(path,mode="replace",password="order-backup-1")
        self.assertTrue(ok,message);self.reset()
        self.assertEqual(["C","A","B"],self.names("G"));self.assertEqual(["Y","G","X"],self.groups())
if __name__=="__main__":unittest.main()
