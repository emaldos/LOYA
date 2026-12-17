import contextlib,io,os,shutil,subprocess,sys,tempfile,time,unittest,zipfile
from unittest import mock
from _isolate import ROOT
sys.path.insert(0,os.path.join(ROOT,"tools"))
import reproducible_zip
from Cores.Update import apply_update
COMMIT_DATE="2026-12-15T10:20:31+00:00"
COMMIT_EPOCH=1797330031
def git(repository,*arguments):
    environment=dict(os.environ,GIT_AUTHOR_DATE=COMMIT_DATE,GIT_COMMITTER_DATE=COMMIT_DATE,GIT_AUTHOR_NAME="LOYA test",GIT_AUTHOR_EMAIL="test@example.invalid",GIT_COMMITTER_NAME="LOYA test",GIT_COMMITTER_EMAIL="test@example.invalid")
    environment.pop("SOURCE_DATE_EPOCH",None)
    return subprocess.run(["git","-C",repository,"-c","core.autocrlf=false","-c","commit.gpgsign=false","-c","core.hooksPath=",*arguments],env=environment,capture_output=True,check=True).stdout.decode("utf-8").strip()
def write(path,data):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"wb") as handle:handle.write(data)
class ReproducibleZipTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_reproducible_")
        self.repository=os.path.join(self.folder,"repo")
        os.makedirs(self.repository)
        git(self.repository,"init","-q")
        write(os.path.join(self.repository,"RunLOYA.py"),b"print('hi')\n")
        write(os.path.join(self.repository,"Cores","b.py"),b"value=2\n")
        write(os.path.join(self.repository,"Cores","a.py"),b"value=1\n")
        write(os.path.join(self.repository,"Assets","logo.png"),b"\x89PNG"+bytes(range(200)))
        write(os.path.join(self.repository,"tools","run.sh"),b"#!/bin/sh\necho ok\n")
        git(self.repository,"add","-A")
        git(self.repository,"update-index","--chmod=+x","tools/run.sh")
        git(self.repository,"commit","-q","-m","first")
        self.first=git(self.repository,"rev-parse","HEAD")
        self.seed=os.path.join(self.folder,"outside","cve-index.sqlite.xz")
        write(self.seed,b"\xfd7zXZ\x00"+b"seed"*100)
        self.extras={"Assets/cve/cve-index.sqlite.xz":self.seed}
        self.environment=mock.patch.dict(os.environ,{},clear=False)
        self.environment.start()
        os.environ.pop("SOURCE_DATE_EPOCH",None)
    def tearDown(self):
        self.environment.stop()
        shutil.rmtree(self.folder,ignore_errors=True)
    def build(self,name,commit=None,extras=None,compression="deflate"):return reproducible_zip.build(self.repository,commit or self.first,"LOYA-NG-v9.9.9",os.path.join(self.folder,name),self.extras if extras is None else extras,compression)
    def test_two_builds_give_the_same_bytes_even_when_file_times_change(self):
        first=self.build("one.zip")
        os.utime(self.seed,(time.time()+86400*30,time.time()+86400*30))
        for name in ("RunLOYA.py","Cores/a.py"):os.utime(os.path.join(self.repository,name),(time.time()-86400,time.time()-86400))
        second=self.build("two.zip")
        self.assertEqual(first["sha256"],second["sha256"])
        with open(first["path"],"rb") as left,open(second["path"],"rb") as right:self.assertEqual(left.read(),right.read())
    def test_entries_are_sorted_with_a_fixed_time_and_fixed_modes(self):
        result=self.build("one.zip")
        self.assertEqual(COMMIT_EPOCH,result["epoch"])
        with zipfile.ZipFile(result["path"]) as archive:
            infos=archive.infolist()
            names=[info.filename for info in infos]
            self.assertEqual(sorted(names),names)
            self.assertEqual(["LOYA-NG-v9.9.9/","LOYA-NG-v9.9.9/Assets/","LOYA-NG-v9.9.9/Assets/cve/","LOYA-NG-v9.9.9/Assets/cve/cve-index.sqlite.xz","LOYA-NG-v9.9.9/Assets/logo.png","LOYA-NG-v9.9.9/Cores/","LOYA-NG-v9.9.9/Cores/a.py","LOYA-NG-v9.9.9/Cores/b.py","LOYA-NG-v9.9.9/RunLOYA.py","LOYA-NG-v9.9.9/tools/","LOYA-NG-v9.9.9/tools/run.sh"],names)
            self.assertEqual({(2026,12,15,10,20,30)},{info.date_time for info in infos})
            self.assertEqual({3},{info.create_system for info in infos})
            modes={info.filename.split("/",1)[1]:oct(info.external_attr>>16) for info in infos}
            self.assertEqual(oct(0o100755),modes["tools/run.sh"])
            self.assertEqual(oct(0o100644),modes["Cores/a.py"])
            self.assertEqual(oct(0o100644),modes["Assets/cve/cve-index.sqlite.xz"])
            self.assertEqual(oct(0o40755),modes["Cores/"])
            self.assertEqual(zipfile.ZIP_STORED,archive.getinfo("LOYA-NG-v9.9.9/Assets/cve/cve-index.sqlite.xz").compress_type)
            self.assertEqual(zipfile.ZIP_STORED,archive.getinfo("LOYA-NG-v9.9.9/Assets/logo.png").compress_type)
            self.assertEqual(zipfile.ZIP_DEFLATED,archive.getinfo("LOYA-NG-v9.9.9/Cores/a.py").compress_type)
            self.assertEqual(b"",archive.comment)
            self.assertEqual(b"value=1\n",archive.read("LOYA-NG-v9.9.9/Cores/a.py"))
            self.assertFalse(any(info.extra for info in infos))
        with open(result["path"],"rb") as handle:raw=handle.read()
        for machine_path in (self.folder,self.folder.replace("\\","/"),os.path.dirname(self.seed),os.path.expanduser("~")):self.assertNotIn(machine_path.encode("utf-8"),raw)
    def test_another_commit_or_extra_file_changes_the_bytes(self):
        first=self.build("one.zip")
        write(os.path.join(self.repository,"Cores","a.py"),b"value=3\n")
        git(self.repository,"commit","-q","-am","second")
        self.assertNotEqual(first["sha256"],self.build("two.zip",git(self.repository,"rev-parse","HEAD"))["sha256"])
        write(self.seed,b"\xfd7zXZ\x00"+b"other"*100)
        self.assertNotEqual(first["sha256"],self.build("three.zip")["sha256"])
    def test_the_working_tree_and_line_ending_settings_do_not_leak_in(self):
        first=self.build("one.zip")
        write(os.path.join(self.repository,"Cores","a.py"),b"value=1\r\nnot committed\r\n")
        write(os.path.join(self.repository,"Cores","untracked.py"),b"x=1\n")
        second=self.build("two.zip")
        self.assertEqual(first["sha256"],second["sha256"])
    def test_source_date_epoch_sets_the_time(self):
        os.environ["SOURCE_DATE_EPOCH"]="1700000000"
        result=self.build("one.zip")
        self.assertEqual(1700000000,result["epoch"])
        with zipfile.ZipFile(result["path"]) as archive:self.assertEqual((2023,11,14,22,13,20),archive.infolist()[0].date_time)
        os.environ["SOURCE_DATE_EPOCH"]="10"
        self.assertEqual(reproducible_zip.DOS_EPOCH,self.build("two.zip")["epoch"])
    def test_stored_mode_compresses_nothing(self):
        result=self.build("one.zip",compression="stored")
        with zipfile.ZipFile(result["path"]) as archive:self.assertEqual({zipfile.ZIP_STORED},{info.compress_type for info in archive.infolist()})
        self.assertEqual(result["sha256"],self.build("two.zip",compression="stored")["sha256"])
    def test_bad_extras_are_refused(self):
        with self.assertRaisesRegex(reproducible_zip.BuildError,"already in the commit"):self.build("one.zip",extras={"Cores/a.py":self.seed})
        for name in ("../evil.py","/abs.py","C:/x.py","a//b.py","a\\b.py"):
            with self.assertRaises(reproducible_zip.BuildError,msg=name):self.build("one.zip",extras={name:self.seed})
        with self.assertRaisesRegex(reproducible_zip.BuildError,"NAME=PATH"):reproducible_zip.parse_extras(["no-separator"])
        self.assertFalse(os.path.exists(os.path.join(self.folder,"one.zip")))
    def test_a_symbolic_link_is_refused(self):
        object_id=subprocess.run(["git","-C",self.repository,"hash-object","-w","--stdin"],input=b"Cores/a.py",capture_output=True,check=True).stdout.decode("ascii").strip()
        git(self.repository,"update-index","--add","--cacheinfo","120000,"+object_id+",link.py")
        git(self.repository,"commit","-q","-m","link")
        with self.assertRaisesRegex(reproducible_zip.BuildError,"symbolic link"):self.build("one.zip",git(self.repository,"rev-parse","HEAD"))
    def test_the_updater_extracts_the_zip_to_the_committed_bytes(self):
        result=self.build("one.zip")
        target=os.path.join(self.folder,"extracted")
        apply_update._safe_extract(result["path"],target)
        with open(os.path.join(target,"LOYA-NG-v9.9.9","Cores","b.py"),"rb") as handle:self.assertEqual(b"value=2\n",handle.read())
        with open(os.path.join(target,"LOYA-NG-v9.9.9","Assets","cve","cve-index.sqlite.xz"),"rb") as handle,open(self.seed,"rb") as seed:self.assertEqual(seed.read(),handle.read())
    def test_check_builds_twice_and_reports_the_same_hash(self):
        result=reproducible_zip.check(self.repository,self.first,"LOYA-NG-v9.9.9",self.extras,"deflate",os.path.join(self.folder,"check"))
        self.assertTrue(result["same"])
        self.assertEqual(result["sha256"],result["second_sha256"])
        self.assertEqual(self.build("one.zip")["sha256"],result["sha256"])
        self.assertIn("zlib",result)
        self.assertFalse(os.path.isdir(os.path.join(self.folder,"check","build-1","extras")))
    def test_the_command_line_check_exits_zero_when_the_bytes_match(self):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):code=reproducible_zip.main(["check","--repo",self.repository,"--commit",self.first,"--prefix","LOYA-NG-v9.9.9","--out",os.path.join(self.folder,"cli"),"--extra","Assets/cve/cve-index.sqlite.xz="+self.seed])
        self.assertEqual(0,code,output.getvalue())
        self.assertIn("SAME: the zip is reproducible",output.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):self.assertEqual(2,reproducible_zip.main(["build","--repo",self.repository]))
if __name__=="__main__":unittest.main()
