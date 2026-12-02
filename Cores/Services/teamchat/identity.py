import base64,datetime,hashlib,secrets
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
from cryptography.x509.oid import ExtendedKeyUsageOID,NameOID
from Cores.Services.sync import crypto as sync_crypto
SECRET_DEVICE_KEY="teamchat:device_key"
SECRET_BEACON_KEY="teamchat:beacon_key"
DEVICE_PREFIX="tc_"
BEACON_KEY_LENGTH=32
CERTIFICATE_YEARS=20
UPGRADED_UNIT="device"
class IdentityError(ValueError):pass
class IdentityMoved(IdentityError):pass
def new_device_id():return DEVICE_PREFIX+secrets.token_hex(10)
def valid_device_id(device_id):
    text=str(device_id or "")
    return len(text)==23 and text.startswith(DEVICE_PREFIX) and all(character in "0123456789abcdef" for character in text[3:])
def fingerprint_text(spki_sha256):
    text=str(spki_sha256 or "").lower()
    return " ".join(text[index:index+4] for index in range(0,len(text),4))
def short_fingerprint(spki_sha256):return " ".join(fingerprint_text(spki_sha256).split(" ")[:4])
def _certificate(cert):
    if isinstance(cert,x509.Certificate):return cert
    if isinstance(cert,str):cert=cert.encode("ascii")
    raw=bytes(cert)
    try:return x509.load_pem_x509_certificate(raw) if raw.lstrip().startswith(b"-----BEGIN") else x509.load_der_x509_certificate(raw)
    except ValueError:raise IdentityError("The certificate cannot be read.") from None
def spki_der(cert):return _certificate(cert).public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
def spki_sha256(cert):return hashlib.sha256(spki_der(cert)).hexdigest()
def cert_der(cert):return _certificate(cert).public_bytes(serialization.Encoding.DER)
def cert_pem(cert):return _certificate(cert).public_bytes(serialization.Encoding.PEM).decode("ascii")
def public_key_b64(cert):
    key=_certificate(cert).public_key()
    if not isinstance(key,Ed25519PublicKey):raise IdentityError("Only Ed25519 device certificates are accepted.")
    return sync_crypto.b64(key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw))
def _extension(certificate,kind):
    try:return certificate.extensions.get_extension_for_class(kind).value
    except x509.ExtensionNotFound:return None
    except ValueError:raise IdentityError("The certificate extensions cannot be read.") from None
def is_end_entity(cert):
    certificate=_certificate(cert)
    constraints=_extension(certificate,x509.BasicConstraints)
    usage=_extension(certificate,x509.KeyUsage)
    return constraints is not None and not constraints.ca and usage is not None and not usage.key_cert_sign
def _issuer_name(device_id):return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,certificate_common_name(device_id))])
def check_peer_certificate(cert,device_id=None):
    certificate=_certificate(cert)
    public=public_key_b64(certificate)
    constraints=_extension(certificate,x509.BasicConstraints)
    usage=_extension(certificate,x509.KeyUsage)
    if (constraints is not None and constraints.ca) or (usage is not None and (usage.key_cert_sign or usage.crl_sign)):raise IdentityError("The certificate is a certificate authority, only device certificates are accepted.")
    try:certificate.public_key().verify(certificate.signature,certificate.tbs_certificate_bytes)
    except Exception:raise IdentityError("The certificate is not self signed by its key.") from None
    names=certificate.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    if not names or certificate.issuer!=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,names[0].value)]):raise IdentityError("The certificate is not self signed by its key.")
    if device_id is not None and names[0].value!=certificate_common_name(device_id):raise IdentityError("The certificate does not name this device.")
    return {"public_key":public,"spki_sha256":spki_sha256(certificate),"cert_pem":cert_pem(certificate)}
def certificate_common_name(device_id):return f"LOYA team chat {device_id}"
def _signature_hash(private):return None if isinstance(private,Ed25519PrivateKey) else hashes.SHA256()
def build_certificate(private,device_id,now=None,upgraded=False):
    now=now or datetime.datetime.now(datetime.timezone.utc)
    public=private.public_key()
    issuer=_issuer_name(device_id)
    subject=x509.Name(list(issuer)+[x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME,UPGRADED_UNIT)]) if upgraded else issuer
    builder=x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(public).serial_number(x509.random_serial_number())
    builder=builder.not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=365*CERTIFICATE_YEARS))
    builder=builder.add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
    builder=builder.add_extension(x509.KeyUsage(digital_signature=True,content_commitment=False,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=False,decipher_only=False),critical=True)
    builder=builder.add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH,ExtendedKeyUsageOID.CLIENT_AUTH]),critical=False)
    builder=builder.add_extension(x509.SubjectKeyIdentifier.from_public_key(public),critical=False)
    builder=builder.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(public),critical=False)
    return builder.sign(private,_signature_hash(private)).public_bytes(serialization.Encoding.PEM).decode("ascii")
