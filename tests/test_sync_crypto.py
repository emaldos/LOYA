import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import _isolate
from _sync_devices import FAST_KDF
from Cores.Services.sync import bundle,crypto
SPACE="sp_"+"a"*20
DEVICE="dv_"+"b"*20
OTHER="dv_"+"c"*20
def key_for(passphrase="correct horse battery staple",kdf=None):
    kdf=kdf or crypto.new_kdf(FAST_KDF)
    return crypto.derive_space_key(passphrase,kdf),kdf
def sealed(key,private,epoch=1,sequence=1,records=None):
    header=bundle.header_fields(SPACE,epoch,DEVICE,sequence)
    return bundle.build(header,records if records is not None else [{"kind":"task","uid":"sr_1","op":"upsert","hash":"a"*64,"base_hash":"","seen":[],"data":{"title":"Retest"}}],key,private)
EXPECTED={"space":SPACE,"device":DEVICE,"seq":1}
class AeadAndSignature(unittest.TestCase):
    def setUp(self):
        self.key,self.kdf=key_for()
        self.private,self.public=crypto.new_device()
    def test_round_trip(self):
        fields,records=bundle.open_bundle(sealed(self.key,self.private),EXPECTED,{1:self.key},self.public)
        self.assertEqual((SPACE,DEVICE,1,1),(fields["space"],fields["device"],fields["seq"],fields["epoch"]))
        self.assertEqual("Retest",records[0]["data"]["title"])
    def test_body_is_not_readable_in_the_file(self):
        blob=sealed(self.key,self.private,records=[{"kind":"loot","uid":"sr_2","op":"upsert","hash":"b"*64,"base_hash":"","seen":[],"data":{"secret":"hunter2-very-secret"}}])
        self.assertNotIn(b"hunter2",blob);self.assertNotIn(b"loot",blob)
    def test_header_tamper_fails_the_signature_and_aad(self):
        blob=bytearray(sealed(self.key,self.private))
        start=blob.index(b'"seq":1')
        blob[start+6:start+7]=b"2"
        with self.assertRaises(crypto.SyncCryptoError):bundle.open_bundle(bytes(blob),dict(EXPECTED,seq=2),{1:self.key},self.public)
    def test_ciphertext_flip_is_refused(self):
        blob=bytearray(sealed(self.key,self.private))
        blob[-5]^=0x01
        with self.assertRaises(crypto.BadSignature):bundle.open_bundle(bytes(blob),EXPECTED,{1:self.key},self.public)
    def test_aad_is_checked_even_with_a_valid_signature(self):
        blob=sealed(self.key,self.private)
        header,signature,body=bundle._split(blob)
        forged_header=header.replace(b'"created_at":"',b'"created_at":"X')
        signed=bundle._signed_part(forged_header,body)
        forged=bundle.MAGIC+bundle._LENGTH.pack(len(forged_header))+forged_header+crypto.sign(self.private,signed)+body
        with self.assertRaises(crypto.Tampered):bundle.open_bundle(forged,EXPECTED,{1:self.key},self.public)
    def test_wrong_device_key_is_refused(self):
        _other_private,other_public=crypto.new_device()
        with self.assertRaises(crypto.BadSignature):bundle.open_bundle(sealed(self.key,self.private),EXPECTED,{1:self.key},other_public)
    def test_wrong_space_key_is_refused(self):
        other,_kdf=key_for("another team passphrase")
        with self.assertRaises(crypto.Tampered):bundle.open_bundle(sealed(self.key,self.private),EXPECTED,{1:other},self.public)
    def test_bundle_moved_to_another_place_is_refused(self):
        blob=sealed(self.key,self.private)
        with self.assertRaises(bundle.BundleError):bundle.open_bundle(blob,dict(EXPECTED,seq=4),{1:self.key},self.public)
        with self.assertRaises(bundle.BundleError):bundle.open_bundle(blob,dict(EXPECTED,device=OTHER),{1:self.key},self.public)
    def test_epoch_rotation_keeps_old_bundles_readable_and_binds_the_epoch(self):
        new_key,_kdf=key_for("a brand new team passphrase")
        old=sealed(self.key,self.private,epoch=1)
        self.assertEqual(1,bundle.open_bundle(old,EXPECTED,{1:self.key,2:new_key},self.public)[0]["epoch"])
        lying=sealed(new_key,self.private,epoch=1)
        with self.assertRaises(bundle.BundleError):bundle.open_bundle(lying,EXPECTED,{1:self.key,2:new_key},self.public)
        with self.assertRaises(crypto.Tampered):bundle.open_bundle(sealed(new_key,self.private,epoch=2),EXPECTED,{1:self.key},self.public)
    def test_key_check_and_passphrase_rules(self):
        check=crypto.key_check(self.key,SPACE,1,self.kdf)
        self.assertTrue(crypto.verify_key_check(self.key,SPACE,1,self.kdf,check))
        self.assertFalse(crypto.verify_key_check(self.key,SPACE,2,self.kdf,check))
        other,_kdf=key_for("another team passphrase",self.kdf)
        self.assertFalse(crypto.verify_key_check(other,SPACE,1,self.kdf,check))
        with self.assertRaises(crypto.SyncCryptoError):crypto.check_passphrase("short")
        with self.assertRaises(crypto.SyncCryptoError):crypto.derive_space_key("correct horse battery staple",dict(self.kdf,m_kib=64*1024*1024) if self.kdf["name"]=="argon2id" else dict(self.kdf,n=2**30))
    def test_same_passphrase_and_salt_give_the_same_key(self):
        again,_kdf=key_for(kdf=self.kdf)
        self.assertEqual(self.key,again)
