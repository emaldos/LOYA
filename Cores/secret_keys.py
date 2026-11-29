import re
SECRET_KEY_FRAGMENTS=("pass","pwd","secret","token","hash","ntlm","key","cred","cookie","session","private","otp","pin","bearer")
IDENTITY_KEY_FRAGMENTS=("user","login")
SECRET_KEY_PATTERN="|".join(SECRET_KEY_FRAGMENTS)
IDENTITY_KEY_PATTERN="|".join(SECRET_KEY_FRAGMENTS+IDENTITY_KEY_FRAGMENTS)
SECRET_KEY_RX=re.compile(SECRET_KEY_PATTERN,re.I)
IDENTITY_KEY_RX=re.compile(IDENTITY_KEY_PATTERN,re.I)
def is_secret_key(key):return bool(SECRET_KEY_RX.search(str(key or "")))
def is_identity_or_secret_key(key):return bool(IDENTITY_KEY_RX.search(str(key or "")))
MASK="\u2022"*6
def mask_values(values):return {key:(MASK if is_secret_key(key) and str(value or "").strip() else value) for key,value in (values or {}).items()}
def hide_values(text,targets):
    found={str(value).strip() for target in targets or [] if isinstance(target,dict) for key,value in (target.get("values") or {}).items() if is_secret_key(key) and str(value or "").strip()}
    out=str(text or "")
    for secret in sorted(found,key=len,reverse=True):out=out.replace(secret,MASK)
    return out
