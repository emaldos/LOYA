import importlib,json,sys,unittest
from datetime import datetime,timezone
from _loot_fixture import LootCase,SECRET_ALICE,SECRET_HASH
from Cores.Services import ai_service as ai
from Cores.Services import loot_checks as checks
from Cores.Services import loot_service as loot
from Cores.Bridge import loot_api
class MatrixTests(LootCase):
    def setUp(self):
        super().setUp()
        checks.record_many(self.workspace,[
            {"loot_id":self.alice,"host":"192.0.2.5","service":"smb","port":445,"result":"admin","checked_at":"2026-12-01T10:00:00Z"},
            {"loot_id":self.alice,"host":"192.0.2.5","service":"ssh","port":22,"result":"fail","checked_at":"2026-12-02T10:00:00Z","note":"tried "+SECRET_ALICE},
            {"loot_id":self.alice,"host":"192.0.2.10","service":"winrm","port":5985,"result":"success"},
            {"loot_id":self.alice,"host":"198.51.100.7","service":"smb","port":445,"result":"locked"},
            {"loot_id":self.admin,"host":"192.0.2.10","service":"smb","port":445,"result":"fail"},
        ],"netexec")
    def test_grouping_and_cells(self):
        data=checks.matrix(self.workspace)
        self.assertEqual([self.dc,self.web,""],[group["target_id"] for group in data["groups"]])
        self.assertEqual("Not matched to a profile",data["groups"][-1]["label"])
        self.assertEqual(["192.0.2.5","192.0.2.10","198.51.100.7"],[column["host"] for column in data["columns"]])
        cell=data["cells"]["%d:192.0.2.5"%self.alice]
        self.assertEqual(("admin",True,2),(cell["result"],cell["admin"],cell["count"]))
        self.assertEqual("2026-12-02T10:00:00+00:00",cell["checked_at"])
        alice=next(row for row in data["rows"] if row["loot_id"]==self.alice)
        self.assertEqual((2,3,1,True),(alice["success_hosts"],alice["checked_hosts"],alice["admin_hosts"],alice["reused"]))
        self.assertEqual({self.alice,self.admin,self.bob},{row["loot_id"] for row in data["rows"]})
        self.assertEqual(["smb","ssh","winrm"],data["services"])
        self.assertEqual(1,data["totals"]["reused"])
    def test_split_per_service(self):
        data=checks.matrix(self.workspace,split_service=True)
        keys=[column["key"] for column in data["columns"]]
        self.assertIn("192.0.2.5|smb|445",keys);self.assertIn("192.0.2.5|ssh|22",keys)
        self.assertEqual("fail",data["cells"]["%d:192.0.2.5|ssh|22"%self.alice]["result"])
    def test_filters(self):
        by_profile=checks.matrix(self.workspace,[self.web])
        self.assertEqual(["192.0.2.10"],[column["host"] for column in by_profile["columns"]])
        self.assertEqual({self.alice,self.admin},{row["loot_id"] for row in by_profile["rows"]})
        by_dc=checks.matrix(self.workspace,[self.dc])
        self.assertEqual({self.alice},{row["loot_id"] for row in by_dc["rows"]})
        by_service=checks.matrix(self.workspace,service="winrm")
        self.assertEqual(["192.0.2.10"],[column["host"] for column in by_service["columns"]])
        successes=checks.matrix(self.workspace,successes_only=True)
        self.assertEqual({self.alice},{row["loot_id"] for row in successes["rows"]})
        self.assertNotIn("198.51.100.7",[column["host"] for column in successes["columns"]])
        reused=checks.matrix(self.workspace,reused_only=True)
        self.assertEqual([self.alice],[row["loot_id"] for row in reused["rows"]])
        with self.assertRaises(ValueError):checks.matrix(self.workspace,service="smb;x")
    def test_focus_on_one_target(self):
        own=loot.add({"target_id":self.web,"kind":"password","username":"webadmin","secret":"Web-Only-Secret-1"})["item"]["id"]
        checks.record_many(self.workspace,[{"loot_id":own,"host":"192.0.2.5","service":"smb","port":445,"result":"success"}],"manual")
        focused=checks.matrix(self.workspace,focus_target_id=self.web)
        self.assertEqual({"192.0.2.10","192.0.2.5"},{column["host"] for column in focused["columns"]})
        self.assertIn(own,{row["loot_id"] for row in focused["rows"]})
        self.assertIn("%d:192.0.2.5"%own,focused["cells"])
        foreign=[row["loot_id"] for row in focused["rows"] if row["target_id"]!=self.web]
        for loot_id in foreign:
            self.assertEqual({"192.0.2.10"},{cell["column"] for cell in focused["cells"].values() if cell["loot_id"]==loot_id})
        self.assertNotIn("198.51.100.7",{column["host"] for column in focused["columns"]})
        untested=loot.add({"target_id":self.web,"kind":"password","username":"fresh","secret":"Fresh-Secret-22"})["item"]["id"]
        self.assertIn(untested,{row["loot_id"] for row in checks.matrix(self.workspace,focus_target_id=self.web)["rows"]})
        self.assertNotIn(untested,{row["loot_id"] for row in checks.matrix(self.workspace,focus_target_id=self.web,successes_only=True)["rows"]})
        through_bridge=loot_api.LootAPI().matrix({"focus_target_id":self.web})
        self.assertEqual({row["loot_id"] for row in checks.matrix(self.workspace,focus_target_id=self.web)["rows"]},{row["loot_id"] for row in through_bridge["rows"]})
        self.assertEqual(len(checks.matrix(self.workspace)["rows"]),len(checks.matrix(self.workspace,focus_target_id="")["rows"]))
    def test_project_filter(self):
        stamp=datetime.now(timezone.utc).isoformat()
        with self.db() as con:
            con.execute("INSERT INTO Projects(uid,workspace_id,name,client,code,status,color,start_date,end_date,default_target_id,default_report_uid,scope_note,description,contacts,revision,created_at,updated_at) VALUES('pj_00000000000000aa',?,'Acme','','','active','blue','','','','','','','[]',1,?,?)",(self.workspace,stamp,stamp))
            project_id=con.execute("SELECT id FROM Projects WHERE uid='pj_00000000000000aa'").fetchone()[0]
            con.execute("INSERT INTO ProjectLinks(project_id,kind,ref,label,position,linked_at,linked_by) VALUES(?,?,?,'',0,?,'user')",(project_id,"target",self.web,stamp))
            con.commit()
        data=checks.matrix("",None,"pj_00000000000000aa")
        self.assertEqual(["192.0.2.10"],[column["host"] for column in data["columns"]])
        self.assertEqual(["192.0.2.10"],[column["host"] for column in checks.matrix(self.workspace,None,str(project_id))["columns"]])
        with self.assertRaises(ValueError):checks.matrix(self.workspace,None,"pj_00000000000000ff")
    def test_no_secret_in_payloads(self):
        for data in (checks.matrix(self.workspace),checks.matrix(self.workspace,split_service=True),loot_api.LootAPI().matrix({"successes_only":True})):
            text=json.dumps(data)
            self.assertNotIn(SECRET_ALICE,text);self.assertNotIn(SECRET_HASH,text)
            self.assertNotIn("secret\"",text.replace("has_secret\"","").replace("secret_length\"",""))
        note=checks.matrix(self.workspace)["cells"]["%d:192.0.2.5"%self.alice]["checks"]
        self.assertIn("tried [hidden]",[check["note"] for check in note])
    def test_reuse_callout_in_report(self):
        from Cores.Services import reports_service as reports
        report=reports.create_report({"title":"Acme external"})
        result=checks.reuse_to_report(report["id"],[self.alice,self.admin,self.bob])
        self.assertEqual(1,result["count"])
        sections=reports.get_report(report["id"])["sections"]
        content=next(section["content"] for section in sections if section["id"]==result["section_id"])
        self.assertIn("Credential reuse",content);self.assertIn("alice",content);self.assertIn("192.0.2.10 (web01)",content);self.assertIn("winrm/5985",content);self.assertIn("Yes: 192.0.2.5 (dc01)",content)
        self.assertNotIn(SECRET_ALICE,content);self.assertNotIn("Administrator",content)
        with self.assertRaises(ValueError):checks.reuse_to_report(report["id"],[self.bob])
    def test_bridge_check_methods(self):
        api=loot_api.LootAPI()
        saved=api.check_add({"loot_id":self.bob,"host":"192.0.2.5","service":"ldap","result":"success"})
        self.assertEqual("manual",saved["source"])
        self.assertEqual("expired",api.check_update(saved["id"],{"result":"expired"})["result"])
        marked=api.check_mark([{"loot_id":self.bob,"host":"192.0.2.10"},{"loot_id":self.admin,"host":"192.0.2.5"}],"fail",{"service":"smb","port":"445"})
        self.assertEqual(2,marked["added"])
        with self.assertRaises(ValueError):api.check_mark([{"loot_id":self.bob,"host":"192.0.2.10"}],"nope")
        self.assertEqual(2,len(api.checks(self.bob)))
        self.assertEqual(("fail","smb",445),next((row["result"],row["service"],row["port"]) for row in api.checks(self.admin) if row["host"]=="192.0.2.5"))
        self.assertTrue(api.check_delete(saved["id"]))
        self.assertEqual(1,len(api.checks(self.bob)))
