import random,re,unittest
from _isolate import IsolatedData
from Cores.Services import terminal_service as terminal
MUST_REDACT=[
    ("mysql -u root -p SuperSecret123","SuperSecret123"),
    ("mysql -pSecretPass","SecretPass"),
    ("mysql -p 12345678","12345678"),
    ("hydra -p Winter2024 target","Winter2024"),
    ("smbclient //srv --password=Passw0rd!","Passw0rd!"),
    ("export API_KEY=sk-live-9f8a7b6c5d4e","sk-live-9f8a7b6c5d4e"),
    ("token=abc123def","abc123def"),
    ("PASSWORD: MyP@ssw0rd","MyP@ssw0rd"),
    ("passphrase = longsecretvalue","longsecretvalue"),
    ("curl -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9' https://x","eyJhbGciOiJIUzI1NiJ9"),
    ("psql postgresql://admin:hunter2@10.0.0.5/db","hunter2"),
    ("AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMIK7MDENG","wJalrXUtnFEMIK7MDENG"),
]
MUST_PRESERVE=[
    "nmap -sV 10.0.0.1 -p 1-1000",
    "nmap -p- 10.0.0.1",
    "nmap -p 80,443,8080 target",
    "nmap -p22,80 host",
    "nmap -sV -p 22,80,443,8080 10.0.0.0/24",
    "nmap -p 1-65535 -T4 host",
    "docker run -p 8080:80 image",
    "docker run -p 127.0.0.1:8080:80 image",
    "grep password /etc/shadow",
    "ls -la",
    "curl -X POST https://api.example.com/v1",
]
PLAIN_URLS=[
    "nuclei -u https://shop.example.com -severity high",
    "sqlmap -u 'https://shop.example.com/item.php?id=1&cat=2' --batch",
    "ffuf -u http://10.0.0.5:8080/FUZZ -w words.txt",
    "gobuster dir -u \"http://shop.example.com/admin/\" -w words.txt",
    "nuclei -u=https://shop.example.com",
    "nuclei -u HTTPS://{Domain}:8443",
    "curl -u https://[::1]:8443/a#top",
]
EMPTY_VALUES=["mysql -u root -p '' -e status","nxc smb 10.0.0.5 -u admin -p \"\"","tool -p=''","tool --password '' x","tool --password=\"\"","password=''"]
STAY_REDACTED=[
    ("curl -u user:FakePw1 https://x","FakePw1"),
    ("curl -u 'DOMAIN\\user:FakePw2' https://x","FakePw2"),
    ("tool -u user:FakePw3@host","FakePw3"),
    ("curl -u admin:http://FakePw4","FakePw4"),
    ("tool -u https://user:FakePw5@host/","FakePw5"),
    ("tool -u https://user:FakePw6","FakePw6"),
    ("tool -u 'https://user:FakePw7@host:8080/a?id=1'","FakePw7"),
    ("tool -u https://FakePw8@host/","FakePw8"),
    ("tool -u https://host/a@FakePw9","FakePw9"),
    ("tool -u https://user%3AFakePw10%40host/","FakePw10"),
    ("tool -u https://host/?password=FakePw11","FakePw11"),
    ("tool -u https://host/?id=1&pass=FakePw12","FakePw12"),
    ("tool -u https://host/?sid=FakePw13","FakePw13"),
    ("tool -u https://hooks.example/T1/B2/FakePw14FakePw14FakePw14","FakePw14"),
    ("tool -u https://host/bot12345:FakePw15/send","FakePw15"),
    ("tool -u https://host\\FakePw16","FakePw16"),
    ("tool -u ftp://user:FakePw19","FakePw19"),
    ("tool --user https://host/FakePw20:FakePw20","FakePw20"),
    ("tool -u C:\\Users\\FakePw21","FakePw21"),
    ("tool -u =:FakePw22","FakePw22"),
    ("x;-u=user:FakePw23","FakePw23"),
    ("tool -p ''FakePw24","FakePw24"),
    ("tool -p '';PASSWORD=FakePw25","FakePw25"),
    ("smbclient -U =%FakePw26 //h/c","FakePw26"),
    ("tool -u "+"a"*5000+":FakePw27","FakePw27"),
    ("smbclient -U "+"a"*5000+"%FakePw28 //h/c","FakePw28"),
]
OLD_PAIR=re.compile(r"((?<![\w-])(?:-u|--user|--proxy-user)[ =]+['\"]?[^:\s'\"]+:)([^\s'\"]+)")
OLD_PERCENT=re.compile(r"((?<![\w-])-U[ =]+['\"]?[^%\s'\"]+%)([^\s'\"]+)")
def rule(label):return next(pattern for pattern,name in terminal._SECRET_PATTERNS if name==label)
class UrlAndEmptyValueTests(unittest.TestCase):
    def test_a_url_after_u_is_not_a_password(self):
        for command in PLAIN_URLS:
            self.assertEqual((command,[]),terminal.redact_secrets(command))
            self.assertEqual(command,terminal.stored_job_command(command))
            self.assertFalse(terminal._job_row([command if name=="command" else None for name in terminal._JOB_COLUMNS.split(",")])["needs_secret"],command)
            self.assertEqual([],terminal.detect_credentials("",command)["items"],command)
    def test_an_empty_value_is_not_a_secret(self):
        for command in EMPTY_VALUES:
            self.assertEqual((command,[]),terminal.redact_secrets(command))
            self.assertEqual([],terminal.detect_credentials("",command)["items"],command)
    def test_everything_else_stays_hidden(self):
        for command,secret in STAY_REDACTED:
            safe,found=terminal.redact_secrets(command)
            self.assertTrue(found,command[:80])
            self.assertNotIn(secret,safe,command[:80])
    def test_a_user_with_an_empty_password_is_unchanged(self):
        for command in ("curl -u user: https://x","curl -u 'user:' https://x"):self.assertEqual(command,terminal.redact_secrets(command)[0])
    def test_the_secret_filter_for_ai_data_uses_the_same_rule(self):
        from Cores.Services.ai_futures.processors import secrets
        self.assertEqual([],secrets.pattern_spans(PLAIN_URLS[0]))
        self.assertTrue(secrets.pattern_spans("curl -u user:FakeExamplePw9 https://x"))
    def test_random_text_differs_from_the_old_rules_only_for_plain_urls(self):
        pieces=["-u","-U","--user","--proxy-user"," "," ","=","==",":","'","\"","%","@","/","\\","?",";","(","\n","http://","https://","admin","host.example","8080","pa","C:","x","-"]
        generator=random.Random(201)
        urls=0
        for _ in range(30000):
            text="".join(generator.choice(pieces) for _ in range(generator.randint(2,14)))
            self.assertEqual([m.span() for m in OLD_PERCENT.finditer(text)],[m.span() for m in rule("user%password").finditer(text)],ascii(text))
            old=[m.span() for m in OLD_PAIR.finditer(text)];new=[m.span() for m in rule("user:password").finditer(text)]
            for span in set(old)-set(new):
                shown=text[span[0]:span[1]]
                self.assertRegex(shown,r"(?i)[ =]['\"]?https?://[^@\\]+$",ascii(text));urls+=1
            for span in set(new)-set(old):self.assertTrue(any(a<=span[0]<b for a,b in old),ascii(text))
        self.assertGreater(urls,10)
