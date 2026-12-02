import json,os,unittest
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import tags_service as tags
from Cores.Services import settings_service
from Cores.Services import targets_service
from Cores.Services import reports_service
from Cores.Services import loot_service
from Cores.Services.projects import store as project_store
from Cores.Bridge import tags_api
def _db():return common_db.connection(common_db.db_path(),timeout=5)
class Fixture:
    def __init__(self):
        with _db() as con:
            common_db.ensure_schema(con)
            cur=con.cursor()
            cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES('Recon notes','Client A','web,AD','<p>x</p>','2026-01-01','2026-01-01')")
            self.note=str(cur.lastrowid)
            cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES('Old note','Client A','web','<p>y</p>','2026-01-01','2026-01-01')")
            self.note_two=str(cur.lastrowid)
            cur.execute("UPDATE Notes SET archived_at='2026-02-01' WHERE id=?",(int(self.note_two),))
            cur.execute("INSERT INTO CommandsNotes(note_name,category,sub_category,command,tags,description,created_at,updated_at) VALUES('Nmap all','Recon','Scan','nmap -p- {IPv4}','web,scan','', '2026-01-01','2026-01-01')")
            self.command=str(cur.lastrowid)
            cur.execute("INSERT INTO Commands(note_id,note_name,cmd_note_title,category,sub_category,description,tags,command,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(int(self.note),"Recon notes","Inline","Recon","","","web","id","2026-01-01","2026-01-01"))
            self.inline="note:"+str(cur.lastrowid)
            cur.execute("INSERT INTO Playbooks(name,created_at,updated_at) VALUES('Sweep','2026-01-01','2026-01-01')")
            self.chain=str(cur.lastrowid)
        ok,message,row=targets_service.Store().create_profile_target("ACME","organization")
        assert ok,message
        self.profile=row["id"]
        self.workspace=tags.active_workspace()
        report=reports_service.create_report({"title":"Pentest A","template_id":"blank"})
        self.report_id=report["id"];self.report=report["uid"]
        finding=reports_service.add_finding(self.report_id,{"title":"SQL injection","tags":["web","critical-path"]})
        self.finding=str(finding["id"])
        self.project_view=project_store.create({"name":"Engagement A"})
        self.project=self.project_view["uid"]
        self.loot=str(loot_service.add({"kind":"password","username":"admin","secret":"Hunter2-secret-value","target_id":self.profile})["item"]["id"])
class TagsServiceTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.fx=Fixture()
    def tearDown(self):self.iso.stop()
    def test_label_cleaning(self):
        self.assertEqual("a b",tags.label("  a,\tb "))
        self.assertEqual("web",tags.label("#web"))
        self.assertEqual(tags.LABEL_MAX,len(tags.label("x"*200)))
        self.assertEqual(["Web","ad"],tags.clean_list("Web;web,ad, "))
    def test_set_on_every_kind_and_catalog_counts(self):
        fx=self.fx
        tags.set_tags("profile",fx.profile,["web","External"])
        tags.set_tags("project",fx.project,["web"])
        tags.set_tags("report",fx.report,["web","Q1"])
        tags.set_tags("chain",fx.chain,["web"])
        tags.set_tags("loot",fx.loot,["web","domain-admin"])
        tags.set_tags("note",fx.note,["web","AD","new"])
        tags.set_tags("command",fx.command,["web"])
        tags.set_tags("finding",fx.finding,["web","critical-path"])
        entry={row["key"]:row for row in tags.catalog()}["web"]
        self.assertEqual({"note":2,"command":2,"finding":1,"profile":1,"project":1,"report":1,"chain":1,"loot":1},entry["counts"])
        self.assertEqual(10,entry["total"])
        self.assertEqual(["web","External"],tags.tags_of("profile",[fx.profile])[fx.profile])
        self.assertEqual(["Q1","web"],sorted(tags.tags_of("report",[fx.report])[fx.report]))
        stored=targets_service.Store().get_target(fx.profile)["profile"]["fields"]["overview.tags"]
        self.assertEqual(["web","External"],[entry["value"] for entry in stored])
        with self.assertRaises(ValueError):tags.set_tags("command",fx.inline,["x"])
        with self.assertRaises(ValueError):tags.set_tags("project","pj_missing",["x"])
        with self.assertRaises(ValueError):tags.set_tags("spaceship","1",["x"])
    def test_items_any_all_and_archive(self):
        fx=self.fx
        tags.set_tags("chain",fx.chain,["web","AD"])
        rows=tags.items(["web"])
        kinds=[row["kind"] for row in rows]
        self.assertEqual(kinds,sorted(kinds,key=tags.KINDS.index))
        self.assertNotIn(fx.note_two,[row["ref"] for row in rows if row["kind"]=="note"])
        self.assertIn(fx.note_two,[row["ref"] for row in tags.items(["web"],include_archived=True) if row["kind"]=="note"])
        both=tags.items(["web","ad"],match="all")
        self.assertEqual({("note",fx.note),("chain",fx.chain)},{(row["kind"],row["ref"]) for row in both})
        self.assertEqual(["finding"],[row["kind"] for row in tags.items(["critical-path"])])
        loot=tags.items(["web"],["loot"])
        self.assertEqual([],loot)
        tags.set_tags("loot",fx.loot,["web"])
        loot=tags.items(["web"],["loot"])
        self.assertNotIn("Hunter2",json.dumps(loot))
        self.assertEqual(fx.report_id,[row for row in tags.items(["critical-path"])][0]["open"]["report_id"])
    def test_canonical_spelling_from_vocabulary(self):
        tags.set_color("Web","#112233")
        result=tags.set_tags("chain",self.fx.chain,["WEB"])
        self.assertEqual(["Web"],result["tags"])
    def test_rename_across_kinds(self):
        fx=self.fx
        tags.set_tags("profile",fx.profile,["web"])
        tags.set_tags("project",fx.project,["web"])
        tags.set_color("web","#ff0000")
        result=tags.rename("web","http")
        self.assertEqual(1,result["counts"]["profile"])
        self.assertEqual(1,result["counts"]["project"])
        self.assertEqual(1,result["counts"]["finding"])
        self.assertGreaterEqual(result["counts"]["note"],2)
        self.assertGreaterEqual(result["counts"]["command"],2)
        catalog={row["key"]:row for row in tags.catalog()}
        self.assertNotIn("web",catalog)
        self.assertEqual("#ff0000",catalog["http"]["color"])
        self.assertEqual(["http","External"][:1],tags.tags_of("profile",[fx.profile])[fx.profile])
        self.assertIn("http",reports_service.get_finding(int(fx.finding))["tags"])
        with _db() as con:
            self.assertEqual("http,AD",con.execute("SELECT tags FROM Notes WHERE id=?",(int(fx.note),)).fetchone()[0])
            self.assertEqual("http",con.execute("SELECT tags FROM Commands WHERE id=?",(int(fx.inline[5:]),)).fetchone()[0])
    def test_rename_case_only_keeps_links(self):
        tags.set_tags("chain",self.fx.chain,["web"])
        tags.rename("web","Web")
        self.assertEqual(["Web"],tags.tags_of("chain",[self.fx.chain])[self.fx.chain])
    def test_merge_and_delete(self):
        fx=self.fx
        tags.set_tags("report",fx.report,["web","AD"])
        tags.set_color("AD","#00ff00")
        result=tags.merge(["web","AD"],"infra")
        self.assertEqual(1,result["counts"]["report"])
        self.assertEqual(["infra"],tags.tags_of("report",[fx.report])[fx.report])
        self.assertEqual("#00ff00",tags.colors().get("infra"))
        with self.assertRaises(ValueError):tags.merge(["infra"],"x")
        deleted=tags.delete(["infra"])
        self.assertEqual(1,deleted["counts"]["report"])
        self.assertEqual({},{ref:value for ref,value in tags.tags_of("report",[fx.report]).items() if value})
        self.assertNotIn("infra",{row["key"] for row in tags.catalog()})
    def test_preview_counts_every_kind(self):
        tags.set_tags("project",self.fx.project,["web"])
        preview=tags.preview(["web"])
        self.assertEqual(1,preview["counts"]["project"])
        self.assertEqual(2,preview["counts"]["note"])
    def test_colour_import_once(self):
        with open(os.path.join(self.dir,"tag_colors.json"),"w",encoding="utf-8") as handle:json.dump({"web":{"tag":"Web","color":"#123456"},"ad":"#654321","bad":{"tag":"bad","color":"red"}},handle)
        tags._COLORS_DONE.clear()
        self.assertEqual({"web":"#123456","ad":"#654321"},tags.colors())
        self.assertTrue(settings_service.tags_colors_imported())
        with open(os.path.join(self.dir,"tag_colors.json"),"w",encoding="utf-8") as handle:json.dump({"web":{"tag":"web","color":"#000000"}},handle)
        tags._COLORS_DONE.clear()
        self.assertEqual("#123456",tags.colors()["web"])
        self.assertEqual("#123456",settings_service.get_tag_colors()["web"])
        settings_service.set_tag_color("web","")
        self.assertNotIn("web",settings_service.get_tag_colors())
        with self.assertRaises(ValueError):settings_service.set_tag_color("web","blue")
    def test_import_legacy_colors_skips_existing(self):
        tags.set_color("web","#111111")
        result=tags.import_legacy_colors({"web":"#222222","ops":{"tag":"Ops","color":"#333333"}})
        self.assertEqual({"added":1,"skipped":1},result)
        self.assertEqual("#111111",tags.colors()["web"])
    def test_prune_orphans(self):
        tags.set_tags("chain",self.fx.chain,["web"])
        tags.set_tags("report",self.fx.report,["web"])
        with _db() as con:con.execute("DELETE FROM Playbooks WHERE id=?",(int(self.fx.chain),))
        self.assertNotIn(self.fx.chain,[row["ref"] for row in tags.items(["web"],["chain"])])
        self.assertEqual({"removed":1},tags.prune())
        self.assertEqual({"removed":0},tags.prune())
    def test_export_and_import_links(self):
        tags.set_color("web","#abcdef")
        tags.set_tags("project",self.fx.project,["web","scope"])
        data=tags.export_links("project",[self.fx.project])
        self.assertEqual({self.fx.project:["scope","web"]},{key:sorted(value) for key,value in data["links"].items()})
        other=project_store.create({"name":"Engagement B"})["uid"]
        result=tags.import_links("project",{self.fx.project:other},data)
        self.assertEqual(1,result["linked"])
        self.assertEqual(["scope","web"],sorted(tags.tags_of("project",[other])[other]))
        self.assertEqual(0,tags.import_links("project",{self.fx.project:"pj_gone"},data)["linked"])
    def test_tag_links_live_in_the_database(self):
        tags.set_tags("loot",self.fx.loot,["creds"])
        with _db() as con:
            rows=con.execute("SELECT kind,ref,workspace_id FROM TagLinks").fetchall()
        self.assertEqual([("loot",self.fx.loot,self.fx.workspace)],rows)
    def test_operator_name(self):
        self.assertEqual("Operator",settings_service.get_operator_name())
        self.assertEqual("Jane Doe",settings_service.set_operator_name("  Jane\x00  Doe "))
        self.assertEqual("Jane Doe",settings_service.get_operator_name())
        self.assertEqual("Operator",settings_service.set_operator_name(""))
    def test_bridge_legacy_list_shape(self):
        api=tags_api.TagsAPI()
        rows={row["tag"]:row for row in api.list()}
        self.assertEqual(2,rows["web"]["notes_tagged"])
        self.assertEqual(2,rows["web"]["commands_notes"])
        self.assertIn("counts",rows["web"])
        result=api.rename(["scan"],"scanning",True)
        self.assertEqual(1,result["commands_notes"])
        self.assertEqual("scanning",api.set_color("scanning","#101010")["tag"])
        self.assertEqual(1,len(api.of("command",[self.fx.command])))
if __name__=="__main__":unittest.main()
