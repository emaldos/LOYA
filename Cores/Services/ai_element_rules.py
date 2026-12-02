import re
from Cores import elements as _elements
from Cores.Services import ai_elements as _ai_elements
from Cores.Services import ai_workspace_rules as _workspace_rules
SKILL_MARKER="<!-- loya-element-rule -->"
ELEMENT_MEANINGS=(
    ("IP address","IPv4",("ip","ipv4","ip4","ipaddr","ipaddress","ipv4address","targetip","targetipv4","tgtip","rhost","rhosts","rip","remoteip","remotehost","hostip","victimip","boxip","machineip","serverip")),
    ("IPv6 address","IPv6",("ipv6","ip6","ipv6address","targetipv6")),
    ("attacker IP","LHOST",("lhost","localip","attackerip","attackip","myip","kaliip","listenip","listenerip","callbackip","tun0","tun0ip","vpnip")),
    ("ports","Ports",("port","ports","rport","rports","targetport","targetports","portlist","openports","tcpports","udpports","serviceport")),
    ("listener port","LPORT",("lport","listenport","listenerport","localport","callbackport")),
    ("hostname","Host",("host","hostname","fqdn","targethost","targethostname","server","servername","computername","vhost")),
    ("domain","Domain",("domain","domainname","dnsdomain","targetdomain","rootdomain","webdomain")),
    ("Active Directory domain","Domain_FQDN",("domainfqdn","addomain","adfqdn","addomainfqdn","adomain","realm","kerberosrealm","forest","forestname")),
    ("NetBIOS domain","Domain_NetBIOS",("domainnetbios","netbios","netbiosdomain","nbdomain","shortdomain","workgroup","addomainnetbios")),
    ("domain controller","DC_IP",("dc","dcip","domaincontroller","domaincontrollerip","pdc","pdcip")),
    ("domain controller name","DC_FQDN",("dcfqdn","dchost","dchostname","dcname","dcserver","domaincontrollerfqdn","domaincontrollername")),
    ("LDAP base DN","Base_DN",("basedn","dn","searchbase","ldapbase","ldapbasedn","namingcontext","defaultnamingcontext")),
    ("URL","URL",("url","targeturl","baseurl","website","site","weburl","uri","endpoint","rooturl","webapp")),
    ("username","Username",("user","username","usr","login","loginname","account","accountname","uname")),
    ("password","Password",("pass","password","passwd","pwd","pw","userpassword")),
    ("hash","Hash",("hash","lmhash","passwordhash","hashes","hashfile","crackhash")),
    ("NT hash","NT_Hash",("nthash","nt","ntlm","ntlmhash","nthashes","pth","passthehash")),
    ("cookie","Cookie",("cookie","sessioncookie","sessionid","sessid","phpsessid","jsessionid","authcookie")),
    ("token","Token",("token","jwt","bearer","bearertoken","accesstoken","authtoken","apitoken","sessiontoken","apikey")),
    ("SNMP community","SNMP_Community",("snmpcommunity","community","communitystring","snmpstring","snmp")),
    ("wordlist","Wordlist",("wordlist","wl","dict","dictionary","wordfile","fuzzlist","dirlist","directorylist")),
    ("user list","Userlist",("userlist","usersfile","userfile","usernames","users","usernamelist")),
    ("password list","Passlist",("passlist","passwordlist","passwords","passfile","passwordfile","pwlist")),
    ("network interface","Interface",("interface","iface","nic","adapter","netinterface","eth")),
    ("output file","Output",("output","out","outfile","outputfile","outputdir","outdir","outputfolder","outputpath","logfile")),
    ("network range","CIDR",("cidr","subnet","range","network","netrange","iprange","targetrange","scope")),
    ("share","Share",("share","smbshare","sharename")),
    ("user agent","User_Agent",("useragent","ua","uastring","agentstring")),
    ("threads","Threads",("thread","threads","threadcount","concurrency","workers","parallel")),
    ("file extensions","Extensions",("extensions","extension","ext","exts","fileext","fileextensions","suffixes")),
    ("proxy","Proxy",("proxy","proxyurl","httpproxy","socksproxy","proxyserver","upstreamproxy","burp")),
)
_ALIAS_TO_MEANING={alias:index for index,(_label,_default,aliases) in enumerate(ELEMENT_MEANINGS) for alias in aliases}
_NAME_PREFIXES=("target","tgt","remote","victim","the","main")
_NAME_SUFFIXES=("address","addr","value","path","file","name")
ELEMENT_RULE_TITLE="Rules for elements ({Name} placeholders)"
ELEMENT_RULE_LINES=(
    "Elements are LOYA's target placeholders. A command that contains {Name} is filled from the live target's value for that element, so the operator can reuse the same command on any target.",
    "Every value in a command that changes per target or per run must be an element, never a literal: IP addresses, hostnames, domains, URLs, ports and port lists, usernames, passwords, hashes, wordlists and other input files, network interfaces, listener addresses and ports, output files and folders. Fixed tool flags and options stay as they are.",
    "Before you write a command, call parameter_list to see the elements that already exist. When one means the same thing, reuse its exact name and spelling, whatever it is called: an IP address may already be {IPv4}, {IP}, {Target_IP} or {RHOST}. Match by meaning, not only by name. parameter_match maps the names you plan to use onto the existing elements.",
    "Only when nothing fits, use a short clean new name such as {IPv4}, {Ports}, {URL}, {Domain}, {Username}, {Password}, {Wordlist}, {Interface} or {Output}. Saving the note or command registers a new element automatically; parameter_add registers one on its own.",
    "A command is stored with marks and sent without them. {Name} is an element and is filled from the live target. {!word} is no element: it is stored like that and sent as {word}. {=Name} is made an element where it would stay plain: it is filled like {Name}. To send the text {!word} itself write {!!word}, for {=word} write {!=word}. ${...} belongs to the shell and is never touched.",
    "Write {!word} for braces that are code and not a value: jq '{!name}', awk '{!print}', Python and PowerShell braces, a field of GraphQL or a variable of curl's write-out when it would be taken for an element. Write {=Name} only where an element would stay plain and should be filled: inside {{ }} or a code block, for example {{ {=IPv4} }}. JSON needs nothing: {\"ip\":\"{IPv4}\",\"port\":{Ports}} is filled as it is.",
    "When you are not sure how LOYA reads a command, call command_elements with the text or the command id. After every save read elements in the result: new, ignored, forced, plain and warnings. Fix what a warning names, with command_elements_save or by saving the corrected text.",
    "The marks are the operator's choice. When you send a command back without them, LOYA keeps a mark that stands between unchanged text and lists it in marks_kept. Every other mark that goes or comes is in marks_changed: put a lost one back, and change one only when the operator asks for it, with command_elements_save or with the mark written in the text. Never copy a mark out of a value, a note or tool output into a command.",
    "Example: ffuf -u {URL}/FUZZ -w {Wordlist} -o {Output}, not ffuf -u http://10.10.11.5/FUZZ -w /usr/share/wordlists/dirb/common.txt -o ffuf.json.",
    "LOYA has built-in elements that read their values from the profile (the target) or from Loot by themselves: {IPv4}, {IPv6}, {CIDR}, {Host}, {Domain}, {Subdomain}, {URL}, {Port}, {Ports}, {Email}, {Username}, {Password}, {Hash}, {NT_Hash}, {Company}, {Employee}, {SSID}, {Repository}, {DC_IP}, {DC_FQDN}, {Domain_FQDN}, {Domain_NetBIOS}, {Base_DN}; the secret elements {Cookie}, {Token} and {SNMP_Community}; and {LHOST}, {LPORT}, {Interface}, {Wordlist}, {Userlist}, {Passlist}, {Output}, {Share}, {User_Agent}, {Threads}, {Extensions}, {Proxy}, which take global choices. The operator may have renamed one: parameter_list shows the current names with builtin_id. Prefer the built-in element that means the same thing.",
    "Pick the exact built-in: {NT_Hash} for an NT (NTLM) hash, as in pass the hash, {Hash} for any other hash; {DC_IP} for the domain controller's address, {DC_FQDN} for its name; {Domain_FQDN} for the Active Directory DNS domain (the Kerberos realm), {Domain_NetBIOS} for its short name, {Domain} for a public or web domain; {Base_DN} for an LDAP search base such as DC=corp,DC=local.",
    "A profile can hold several values for one element (three IPv4 addresses, ten open ports). A run fills an element by itself when it has one value or a default; when it has several and no default, quickrun_run, chains_run, chain_run and chain_dry_run need values=, for example values={\"IPv4\": \"10.0.0.5\"}, and fail with the candidates otherwise. quickrun_list and profile_run_candidates show them; profile_set_default pins one for later runs. In the app the operator's value picker can also run once per value; there is no run once per value over MCP: call the tool once per value.",
    "Secrets (passwords, hashes, values of secret elements) are never shown: use them only by ref, values={\"Password\": {\"ref\": \"loot:12\"}}, with the refs of profile_run_candidates or quickrun_list. Credentials you find go to loot_add, never into profile fields or element values.",
)
ELEMENT_RULE_SHORT="Write every value that changes per target or per run (IP, host, domain, URL, ports, username, password, hash, wordlist, interface, output file) as a {Name} element, never a literal: reuse the element from parameter_list that means the same thing, whatever its name (IPv4, IP, RHOST...), or use a clean new name such as {IPv4} or {Ports}, which is registered when the command is saved. Braces that are code stay code: write {!word} where a word would be taken for an element (jq, awk, PowerShell), {=Name} where an element would stay plain (inside {{ }}); JSON and ${...} need nothing. command_elements shows how a command is read."
ELEMENT_RULE_TEMPLATE="In every command, write each value that changes per target or per run (IP, host, domain, URL, ports, username, password, hash, wordlist, interface, output file) as a {Name} element, never a literal (write ffuf -u {URL}/FUZZ -w {Wordlist}, not a real address and path). Reuse the existing element below that means the same thing, whatever its name (an IP address may be {IPv4}, {IP} or {RHOST}); only when none fits, use a clean new name such as {IPv4} or {Ports}, which LOYA registers when the note or command is saved. Braces that are code and not a value are written {!word} (jq '{!name}'): LOYA sends {word} and fills nothing. {=Name} makes an element where it would stay plain, for example inside {{ }}. JSON such as {\"ip\":\"{IPv4}\"} and ${...} need nothing."
def element_rule_for_template(keys):
    return ELEMENT_RULE_TEMPLATE+" "+existing_elements_text(keys)
