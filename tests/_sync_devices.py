import os,shutil,tempfile,unittest
from _isolate import IsolatedData
from Cores import common_db,crypto_store
from Cores.Services import security_service
from Cores.Services.sync import crypto as sync_crypto
from Cores.Services.sync import service as sync_service
PIN="4821937650"
PASSPHRASE="correct horse battery staple"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
class Device:
    def __init__(self,name,folder):
        self.name=name
        self.dir=folder
        self.key=None
    def activate(self):
        from Cores.Update import health_check
        from Cores.Theme import tokens
        folder=self.dir
        common_db.data_dir=lambda:folder
        health_check.settings_path=lambda:os.path.join(folder,"settings.json")
        tokens.SETTINGS_PATH=os.path.join(folder,"settings.json")
        common_db.backups_dir=lambda:(os.makedirs(os.path.join(folder,"Backups"),exist_ok=True),os.path.join(folder,"Backups"))[1]
        common_db.set_session_key(self.key)
        common_db.set_locked(False)
        return self
    def enable_encryption(self):
        self.activate()
        with common_db.connection() as connection:common_db.ensure_schema(connection)
        ok,message=security_service.set_encryption(True,new_pin=PIN)
        if not ok:raise AssertionError(message)
        self.key=common_db.session_key()
        return self
class SyncCase(unittest.TestCase):
    devices=("a",)
    encrypted=True
    def setUp(self):
        self.isolated=IsolatedData()
        first=self.isolated.start()
        self.kdf=security_service._KDF
        security_service._KDF=FAST_KDF
        sync_crypto.KDF_OVERRIDE=FAST_KDF
        security_service.clear_session_pin()
        common_db.set_locked(False)
        self.extra_dirs=[]
        self.share=tempfile.mkdtemp(prefix="loya_sync_share_")
        self.extra_dirs.append(self.share)
        self.device={}
        for index,name in enumerate(self.devices):
            folder=first if index==0 else tempfile.mkdtemp(prefix="loya_sync_"+name+"_")
            if index:self.extra_dirs.append(folder)
            device=Device(name,folder)
            if self.encrypted:device.enable_encryption()
            else:
                device.activate()
                with common_db.connection() as connection:common_db.ensure_schema(connection)
            self.device[name]=device
        self.use(self.devices[0])
    def use(self,name):return self.device[name].activate()
    def tearDown(self):
        security_service.clear_session_pin()
        common_db.set_locked(False)
        security_service._KDF=self.kdf
        sync_crypto.KDF_OVERRIDE=None
        self.use(self.devices[0])
        self.isolated.stop()
        for folder in self.extra_dirs:shutil.rmtree(folder,ignore_errors=True)
