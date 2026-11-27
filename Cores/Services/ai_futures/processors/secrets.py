import collections,importlib.util,json,math,os,re
from Cores.Services import hash_identify as _hash_identify
from Cores.Services import terminal_service as _terminal
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures.processors import common as _common
from Cores.Services.ai_futures.processors import restricted as _restricted
PASSWORD="password"
TOKEN="token"
KEY="key"
HASH="hash"
CONNECTION_STRING="connection_string"
CREDENTIAL_CALLOUT="credential_callout"
MASKED_BLOCK="masked_block"
SECRET_FIELD="secret_field"
POSSIBLE_SECRET="possible_secret"
RESTRICTED_VALUE="restricted_value"
REDACTION="redaction"
KINDS=(PASSWORD,TOKEN,KEY,HASH,CONNECTION_STRING,CREDENTIAL_CALLOUT,MASKED_BLOCK,SECRET_FIELD,POSSIBLE_SECRET,RESTRICTED_VALUE,REDACTION)
NORMALIZED_REDACTION="normalized_redaction"
LOOT_EXPORT_CONTENT="loot_export_content"
SENSITIVE_FILE="sensitive_file"
FILE_RECORD_TYPES=("attachment_derivative","evidence_asset","evidence")
FILE_NAME_KEYS=("name","file_name","filename","path","file")
EXTRA_SENSITIVE_FILE_RX=re.compile(r"(?:^|/)(?:ntds\.dit|sam|system|security|shadow|\.htpasswd|krb5cc_[^/]*)$|\.(?:kdbx|kdb|ccache|kirbi|ovpn|psafe3|keytab)$",re.I)
ROOT=os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
SECRET_SCAN_PATH=os.path.join(ROOT,"tools","secret_scan.py")
TERMINAL_KINDS=dict(_terminal._DETECT_KINDS,**{"connection string":CONNECTION_STRING})
LABEL_RX=re.compile(r"""(?<![A-Za-z0-9])(?P<label>[A-Za-z][A-Za-z0-9]{0,40}(?:[ _.-][A-Za-z0-9]{1,40}){0,3})["']?[ \t]*(?:=>|[:=])[ \t]*(?:\r?\n[ \t]*)?""")
VALUE_RX=re.compile(r""""(?P<double>[^"\n]{1,512})"|'(?P<single>[^'\n]{1,512})'|(?P<bare>[^\s<>"',;&]{1,512})""")
OPEN_KEY_RX=re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)((?:[ \t]*\r?\n?[ \t]*[A-Za-z0-9+/=]{8,})+)")
PUTTY_KEY_RX=re.compile(r"(Private-Lines:[ \t]*\d+[ \t]*\r?\n)((?:[ \t]*[A-Za-z0-9+/=]{8,}[ \t]*\r?\n?)+)",re.I)
EMPTY_USER_URL_RX=re.compile(r"\b[a-z][a-z0-9+.-]{1,20}://:([^@\s/]+)@",re.I)
TOKEN_RX=re.compile(r"""[^\s"'`<>()\[\]{},;|]+""")
HEX_RX=re.compile(r"^[0-9a-fA-F]+$")
ENTROPY_TOKEN_RX=re.compile(r"^[A-Za-z0-9+/=_-]{32,}$")
UUID_RX=re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
DATA_URI_RX=re.compile(r"data:[\w.+-]+/[\w.+-]+(?:;[\w=.-]+)*;base64,$",re.I)
FLATTENED_RX=re.compile(r"\*\*\[REDACTED\]\*\*|\[(?:redacted|hidden|masked|removed|secret)\]|\u2588{2,}|(?<![\w*])[^\s*]?\*{8,}(?![\w*])",re.I)
CLASS_RX=re.compile(r"""\bclass\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""",re.I)
CREDENTIAL_RX=re.compile(r"""\bdata-callout\s*=\s*["']?\s*credential\b""",re.I)
CMD_TOKEN_RX=re.compile(r"^(cmd[a-z]*:(?:[a-z]+:)?)([A-Za-z0-9_-]{6,})$")
TRAILING_PUNCTUATION=".:!?"
CHECKSUM_KEYS=frozenset(("sha256","sha1","md5","checksum","source_hash","content_hash","file_hash"))
CHECKSUM_RX=re.compile(r"^(?:sha256:)?[0-9a-fA-F]{32,128}$")
HASH_RAW_MIN=32
FLAG_VALUE_MIN=3
ENTROPY_MIN=4.3
CALLOUT_BODY="<p>"+_common.MARKER+"</p>"
_SECRET_SCAN=[]
def secret_scan():
    if not _SECRET_SCAN:
        module=None
        if os.path.isfile(SECRET_SCAN_PATH):
            spec=importlib.util.spec_from_file_location("loya_secret_scan_rules",SECRET_SCAN_PATH)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        _SECRET_SCAN.append(module)
    return _SECRET_SCAN[0]
