import re
HIGH=3
MEDIUM=2
LOW=1
CONFIDENCE_LABELS={HIGH:"high",MEDIUM:"medium",LOW:"low"}
INPUT_MAX=65536
_HEX="[0-9a-fA-F]"
_B64CRYPT="[./A-Za-z0-9]"
_PREFIXED=(
    ("bcrypt",3200,r"^\$2[abxy]?\$\d{2}\$"+_B64CRYPT+r"{53}$"),
    ("sha512crypt",1800,r"^\$6\$(?:rounds=\d+\$)?[^$]{0,16}\$"+_B64CRYPT+r"{86}$"),
    ("sha256crypt",7400,r"^\$5\$(?:rounds=\d+\$)?[^$]{0,16}\$"+_B64CRYPT+r"{43}$"),
    ("md5crypt",500,r"^\$1\$[^$]{0,8}\$"+_B64CRYPT+r"{22}$"),
    ("Apache apr1 MD5",1600,r"^\$apr1\$[^$]{0,8}\$"+_B64CRYPT+r"{22}$"),
    ("yescrypt",None,r"^\$y\$[./A-Za-z0-9]+\$[./A-Za-z0-9]*\$"+_B64CRYPT+r"{43}$"),
    ("Kerberos 5 AS-REP etype 23",18200,r"^\$krb5asrep\$(?:23\$)?[^:$@]+(?:@[^:$]+)?:"+_HEX+r"{32}\$"+_HEX+r"+$"),
    ("Kerberos 5 TGS-REP etype 23",13100,r"^\$krb5tgs\$23\$\*[^*]*\*\$"+_HEX+r"{32}\$"+_HEX+r"+$"),
    ("Kerberos 5 TGS-REP etype 17",19600,r"^\$krb5tgs\$17\$[^$]+\$[^$]+\$"+_HEX+r"{24}\$"+_HEX+r"+$"),
    ("Kerberos 5 TGS-REP etype 18",19700,r"^\$krb5tgs\$18\$[^$]+\$[^$]+\$"+_HEX+r"{24}\$"+_HEX+r"+$"),
    ("Kerberos 5 AS-REQ Pre-Auth etype 23",7500,r"^\$krb5pa\$23\$"),
    ("Kerberos 5 AS-REQ Pre-Auth etype 18",19900,r"^\$krb5pa\$18\$"),
    ("NetNTLMv2",5600,r"^[^:\s]+::[^:\s]*:"+_HEX+r"{16}:"+_HEX+r"{32}:"+_HEX+r"+$"),
    ("NetNTLMv1",5500,r"^[^:\s]+::[^:\s]*:"+_HEX+r"{48}:"+_HEX+r"{48}:"+_HEX+r"{16}$"),
    ("Domain Cached Credentials 2 (DCC2, MS Cache 2)",2100,r"^\$DCC2\$\d+#[^#]+#"+_HEX+r"{32}$"),
    ("MSSQL (2000)",131,r"^0x0100"+_HEX+r"{88}$"),
    ("MSSQL (2005)",132,r"^0x0100"+_HEX+r"{48}$"),
    ("MSSQL (2012, 2014)",1731,r"^0x0200"+_HEX+r"{136}$"),
    ("MySQL4.1/MySQL5",300,r"^\*[0-9A-Fa-f]{40}$"),
    ("PostgreSQL MD5",12,r"^md5"+_HEX+r"{32}$"),
    ("phpass (WordPress, phpBB3)",400,r"^\$[PH]\$"+_B64CRYPT+r"{31}$"),
    ("Drupal7",7900,r"^\$S\$"+_B64CRYPT+r"{52}$"),
    ("Django (PBKDF2-SHA256)",10000,r"^pbkdf2_sha256\$\d+\$[^$]+\$[A-Za-z0-9+/=]+$"),
    ("Cisco-IOS type 8 (PBKDF2-SHA256)",9200,r"^\$8\$"+_B64CRYPT+r"{14}\$"+_B64CRYPT+r"{43}$"),
    ("Cisco-IOS type 9 (scrypt)",9300,r"^\$9\$"+_B64CRYPT+r"{14}\$"+_B64CRYPT+r"{43}$"),
    ("SSHA-1 (Base64), LDAP {SSHA}",111,r"^\{SSHA\}[A-Za-z0-9+/=]+$"),
    ("SHA-1 (Base64), LDAP {SHA}",101,r"^\{SHA\}[A-Za-z0-9+/]{27}=$"),
    ("KeePass",13400,r"^\$keepass\$\*"),
    ("7-Zip",11600,r"^\$7z\$"),
    ("RAR5",13000,r"^\$rar5\$"),
    ("WinZip",13600,r"^\$zip2\$"),
    ("PKZIP",17200,r"^\$pkzip2?\$"),
    ("MS Office 2013",9600,r"^\$office\$\*2013\*"),
    ("MS Office 2010",9500,r"^\$office\$\*2010\*"),
    ("MS Office 2007",9400,r"^\$office\$\*2007\*"),
    ("PDF 1.4 - 1.6 (Acrobat 5 - 8)",10500,r"^\$pdf\$[24]\*[34]\*128\*"),
    ("Bitlocker",22100,r"^\$bitlocker\$"),
    ("Ansible Vault",16900,r"^\$ansible\$"),
    ("JWT (JSON Web Token)",16500,r"^eyJ[A-Za-z0-9_-]+\.eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*$"),
    ("Argon2",34000,r"^\$argon2(?:id|i|d)\$"),
)
_PREFIXED_RX=tuple((name,mode,re.compile(pattern,re.ASCII)) for name,mode,pattern in _PREFIXED)
_PWDUMP_RX=re.compile(r"^([^:\s]+):(\d+):("+_HEX+r"{32}):("+_HEX+r"{32}):::?\s*$",re.ASCII)
_HASH_USER_RX=re.compile(r"^("+_HEX+r"{32}):([^:\s]+)$")
_EMPTY_LM="aad3b435b51404eeaad3b435b51404ee"
_RAW_HEX={
    16:(("MySQL323",200,MEDIUM),("Half MD5",5100,LOW)),
    32:(("NTLM",1000,MEDIUM),("MD5",0,MEDIUM),("LM",3000,LOW),("MD4",900,LOW)),
    40:(("SHA1",100,MEDIUM),("RIPEMD-160",6000,LOW)),
    56:(("SHA2-224",1300,MEDIUM),("SHA3-224",17300,LOW)),
    64:(("SHA2-256",1400,MEDIUM),("SHA3-256",17400,LOW),("Keccak-256",17800,LOW)),
    96:(("SHA2-384",10800,MEDIUM),("SHA3-384",17500,LOW)),
    128:(("SHA2-512",1700,MEDIUM),("SHA3-512",17600,LOW),("Whirlpool",6100,LOW)),
}
_NTLM_HINTS=frozenset(("ntlm","nt","nthash","secretsdump","pwdump","sam","ntds","mimikatz","hashdump","smb","windows","lsass"))
def _candidate(name,mode,confidence,value,username=""):
    out={"name":name,"hashcat_mode":mode,"confidence":CONFIDENCE_LABELS[confidence],"score":confidence,"value":value}
    if username:out["username"]=username
    return out
