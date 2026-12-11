import unittest
from unittest import mock
from _osint_fixture import OsintCase
from Cores.Bridge.osint_api import OsintAPI
from Cores.Services import loot_checks,loot_service
from Cores.Services.osint import graph,merged,view
from Cores.Services.profiles import ingest
class MergedGraphTests(OsintCase):
    def setUp(self):
        super().setUp()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"],"company.company_name":"Example Corp"},"records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"]}}],"domains":[{"match":{"domain_name":"example.com"},"fields":{"domain_name":"example.com"}}],"hosts":[{"match":{"host_name":"192.0.2.10"},"fields":{"host_name":"192.0.2.10","ipv4_addresses":["192.0.2.10"],"hostnames":["web.example.com"]}},{"match":{"host_name":"192.0.2.11"},"fields":{"host_name":"192.0.2.11","ipv4_addresses":["192.0.2.11"]}}]}})
        self.alice=loot_service.add({"kind":"password","username":"alice","secret":"Corp-Pass-2026","target_id":self.target_id,"source":"secretsdump"})["item"]["id"]
        loot_checks.add_check({"loot_id":self.alice,"host":"192.0.2.10","service":"smb","port":445,"result":"admin"})
        loot_checks.add_check({"loot_id":self.alice,"host":"198.51.100.7","service":"ssh","port":22,"result":"success"})
        self.projection=view.project(self.row())
    def ref(self,type_name,label):return next(ref for ref,entity in self.projection.entities.items() if entity["type"]==type_name and entity["label"]==label)
    def build(self,options=None):return merged.target_graph(self.workspace_id,self.row(),options)
    def test_hosts_and_domains_present_in_both_appear_once(self):
        out=self.build({"reveal":True})
        ids=[node["id"] for node in out["nodes"]]
        self.assertEqual(len(ids),len(set(ids)))
        labels=[node["label"] for node in out["nodes"] if node["type"]=="host"]
        self.assertEqual(1,labels.count("192.0.2.10"));self.assertEqual(1,labels.count("192.0.2.11"))
        self.assertEqual(1,[node["label"] for node in out["nodes"] if node["type"]=="domain"].count("example.com"))
        host=next(node for node in out["nodes"] if node["id"]==self.ref("host","192.0.2.10"))
        self.assertEqual("both",host["origin"]);self.assertTrue(host["detail"]["owned"])
        self.assertIn(host["id"],out["owned"])
        self.assertGreaterEqual(out["parts"]["shared"],3)
        self.assertEqual(out["total_nodes"],len(out["nodes"]));self.assertFalse(out["truncated"])
    def test_loot_joins_with_clear_link_types(self):
        out=self.build({"reveal":True})
        credential=next(node for node in out["nodes"] if node["type"]=="credential")
        self.assertEqual("loot:%d"%self.alice,credential["id"]);self.assertEqual("host",credential["origin"]);self.assertEqual("alice",credential["label"])
        host=self.ref("host","192.0.2.10")
        works=[edge for edge in out["edges"] if edge["from"]==credential["id"] and edge["to"]==host]
        self.assertEqual([("works_on","host","works on as admin")],[(edge["relation"],edge["origin"],edge["label"]) for edge in works])
        self.assertTrue(works[0]["admin"]);self.assertIn("smb",works[0]["note"])
        foreign=[node for node in out["nodes"] if node["id"].startswith("hg:h:")]
        self.assertEqual(["198.51.100.7"],[node["label"] for node in foreign])
        self.assertTrue(all(edge["label"] and edge["origin"] in ("structural","stored","derived","host") for edge in out["edges"]))
        known={node["id"] for node in out["nodes"]}
        self.assertTrue(all(edge["from"] in known and edge["to"] in known for edge in out["edges"]))
        self.assertEqual(out["counts"]["credential"],1)
        self.assertNotIn("secret",repr(out).lower().replace("secretsdump",""));self.assertNotIn("Corp-Pass-2026",repr(out))
    def test_personal_labels_are_masked_unless_revealed(self):
        masked=self.build()
        self.assertTrue(masked["masked"])
        person=next(node for node in masked["nodes"] if node["type"]=="person")
        self.assertEqual("J. E.",person["label"]);self.assertTrue(person["masked"])
        self.assertEqual("j***@example.com",next(node for node in masked["nodes"] if node["type"]=="email")["label"])
        self.assertEqual("a***",next(node for node in masked["nodes"] if node["type"]=="credential")["label"])
        self.assertNotIn("Jane Example",repr(masked["nodes"]));self.assertNotIn("alice",repr(masked["nodes"]))
        shown=self.build({"reveal":True})
        self.assertFalse(shown["masked"])
        self.assertEqual("Jane Example",next(node for node in shown["nodes"] if node["type"]=="person")["label"])
        self.assertEqual("192.0.2.10",next(node for node in masked["nodes"] if node["id"]==self.ref("host","192.0.2.10"))["label"])
    def test_caps_and_options(self):
        small=self.build({"max_nodes":3})
        self.assertEqual(3,len(small["nodes"]));self.assertTrue(small["truncated"])
        self.assertEqual(self.projection.root,small["nodes"][0]["id"])
        self.assertGreater(small["total_nodes"],3)
        known={node["id"] for node in small["nodes"]}
        self.assertTrue(all(edge["from"] in known and edge["to"] in known for edge in small["edges"]))
        self.assertFalse(any(edge["origin"]=="derived" for edge in self.build({"include_derived":False})["edges"]))
        self.assertEqual(graph.NODES_HARD_MAX,merged.clean_options({"max_nodes":10**9})["max_nodes"])
        for bad in ({"colour":"red"},{"max_nodes":"many"},{"max_nodes":True}):
            with self.assertRaises(ValueError):self.build(bad)
    def test_services_join_their_host_and_follow_the_option(self):
        host_ref=self.ref("host","192.0.2.10");record_id=host_ref.split(":")[-1]
        calls=[]
        def fake(workspace_id,target_id,services):
            calls.append(services)
            nodes=[{"id":"h:ip:192.0.2.10","kind":"host","label":"192.0.2.10","ips":["192.0.2.10"],"names":[],"ref":{"kind":"record","target_id":target_id,"section":"hosts","record_id":record_id},"service_count":1}]
            edges=[]
            if services:
                nodes.append({"id":"s:ip:192.0.2.10:443/tcp","kind":"service","label":"443/tcp https","sub":"nginx 1.24","host":"h:ip:192.0.2.10","port":443,"protocol":"tcp","status":"open","stale":False})
                edges.append({"id":"has_service|h|s","source":"h:ip:192.0.2.10","target":"s:ip:192.0.2.10:443/tcp","kind":"has_service"})
                edges.append({"id":"x","source":"h:ip:192.0.2.10","target":"s:gone","kind":"has_service"})
                edges.append({"id":"y","source":"h:ip:192.0.2.10","target":"s:ip:192.0.2.10:443/tcp","kind":"made_up"})
            return {"nodes":nodes,"edges":edges,"owned":[]},""
        with mock.patch.object(merged,"_host_view",fake):
            with_services=self.build({"reveal":True});without=self.build({"services":False})
        self.assertEqual([True,False],calls)
        services=[node for node in with_services["nodes"] if node["type"]=="service"]
        self.assertEqual([("443/tcp https","host",443)],[(node["label"],node["origin"],node["detail"]["port"]) for node in services])
        self.assertEqual([("runs_service",host_ref,services[0]["id"],"runs")],[(edge["relation"],edge["from"],edge["to"],edge["label"]) for edge in with_services["edges"] if edge["origin"]=="host"])
        self.assertFalse(any(node["type"]=="service" for node in without["nodes"]))
        self.assertFalse(any(node["type"]=="service" for node in self.build({"services":False})["nodes"]))
    def test_a_missing_workspace_keeps_the_osint_part(self):
        def broken(scope):raise ValueError("That workspace does not exist.")
        from Cores.Services import graph_service
        with mock.patch.object(graph_service,"build",broken):out=self.build()
        self.assertEqual("That workspace does not exist.",out["warning"])
        self.assertEqual(len(self.projection.entities),len(out["nodes"]))
    def test_pins_are_saved_for_host_data_nodes_and_nothing_else(self):
        out=self.build({"reveal":True})
        foreign=next(node["id"] for node in out["nodes"] if node["id"].startswith("hg:h:"))
        saved=graph.layout_save(self.workspace_id,self.target_id,{foreign:[10,20],"loot:%d"%self.alice:[1,2],"hg:h:../../x":[1,1],"hg:h:ABCDEF012345":[1,1],"hg:hh:0123456789ab":[1,1],"hg:h:0123456789abc":[1,1],"x"*500:[1,1]})
        self.assertEqual({foreign:[10.0,20.0],"loot:%d"%self.alice:[1.0,2.0]},saved["pins"])
        self.assertEqual(saved["pins"],self.build()["layout"]["pins"])
        self.assertTrue(graph.pin_ref("hg:s:0123456789ab"));self.assertFalse(graph.pin_ref(None));self.assertFalse(graph.pin_ref("hg:s:0123456789ab\n"))
    def test_subgraph_and_paths_for_the_tools(self):
        whole=self.build({"reveal":True})
        credential="loot:%d"%self.alice;host=self.ref("host","192.0.2.10")
        near=merged.subgraph(whole,credential,1)
        self.assertEqual(credential,near["nodes"][0]["id"]);self.assertIn(host,{node["id"] for node in near["nodes"]})
        self.assertNotIn(self.ref("person","Jane Example"),{node["id"] for node in near["nodes"]})
        self.assertTrue(merged.subgraph(whole,"",2,None,2)["truncated"])
        with self.assertRaises(ValueError):merged.subgraph(whole,"rec:hosts:r_000000000000")
        found=merged.paths(self.workspace_id,self.row(),credential,self.projection.root,4)
        self.assertEqual("found",found["status"]);self.assertEqual(credential,found["paths"][0]["refs"][0]);self.assertEqual(self.projection.root,found["paths"][0]["refs"][-1])
        self.assertEqual(found["hops"],len(found["paths"][0]["edges"]))
        self.assertEqual("no_match",merged.paths(self.workspace_id,self.row(),credential,self.projection.root,4,["has_email"])["status"])
        for hops in (0,7,"x",True):
            with self.assertRaises(ValueError):merged.paths(self.workspace_id,self.row(),credential,host,hops)
    def test_bridge_method_validates_the_target(self):
        out=OsintAPI().target_graph(self.target_id,{"reveal":False})
        self.assertEqual(self.projection.root,out["root"]);self.assertIn("layout",out)
        with self.assertRaises(ValueError):OsintAPI().target_graph("../x",{})
        with self.assertRaises(ValueError):OsintAPI().target_graph(self.target_id,{"nope":1})
if __name__=="__main__":unittest.main()