class Roster(unittest.TestCase):
    def setUp(self):
        self.key,_kdf=key_for()
        self.private,self.public=crypto.new_device()
    def entry(self,device,public,label="Alice",revoked=False,updated="2026-12-01"):return {"device":device,"label":label,"public_key":public,"added_at":"2026-12-01","updated_at":updated,"revoked":revoked,"revoked_at":""}
    def test_roster_is_encrypted_and_bound_to_space_and_epoch(self):
        roster=bundle.new_roster(SPACE,1,"pj_0123456789abcdef",[self.entry(DEVICE,self.public)])
        blob=bundle.seal_roster(roster,self.key)
        self.assertNotIn(b"Alice",blob)
        self.assertEqual("Alice",bundle.open_roster(blob,SPACE,1,self.key)["devices"][0]["label"])
        with self.assertRaises(crypto.Tampered):bundle.open_roster(blob,SPACE,2,self.key)
        with self.assertRaises(crypto.Tampered):bundle.open_roster(blob,"sp_"+"f"*20,1,self.key)
    def test_revoked_is_sticky_and_a_key_swap_revokes(self):
        _other_private,other_public=crypto.new_device()
        first=bundle.clean_roster(bundle.new_roster(SPACE,1,"pj_0123456789abcdef",[self.entry(DEVICE,self.public,revoked=True)]))
        second=bundle.clean_roster(bundle.new_roster(SPACE,1,"pj_0123456789abcdef",[self.entry(DEVICE,self.public,label="Alice 2",updated="2026-12-02")]))
        merged=bundle.merge_rosters([second,first])
        self.assertTrue(merged["devices"][0]["revoked"])
        swapped=bundle.clean_roster(bundle.new_roster(SPACE,1,"",[self.entry(DEVICE,other_public)]))
        merged=bundle.merge_rosters([bundle.clean_roster(bundle.new_roster(SPACE,1,"pj_0123456789abcdef",[self.entry(DEVICE,self.public)])),swapped])
        self.assertTrue(merged["devices"][0]["revoked"])
    def test_bad_entries_are_dropped(self):
        roster=bundle.clean_roster({"space":SPACE,"epoch":1,"devices":[{"device":"../../etc","public_key":self.public},{"device":DEVICE,"public_key":"not base64"},{"device":OTHER,"public_key":self.public,"label":"x"*500}]})
        self.assertEqual([OTHER],[item["device"] for item in roster["devices"]])
        self.assertEqual(bundle.LABEL_MAX,len(roster["devices"][0]["label"]))
if __name__=="__main__":unittest.main()