def identify(text,hint=""):
    value=str(text or "").strip()
    if not value or len(value)>INPUT_MAX:return []
    hint_words=set(re.findall(r"[a-z0-9]+",str(hint or "").lower()))
    found=[]
    pwdump=_PWDUMP_RX.match(value)
    if pwdump:
        user,_rid,lm,nt=pwdump.groups()
        found.append(_candidate("NTLM",1000,HIGH,nt.lower(),user))
        if lm.lower()!=_EMPTY_LM:found.append(_candidate("LM",3000,MEDIUM,lm.lower(),user))
        return found
    for name,mode,rx in _PREFIXED_RX:
        if rx.match(value):found.append(_candidate(name,mode,HIGH,value))
    if found:return found
    with_user=_HASH_USER_RX.match(value)
    if with_user:found.append(_candidate("Domain Cached Credentials (DCC, MS Cache)",1100,LOW,value))
    if re.fullmatch(_HEX+"+",value):
        for name,mode,confidence in _RAW_HEX.get(len(value),()):
            if name=="NTLM" and hint_words&_NTLM_HINTS:confidence=HIGH
            if name=="LM" and value.isupper():confidence=MEDIUM
            found.append(_candidate(name,mode,confidence,value.lower()))
    found.sort(key=lambda item:-item["score"])
    return found
def best(text,hint=""):
    found=identify(text,hint)
    return found[0] if found else None
def looks_like_hash(text):
    return bool(identify(text))
