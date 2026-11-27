import contextlib,io,os,shutil,subprocess,sys,tempfile,unittest
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,"tools"))
import secret_scan
ANTHROPIC_KEY="sk-ant-"+"api03"+"Q7mZ"*8
AWS_KEY_ID="AKIA"+"Q7MZ"*4
GITHUB_TOKEN="ghp"+"_"+"Q7mZ"*9
PRIVATE_HEADER="-----BEGIN "+"RSA PRIVATE KEY-----"
class SecretScanRepo(unittest.TestCase):
    def setUp(self):
        self.repo=tempfile.mkdtemp(prefix="loya_secret_scan_")
        self.previous=os.getcwd()
        os.chdir(self.repo)
        self.git("init","-q")
        self.git("config","user.email","scan@example.com")
        self.git("config","user.name","scan")
        self.git("config","core.autocrlf","false")
        self.write("README.md","clean\n")
        self.git("add","README.md")
        self.git("commit","-q","-m","base")
    def tearDown(self):
        os.chdir(self.previous)
        shutil.rmtree(self.repo,ignore_errors=True)
    def git(self,*arguments):
        return subprocess.run(["git"]+list(arguments),check=True,capture_output=True).stdout.decode()
    def write(self,path,text):
        folder=os.path.dirname(path)
        if folder:os.makedirs(folder,exist_ok=True)
        with open(path,"w",encoding="utf-8",newline="\n") as handle:handle.write(text)
    def stage(self,path,text):
        self.write(path,text)
        self.git("add","-f",path)
    def scan(self,*arguments):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):code=secret_scan.main(list(arguments))
        return code,output.getvalue()
class StagedScanTests(SecretScanRepo):
    def test_clean_changes_pass(self):
        self.stage("Cores/service.py","def lookup(target):\n    return target\n")
        self.assertEqual(0,self.scan("--staged")[0])
    def test_real_looking_keys_are_refused_with_file_and_line(self):
        self.stage("Cores/config.py","name=1\nkey='"+ANTHROPIC_KEY+"'\naws='"+AWS_KEY_ID+"'\ntoken='"+GITHUB_TOKEN+"'\n")
        code,output=self.scan("--staged")
        self.assertEqual(1,code)
        for expected in ("Cores/config.py:2  Anthropic API key","Cores/config.py:3  AWS access key id","Cores/config.py:4  GitHub token"):self.assertIn(expected,output)
    def test_the_full_secret_is_never_printed(self):
        self.stage("notes.txt",ANTHROPIC_KEY+"\n")
        output=self.scan("--staged")[1]
        self.assertNotIn(ANTHROPIC_KEY,output)
        self.assertIn(ANTHROPIC_KEY[:8]+"...",output)
    def test_values_marked_fake_pass_anywhere(self):
        self.stage("Cores/sample.py","key='sk-ant-api03-FAKE-"+"Q7mZ"*8+"'\naws='AKIAEXAMPLE"+"Q7MZQ"+"'\n")
        self.assertEqual(0,self.scan("--staged")[0])
    def test_a_fake_word_elsewhere_on_the_line_does_not_hide_a_real_key(self):
        self.stage("Cores/config.py","key='"+ANTHROPIC_KEY+"'  # test\n")
        self.assertEqual(1,self.scan("--staged")[0])
    def test_private_key_blocks_are_refused_outside_tests(self):
        self.stage("deploy/server.txt",PRIVATE_HEADER+"\nMIIB\n")
        code,output=self.scan("--staged")
        self.assertEqual(1,code)
        self.assertIn("private key block",output)
    def test_private_key_blocks_under_tests_pass(self):
        self.stage("tests/fixture_key.txt",PRIVATE_HEADER+"\nMIIB\n")
        self.assertEqual(0,self.scan("--staged")[0])
    def test_sensitive_files_are_refused(self):
        for path in ("Data/Note_LOYA_V1.db",".env","config/.env.local","certs/server.pem","home/id_rsa","Backups/b.loyabak",".claude/settings.local.json","agent/.credentials.json"):
            with self.subTest(path=path):
                self.git("reset","-q")
                self.stage(path,"content\n")
                code,output=self.scan("--staged")
                self.assertEqual(1,code,output)
                self.assertIn(path,output)
    def test_fixtures_may_hold_key_files(self):
        self.stage("tests/fixtures/scans/cert.pem","not a real key\n")
        self.assertEqual(0,self.scan("--staged")[0])
    def test_deleted_files_are_not_scanned(self):
        self.stage("Cores/config.py","key='"+ANTHROPIC_KEY+"'\n")
        self.git("commit","-q","--no-verify","-m","mistake")
        self.git("rm","-q","Cores/config.py")
        self.assertEqual(0,self.scan("--staged")[0])
class RangeAndTreeScanTests(SecretScanRepo):
    def test_range_scans_only_the_new_commits(self):
        self.stage("Cores/config.py","key='"+ANTHROPIC_KEY+"'\n")
        self.git("commit","-q","--no-verify","-m","leak")
        self.assertEqual(1,self.scan("--range","HEAD~1..HEAD")[0])
        self.stage("Cores/other.py","x=1\n")
        self.git("commit","-q","-m","clean")
        self.assertEqual(0,self.scan("--range","HEAD~1..HEAD")[0])
    def test_tree_scan_finds_committed_secrets_and_files(self):
        self.stage("Cores/config.py","key='"+AWS_KEY_ID+"'\n")
        self.stage("Data/settings.json","{}\n")
        self.git("commit","-q","--no-verify","-m","leak")
        code,output=self.scan("--all")
        self.assertEqual(1,code)
        self.assertIn("Cores/config.py:1  AWS access key id",output)
        self.assertIn("Data/settings.json  sensitive file",output)
@unittest.skipUnless(shutil.which("sh"),"needs a POSIX sh to run the hook")
class PreCommitHookTests(SecretScanRepo):
    def setUp(self):
        super().setUp()
        os.makedirs("tools",exist_ok=True)
        shutil.copy(os.path.join(ROOT,"tools","secret_scan.py"),os.path.join("tools","secret_scan.py"))
        os.makedirs(".githooks",exist_ok=True)
        shutil.copy(os.path.join(ROOT,".githooks","pre-commit"),os.path.join(".githooks","pre-commit"))
        self.git("config","core.hooksPath",".githooks")
    def commit(self):
        return subprocess.run(["git","commit","-q","-m","change"],capture_output=True)
    def test_the_hook_blocks_a_commit_with_a_key(self):
        self.stage("Cores/config.py","key='"+ANTHROPIC_KEY+"'\n")
        result=self.commit()
        self.assertNotEqual(0,result.returncode)
        self.assertIn("refused",result.stdout.decode()+result.stderr.decode())
        self.assertEqual("base\n",self.git("log","-1","--format=%s"))
    def test_the_hook_lets_a_clean_commit_through(self):
        self.stage("Cores/service.py","x=1\n")
        self.assertEqual(0,self.commit().returncode)
class RepositoryIsCleanTests(unittest.TestCase):
    def test_the_hook_file_is_wired_to_the_scanner(self):
        with open(os.path.join(ROOT,".githooks","pre-commit"),encoding="utf-8") as handle:hook=handle.read()
        self.assertIn("tools/secret_scan.py\" --staged",hook)
        self.assertNotIn("\r",hook)
if __name__=="__main__":
    unittest.main()
