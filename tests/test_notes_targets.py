import os,sys,unittest,sqlite3
from contextlib import closing
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,note_targets,recycle_bin,target_profiles
from Cores.Services import notes_service as ns
from Cores.Services import targets_service as ts
from Cores.Bridge import api
class NoteTargetsTest(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self._abs=ns._abs
        ns._abs=lambda *p:os.path.join(self.dir,*(p[1:] if p and p[0]=="Data" else p))
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self._stubs=[(api._semantic_svc,"index_note",api._semantic_svc.index_note),(api._semantic_svc,"remove_note",api._semantic_svc.remove_note),(api._targets_svc,"auto_add_target_values",api._targets_svc.auto_add_target_values)]
        for mod,name,_ in self._stubs:setattr(mod,name,lambda *a,**k:0)
        self.notes=api.NotesAPI()
        self.targets=api.TargetsAPI()
    def tearDown(self):
        for mod,name,fn in self._stubs:setattr(mod,name,fn)
        ns._abs=self._abs
        ns._SETTINGS_CACHE=None;ns._SETTINGS_MTIME=None
        self.iso.stop()
    def add_target(self,name,profile_id=None):
        store=ts.Store(profile_id)
        self.assertTrue(store.upsert_target(None,name,"not_used",{})[0])
        return next(t["id"] for t in ts.Store(profile_id).targets if t["name"]==name)
    def note(self,name):
        return self.notes.save(None,name,"AD",f"<p>{name} body</p>",[],"")["id"]
    def last_bin_id(self):
        with common_db.connection() as con:return con.execute("SELECT id FROM RecycleBin ORDER BY id DESC").fetchone()[0]
    def link_rows(self):
        with common_db.connection() as con:return [tuple(row) for row in con.execute("SELECT note_id,profile_id,target_id FROM NoteTargets ORDER BY "+note_targets._link_order(con)).fetchall()]
    def test_schema_step_20_adds_the_table(self):
        path=os.path.join(self.dir,"old.db")
        with closing(sqlite3.connect(path)) as con:
            con.execute("PRAGMA user_version=18");con.commit()
            common_db.ensure_schema(con)
            self.assertEqual(common_db.DB_SCHEMA_VERSION,con.execute("PRAGMA user_version").fetchone()[0])
            self.assertIsNotNone(con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='NoteTargets'").fetchone())
            self.assertIn(20,[r[0] for r in con.execute("SELECT version FROM SchemaMigrations")])
    def test_note_shows_its_targets_and_target_shows_its_notes(self):
        web=self.add_target("web01");dc=self.add_target("dc01")
        nid=self.note("Kerberoasting")
        got=self.notes.set_targets(nid,[dc,web,dc])
        self.assertEqual([("dc01",dc),("web01",web)],[(t["name"],t["id"]) for t in got])
        self.assertEqual(["dc01","web01"],[t["name"] for t in self.notes.targets_of(nid)])
        self.assertEqual(["dc01","web01"],[t["name"] for t in self.notes.get(nid)["targets"]])
        self.assertEqual([("Kerberoasting","AD")],[(n["note_name"],n["group_name"]) for n in self.targets.notes_of(web)])
        self.notes.set_targets(nid,[web])
        self.assertEqual([],self.targets.notes_of(dc))
    def test_unknown_target_or_note_is_refused(self):
        nid=self.note("A")
        with self.assertRaises(ValueError):self.notes.set_targets(nid,["nope"])
        web=self.add_target("web01")
        with self.assertRaises(ValueError):self.notes.set_targets(nid+50,[web])
    def test_deleted_note_drops_its_links_and_restore_brings_them_back(self):
        web=self.add_target("web01")
        nid=self.note("Kerberoasting")
        self.notes.set_targets(nid,[web])
        self.assertTrue(self.notes.delete(nid))
        self.assertEqual([],self.link_rows())
        self.assertEqual([],self.targets.notes_of(web))
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(self.last_bin_id()))
        restored=self.targets.notes_of(web)
        self.assertEqual(["Kerberoasting"],[n["note_name"] for n in restored])
        self.assertEqual(["web01"],[t["name"] for t in self.notes.targets_of(restored[0]["id"])])
    def test_deleted_target_drops_its_links_and_restore_brings_them_back(self):
        web=self.add_target("web01");dc=self.add_target("dc01")
        first=self.note("One");second=self.note("Two")
        self.notes.set_targets(first,[web,dc]);self.notes.set_targets(second,[web])
        self.assertTrue(self.targets.delete_target(web))
        self.assertEqual([(first,target_profiles.DEFAULT_PROFILE_ID,dc)],self.link_rows())
        self.assertEqual(["dc01"],[t["name"] for t in self.notes.targets_of(first)])
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(self.last_bin_id()))
        restored=next(t["id"] for t in ts.Store().targets if t["name"]=="web01")
        self.assertEqual(["One","Two"],[n["note_name"] for n in self.targets.notes_of(restored)])
    def test_target_restore_skips_notes_deleted_meanwhile(self):
        web=self.add_target("web01")
        first=self.note("One");second=self.note("Two")
        self.notes.set_targets(first,[web]);self.notes.set_targets(second,[web])
        self.assertTrue(self.targets.delete_target(web))
        target_bin=self.last_bin_id()
        self.assertTrue(self.notes.delete(second))
        self.assertEqual((True,"Restored"),recycle_bin.restore_entry(target_bin))
        self.assertEqual(["One"],[n["note_name"] for n in self.targets.notes_of(web)])
    def test_profile_switch_keeps_links_per_profile(self):
        web=self.add_target("web01")
        nid=self.note("Shared")
        self.notes.set_targets(nid,[web])
        ok,msg,pid=target_profiles.create_profile("Client B")
        self.assertTrue(ok)
        self.targets.switch_profile(pid)
        other=self.add_target("app01")
        self.assertEqual([],self.notes.targets_of(nid))
        self.notes.set_targets(nid,[other])
        self.assertEqual(["app01"],[t["name"] for t in self.notes.targets_of(nid)])
        self.targets.switch_profile(target_profiles.DEFAULT_PROFILE_ID)
        self.assertEqual(["web01"],[t["name"] for t in self.notes.targets_of(nid)])
        self.targets.delete_profile(pid)
        self.assertEqual([(nid,target_profiles.DEFAULT_PROFILE_ID,web)],self.link_rows())
    def test_sidebar_lists_explicit_links(self):
        web=self.add_target("web01");dc=self.add_target("dc01")
        nid=self.note("Plain")
        mention=self.note("About web01")
        self.notes.set_targets(nid,[dc])
        rows={r["id"]:r for r in self.notes.sidebar()["notes"]}
        self.assertEqual(["dc01"],rows[nid]["linked_targets"])
        self.assertEqual([],rows[nid]["targets"])
        self.assertNotIn("linked_targets",rows[mention])
        self.assertEqual(["web01"],rows[mention]["targets"])
if __name__=="__main__":unittest.main()
