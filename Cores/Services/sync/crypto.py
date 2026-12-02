import base64,hashlib,hmac,json,os,unicodedata
from cryptography.exceptions import InvalidSignature,InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import serialization
from Cores import crypto_store as _crypto_store
KEY_LENGTH=32
NONCE_LENGTH=12
TAG_LENGTH=16
SIGNATURE_LENGTH=64
PUBLIC_KEY_LENGTH=32
PASSPHRASE_MIN=12
PASSPHRASE_MAX=1024
INFO_BUNDLE=b"loya-sync/bundle/v1"
INFO_ROSTER=b"loya-sync/roster/v1"
INFO_CHECK=b"loya-sync/check/v1"
KDF_OVERRIDE=None
class SyncCryptoError(ValueError):pass
class BadSignature(SyncCryptoError):pass
class Tampered(SyncCryptoError):pass
class WrongPassphrase(SyncCryptoError):pass
def b64(data):return base64.b64encode(bytes(data)).decode("ascii")
def unb64(text,length=None):
    try:raw=base64.b64decode(str(text or ""),validate=True)
    except Exception:raise SyncCryptoError("Invalid key material.") from None
    if length is not None and len(raw)!=length:raise SyncCryptoError("Invalid key material.")
    return raw
def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode("utf-8")
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def check_passphrase(passphrase):
    if not isinstance(passphrase,str):raise SyncCryptoError("Type the team passphrase.")
    text=unicodedata.normalize("NFC",passphrase)
    if len(text.strip())<PASSPHRASE_MIN:raise SyncCryptoError(f"The team passphrase needs at least {PASSPHRASE_MIN} characters.")
    if len(text)>PASSPHRASE_MAX:raise SyncCryptoError("The team passphrase is too long.")
    return text
def new_kdf(base=None):
    kdf=dict(base or KDF_OVERRIDE or _crypto_store.default_kdf())
    kdf["salt"]=b64(os.urandom(16))
    return _crypto_store.validate_kdf(kdf)
def clean_kdf(kdf):
    try:return _crypto_store.validate_kdf(kdf)
    except _crypto_store.KeyFileError as error:raise SyncCryptoError(f"The sync folder asks for key settings this install refuses: {error}") from None
def derive_space_key(passphrase,kdf):
    secret=check_passphrase(passphrase)
    try:key=_crypto_store.derive_kek(secret,clean_kdf(kdf))
    except _crypto_store.KeyFileError as error:raise SyncCryptoError(str(error)) from None
    try:return bytes(key)
    finally:_crypto_store.wipe(key)
def _purpose(space_key,info):
    if not isinstance(space_key,(bytes,bytearray)) or len(space_key)!=KEY_LENGTH:raise SyncCryptoError("Invalid space key.")
    return HKDF(algorithm=hashes.SHA256(),length=KEY_LENGTH,salt=None,info=info).derive(bytes(space_key))
def key_check(space_key,space_uid,epoch,kdf):
    message=canonical({"space":str(space_uid),"epoch":int(epoch),"kdf":kdf})
    return hmac.new(_purpose(space_key,INFO_CHECK),message,hashlib.sha256).hexdigest()
def verify_key_check(space_key,space_uid,epoch,kdf,expected):
    return hmac.compare_digest(key_check(space_key,space_uid,epoch,kdf),str(expected or ""))
def new_device():
    private=Ed25519PrivateKey.generate()
    raw=private.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption())
    return b64(raw),public_of(b64(raw))
def _private(private_b64):return Ed25519PrivateKey.from_private_bytes(unb64(private_b64,KEY_LENGTH))
def public_of(private_b64):return b64(_private(private_b64).public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
def sign(private_b64,data):return _private(private_b64).sign(bytes(data))
def verify(public_b64,data,signature):
    try:Ed25519PublicKey.from_public_bytes(unb64(public_b64,PUBLIC_KEY_LENGTH)).verify(bytes(signature),bytes(data))
    except (InvalidSignature,ValueError):raise BadSignature("The bundle signature does not match the device key.") from None
def seal(space_key,info,plaintext,aad):
    nonce=os.urandom(NONCE_LENGTH)
    return nonce+AESGCM(_purpose(space_key,info)).encrypt(nonce,bytes(plaintext),bytes(aad))
def open_sealed(space_key,info,blob,aad):
    blob=bytes(blob)
    if len(blob)<NONCE_LENGTH+TAG_LENGTH:raise Tampered("The sealed data is cut short.")
    try:return AESGCM(_purpose(space_key,info)).decrypt(blob[:NONCE_LENGTH],blob[NONCE_LENGTH:],bytes(aad))
    except InvalidTag:raise Tampered("The sealed data failed authentication.") from None
