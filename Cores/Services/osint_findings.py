import html
from Cores.Services import osint_glue as _glue
from Cores.Services import osint_privacy as _privacy
from Cores.Services import report_templates as _tpl
from Cores.Services.osint import links as _links
from Cores.Services.osint import model as _model
SEED_VERSION=1
SEED_KEY="osint_library_seed"
CATEGORY="OSINT"
ROWS_MAX=60
LINKS_MAX=50
REPORTS_MAX=300
_p=_tpl._p;_ul=_tpl._ul;_ol=_tpl._ol
TEMPLATES=[
_tpl._lib("osint-exposed-emails","Employee work email addresses exposed in public sources",CATEGORY,"low","AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N","CWE-200","A01:2021 Broken Access Control",
    _p("Work email addresses of staff of the organization can be collected from public sources such as search engines, the company website, code repositories and public documents. The address format is predictable, so further addresses can be derived from the names of staff members.","[State how many addresses were found, from which sources, and the address format that was identified.]"),
    _p("A complete list of valid addresses lets an attacker target staff with phishing and business email compromise, and gives the user names needed for password spraying against mail, VPN and single sign-on portals."),
    _p("The exposure cannot be removed completely, so reduce what an attacker gains from it.")+_ul("Enforce phishing-resistant multi-factor authentication on every internet-facing login.","Lock out or throttle repeated failed logins and alert on password spraying.","Replace personal addresses on public pages with role mailboxes or contact forms where the business allows it.","Train staff to recognise and report targeted phishing."),
    _ol("Collect addresses from public sources, for example with <code>theHarvester</code>.","Confirm the address format against two or more independent sources.","[List the number of addresses per source. Personal data is masked in this report.]"),
    ("https://attack.mitre.org/techniques/T1589/002/","https://cwe.mitre.org/data/definitions/200.html"),("osint","email","phishing")),
_tpl._lib("osint-breach-credentials","Employee credentials found in third-party breach data",CATEGORY,"high","AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:L/A:N","CWE-522","A07:2021 Identification and Authentication Failures",
    _p("Work accounts of staff of the organization appear in data sets leaked from third-party services. Where a breach includes passwords or password hashes, staff who reuse a password give an attacker a valid login for the systems of the organization.","[Name the breaches, their dates and the data classes they hold. State how many work accounts are affected. Do not print passwords.]"),
    _p("An attacker can try the leaked passwords, and close variations of them, against mail, VPN, remote access and single sign-on. One reused password is enough for a first foothold, without any exploit and with little noise."),
    _p("Treat every affected account as exposed.")+_ul("Reset the passwords of the affected accounts and revoke their active sessions.","Enforce multi-factor authentication on every internet-facing login.","Block known breached passwords when a password is set.","Monitor breach sources for the domains of the organization and act on new entries.","Tell staff not to register on third-party services with a work address and a work password."),
    _ol("Look up the mail domain in breach data sources.","Match the breach entries to current staff accounts.","[State whether any leaked credential was confirmed as valid, only if the rules of engagement allowed the check.]"),
    ("https://attack.mitre.org/techniques/T1589/001/","https://attack.mitre.org/techniques/T1078/","https://cwe.mitre.org/data/definitions/522.html"),("osint","breach","credentials")),
_tpl._lib("osint-subdomain-takeover","Forgotten or dangling subdomains (takeover candidates)",CATEGORY,"medium","AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N","CWE-350","A05:2021 Security Misconfiguration",
    _p("DNS records of the organization point at hosts or third-party services that no longer exist or are no longer maintained. A record that still names a released cloud resource can be claimed by anyone who registers that resource again.","[List the subdomains, the record each one holds and the service it points at. Mark the ones confirmed as claimable.]"),
    _p("An attacker who takes over a subdomain serves content under a trusted name of the organization: phishing pages, malware, or scripts that read cookies scoped to the parent domain. Forgotten hosts are also rarely patched or monitored."),
    _p("Remove what is not needed and keep an inventory of the rest.")+_ul("Delete DNS records that point at resources that are no longer in use.","Remove the DNS record before the cloud resource it points at is released.","Keep an inventory of every public name with an owner, and review it on a schedule.","Monitor certificate transparency logs and DNS for names that appear or change."),
    _ol("Enumerate subdomains from passive sources and certificate transparency logs.","Resolve each name and note CNAME records that point at third-party services.","[Show the response that proves the resource behind the name is unclaimed. Do not claim it without written permission.]"),
    ("https://owasp.org/www-project-web-security-testing-guide/latest/4-Web_Application_Security_Testing/02-Configuration_and_Deployment_Management_Testing/10-Test_for_Subdomain_Takeover","https://attack.mitre.org/techniques/T1584/001/"),("osint","dns","subdomain")),
_tpl._lib("osint-document-metadata","Sensitive metadata in public documents",CATEGORY,"low","AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N","CWE-200","A05:2021 Security Misconfiguration",
    _p("Documents published by the organization carry metadata that was not meant for the public: author and account names, software names and versions, internal file paths, printer and host names.","[State how many documents were analysed and which kinds of metadata they hold. Personal data is masked in this report.]"),
    _p("The metadata gives an attacker valid user names, the naming scheme of internal accounts and hosts, and the software versions in use. This makes phishing more convincing and narrows the choice of exploits."),
    _p("Strip metadata before a document leaves the organization.")+_ul("Add metadata removal to the publishing process of the website and of other public channels.","Clean the documents that are already public and replace them.","Configure office software to remove personal information when a file is saved, where it supports that."),
    _ol("Collect public documents of the domain, for example with <code>metagoofil</code>.","Read their metadata, for example with <code>exiftool</code>.","[List the kinds of metadata found per document type.]"),
    ("https://attack.mitre.org/techniques/T1592/","https://cwe.mitre.org/data/definitions/200.html"),("osint","metadata","documents")),
_tpl._lib("osint-staff-exposure","Excessive public staff information enabling phishing",CATEGORY,"low","AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:L/A:N","CWE-200","A04:2021 Insecure Design",
    _p("Public sources show the names, roles, reporting lines and work accounts of staff of the organization in enough detail to build convincing, personal pretexts.","[State how many staff members and accounts were found and from which kinds of sources. Personal data is masked in this report.]"),
    _p("An attacker can address staff by name, refer to real colleagues and projects, and pick the people with the access that is wanted. Targeted phishing of this kind succeeds far more often than generic mail."),
    _p("Reduce the detail that is public and prepare staff for what remains.")+_ul("Review what the company website and public profiles say about roles, systems and internal structure.","Give staff with privileged access guidance on what to share on professional networks.","Run targeted phishing exercises for the exposed roles.","Give staff an easy way to report suspicious contact and act on the reports."),
    _ol("Collect staff names, roles and work accounts from public sources.","Map the accounts and roles to the people they belong to.","[Summarise the exposed roles. Do not list private accounts.]"),
    ("https://attack.mitre.org/techniques/T1591/004/","https://attack.mitre.org/techniques/T1598/"),("osint","staff","phishing")),
]
TEMPLATE_TYPES={"builtin-osint-exposed-emails":("email","person"),"builtin-osint-breach-credentials":("breach",),"builtin-osint-subdomain-takeover":("domain","host","certificate"),"builtin-osint-document-metadata":("document","image"),"builtin-osint-staff-exposure":("person","account","username","phone")}
TEMPLATE_UIDS=tuple(entry["uid"] for entry in TEMPLATES)
def seed_library(cur):
    from Cores import settings_lock as _settings_lock
    from Cores.Services import reports_service as _reports
    try:seeded=int(_reports._section_of(_settings_lock.known_settings(_reports._settings_path())).get(SEED_KEY,0) or 0)
    except _settings_lock.SettingsUnreadable:return 0
    except (TypeError,ValueError):seeded=0
    if seeded>=SEED_VERSION:return 0
    now=_reports._now();added=0
    for entry in TEMPLATES:
        finding=_reports._apply_finding_patch(_reports._finding_blank(),entry,creating=True,strict=False)
        added+=cur.execute("INSERT OR IGNORE INTO FindingLibrary(uid,title,category,severity,cvss_vector,cvss_score,data,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",(entry["uid"],finding["title"],CATEGORY,finding["severity"],finding["cvss_vector"],finding["cvss_score"],_reports._lib_data(finding),now,now)).rowcount
    def mark(data):
        section=data.get("reports") if isinstance(data.get("reports"),dict) else {}
        section[SEED_KEY]=SEED_VERSION
        data["reports"]=section
    try:_settings_lock.update_json(_reports._settings_path(),mark)
    except _settings_lock.SettingsUnreadable:pass
    return added
