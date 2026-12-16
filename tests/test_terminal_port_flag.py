import time,unittest
import _isolate
from Cores.Services import terminal_service as terminal
PORTS=[
    "nmap -p 808000 10.0.0.5",
    "nmap -p808000 10.0.0.5",
    "nmap -p=808000 10.0.0.5",
    "nmap -sV -p 80,443,808000 10.0.0.5",
    "nmap -p 1-6553500 10.0.0.5",
    "nmap -p 100000- 10.0.0.5",
    "nmap -p 80,443 10.0.0.5",
    "nmap -p 1-65535 10.0.0.5",
    "nmap -p- 10.0.0.5",
    "nmap --script mysql-info -p 330600 10.0.0.5",
    "ssh -p 222222 user@10.0.0.5",
    "ssh user@10.0.0.5 -p 222222",
    "nc -lv -p 4444444",
    "docker run -p 127.0.0.1:808000:80 image",
    "docker run -p 808000:80 image",
    "sshpass -e ssh -p 222222 user@10.0.0.5",
    "sshpass -f secret.txt ssh -p 222222 user@10.0.0.5",
    "python -m http.server -p 12345678",
]
PASSWORDS=[
    ("sshpass -p 123456 ssh user@10.0.0.5","123456"),
    ("sshpass -v -p 987654321 ssh user@10.0.0.5","987654321"),
    ("sshpass -p 'Hunter2!x' ssh user@10.0.0.5","Hunter2!x"),
    ("mysql -u root -p12345678","12345678"),
    ("mysql -u root -p 12345678","12345678"),
    ("mysql -u root -p 1234 -h 10.0.0.5","1234"),
    ("mysql -h 10.0.0.5 -P 3306 -u root -p987654","987654"),
    ("/usr/bin/mysql -uroot -p987654321","987654321"),
    ("mysql.exe -u root -p 987654321","987654321"),
    ("mysqldump -u root -p20242024 shop","20242024"),
    ("hydra -l admin -p 123456 ssh://10.0.0.5","123456"),
    ("nxc smb 10.0.0.5 -u admin -p 12345678","12345678"),
    ("evil-winrm -i 10.0.0.5 -u admin -p 20242024","20242024"),
    ("docker login -u builder -p 1234567890 registry.example","1234567890"),
    ("mongosh --host 10.0.0.5 -u admin -p 27017270","27017270"),
    ("7z x -p123456 loot.7z","123456"),
    ("tool -p Secret1x","Secret1x"),
    ("mysql -u root -p SuperSecret123","SuperSecret123"),
    ("nmap 10.0.0.5 && mysql -u root -p 55555","55555"),
]
class PortFlagTests(unittest.TestCase):
    def test_any_all_digit_value_after_p_is_a_port(self):
        for command in PORTS:
            safe,found=terminal.redact_secrets(command)
            self.assertEqual(command,safe,"wrongly altered %r"%command)
            self.assertEqual([],found,command)
    def test_a_typo_port_is_not_offered_as_a_credential(self):
        for command in PORTS:self.assertEqual([],terminal.detect_credentials("",command)["items"],command)
    def test_a_typo_port_is_no_command_secret(self):
        for command in PORTS:self.assertEqual([],terminal.command_secret_values(command,[]),command)
    def test_password_tools_keep_a_numeric_password_hidden(self):
        for command,secret in PASSWORDS:
            safe,found=terminal.redact_secrets(command)
            self.assertNotIn(secret,safe,"secret leaked from %r"%command)
            self.assertEqual([{"kind":"password flag","count":1}],found,command)
            self.assertIn(secret,terminal.command_secret_values(command,[]),command)
    def test_the_wrapped_command_keeps_its_port(self):
        safe,found=terminal.redact_secrets("sshpass -p 123456 ssh -p 222222 user@10.0.0.5")
        self.assertEqual("sshpass -p [redacted] ssh -p 222222 user@10.0.0.5",safe)
        self.assertEqual([{"kind":"password flag","count":1}],found)
        safe,found=terminal.redact_secrets("ssh -p 222222 user@10.0.0.5 mysql -u root -p 123456")
        self.assertEqual("ssh -p 222222 user@10.0.0.5 mysql -u root -p [redacted]",safe)
    def test_a_separator_ends_the_password_tool(self):
        command="mysql -e status; nmap -p 808000 10.0.0.5 | nc -p 909000 10.0.0.6"
        self.assertEqual((command,[]),terminal.redact_secrets(command))
    def test_empty_values_stay_untouched(self):
        for command in ("mysql -u root -p '' -e status","nxc smb 10.0.0.5 -u admin -p \"\"","sshpass -p '' ssh user@10.0.0.5"):
            self.assertEqual((command,[]),terminal.redact_secrets(command))
    def test_a_numeric_password_is_found_for_loot(self):
        items=terminal.detect_credentials("","sshpass -p 123456 ssh -p 222222 user@10.0.0.5")["items"]
        self.assertEqual(["123456"],[item["secret"] for item in items])
    def test_long_inputs_stay_fast(self):
        hostile=["mysql "*80000,"mysql -u "+"a "*200000,"-p "+"1,"*200000+"x","sshpass "+"-v "*100000,"-p 1"+"-1"*200000]
        started=time.monotonic()
        for text in hostile:terminal.redact_secrets(text)
        self.assertLess(time.monotonic()-started,5)
if __name__=="__main__":
    unittest.main()
