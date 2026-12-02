import unittest
from unittest import mock
import _isolate
from Cores import doc_store
from Cores.Services import targets_service
from Cores.Services.profiles import shards
import test_profile_store_fixes,test_targets_sync,test_storage_encryption,test_work_export,test_recycle_restore,test_profile_migration
MODULES=(test_profile_store_fixes,test_targets_sync,test_storage_encryption,test_work_export,test_recycle_restore,test_profile_migration)
def split_always(case_class):
    def setUp(self):
        patcher=mock.patch.multiple(shards,SHARD_MIN_PROFILES=0,SHARD_MIN_BYTES=0)
        patcher.start();self.addCleanup(patcher.stop)
        shards.clear_cache();shards._CLEANED.clear()
        case_class.setUp(self)
    members={"setUp":setUp,"__module__":__name__}
    if hasattr(case_class,"on_disk"):members["on_disk"]=lambda self,workspace=None:doc_store.read_json(targets_service._paths(workspace)[1],None)
    return type("Split"+case_class.__name__,(case_class,),members)
def load_tests(loader,tests,pattern):
    suite=unittest.TestSuite()
    for module in MODULES:
        for name in sorted(dir(module)):
            item=getattr(module,name)
            if isinstance(item,type) and issubclass(item,unittest.TestCase) and item.__module__==module.__name__ and loader.getTestCaseNames(item):suite.addTests(loader.loadTestsFromTestCase(split_always(item)))
    return suite
if __name__=="__main__":unittest.main()