def suggest(types):
    types=set(types)
    best="";score=0
    for uid in TEMPLATE_UIDS:
        found=len(types&set(TEMPLATE_TYPES[uid]))
        if found>score:best,score=uid,found
    return best
def templates(types=()):
    from Cores.Services import reports_service as _reports
    known={entry["uid"]:entry for entry in _reports.library_list() if entry.get("category")==CATEGORY or entry["uid"] in TEMPLATE_UIDS}
    wanted=suggest(types)
    return [{"uid":uid,"title":known[uid]["title"],"severity":known[uid]["severity"],"suggested":uid==wanted} for uid in TEMPLATE_UIDS if uid in known]+[{"uid":uid,"title":entry["title"],"severity":entry["severity"],"suggested":False} for uid,entry in known.items() if uid not in TEMPLATE_UIDS]
def reports_for(store,target_id):
    from Cores.Services import reports_service as _reports
    linked=set()
    try:
        from Cores.Services.projects import store as _projects
        for project in _projects.projects_of("target",target_id):
            for link in _projects.links(project["id"],"report"):linked.add(str(link.get("ref")))
    except Exception:linked=set()
    out=[{"id":report["id"],"uid":report["uid"],"title":report["title"] or "Untitled report","status":report["status"],"linked":report["uid"] in linked,"updated_at":report["updated_at"]} for report in _reports.list_reports(False)[:REPORTS_MAX]]
    out.sort(key=lambda report:(not report["linked"],))
    return out