def private_key_object(private_b64):return Ed25519PrivateKey.from_private_bytes(sync_crypto.unb64(private_b64,sync_crypto.KEY_LENGTH))
class Identity:
    __slots__=("device_id","public_key_b64","spki_sha256","cert_pem","fingerprint","short_fingerprint","created_at","install_marker","_secrets_get")
    def __init__(self,device_id,cert,created_at,install_marker,secrets_get):
        self.device_id=device_id
        self.cert_pem=cert_pem(cert)
        self.public_key_b64=public_key_b64(cert)
        self.spki_sha256=spki_sha256(cert)
        self.fingerprint=fingerprint_text(self.spki_sha256)
        self.short_fingerprint=short_fingerprint(self.spki_sha256)
        self.created_at=created_at
        self.install_marker=install_marker
        self._secrets_get=secrets_get
    def private_key(self):
        value=self._secrets_get(SECRET_DEVICE_KEY)
        if not value:raise IdentityError("The team chat device key is missing.")
        return value
    def beacon_key(self):
        value=self._secrets_get(SECRET_BEACON_KEY)
        if not value:raise IdentityError("The team chat beacon key is missing.")
        return sync_crypto.unb64(value,BEACON_KEY_LENGTH)
    def sign(self,data):return sync_crypto.sign(self.private_key(),data)
    def cert_der(self):return cert_der(self.cert_pem)
    def public(self):return {"device_id":self.device_id,"public_key":self.public_key_b64,"spki_sha256":self.spki_sha256,"fingerprint":self.fingerprint,"short_fingerprint":self.short_fingerprint,"created_at":self.created_at}
    def __repr__(self):return f"<Identity {self.device_id}>"
def _now_text():return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def _settings_set(settings,key,value):
    if hasattr(settings,"set"):settings.set(key,value)
    else:settings[key]=value
def _create(secrets_put,settings):
    private_b64,public_b64=sync_crypto.new_device()
    device_id=new_device_id()
    certificate=build_certificate(private_key_object(private_b64),device_id)
    marker=secrets.token_hex(16)
    created=_now_text()
    secrets_put(SECRET_DEVICE_KEY,private_b64)
    secrets_put(SECRET_BEACON_KEY,sync_crypto.b64(secrets.token_bytes(BEACON_KEY_LENGTH)))
    for key,value in (("device_id",device_id),("cert_pem",certificate),("created_at",created),("install_marker",marker)):_settings_set(settings,key,value)
    return device_id,certificate,created,marker
def load_or_create(secrets_get,secrets_put,settings,local_marker=None):
    device_id=settings.get("device_id") or ""
    certificate=settings.get("cert_pem") or ""
    private_b64=secrets_get(SECRET_DEVICE_KEY) if device_id else ""
    if not (device_id and certificate and private_b64 and secrets_get(SECRET_BEACON_KEY)):
        device_id,certificate,created,marker=_create(secrets_put,settings)
        return Identity(device_id,certificate,created,marker,secrets_get)
    marker=settings.get("install_marker") or ""
    if local_marker is not None and marker and str(local_marker)!=marker:raise IdentityMoved("This database came from another install. Create a new team chat identity before you switch Team chat on.")
    if not valid_device_id(device_id):raise IdentityError("The team chat device id is damaged.")
    if sync_crypto.public_of(private_b64)!=public_key_b64(certificate):raise IdentityError("The team chat certificate does not match the device key.")
    if not is_end_entity(certificate):
        certificate=build_certificate(private_key_object(private_b64),device_id,upgraded=True)
        _settings_set(settings,"cert_pem",certificate)
    return Identity(device_id,certificate,settings.get("created_at") or "",marker,secrets_get)
def rotate(secrets_get,secrets_put,settings):
    device_id,certificate,created,marker=_create(secrets_put,settings)
    return Identity(device_id,certificate,created,marker,secrets_get)
def encrypted_private_pem(private_b64,password):
    return private_key_object(private_b64).private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(password))
def random_password():return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=")
