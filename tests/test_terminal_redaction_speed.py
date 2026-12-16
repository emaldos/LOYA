import random,time,unittest
import _isolate
from Cores.Services import terminal_service as terminal
KILOBYTE=1024
MEGABYTE=1024*KILOBYTE
FLAG_SECONDS=0.5
WHOLE_SECONDS=1.0
SMALL_SECONDS=0.25
NO_MATCH_FLOODS=["sshpass -P ","sshpass -v ","sshpass -P x ","sshpass ","7z ","mysql ","hydra\t","mysql x ","az\tlogin ","mysql.exe ","docker login ","docker  ","mysql"+" "*300,"cme "+"x "*120,"mysql -p\n","oc\n","a mysql","mongo","bloodhound-python "]
SPARSE_FLOODS=["7z "*85+";-p x\n","7z "*85+"-p x\n","7z "*90+"-p x\n","mysql -p x "+"a"*200+" ","-p=''","-p 1","a"*300+" -p x "]
DENSE_FLOODS=["7z -p ","mysql -p x ","-p ","sshpass -p x ","az login -p x ","7z ;-p x ","sshpass -P sshpass -P a -p x ","-p 1,","mysql -p ''"]
TOKENS=["mysql","mysqldump","sshpass","sshpass.exe","7z","7za","docker","login","az","oc","hydra","cme","bloodhound-python","mysql.exe","-p","-p","-p","-P","-v","-e","-u","root","x","Secret1","123456","80,443","1-65535","''",'""',"=","==",";","|","&","\n","\n"," "," "," ","  ","\t","a"*40,"b"*130,"/","."," -p","-p=","-px","-p-","-","$","login.exe","-pmysql","sshpassx","x/sshpass","-Psshpass","mysql-p"]
GAPS=[" "," "," ","","\t","\n"]
def flag_rule():return next(pattern for pattern,label in terminal._SECRET_PATTERNS if label=="password flag")
def fill(unit,size):return (unit*(size//len(unit)+1))[:size]
def keep(found):return found.group(1)+"[redacted]"
def best_seconds(action,rounds=2):
    best=None
    for _ in range(rounds):
        start=time.perf_counter();action();took=time.perf_counter()-start
        best=took if best is None or took<best else best
    return best
def spans(pattern,text):return [(found.span(),found.span(1),found.span(2)) for found in pattern.finditer(text)]
class PasswordFlagSpeedTests(unittest.TestCase):
    def setUp(self):
        self.rule=flag_rule()
        self.sparse_max=self.rule.sparse_max
        self.waste_max=terminal._FLAG_WASTE_MAX
    def tearDown(self):
        self.rule.sparse_max=self.sparse_max
        terminal._FLAG_WASTE_MAX=self.waste_max
    def test_hostile_floods_stay_fast(self):
        for unit in NO_MATCH_FLOODS+SPARSE_FLOODS:
            text=fill(unit,64*KILOBYTE)
            self.assertLess(best_seconds(lambda:self.rule.subn(keep,text)),SMALL_SECONDS,"64 KB of %r"%unit[:24])
        for unit in NO_MATCH_FLOODS+SPARSE_FLOODS:
            text=fill(unit,MEGABYTE)
            self.assertLess(best_seconds(lambda:self.rule.subn(keep,text)),FLAG_SECONDS,"1 MB of %r"%unit[:24])
            self.assertLess(best_seconds(lambda:terminal.redact_secrets(text)),WHOLE_SECONDS,"redact_secrets on 1 MB of %r"%unit[:24])
    def test_floods_of_real_flags_grow_in_line_with_their_size(self):
        for unit in DENSE_FLOODS:
            quarter=fill(unit,MEGABYTE//4);whole=fill(unit,MEGABYTE)
            small=best_seconds(lambda:self.rule.subn(keep,quarter))
            large=best_seconds(lambda:self.rule.subn(keep,whole))
            self.assertLess(large,small*6+0.25,"%r took %.3f s for 256 KB and %.3f s for 1 MB"%(unit[:24],small,large))
    def test_the_fast_path_finds_what_the_plain_pattern_finds(self):
        chooser=random.Random(20261217)
        for round_number in range(9000):
            self.rule.sparse_max=chooser.choice([0,3,self.sparse_max,self.sparse_max])
            terminal._FLAG_WASTE_MAX=chooser.choice([0,300,600,self.waste_max])
            length=chooser.randint(1,40) if round_number%30 else chooser.randint(200,600)
            text="".join(chooser.choice(TOKENS)+chooser.choice(GAPS) for _ in range(length))
            self.assertEqual(spans(self.rule.full,text),spans(self.rule,text),ascii(text))
            self.assertEqual(self.rule.full.subn(keep,text),self.rule.subn(keep,text),ascii(text))
            self.assertEqual(self.rule.full.sub(r"\1<x>",text),self.rule.sub(r"\1<x>",text),ascii(text))
            first=self.rule.full.search(text);found=self.rule.search(text)
            self.assertEqual(first and first.span(),found and found.span(),ascii(text))
    def test_floods_give_the_same_result_as_the_plain_pattern(self):
        for unit in SPARSE_FLOODS+DENSE_FLOODS+["mysql ","7z "]:
            text=fill(unit,48*KILOBYTE)
            self.assertEqual(self.rule.full.subn(keep,text),self.rule.subn(keep,text),ascii(unit[:24]))
    def test_the_pattern_text_is_unchanged(self):
        self.assertEqual(r"(?<![\w.-])(?:sshpass(?:\.exe)?(?:\s+-(?:v|P\s*\S+))*\s+|(?:mysql(?:dump|admin|show|import|check|pump|slap)?|mariadb(?:-dump|-admin|-check|-import|-show)?|x?hydra|medusa|nxc|netexec|crackmapexec|cme|evil-winrm|smbmap|enum4linux(?:-ng)?|rdesktop|mongo(?:sh|dump|restore|export|import)?|bloodhound-python|certipy(?:-ad)?|ldapdomaindump|7z[ar]?|(?:un)?rar|(?:docker|podman|az|oc)\s+login)(?:\.exe)?(?=\s)[^\n|;&]{0,256}?)",terminal._PASSWORD_FLAG_TOOLS)
    def test_counted_replacement_stops_at_the_count(self):
        text="mysql -p one 7z x;-p two -p three"
        for count in (1,2):
            for waste in (0,self.waste_max):
                terminal._FLAG_WASTE_MAX=waste
                self.assertEqual(self.rule.full.subn(keep,text,count),self.rule.subn(keep,text,count))
if __name__=="__main__":
    unittest.main()