def provider_patterns():
    module=secret_scan()
    return list(module.COMPILED) if module else []
def sensitive_file_patterns():
    module=secret_scan()
    return [pattern for _reason,pattern in module.SENSITIVE_PATH_RES] if module else []
_LOOT_HEADER=[]
def loot_header_rx():
    if not _LOOT_HEADER:
        from Cores.Services import loot_service as _loot
        _LOOT_HEADER.append(re.compile(r"[\"']?\s*[\"',;\t ]+\s*[\"']?".join(re.escape(column) for column in _loot.CSV_COLUMNS[:4]),re.I))
    return _LOOT_HEADER[0]
def secret_label(label):
    words=[word for word in _common.NAME_SPLIT_RX.split(str(label or "")) if word]
    if not words:return ""
    if _common.secret_name(words[-1]):return words[-1]
    if len(words)>1 and _common.secret_name(words[-2]+"_"+words[-1]):return words[-2]+"_"+words[-1]
    return ""
def placeholder(value):
    text=_terminal._detected_plain(value)
    if not text or _common.MARKER.lower() in text.lower():return True
    return bool(_terminal._DETECT_PLACEHOLDER_RX.match(text) or _terminal._DETECT_METAVAR_RX.match(text) or FLATTENED_RX.fullmatch(text) or _restricted.PLACEHOLDER_RX.match(text))
def label_kind(label):
    words=[word.lower() for word in _common.NAME_SPLIT_RX.split(label) if word]
    if any(word.startswith(("pass","pwd","pin","otp","cred")) for word in words):return PASSWORD
    if any("hash" in word or "ntlm" in word for word in words):return HASH
    if any(word.endswith("key") for word in words):return KEY
    return TOKEN
def entropy(text):
    counts=collections.Counter(text)
    return -sum(count/len(text)*math.log2(count/len(text)) for count in counts.values())
def high_entropy(token,before):
    if not ENTROPY_TOKEN_RX.match(token) or HEX_RX.match(token) or UUID_RX.match(token):return False
    if token.startswith("/") or token.count("/")>1 or DATA_URI_RX.search(before[-80:]):return False
    digits=sum(character.isdigit() for character in token);letters=sum(character.isalpha() for character in token)
    if digits<3 or letters<6 or not any(character.isupper() for character in token) or not any(character.islower() for character in token):return False
    return entropy(token)>=ENTROPY_MIN
def pattern_spans(text):
    found=[]
    for pattern,label in _terminal._SECRET_PATTERNS:
        for match in pattern.finditer(text):
            if label=="private key":
                if not placeholder(text[match.end(1):match.start(2)].strip()):found.append((match.end(1),match.start(2),KEY))
                continue
            if placeholder(match.group(2)) or label=="password flag" and len(match.group(2))<FLAG_VALUE_MIN:continue
            kind=(PASSWORD if "pass" in match.group(1).lower() else TOKEN) if label=="credential" else TERMINAL_KINDS.get(label,TOKEN)
            found.append((match.start(2),match.end(2),kind))
    for name,pattern in provider_patterns():
        for match in pattern.finditer(text):found.append((match.start(),match.end(),KEY if "key" in name.lower() and "api" not in name.lower() else TOKEN))
    for pattern in (OPEN_KEY_RX,PUTTY_KEY_RX):
        for match in pattern.finditer(text):found.append((match.start(2),match.end(2),KEY))
    for match in EMPTY_USER_URL_RX.finditer(text):
        if not placeholder(match.group(1)):found.append((match.start(1),match.end(1),CONNECTION_STRING))
    for match in LABEL_RX.finditer(text):
        label=secret_label(match.group("label"))
        if not label:continue
        value=VALUE_RX.match(text,match.end())
        if not value:continue
        group=next(name for name in ("double","single","bare") if value.group(name) is not None)
        if placeholder(value.group(group)):continue
        found.append((value.start(group),value.end(group),label_kind(label)))
    return found
