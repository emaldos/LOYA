import json,os,unittest
from unittest import mock
from Cores import doc_store,recycle_bin,settings_lock,target_profiles
from Cores.Services import alerts_service,archive_service,commands_service,dashboard_service,evidence_service,loot_service,notes_service,report_autogen,report_profile_fill,reports_service,search_service,settings_service,work_export,work_import
from Cores.Services import targets_service as ts
from Cores.Services.ai_futures.processors import restricted
from Cores.Services.profiles import migrate,resolve,shards
from Cores.Services.projects import store as project_store
from Cores.Update import health_check
from test_profile_shards import Base,host
def rows_of(count):
    out=[host(index) for index in range(count)]
    out[1]["status"]="live"
    return out
class ReadersFiles(Base):
    workspace="default"
    def readers(self,path):
        workspace=self.workspace
        return {
            "doc_store.read_json":lambda:doc_store.read_json(path,[]),
            "doc_store.get_raw":lambda:json.loads(doc_store.get_raw(self.rel(path))[0]),
            "settings_lock.read_json":lambda:settings_lock.read_json(path,[]),
            "target_profiles._read_json":lambda:target_profiles._read_json(path,[]),
            "targets_service._read_json":lambda:ts._read_json(path,[]),
            "recycle_bin._read_json":lambda:recycle_bin._read_json(path,[]),
            "resolve._read_doc":lambda:resolve._read_doc(path,[]),
            "search_service._read_json":lambda:search_service._read_json(path,[]),
            "settings_service.Targets":lambda:settings_service.Targets(path).load(),
            "migrate.raw_text":lambda:json.loads(migrate.raw_text(path)),
            "work_export._read_doc":lambda:work_export._read_doc(self.rel(path)),
            "work_import._live_read":lambda:work_import._live_read(self.rel(path),[]),
            "notes_service.profile_target_rows":lambda:[row["id"] for row in notes_service.profile_target_rows(workspace)],
            "archive_service._read_targets":lambda:[row["id"] for row in archive_service._read_targets(workspace)],
            "loot_service.target_names":lambda:loot_service.target_names(workspace),
            "project_store.workspace_targets":lambda:project_store.workspace_targets(workspace),
            "report_profile_fill._workspace_rows":lambda:report_profile_fill._workspace_rows(workspace),
            "reports_service._profile_targets":lambda:reports_service._profile_targets(workspace),
            "report_autogen._profile_targets":lambda:report_autogen._profile_targets(workspace),
            "evidence_service.live_target_name":lambda:evidence_service.live_target_name(workspace),
            "resolve.workspace_rows":lambda:[row.get("id") for row in resolve.workspace_rows(workspace)],
            "store.targets":lambda:[row["id"] for row in ts.Store(workspace).targets],
            "alerts_service._workspace_targets":lambda:alerts_service._workspace_targets(),
            "commands_service._run_profile_names":lambda:commands_service._run_profile_names({"t00001","t00007"}),
            "dashboard_service._targets_count":lambda:dashboard_service._targets_count(),
            "dashboard_service._read_targets":lambda:dashboard_service._read_targets(),
            "restricted.from_stores":lambda:restricted.RestrictedValues.from_stores().count,
        }
    def prepare(self):
        if self.workspace!="default":
            ok,_message,created=target_profiles.create_profile("Client");self.assertTrue(ok)
            self.workspace=created
            self.assertTrue(target_profiles.switch_profile(created)[0])
        path=self.target(self.workspace)
        self.put_plain(path,rows_of(12))
        return path
    def snapshot(self,path):
        out={}
        for name,reader in self.readers(path).items():
            shards.clear_cache()
            try:out[name]=reader()
            except Exception as error:out[name]="%s: %s"%(type(error).__name__,error)
        return out
    def test_every_reader_sees_the_same_rows_split_or_not(self):
        path=self.prepare()
        ts.Store(self.workspace)
        before=self.snapshot(path)
        self.assertEqual(rows_of(12)[1]["name"],before["evidence_service.live_target_name"])
        self.assertEqual(12,len(before["doc_store.read_json"]))
        result=shards.switch_on(self.workspace,path)
        self.assertTrue(result["ok"],result)
        self.assertIsNotNone(self.manifest(path))
        after=self.snapshot(path)
        for name in before:self.assertEqual(before[name],after[name],name)
        self.assertTrue(ts.store_as_one_document(self.workspace)["ok"])
        self.assertEqual(before,self.snapshot(path))
    def test_the_health_check_accepts_split_profiles(self):
        if self.encrypted or self.workspace!="default":self.skipTest("the health check reads Data/Targets.json in file mode")
        path=self.prepare()
        self.assertTrue(shards.switch_on("default",path)["ok"])
        report=health_check.HealthReport()
        health_check._ensure_targets_file(report)
        self.assertEqual([],report.errors)
        with open(path,"w",encoding="utf-8") as handle:handle.write('{"format":"loya-profile-shards","order":')
        health_check._ensure_targets_file(report)
        self.assertEqual(1,len(report.errors))
    def test_the_health_check_never_treats_split_files_as_database_rows(self):
        if self.encrypted:self.skipTest("file mode only")
        path=self.prepare()
        self.assertTrue(shards.switch_on(self.workspace,path)["ok"])
        self.assertFalse(doc_store.in_database(path))
        self.assertTrue(doc_store.active(path))
    def test_the_ai_futures_adapter_reads_whole_lists(self):
        from Cores.Services.ai_futures.adapters import base
        path=self.prepare()
        before=base.doc_names("Profiles/*/Targets.json")
        self.assertTrue(shards.switch_on(self.workspace,path)["ok"])
        self.assertEqual(before,base.doc_names("Profiles/*/Targets.json"))
        self.assertEqual(rows_of(12),doc_store.read_json(base.data_path(*self.rel(path).split("/")),None))
class ReadersFilesWorkspace(ReadersFiles):
    workspace="client"
class ReadersDatabase(ReadersFiles):
    encrypted=True
class ReadersDatabaseWorkspace(ReadersFiles):
    encrypted=True
    workspace="client"
if __name__=="__main__":unittest.main()
