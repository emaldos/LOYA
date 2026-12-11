import unittest
from _osint_fixture import OsintCase
from Cores.Services.osint import graph,links,view
from Cores.Services.profiles import ingest
class GraphTests(OsintCase):
    def setUp(self):
        super().setUp()
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"],"company.company_name":"Example Corp"},"records":{"employees":[{"match":{"full_name":"Jane Example"},"fields":{"full_name":"Jane Example","job_title":"IT Manager","work_emails":["jane@example.com"],"work_account_names":["jexample"]}}],"domains":[{"match":{"domain_name":"example.com"},"fields":{"domain_name":"example.com","subdomains":["vpn.example.com"]}}],"hosts":[{"match":{"hostnames":"vpn.example.com"},"fields":{"host_name":"vpn","hostnames":["vpn.example.com"],"ipv4_addresses":["192.0.2.10"]}}],"asns":[{"match":{"asn":"AS64500"},"fields":{"asn":"AS64500","holder":"Example Networks","ranges":["192.0.2.0/24"]}}],"documents":[{"match":{"title":"report.pdf"},"fields":{"title":"report.pdf","authors":["Jane Example"]}}]}})
        ingest.commit(self.store(),self.target_id,{"source":"sherlock","records":{"social_accounts":[{"match":{"account_name":"jexample on GitHub"},"fields":{"account_name":"jexample on GitHub","platform":"GitHub","handle":"jexample"}}]}})
        self.projection=view.project(self.row())
    def ref(self,type_name,label):return next(ref for ref,entity in self.projection.entities.items() if entity["type"]==type_name and entity["label"]==label)
    def test_entities_and_structural_links(self):
        types={entity["type"] for entity in self.projection.entities.values()}
        self.assertTrue({"organization","person","email","username","account","domain","host","asn","document"}<=types)
        person=self.ref("person","Jane Example")
        entity=self.projection.entities[person]
        self.assertEqual("IT Manager",entity["fields"]["job_title"])
        self.assertEqual(["manual"],entity["sources"])
        structural={(link["from"],link["relation"],link["to"]) for link in self.projection.links}
        self.assertIn((person,"works_for",self.projection.root),structural)
        self.assertIn((person,"has_email",self.ref("email","jane@example.com")),structural)
        self.assertIn((self.ref("domain","vpn.example.com"),"resolves_to",self.ref("host","vpn")),structural)
        self.assertIn((self.projection.root,"owns_domain",self.ref("domain","example.com")),structural)
        domains=[entity for entity in self.projection.entities.values() if entity["type"]=="domain" and entity["label"]=="example.com"]
        self.assertEqual(1,len(domains))
        account=self.projection.entities[self.ref("account","jexample on GitHub")]
        self.assertTrue(account["review"])
        self.assertEqual("low",account["confidence"])
    def test_derived_links(self):
        rules={link["rule"] for link in self.projection.derived}
        self.assertTrue({"email_domain","same_username","document_author","ip_in_range"}<=rules)
        announced=next(link for link in self.projection.derived if link["rule"]=="ip_in_range")
        self.assertEqual((self.ref("host","vpn"),self.ref("asn","AS64500")),(announced["from"],announced["to"]))
        self.assertTrue(all(link["origin"]=="derived" for link in self.projection.derived))
    def test_graph_focus_expand_and_hide_derived(self):
        person=self.ref("person","Jane Example")
        full=graph.graph(self.workspace_id,self.row())
        self.assertEqual(full["total_nodes"],len(full["nodes"]))
        self.assertTrue(all(edge["label"] for edge in full["edges"]))
        focus=graph.graph(self.workspace_id,self.row(),{"focus":person,"depth":1})
        self.assertIn(self.projection.root,{node["id"] for node in focus["nodes"]})
        self.assertNotIn(self.ref("asn","AS64500"),{node["id"] for node in focus["nodes"]})
        plain=graph.graph(self.workspace_id,self.row(),{"include_derived":False})
        self.assertFalse(any(edge["origin"]=="derived" for edge in plain["edges"]))
        original=graph.EXPAND_MAX
        graph.EXPAND_MAX=1
        try:expanded=graph.graph(self.workspace_id,self.row(),{"expand":person})
        finally:graph.EXPAND_MAX=original
        self.assertEqual(2,len(expanded["nodes"]));self.assertTrue(expanded["truncated"])
        with self.assertRaises(ValueError):graph.graph(self.workspace_id,self.row(),{"focus":"rec:employees:r_000000000000"})
        with self.assertRaises(ValueError):graph.graph(self.workspace_id,self.row(),{"colour":"red"})
    def test_paths(self):
        email=self.ref("email","jane@example.com");asn=self.ref("asn","AS64500")
        found=graph.paths(self.workspace_id,self.row(),email,asn,6)
        self.assertEqual("found",found["status"])
        self.assertEqual(email,found["paths"][0]["refs"][0]);self.assertEqual(asn,found["paths"][0]["refs"][-1])
        self.assertEqual(found["hops"],len(found["paths"][0]["edges"]))
        self.assertEqual("no_match",graph.paths(self.workspace_id,self.row(),email,asn,1)["status"])
        self.assertEqual("no_match",graph.paths(self.workspace_id,self.row(),email,asn,6,["has_email"])["status"])
        original=graph.VISIT_MAX
        graph.VISIT_MAX=2
        try:self.assertEqual("limit_reached",graph.paths(self.workspace_id,self.row(),email,asn,6)["status"])
        finally:graph.VISIT_MAX=original
        for hops in (0,7,"x"):
            with self.assertRaises(ValueError):graph.paths(self.workspace_id,self.row(),email,asn,hops)
        with self.assertRaises(ValueError):graph.paths(self.workspace_id,self.row(),email,asn,3,["knows"])
    def test_stored_links_join_the_graph_and_vanish_with_their_entity(self):
        person=self.ref("person","Jane Example");document=self.ref("document","report.pdf")
        links.add(self.workspace_id,self.target_id,person,document,"mentions")
        edges=graph.graph(self.workspace_id,self.row())["edges"]
        self.assertIn(("stored","mentions"),{(edge["origin"],edge["relation"]) for edge in edges})
        links.add(self.workspace_id,self.target_id,person,"rec:documents:r_000000000000","mentions")
        self.assertEqual(1,sum(1 for edge in graph.graph(self.workspace_id,self.row())["edges"] if edge["origin"]=="stored"))
    def test_layout(self):
        person=self.ref("person","Jane Example")
        saved=graph.layout_save(self.workspace_id,self.target_id,{person:[1.234,5],"bad ref":[1,2],self.projection.root:["x",1]})
        self.assertEqual({person:[1.2,5.0]},saved["pins"])
        self.assertEqual({person:[1.2,5.0]},graph.layout_get(self.workspace_id,self.target_id)["pins"])
        self.assertEqual("osint:"+self.workspace_id+":"+self.target_id,saved["key"])
if __name__=="__main__":unittest.main()
