import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
from Cores.Services.scope import extract
def hosts(command,secrets=()):return [(item["kind"],item["host"]) for item in extract.extract([command],secrets)["items"]]
class TokenKinds(unittest.TestCase):
    def test_ip_cidr_and_ranges(self):
        self.assertEqual([("ip","192.0.2.5"),("cidr","192.0.2.0/24"),("range","192.0.2.1-192.0.2.50"),("range","192.0.2.1-192.0.2.9")],hosts("nmap 192.0.2.5 192.0.2.0/24 192.0.2.1-50 192.0.2.1-192.0.2.9"))
    def test_ipv6_literals_with_and_without_port(self):
        self.assertEqual([("ip","2001:db8::1"),("ip","2001:db8::2")],hosts("nmap -6 [2001:db8::1]:80 2001:db8::2"))
    def test_host_names_need_a_dot_and_a_letter_tld(self):
        self.assertEqual([("hostname","shop.example.com")],hosts("whatweb shop.example.com web01 1.2.3"))
    def test_urls_give_their_origin_only(self):
        self.assertEqual([("url","https://portal.example.com:8443")],hosts("curl https://portal.example.com:8443/app/login?id=7"))
    def test_host_and_port_user_at_host_and_unc(self):
        self.assertEqual([("ip","198.51.100.7"),("hostname","db01.example.com"),("hostname","fs01.example.com")],hosts("nc 198.51.100.7:445; ssh root@db01.example.com; smbclient //fs01.example.com/share"))
    def test_option_values_after_equals_are_read(self):
        self.assertEqual([("hostname","example.org")],hosts("tool --target=example.org --output=report.example.com"))
class IgnoredTokens(unittest.TestCase):
    def test_loopback_unspecified_localhost_and_link_local(self):
        self.assertEqual([],hosts("ping 127.0.0.1 0.0.0.0 localhost 169.254.1.1 fe80::1 ::1"))
    def test_file_paths_and_wordlists(self):
        self.assertEqual([],hosts("gobuster dir -w /usr/share/wordlists/common.txt ./out/scan.example.com ~/x.example.com C:\\tools\\a.example.com dir/file.example.com rockyou.txt hosts.lst exploit.py"))
    def test_output_flag_values(self):
        self.assertEqual([("ip","203.0.113.9")],hosts("nmap -oX scan.example.com -oA report.example.com -o out.example.com --output result.example.com 203.0.113.9"))
    def test_placeholders_and_variables(self):
        self.assertEqual([],hosts("nmap {IPv4} ${last.stdout} %TARGET% *.example.com"))
class SecretMasking(unittest.TestCase):
    def test_a_secret_that_looks_like_a_host_is_never_returned(self):
        found=hosts("curl -u admin:s3cret.example.com https://203.0.113.10/","s3cret.example.com".split())
        self.assertEqual([("url","https://203.0.113.10")],found)
        self.assertNotIn("s3cret",repr(found))
    def test_secrets_inside_urls_are_masked_before_parsing(self):
        self.assertEqual([("url","https://app.example.com")],hosts("curl https://user:Pa55.word@app.example.com/",["Pa55.word"]))
class Caps(unittest.TestCase):
    def test_at_most_two_hundred_hosts(self):
        found=extract.extract(["nmap "+" ".join("10.1.%d.%d"%(index//200,index%200+1) for index in range(260))])
        self.assertEqual(extract.HOSTS_MAX,len(found["items"]))
        self.assertTrue(found["capped"])
    def test_duplicates_count_once(self):
        self.assertEqual([("ip","192.0.2.5")],hosts("ping 192.0.2.5; ping 192.0.2.5"))
if __name__=="__main__":unittest.main()
