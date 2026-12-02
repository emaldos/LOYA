import hashlib,json,os,shutil,sys,tempfile,unittest,zipfile
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from Cores import common_db,doc_store
from Cores.Services import tags_service
from Cores.Services import work_export as we
from Cores.Services import work_import as wi
from Cores.Services.profiles import shards
from test_work_import import _Install,_seed_source,build_work_zip,build_legacy_zip
STAMP="2026-12-01T10:00:00+00:00"
def _seed_project(con):
    cur=con.execute("INSERT INTO Projects(uid,workspace_id,name,status,created_at,updated_at) VALUES('pj_0123456789abcdef','default','ACME','active',?,?)",(STAMP,STAMP))
    project_id=cur.lastrowid
    con.execute("INSERT INTO ProjectTime(project_id,started_at,ended_at,seconds,source,created_at) VALUES(?,?,?,3600,'manual',?)",(project_id,STAMP,STAMP,STAMP))
    con.execute("INSERT INTO ProjectElementValues(project_id,element_key,element_name,value,secret,updated_at) VALUES(?,'user_agent','User_Agent','LOYA-Agent',0,?)",(project_id,STAMP))
    con.execute("INSERT INTO ProjectTaskTemplates(uid,name,data,created_at,updated_at) VALUES('tt_1','My checklist','[]',?,?)",(STAMP,STAMP))
    con.execute("INSERT INTO ScopeRules(owner_kind,owner_ref,mode,type,value,created_at) VALUES('project','pj_0123456789abcdef','include','cidr','192.0.2.0/24',?)",(STAMP,))
    con.execute("INSERT INTO ScopeRules(owner_kind,owner_ref,mode,type,value,created_at) VALUES('project','pj_other','include','cidr','198.51.100.0/24',?)",(STAMP,))
    tag=con.execute("INSERT INTO Tags(key,label,color,created_at,updated_at) VALUES('client','Client','#00aa00',?,?)",(STAMP,STAMP)).lastrowid
    con.execute("INSERT INTO TagLinks(tag_id,kind,ref,workspace_id,linked_at) VALUES(?,'project','pj_0123456789abcdef','default',?)",(tag,STAMP))
class WaveBImportTest(unittest.TestCase):
    def setUp(self):
        self.out=tempfile.mkdtemp(prefix="loya_wib_")
        self.src=_Install()
        self.docs=_seed_source(self.src.dir)
        with common_db.connection() as con:_seed_project(con)
        self.work=build_work_zip(os.path.join(self.out,"work.zip"),self.src.dir,self.docs)
        self.src_dir=self.src.dir
        self.legacy=self._sharded_legacy()
        self.src.stop()
        self.dst=_Install()
    def tearDown(self):
        common_db.set_locked(False)
        self.dst.stop();shutil.rmtree(self.out,ignore_errors=True)
    def _sharded_legacy(self):
        rows=[{"id":"t9","name":"dc01"},{"id":"t10","name":"web02"}]
        texts={row["id"]:json.dumps(row,separators=(",",":")) for row in rows}
        manifest={"format":shards.FORMAT,"version":1,"generation":1,"order":[row["id"] for row in rows],"shards":{key:{"doc":"targets/%s.1-abcdef.json"%key,"sha256":hashlib.sha256(text.encode("utf-8")).hexdigest(),"bytes":len(text),"revision":1} for key,text in texts.items()}}
        folder=os.path.join(self.src_dir,"Profiles","p2")
        with open(os.path.join(folder,"Targets.json"),"w",encoding="utf-8") as handle:json.dump(manifest,handle)
        os.makedirs(os.path.join(folder,"targets"),exist_ok=True)
        for key,text in texts.items():
            with open(os.path.join(folder,"targets","%s.1-abcdef.json"%key),"w",encoding="utf-8") as handle:handle.write(text)
        return build_legacy_zip(os.path.join(self.out,"legacy.zip"),self.src_dir)
    def rows(self,sql,*args):
        with common_db.connection() as con:return con.execute(sql,args).fetchall()
    def test_classification_of_the_wave_b_stores(self):
        for table in ("ProjectTaskTemplates","ProjectTime","ProjectElementValues","ScopeRules","ScopeWindows","ScopeSettings","ScopeOverrides","Tags","TagLinks"):self.assertIn(table,we.CONTENT_TABLES)
        for table in ("LootChecks","ProfileStoreBackups","RunSchedules","RunScheduleLog","SyncSpaces","SyncPeers","SyncRecords","SyncConflicts"):self.assertEqual(we.MACHINE,we.CLASSIFICATION["db:"+table]["class"])
        self.assertEqual(we.REBUILDABLE,we.classify("Profiles/p2/targets/t9.1-abcdef.json")["class"])
        self.assertEqual("targets",we.classify("Profiles/p2/Targets.json")["kind"])
        self.assertEqual("projects",we.classify("graph_layouts.json")["kind"])
        self.assertIsNone(we.classify("Profiles/p2/x/targets/t9.json"))
    def test_merge_brings_project_time_values_scope_templates_and_tags(self):
        res=wi.apply(self.work,"merge")
        project_id=self.rows("SELECT id FROM Projects WHERE uid='pj_0123456789abcdef'")[0][0]
        self.assertEqual([(project_id,3600)],self.rows("SELECT project_id,seconds FROM ProjectTime"))
        self.assertEqual([(project_id,"LOYA-Agent")],self.rows("SELECT project_id,value FROM ProjectElementValues"))
        self.assertEqual([("My checklist",)],self.rows("SELECT name FROM ProjectTaskTemplates"))
        self.assertEqual([("192.0.2.0/24",)],self.rows("SELECT value FROM ScopeRules"))
        self.assertEqual({"pj_0123456789abcdef":["Client"]},tags_service.tags_of("project",["pj_0123456789abcdef"],tags_service.ALL_WORKSPACES))
        self.assertEqual("#00aa00",tags_service.colors().get("client"))
        self.assertEqual(1,res["added"].get("tags"))
        wi.apply(self.work,"merge")
        self.assertEqual(1,len(self.rows("SELECT 1 FROM ProjectTaskTemplates")))
    def test_old_zip_with_a_split_workspace_imports_the_assembled_profiles(self):
        wi.apply(self.legacy,"merge")
        rows=doc_store.read_json(os.path.join(self.dst.dir,"Profiles","p2","Targets.json"),[])
        self.assertEqual(["dc01","web02"],[row["name"] for row in rows])
if __name__=="__main__":unittest.main()
