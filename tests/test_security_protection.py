import os,unittest
from unittest import mock
from _isolate import IsolatedData
from Cores import common_db,db_driver,crypto_store,storage_migration
from Cores.Update import health_check
from Cores.Services import security_service as sec
PIN="4821"
EPIN="4821937650"
OTHER="9073154826"
FAST_KDF={"name":"argon2id","m_kib":8192,"t":1,"p":1} if crypto_store.has_argon2() else {"name":"scrypt","n":2**14,"r":8,"p":1}
class ProtectionCase(unittest.TestCase):
    def setUp(self):
        self.iso=IsolatedData();self.dir=self.iso.start()
        self.settings=os.path.join(self.dir,"settings.json")
        self._settings_path=health_check.settings_path
        health_check.settings_path=lambda:self.settings
        self._kdf=sec._KDF;sec._KDF=FAST_KDF
        sec.clear_session_pin();common_db.set_locked(False);sec._MCP_RESUME_PORT=None
        with common_db.connection() as con:
            common_db.ensure_schema(con)
            for index in range(3):con.execute("INSERT INTO Notes(note_name,content) VALUES(?,?)",(f"n{index}","secret-note-body"))
    def tearDown(self):
        sec.clear_session_pin();common_db.set_locked(False);sec._KDF=self._kdf
        health_check.settings_path=self._settings_path
        self.iso.stop()
    def rows(self):
        with common_db.connection() as con:return con.execute("SELECT COUNT(*) FROM Notes").fetchone()[0]
    def kind(self):return db_driver.file_kind(common_db.db_path())
    def snapshot(self):
        cfg=sec.get_security_settings()
        key=None
        if os.path.isfile(common_db.key_path()):
            with open(common_db.key_path(),"rb") as handle:key=handle.read()
        return (sec.protection_level(cfg),cfg["app_lock_enabled"],cfg["enc_enabled"],self.kind(),key)
    def events(self,name):return [event for event in sec.list_audit_events(200) if event.get("event")==name]
    def go(self,level,pin=None,new_pin=None):
        ok,message=sec.set_protection(level,pin,new_pin)
        self.assertTrue(ok,message)
        return message
    def refused(self,level,pin=None,new_pin=None):
        before=self.snapshot()
        ok,message=sec.set_protection(level,pin,new_pin)
        self.assertFalse(ok,message)
        self.assertEqual(before,self.snapshot(),"a failed change leaves the state as it was")
        return message
class LevelTests(ProtectionCase):
    def test_nothing_set_is_off(self):
        self.assertEqual("off",sec.protection_level())
    def test_pin_without_encryption_is_pin_lock_even_when_the_old_lock_switch_was_off(self):
        self.assertTrue(sec.set_pin(PIN)[0])
        self.assertFalse(sec.get_security_settings()["app_lock_enabled"])
        self.assertEqual("pin",sec.protection_level())
        sec.clear_session_pin()
        self.assertTrue(sec.sync_lock_state(),"a set password now asks at start")
        self.assertTrue(sec.get_security_settings()["app_lock_enabled"])
        self.assertTrue(any(event.get("success") for event in self.events("app_lock_toggle")))
        self.assertTrue(sec.unlock(PIN)[0])
    def test_unknown_level_is_refused(self):
        self.assertIn("Unknown",self.refused("max"))
    def test_same_level_changes_nothing(self):
        self.assertTrue(sec.set_protection("off")[0])
        self.assertEqual("off",sec.protection_level())
    def test_bridge_status_and_errors(self):
        from Cores.Bridge.api import SecurityAPI
        api=SecurityAPI()
        self.assertEqual("off",api.status()["protection_level"])
        with self.assertRaises(ValueError):api.set_protection("pin",None,"12")
        self.assertEqual("Password lock is on: LOYA asks for the password at start.",api.set_protection("pin",None,PIN))
        self.assertEqual("pin",api.status()["protection_level"])