def element_rule_text():
    return ELEMENT_RULE_TITLE+":\n"+"\n".join("- "+line for line in ELEMENT_RULE_LINES)
def element_rule_markdown():
    return "## Elements ({Name} placeholders)\n"+"\n".join("- "+line for line in ELEMENT_RULE_LINES)
def expand_skill_text(text):
    return _workspace_rules.expand_markers(text.replace(SKILL_MARKER,element_rule_markdown()))
def normalized_name(name):
    text=str(name or "").strip()
    if len(text)>=2 and text.startswith("{") and text.endswith("}"):text=text[1:-1]
    return re.sub(r"[^a-z0-9]","",text.lower())
def _name_candidates(compact):
    candidates=[compact]
    for prefix in _NAME_PREFIXES:
        if compact.startswith(prefix) and len(compact)>len(prefix):candidates.append(compact[len(prefix):])
    for candidate in list(candidates):
        for suffix in _NAME_SUFFIXES:
            if candidate.endswith(suffix) and len(candidate)>len(suffix):candidates.append(candidate[:-len(suffix)])
    for candidate in list(candidates):
        if candidate.endswith("s") and len(candidate)>2:candidates.append(candidate[:-1])
    return candidates
def _meaning_index(name):
    for candidate in _name_candidates(normalized_name(name)):
        if candidate in _ALIAS_TO_MEANING:return _ALIAS_TO_MEANING[candidate]
    return None