def token_spans(text):
    found=[];uncertain=[]
    for match in TOKEN_RX.finditer(text):
        token=match.group(0).rstrip(TRAILING_PUNCTUATION)
        end=match.start()+len(token)
        if len(token)<16 or "://" in token or placeholder(token):continue
        whole=hash_kind(match.group(0),text,match.start())
        kind=whole or hash_kind(token,text,match.start())
        if kind:
            found.append((match.start(),match.end() if whole else end,kind));continue
        if high_entropy(token,text[max(0,match.start()-80):match.start()]):uncertain.append((match.start(),end,POSSIBLE_SECRET))
    return found,uncertain
def hash_kind(token,text,start):
    if not (_terminal._DETECT_HASH_HINT_RX.search(token) or HEX_RX.match(token)):return None
    line_start=text.rfind("\n",0,start)+1
    found=_hash_identify.identify(token,text[line_start:start])
    if not found or not (found[0]["score"]>=_hash_identify.HIGH or (HEX_RX.match(token) and len(token)>=HASH_RAW_MIN)):return None
    return TOKEN if found[0]["hashcat_mode"]==16500 else HASH
def overlaps(span,spans):return any(span[0]<end and start<span[1] for start,end,_kind in spans)
class Scan:
    def __init__(self,restricted=None):
        self.restricted=restricted
        self.counts=collections.Counter()
        self.reasons=set()
        self.decisions=set()
    def flag(self,decision,reason):
        self.decisions.add(decision);self.reasons.add(reason)
    def detect(self,text):
        if not text:return []
        spans=pattern_spans(text)
        certain,uncertain=token_spans(text)
        spans.extend(certain)
        uncertain=[span for span in uncertain if not overlaps(span,spans)]
        if uncertain:
            spans.extend(uncertain);self.flag(_contracts.QUARANTINE,POSSIBLE_SECRET)
        if self.restricted:
            for start,end,reason in self.restricted.find(text):
                spans.append((start,end,RESTRICTED_VALUE));self.flag(_contracts.REJECT,reason)
        for match in FLATTENED_RX.finditer(text):
            if match.group(0)!=_common.MARKER:spans.append((match.start(),match.end(),REDACTION))
        if loot_header_rx().search(text):self.flag(_contracts.REJECT,LOOT_EXPORT_CONTENT)
        return self.count(spans)
    def count(self,spans):
        ordered=sorted(spans,key=lambda item:(item[0],-item[1]))
        merged=[]
        for start,end,kind in ordered:
            if end<=start:continue
            if merged and start<merged[-1][1]:merged[-1][1]=max(merged[-1][1],end)
            else:merged.append([start,end,kind])
        for _start,_end,kind in merged:self.counts[kind]+=1
        return [(start,end) for start,end,_kind in merged]
    def plain(self,text):
        view=_common.PlainView(text)
        spans=self.detect(view.text)
        return view.masked(spans) if spans else text
    def markup(self,text):
        text,callouts=mask_elements(text,lambda tag:bool(CREDENTIAL_RX.search(tag)),CALLOUT_BODY)
        text,blocks=mask_elements(text,secret_element,_common.MARKER)
        self.counts[CREDENTIAL_CALLOUT]+=callouts;self.counts[MASKED_BLOCK]+=blocks
        text=_common.map_html(text,attribute_function=self.attribute,comment_function=self.plain)
        view=_common.PlainView(text,True)
        spans=self.detect(view.text)
        return view.masked(spans) if spans else text
    def attribute(self,tag,name,value):
        if not value:return value
        if _common.secret_name(name) and not placeholder(value):
            self.counts[SECRET_FIELD]+=1;return _common.MARKER
        token=CMD_TOKEN_RX.match(value)
        if token:
            from Cores.Services import targets_service as _targets
            data=_targets._decode_cmd_token(token.group(2))
            if data:
                cleaned=_common.walk(data,self.value)
                if cleaned==data:return value
                encoded=_targets._encode_cmd_token(cleaned)
                return token.group(1)+encoded if encoded else _common.MARKER
        return self.plain(value)
    def value(self,value,key=None):
        if key is not None and _common.secret_name(key):
            if isinstance(value,str) and value.strip() and not placeholder(value) or isinstance(value,(int,float)) and not isinstance(value,bool):
                self.counts[SECRET_FIELD]+=1;return _common.MARKER
        if not isinstance(value,str):return value
        if key in CHECKSUM_KEYS and CHECKSUM_RX.match(value):return value
        return self.markup(value) if _common.looks_like_html(value) else self.plain(value)
    def content(self,content,content_format):
        if not isinstance(content,str):return content
        if content_format=="html":return self.markup(content)
        if content_format=="json":
            try:data=json.loads(content)
            except ValueError:data=None
            if isinstance(data,(dict,list)):
                cleaned=_common.walk(data,self.value)
                return content if cleaned==data else json.dumps(cleaned,ensure_ascii=False)
        return self.value(content)
    def outcome(self):
        reasons=set(self.reasons)
        for kind,count in self.counts.items():
            if count:reasons.add(NORMALIZED_REDACTION if kind==REDACTION else "removed_"+kind)
        return _common.strictest(self.decisions),reasons