def options(store,target_id,refs):
    found=_glue.selection(store,target_id,refs,"masked")
    return {"target":found["target"],"items":found["items"],"personal":found["personal"],"evidence":len(found["evidence"]),"templates":templates(item["type"] for item in found["items"]),"reports":reports_for(store,target_id)}
def entities_html(found):
    mode=found["mode"]
    shown=[item for item in found["items"] if not (mode=="omitted" and item["personal"])]
    hidden=len(found["items"])-len(shown)
    rows="".join("<tr><td>"+html.escape(item["type_label"],quote=False)+"</td><td>"+html.escape(item["label"],quote=False)+"</td><td>"+html.escape(item["detail"],quote=False)+"</td><td>"+html.escape(", ".join(item["sources"][:4]),quote=False)+"</td></tr>" for item in shown[:ROWS_MAX])
    out="<h4>Affected entities</h4>"
    if rows:out+="<table><thead><tr><th>Type</th><th>Entity</th><th>Detail</th><th>Sources</th></tr></thead><tbody>"+rows+"</tbody></table>"
    notes=[]
    if len(shown)>ROWS_MAX:notes.append("and "+str(len(shown)-ROWS_MAX)+" more in the OSINT view of the profile")
    if hidden:notes.append(str(hidden)+" personal "+("entry" if hidden==1 else "entries")+" left out: "+_privacy.OMITTED_TEXT)
    if found["personal"] and mode=="masked":notes.append("Personal values are masked, following the report setting for OSINT personal data")
    if notes:out+="<p><em>"+html.escape(". ".join(notes)+".",quote=False)+"</em></p>"
    return out
def affected_of(found):
    out=[]
    for item in found["items"]:
        if item["personal"] and found["mode"]!="full":continue
        if item["type"] in ("domain","host","certificate","asn","document","image"):out.append({"target_id":found["target"]["id"][:64],"name":item["type_label"],"value":item["label"][:500]})
    return out[:200]
def add_to_finding(store,target_id,refs,report_id,template_uid="",title=""):
    from Cores.Services import report_export as _export
    from Cores.Services import reports_service as _reports
    report=_reports.get_report(report_id)
    if report.get("archived"):raise ValueError("Unarchive the report to add a finding to it.")
    mode=_export.personal_mode(report)
    found=_glue.selection(store,target_id,refs,mode)
    template_uid=_model.text(template_uid,80)
    fields={"title":"OSINT finding for "+found["target"]["name"],"severity":"info","description":"","impact":"","remediation":"","steps":"","references":[],"tags":["osint"]}
    if template_uid:
        entry=_reports.library_get(template_uid)
        if entry.get("category")!=CATEGORY and entry["uid"] not in TEMPLATE_UIDS:raise ValueError("Choose an OSINT finding template.")
        fields={key:entry[key] for key in ("title","severity","cvss_vector","cvss_score")+_reports._LIB_DATA_KEYS}
        fields["tags"]=list(dict.fromkeys(list(entry.get("tags") or [])+["osint"]))
    title=_model.text(title,200)
    if title:fields["title"]=title
    fields["description"]=(fields.get("description") or "")+entities_html(found)
    fields["affected"]=affected_of(found)
    fields["evidence"]=found["evidence"][:20]
    fields["retest_notes"]=""
    fields["status"]="open"
    fields["source"]={"kind":"osint","ref":found["target"]["id"]}
    finding=_reports.add_finding(report["id"],fields)
    linked=0
    if _model.encryption_ready():
        for item in found["items"][:LINKS_MAX]:
            if not item["ref"].startswith(("rec:","val:")):continue
            try:
                _links.add(store.profile_id,found["target"]["id"],"fnd:"+finding["uid"],item["ref"],"mentions","","Report finding: "+finding["title"][:200],"manual","","operator")
                linked+=1
            except ValueError:continue
    _glue._audit("osint_export",mode=mode,format="finding",kind="report",reports=1,values=len(found["items"]))
    return {"finding":{"id":finding["id"],"uid":finding["uid"],"title":finding["title"],"severity":finding["severity"]},"report":{"id":report["id"],"uid":report["uid"],"title":report["title"]},"entities":len(found["items"]),"personal":found["personal"],"mode":mode,"evidence":len(fields["evidence"]),"links":linked}