class PinLockTests(ProtectionCase):
    def test_off_to_pin_lock_sets_the_pin_and_the_lock(self):
        self.go("pin",new_pin=PIN)
        cfg=sec.get_security_settings()
        self.assertEqual("pin",sec.protection_level(cfg))
        self.assertTrue(cfg["app_lock_enabled"]);self.assertFalse(cfg["enc_enabled"])
        self.assertTrue(sec.verify_pin(PIN))
        self.assertEqual("plain",self.kind())
        self.assertTrue(self.events("app_lock_toggle") and self.events("pin_change"))
    def test_off_to_pin_lock_needs_a_valid_new_pin(self):
        self.refused("pin")
        self.assertIn("at least",self.refused("pin",new_pin="12"))
        self.assertFalse(os.path.isfile(common_db.key_path()))
    def test_pin_lock_to_off_needs_the_pin_and_removes_it(self):
        self.go("pin",new_pin=PIN)
        self.assertEqual("Wrong password.",self.refused("off","0000"))
        self.assertEqual("Wrong password.",self.refused("off"))
        self.assertTrue(any(not event.get("success") for event in self.events("app_lock_toggle")))
        self.go("off",PIN)
        cfg=sec.get_security_settings()
        self.assertEqual("off",sec.protection_level(cfg))
        self.assertFalse(cfg["app_lock_enabled"])
        self.assertFalse(os.path.isfile(common_db.key_path()))
        self.assertFalse(sec.needs_unlock())
        self.assertFalse(sec.lock_now("idle"),"auto-lock has nothing to lock with")
        self.assertEqual(3,self.rows())
    def test_legacy_pin_hash_is_removed_too(self):
        salt,digest=sec.hash_pin(PIN)
        sec.save_security_settings({"pin_salt":salt,"pin_hash":digest,"app_lock_enabled":True})
        self.assertEqual("pin",sec.protection_level())
        self.go("off",PIN)
        cfg=sec.get_security_settings()
        self.assertEqual(("",""),(cfg["pin_salt"],cfg["pin_hash"]))
        self.assertEqual("off",sec.protection_level(cfg))
