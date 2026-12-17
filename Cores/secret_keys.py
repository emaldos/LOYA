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
def _secret_element_names():
    try:
        from Cores.Services.profiles import element_config
        return {lower for lower,definition in element_config.load()["elements"].items() if definition.get("secret")}
    except Exception:return set()
def _direct_secret_values(targets):
    found=set();names=None
    for target in targets or []:
        profile=target.get("profile") if isinstance(target,dict) else None
        stored=(profile or {}).get("element_values") if isinstance(profile,dict) else None
        if not isinstance(stored,dict):continue
        for key,entries in stored.items():
            if not is_secret_key(key):
                if names is None:names=_secret_element_names()
                if str(key).lower() not in names:continue
            for entry in entries if isinstance(entries,list) else [entries]:
                value=str((entry or {}).get("value") or "").strip() if isinstance(entry,dict) else ""
                if value and value!=MASK:found.add(value)
    return found
def secret_values(targets):
    found={str(value).strip() for target in targets or [] if isinstance(target,dict) for key,value in (target.get("values") or {}).items() if is_secret_key(key) and str(value or "").strip()}
    found|=_direct_secret_values(targets)
    return tuple(sorted(found,key=len,reverse=True))
def hide_values(text,targets,secrets=None):
    out=str(text or "")
    for secret in secret_values(targets) if secrets is None else secrets:out=out.replace(secret,MASK)
    return out
