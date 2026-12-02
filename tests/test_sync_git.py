import os,subprocess,sys,unittest
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _sync_devices import PASSPHRASE,SyncCase
from Cores.Services.projects import store as project_store
from Cores.Services.sync import git_transport
from Cores.Services.sync import service as sync_service
ISOLATED_GIT={"GIT_CONFIG_GLOBAL":os.devnull,"GIT_CONFIG_NOSYSTEM":"1"}
def git(arguments,cwd):
    result=subprocess.run(["git","-c","user.name=Seed","-c","user.email=seed@localhost"]+arguments,cwd=cwd,capture_output=True,text=True,env=dict(os.environ,**ISOLATED_GIT))
    if result.returncode:raise AssertionError(result.stderr)
    return result.stdout
@unittest.skipUnless(git_transport.available(),"git is not installed")
class GitTransport(SyncCase):
    devices=("a","b")
    def setUp(self):
        self.environment=mock.patch.dict(os.environ,ISOLATED_GIT)
        self.environment.start()
        super().setUp()
        self.bare=os.path.join(self.share,"team.git")
        git(["init","--bare","-b","main",self.bare],self.share)
        seed=os.path.join(self.share,"seed")
        git(["clone",self.bare,seed],self.share)
        with open(os.path.join(seed,"README.md"),"w",encoding="utf-8") as handle:handle.write("team\n")
        git(["add","README.md"],seed);git(["commit","-m","seed"],seed);git(["push","origin","HEAD:main"],seed)
        self.copy_a=os.path.join(self.share,"alice");self.copy_b=os.path.join(self.share,"bob")
        git(["clone",self.bare,self.copy_a],self.share);git(["clone",self.bare,self.copy_b],self.share)
    def tearDown(self):
        super().tearDown()
        self.environment.stop()
    def test_exchange_through_a_local_bare_repository(self):
        self.use("a")
        with open(os.path.join(self.copy_a,"scratch.txt"),"w",encoding="utf-8") as handle:handle.write("operator work in progress\n")
        project=project_store.create({"name":"Acme 2026","client":"Acme Ltd"})
        space=sync_service.create(project["id"],self.copy_a,PASSPHRASE,{"transport":"git","device_label":"Alice"})
        self.assertEqual("git",space["transport"])
        self.assertIn("loya-sync/"+space["uid"],git(["log","--name-only","--format=%s","main"],self.bare))
        self.assertIn("?? scratch.txt",git(["status","--porcelain"],self.copy_a))
        self.use("b")
        joined=sync_service.join(self.copy_b,PASSPHRASE,{"transport":"git","device_label":"Bob"})
        project_b=project_store.by_uid(project["uid"])
        self.assertEqual("Acme Ltd",project_b["client"])
        project_store.update(project_b["id"],{"client":"Acme Group"})
        sync_service.sync_now(joined["id"])
        self.use("a")
        sync_service.sync_now(space["id"])
        self.assertEqual("Acme Group",project_store.get(project["id"])["client"])
        for copy in (self.copy_a,self.copy_b):
            with open(os.path.join(copy,".git","config"),encoding="utf-8") as handle:config=handle.read()
            self.assertNotIn("credential",config)
        names=git(["log","--name-only","--format=","main"],self.bare)
        self.assertNotIn("scratch.txt",names)
    def test_a_plain_folder_is_refused_for_git_mode(self):
        plain=os.path.join(self.share,"plain")
        os.makedirs(plain)
        project=project_store.create({"name":"Plain"})
        with self.assertRaises(git_transport.GitError):sync_service.create(project["id"],plain,PASSPHRASE,{"transport":"git"})
    def test_credentials_in_output_are_scrubbed(self):
        self.assertEqual("fatal: https://***@example.invalid/x.git",git_transport.scrub("fatal: https://user:token@example.invalid/x.git"))
if __name__=="__main__":unittest.main()
