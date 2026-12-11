import json,os,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from Cores import common_db,target_profiles
from Cores.Services.scope import extract,gate,store
from Cores.Services.projects import store as projects
ROWS=[{"id":"t-free","name":"free","status":"live","schema":2,"kind":"organization","values":{},"profile":{"fields":{},"records":{}}}]
def kinds(command,inputs=None):return [(item["kind"],item["host"]) for item in extract.extract([command],inputs=inputs)["items"]]
class RuleValues(unittest.TestCase):
    def test_email_rules_are_exact_or_a_domain_wildcard(self):
        self.assertEqual({"mode":"include","type":"email","value":"jane@example.com","note":""},store.normalize_rule({"type":"email","value":" Jane@Example.COM "}))
        self.assertEqual("*@example.com",store.normalize_rule({"type":"email","value":"*@EXAMPLE.com"})["value"])
        self.assertEqual("email",store.normalize_rule({"value":"jane@example.com"})["type"])
    def test_wildcard_abuse_is_refused(self):
        for value in ("*@*","*@","*","j*@example.com","*@*.example.com","*@com","jane@","@example.com","jane@@example.com","jane doe@example.com"):
            with self.assertRaises(ValueError,msg=value):store.normalize_rule({"type":"email","value":value})
    def test_username_rules_are_exact(self):
        self.assertEqual({"mode":"exclude","type":"username","value":"jexample","note":""},store.normalize_rule({"mode":"exclude","type":"username","value":"@JExample"}))
        for value in ("j example","*","jex*","a/b","x"*65):
            with self.assertRaises(ValueError,msg=value):store.normalize_rule({"type":"username","value":value})
    def test_rule_types_are_listed(self):
        self.assertIn("email",store.RULE_TYPES);self.assertIn("username",store.RULE_TYPES)
class Extraction(unittest.TestCase):
    def test_osint_tools_get_identity_inputs(self):
        self.assertEqual([("username","jexample")],kinds("sherlock jexample"))
        self.assertEqual([("username","jane.doe")],kinds("sherlock --timeout 60 --site GitHub jane.doe"))
        self.assertEqual([("email","jane@example.com")],kinds("holehe Jane@Example.com"))
        self.assertEqual([("email","a@example.com"),("email","b@example.org")],kinds("h8mail -t a@example.com b@example.org -k hibp=KEYVALUE -o out.txt"))
        self.assertEqual([("username","jexample")],kinds("wsl -d kali-linux -- maigret jexample --top-sites 500"))
        self.assertEqual([("username","jdoe"),("email","jd@example.com")],kinds("blackbird -u jdoe -e jd@example.com"))
    def test_hosts_keep_their_meaning(self):
        self.assertEqual([("ip","10.0.0.5")],kinds("ssh root@10.0.0.5"))
        self.assertEqual([("hostname","example.com")],kinds("nmap example.com"))
    def test_integration_inputs_mark_plain_words(self):
        self.assertEqual([("username","jexample")],kinds("mytool --verbose jexample",["username"]))
        self.assertEqual([("username","jexample")],kinds("wsl -d kali -- mytool -o x.txt jexample",{"kinds":["username"],"program":"mytool"}))
        self.assertEqual([],kinds("mytool --verbose jexample"))
    def test_placeholders_and_secrets_are_never_inputs(self):
        self.assertEqual([],kinds("sherlock {Username}"))
        self.assertEqual([],[item for item in extract.extract(["sherlock topsecret"],["topsecret"])["items"]])
class Gate(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData();self.isolated.start()
        gate.reset()
        with open(target_profiles.profile_targets_json_path(target_profiles.active_profile_id()),"w",encoding="utf-8") as handle:json.dump(ROWS,handle)
        self.project=projects.create({"name":"Acme OSINT","target_ids":["t-free"],"start_date":"2020-01-01","end_date":"2099-12-31"})
        self.secrets=mock.patch("Cores.Services.terminal_service.known_secret_values",return_value=[])
        self.secrets.start()
    def tearDown(self):
        self.secrets.stop();gate.reset();common_db.set_locked(False);self.isolated.stop()
    def ctx(self):return {"project_uid":self.project["uid"]}
    def rules(self,items,enforcement=None):
        payload={"rules":items}
        if enforcement:payload["settings"]={"enforcement":enforcement}
        store.save("project",self.project["uid"],payload)
    def test_email_wildcard_matches_case_insensitive(self):
        self.rules([{"type":"email","value":"*@example.com"}])
        self.assertEqual("in_scope",gate.evaluate(["holehe JANE@EXAMPLE.COM"],self.ctx())["status"])
        found=gate.evaluate(["holehe jane@other.org"],self.ctx())
        self.assertEqual("out_of_scope",found["status"])
        self.assertEqual([("email","jane@other.org","not_included")],[(item["kind"],item["host"],item["verdict"]) for item in found["items"]])
        self.assertIn("email or username",gate.summary(found))
    def test_wildcard_is_the_domain_only(self):
        self.rules([{"type":"email","value":"*@example.com"}])
        self.assertEqual("out_of_scope",gate.evaluate(["holehe jane@mail.example.com"],self.ctx())["status"])
    def test_username_needs_an_include_rule(self):
        self.rules([{"type":"cidr","value":"192.0.2.0/24"}],"block")
        self.assertEqual("blocked",gate.evaluate(["sherlock jexample"],self.ctx())["status"])
        self.rules([{"type":"cidr","value":"192.0.2.0/24"},{"type":"username","value":"JExample"}],"block")
        self.assertEqual("in_scope",gate.evaluate(["sherlock jexample"],self.ctx())["status"])
        self.rules([{"type":"cidr","value":"192.0.2.0/24"}],"warn")
        self.assertEqual("out_of_scope",gate.evaluate(["sherlock jexample"],self.ctx())["status"])
    def test_domain_rules_cover_mailboxes_and_exclusions_win(self):
        self.rules([{"type":"host","value":"example.com"},{"mode":"exclude","type":"email","value":"ceo@example.com"}])
        self.assertEqual("in_scope",gate.evaluate(["holehe jane@example.com"],self.ctx())["status"])
        found=gate.evaluate(["holehe CEO@example.com"],self.ctx())
        self.assertEqual("excluded",found["items"][0]["verdict"])
    def test_without_include_rules_identities_are_in(self):
        found=gate.evaluate(["sherlock jexample"],self.ctx())
        self.assertEqual(("in_scope","in"),(found["status"],found["items"][0]["verdict"]))
    def test_check_values_for_held_results(self):
        self.rules([{"type":"email","value":"*@example.com"}])
        found=gate.check_values([{"kind":"email","value":"a@example.com"},{"kind":"email","value":"b@else.org"}],self.ctx())
        self.assertEqual(["in","not_included"],[item["verdict"] for item in found["items"]])
        self.assertEqual("out_of_scope",found["status"])
    def test_override_event_masks_identities(self):
        self.rules([{"type":"cidr","value":"192.0.2.0/24"}])
        evaluation=gate.evaluate(["holehe jane.example@else.org"],self.ctx())
        with mock.patch("Cores.Services.projects.store.add_event") as add_event,mock.patch("Cores.Services.security_service.log_audit_event") as audit:
            gate.override(evaluation["fingerprint"],"terminal")
        text=json.dumps([list(call.args) for call in add_event.call_args_list+audit.call_args_list])
        self.assertNotIn("jane.example",text)
        self.assertIn("j***@else.org",text)
if __name__=="__main__":unittest.main()
