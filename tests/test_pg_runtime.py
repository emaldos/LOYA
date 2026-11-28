import hashlib,io,json,os,shutil,socket,subprocess,sys,tarfile,tempfile,unittest,zipfile
from unittest import mock
from _isolate import ROOT,IsolatedData
import _postgres
from Cores import common_db,db_dialect,pg_runtime
from Cores.Update import health_check,recovery
TOOLS=os.path.join(ROOT,"tools")
if TOOLS not in sys.path:sys.path.insert(0,TOOLS)
import fetch_postgres
SUFFIX=".exe" if os.name=="nt" else ""
NO_BINARIES="no PostgreSQL server programs for the runtime tests: set LOYA_TEST_PG_BIN to a folder holding bin/initdb, bin/pg_ctl and bin/postgres (the unpacked Zonky Windows build from tools/fetch_postgres.py, or /usr/lib/postgresql/<major> on Linux)"
NO_DRIVER="the PostgreSQL runtime tests need psycopg 3 (the optional postgres group in Requirements.json)"
def server_binaries():
    folder=_postgres.binaries_folder()
    return pg_runtime.bin_folder(folder) if folder else ""
def server_skip_reason():
    if not server_binaries():return NO_BINARIES
    if not db_dialect.psycopg_available():return NO_DRIVER
    problem=pg_runtime.account_problem()
    if problem:return "PostgreSQL refuses this account ("+problem+"), so the server tests cannot run here"
    return ""
def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()
def make_archive(path,members):
    with tarfile.open(path,"w:xz") as archive:
        for name,data,kind in members:
            info=tarfile.TarInfo(name)
            if kind=="dir":
                info.type=tarfile.DIRTYPE
                archive.addfile(info)
            elif kind=="link":
                info.type=tarfile.SYMTYPE
                info.linkname="../outside"
                archive.addfile(info)
            else:
                info.size=len(data)
                info.mode=0o755
                archive.addfile(info,io.BytesIO(data))
    with open(path,"rb") as handle:return sha256_bytes(handle.read())
def program_members():
    return [("bin",None,"dir")]+[("bin/"+name+SUFFIX,("fake "+name).encode(),"file") for name in pg_runtime.PROGRAMS]
def fake_program_folder(folder):
    os.makedirs(folder,exist_ok=True)
    for name in pg_runtime.PROGRAMS:
        with open(os.path.join(folder,name+SUFFIX),"w",encoding="utf-8") as handle:handle.write("fake")
    return folder
def write_settings(folder,document):
    with open(os.path.join(folder,"settings.json"),"w",encoding="utf-8") as handle:json.dump(document,handle)
POSTGRES_SETTINGS={"storage":{"engine":"postgres"}}
class FakeResponse(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*arguments):self.close()
class UnpackTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgunpack_")
        self.archive=os.path.join(self.folder,"postgres.txz")
        self.destination=os.path.join(self.folder,"Runtime")
    def tearDown(self):
        shutil.rmtree(self.folder,ignore_errors=True)
    def test_a_checked_archive_is_unpacked_without_the_unneeded_files(self):
        members=program_members()+[("bin/wxbase3212u_vc_x64_custom.dll",b"wx","file"),("bin/testplug.dll",b"t","file"),("bin/libpq.dll",b"pq","file"),("share/doc/readme.txt",b"d","file"),("share/postgres.bki",b"bki","file"),("lib/libssl.lib",b"l","file"),("lib/plpgsql.dll",b"pl","file")]
        digest=make_archive(self.archive,members)
        final=pg_runtime.unpack_binaries(self.archive,digest,self.destination,"18.7.0-test","18.7.0")
        names=sorted(os.path.relpath(os.path.join(current,name),final).replace(os.sep,"/") for current,_,files in os.walk(final) for name in files)
        self.assertIn("bin/libpq.dll",names)
        self.assertIn("share/postgres.bki",names)
        self.assertIn("lib/plpgsql.dll",names)
        for skipped in ("bin/wxbase3212u_vc_x64_custom.dll","bin/testplug.dll","share/doc/readme.txt","lib/libssl.lib"):self.assertNotIn(skipped,names)
        marker=pg_runtime.read_marker(final)
        self.assertEqual(digest,marker["archive_sha256"])
        self.assertEqual(sha256_bytes(b"fake postgres"),marker["programs"]["postgres"])
        self.assertEqual([],[name for name in os.listdir(self.destination) if name.startswith(".unpack-")])
    def test_an_unpacked_folder_is_reused_without_reading_the_archive_again(self):
        digest=make_archive(self.archive,program_members())
        first=pg_runtime.unpack_binaries(self.archive,digest,self.destination,"v-test")
        os.remove(self.archive)
        self.assertEqual(first,pg_runtime.unpack_binaries(self.archive,digest,self.destination,"v-test"))
    def test_an_archive_with_the_wrong_sha256_is_refused(self):
        make_archive(self.archive,program_members())
        with self.assertRaises(pg_runtime.RuntimeUnavailable) as caught:pg_runtime.unpack_binaries(self.archive,"0"*64,self.destination,"v-test")
        self.assertEqual("binaries",caught.exception.reason)
        self.assertIn("SHA-256",caught.exception.message)
        self.assertFalse(os.path.isdir(os.path.join(self.destination,"v-test")))
    def test_unsafe_paths_and_links_are_refused_and_leave_nothing(self):
        for bad in (("../evil.dll",b"x","file"),("/absolute.dll",b"x","file"),("bin/link",None,"link")):
            digest=make_archive(self.archive,program_members()+[bad])
            with self.assertRaises(pg_runtime.RuntimeUnavailable,msg=bad[0]):pg_runtime.unpack_binaries(self.archive,digest,self.destination,"v-test")
            self.assertEqual([],os.listdir(self.destination),bad[0])
        self.assertFalse(os.path.exists(os.path.join(self.folder,"evil.dll")))
    def test_a_missing_archive_names_the_fetch_tool(self):
        with self.assertRaises(pg_runtime.RuntimeUnavailable) as caught:pg_runtime.unpack_binaries(self.archive,"0"*64,self.destination,"v-test")
        self.assertIn("tools/fetch_postgres.py",caught.exception.message)
    def test_an_archive_without_the_server_programs_is_refused(self):
        digest=make_archive(self.archive,[("bin/libpq.dll",b"x","file")])
        with self.assertRaises(pg_runtime.RuntimeUnavailable):pg_runtime.unpack_binaries(self.archive,digest,self.destination,"v-test")
        self.assertEqual([],os.listdir(self.destination))
class PinTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT,"Requirements.json"),"r",encoding="utf-8") as handle:self.text=handle.read()
        self.pins=pg_runtime.server_pins()
    def test_the_windows_build_is_pinned_with_hashes_from_maven_central(self):
        windows=self.pins["windows"]
        for key in ("jar_sha256","archive_sha256"):self.assertRegex(windows[key],r"^[0-9a-f]{64}$",key)
        self.assertTrue(windows["url"].startswith("https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-windows-amd64/"+windows["version"]+"/"))
        self.assertEqual("postgres-windows-x86_64.txz",windows["archive"])
        self.assertEqual("18.7.0-"+windows["archive_sha256"][:8],pg_runtime.unpacked_folder_name(windows))
        self.assertRegex(windows["bundled"]["openssl"],r"^3\.")
    def test_linux_uses_the_distribution_server_and_no_zonky_linux_build_is_pinned(self):
        linux=self.pins["linux"]
        self.assertEqual("distribution",linux["source"])
        self.assertIn("/usr/lib/postgresql/*/bin",linux["search"])
        self.assertNotIn("embedded-postgres-binaries-linux",self.text)
        self.assertNotIn("postgres-linux-x86_64.txz",self.text)
    def test_the_binaries_and_the_staged_archive_are_git_ignored(self):
        with open(os.path.join(ROOT,".gitignore"),"r",encoding="utf-8") as handle:ignored=handle.read().splitlines()
        self.assertIn("Runtime/",ignored)
        self.assertIn("Assets/pg/",ignored)
class FetchToolTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgfetch_")
        archive=os.path.join(self.folder,"inner.txz")
        archive_sha256=make_archive(archive,program_members())
        self.jar=os.path.join(self.folder,"fake.jar")
        with zipfile.ZipFile(self.jar,"w") as jar:
            jar.writestr("META-INF/MANIFEST.MF","Manifest-Version: 1.0\n")
            jar.write(archive,"postgres-windows-x86_64.txz")
        with open(self.jar,"rb") as handle:self.jar_bytes=handle.read()
        self.pin={"url":"https://repo1.maven.org/maven2/fake/fake.jar","jar_sha256":sha256_bytes(self.jar_bytes),"jar_size":len(self.jar_bytes),"archive":"postgres-windows-x86_64.txz","archive_sha256":archive_sha256,"archive_size":os.path.getsize(archive),"version":"18.7.0"}
    def tearDown(self):
        shutil.rmtree(self.folder,ignore_errors=True)
    def test_a_download_is_checked_before_it_is_kept(self):
        target=os.path.join(self.folder,"cache","fake.jar")
        fetch_postgres.download(self.pin["url"],target,self.pin["jar_sha256"],self.pin["jar_size"],opener=lambda request,timeout:FakeResponse(self.jar_bytes))
        self.assertEqual(self.pin["jar_sha256"],fetch_postgres.sha256_file(target))
        broken=os.path.join(self.folder,"cache","broken.jar")
        with self.assertRaises(fetch_postgres.FetchError):fetch_postgres.download(self.pin["url"],broken,self.pin["jar_sha256"],0,opener=lambda request,timeout:FakeResponse(self.jar_bytes+b"tampered"))
        with self.assertRaises(fetch_postgres.FetchError):fetch_postgres.download(self.pin["url"],broken,self.pin["jar_sha256"],10,opener=lambda request,timeout:FakeResponse(self.jar_bytes))
        with self.assertRaises(fetch_postgres.FetchError):fetch_postgres.download("http://repo1.maven.org/fake.jar",broken,self.pin["jar_sha256"])
        self.assertFalse(os.path.exists(broken))
        self.assertEqual(["fake.jar"],os.listdir(os.path.join(self.folder,"cache")))
    def test_stage_install_and_add_to_package(self):
        assets=os.path.join(self.folder,"Assets","pg")
        staged=fetch_postgres.stage(self.pin,self.jar,assets)
        self.assertEqual(self.pin["archive_sha256"],fetch_postgres.sha256_file(staged))
        folder=fetch_postgres.install(self.pin,staged,os.path.join(self.folder,"Runtime"))
        self.assertTrue(pg_runtime.has_programs(os.path.join(folder,"bin")))
        package=os.path.join(self.folder,"LOYA-NG-v9.9.9.zip")
        with zipfile.ZipFile(package,"w") as archive:archive.writestr("LOYA-NG-v9.9.9/RunNote.py","print('x')\n")
        self.assertEqual("LOYA-NG-v9.9.9/Assets/pg/postgres-windows-x86_64.txz",fetch_postgres.add_to_package(package,staged,self.pin))
        with zipfile.ZipFile(package) as archive:
            info=archive.getinfo("LOYA-NG-v9.9.9/Assets/pg/postgres-windows-x86_64.txz")
            self.assertEqual(zipfile.ZIP_STORED,info.compress_type)
        with self.assertRaises(fetch_postgres.FetchError):fetch_postgres.add_to_package(package,staged,self.pin)
    def test_a_tampered_jar_is_refused(self):
        with open(self.jar,"ab") as handle:handle.write(b"x")
        with self.assertRaises(fetch_postgres.FetchError):fetch_postgres.stage(self.pin,self.jar,os.path.join(self.folder,"Assets","pg"))
    def test_main_with_a_local_jar(self):
        assets=os.path.join(self.folder,"assets")
        runtime=os.path.join(self.folder,"runtime")
        with mock.patch.object(fetch_postgres,"windows_pin",return_value=self.pin),mock.patch("sys.stdout",new_callable=io.StringIO) as printed:
            self.assertEqual(0,fetch_postgres.main(["--jar",self.jar,"--stage","--assets",assets,"--runtime",runtime]))
        self.assertTrue(os.path.isfile(os.path.join(assets,"postgres-windows-x86_64.txz")))
        self.assertEqual(os.name=="nt",os.path.isdir(runtime))
        self.assertIn("archive ok",printed.getvalue())
        with open(self.jar,"ab") as handle:handle.write(b"x")
        with mock.patch.object(fetch_postgres,"windows_pin",return_value=self.pin),mock.patch("sys.stdout",new_callable=io.StringIO):
            self.assertEqual(1,fetch_postgres.main(["--jar",self.jar,"--stage","--assets",os.path.join(self.folder,"other")]))
class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgfind_")
    def tearDown(self):
        shutil.rmtree(self.folder,ignore_errors=True)
    def test_the_newest_distribution_server_is_chosen(self):
        for major in ("9.6","13","16"):fake_program_folder(os.path.join(self.folder,"lib","postgresql",major,"bin"))
        os.makedirs(os.path.join(self.folder,"lib","postgresql","17","bin"))
        found=pg_runtime.distribution_binaries([os.path.join(self.folder,"lib","postgresql","*","bin")])
        self.assertEqual(os.path.join(self.folder,"lib","postgresql","16","bin"),found)
    def test_missing_distribution_programs_say_how_to_install_them(self):
        with mock.patch.object(pg_runtime,"is_windows",return_value=False),mock.patch.object(pg_runtime,"distribution_binaries",return_value=""),mock.patch.dict(os.environ,{pg_runtime.BINARIES_VARIABLE:""}):
            with self.assertRaises(pg_runtime.RuntimeUnavailable) as caught:pg_runtime.resolve_binaries()
        self.assertEqual("binaries",caught.exception.reason)
        self.assertIn("sudo apt install postgresql",caught.exception.message)
    def test_linux_never_unpacks_a_bundled_archive(self):
        with mock.patch.object(pg_runtime,"is_windows",return_value=False),mock.patch.object(pg_runtime,"distribution_binaries",return_value="/usr/lib/postgresql/16/bin"),mock.patch.object(pg_runtime,"windows_binaries",side_effect=AssertionError("unpacked on Linux")),mock.patch.dict(os.environ,{pg_runtime.BINARIES_VARIABLE:""}):
            self.assertEqual("/usr/lib/postgresql/16/bin",pg_runtime.resolve_binaries())
    def test_an_override_folder_with_a_bin_subfolder_is_accepted(self):
        fake_program_folder(os.path.join(self.folder,"bin"))
        self.assertEqual(os.path.join(self.folder,"bin"),pg_runtime.resolve_binaries(self.folder))
        with self.assertRaises(pg_runtime.RuntimeUnavailable):pg_runtime.resolve_binaries(os.path.join(self.folder,"missing"))
class AccountTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgaccount_")
    def tearDown(self):
        shutil.rmtree(self.folder,ignore_errors=True)
    def test_root_and_elevated_accounts_are_refused_before_anything_runs(self):
        for problem in ("root","elevated"):
            runtime=pg_runtime.PgRuntime(data_folder=self.folder,binaries=self.folder,logs_folder=self.folder)
            with mock.patch.object(pg_runtime,"account_problem",return_value=problem),mock.patch.object(pg_runtime,"run_program",side_effect=AssertionError("ran a program")),mock.patch.object(pg_runtime,"launch_program",side_effect=AssertionError("started a server")):
                with self.assertRaises(pg_runtime.RuntimeUnavailable) as caught:runtime.start()
            self.assertEqual(problem,caught.exception.reason)
            self.assertFalse(os.path.isdir(os.path.join(self.folder,"pg")))
    def test_the_account_checks(self):
        if os.name=="nt":
            with mock.patch.object(pg_runtime,"windows_elevated",return_value=True):self.assertEqual("elevated",pg_runtime.account_problem())
            with mock.patch.object(pg_runtime,"windows_elevated",return_value=False):self.assertEqual("",pg_runtime.account_problem())
        else:
            with mock.patch.object(pg_runtime.os,"geteuid",return_value=0):self.assertEqual("root",pg_runtime.account_problem())
            with mock.patch.object(pg_runtime.os,"geteuid",return_value=1000):self.assertEqual("",pg_runtime.account_problem())
