import base64,io,json,os,sys,unittest,zipfile
from unittest import mock
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from _isolate import IsolatedData
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from Cores import common_db
from Cores.Services import chain_packs as packs
from Cores.Services import evidence_manifest as manifest
from Cores.Services import ext_agents_service as agents
from Cores.Services import flow_engine as engine
from Cores.Services import flow_service as flows
from Cores.Services import playbooks_service as chains
from Cores.Services.profiles import element_config
from Cores.Services.tools import store as tool_store
class FakeKeyring:
    def __init__(self):self.items={}
    def set_password(self,service,user,value):self.items[(service,user)]=value
    def get_password(self,service,user):return self.items.get((service,user))
    def delete_password(self,service,user):self.items.pop((service,user),None)
def graph(command,extra_nodes=(),extra_edges=()):
    return {"schema":1,"settings":{},"nodes":[{"id":"n1","type":"start","title":"Start","x":0,"y":0,"config":{}},{"id":"n2","type":"command","title":"Step","x":200,"y":0,"config":{"commands":[{"text":command}]}},{"id":"n3","type":"end","title":"End","x":400,"y":0,"config":{}}]+list(extra_nodes),"edges":[{"id":"e1","from":"n1","port":"out","to":"n2"},{"id":"e2","from":"n2","port":"success","to":"n3"}]+list(extra_edges)}
def subchain_graph(child_id):
    return {"schema":1,"settings":{},"nodes":[{"id":"n1","type":"start","title":"Start","x":0,"y":0,"config":{}},{"id":"n2","type":"subchain","title":"Child","x":200,"y":0,"config":{"playbook_id":child_id}}],"edges":[{"id":"e1","from":"n1","port":"out","to":"n2"}]}
class PackCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.iso.start()
        self.keyring=FakeKeyring()
        manifest._session_keys.clear()
        self.patches=[mock.patch.object(agents,"_keyring",new=lambda:self.keyring),mock.patch.object(agents,"_secrets",new=lambda:None)]
        for patch in self.patches:patch.start()
        self.tool=tool_store.save({"name":"Pack scanner","alias":"packscan","binary":"nmap","arguments":"-sV"})
        element_config.set_element("pack_port",{"value_type":"text","choices":["8080","8443"]})
        self.child=flows.create("Child sweep",graph("@packscan {pack_port}"))["playbook_id"]
        self.parent=flows.create("Parent recon",subchain_graph(self.child))["playbook_id"]
        flows.mark_reviewed(self.child);flows.mark_reviewed(self.parent)
    def tearDown(self):
        for patch in self.patches:patch.stop()
        manifest._session_keys.clear()
        common_db.set_locked(False)
        self.iso.stop()
    def pack(self,name="Recon pack"):return packs.build([self.parent],name,"Tester")["data"]
    def zip_files(self,data):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:return {member.filename:archive.read(member) for member in archive.infolist()}
    def rezip(self,files):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_DEFLATED) as archive:
            for name,data in files.items():archive.writestr(name,data)
        return buffer.getvalue()
    def wipe_local(self):
        for book in chains.list_playbooks(True):chains.delete_playbook(book["id"]);flows.chain_deleted(book["id"])
class ExportTest(PackCase):
    def test_export_holds_sub_chains_tools_elements_and_a_signed_manifest(self):
        built=packs.build([self.parent],"Recon pack","Tester")
        files=self.zip_files(built["data"])
        self.assertEqual(set(packs.ALLOWED_NAMES),set(files))
        listed=json.loads(files[packs.MANIFEST_NAME])
        self.assertEqual({"chains":2,"tools":1,"elements":1},listed["counts"])
        self.assertEqual("Tester",listed["author"])
        self.assertEqual(listed["signing"]["key_fingerprint"],built["fingerprint"])
        self.assertEqual(["packscan"],[tool["alias"] for tool in json.loads(files[packs.TOOLS_NAME])["tools"]])
        self.assertEqual(["pack_port"],[item["name"] for item in json.loads(files[packs.ELEMENTS_NAME])["elements"]])
    def test_secret_element_choices_are_never_exported(self):
        element_config.set_element("pack_key",{"value_type":"secret"})
        state=element_config._read_state();state["custom"]["pack_key"]["choices"]=[{"id":"c_1","value":"hunter2","label":""}];element_config._write_state(state)
        playbook_id=flows.create("Secret use",graph("curl -H {pack_key} x"))["playbook_id"]
        data=packs.build([playbook_id])["data"]
        self.assertNotIn(b"hunter2",b"".join(self.zip_files(data).values()))
    def test_machine_details_of_tools_stay_home(self):
        tool_store.save(dict(tool_store.get(self.tool["id"]),working_dir="/home/me/clients/acme",hotkey="Alt+Shift+Q"))
        text=b"".join(self.zip_files(self.pack()).values())
        self.assertNotIn(b"/home/me/clients",text)
        self.assertNotIn(b"Alt+Shift+Q",text)
    def test_export_to_file_is_audited(self):
        target=os.path.join(self.iso.dir,"out")
        with mock.patch.object(packs,"_audit") as audit:result=packs.export_to(target,[self.parent])
        self.assertTrue(result["path"].endswith(".loyapack") and os.path.isfile(result["path"]))
        self.assertEqual("chain_pack_export",audit.call_args[0][0])