class RedactionTests(unittest.TestCase):
    def test_secrets_are_removed(self):
        for command,secret in MUST_REDACT:
            safe,found=terminal.redact_secrets(command)
            self.assertTrue(found,"expected a redaction for %r"%command)
            self.assertNotIn(secret,safe,"secret leaked from %r"%command)
            self.assertIn("[redacted]",safe)
    def test_port_specs_and_benign_commands_are_untouched(self):
        for command in MUST_PRESERVE:
            safe,found=terminal.redact_secrets(command)
            self.assertEqual(command,safe,"wrongly altered %r"%command)
            self.assertEqual([],found)
    def test_private_key_block_is_collapsed(self):
        block="-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKC\nsecretblob\n-----END RSA PRIVATE KEY-----"
        safe,found=terminal.redact_secrets(block)
        self.assertNotIn("secretblob",safe)
        self.assertIn("BEGIN RSA PRIVATE KEY",safe)
        self.assertIn("END RSA PRIVATE KEY",safe)
    def test_multiple_secrets_on_one_line(self):
        safe,found=terminal.redact_secrets("password=a1 token=b2 api_key=c3")
        for secret in ("a1","b2","c3"):self.assertNotIn(secret,safe)
        self.assertEqual(3,sum(item["count"] for item in found))
    def test_empty_and_none_are_safe(self):
        self.assertEqual(("",[]),terminal.redact_secrets(""))
        self.assertEqual(("",[]),terminal.redact_secrets(None))
    def test_audit_records_without_raising(self):
        isolated=IsolatedData()
        isolated.start()
        try:
            self.assertTrue(terminal.audit_command("mysql -p Secret1","snippet","session-1",0))
        finally:
            isolated.stop()
if __name__=="__main__":
    unittest.main()
