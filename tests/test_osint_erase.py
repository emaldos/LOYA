import json,unittest
from _osint_fixture import OsintCase,values_of
from Cores.Services import evidence_service
from Cores.Services.osint import erase,graph,held,history,links,model
from Cores.Services.profiles import ingest
class EraseTests(OsintCase):
    def seed(self):
        ingest.commit(self.store(),self.target_id,{"source":"nmap","fields":{"network.ipv4_addresses":["192.0.2.10"]}})
        ingest.commit(self.store(),self.target_id,{"source":"manual","fields":{"online.domains":["example.com"]}})
        summary=ingest.commit(self.store(),self.target_id,{"source":"spiderfoot","format":"spiderfoot","label":"spiderfoot","raw_output":"EMAILADDR jane@example.com","fields":{"company.business_emails":["info@example.com","x@gmail.com"],"network.subdomains":["vpn.example.com"]},"records":{"employees":[{"match":{"work_emails":"jane@example.com"},"fields":{"full_name":"Jane Example","work_emails":["jane@example.com"]}}]}})
        employee=self.records("employees")[0]
        links.add(self.workspace_id,self.target_id,model.record_ref("employees",employee["id"]),"tgt:"+self.target_id,"related_to")
        graph.layout_save(self.workspace_id,self.target_id,{model.record_ref("employees",employee["id"]):[10,20]})
        return summary
    def test_confirm_name_is_required(self):
        self.seed()
        with self.assertRaises(ValueError):erase.erase(self.store(),self.target_id,"example corp")
        self.assertEqual(1,len(self.records("employees")))
    def test_erase_removes_osint_data_and_keeps_the_rest(self):
        summary=self.seed()
        uid=summary["osint"]["evidence_uid"]
        self.assertTrue(uid)
        result=erase.erase(self.store(),self.target_id,"Example Corp")
        profile=self.profile()
        self.assertEqual([],self.records("employees"))
        self.assertNotIn("company.business_emails",profile["fields"])
        self.assertNotIn("network.subdomains",profile["fields"])
        self.assertEqual(["192.0.2.10"],values_of(profile["fields"]["network.ipv4_addresses"]))
        self.assertEqual(["example.com"],values_of(profile["fields"]["online.domains"]))
        self.assertFalse(any(item.get("source")=="spiderfoot" for item in profile["imports"]))
        self.assertEqual([],links.list_for(self.workspace_id,self.target_id))
        self.assertEqual([],history.list_for(self.workspace_id,self.target_id))
        self.assertEqual([],held.list_for(self.workspace_id,self.target_id))
        self.assertEqual({},graph.layout_get(self.workspace_id,self.target_id)["pins"])
        self.assertEqual(1,result["counts"]["evidence"])
        with self.assertRaises(Exception):evidence_service.get(uid)
        with model.connection() as con:self.assertEqual(0,con.execute("SELECT COUNT(*) FROM RecycleBin WHERE entity_key=?",(uid,)).fetchone()[0])
        self.assertIn("backups",result["note"])
        self.assertNotIn("jane",json.dumps(profile).lower())
    def test_erase_works_without_authorization(self):
        self.seed()
        from Cores.Services.osint import policy
        policy.authorize(self.workspace_id,self.target_id,"","","")
        erase.erase(self.store(),self.target_id,"Example Corp")
        self.assertEqual([],self.records("employees"))
if __name__=="__main__":unittest.main()