class ImportTest(PackCase):
    def test_round_trip_imports_every_chain_as_needs_review_and_links_sub_chains(self):
        data=self.pack()
        self.wipe_local()
        preview=packs.preview(data)
        self.assertTrue(preview["key"]["known"])
        self.assertEqual(2,len(preview["chains"]))
        result=packs.apply(data,{"digest":preview["digest"],"include_tools":True,"include_elements":True})
        self.assertEqual(2,len(result["chains"]))
        ids={item["name"]:item["playbook_id"] for item in result["chains"]}
        for playbook_id in ids.values():
            loaded=flows.get(playbook_id)
            self.assertFalse(loaded["ai_reviewed"])
            self.assertEqual("import",loaded["origin"])
        parent=flows.get(ids["Parent recon"])
        self.assertEqual(ids["Child sweep"],next(node for node in parent["graph"]["nodes"] if node["type"]=="subchain")["config"]["playbook_id"])
    def test_tools_and_elements_need_an_explicit_confirm(self):
        data=self.pack()
        tool_store.delete(self.tool["id"])
        preview=packs.preview(data)
        self.assertEqual(["packscan"],[tool["alias"] for tool in preview["tools"]["added"]])
        result=packs.apply(data,{"digest":preview["digest"]})
        self.assertEqual(0,result["tools"])
        self.assertIsNone(tool_store.by_alias("packscan"))
        self.assertIn("tools_not_imported",[warning["code"] for warning in result["warnings"]])
    def test_import_needs_the_previewed_digest(self):
        with self.assertRaises(packs.PackError):packs.apply(self.pack(),{"include_tools":True})
    def test_collisions_are_renamed_and_chain_text_follows(self):
        data=self.pack()
        tool_store.save(dict({key:value for key,value in tool_store.get(self.tool["id"]).items() if key in ("name","alias","binary")},id=self.tool["id"],arguments="-A"))
        element_config.set_element("pack_port",{"choices":["9000"]})
        preview=packs.preview(data)
        self.assertEqual("packscan",preview["tools"]["added"][0]["renamed_from"])
        self.assertEqual("pack_port",preview["elements"]["added"][0]["renamed_from"])
        result=packs.apply(data,{"digest":preview["digest"],"include_tools":True,"include_elements":True})
        new_alias=result["tool_aliases"]["packscan"];new_element=result["element_names"]["pack_port"]
        self.assertNotEqual("packscan",new_alias)
        self.assertIsNotNone(tool_store.by_alias(new_alias))
        self.assertEqual("-A",tool_store.by_alias("packscan")["arguments"])
        names={item["name"] for item in result["chains"]}
        self.assertIn("Child sweep (imported)",names)
        child=flows.get(next(item["playbook_id"] for item in result["chains"] if item["name"]=="Child sweep (imported)"))
        command=next(node for node in child["graph"]["nodes"] if node["type"]=="command")["config"]["commands"][0]["text"]
        self.assertEqual("@%s {%s}"%(new_alias,new_element),command)
        self.assertEqual(["9000"],[choice["value"] for choice in element_config.element("pack_port")["choices"]])
    def test_identical_tools_and_elements_are_reused(self):
        preview=packs.preview(self.pack())
        self.assertEqual([],preview["tools"]["added"])
        self.assertEqual(["packscan"],[tool["alias"] for tool in preview["tools"]["reused"]])
        self.assertEqual([],preview["elements"]["added"])
    def test_import_never_runs_anything(self):
        data=self.pack()
        with mock.patch.object(flows,"run") as run,mock.patch.object(flows,"_start") as start,mock.patch.object(engine,"FlowRun",create=True) as flow_run:
            preview=packs.preview(data)
            packs.apply(data,{"digest":preview["digest"],"include_tools":True,"include_elements":True})
        run.assert_not_called();start.assert_not_called();flow_run.assert_not_called()
        self.assertEqual([],flows.active_runs())
    def test_import_is_audited(self):
        data=self.pack()
        preview=packs.preview(data)
        with mock.patch.object(packs,"_audit") as audit:packs.apply(data,{"digest":preview["digest"]})
        self.assertEqual("chain_pack_import",audit.call_args[0][0])
