from Cores.Services.scope import extract as _extract
from Cores.Services.scope import store as _store
from Cores.Services.scope import windows as _windows
PROFILE_INCLUDE_FIELDS=(("scope.included_ranges","network"),("scope.included_domains","domain"),("scope.included_urls","url"))
PROFILE_EXCLUDE_FIELDS=(("scope.excluded_ranges","network"),("scope.excluded_domains","domain"),("scope.excluded_urls","url"),("scope.excluded_assets","auto"))
HOST_FIELDS=("ipv4_addresses","ipv6_addresses","hostnames","host_name")
OUT_VERDICTS=("excluded","not_included","partial")
def _text(value):return str(value if value is not None else "").replace("\x00","").strip()
def _entries(stored):
    if isinstance(stored,list):return [entry for entry in stored if isinstance(entry,dict) and not entry.get("masked")]
    if isinstance(stored,dict) and not stored.get("masked"):return [stored]
    return []
def _values(fields,path):
    out=[]
    for entry in _entries(fields.get(path)):
        value=entry.get("value")
        if isinstance(value,(list,tuple)):out+=[_text(item) for item in value if _text(item)]
        elif _text(value):out+=[line.strip() for line in _text(value).splitlines() if line.strip()]
    return out
def _profile_parts(row):
    profile=row.get("profile") if isinstance(row,dict) and isinstance(row.get("profile"),dict) else {}
    fields=profile.get("fields") if isinstance(profile.get("fields"),dict) else {}
    records=profile.get("records") if isinstance(profile.get("records"),dict) else {}
    return fields,records
def _record_values(record):
    fields=record.get("fields") if isinstance(record,dict) and isinstance(record.get("fields"),dict) else {}
    out=[]
    for name in HOST_FIELDS:
        for entry in _entries(fields.get(name)):
            value=entry.get("value")
            out+=[_text(item) for item in value] if isinstance(value,(list,tuple)) else [_text(value)]
    return [value for value in out if value]
def make_rule(rule_id,mode,kind,value,label):
    rule=_make_rule(rule_id,mode,kind,_text(value),label)
    if rule:rule["value"]=_text(value)[:300]
    return rule
def _make_rule(rule_id,mode,kind,value,label):
    if not value:return None
    if kind in ("network","auto","ip","cidr","range","host"):
        found=_extract.network_item(value)
        if found and not found.get("ignored"):return {"id":rule_id,"mode":mode,"type":"network","network":found["network"],"label":label}
        if kind=="network":return None
        if kind in ("auto","host"):
            if "://" in value:kind="url"
            elif value.startswith("*."):kind="domain"
            elif "@" in value and kind=="auto":kind="email"
            else:
                name=_extract.hostname_of(value)
                if name:return {"id":rule_id,"mode":mode,"type":"domain" if kind=="auto" and mode=="exclude" else "host","domain":name,"host":name,"wildcard":False,"label":label}
                return None
    if kind=="domain":
        text=value.lower().rstrip(".")
        wildcard=text.startswith("*.")
        name=_extract.hostname_of(text[2:] if wildcard else text.lstrip("."))
        return {"id":rule_id,"mode":mode,"type":"domain","domain":name,"wildcard":wildcard,"label":label} if name else None
    if kind=="email":
        clean=_extract.email_rule(value)
        if not clean:return None
        if clean.startswith("*@"):return {"id":rule_id,"mode":mode,"type":"email","domain":clean[2:],"wildcard":True,"label":label}
        return {"id":rule_id,"mode":mode,"type":"email","email":clean,"wildcard":False,"label":label}
    if kind=="username":
        clean=_extract.username_of(value)
        return {"id":rule_id,"mode":mode,"type":"username","username":clean,"label":label} if clean else None
    if kind=="url":
        clean=_store._url(value)
        if not clean:return None
        item=_extract.parse_token(clean)
        if not item or item.get("kind")!="url":return None
        return {"id":rule_id,"mode":mode,"type":"url","url":item["url"],"label":label}
    return None
class Scope:
    def __init__(self,label="",enforcement="warn"):
        self.label=label;self.enforcement=enforcement
        self.rules=[];self.windows=[];self.dates=[];self.sources=[];self.host_map={};self.warnings=[];self.project=None
    def add_rule(self,rule):
        if rule:self.rules.append(rule)
    def includes(self):return [rule for rule in self.rules if rule["mode"]=="include"]
    def excludes(self):return [rule for rule in self.rules if rule["mode"]=="exclude"]
    def empty(self):return not self.rules and not self.windows and not any(start or end for start,end,_label in self.dates)
    def add_profile(self,row):
        if not isinstance(row,dict):return
        target_id=_text(row.get("id"))
        name=_text(row.get("name")) or "profile"
        fields,records=_profile_parts(row)
        prefix="profile:"+target_id+":"
        before=len(self.rules)+len(self.windows)
        for path,kind in PROFILE_INCLUDE_FIELDS:
            for value in _values(fields,path):self.add_rule(make_rule(prefix+path,"include",kind,value,name+", "+path.split(".",1)[1].replace("_"," ")))
        for path,kind in PROFILE_EXCLUDE_FIELDS:
            for value in _values(fields,path):self.add_rule(make_rule(prefix+path,"exclude",kind,value,name+", "+path.split(".",1)[1].replace("_"," ")))
        hosts={_text(record.get("id")):record for record in records.get("hosts") or [] if isinstance(record,dict) and _text(record.get("id"))}
        for record in hosts.values():
            values=_record_values(record)
            names=[_extract.hostname_of(value) for value in values]
            addresses=[_extract.ip_item(value) for value in values]
            networks=[found["network"] for found in addresses if found and not found.get("ignored")]
            for host_name in [name for name in names if name]:self.host_map.setdefault(host_name,[]).extend(networks)
        for ref in _values(fields,"scope.included_hosts"):
            record=hosts.get(ref)
            if record is None:continue
            for value in _record_values(record):self.add_rule(make_rule(prefix+"scope.included_hosts","include","host",value,name+", included systems"))
        for text in _values(fields,"scope.test_windows"):
            window,errors,warnings=_windows.parse_text(text)
            if window:self.windows.append(window)
            self.warnings+=[name+": "+message for message in errors+warnings]
        starts,ends=_values(fields,"scope.start_date"),_values(fields,"scope.end_date")
        start,end=(starts[0] if starts else ""),(ends[0] if ends else "")
        if start or end:self.dates.append((start,end,"profile "+name))
        if len(self.rules)+len(self.windows)>before or start or end:self.sources.append({"kind":"profile","id":target_id,"name":name})