class EngineSelectionTests(unittest.TestCase):
    def setUp(self):
        self.isolated=IsolatedData(engine="sqlite")
        self.dir=self.isolated.start()
        pg_runtime.reset_state()
        common_db.set_engine_override(None)
    def tearDown(self):
        common_db.set_engine_override(None)
        common_db.set_postgres_dsn_provider(None)
        pg_runtime.reset_state()
        self.isolated.stop()
    def start_without_a_server(self):
        logged=[]
        with mock.patch.object(pg_runtime.PgRuntime,"start",side_effect=AssertionError("a server was started")),mock.patch.object(pg_runtime,"launch_program",side_effect=AssertionError("a server was started")),mock.patch.object(pg_runtime,"run_program",side_effect=AssertionError("a program was run")):
            result=pg_runtime.start_for_app(log=lambda tag,message:logged.append(message))
        return result,logged
    def test_sqlite_users_start_nothing_and_create_nothing(self):
        for document in ({},{"storage":{"engine":"sqlite"}},{"storage":{"engine":"postgres"},"security":{"enc_enabled":True,"enc_version":2}},{"storage":{"engine":"postgres","pg":{"mode":"server","host":"db.example.test"}}}):
            write_settings(self.dir,document)
            result,logged=self.start_without_a_server()
            self.assertFalse(result["started"],document)
            self.assertEqual("",result["fallback"])
            self.assertEqual([],logged)
            self.assertFalse(os.path.exists(os.path.join(self.dir,"pg")),document)
        self.assertEqual({"wanted":False,"consent":False,"packages":[]},pg_runtime.driver_plan({}))
    def test_a_refused_account_falls_back_to_sqlite_with_a_message(self):
        write_settings(self.dir,POSTGRES_SETTINGS)
        self.assertEqual(db_dialect.POSTGRES,common_db.storage_engine())
        for problem,word in (("root","root"),("elevated","administrator")):
            pg_runtime.reset_state()
            common_db.set_engine_override(None)
            logged=[]
            with mock.patch.object(pg_runtime,"account_problem",return_value=problem),mock.patch.object(db_dialect,"psycopg_available",return_value=True),mock.patch.object(pg_runtime,"launch_program",side_effect=AssertionError("a server was started")):
                result=pg_runtime.start_for_app(log=lambda tag,message:logged.append(message))
            self.assertEqual(problem,result["reason"])
            self.assertIn(word,result["fallback"])
            self.assertIn("SQLite",result["fallback"])
            self.assertEqual(db_dialect.SQLITE,common_db.storage_engine())
            self.assertTrue(any(word in message for message in logged))
            with common_db.connection() as connection:self.assertEqual(1,connection.execute("SELECT 1").fetchone()[0])
            report=health_check.HealthReport()
            self.assertFalse(pg_runtime.health_into(report))
            self.assertIn(result["fallback"],report.warnings)
    def test_a_missing_driver_or_a_failed_start_falls_back(self):
        write_settings(self.dir,POSTGRES_SETTINGS)
        with mock.patch.object(db_dialect,"psycopg_available",return_value=False):result=pg_runtime.start_for_app()
        self.assertEqual("driver",result["reason"])
        self.assertIn("psycopg",result["fallback"])
        pg_runtime.reset_state()
        common_db.set_engine_override(None)
        failing=mock.Mock()
        failing.start.side_effect=pg_runtime.RuntimeUnavailable("start_failed","The PostgreSQL server did not start: test")
        with mock.patch.object(db_dialect,"psycopg_available",return_value=True):result=pg_runtime.start_for_app(runtime=failing)
        self.assertEqual("start_failed",result["reason"])
        self.assertEqual(db_dialect.SQLITE,common_db.storage_engine())
        self.assertIsNone(pg_runtime.current_runtime())
    def test_start_once_on_sqlite_is_used_once(self):
        write_settings(self.dir,POSTGRES_SETTINGS)
        ok,message=pg_runtime.request_sqlite_once()
        self.assertTrue(ok,message)
        with mock.patch.object(db_dialect,"psycopg_available",return_value=True):result,logged=self.start_without_a_server()
        self.assertEqual("sqlite_once",result["reason"])
        self.assertFalse(os.path.exists(os.path.join(self.dir,"pg",pg_runtime.SQLITE_ONCE_NAME)))
    def test_the_driver_is_planned_only_for_postgres_and_installed_only_with_consent(self):
        plan=pg_runtime.driver_plan(POSTGRES_SETTINGS)
        self.assertTrue(plan["wanted"])
        self.assertFalse(plan["consent"])
        self.assertEqual(db_dialect.postgres_requirements(),plan["packages"])
        self.assertTrue(pg_runtime.driver_plan({"storage":{"engine":"postgres","pg":{"driver_consent":True}}})["consent"])
        import RunNote
        commands=[]
        def fake_run(command,spinner=None,env=None,cwd=None):
            commands.append(command)
            return (1,"") if command[1:3]==["-c","import psycopg"] else (0,"")
        with mock.patch.object(RunNote,"_read_settings_json",return_value=POSTGRES_SETTINGS),mock.patch.object(RunNote,"_run",fake_run),mock.patch.object(RunNote,"_interactive",return_value=False),mock.patch.object(RunNote,"_ui_warning"),mock.patch.object(RunNote,"_log"):
            self.assertFalse(RunNote._ensure_postgres_driver("python"))
        self.assertEqual(1,len(commands))
        commands.clear()
        with mock.patch.object(RunNote,"_read_settings_json",return_value=POSTGRES_SETTINGS),mock.patch.object(RunNote,"_run",fake_run),mock.patch.object(RunNote,"_interactive",return_value=True),mock.patch("builtins.input",return_value="y"),mock.patch.object(RunNote,"_log"):
            self.assertTrue(RunNote._ensure_postgres_driver("python"))
        self.assertEqual(["python","-m","pip","install","--disable-pip-version-check"]+db_dialect.postgres_requirements(),commands[-1])
        commands.clear()
        with mock.patch.object(RunNote,"_read_settings_json",return_value={}),mock.patch.object(RunNote,"_run",fake_run):
            self.assertIsNone(RunNote._ensure_postgres_driver("python"))
        self.assertEqual([],commands)
    def test_the_launcher_health_check_looks_at_files_only(self):
        write_settings(self.dir,POSTGRES_SETTINGS)
        report=health_check.HealthReport()
        with mock.patch.object(common_db,"connect",side_effect=AssertionError("connected")),mock.patch.object(pg_runtime,"account_problem",return_value=""):
            health_check._check_database(report,False,POSTGRES_SETTINGS)
        self.assertFalse(report.fatal,report.errors)
        self.assertTrue(any("created at the first start" in warning for warning in report.warnings),report.warnings)
        cluster=os.path.join(self.dir,"pg","cluster-18")
        os.makedirs(cluster)
        with open(os.path.join(cluster,"postmaster.pid"),"w",encoding="utf-8") as handle:handle.write("999999999\n"+cluster+"\n0\n5432\n\n127.0.0.1\n0 0\nready   \n")
        report=health_check.HealthReport()
        health_check._check_database(report,False,POSTGRES_SETTINGS)
        text=" ".join(report.warnings)
        self.assertIn("incomplete",text)
        self.assertIn("stale postmaster.pid",text)
        self.assertIn("Data/pg/auth",text)
    def test_the_recovery_console_offers_the_database_entries_only_for_postgres(self):
        context={"root_dir":ROOT,"report":None,"state":{},"current_version":"1.0.4","reasons":[],"backups":[],"snapshots":[],"allow_downgrade":False}
        for document,expected in (({},False),(POSTGRES_SETTINGS,True)):
            write_settings(self.dir,document)
            printed=[]
            with mock.patch.object(recovery,"build_recovery_context",return_value=context),mock.patch.object(recovery,"_ask",side_effect=["6","0"]),mock.patch.object(pg_runtime,"account_problem",return_value=""),mock.patch.object(pg_runtime,"resolve_binaries",return_value=fake_program_folder(os.path.join(self.dir,"fakebin"))),mock.patch.object(pg_runtime,"server_version",return_value=(18,"18.7")):
                result=recovery.run_recovery_console(context=context,forced=True,output=printed.append)
            self.assertEqual("exit",result["action"])
            self.assertEqual(expected,"6. Stop the database server" in printed,printed)
            self.assertEqual(expected,"7. Start once on SQLite" in printed)
            self.assertEqual(expected,"8. Reset the database password" in printed)
            self.assertEqual(not expected,"Unknown option." in printed)
            if expected:self.assertIn("No database server is running.",printed)
        with mock.patch.object(recovery,"build_recovery_context",return_value=context),mock.patch.object(recovery,"_ask",side_effect=["7"]):
            result=recovery.run_recovery_console(context=context,forced=True,output=lambda line:None)
        self.assertEqual("continue",result["action"])
        self.assertTrue(os.path.isfile(os.path.join(self.dir,"pg",pg_runtime.SQLITE_ONCE_NAME)))
        lines=recovery.diagnostics_text(context)
        self.assertIn("Storage engine: PostgreSQL (embedded server)",lines)
class PostmasterStateTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgstate_")
        self.cluster=os.path.join(self.folder,"pg","cluster-18")
        os.makedirs(self.cluster)
    def tearDown(self):
        shutil.rmtree(self.folder,ignore_errors=True)
    def write_pid_file(self,pid):
        with open(os.path.join(self.cluster,"postmaster.pid"),"w",encoding="utf-8") as handle:handle.write("%d\n%s\n1700000000\n5432\n\n127.0.0.1\n  0  0\nready   \n"%(pid,self.cluster))
    def runtime(self):
        runtime=pg_runtime.PgRuntime(data_folder=self.folder,logs_folder=self.folder)
        runtime.cluster=self.cluster
        runtime.bin=self.folder
        return runtime
    def test_no_pid_file_is_none(self):
        self.assertEqual("none",pg_runtime.postmaster_state(self.cluster)[0])
    def test_a_pid_file_naming_a_live_process_that_is_not_our_server_is_stale_and_the_process_lives(self):
        self.write_pid_file(os.getpid())
        state,info=pg_runtime.postmaster_state(self.cluster)
        self.assertEqual("stale",state)
        self.assertEqual("ready",info["status"])
        with mock.patch.object(pg_runtime,"terminate_process",side_effect=AssertionError("killed a process that is not ours")),mock.patch.object(pg_runtime,"run_program",side_effect=AssertionError("pg_ctl ran")):
            self.assertEqual("stale",self.runtime().stop_left_server())
        self.assertFalse(os.path.exists(os.path.join(self.cluster,"postmaster.pid")))
        self.assertTrue(pg_runtime.process_alive(os.getpid()))
    def test_a_pid_file_of_a_finished_process_is_stale(self):
        finished=subprocess.Popen([sys.executable,"-c","pass"],creationflags=pg_runtime.hidden_process.hidden_process_flags())
        finished.wait()
        self.write_pid_file(finished.pid)
        self.assertEqual("stale",pg_runtime.postmaster_state(self.cluster)[0])
    def test_only_a_postgres_command_for_this_cluster_counts_as_ours(self):
        quoted='"C:\\pg\\bin\\postgres.exe" -D '+self.cluster+' -c port=5432' if os.name=="nt" else "/usr/lib/postgresql/16/bin/postgres -D "+self.cluster+" -c port=5432"
        self.assertTrue(pg_runtime.is_postgres_command(quoted))
        self.assertTrue(pg_runtime.command_names_cluster(quoted,self.cluster))
        self.assertFalse(pg_runtime.command_names_cluster(quoted.replace(self.cluster,os.path.join(self.folder,"other","cluster-18")),self.cluster))
        self.assertFalse(pg_runtime.is_postgres_command("python -m postgresql_tool"))
        self.assertTrue(pg_runtime.process_command_line(os.getpid()))
    def test_the_conninfo_quotes_what_needs_quoting(self):
        self.assertEqual("127.0.0.1",pg_runtime.quote_conninfo("127.0.0.1"))
        self.assertEqual("'/home/a b/Data/pg/run'",pg_runtime.quote_conninfo("/home/a b/Data/pg/run"))
        self.assertEqual("'it\\'s'",pg_runtime.quote_conninfo("it's"))
class PgRuntimeServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reason=server_skip_reason()
        if reason:raise unittest.SkipTest(reason)
        cls.binaries=server_binaries()
        cls.template=tempfile.mkdtemp(prefix="loya_test_pgtemplate_")
        cls.template_runtime=pg_runtime.PgRuntime(data_folder=cls.template,binaries=cls.binaries,logs_folder=os.path.join(cls.template,"Logs"),start_seconds=60)
        cls.template_runtime.prepare()
        cls.template_runtime.initialize()
    @classmethod
    def tearDownClass(cls):
        cls.template_runtime.stop()
        shutil.rmtree(cls.template,ignore_errors=True)
    def setUp(self):
        self.folder=tempfile.mkdtemp(prefix="loya_test_pgserver_")
        shutil.copytree(os.path.join(self.template,"pg"),os.path.join(self.folder,"pg"))
        self.runtimes=[]
        self.sockets=[]
    def tearDown(self):
        for runtime in self.runtimes:
            try:runtime.stop()
            except Exception:pass
        for held in self.sockets:held.close()
        db_dialect.close_pool()
        shutil.rmtree(self.folder,ignore_errors=True)
    def new_runtime(self,folder=None):
        runtime=pg_runtime.PgRuntime(data_folder=folder or self.folder,binaries=self.binaries,logs_folder=os.path.join(folder or self.folder,"Logs"),start_seconds=60)
        self.runtimes.append(runtime)
        return runtime
    def connect(self,runtime):
        return db_dialect.psycopg_module().connect(runtime.conninfo(),connect_timeout=10)
    def test_a_fresh_start_creates_the_cluster_and_keeps_the_password_out_of_settings_and_logs(self):
        folder=tempfile.mkdtemp(prefix="loya_test_pgfresh_")
        try:
            write_settings(folder,POSTGRES_SETTINGS)
            runtime=self.new_runtime(folder)
            runtime.start()
            self.assertTrue(runtime.is_running())
            with self.connect(runtime) as connection:
                self.assertEqual(("loya","loya"),connection.execute("SELECT current_database(),current_user").fetchone())
                self.assertEqual("off",connection.execute("SHOW ssl").fetchone()[0])
                self.assertEqual("scram-sha-256",connection.execute("SHOW password_encryption").fetchone()[0])
                self.assertEqual("C",connection.execute("SELECT datcollate FROM pg_database WHERE datname=current_database()").fetchone()[0])
                self.assertEqual("" if runtime.host!="127.0.0.1" else "127.0.0.1",connection.execute("SHOW listen_addresses").fetchone()[0])
                self.assertEqual(0,connection.execute("SELECT count(*) FROM pg_extension WHERE extname='pgcrypto'").fetchone()[0])
            with open(runtime.password_path,"r",encoding="utf-8") as handle:password=handle.read().strip()
            self.assertGreaterEqual(len(password),40)
            self.assertIn(password,runtime.conninfo())
            for current,_,files in os.walk(folder):
                for name in files:
                    path=os.path.join(current,name)
                    if os.path.normcase(path)==os.path.normcase(runtime.password_path) or os.path.normcase(runtime.cluster) in os.path.normcase(path):continue
                    with open(path,"rb") as handle:self.assertNotIn(password.encode(),handle.read(),path)
            self.assertNotIn(password,json.dumps(runtime.status()))
            with open(os.path.join(runtime.cluster,"pg_hba.conf"),"r",encoding="utf-8") as handle:self.assertEqual(["local all loya scram-sha-256","host all loya 127.0.0.1/32 scram-sha-256"],handle.read().splitlines())
            self.assertEqual([],[name for name in os.listdir(runtime.root) if name.startswith(".initdb-")])
        finally:
            for runtime in self.runtimes:runtime.stop()
            shutil.rmtree(folder,ignore_errors=True)
    def test_the_data_folder_is_private(self):
        root=self.template_runtime.root
        if os.name=="nt":
            output=subprocess.run(["icacls",root],capture_output=True,text=True,creationflags=pg_runtime.hidden_process.hidden_process_flags()).stdout
            self.assertNotIn("(I)",output)
            self.assertTrue(os.environ.get("USERNAME","").lower() in output.lower() or "owner rights:" in output.lower(),output)
            self.assertNotRegex(output,r"(?i)\\Users:|Everyone:|Authenticated Users:")
        else:
            for path,mode in ((root,0o700),(self.template_runtime.run_folder,0o700),(self.template_runtime.cluster,0o700),(self.template_runtime.password_path,0o600)):
                self.assertEqual(mode,os.stat(path).st_mode&0o777,path)
    def test_stop_leaves_no_process_and_no_pid_file(self):
        runtime=self.new_runtime().start()
        pid=runtime.process.pid
        conninfo=runtime.conninfo()
        self.assertTrue(runtime.stop())
        self.assertFalse(pg_runtime.process_alive(pid))
        self.assertFalse(os.path.exists(os.path.join(runtime.cluster,"postmaster.pid")))
        with self.assertRaises(db_dialect.psycopg_module().OperationalError):db_dialect.psycopg_module().connect(conninfo,connect_timeout=3).close()
        self.assertFalse(runtime.stop())
    def test_a_server_left_running_by_a_crashed_session_is_stopped_and_replaced(self):
        crashed=self.new_runtime().start()
        self.assertEqual("owned",pg_runtime.postmaster_state(crashed.cluster)[0])
        replacement=self.new_runtime().start()
        crashed.process.wait(timeout=30)
        self.assertIsNotNone(crashed.process.poll())
        with self.connect(replacement) as connection:self.assertEqual(1,connection.execute("SELECT 1").fetchone()[0])
    def test_a_killed_server_leaves_a_stale_pid_file_that_is_cleaned_up(self):
        crashed=self.new_runtime().start()
        with self.connect(crashed) as connection:
            connection.execute("CREATE TABLE crash_check (value INTEGER)")
            connection.execute("INSERT INTO crash_check VALUES (7)")
            connection.commit()
        crashed.process.kill()
        crashed.process.wait(timeout=30)
        self.assertTrue(os.path.isfile(os.path.join(crashed.cluster,"postmaster.pid")))
        self.assertEqual("stale",pg_runtime.postmaster_state(crashed.cluster)[0])
        replacement=self.new_runtime().start()
        with self.connect(replacement) as connection:self.assertEqual(7,connection.execute("SELECT value FROM crash_check").fetchone()[0])
        self.assertIn("automatic recovery",replacement.log_tail(4000))
    def test_a_server_of_another_data_folder_is_never_touched(self):
        other_folder=tempfile.mkdtemp(prefix="loya_test_pgother_")
        try:
            shutil.copytree(os.path.join(self.template,"pg"),os.path.join(other_folder,"pg"))
            other=self.new_runtime(other_folder).start()
            mine=self.new_runtime()
            mine.prepare()
            with open(os.path.join(mine.cluster,"postmaster.pid"),"w",encoding="utf-8") as handle:handle.write("%d\n%s\n0\n%d\n\n127.0.0.1\n0 0\nready   \n"%(other.process.pid,mine.cluster,other.port))
            self.assertEqual("stale",pg_runtime.postmaster_state(mine.cluster)[0])
            mine.start()
            self.assertTrue(other.is_running())
            with self.connect(other) as connection:self.assertEqual(1,connection.execute("SELECT 1").fetchone()[0])
            mine.stop()
            self.assertTrue(other.is_running())
        finally:
            for runtime in self.runtimes:runtime.stop()
            shutil.rmtree(other_folder,ignore_errors=True)
    def test_a_port_in_use_is_skipped(self):
        held=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        self.sockets.append(held)
        held.bind(("127.0.0.1",0))
        held.listen(1)
        busy=held.getsockname()[1]
        choices=[busy]
        runtime=self.new_runtime()
        runtime.start(port_chooser=lambda:choices.pop(0) if choices else pg_runtime.free_port())
        self.assertTrue(runtime.is_running())
        if runtime.host=="127.0.0.1":
            self.assertNotEqual(busy,runtime.port)
            self.assertIn("could not",runtime.log_tail(6000).lower())
        with self.connect(runtime) as connection:self.assertEqual(1,connection.execute("SELECT 1").fetchone()[0])
    def test_a_wrong_password_is_reported_and_the_recovery_reset_fixes_it(self):
        runtime=self.new_runtime().start()
        runtime.stop()
        pg_runtime.write_private_file(runtime.password_path,"test-wrong-password")
        refused=self.new_runtime()
        with self.assertRaises(pg_runtime.RuntimeUnavailable) as caught:refused.start()
        self.assertEqual("wrong_password",caught.exception.reason)
        self.assertIn("Reset the database password",caught.exception.message)
        self.assertFalse(refused.is_running())
        self.assertEqual("none",pg_runtime.postmaster_state(refused.cluster)[0])
        with mock.patch.object(pg_runtime,"resolve_binaries",return_value=self.binaries):ok,message=pg_runtime.reset_password_console(data_folder=self.folder)
        self.assertTrue(ok,message)
        with open(runtime.password_path,"r",encoding="utf-8") as handle:self.assertNotEqual("test-wrong-password",handle.read().strip())
        fixed=self.new_runtime().start()
        with self.connect(fixed) as connection:self.assertEqual(1,connection.execute("SELECT 1").fetchone()[0])
    def test_the_app_start_registers_the_server_and_the_app_stop_closes_it(self):
        isolated=IsolatedData(engine="sqlite")
        folder=isolated.start()
        try:
            shutil.copytree(os.path.join(self.template,"pg"),os.path.join(folder,"pg"))
            write_settings(folder,POSTGRES_SETTINGS)
            pg_runtime.reset_state()
            runtime=self.new_runtime(folder)
            result=pg_runtime.start_for_app(runtime=runtime)
            self.assertTrue(result["started"],result)
            self.assertTrue(pg_runtime.active())
            self.assertEqual(db_dialect.POSTGRES,common_db.storage_engine())
            self.assertEqual(runtime.conninfo(),common_db.postgres_dsn())
            with common_db.connection() as connection:
                self.assertTrue(db_dialect.is_postgres(connection))
                self.assertEqual(1,connection.execute("SELECT ?",(1,)).fetchone()[0])
            self.assertGreaterEqual(db_dialect.pool_idle_count(),1)
            first_pid=runtime.process.pid
            pg_runtime.restart_for_app()
            self.assertEqual(0,db_dialect.pool_idle_count())
            self.assertNotEqual(first_pid,runtime.process.pid)
            with common_db.connection() as connection:self.assertEqual(2,connection.execute("SELECT 2").fetchone()[0])
            self.assertTrue(any("PostgreSQL server: running" in line for line in pg_runtime.diagnostics_lines()))
            pid=runtime.process.pid
            self.assertTrue(pg_runtime.stop_for_app())
            self.assertFalse(pg_runtime.active())
            self.assertFalse(pg_runtime.process_alive(pid))
            with self.assertRaises(db_dialect.EngineUnavailable):common_db.connect()
        finally:
            pg_runtime.stop_for_app()
            pg_runtime.reset_state()
            isolated.stop()
if __name__=="__main__":
    unittest.main()
