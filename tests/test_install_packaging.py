import importlib.util,json,os,shutil,stat,sys,tempfile,unittest
from _isolate import ROOT
sys.path.insert(0,os.path.join(ROOT,"Install"))
import package_files
import windows_installer
def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
build_deb=load_module("build_deb_under_test",os.path.join(ROOT,"tools","build_deb.py"))
launcher=load_module("loya_ng_launcher_under_test",os.path.join(ROOT,"Install","linux","loya_ng_launcher.py"))
def write(root,relative_path,text="x"):
    path=os.path.join(root,*relative_path.split("/"))
    os.makedirs(os.path.dirname(path),exist_ok=True)
    with open(path,"w",encoding="utf-8") as handle:handle.write(text)
    return path
def fake_release(root,version="3.2.0"):
    for relative_path in ("RunLOYA.py","LOYA_NG.py","Requirements.json","LICENSE","UI/windows/main.html","UI/js/bridge.js","Cores/Update/apply_update.py","Assets/logox.ico","Assets/logox_256.png","Install/package_files.py","Install/windows_installer.py","Install/linux/loya_ng_launcher.py","Install/linux/loya-ng.desktop","Install/linux/postinst","Install/linux/postrm","Docs/HISTORY.md"):write(root,relative_path,relative_path)
    write(root,"Cores/Update/CurrentVersion.info",version)
    for relative_path in ("Data/settings.json","Logs/app.log","Backups/one/x.db",".venv_windows/Scripts/python.exe","Cores/__pycache__/x.cpython-313.pyc","Cores/Update/OldVersions/3.0.0/x.py","Cores/Update/state.json","Docs/Internal Documents/plan.md","UI/js/appearance-boot.js","tests/test_x.py",".git/HEAD",".env.local"):write(root,relative_path)
class FakeRegistry:
    def __init__(self):self.values=None
    def write(self,values):self.values=dict(values)
    def read(self):return self.values
    def delete(self):
        existed=self.values is not None
        self.values=None
        return existed
class PackageFilesTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_install_test_")
        self.addCleanup(shutil.rmtree,self.folder,True)
        self.source=os.path.join(self.folder,"release")
        fake_release(self.source)
    def test_shipped_files_leave_out_user_data_and_build_output(self):
        files=package_files.shipped_files(self.source)
        self.assertIn("RunLOYA.py",files)
        self.assertIn("Install/linux/postrm",files)
        self.assertIn("Cores/Update/CurrentVersion.info",files)
        for relative_path in files:
            with self.subTest(path=relative_path):
                self.assertFalse(relative_path.split("/")[0] in ("Data","Logs","Backups",".venv_windows","tests",".git"))
                self.assertNotIn("__pycache__",relative_path)
                self.assertFalse(relative_path.startswith(("Cores/Update/OldVersions","Docs/Internal Documents")))
                self.assertNotIn(relative_path,("Cores/Update/state.json","UI/js/appearance-boot.js",".env.local"))
    def test_version_tuple(self):
        self.assertEqual((3,10,2),package_files.version_tuple("3.10.2\n"))
        self.assertEqual((0,0,0),package_files.version_tuple("dev"))
        self.assertLess(package_files.version_tuple("3.9.9"),package_files.version_tuple("3.10.0"))
    def test_sync_removes_files_dropped_by_a_new_version_and_keeps_data(self):
        target=os.path.join(self.folder,"installed")
        package_files.sync_tree(self.source,target,package_files.shipped_files(self.source))
        write(target,"Data/settings.json","mine")
        os.remove(os.path.join(self.source,"Docs","HISTORY.md"))
        write(self.source,"UI/js/new.js","new")
        result=package_files.sync_tree(self.source,target,package_files.shipped_files(self.source))
        self.assertEqual(1,result["removed"])
        self.assertFalse(os.path.exists(os.path.join(target,"Docs")))
        self.assertTrue(os.path.isfile(os.path.join(target,"UI","js","new.js")))
        with open(os.path.join(target,"Data","settings.json"),encoding="utf-8") as handle:self.assertEqual("mine",handle.read())
    def test_sync_skips_unchanged_files(self):
        target=os.path.join(self.folder,"installed")
        files=package_files.shipped_files(self.source)
        first=package_files.sync_tree(self.source,target,files)
        second=package_files.sync_tree(self.source,target,files)
        self.assertEqual(len(files),first["copied"])
        self.assertEqual(0,second["copied"])
    def test_remove_installed_refuses_a_folder_without_manifest(self):
        stranger=os.path.join(self.folder,"stranger")
        write(stranger,"keep.txt")
        with self.assertRaises(FileNotFoundError):package_files.remove_installed(stranger,keep_user_data=False)
        self.assertTrue(os.path.isfile(os.path.join(stranger,"keep.txt")))
    def test_remove_file_never_leaves_the_root(self):
        target=os.path.join(self.folder,"installed")
        outside=write(self.folder,"outside.txt")
        os.makedirs(target)
        self.assertFalse(package_files.remove_file(target,"../outside.txt"))
        self.assertTrue(os.path.isfile(outside))
    def test_app_running_reads_the_pid_file(self):
        target=os.path.join(self.folder,"installed")
        self.assertFalse(package_files.app_running(target))
        write(target,"Data/loya.pid",str(os.getpid()))
        self.assertTrue(package_files.app_running(target))
        write(target,"Data/loya.pid","not a pid")
        self.assertFalse(package_files.app_running(target))
class WindowsInstallerTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_install_test_")
        self.addCleanup(shutil.rmtree,self.folder,True)
        self.source=os.path.join(self.folder,"release")
        fake_release(self.source)
        self.prefix=os.path.join(self.folder,"Programs","LOYA NG")
        self.start_menu=os.path.join(self.folder,"Start Menu")
        self.registry=FakeRegistry()
        self.links=[]
    def fake_shortcut(self,link_path,target,arguments,working_directory,icon):
        self.links.append((link_path,target,arguments,working_directory,icon))
        write(os.path.dirname(link_path),os.path.basename(link_path),"lnk")
    def install(self):
        return windows_installer.install(self.prefix,start_menu=self.start_menu,registry=self.registry,shortcut=self.fake_shortcut,source=self.source,python="C:/Python/python.exe")
    def test_install_copies_files_adds_shortcut_and_uninstall_entry(self):
        result=self.install()
        self.assertEqual("3.2.0",result["version"])
        self.assertTrue(os.path.isfile(os.path.join(self.prefix,"RunLOYA.py")))
        self.assertFalse(os.path.exists(os.path.join(self.prefix,"Data")))
        self.assertFalse(os.path.exists(os.path.join(self.prefix,"tests")))
        link,target,arguments,working_directory,icon=self.links[0]
        self.assertEqual(os.path.join(self.start_menu,"LOYA NG.lnk"),link)
        self.assertEqual("C:/Python/python.exe",target)
        self.assertIn(os.path.join(self.prefix,"RunLOYA.py"),arguments)
        self.assertEqual(self.prefix,working_directory)
        values=self.registry.values
        self.assertEqual("LOYA NG",values["DisplayName"])
        self.assertEqual("3.2.0",values["DisplayVersion"])
        self.assertEqual(self.prefix,values["InstallLocation"])
        self.assertIn("windows_installer.py\" uninstall --prefix",values["UninstallString"])
        self.assertTrue(values["QuietUninstallString"].endswith("--quiet"))
        self.assertIsInstance(values["EstimatedSize"],int)
    def test_uninstall_keeps_user_data_by_default(self):
        self.install()
        write(self.prefix,"Data/Note_LOYA_V1.db","db")
        write(self.prefix,"Backups/b/x","b")
        write(self.prefix,".venv_windows/Scripts/python.exe")
        write(self.prefix,"Cores/__pycache__/a.pyc")
        result=windows_installer.uninstall(self.prefix,start_menu=self.start_menu,registry=self.registry)
        self.assertEqual(["Data","Backups"],result["kept"])
        self.assertTrue(result["shortcut_removed"])
        self.assertTrue(result["registry_removed"])
        self.assertIsNone(self.registry.values)
        self.assertEqual(["Backups","Data"],sorted(os.listdir(self.prefix)))
        self.assertFalse(os.path.exists(os.path.join(self.start_menu,"LOYA NG.lnk")))
    def test_reinstall_over_kept_data(self):
        self.install()
        write(self.prefix,"Data/Note_LOYA_V1.db","db")
        windows_installer.uninstall(self.prefix,start_menu=self.start_menu,registry=self.registry)
        result=self.install()
        self.assertTrue(os.path.isfile(os.path.join(self.prefix,"RunLOYA.py")))
        self.assertTrue(os.path.isfile(os.path.join(self.prefix,"Data","Note_LOYA_V1.db")))
        self.assertEqual(self.prefix,result["prefix"])
    def test_uninstall_with_remove_data_deletes_the_folder(self):
        self.install()
        write(self.prefix,"Data/Note_LOYA_V1.db","db")
        windows_installer.uninstall(self.prefix,start_menu=self.start_menu,registry=self.registry,remove_data=True)
        self.assertFalse(os.path.exists(self.prefix))
        self.assertTrue(os.path.isdir(os.path.dirname(self.prefix)))
    def test_install_refuses_a_foreign_folder_and_its_own_source(self):
        write(self.prefix,"someone.txt")
        with self.assertRaises(ValueError):self.install()
        with self.assertRaises(ValueError):windows_installer.install(os.path.join(self.source,"inner"),start_menu=self.start_menu,registry=self.registry,shortcut=self.fake_shortcut,source=self.source)
        self.assertIsNone(self.registry.values)
    def test_install_refuses_while_the_app_runs(self):
        self.install()
        write(self.prefix,"Data/loya.pid",str(os.getpid()))
        with self.assertRaises(RuntimeError):self.install()
        with self.assertRaises(RuntimeError):windows_installer.uninstall(self.prefix,start_menu=self.start_menu,registry=self.registry)
    @unittest.skipUnless(os.name=="nt","Windows shortcut")
    def test_real_shortcut_is_written(self):
        link=os.path.join(self.folder,"Test LOYA.lnk")
        windows_installer.create_shortcut(link,sys.executable,'"x.py"',self.folder,os.path.join(ROOT,"Assets","logox.ico"))
        self.assertTrue(os.path.getsize(link)>0)
class DebPackageTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_deb_test_")
        self.addCleanup(shutil.rmtree,self.folder,True)
        self.source=os.path.join(self.folder,"release")
        fake_release(self.source)
        self.staging=os.path.join(self.folder,"staging")
    def test_stage_lays_out_the_package(self):
        info=build_deb.stage(self.source,self.staging)
        self.assertEqual("3.2.0",info["version"])
        app=os.path.join(self.staging,"opt","loya-ng")
        self.assertTrue(os.path.isfile(os.path.join(app,"RunLOYA.py")))
        self.assertFalse(os.path.exists(os.path.join(app,"Data")))
        for relative_path in ("usr/bin/loya-ng","usr/share/applications/loya-ng.desktop","usr/share/icons/hicolor/256x256/apps/loya-ng.png","usr/share/doc/loya-ng/copyright","DEBIAN/control","DEBIAN/postinst","DEBIAN/postrm"):
            with self.subTest(path=relative_path):self.assertTrue(os.path.isfile(os.path.join(self.staging,*relative_path.split("/"))))
        package=package_files.read_json(os.path.join(app,package_files.PACKAGE_NAME))
        self.assertEqual(package_files.shipped_files(self.source),package["files"])
        self.assertTrue(package["stamp"].startswith("3.2.0-"))
        if os.name!="nt":self.assertTrue(os.stat(os.path.join(self.staging,"usr","bin","loya-ng")).st_mode&stat.S_IXOTH)
    def test_control_declares_the_gtk_dependencies(self):
        build_deb.stage(self.source,self.staging)
        with open(os.path.join(self.staging,"DEBIAN","control"),encoding="utf-8") as handle:control=handle.read()
        fields=dict(line.split(": ",1) for line in control.splitlines() if line and not line.startswith(" "))
        self.assertEqual("loya-ng",fields["Package"])
        self.assertEqual("all",fields["Architecture"])
        for dependency in ("python3-gi","gir1.2-webkit2-4.1","python3-venv","gir1.2-gtk-3.0"):self.assertIn(dependency,fields["Depends"])
        self.assertTrue(int(fields["Installed-Size"])>0)
    def test_maintainer_scripts_clean_up_on_remove_only(self):
        with open(os.path.join(ROOT,"Install","linux","postrm"),encoding="utf-8") as handle:script=handle.read()
        self.assertIn('"$1" = "remove"',script)
        self.assertIn("rm -rf /opt/loya-ng",script)
        self.assertNotIn(".local",script)
    def test_desktop_entry(self):
        with open(os.path.join(ROOT,"Install","linux","loya-ng.desktop"),encoding="utf-8") as handle:lines=handle.read().splitlines()
        self.assertEqual("[Desktop Entry]",lines[0])
        self.assertIn("Exec=loya-ng",lines)
        self.assertIn("Icon=loya-ng",lines)
    @unittest.skipUnless(shutil.which("dpkg-deb"),"dpkg-deb is only on Debian based systems")
    def test_build_makes_a_deb(self):
        info=build_deb.build(self.source,os.path.join(self.folder,"out"))
        self.assertTrue(info["deb"].endswith("loya-ng_3.2.0_all.deb"))
        self.assertFalse(os.path.exists(os.path.join(self.folder,"out","loya-ng-staging")))
class LinuxLauncherTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_launcher_test_")
        self.addCleanup(shutil.rmtree,self.folder,True)
        self.source=os.path.join(self.folder,"release")
        fake_release(self.source)
        build_deb.stage(self.source,os.path.join(self.folder,"staging"))
        self.package_root=os.path.join(self.folder,"staging","opt","loya-ng")
        self.target=os.path.join(self.folder,"home","loya-ng")
    def test_first_start_copies_the_app_to_the_user_folder(self):
        result=launcher.prepare(self.package_root,self.target)
        self.assertTrue(result["synced"])
        self.assertTrue(result["first"])
        self.assertTrue(os.path.isfile(os.path.join(self.target,"RunLOYA.py")))
        self.assertFalse(launcher.prepare(self.package_root,self.target)["synced"])
    def test_new_package_updates_the_copy_and_keeps_data(self):
        launcher.prepare(self.package_root,self.target)
        write(self.target,"Data/settings.json","mine")
        write(self.source,"Cores/Update/CurrentVersion.info","3.3.0")
        write(self.source,"UI/js/added.js")
        build_deb.stage(self.source,os.path.join(self.folder,"staging"))
        self.assertTrue(launcher.prepare(self.package_root,self.target)["synced"])
        self.assertTrue(os.path.isfile(os.path.join(self.target,"UI","js","added.js")))
        self.assertEqual("3.3.0",package_files.read_version(self.target))
        with open(os.path.join(self.target,"Data","settings.json"),encoding="utf-8") as handle:self.assertEqual("mine",handle.read())
    def test_an_older_package_does_not_undo_an_in_app_update(self):
        launcher.prepare(self.package_root,self.target)
        write(self.target,"Cores/Update/CurrentVersion.info","3.9.0")
        write(self.source,"UI/js/added.js")
        build_deb.stage(self.source,os.path.join(self.folder,"staging"))
        self.assertFalse(launcher.prepare(self.package_root,self.target)["synced"])
        self.assertEqual("3.9.0",package_files.read_version(self.target))
    def test_running_app_is_not_overwritten(self):
        launcher.prepare(self.package_root,self.target)
        write(self.target,"Data/loya.pid",str(os.getpid()))
        write(self.source,"UI/js/added.js")
        build_deb.stage(self.source,os.path.join(self.folder,"staging"))
        self.assertFalse(launcher.prepare(self.package_root,self.target)["synced"])
        self.assertFalse(os.path.exists(os.path.join(self.target,"UI","js","added.js")))
    def test_missing_package_list_is_an_error(self):
        os.remove(os.path.join(self.package_root,package_files.PACKAGE_NAME))
        with self.assertRaises(RuntimeError):launcher.prepare(self.package_root,self.target)
if __name__=="__main__":unittest.main()