_NEED=db_driver.has_sqlcipher() and sec._HAS_CRYPTO
@unittest.skipUnless(_NEED,"sqlcipher3/cryptography not installed")
class EncryptionTests(ProtectionCase):
    def test_off_to_encryption_in_one_step(self):
        self.go("encrypted",new_pin=EPIN)
        cfg=sec.get_security_settings()
        self.assertEqual("encrypted",sec.protection_level(cfg))
        self.assertTrue(cfg["app_lock_enabled"]);self.assertTrue(cfg["enc_enabled"])
        self.assertEqual("encrypted",self.kind())
        self.assertEqual(3,self.rows())
        self.assertTrue(any(event.get("success") and event.get("detail")=="enabled" for event in self.events("encryption_toggle")))
        sec.clear_session_pin()
        self.assertTrue(sec.sync_lock_state())
        self.assertTrue(sec.unlock(EPIN)[0])
        self.assertEqual(3,self.rows())
    def test_off_to_encryption_needs_six_characters(self):
        self.assertIn(str(sec.ENC_MIN_PIN),self.refused("encrypted",new_pin=PIN))
        self.assertFalse(os.path.isfile(common_db.key_path()))
    def test_off_to_encryption_without_sqlcipher_changes_nothing(self):
        with mock.patch.object(db_driver,"has_sqlcipher",lambda:False):
            self.assertIn("sqlcipher3",self.refused("encrypted",new_pin=EPIN))
        self.assertFalse(os.path.isfile(common_db.key_path()))
    def test_off_to_encryption_without_cryptography_changes_nothing(self):
        with mock.patch.object(sec,"_HAS_CRYPTO",False):
            self.assertIn("cryptography",self.refused("encrypted",new_pin=EPIN))
    def test_failed_encryption_from_off_removes_the_new_pin(self):
        with mock.patch.object(storage_migration,"enable",side_effect=RuntimeError("disk full")):
            self.assertIn("disk full",self.refused("encrypted",new_pin=EPIN))
        self.assertFalse(os.path.isfile(common_db.key_path()))
        self.assertEqual(3,self.rows())
    def test_pin_lock_to_encryption_needs_the_pin(self):
        self.go("pin",new_pin=EPIN)
        self.assertEqual("Wrong password.",self.refused("encrypted","000000"))
        self.go("encrypted",EPIN)
        self.assertEqual("encrypted",sec.protection_level())
        self.assertEqual("encrypted",self.kind())
        self.assertTrue(sec.verify_pin(EPIN))
    def test_short_pin_is_replaced_when_turning_encryption_on(self):
        self.go("pin",new_pin=PIN)
        self.assertIn(str(sec.ENC_MIN_PIN),self.refused("encrypted",PIN))
        self.assertEqual("Wrong password.",self.refused("encrypted","9999",EPIN))
        self.go("encrypted",PIN,EPIN)
        self.assertEqual("encrypted",sec.protection_level())
        self.assertTrue(sec.verify_pin(EPIN));self.assertFalse(sec.verify_pin(PIN))
    def test_failed_encryption_with_a_new_pin_brings_the_old_pin_back(self):
        self.go("pin",new_pin=PIN)
        with mock.patch.object(storage_migration,"enable",side_effect=RuntimeError("disk full")):
            ok,message=sec.set_protection("encrypted",PIN,EPIN)
        self.assertFalse(ok,message)
        self.assertEqual("pin",sec.protection_level())
        self.assertEqual("plain",self.kind())
        self.assertTrue(sec.verify_pin(PIN));self.assertFalse(sec.verify_pin(EPIN))
    def test_encryption_to_pin_lock_decrypts_and_keeps_the_pin(self):
        self.go("encrypted",new_pin=EPIN)
        self.assertEqual("Wrong password.",self.refused("pin",OTHER))
        backups=set(os.listdir(common_db.backups_dir())) if os.path.isdir(common_db.backups_dir()) else set()
        self.go("pin",EPIN)
        cfg=sec.get_security_settings()
        self.assertEqual("pin",sec.protection_level(cfg))
        self.assertTrue(cfg["app_lock_enabled"]);self.assertFalse(cfg["enc_enabled"])
        self.assertEqual("plain",self.kind())
        self.assertEqual(3,self.rows())
        self.assertTrue(sec.verify_pin(EPIN))
        self.assertTrue(any(event.get("detail")=="disabled" for event in self.events("encryption_toggle")))
        self.assertTrue(backups<=set(os.listdir(common_db.backups_dir())))
    def test_encryption_to_off_in_one_step(self):
        self.go("encrypted",new_pin=EPIN)
        self.assertEqual("Wrong password.",self.refused("off",OTHER))
        self.go("off",EPIN)
        cfg=sec.get_security_settings()
        self.assertEqual("off",sec.protection_level(cfg))
        self.assertFalse(cfg["app_lock_enabled"]);self.assertFalse(cfg["enc_enabled"])
        self.assertEqual("plain",self.kind())
        self.assertFalse(os.path.isfile(common_db.key_path()))
        self.assertEqual(3,self.rows())
        sec.clear_session_pin()
        self.assertFalse(sec.sync_lock_state())
    def test_failed_decryption_leaves_encryption_on(self):
        self.go("encrypted",new_pin=EPIN)
        with mock.patch.object(storage_migration,"disable",side_effect=RuntimeError("disk full")):
            self.assertIn("disk full",self.refused("off",EPIN))
            self.assertIn("disk full",self.refused("pin",EPIN))
        self.assertEqual("encrypted",self.kind())
        self.assertEqual(3,self.rows())
    def test_owner_state_encryption_with_the_old_lock_switch_off_maps_to_pin_and_encryption(self):
        self.assertTrue(sec.set_encryption(True,new_pin=EPIN)[0])
        self.assertFalse(sec.get_security_settings()["app_lock_enabled"])
        self.assertEqual("encrypted",sec.protection_level())
        self.assertTrue(sec.set_protection("encrypted")[0])
        self.assertTrue(sec.get_security_settings()["app_lock_enabled"])
if __name__=="__main__":unittest.main()
