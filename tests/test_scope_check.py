import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
from Cores.Services.scope import check,extract
def entry(value):return {"id":"v_1","value":value,"source":"manual","added_at":"2026-12-01T00:00:00+00:00"}
def entries(*values):return [entry(value) for value in values]
def profile_row(fields,hosts=None,target_id="t1",name="Acme"):return {"id":target_id,"name":name,"status":"live","profile":{"fields":fields,"records":{"hosts":hosts or []}}}
def host_record(record_id,name,ips):return {"id":record_id,"fields":{"host_name":[entry(name.split(".")[0])],"hostnames":entries(name),"ipv4_addresses":entries(*ips)}}
ACME={
    "scope.included_ranges":entries("192.0.2.0/24","198.51.100.0/28"),
    "scope.included_domains":entries("example.com","*.corp.example.net"),
    "scope.included_urls":entries("https://portal.example.org/app"),
    "scope.excluded_assets":entries("192.0.2.66","pay.example.com","203.0.113.0/30"),
    "scope.excluded_ranges":entries("192.0.2.128/26"),
    "scope.included_hosts":entries("h2"),
}
def scope_of(fields=ACME,hosts=None):
    scope=check.Scope("profile Acme")
    scope.add_profile(profile_row(fields,hosts if hosts is not None else [host_record("h1","dc01.lab.example.io",["198.51.100.5"]),host_record("h2","jump.partner.example.biz",["203.0.113.200"])]))
    return scope
def verdicts(command,scope=None):
    scope=scope or scope_of()
    return {item["host"]:item["verdict"] for item in check.check_items(extract.extract([command])["items"],scope)}
class VerdictMatrix(unittest.TestCase):
    def test_ips_and_networks(self):
        self.assertEqual({"192.0.2.10":"in","192.0.2.66":"excluded","192.0.2.130":"excluded","8.8.8.8":"not_included"},verdicts("nmap 192.0.2.10 192.0.2.66 192.0.2.130 8.8.8.8"))
    def test_a_cidr_must_be_fully_inside(self):
        self.assertEqual({"192.0.2.0/26":"in","198.51.100.0/24":"partial","192.0.2.0/24":"excluded","192.0.2.64/27":"excluded"},verdicts("nmap 192.0.2.0/26 198.51.100.0/24 192.0.2.0/24 192.0.2.64/27"))
    def test_ranges(self):
        self.assertEqual({"192.0.2.1-192.0.2.20":"in","198.51.100.10-198.51.100.40":"partial"},verdicts("nmap 192.0.2.1-20 198.51.100.10-198.51.100.40"))
    def test_domains_exact_sub_and_wildcard(self):
        self.assertEqual({"example.com":"in","www.example.com":"in","app.corp.example.net":"in","corp.example.net":"not_included","example.org":"not_included"},verdicts("x example.com www.example.com app.corp.example.net corp.example.net example.org"))
    def test_excluded_wins_over_an_included_domain(self):
        self.assertEqual({"pay.example.com":"excluded","api.pay.example.com":"excluded"},verdicts("x pay.example.com api.pay.example.com"))
    def test_url_prefix_and_domain_rules(self):
        self.assertEqual({"https://shop.example.com":"in"},verdicts("curl https://shop.example.com/"))
        self.assertEqual({"in"},{verdict for host,verdict in verdicts("curl https://portal.example.org/app/login").items()})
        self.assertEqual({"not_included"},{verdict for host,verdict in verdicts("curl https://portal.example.org/other").items()})
    def test_profile_host_records(self):
        self.assertEqual({"dc01.lab.example.io":"in","jump.partner.example.biz":"in","203.0.113.200":"in","other.example.io":"not_included"},verdicts("x dc01.lab.example.io jump.partner.example.biz 203.0.113.200 other.example.io"))
    def test_a_host_name_whose_record_ip_is_excluded_is_excluded(self):
        scope=scope_of(hosts=[host_record("h9","legacy.example.io",["192.0.2.66"])])
        self.assertEqual({"legacy.example.io":"excluded"},verdicts("x legacy.example.io",scope))
    def test_only_exclusions_means_everything_else_is_in(self):
        scope=scope_of({"scope.excluded_assets":entries("10.9.9.9")},[])
        self.assertEqual({"10.9.9.9":"excluded","10.9.9.8":"in"},verdicts("x 10.9.9.9 10.9.9.8",scope))
    def test_empty_scope(self):
        scope=scope_of({},[])
        self.assertTrue(scope.empty())
        self.assertFalse(scope_of().empty())
    def test_rules_carry_ids_and_no_command_text(self):
        items=check.check_items(extract.extract(["curl -H 'X-Token: abc' http://192.0.2.10/secret/path?x=1"])["items"],scope_of())
        self.assertEqual("profile:t1:scope.included_ranges",items[0]["rule"])
        self.assertNotIn("secret",repr(items))
        self.assertNotIn("X-Token",repr(items))
    def test_profile_windows_and_dates_are_read(self):
        scope=scope_of(dict(ACME,**{"scope.test_windows":entries("mon-fri 09:00-18:00 +01:00","sat Europe/Paris"),"scope.start_date":entries("2026-12-01"),"scope.end_date":entries("2026-12-20")}))
        self.assertEqual(2,len(scope.windows))
        self.assertEqual([("2026-12-01","2026-12-20","profile Acme")],scope.dates)
        self.assertTrue(any("Europe/Paris" in warning for warning in scope.warnings))
if __name__=="__main__":unittest.main()