class FakeServer:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=function
            return function
        return wrap
class McpTests(LootCase):
    def setUp(self):
        super().setUp()
        self.preexisting="loot_read" in ai.PERMISSION_TOOL_MAP or "Cores.Bridge.mcp_loot_reuse_tools" in sys.modules
        self.module=importlib.import_module("Cores.Bridge.mcp_loot_reuse_tools")
        self.module.register_permissions()
        self.calls=[]
        self.server=FakeServer()
        self.module.register(self.server,lambda name,arguments,**keywords:self.calls.append((name,arguments)))
        checks.record_many(self.workspace,[{"loot_id":self.alice,"host":"192.0.2.5","service":"smb","port":445,"result":"admin"},{"loot_id":self.alice,"host":"192.0.2.10","service":"winrm","result":"success","note":SECRET_ALICE}],"netexec")
    def tearDown(self):
        if not self.preexisting:
            for key in ("loot_read","loot_add"):
                ai.PERMISSION_TOOL_MAP.pop(key,None);ai.PERMISSION_LABELS.pop(key,None);ai._DEFAULT_LEVELS.pop(key,None)
            ai._ENTITY_ACTIONS.pop("Loot",None)
            sys.modules.pop("Cores.Bridge.mcp_loot_reuse_tools",None)
        super().tearDown()
    def test_permissions_are_loot_read_and_add(self):
        self.assertEqual(("Loot","Read"),ai.PERMISSION_LABELS["loot_read"]);self.assertEqual(("Loot","Add"),ai.PERMISSION_LABELS["loot_add"])
        self.assertEqual("loot_read",ai.permission_key("loot_reuse_matrix"));self.assertEqual("loot_add",ai.permission_key("loot_check_add"))
        self.assertEqual(sorted(self.module.all_tool_names()),sorted(self.server.tools))
    def test_matrix_tool_never_returns_secrets(self):
        out=self.server.tools["loot_reuse_matrix"]()
        self.assertEqual("loot_reuse_matrix",self.calls[0][0])
        text=json.dumps(out)
        self.assertNotIn(SECRET_ALICE,text);self.assertNotIn(SECRET_HASH,text);self.assertNotIn("note",text)
        alice=next(row for row in out["rows"] if row["loot_id"]==self.alice)
        self.assertTrue(alice["reused"]);self.assertEqual("alice",alice["user"])
        self.assertEqual({("192.0.2.5","admin"),("192.0.2.10","success")},{(cell["host"],cell["result"]) for cell in out["cells"]})
        self.assertEqual(["192.0.2.10"],[cell["host"] for cell in self.server.tools["loot_reuse_matrix"](target_id=self.web)["cells"]])
    def test_check_add_tool(self):
        out=self.server.tools["loot_check_add"](loot_id=self.admin,host="192.0.2.20",service="smb",port=445,result="admin")
        self.assertEqual(("loot_check_add","192.0.2.20"),(self.calls[-1][0],self.calls[-1][1]["host"]))
        self.assertEqual(("admin",True,"dc01"),(out["result"],out["admin"],out["profile"]))
        self.assertEqual("Added by the AI assistant",checks.checks_of(self.admin)[0]["note"])
        with self.assertRaises(ValueError):self.server.tools["loot_check_add"](loot_id=self.admin,host="192.0.2.20",result="pwned")
        with self.assertRaises(ValueError):self.server.tools["loot_check_add"](loot_id=424242,host="192.0.2.20")
if __name__=="__main__":unittest.main()