class TamperTest(PackCase):
    def test_changed_content_is_refused(self):
        files=self.zip_files(self.pack())
        files[packs.CHAINS_NAME]=files[packs.CHAINS_NAME].replace(b"Child sweep",b"Evil sweep!")
        with self.assertRaisesRegex(packs.PackError,"SHA-256"):packs.preview(self.rezip(files))
    def test_changed_manifest_is_refused(self):
        files=self.zip_files(self.pack())
        files[packs.MANIFEST_NAME]=files[packs.MANIFEST_NAME].replace(b"Tester",b"Hacker")
        with self.assertRaisesRegex(packs.PackError,"signature"):packs.preview(self.rezip(files))
    def test_unlisted_file_and_missing_signature_are_refused(self):
        files=self.zip_files(self.pack())
        with self.assertRaises(packs.PackError):packs.preview(self.rezip(dict(files,**{"run.sh":b"rm -rf /"})))
        files.pop(packs.SIGNATURE_NAME)
        with self.assertRaises(packs.PackError):packs.preview(self.rezip(files))
    def test_resigned_by_another_key_is_unknown_and_needs_a_decision(self):
        files=self.zip_files(self.pack())
        other=Ed25519PrivateKey.generate()
        public_raw=other.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)
        listed=json.loads(files[packs.MANIFEST_NAME])
        listed["signing"]["public_key"]=base64.b64encode(public_raw).decode("ascii")
        listed["signing"]["key_fingerprint"]=manifest.fingerprint_of(public_raw)
        files[packs.MANIFEST_NAME]=manifest.canonical_bytes(listed)
        files[packs.SIGNATURE_NAME]=base64.b64encode(other.sign(files[packs.MANIFEST_NAME]))
        data=self.rezip(files)
        preview=packs.preview(data)
        self.assertFalse(preview["key"]["known"])
        self.assertEqual(manifest.fingerprint_text(manifest.fingerprint_of(public_raw)),preview["key"]["fingerprint_text"])
        with self.assertRaisesRegex(packs.PackError,"Fingerprint"):packs.apply(data,{"digest":preview["digest"]})
        self.assertTrue(packs.apply(data,{"digest":preview["digest"],"accept_unknown_key":True})["ok"])
    def test_invalid_chain_is_refused(self):
        files=self.zip_files(self.pack())
        bundle=json.loads(files[packs.CHAINS_NAME])
        bundle["chains"][0]["graph"]={"nodes":"nope"}
        files[packs.CHAINS_NAME]=packs._json_bytes(bundle)
        listed=json.loads(files[packs.MANIFEST_NAME])
        for item in listed["contents"]:
            if item["name"]==packs.CHAINS_NAME:item["sha256"]=packs._sha256(files[packs.CHAINS_NAME]);item["size"]=len(files[packs.CHAINS_NAME])
        entry,private_key=manifest._signing_key()
        files[packs.MANIFEST_NAME]=manifest.canonical_bytes(listed)
        files[packs.SIGNATURE_NAME]=base64.b64encode(private_key.sign(files[packs.MANIFEST_NAME]))
        with self.assertRaisesRegex(packs.PackError,"not valid"):packs.preview(self.rezip(files))
class ZipGuardTest(PackCase):
    def test_not_a_zip(self):
        with self.assertRaises(packs.PackError):packs.preview(b"plain text")
    def test_path_traversal_is_refused(self):
        files=self.zip_files(self.pack())
        files["../"+packs.CHAINS_NAME]=files.pop(packs.CHAINS_NAME)
        with self.assertRaisesRegex(packs.PackError,"may not hold"):packs.preview(self.rezip(files))
    def test_too_many_files_is_refused(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w") as archive:
            for number in range(packs.ENTRIES_MAX+1):archive.writestr("f%d"%number,b"x")
        with self.assertRaisesRegex(packs.PackError,"too many"):packs.preview(buffer.getvalue())
    def test_zip_bomb_is_refused(self):
        files=self.zip_files(self.pack())
        files[packs.TOOLS_NAME]=b"0"*(4*1024*1024)
        with self.assertRaisesRegex(packs.PackError,"zip bomb"):packs.preview(self.rezip(files))
    def test_damaged_member_is_refused(self):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,"w",zipfile.ZIP_STORED) as archive:archive.writestr(packs.CHAINS_NAME,b"A"*64)
        data=bytearray(buffer.getvalue());data[data.index(b"A"*64)]=ord("B")
        with self.assertRaisesRegex(packs.PackError,"damaged"):packs.preview(bytes(data))
    def test_oversized_pack_is_refused(self):
        with self.assertRaisesRegex(packs.PackError,"too large"):packs.preview(b"x"*(packs.PACK_MAX_BYTES+1))
class BridgeTest(PackCase):
    def test_pick_preview_then_apply_with_the_token(self):
        from Cores.Bridge import api as bridge
        from Cores.Bridge.chain_packs_api import ChainPacksAPI
        target=packs.export_to(os.path.join(self.iso.dir,"bridge"),[self.parent])["path"]
        api=ChainPacksAPI();api.bind(object())
        with mock.patch.object(bridge,"_open_dialog",return_value=[target]):preview=api.import_pick()
        self.assertTrue(preview["token"])
        self.assertNotIn("files",preview)
        result=api.import_apply(preview["token"],{"digest":preview["digest"]})
        self.assertEqual(2,len(result["chains"]))
        with self.assertRaises(ValueError):api.import_apply(preview["token"],{"digest":preview["digest"]})
    def test_the_packs_namespace_is_locked_with_the_app(self):
        from Cores.Bridge import api as bridge
        self.assertNotIn("packs",bridge._LOCK_OPEN)
if __name__=="__main__":unittest.main()