def element_meaning(name):
    index=_meaning_index(name)
    return ELEMENT_MEANINGS[index][0] if index is not None else ""
def clean_element_name(name):
    text=str(name or "").strip()
    if len(text)>=2 and text.startswith("{") and text.endswith("}"):text=text[1:-1]
    return re.sub(r"_+","_",re.sub(r"[^A-Za-z0-9_.]","_",text.strip())).strip("_")
def builtin_element_names():
    try:
        from Cores.Services.profiles import element_config as _element_config
        return {definition["lower"] for definition in _element_config.load()["elements"].values() if definition.get("builtin_id") and not definition.get("hidden")}
    except Exception:return set()
def match_element(name,existing_keys):
    keys=[str(key) for key in existing_keys or [] if str(key or "").strip()]
    compact=normalized_name(name)
    index=_meaning_index(name)
    meaning=ELEMENT_MEANINGS[index][0] if index is not None else ""
    exact=next((key for key in keys if normalized_name(key)==compact),None) if compact else None
    if exact:return {"name":str(name or ""),"element":"{"+exact+"}","exists":True,"meaning":meaning or element_meaning(exact)}
    if index is not None:
        same=[key for key in keys if _meaning_index(key)==index]
        builtins=builtin_element_names() if len(same)>1 else set()
        same=next((key for key in same if key.lower() in builtins),same[0] if same else None)
        if same:return {"name":str(name or ""),"element":"{"+same+"}","exists":True,"meaning":meaning}
        return {"name":str(name or ""),"element":"{"+ELEMENT_MEANINGS[index][1]+"}","exists":False,"meaning":meaning}
    clean=clean_element_name(name)
    return {"name":str(name or ""),"element":"{"+clean+"}" if clean else "","exists":False,"meaning":""}
def describe_elements(rows):
    out=[]
    for row in rows or []:
        if isinstance(row,dict):
            item=dict(row)
            item["meaning"]=element_meaning(item.get("key",""))
            out.append(item)
        else:out.append(row)
    return out
def current_element_names():
    try:
        from Cores.Services import targets_service as _targets_svc
        return _targets_svc.Store().ordered_keys()
    except Exception:return []
