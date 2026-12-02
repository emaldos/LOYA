import json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from test_graph_service import Base,SECRET_ONE,SECRET_TWO
from Cores.Bridge import mcp_graph_tools as tools
from Cores.Bridge import mcp_project_tools
from Cores.Services import ai_service as ai
class FakeServer:
    def __init__(self):self.tools={}
    def tool(self,description=""):
        def wrap(function):
            self.tools[function.__name__]=(function,description)
            return function
        return wrap
class Recorder:
    def __init__(self):self.calls=[]
    def __call__(self,name,arguments,force_ask=False,shown=()):self.calls.append((name,dict(arguments),force_ask))
class GraphToolTests(Base):
    def setUp(self):
        super().setUp()
        self.seed()
        self.server=FakeServer();self.check=Recorder()
        tools.register(self.server,self.check)
        self.graph_paths=self.server.tools["graph_paths"][0]
    def test_listed_under_targets_read(self):
        self.assertEqual("targets_read",ai.permission_key("graph_paths"))
        self.assertEqual(["graph_paths"],tools.all_tool_names())
        self.assertIn("never their values",self.server.tools["graph_paths"][1])
    def test_paths_without_secrets(self):
        with mock.patch.object(tools,"loot_decision",return_value="allow"):
            result=self.graph_paths(start="owned",end="ws01")
        self.assertEqual([("graph_paths",False)],[(name,force) for name,_arguments,force in self.check.calls])
        self.assertTrue(result["reachable"])
        steps=result["paths"][0]["steps"]
        self.assertEqual([self.svc,self.svc],[step["loot_id"] for step in steps])
        self.assertEqual("svc works on ws01 (winrm 5985)",steps[1]["text"])
        text=json.dumps(result)
        for secret in (SECRET_ONE,SECRET_TWO):self.assertNotIn(secret,text)
    def test_loot_read_deny_refuses_and_ask_forces_the_card(self):
        with mock.patch.object(tools,"loot_decision",return_value="deny"):
            with self.assertRaises(ValueError) as caught:self.graph_paths(start="owned",end="ws01")
        self.assertIn("Loot > Read",str(caught.exception))
        self.check.calls.clear()
        with mock.patch.object(tools,"loot_decision",return_value="ask"):self.graph_paths(start="owned",end="ws01")
        self.assertEqual([False,True],[force for _name,_arguments,force in self.check.calls])
    def test_loot_decision_follows_a_loot_read_permission(self):
        tools.loot_decision()
        if "loot_read" in ai.PERMISSION_TOOL_MAP:self.assertEqual("loot_read",(ai._ENTITY_ACTIONS.get("Loot") or {}).get("Read"))
        with mock.patch.dict(ai._ENTITY_ACTIONS,{"Loot":{"Read":"loot_read_test"}}),mock.patch.dict(ai.PERMISSION_TOOL_MAP,{"loot_read_test":["loot_test_tool"]}),mock.patch.object(ai,"tool_decision",side_effect=lambda name:"deny" if name=="loot_test_tool" else "allow"):
            self.assertEqual("deny",tools.loot_decision())
        with mock.patch.dict(ai._ENTITY_ACTIONS,{"Loot":{}}):self.assertEqual("allow",tools.loot_decision())
    def test_project_scope(self):
        from Cores.Services.projects import store
        project=store.create({"name":"Web","target_ids":["t_web"]})
        with mock.patch.object(tools,"loot_decision",return_value="allow"),mock.patch.object(mcp_project_tools,"active_project",return_value={"uid":project["uid"],"id":project["id"]}) as active:
            result=self.graph_paths(start="loot:%d"%self.admin,end="10.0.0.20",project_id=project["id"])
        active.assert_called_once()
        self.assertFalse(result["reachable"])
        with mock.patch.object(tools,"loot_decision",return_value="allow"):
            with self.assertRaises(ValueError):self.graph_paths(start="owned",end="203.0.113.50")
if __name__=="__main__":unittest.main()
