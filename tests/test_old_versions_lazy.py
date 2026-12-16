import os,shutil,tempfile,unittest
from unittest import mock
import _isolate
from Cores.Update import backup_restore,health_check
STUBS=("_ensure_dir","_load_json_checked","_load_settings_checked","_ensure_targets_file","_ensure_version_info","_normalize_update_state","_check_update_runtime_state","_check_database","_write_json")
class Case(unittest.TestCase):
    def setUp(self):
        self.root=tempfile.mkdtemp(prefix="loya_old_versions_")
        self.addCleanup(shutil.rmtree,self.root,True)
        self.folder=os.path.join(self.root,"Cores","Update","OldVersions")
        os.makedirs(os.path.dirname(self.folder))
class BackupRestoreTests(Case):
    def test_asking_for_the_path_creates_nothing(self):
        self.assertEqual(os.path.realpath(self.folder),os.path.realpath(str(backup_restore.old_versions_dir(self.root))))
        self.assertFalse(os.path.exists(self.folder))
    def test_listing_and_trimming_snapshots_create_nothing(self):
        self.assertEqual([],backup_restore.list_code_snapshots(root_dir=self.root))
        self.assertEqual((0,0),backup_restore.trim_code_snapshots(keep=2,root_dir=self.root))
        self.assertFalse(os.path.exists(self.folder))
    def test_a_custom_folder_is_not_created_by_a_read(self):
        custom=os.path.join(self.root,"elsewhere")
        self.assertEqual([],backup_restore.list_code_snapshots(root_dir=self.root,out_dir=custom))
        self.assertFalse(os.path.exists(custom))
    def test_a_code_snapshot_creates_the_folder(self):
        with open(os.path.join(self.root,"LOYA_NG.py"),"w",encoding="utf-8") as handle:handle.write("print(1)\n")
        with mock.patch.object(backup_restore,"_log_update"):made=backup_restore.create_code_snapshot(version="1.0.0",reason="test",root_dir=self.root)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(os.path.isfile(made["path"]))
        self.assertEqual(os.path.realpath(self.folder),os.path.realpath(os.path.dirname(made["path"])))
        self.assertEqual(1,len(backup_restore.list_code_snapshots(root_dir=self.root)))
    def test_create_makes_the_folder_on_request(self):
        backup_restore.old_versions_dir(self.root,create=True)
        self.assertTrue(os.path.isdir(self.folder))
class HealthCheckTests(Case):
    def run_check(self):
        created=[]
        def ensure(path,label,report):created.append(os.path.realpath(path))
        stubs={name:mock.DEFAULT for name in STUBS}
        with mock.patch.multiple(health_check,**stubs) as patched,mock.patch.object(health_check,"old_versions_dir",lambda:self.folder),mock.patch.object(health_check,"running_elevated",return_value=False):
            patched["_ensure_dir"].side_effect=ensure
            patched["_load_json_checked"].return_value={}
            patched["_ensure_version_info"].return_value="1.0.4"
            patched["_normalize_update_state"].return_value=({},False)
            return health_check.run_health_check(),created
    def test_the_start_check_does_not_create_the_folder(self):
        report,created=self.run_check()
        self.assertFalse(os.path.exists(self.folder))
        self.assertNotIn(os.path.realpath(self.folder),created)
    def test_a_missing_folder_is_information_only(self):
        report,created=self.run_check()
        self.assertEqual([health_check.OLD_VERSIONS_INFO],report.info)
        self.assertEqual([],report.errors);self.assertEqual([],report.warnings);self.assertEqual([],report.repairs)
        self.assertFalse(report.fatal);self.assertFalse(report.has_notice())
        self.assertIn(health_check.OLD_VERSIONS_INFO,report.notice_text())
        self.assertNotIn("warnings",report.notice_text().lower())
    def test_an_existing_folder_gives_no_information_line(self):
        os.makedirs(self.folder)
        report,created=self.run_check()
        self.assertEqual([],report.info)
        self.assertEqual("Startup health check completed.",report.notice_text())
    def test_a_read_only_install_does_not_fail_the_start_check(self):
        real=os.makedirs
        def refuse(path,*arguments,**keywords):
            if os.path.realpath(path)==os.path.realpath(self.folder):raise PermissionError(13,"Read-only file system",path)
            return real(path,*arguments,**keywords)
        with mock.patch.object(os,"makedirs",refuse):report,created=self.run_check()
        self.assertFalse(report.fatal)
        self.assertEqual([health_check.OLD_VERSIONS_INFO],report.info)
    def test_information_is_kept_when_reports_merge(self):
        first=health_check.HealthReport();second=health_check.HealthReport(info=["one"])
        self.assertEqual(["one"],first.merge(second).info)
if __name__=="__main__":
    unittest.main()