def _overlap(first,second):return first[0]==second[0] and first[1]<=second[2] and second[1]<=first[2]
def _inside(inner,outer):return inner[0]==outer[0] and outer[1]<=inner[1] and inner[2]<=outer[2]
def _domain_match(name,rule):
    domain=rule.get("domain")
    if not name or not domain:return False
    if rule.get("wildcard"):return name.endswith("."+domain)
    return name==domain or name.endswith("."+domain)
def _url_match(url,rule):
    wanted=rule.get("url") or {}
    if not url or url.get("host")!=wanted.get("host") or url.get("scheme")!=wanted.get("scheme") or url.get("port")!=wanted.get("port"):return False
    base=wanted.get("path") or "/"
    path=url.get("path") or "/"
    return base=="/" or path==base or path.startswith(base.rstrip("/")+"/")
def _names_networks(item,scope):
    name=item.get("hostname")
    return name,scope.host_map.get(name,[]) if name else []
def _identity_hit(item,rule):
    kind=rule["type"]
    if item["kind"]=="username":return kind=="username" and item.get("username")==rule.get("username")
    email=item.get("email") or "";domain=item.get("email_domain") or ""
    if kind=="email":return domain==rule.get("domain") if rule.get("wildcard") else email==rule.get("email")
    if kind=="domain":return _domain_match(domain,rule)
    if kind=="host":return bool(domain) and domain==rule.get("host")
    return False
def _excluded(item,scope):
    if item["kind"] in _extract.IDENTITY_KINDS:return next((rule for rule in scope.excludes() if _identity_hit(item,rule)),None)
    network=item.get("network")
    name,mapped=_names_networks(item,scope)
    for rule in scope.excludes():
        kind=rule["type"]
        if kind=="network":
            if network and _overlap(network,rule["network"]):return rule
            if any(_overlap(found,rule["network"]) for found in mapped):return rule
        elif kind=="domain" and _domain_match(name,rule):return rule
        elif kind=="host" and name and name==rule.get("host"):return rule
        elif kind=="url" and item["kind"]=="url" and _url_match(item.get("url"),rule):return rule
    return None
def _included(item,scope):
    if item["kind"] in _extract.IDENTITY_KINDS:
        rule=next((rule for rule in scope.includes() if _identity_hit(item,rule)),None)
        return ("in",rule) if rule else (None,None)
    network=item.get("network")
    name,mapped=_names_networks(item,scope)
    partial=None
    for rule in scope.includes():
        kind=rule["type"]
        if kind=="url" and item["kind"]=="url" and _url_match(item.get("url"),rule):return "in",rule
    for rule in scope.includes():
        kind=rule["type"]
        if kind=="network":
            if network and _inside(network,rule["network"]):return "in",rule
            if network and partial is None and _overlap(network,rule["network"]):partial=rule
            if any(_inside(found,rule["network"]) for found in mapped):return "in",rule
        elif kind=="domain" and _domain_match(name,rule):return "in",rule
        elif kind=="host" and name and name==rule.get("host"):return "in",rule
    if partial is not None:return "partial",partial
    return None,None
def verdict(item,scope):
    rule=_excluded(item,scope)
    if rule:return "excluded",rule
    if not scope.includes():return "in",None
    found,rule=_included(item,scope)
    if found:return found,rule
    return "not_included",None
def public_item(item,found,rule):return {"host":item["host"],"kind":item["kind"],"verdict":found,"rule":rule["id"] if rule else "","rule_label":rule["label"] if rule else ""}
def check_items(items,scope):
    out=[]
    for item in items:
        found,rule=verdict(item,scope)
        out.append(public_item(item,found,rule))
    return out
def project_rules(scope,project_uid):
    for rule in _store.rules("project",project_uid):scope.add_rule(make_rule("project:"+str(rule["id"]),rule["mode"],{"ip":"network","cidr":"network","range":"network"}.get(rule["type"],rule["type"]),rule["value"],"project rule "+rule["value"]))
    for window in _store.windows("project",project_uid):
        _zone,_name,warning=_windows.zone(window.get("tz"))
        if warning:scope.warnings.append(warning)
        scope.windows.append(window)
