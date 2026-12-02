import json,sqlite3,subprocess,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db
from Cores.Services.tools import detect,launch,store
FIXTURE="\n".join(("BIN\tnmap\t/usr/bin/nmap","BIN\tbad name\t/usr/bin/x","BIN\tamass\t","DESK\tdirb\t/usr/bin/dirb","KEY\tName=Dirb","KEY\tTerminal=true","KEY\tCategories=kali-dirb;03-webapp-analysis;","DESK\tfern-wifi-cracker\t/usr/bin/fern-wifi-cracker","KEY\tName=Fern WiFi Cracker","KEY\tTerminal=false","KEY\tCategories=06-wireless-attacks;","DESK\tghost\t","KEY\tName=Not installed","DESK\t$(id)\t/usr/bin/x","KEY\tName=Injected","DESK\tnmap\t/usr/bin/nmap","KEY\tName=Nmap","KEY\tTerminal=true","KEY\tCategories=01-info-gathering;","DESK\todd\t/usr/bin/odd","KEY\tName=Odd\x07Tool","KEY\tCategories=Utility;"))
ENVIRONMENT={"platform":"windows","kali":{"available":True,"reason":"","shell_id":"wsl:kali-linux","setup_finished":True,"gui":None,"gui_reason":""},"windows":{"available":True}}
class Result:
    def __init__(self,stdout=b"",stderr=b"",returncode=0):
        self.stdout=stdout;self.stderr=stderr;self.returncode=returncode
class ParseTests(unittest.TestCase):
    def test_parse_fixture(self):
        parsed=detect.parse_output(FIXTURE)
        self.assertEqual({"nmap":"/usr/bin/nmap"},parsed["binaries"])
        menu={item["binary"]:item for item in parsed["menu"]}
        self.assertEqual(["dirb","fern-wifi-cracker","nmap","odd"],[item["binary"] for item in parsed["menu"]])
        self.assertEqual(("Dirb","/usr/bin/dirb",True,"cli","web",["kali-dirb","03-webapp-analysis"]),(menu["dirb"]["name"],menu["dirb"]["path"],menu["dirb"]["terminal"],menu["dirb"]["kind"],menu["dirb"]["category"],menu["dirb"]["categories"]))
        self.assertEqual(("Fern WiFi Cracker",False,"gui","wireless"),(menu["fern-wifi-cracker"]["name"],menu["fern-wifi-cracker"]["terminal"],menu["fern-wifi-cracker"]["kind"],menu["fern-wifi-cracker"]["category"]))
        self.assertEqual(("OddTool","other"),(menu["odd"]["name"],menu["odd"]["category"]))
        self.assertEqual({"binaries":{},"menu":[]},detect.parse_output(""))
    def test_kali_menu_category_map(self):
        expected={"01-info-gathering":"recon","03-webapp-analysis":"web","05-password-attacks":"passwords","06-wireless-attacks":"wireless","08-exploitation-tools":"exploitation","09-sniffing-spoofing":"sniffing","11-forensics":"forensics","12-reporting-tools":"reporting"}
        self.assertEqual(expected,detect.KALI_MENU_CATEGORIES)
        self.assertEqual("other",detect._category(["02-vulnerability-analysis"]))
    def test_current_kali_menu_categories(self):
        self.assertEqual("recon",detect._category(["kali-network-information","kali-vulnerability-scanning","kali-reconnaissance"]))
        self.assertEqual("web",detect._category(["kali-web-vulnerability-scanning","kali-reconnaissance"]))
        self.assertEqual("passwords",detect._category(["kali-password-cracking"]))
        self.assertEqual("wireless",detect._category(["kali-wifi-credential-access"]))
        self.assertEqual("exploitation",detect._category(["kali-initial-access"]))
        self.assertEqual("sniffing",detect._category(["kali-network-sniffing"]))
        self.assertEqual("forensics",detect._category(["kali-sleuth-kit-suite"]))
        self.assertEqual("reporting",detect._category(["kali-reporting-tools"]))
        self.assertEqual("other",detect._category(["kali-vulnerability-scanning","Utility"]))
