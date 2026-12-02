import json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services.scope import gate,store
from Cores.Services.projects import store as projects
def entry(value):return {"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}
ROWS=[
    {"id":"t-web","name":"web01","status":"live","schema":2,"kind":"host","values":{"IPv4":"192.0.2.10"},"profile":{"fields":{"scope.included_ranges":[entry("192.0.2.0/24")],"scope.excluded_assets":[entry("192.0.2.66")]},"records":{}}},
    {"id":"t-api","name":"api01","status":"not_used","schema":2,"kind":"host","values":{"IPv4":"198.51.100.5"},"profile":{"fields":{"scope.included_domains":[entry("api.example.com")]},"records":{}}},
    {"id":"t-free","name":"free","status":"not_used","schema":2,"kind":"host","values":{},"profile":{"fields":{},"records":{}}},
]
SECRET="hunter2.example.com"
class Base(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        gate.reset()
        workspace=target_profiles.active_profile_id()
        with open(target_profiles.profile_targets_json_path(workspace),"w",encoding="utf-8") as handle:json.dump(ROWS,handle)
        self.project=projects.create({"name":"Acme external","target_ids":["t-web"],"start_date":"2020-01-01","end_date":"2099-12-31"})
        self.secrets=mock.patch("Cores.Services.terminal_service.known_secret_values",return_value=[SECRET])
        self.secrets.start()
    def tearDown(self):
        self.secrets.stop()
        gate.reset()
        common_db.set_locked(False)
        self.isolated.stop()
    def ctx(self,**extra):return dict({"project_uid":self.project["uid"]},**extra)
class Evaluate(Base):
    def test_no_scope_without_rules(self):
        self.assertEqual("no_scope",gate.evaluate(["nmap 10.0.0.1"],{"target_id":"t-free"})["status"])
    def test_project_uses_linked_profiles(self):
        found=gate.evaluate(["nmap 192.0.2.10 192.0.2.66 203.0.113.1"],self.ctx())
        self.assertEqual("out_of_scope",found["status"])
        self.assertEqual({"192.0.2.10":"in","192.0.2.66":"excluded","203.0.113.1":"not_included"},{item["host"]:item["verdict"] for item in found["items"]})
        self.assertEqual("project Acme external",found["scope_label"])
        self.assertEqual("warn",found["enforcement"])
    def test_project_rules_add_to_the_profile_scope(self):
        store.save("project",self.project["uid"],{"rules":[{"mode":"include","type":"cidr","value":"203.0.113.0/24"}]})
        self.assertEqual("in_scope",gate.evaluate(["nmap 203.0.113.1 192.0.2.10"],self.ctx())["status"])
    def test_without_a_project_the_profile_scope_applies(self):
        self.assertEqual("in_scope",gate.evaluate(["curl https://api.example.com/v1"],{"target_id":"t-api"})["status"])
        self.assertEqual("out_of_scope",gate.evaluate(["curl https://api.example.com/v1"],{})["status"])
    def test_outside_the_project_dates(self):
        projects.update(self.project["id"],{"start_date":"2090-01-01","end_date":"2090-02-01"})
        found=gate.evaluate(["nmap 192.0.2.10"],self.ctx())
        self.assertEqual("outside_window",found["status"])
        self.assertFalse(found["window"]["ok"])
    def test_outside_a_project_window(self):
        store.save("project",self.project["uid"],{"windows":[{"days":["mon"],"start_time":"09:00","end_time":"10:00","tz":"+00:00"}]})
        self.assertEqual("outside_window",gate.evaluate(["nmap 192.0.2.10"],self.ctx(when="2026-12-02T12:00:00+00:00"))["status"])
        self.assertEqual("in_scope",gate.evaluate(["nmap 192.0.2.10"],self.ctx(when="2026-11-30T09:30:00+00:00"))["status"])
    def test_enforcement_off_and_block(self):
        store.save("project",self.project["uid"],{"settings":{"enforcement":"off"}})
        self.assertEqual("no_scope",gate.evaluate(["nmap 8.8.8.8"],self.ctx())["status"])
        store.save("project",self.project["uid"],{"settings":{"enforcement":"block"}})
        self.assertEqual("blocked",gate.evaluate(["nmap 8.8.8.8"],self.ctx())["status"])
    def test_global_default_enforcement(self):
        store.set_settings("global","",{"enforcement":"block"})
        self.assertEqual("blocked",gate.evaluate(["nmap 8.8.8.8"],self.ctx())["status"])
    def test_known_secrets_are_masked_and_no_command_text_comes_back(self):
        found=gate.evaluate(["curl -p "+SECRET+" --data 'token=abc' http://203.0.113.4/admin?key=zz "+SECRET],self.ctx())
        text=json.dumps(gate.public(found))
        self.assertNotIn("hunter2",text)
        self.assertNotIn("token=abc",text)
        self.assertNotIn("key=zz",text)
        self.assertEqual(["http://203.0.113.4"],[item["host"] for item in found["items"]])
    def test_per_target_batches(self):
        found=gate.evaluate(["curl https://api.example.com/","nmap 192.0.2.10"],{"target_ids":["t-api","t-web"]})
        self.assertEqual("in_scope",found["status"])
        found=gate.evaluate(["nmap 192.0.2.10","curl https://api.example.com/"],{"target_ids":["t-api","t-web"]})
        self.assertEqual("out_of_scope",found["status"])
class Require(Base):
    def test_in_scope_passes_and_out_of_scope_raises(self):
        self.assertEqual("in_scope",gate.require(["nmap 192.0.2.10"],self.ctx())["status"])
        with self.assertRaises(gate.ScopeCheckRequired) as caught:gate.require(["nmap 8.8.8.8"],self.ctx())
        self.assertIn("8.8.8.8",str(caught.exception))
        self.assertIn("[scope_check:",str(caught.exception))
        self.assertNotIn("nmap",str(caught.exception))
    def test_override_token_is_single_use(self):
        found=gate.evaluate(["nmap 8.8.8.8"],self.ctx())
        token=gate.override(found["fingerprint"],"chain","client asked")["token"]
        self.assertTrue(token)
        gate.require(["nmap 8.8.8.8"],self.ctx())
        with self.assertRaises(gate.ScopeCheckRequired):gate.require(["nmap 8.8.8.8"],self.ctx())
    def test_token_is_bound_to_the_fingerprint(self):
        found=gate.evaluate(["nmap 8.8.8.8"],self.ctx())
        gate.override(found["fingerprint"],"chain","")
        with self.assertRaises(gate.ScopeCheckRequired):gate.require(["nmap 8.8.4.4"],self.ctx())
    def test_token_expires(self):
        found=gate.evaluate(["nmap 8.8.8.8"],self.ctx())
        now=gate.time.time()
        gate.override(found["fingerprint"],"chain","")
        with mock.patch.object(gate.time,"time",return_value=now+gate.TOKEN_SECONDS+5):
            with self.assertRaises(gate.ScopeCheckRequired):gate.require(["nmap 8.8.8.8"],self.ctx())
    def test_block_refuses_the_override(self):
        store.save("project",self.project["uid"],{"settings":{"enforcement":"block"}})
        found=gate.evaluate(["nmap 8.8.8.8"],self.ctx())
        with self.assertRaises(ValueError):gate.override(found["fingerprint"],"chain","")
        with self.assertRaises(gate.ScopeCheckRequired):gate.require(["nmap 8.8.8.8"],self.ctx())
    def test_the_ai_can_never_override(self):
        found=gate.evaluate(["nmap 8.8.8.8"],self.ctx())
        with self.assertRaises(ValueError):gate.override(found["fingerprint"],"mcp","",by="ai")
    def test_an_unknown_fingerprint_is_refused(self):
        with self.assertRaises(ValueError):gate.override("0"*64,"chain","")
    def test_unattended_returns_the_evaluation(self):
        self.assertEqual("out_of_scope",gate.unattended(["nmap 8.8.8.8"],self.ctx())["status"])
class OverrideLog(Base):
    def test_log_rows_audit_and_project_event_hold_no_command_text(self):
        found=gate.evaluate(["nmap -sV --script-args pass="+SECRET+" 8.8.8.8"],self.ctx())
        audit=[]
        with mock.patch("Cores.Services.security_service.log_audit_event",side_effect=lambda event,detail="",success=True:audit.append((event,detail))):
            gate.override(found["fingerprint"],"chain","because "+SECRET)
        rows=store.overrides(self.project["uid"])
        self.assertEqual(1,len(rows))
        self.assertEqual(["8.8.8.8"],rows[0]["hosts"])
        self.assertEqual("chain",rows[0]["path"])
        stored=json.dumps(rows)+json.dumps(audit)
        self.assertNotIn("hunter2",stored)
        self.assertNotIn("nmap",stored)
        self.assertNotIn("--script",stored)
        self.assertEqual("scope_override",audit[0][0])
        events=[event for event in projects.timeline(self.project["id"]) if event.get("kind")=="scope_override"] if hasattr(projects,"timeline") else []
        self.assertTrue(all("nmap" not in json.dumps(event) for event in events))
class StoreRoundTrip(Base):
    def test_rules_validate_and_normalize(self):
        saved=store.save("project",self.project["uid"],{"rules":[{"mode":"include","value":"203.0.113.0/24"},{"mode":"exclude","value":"*.Example.COM"},{"mode":"include","type":"url","value":"portal.example.org/app"}]})
        self.assertEqual([("include","cidr","203.0.113.0/24"),("exclude","domain","*.example.com"),("include","url","https://portal.example.org/app")],[(rule["mode"],rule["type"],rule["value"]) for rule in saved["rules"]])
        with self.assertRaises(ValueError):store.save("project",self.project["uid"],{"rules":[{"mode":"include","type":"cidr","value":"not a network"}]})
    def test_revision_conflict(self):
        current=store.get("project",self.project["uid"])
        store.save("project",self.project["uid"],{"rules":[{"value":"192.0.2.1"}]},current["revision"])
        with self.assertRaises(ValueError) as caught:store.save("project",self.project["uid"],{"rules":[]},current["revision"])
        self.assertTrue(str(caught.exception).startswith("conflict:"))
    def test_export_delete_restore(self):
        store.save("project",self.project["uid"],{"rules":[{"value":"192.0.2.1"}],"windows":[{"days":"mon-fri","start_time":"09:00","end_time":"18:00","tz":"+01:00"}],"settings":{"enforcement":"block"}})
        data=store.delete_owner(self.project["uid"])
        self.assertFalse(store.has_owner(self.project["uid"]))
        store.restore_owner(self.project["uid"],json.loads(json.dumps(data)))
        again=store.get("project",self.project["uid"])
        self.assertEqual(["192.0.2.1"],[rule["value"] for rule in again["rules"]])
        self.assertEqual("+01:00",again["windows"][0]["tz"])
        self.assertEqual("block",again["settings"]["enforcement"])
    def test_owner_calls_join_an_open_transaction(self):
        store.save("project",self.project["uid"],{"rules":[{"value":"192.0.2.1"}]})
        with projects.connection() as con:
            cur=con.cursor()
            cur.execute("UPDATE Projects SET name=name WHERE id=?",(self.project["id"],))
            data=store.delete_owner(self.project["uid"],cur)
            self.assertEqual(["192.0.2.1"],[rule["value"] for rule in data["rules"]])
            self.assertEqual([],store.export_owner(self.project["uid"],cur)["rules"])
            store.restore_owner(self.project["uid"],data,cur)
        self.assertEqual(["192.0.2.1"],[rule["value"] for rule in store.rules("project",self.project["uid"])])
    def test_an_iana_zone_is_saved_as_local_with_a_warning(self):
        saved=store.save("project",self.project["uid"],{"windows":[{"days":"sat","tz":"America/New_York"}]})
        self.assertEqual("local",saved["windows"][0]["tz"])
        self.assertTrue(saved["warnings"])
if __name__=="__main__":unittest.main()
