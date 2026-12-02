import json,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services import ai_service as ai
from Cores.Services import tags_service as tags
from Cores.Services import loot_service
from Cores.Services import targets_service
from Cores.Bridge import mcp_tag_tools as tools
def tearDownModule():
    import os
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"Cores","Bridge","mcp_server.py"),encoding="utf-8") as handle:registered="mcp_tag_tools" in handle.read()
    if registered:return
    for key in ("tags_read","tags_edit"):
        listed=ai.PERMISSION_TOOL_MAP.get(key) or []
        for tool in ("tags_items","tags_set"):
            if tool in listed:listed.remove(tool)
class FakeServer:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=function
            return function
        return wrap
class TagsMcpTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        with common_db.connection(common_db.db_path(),timeout=5) as con:
            common_db.ensure_schema(con)
            cur=con.cursor()
            cur.execute("INSERT INTO Notes(note_name,group_name,tags,content,created_at,updated_at) VALUES('Recon','G','web','<p>x</p>','2026-01-01','2026-01-01')")
            self.note=str(cur.lastrowid)
            cur.execute("INSERT INTO Playbooks(name,created_at,updated_at) VALUES('Sweep','2026-01-01','2026-01-01')")
            self.chain=str(cur.lastrowid)
        ok,message,row=targets_service.Store().create_profile_target("ACME","host")
        self.assertTrue(ok,message)
        self.loot=str(loot_service.add({"kind":"password","username":"svc_backup","secret":"Sup3r-Secret-Value-99","target_id":row["id"]})["item"]["id"])
        tags.set_tags("loot",self.loot,["web"])
        tags.set_tags("chain",self.chain,["web"])
        self.allowed=set(tools.READ_TOOLS.values())
        self.checked=[]
        self.server=FakeServer()
        tools.register(self.server,lambda name,args=None,**keywords:self.checked.append((name,args)))
        self.patch=mock.patch.object(tools._ai,"tool_decision",lambda name:"allow" if name in self.allowed else "deny")
        self.patch.start()
    def tearDown(self):
        self.patch.stop()
        self.iso.stop()
    def test_permissions_registered_once(self):
        tools.register_permissions()
        self.assertEqual(1,ai.PERMISSION_TOOL_MAP["tags_read"].count("tags_items"))
        self.assertIn("tags_list",ai.PERMISSION_TOOL_MAP["tags_read"])
        self.assertIn("tags_set",ai.PERMISSION_TOOL_MAP["tags_edit"])
        self.assertEqual("tags_read",ai.permission_key("tags_items"))
        self.assertEqual("tags_edit",ai.permission_key("tags_set"))
    def test_items_leave_out_kinds_the_ai_cannot_read(self):
        result=self.server.tools["tags_items"]("web")
        self.assertEqual({"note","chain","loot"},{row["kind"] for row in result["items"]})
        self.assertNotIn("Sup3r-Secret",json.dumps(result))
        self.assertNotIn("open",result["items"][0])
        self.allowed.discard("loot_list")
        result=self.server.tools["tags_items"]("web")
        self.assertNotIn("loot",{row["kind"] for row in result["items"]})
        with self.assertRaises(ValueError):self.server.tools["tags_items"]("web",["loot"])
        self.assertEqual("tags_items",self.checked[-1][0])
    def test_list_counts_only_visible_kinds(self):
        self.allowed.discard("loot_list");self.allowed.discard("chains_list")
        tags.set_tags("loot",self.loot,["creds-only"])
        result=self.server.tools["tags_list"]()
        rows={row["tag"]:row for row in result["tags"]}
        self.assertNotIn("creds-only",rows)
        self.assertEqual({"note":1},rows["web"]["counts"])
    def test_set_needs_the_kind_and_an_existing_item(self):
        result=self.server.tools["tags_set"]("chain",self.chain,["web","sweep"])
        self.assertEqual(["web","sweep"],result["tags"])
        self.assertEqual(("tags_set",{"kind":"chain","ref":self.chain,"tags":["web","sweep"]}),self.checked[-1])
        with self.assertRaises(ValueError):self.server.tools["tags_set"]("chain","999",["x"])
        self.allowed.discard("chains_list")
        with self.assertRaises(ValueError):self.server.tools["tags_set"]("chain",self.chain,["x"])
if __name__=="__main__":unittest.main()