class ArgvTests(unittest.TestCase):
    def test_bad_binary_names_never_reach_argv(self):
        hostile=["nmap","bad;rm -rf /","$(id)","-rf","a b","`id`","nmap","x"*65,"../x","/usr/bin/nmap",None,7]
        windows=detect.detect_argv(hostile,"windows")
        self.assertEqual(["wsl.exe","-d","kali-linux","--exec","sh","-c",detect.DETECT_SCRIPT,"sh","nmap"],windows)
        self.assertEqual(["sh","-c",detect.DETECT_SCRIPT,"sh","nmap"],detect.detect_argv(hostile,"linux"))
    def test_script_is_constant(self):
        first=detect.detect_argv(["nmap"],"windows");second=detect.detect_argv(["amass","hydra"],"windows")
        self.assertIs(first[first.index("-c")+1],second[second.index("-c")+1])
        self.assertIn('for b do p=$(command -v -- "$b" 2>/dev/null)',detect.DETECT_SCRIPT)
        self.assertNotIn("nmap",detect.DETECT_SCRIPT)
class RunTests(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        con=sqlite3.connect(common_db.db_path());common_db.ensure_schema(con);con.close()
        for patch in (mock.patch.object(launch,"environment",side_effect=lambda refresh=False:json.loads(json.dumps(ENVIRONMENT))),mock.patch.object(launch,"default_windows_shell",return_value="powershell"),mock.patch.object(launch,"probe_gui",return_value=True),mock.patch("Cores.Services.security_service.log_audit_event")):
            patch.start();self.addCleanup(patch.stop)
    def tearDown(self):self.iso.stop()
    def test_detect_records_installed_and_filters_the_menu(self):
        calls=[]
        def run(argv,**keywords):
            calls.append((argv,keywords))
            return Result(FIXTURE.encode("utf-8"))
        with mock.patch.object(detect.subprocess,"run",side_effect=run):
            result=detect.run_detect()
        argv,keywords=calls[0]
        self.assertEqual(["wsl.exe","-d","kali-linux","--exec","sh","-c",detect.DETECT_SCRIPT,"sh"],argv[:8])
        self.assertIn("nmap",argv);self.assertIn("burpsuite",argv)
        self.assertEqual((detect.DETECT_TIMEOUT,True),(keywords["timeout"],keywords["capture_output"]))
        self.assertNotIn("shell",keywords)
        self.assertEqual(("windows",True),(result["platform"],result["available"]))
        self.assertIn("b_nmap",result["installed"]);self.assertIn("b_amass",result["missing"])
        self.assertEqual(["dirb","fern-wifi-cracker","odd"],[item["binary"] for item in result["menu"]])
        self.assertTrue(store.get("b_nmap")["installed"])
    def test_timeout_and_missing_kali(self):
        with mock.patch.object(detect.subprocess,"run",side_effect=subprocess.TimeoutExpired("wsl.exe",60)):
            result=detect.run_detect()
        self.assertEqual((False,detect.TIMEOUT_REASON,[],[]),(result["available"],result["reason"],result["installed"],result["menu"]))
        missing=json.loads(json.dumps(ENVIRONMENT));missing["kali"].update(available=False,reason="Set up Kali.")
        with mock.patch.object(launch,"environment",return_value=missing),mock.patch.object(detect.subprocess,"run") as run:
            result=detect.run_detect()
        run.assert_not_called()
        self.assertEqual((False,"Set up Kali."),(result["available"],result["reason"]))
    def test_failed_wsl_call(self):
        with mock.patch.object(detect.subprocess,"run",return_value=Result(b"",b"There is no distribution",4294967295)):
            result=detect.run_detect()
        self.assertFalse(result["available"])
        self.assertIn("no distribution",result["reason"])
if __name__=="__main__":unittest.main()
