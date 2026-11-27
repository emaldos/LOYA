import re
SECRET_KEY_FRAGMENTS=("pass","pwd","secret","token","hash","ntlm","key","cred","cookie","session","private","otp","pin","bearer")
IDENTITY_KEY_FRAGMENTS=("user","login")
SECRET_KEY_PATTERN="|".join(SECRET_KEY_FRAGMENTS)
IDENTITY_KEY_PATTERN="|".join(SECRET_KEY_FRAGMENTS+IDENTITY_KEY_FRAGMENTS)
SECRET_KEY_RX=re.compile(SECRET_KEY_PATTERN,re.I)
IDENTITY_KEY_RX=re.compile(IDENTITY_KEY_PATTERN,re.I)
def is_secret_key(key):return bool(SECRET_KEY_RX.search(str(key or "")))
def is_identity_or_secret_key(key):return bool(IDENTITY_KEY_RX.search(str(key or "")))
