import base64,os
SIGNATURE_SUFFIX=".sig"
SIGNATURE_MAX_BYTES=4096
SIGNATURE_DOMAIN="LOYA-NG release signature v1"
RELEASE_PUBLIC_KEYS=("xGCBxRMvVOct12EdBVe+paGez/WjtVqgK/v5eq0fu6s=",)
class SignatureError(ValueError):pass
class CryptoUnavailable(SignatureError):pass
def signed_message(asset_name,sha256):
    return f"{SIGNATURE_DOMAIN}\nasset: {str(asset_name or '').strip()}\nsha256: {str(sha256 or '').strip().lower()}\n".encode("utf-8")
def format_signature(signature):
    return base64.b64encode(bytes(signature)).decode("ascii")+"\n"
def parse_signature(text):
    raw="".join(str(text or "").split())
    try:signature=base64.b64decode(raw,validate=True)
    except Exception:raise SignatureError("The release signature file is not a valid signature. The update was refused and nothing was changed.")
    if len(signature)!=64:raise SignatureError("The release signature file is not a valid signature. The update was refused and nothing was changed.")
    return signature
def public_key_text(public_key):
    from cryptography.hazmat.primitives import serialization
    return base64.b64encode(public_key.public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)).decode("ascii")
def _public_keys(keys):
    try:from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:raise CryptoUnavailable("The cryptography package is missing, so the release signature cannot be checked.")
    loaded=[]
    for text in keys:
        try:raw=base64.b64decode(str(text or "").strip(),validate=True)
        except Exception:continue
        if len(raw)==32:loaded.append(Ed25519PublicKey.from_public_bytes(raw))
    return loaded
def verify_signature(asset_name,sha256,signature_text,keys=None):
    public_keys=_public_keys(RELEASE_PUBLIC_KEYS if keys is None else keys)
    if not public_keys:raise SignatureError("This copy of LOYA NG has no release signing key, so it cannot check the update's signature. The update was refused: download it from the GitHub release page instead.")
    from cryptography.exceptions import InvalidSignature
    signature=parse_signature(signature_text)
    message=signed_message(asset_name,sha256)
    for public_key in public_keys:
        try:
            public_key.verify(signature,message)
            return True
        except InvalidSignature:continue
    raise SignatureError("The release signature does not match the package or was not made with the LOYA NG release key. The update was refused and nothing was changed.")
def signature_path(package_path):return str(package_path)+SIGNATURE_SUFFIX
def signature_url(manifest):
    url=str((manifest or {}).get("asset_url") or "").strip()
    return url+SIGNATURE_SUFFIX if url else ""
def _remove(path):
    try:os.remove(path)
    except OSError:pass
def verify_downloaded_package(manifest,package_path,sha256,timeout=20):
    from . import update_helpers as _helpers
    from . import update_service as _service
    asset_name=str((manifest or {}).get("asset_name") or os.path.basename(str(package_path))).strip()
    url=signature_url(manifest)
    try:
        if not url or not _helpers.is_official_package_url(url,manifest.get("source_owner",""),manifest.get("source_name",""),manifest.get("source_tag","")):
            raise _service.UpdateError("The release package has no signature from the official repository. The update was refused and nothing was changed.","signature")
        try:text=_service._download_small(url,timeout,SIGNATURE_MAX_BYTES)
        except _service.UpdateError as error:
            if error.kind=="no_release":raise _service.UpdateError(f"The release is not signed ({asset_name}{SIGNATURE_SUFFIX} is missing). The update was refused and nothing was changed.","signature")
            raise
        try:verify_signature(asset_name,sha256,text)
        except SignatureError as error:raise _service.UpdateError(str(error),"signature")
        with open(signature_path(package_path),"w",encoding="ascii",newline="\n") as handle:handle.write(format_signature(parse_signature(text)))
    except Exception:
        _remove(package_path);_remove(signature_path(package_path))
        raise
    return signature_path(package_path)
def check_staged_signature(package_path,asset_name,sha256):
    from . import update_service as _service
    path=signature_path(package_path)
    try:
        with open(path,"r",encoding="ascii",errors="replace") as handle:text=handle.read(SIGNATURE_MAX_BYTES)
    except OSError:raise _service.UpdateError("The staged update has no checked release signature and was discarded.","signature")
    try:verify_signature(asset_name or os.path.basename(str(package_path)),sha256,text)
    except CryptoUnavailable:return False
    except SignatureError as error:raise _service.UpdateError(str(error),"signature")
    return True
