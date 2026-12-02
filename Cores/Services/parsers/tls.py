import re
from datetime import datetime
from Cores.Services.parsers import common as _common
PROTOCOL_NAMES={"sslv2":"SSLv2","ssl2":"SSLv2","sslv3":"SSLv3","ssl3":"SSLv3","tlsv1":"TLS 1.0","tlsv1.0":"TLS 1.0","tls1":"TLS 1.0","tls1.0":"TLS 1.0","tls1_0":"TLS 1.0","tlsv1.1":"TLS 1.1","tls1.1":"TLS 1.1","tls1_1":"TLS 1.1","tlsv1.2":"TLS 1.2","tls1.2":"TLS 1.2","tls1_2":"TLS 1.2","tlsv1.3":"TLS 1.3","tls1.3":"TLS 1.3","tls1_3":"TLS 1.3"}
OLD_PROTOCOLS={"SSLv2":("high",["CVE-2016-0800"]),"SSLv3":("high",["CVE-2014-3566"]),"TLS 1.0":("medium",[]),"TLS 1.1":("medium",[])}
WEAK_CIPHER_RX=re.compile(r"NULL|EXP|EXPORT|RC4|RC2|\bDES\b|DES-CBC-|_DES_|DES40|3DES|DES-CBC3|_3DES_|IDEA|anon|ADH|AECDH|MD5",re.I)
CIPHERS_MAX=50
PROTOCOL_SOLUTION="Turn off SSLv2, SSLv3, TLS 1.0 and TLS 1.1 and offer TLS 1.2 and TLS 1.3 only."
CIPHER_SOLUTION="Remove NULL, export, anonymous, RC4, DES and 3DES cipher suites and prefer AEAD suites with forward secrecy."
def protocol_name(raw,version=""):
    text=re.sub(r"\s+","",("%s%s"%(raw,version) if version else str(raw or "")).lower())
    return PROTOCOL_NAMES.get(text,"")
def protocol_title(name):return "%s protocol offered"%name
def protocol_finding(name,tool,host_label,matched,reference):
    severity,cves=OLD_PROTOCOLS[name]
    return _common.finding(protocol_title(name),severity,tool,"%s accepts %s connections. %s"%(host_label,name,"It is broken and allows downgrade or decryption attacks." if name.startswith("SSL") else "It is deprecated (RFC 8996) and lacks modern cipher suites."),PROTOCOL_SOLUTION,cves,reference,matched)
def is_weak_cipher(name,strength="",bits=None):
    if str(strength or "").lower() in ("null","anonymous","weak","export","insecure"):return True
    try:
        if bits is not None and str(bits).strip() and int(str(bits).strip())<128:return True
    except ValueError:pass
    return bool(WEAK_CIPHER_RX.search(str(name or "")))
def cipher_cves(names):
    joined=" ".join(names)
    out=[]
    if re.search(r"3DES|DES-CBC3",joined,re.I):out.append("CVE-2016-2183")
    if re.search(r"RC4",joined,re.I):out.append("CVE-2015-2808")
    return out
def cipher_finding(ciphers,tool,host_label,matched,reference,severity="medium",notes=()):
    listed=ciphers[:CIPHERS_MAX]
    more=" (and %d more)"%(len(ciphers)-len(listed)) if len(ciphers)>len(listed) else ""
    description=_common.join_text("%s offers %d weak cipher suites%s:"%(host_label,len(ciphers),more),"\n".join(listed),"\n".join(notes))
    return _common.finding("Weak TLS cipher suites offered",severity,tool,description,CIPHER_SOLUTION,cipher_cves(ciphers+list(notes)),reference,matched)
def certificate_findings(tool,host_label,matched,reference,self_signed=False,expired=False,key_bits=None,key_type="",signature=""):
    out=[]
    if self_signed:out.append(_common.finding("Self-signed TLS certificate","medium",tool,"%s presents a self-signed certificate, so clients cannot verify the server."%host_label,"Use a certificate issued by a trusted authority.",(),reference,matched))
    if expired:out.append(_common.finding("Expired TLS certificate","medium",tool,"%s presents an expired certificate."%host_label,"Renew the certificate and install the new one.",(),reference,matched))
    try:bits=int(str(key_bits).strip()) if key_bits not in (None,"") else 0
    except ValueError:bits=0
    if bits and str(key_type or "rsa").lower() in ("rsa","dsa","dh","") and bits<2048:out.append(_common.finding("Weak TLS certificate key","medium",tool,"%s uses a %s key of %d bits."%(host_label,str(key_type or "RSA").upper(),bits),"Issue a new certificate with an RSA key of 2048 bits or more, or an ECDSA key.",(),reference,matched))
    if re.search(r"md5|sha1(?!\d)",str(signature or ""),re.I):out.append(_common.finding("Weak TLS certificate signature","low",tool,"%s presents a certificate signed with %s."%(host_label,_common.plain(signature,80)),"Issue a new certificate signed with SHA-256 or stronger.",(),reference,matched))
    return out
def status_of(expired=False,self_signed=False,weak=False):
    if expired:return "Expired"
    if self_signed:return "Self-signed"
    if weak:return "Weak"
    return "Good"
def date_of(value):
    text=" ".join(str(value or "").split())
    match=re.search(r"(\d{4}-\d{2}-\d{2})",text)
    if match:return match.group(1)
    for pattern in ("%b %d %H:%M:%S %Y GMT","%b %d %H:%M:%S %Y","%b %d %Y"):
        try:return datetime.strptime(text,pattern).strftime("%Y-%m-%d")
        except ValueError:continue
    return ""
