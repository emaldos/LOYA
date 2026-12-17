import base64,contextlib,io,json,os,shutil,sys,tempfile,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData,ROOT
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from Cores import common_db
from Cores.Services import flow_service as flows
from Cores.Services import report_design
from Cores.Services import reports_service
from Cores.Services.plugins import content as plugin_content
from Cores.Services.plugins import manifest as plugin_manifest
from Cores.Services.plugins import registry as plugin_registry
from Cores.Services.plugins import service as plugins
from Cores.Services.plugins import store as plugin_store
from Cores.Services.projects import templates
sys.path.insert(0,os.path.join(ROOT,"tools"))
import plugin_sign
FIXTURES=os.path.join(ROOT,"tests","fixtures","plugins")
SOURCE=os.path.join(FIXTURES,"sample_data_plugin")
PACKAGE=os.path.join(FIXTURES,"sample_data_plugin.loyaplugin")
PLUGIN_ID="loya-test.sample-pack"
ALL_PERMISSIONS=["findings_library","checklists","report_themes","chains"]
THEME_ID=plugin_content.theme_id(PLUGIN_ID,"forest")
CHECKLIST_UID="builtin:plugin."+PLUGIN_ID+".api-quick"
def zip_files(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:return {member.filename:archive.read(member) for member in archive.infolist()}
def rezip(files):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
        for name,data in files.items():archive.writestr(name,data)
    return buffer.getvalue()
class PluginCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.audits=[]
        self.patches=[mock.patch.object(plugins,"_audit",side_effect=lambda event,detail,success=True:self.audits.append((event,detail,success))),mock.patch.object(plugins,"_app_version",return_value="3.1.0")]
        for patch in self.patches:patch.start()
        self.work=tempfile.mkdtemp(prefix="loya_plugin_test_")
        self.key=Ed25519PrivateKey.generate()
        plugin_registry.forget()
    def tearDown(self):
        for patch in self.patches:patch.stop()
        common_db.set_locked(False)
        plugin_registry.forget()
        shutil.rmtree(self.work,ignore_errors=True)
        self.iso.stop()
    def folder(self,name="plugin",change=None):
        target=os.path.join(self.work,name)
        shutil.copytree(SOURCE,target)
        if change:change(target)
        return target
    def edit_json(self,folder,file_name,change):
        path=os.path.join(folder,file_name)
        with open(path,"r",encoding="utf-8") as handle:data=json.load(handle)
        change(data)
        with open(path,"w",encoding="utf-8",newline="\n") as handle:json.dump(data,handle)
    def signed(self,change=None,key=None,name="plugin"):
        folder=self.folder(name,change)
        output=os.path.join(self.work,name+".loyaplugin")
        plugin_sign.sign_folder(folder,key or self.key,output)
        with open(output,"rb") as handle:return handle.read()
    def fixture_files(self):
        with open(PACKAGE,"rb") as handle:return plugin_manifest.read_zip(handle.read())
    def trust(self,files):
        view=plugins.inspect(files)
        plugins.trust_key(view["key"]["public_key"],view["key"]["fingerprint_text"],"tests")
        return plugins.inspect(files)
    def install(self,files):
        view=self.trust(files)
        return plugins.install(files,{"digest":view["digest"]})
class FixtureTests(PluginCase):
    def test_the_shipped_fixture_verifies_and_is_not_trusted_by_default(self):
        files=self.fixture_files()
        view=plugins.inspect(files)
        self.assertEqual(PLUGIN_ID,view["id"])
        self.assertFalse(view["key"]["trusted"])
        self.assertTrue(view["needs_trust"])
        self.assertTrue(view["installable"],view["problems"])
        self.assertEqual({"finding_pack":2,"checklist":1,"report_theme":1,"chain_pack":1},view["content"]["counts"])
        self.assertEqual(4,len(view["tests"]))
        self.assertEqual(ALL_PERMISSIONS,[item["id"] for item in view["permissions"]])
        self.assertEqual([],plugin_store.load_state()["trusted_keys"])
    def test_the_fixture_holds_no_private_key(self):
        files=self.fixture_files()
        for data in files.values():self.assertNotIn(b"PRIVATE KEY",data)
        self.assertEqual(set(files),{item["path"] for item in json.loads(files["manifest.json"])["files"]}|{"manifest.json","manifest.sig"})
class TrustTests(PluginCase):
    def test_an_untrusted_key_installs_nothing(self):
        files=self.fixture_files()
        view=plugins.inspect(files)
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugins.install(files,{"digest":view["digest"]})
        self.assertIn("not trusted",str(caught.exception))
        self.assertEqual({},plugin_store.load_state()["plugins"])
        self.assertEqual(("plugin_install",False),(self.audits[-1][0],self.audits[-1][2]))
    def test_trust_needs_the_matching_fingerprint(self):
        files=self.fixture_files()
        key=plugins.inspect(files)["key"]
        other=plugin_manifest.fingerprint_text("0"*64)
        with self.assertRaises(plugin_manifest.PluginError):plugins.trust_key(key["public_key"],other)
        with self.assertRaises(plugin_manifest.PluginError):plugins.trust_key("not a key",key["fingerprint"])
        self.assertEqual([],plugin_store.load_state()["trusted_keys"])
        result=plugins.trust_key(key["public_key"],key["fingerprint_text"],"Sample author")
        self.assertTrue(result["added"])
        self.assertFalse(plugins.trust_key(key["public_key"],key["fingerprint"])["added"])
        self.assertEqual(["Sample author"],[item["label"] for item in plugins.overview()["keys"]])
        self.assertIn("plugin_key_trust",[event for event,_detail,_success in self.audits])
    def test_install_needs_the_previewed_digest(self):
        files=self.fixture_files()
        self.trust(files)
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugins.install(files,{"digest":"x"})
        self.assertIn("Preview",str(caught.exception))
class LifecycleTests(PluginCase):
    def library_titles(self):return {entry["title"] for entry in reports_service.library_list()}
    def test_install_enable_disable_remove(self):
        files=self.fixture_files()
        result=self.install(files)
        self.assertFalse(result["plugin"]["enabled"])
        self.assertTrue(os.path.isfile(os.path.join(plugin_store.plugin_dir(PLUGIN_ID),"findings.json")))
        self.assertNotIn(THEME_ID,report_design._theme_table())
        self.assertNotIn(CHECKLIST_UID,[item["uid"] for item in templates.list_templates()])
        self.assertNotIn("Open redirect in the login flow",self.library_titles())
        with self.assertRaises(plugin_manifest.PluginError):plugins.enable(PLUGIN_ID)
        with self.assertRaises(plugin_manifest.PluginError):plugins.enable(PLUGIN_ID,["findings_library"])
        enabled=plugins.enable(PLUGIN_ID,list(reversed(ALL_PERMISSIONS)))
        self.assertTrue(enabled["plugin"]["enabled"])
        self.assertEqual(2,enabled["plugin"]["findings_added"])
        self.assertIn("Open redirect in the login flow",self.library_titles())
        self.assertEqual(THEME_ID,report_design.theme_id(THEME_ID))
        self.assertLessEqual(len(THEME_ID),24)
        self.assertEqual(THEME_ID,reports_service._norm_branding({"theme":THEME_ID})["theme"])
        resolved=report_design.resolve({"theme":THEME_ID})
        self.assertEqual(("#1f6f43","simple","Forest"),(resolved["accent"],resolved["cover_style"],resolved["theme_name"]))
        self.assertIn(THEME_ID,[theme["id"] for theme in report_design.themes()])
        listed={item["uid"]:item for item in templates.list_templates()}
        self.assertEqual(3,listed[CHECKLIST_UID]["count"])
        self.assertEqual("Plugin API quick check",templates.get_template(CHECKLIST_UID)["name"])
        chains={item["name"]:item for item in flows.list_flows()}
        self.assertIn("Plugin sample sweep",chains)
        self.assertFalse(chains["Plugin sample sweep"]["ai_reviewed"])
        disabled=plugins.disable(PLUGIN_ID)
        self.assertFalse(disabled["plugin"]["enabled"])
        self.assertTrue(any("Chains page" in note for note in disabled["notes"]))
        self.assertNotIn("Open redirect in the login flow",self.library_titles())
        self.assertEqual(report_design.DEFAULT_THEME,report_design.theme_id(THEME_ID))
        self.assertEqual("corporate",report_design.resolve({"theme":THEME_ID})["theme"])
        with self.assertRaises(ValueError):templates.get_template(CHECKLIST_UID)
        self.assertIn("Plugin sample sweep",{item["name"] for item in flows.list_flows()})
        plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
        self.assertEqual(1,sum(1 for item in flows.list_flows() if item["name"].startswith("Plugin sample sweep")))
        removed=plugins.remove(PLUGIN_ID)
        self.assertTrue(removed["ok"])
        self.assertFalse(os.path.isdir(plugin_store.plugin_dir(PLUGIN_ID)))
        self.assertEqual({},plugin_store.load_state()["plugins"])
        self.assertNotIn("Open redirect in the login flow",self.library_titles())
        events=[event for event,_detail,_success in self.audits]
        for event in ("plugin_install","plugin_enable","plugin_disable","plugin_remove"):self.assertIn(event,events)
    def test_tampered_installed_files_turn_the_content_off(self):
        self.install(self.fixture_files())
        plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
        self.assertIn(THEME_ID,report_design._theme_table())
        path=os.path.join(plugin_store.plugin_dir(PLUGIN_ID),"themes.json")
        with open(path,"ab") as handle:handle.write(b" ")
        plugin_registry.forget()
        self.assertNotIn(THEME_ID,report_design._theme_table())
        self.assertNotIn(CHECKLIST_UID,[item["uid"] for item in templates.list_templates()])
        view=plugins.overview()["plugins"][0]
        self.assertEqual("problem",view["status"])
        self.assertIn("SHA-256",view["problem"])
        plugins.disable(PLUGIN_ID)
        with self.assertRaises(plugin_manifest.PluginError):plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
    def test_untrusting_a_key_turns_its_plugins_off(self):
        self.install(self.fixture_files())
        plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
        fingerprint=plugins.overview()["keys"][0]["fingerprint"]
        result=plugins.untrust_key(fingerprint)
        self.assertEqual([PLUGIN_ID],result["turned_off"])
        self.assertFalse(plugin_store.load_state()["plugins"][PLUGIN_ID]["enabled"])
        self.assertNotIn(THEME_ID,report_design._theme_table())
        self.assertNotIn("Open redirect in the login flow",self.library_titles())
        with self.assertRaises(plugin_manifest.PluginError):plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
class UpgradeTests(PluginCase):
    def bump(self,version):return lambda folder:self.edit_json(folder,"manifest.json",lambda data:data.update(version=version))
    def test_upgrade_needs_the_same_key_and_a_higher_version(self):
        first=plugin_manifest.read_zip(self.signed())
        self.install(first)
        plugins.enable(PLUGIN_ID,ALL_PERMISSIONS)
        same=plugins.inspect(first)
        self.assertFalse(same["installable"])
        self.assertIn("already installed",same["problems"][0])
        other_key=plugin_manifest.read_zip(self.signed(self.bump("2.0.0"),key=Ed25519PrivateKey.generate(),name="other"))
        self.trust(other_key)
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugins.install(other_key,{"digest":plugins.inspect(other_key)["digest"]})
        self.assertIn("another key",str(caught.exception))
        newer=plugin_manifest.read_zip(self.signed(self.bump("1.1.0"),name="newer"))
        result=plugins.install(newer,{"digest":plugins.inspect(newer)["digest"]})
        self.assertEqual("1.1.0",result["plugin"]["version"])
        self.assertFalse(result["plugin"]["enabled"])
        self.assertNotIn("Open redirect in the login flow",{entry["title"] for entry in reports_service.library_list()})
        older=plugin_manifest.read_zip(self.signed(self.bump("1.0.1"),name="older"))
        self.assertIn("newer",plugins.inspect(older)["problems"][0])
class RefusalTests(PluginCase):
    def assert_refused(self,files,text):
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugin_manifest.verify(files)
        self.assertIn(text,str(caught.exception))
    def test_unsigned_changed_and_extra_files_are_refused(self):
        files=zip_files(self.signed())
        unsigned=dict(files);unsigned.pop("manifest.sig")
        self.assert_refused(unsigned,"not signed")
        changed=dict(files,**{"findings.json":files["findings.json"].replace(b"medium",b"critical")})
        self.assert_refused(changed,"SHA-256")
        manifest=json.loads(files["manifest.json"]);manifest["permissions"]=list(manifest["permissions"])
        manifest["name"]="Renamed"
        self.assert_refused(dict(files,**{"manifest.json":plugin_manifest.canonical_bytes(manifest)}),"changed after it was signed")
        other=Ed25519PrivateKey.generate()
        self.assert_refused(dict(files,**{"manifest.sig":base64.b64encode(other.sign(plugin_manifest.signed_bytes(files["manifest.json"])))}),"changed after it was signed")
        self.assert_refused(dict(files,**{"manifest.sig":b"garbage"}),"not readable")
        self.assert_refused(dict(files,**{"LICENSE.txt":b"extra"}),"not listed")
        missing=dict(files);missing.pop("themes.json")
        self.assert_refused(missing,"missing")
    def test_a_signature_without_the_plugin_domain_is_refused(self):
        files=zip_files(self.signed())
        self.assert_refused(dict(files,**{"manifest.sig":base64.b64encode(self.key.sign(files["manifest.json"]))}),"changed after it was signed")
    def test_unsafe_zip_members_are_refused(self):
        files=zip_files(self.signed())
        for name in ("../findings.json","sub/findings.json","evil.py","C:/x.json"):
            with self.assertRaises(plugin_manifest.PluginError):plugin_manifest.read_zip(rezip(dict(files,**{name:b"{}"})))
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:archive.writestr("findings.json",b"0"*(3*1024*1024))
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugin_manifest.read_zip(buffer.getvalue())
        self.assertIn("zip bomb",str(caught.exception))
        with self.assertRaises(plugin_manifest.PluginError):plugin_manifest.read_zip(b"not a zip")
    def test_bad_manifests_are_refused(self):
        cases=[(lambda data:data.update(id="../evil"),"plugin id"),(lambda data:data.update(id="ab"),"plugin id"),(lambda data:data.update(version="1.0"),"1.2.3"),(lambda data:data.update(kinds=["macro"]),"kinds"),(lambda data:data.update(permissions=ALL_PERMISSIONS+["network"]),"may not ask for"),(lambda data:data.update(permissions=["findings_library"]),"permissions its kinds need"),(lambda data:data.update(permissions=ALL_PERMISSIONS+["root"]),"does not know")]
        for index,(change,text) in enumerate(cases):
            with self.assertRaises(plugin_manifest.PluginError,msg=text) as caught:self.signed(lambda folder:self.edit_json(folder,"manifest.json",change),name="bad%d"%index)
            self.assertIn(text,str(caught.exception))
    def test_code_plugins_are_not_installed_yet(self):
        def code(folder):
            with open(os.path.join(folder,"parser.py"),"w",encoding="utf-8") as handle:handle.write("def parse(text):return []\n")
            self.edit_json(folder,"manifest.json",lambda data:data.update(kinds=data["kinds"]+["parser"],permissions=data["permissions"]+["run_code","network"]))
        files=plugin_manifest.read_zip(self.signed(code))
        view=self.trust(files)
        self.assertTrue(view["code"])
        self.assertFalse(view["installable"])
        self.assertIn("not available yet",view["problems"][0])
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugins.install(files,{"digest":view["digest"]})
        self.assertIn("not available yet",str(caught.exception))
        self.assertEqual({},plugin_store.load_state()["plugins"])
    def test_content_is_validated_like_built_in_data(self):
        cases=[("findings.json",lambda data:data["findings"][0].update(severity="apocalyptic"),"Finding open-redirect-plus"),("findings.json",lambda data:data["findings"][1].update(id="Bad Id"),"needs an id"),("checklists.json",lambda data:data["checklists"][0].update(tasks=[]),"at least one task"),("checklists.json",lambda data:data["checklists"][0]["tasks"][0].update(due="tomorrow"),"due rule"),("themes.json",lambda data:data["themes"][0].update(text="#eeeeee"),"too light"),("themes.json",lambda data:data["themes"][0].update(accent="red"),"colour"),("themes.json",lambda data:data["themes"][0].update(body="mono"),"body must be"),("chains.json",lambda data:data["chains"][0]["graph"].update(nodes="x"),"not valid"),("chains.json",lambda data:data.update(runs=[{"run_id":"x"}]),"chains only"),("tests.json",lambda data:data["tests"][0].update(count=5),"own test failed"),("tests.json",lambda data:data.update(tests=data["tests"][:1]),"no test for")]
        for index,(file_name,change,text) in enumerate(cases):
            files=plugin_manifest.read_zip(self.signed(lambda folder:self.edit_json(folder,file_name,change),name="content%d"%index))
            view=plugins.inspect(files)
            self.assertFalse(view["installable"],text)
            self.assertTrue(any(text in problem for problem in view["problems"]),(text,view["problems"]))
    def test_a_plugin_without_tests_is_refused(self):
        files=plugin_manifest.read_zip(self.signed(lambda folder:os.remove(os.path.join(folder,"tests.json"))))
        self.assertIn("no tests.json",plugins.inspect(files)["problems"][0])
    def test_a_plugin_for_a_newer_loya_is_refused(self):
        files=plugin_manifest.read_zip(self.signed(lambda folder:self.edit_json(folder,"manifest.json",lambda data:data.update(min_loya_version="9.0.0"))))
        view=self.trust(files)
        self.assertFalse(view["installable"])
        with self.assertRaises(plugin_manifest.PluginError) as caught:plugins.install(files,{"digest":view["digest"]})
        self.assertIn("9.0.0",str(caught.exception))
    def test_a_folder_installs_only_its_listed_files(self):
        folder=self.folder("dev")
        plugin_sign.sign_folder(folder,self.key)
        with open(os.path.join(folder,"notes.txt"),"w") as handle:handle.write("ignored")
        files=plugin_manifest.read_package(folder)
        self.assertNotIn("notes.txt",files)
        self.install(files)
        self.assertNotIn("notes.txt",os.listdir(plugin_store.plugin_dir(PLUGIN_ID)))
class LockTests(PluginCase):
    def test_every_change_and_read_waits_for_the_unlock(self):
        files=self.fixture_files()
        self.install(files)
        common_db.set_locked(True)
        for call in (lambda:plugins.overview(),lambda:plugins.inspect(files),lambda:plugins.enable(PLUGIN_ID,ALL_PERMISSIONS),lambda:plugins.disable(PLUGIN_ID),lambda:plugins.remove(PLUGIN_ID),lambda:plugins.trust_key("x","y"),lambda:plugins.read_only_listing()):
            with self.assertRaises(ValueError) as caught:call()
            self.assertIn("locked",str(caught.exception).lower())
        common_db.set_locked(False)
        self.assertIn(PLUGIN_ID,plugin_store.load_state()["plugins"])
    def test_the_bridge_namespace_is_guarded_while_locked(self):
        from Cores.Bridge import api
        bridge=api.Api()
        self.assertTrue(hasattr(bridge,"plugins"))
        common_db.set_locked(True)
        for call in (lambda:bridge.plugins.overview(),lambda:bridge.plugins.enable({"id":PLUGIN_ID,"permissions":ALL_PERMISSIONS}),lambda:bridge.plugins.trust_key({"public_key":"x","fingerprint":"y"})):
            with self.assertRaises(ValueError) as caught:call()
            self.assertIn("locked",str(caught.exception).lower())
class McpTests(PluginCase):
    def test_one_read_only_tool_behind_ai_roles(self):
        from Cores.Bridge import mcp_plugin_tools
        from Cores.Services import ai_service
        mcp_plugin_tools.register_permissions()
        self.assertEqual(["plugins_list"],ai_service.PERMISSION_TOOL_MAP["plugins_read"])
        self.assertEqual(("Plugins","Read"),ai_service.PERMISSION_LABELS["plugins_read"])
        self.assertEqual("plugins_read",ai_service.permission_key("plugins_list"))
        self.assertNotIn("plugins_read",ai_service._SHELL_PERMISSION_KEYS)
        self.assertNotIn("plugins_read",ai_service._DELETE_PERMISSION_KEYS)
        tools={}
        class Server:
            def tool(self,description=""):
                def wrap(function):
                    tools[function.__name__]=(function,description)
                    return function
                return wrap
        checks=[]
        mcp_plugin_tools.register(Server(),lambda name,arguments:checks.append((name,dict(arguments))))
        self.assertEqual(["plugins_list"],list(tools))
        self.install(self.fixture_files())
        result=tools["plugins_list"][0]()
        self.assertEqual([("plugins_list",{})],checks)
        self.assertEqual(1,result["count"])
        self.assertEqual(PLUGIN_ID,result["plugins"][0]["id"])
        self.assertFalse(result["plugins"][0]["enabled"])
        self.assertNotIn("public_key",json.dumps(result))
        self.assertNotIn(self.iso.dir,json.dumps(result))
        def deny(name,arguments):raise PermissionError("denied by AI Roles")
        mcp_plugin_tools.register(Server(),deny)
        with self.assertRaises(PermissionError):tools["plugins_list"][0]()
class SigningToolTests(PluginCase):
    def test_keygen_sign_and_verify_from_the_command_line(self):
        key_path=os.path.join(self.work,"keys","author.key")
        folder=self.folder("cli")
        output=os.path.join(self.work,"cli.loyaplugin")
        with mock.patch.dict(os.environ,{plugin_sign.PASSPHRASE_VARIABLE:"test passphrase"}),contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(0,plugin_sign.main(["keygen","--private-key",key_path]))
            self.assertEqual(1,plugin_sign.main(["keygen","--private-key",key_path]))
            self.assertEqual(0,plugin_sign.main(["sign",folder,"--private-key",key_path,"--output",output]))
            self.assertEqual(0,plugin_sign.main(["verify",output]))
            self.assertEqual(0,plugin_sign.main(["verify",folder]))
            with open(os.path.join(folder,"findings.json"),"ab") as handle:handle.write(b" ")
            self.assertEqual(1,plugin_sign.main(["verify",folder]))
        self.assertIn("Fingerprint",out.getvalue())
        with open(key_path,"rb") as handle:self.assertIn(b"ENCRYPTED PRIVATE KEY",handle.read())
    def test_keys_stay_out_of_the_repository_and_the_plugin(self):
        with self.assertRaises(ValueError):plugin_sign.create_key_pair(os.path.join(ROOT,"plugin-test.key"),b"x")
        self.assertFalse(os.path.exists(os.path.join(ROOT,"plugin-test.key")))
        with self.assertRaises(ValueError):plugin_sign.create_key_pair(os.path.join(self.work,"empty.key"),b"")
        folder=self.folder("withkey")
        with open(os.path.join(folder,"author.key"),"w") as handle:handle.write("x")
        with self.assertRaises(ValueError):plugin_sign.sign_folder(folder,self.key)
class StyleTests(unittest.TestCase):
    def test_new_python_files_follow_the_code_style(self):
        paths=[os.path.join(ROOT,"Cores","Services","plugins",name) for name in os.listdir(os.path.join(ROOT,"Cores","Services","plugins")) if name.endswith(".py")]+[os.path.join(ROOT,"Cores","Bridge","plugins_api.py"),os.path.join(ROOT,"Cores","Bridge","mcp_plugin_tools.py"),os.path.join(ROOT,"tools","plugin_sign.py")]
        for path in paths:
            with open(path,"rb") as handle:source=handle.read().decode("utf-8")
            self.assertNotIn("\r",source,path)
            self.assertNotIn("\n\n",source,path)
            self.assertFalse(any(line.lstrip().startswith("#") for line in source.splitlines()),path)
            self.assertFalse(any(character in source for character in ("\u2013","\u2014")),path)
if __name__=="__main__":unittest.main()