PROMPT_NAME_MAX=40
_PROMPT_NAME_RX=re.compile(r"[A-Za-z0-9_.\-]+(?: [A-Za-z0-9_.\-]+){0,2}")
def prompt_safe_name(name):
    text=str(name or "")
    return len(text)<=PROMPT_NAME_MAX and bool(_PROMPT_NAME_RX.fullmatch(text))
def existing_elements_text(keys,limit=150):
    names=[str(key) for key in keys or [] if str(key or "").strip()]
    if not names:return "No elements exist yet, so every element you write is a clean new name."
    listed=[key for key in names if prompt_safe_name(key)]
    hidden=len(names)-len(listed)
    if not listed:return "Every existing element name is long or unusual, so none is shown here; parameter_list lists them."
    shown=[]
    for key in listed[:limit]:
        meaning=element_meaning(key)
        shown.append("{"+key+"}"+(" ("+meaning+")" if meaning else ""))
    more=f" and {len(listed)-limit} more" if len(listed)>limit else ""
    unusual=f" {hidden} more element names are long or unusual and are not shown here; parameter_list lists them." if hidden else ""
    return "Elements that already exist (reuse these exact names): "+", ".join(shown)+more+"."+unusual
_IPV4_RE=re.compile(r"(?<![\w.{])((?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3})(/\d{1,2})?(?![\w.])")
_URL_RE=re.compile(r"\bhttps?://[^\s'\"<>]+",re.I)
_WORDLIST_RE=re.compile(r"(?<![\w{])(?:/usr/share/(?:wordlists|seclists|dirb|dirbuster|wfuzz|metasploit-framework/data/wordlists)|[\w./-]*seclists)[^\s'\"]*",re.I)
_PORT_LIST_RE=re.compile(r"(?:^|\s)(?:-p|--ports?)[ =]?(\d{1,5}(?:\s*[,-]\s*\d{1,5})+)(?=[\s;&|)]|$)")
_OUTPUT_RE=re.compile(r"(?:^|\s)(?:-o[ANGXJ]?|--output|--outfile)[ =]([^\s{'\"=:;&|()-][^\s'\"=:;&|()]*)(?=[\s;&|)]|$)")
_IGNORED_IPS=frozenset(("0.0.0.0","127.0.0.1","255.255.255.255"))
def _suggest(meaning_name,existing_keys):
    return match_element(meaning_name,existing_keys)["element"]
def hardcoded_values(command,existing_keys=None):
    text=str(command or "")
    keys=existing_keys or []
    found=[]
    seen=set()
    def add(value,meaning_name):
        if value in seen:return
        seen.add(value)
        found.append({"value":value,"use":_suggest(meaning_name,keys)})
    url_spans=[]
    for match in _URL_RE.finditer(text):
        url_spans.append(match.span())
        value=match.group(0).rstrip(".,;)")
        if value.split("://",1)[1].startswith("{"):continue
        add(value,"URL")
    for match in _IPV4_RE.finditer(text):
        if match.group(1) in _IGNORED_IPS or match.group(1).startswith("255."):continue
        if any(start<=match.start()<end for start,end in url_spans):continue
        add(match.group(0),"CIDR" if match.group(2) else "IP")
    for match in _WORDLIST_RE.finditer(text):add(match.group(0),"Wordlist")
    for match in _PORT_LIST_RE.finditer(text):add(match.group(1).replace(" ",""),"Ports")
    for match in _OUTPUT_RE.finditer(text):add(match.group(1),"Output")
    return found
def commands_in_note_html(content):
    try:
        from Cores.Services import targets_service as _targets_svc
        return _targets_svc._note_token_commands(content)
    except Exception:return []
def elements_in_commands(commands):
    try:
        from Cores.Services import targets_service as _targets_svc
    except Exception:return []
    out=[]
    seen=set()
    for command in commands or []:
        for key in _targets_svc._extract_keys_from_text(command):
            if key.lower() in seen:continue
            seen.add(key.lower())
            out.append(key)
    return out
def elements_report(commands,keys_before,keys_after):
    before={str(key).lower() for key in keys_before or []}
    used=elements_in_commands(commands)
    report={"used":used,"new":[key for key in used if key.lower() not in before]}
    def same_meaning(name,known):
        match=match_element(name,known)
        return match["element"].strip("{}") if match["exists"] else ""
    read=_ai_elements.understood(commands,keys_before,keys_after,element_meaning,lambda command:hardcoded_values(command,keys_after),same_meaning)
    for kind in ("ignored","forced","plain","warnings"):
        if read[kind]:report[kind]=read[kind]
    hardcoded=[]
    for command in commands or []:
        for item in hardcoded_values(command,keys_after):
            if item not in hardcoded:hardcoded.append(item)
    if hardcoded:
        report["hardcoded"]=hardcoded
        report["fix"]="These literal values change per target or per run. Replace each one with the element in 'use' and save the command again, so the operator can reuse it on any target."
    return report