def secret_element(tag):
    if tag.rstrip().endswith("/>"):return False
    found=CLASS_RX.search(tag)
    if not found:return False
    classes=found.group(1).strip("'\"").split()
    return "note-secret" in classes or "rpt-redact" in classes
def mask_elements(raw,predicate,inner):
    out=[];position=0;count=0
    while True:
        opening=None
        for match in _common.find_tags(raw,position):
            tag=match.group(0)
            if tag.startswith(("</","<!","<?")) or tag.rstrip().endswith("/>"):continue
            if predicate(tag):opening=match;break
        if opening is None:break
        name=_common.tag_name(opening.group(0))
        depth=1;close=None
        for match in _common.find_tags(raw,opening.end()):
            tag=match.group(0)
            if tag.startswith(("<!","<?")) or _common.tag_name(tag)!=name:continue
            if re.match(r"<\s*/",tag):depth-=1
            elif not tag.rstrip().endswith("/>"):depth+=1
            if depth==0:close=match;break
        inner_end=close.start() if close else len(raw)
        if raw[opening.end():inner_end]!=inner:count+=1
        out.append(raw[position:opening.end()]);out.append(inner)
        position=inner_end
    out.append(raw[position:])
    return "".join(out),count
def sensitive_file(name):
    text=str(name or "").replace("\\","/").strip()
    if not text:return False
    base=text.rsplit("/",1)[-1]
    return any(pattern.search(candidate) for pattern in sensitive_file_patterns() for candidate in (text,base)) or bool(EXTRA_SENSITIVE_FILE_RX.search(text))
def file_names(record):
    names=[record.title]
    attributes=record.attributes or {}
    for key in FILE_NAME_KEYS:
        if isinstance(attributes.get(key),str):names.append(attributes[key])
    return names
class SecretFilter(_contracts.Sanitizer):
    name="secrets"
    def __init__(self,restricted=None):
        self.restricted=_restricted.source(restricted)
    def scan(self,context):return Scan(self.restricted.get(context))
    def sanitize_text(self,text,context):
        scan=self.scan(context)
        cleaned=scan.value(str(text or ""))
        return _contracts.SanitizedText(cleaned,_common.removed_pairs(scan.counts))
    def process(self,record,context):
        record=_common.as_record(record)
        scan=self.scan(context)
        if record.record_type in FILE_RECORD_TYPES and any(sensitive_file(name) for name in file_names(record)):scan.flag(_contracts.REJECT,SENSITIVE_FILE)
        changed=_common.map_record(record,scan.value,scan.content)
        decision,reasons=scan.outcome()
        return _common.outcome(changed,decision,reasons)
def find_secrets(text,restricted=None):
    scan=Scan(restricted)
    scan.detect(_common.PlainView(text,_common.looks_like_html(text)).text)
    return {kind:count for kind,count in scan.counts.items() if count and kind!=REDACTION},scan.reasons
