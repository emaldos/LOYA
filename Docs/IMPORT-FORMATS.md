# Import formats
Which output of which tool LOYA NG reads, and where each value lands in a profile. Field names are the labels of the profile form, with the catalog path in brackets. The code is `Cores/Services/scan_import.py` (detection, nmap text, masscan, nuclei, ffuf and the batch), `Cores/Services/profiles/importers/nmap_xml.py`, `importers/recon.py` (the web tools, theHarvester, crt.sh and holehe), `importers/osint.py` (the other OSINT tools), `importers/screenshots.py` (gowitness, aquatone, EyeWitness), `importers/active_directory.py` with `bloodhound.py`, `metasploit.py` and `kerberos.py`, `importers/wide.py` with `cloud.py` (Prowler, ScoutSuite), `mobsf.py`, `wireless.py` (airodump-ng, Kismet) and `har.py`, `importers/csv_records.py`, `profiles/list_import.py` and the scanner parsers in `Cores/Services/parsers/` (Nessus, OpenVAS, Burp Suite, ZAP, nikto, testssl.sh, sslscan, gobuster, feroxbuster and the nmap NSE scripts `vulners` and `ssl-enum-ciphers`). `profiles/ingest.py` applies every batch to one profile and `Cores/Services/osint/policy.py` screens the OSINT ones; the rules are in [SUBSYSTEMS.md](SUBSYSTEMS.md#target-profiles) and [OSINT.md](OSINT.md).
## Where you import
- Targets > Profiles > **Import** > **Scan output** (or a profile's menu > **Import scan into this profile**): every tool on this page except the lists. **Detect automatically** reads the output and picks the tool; the Format list picks it by hand and groups the formats Network, Web, TLS, Vulnerability and OSINT. **Choose report folder...** reads a gowitness, aquatone or EyeWitness folder with its screenshots.
- A finished terminal job offers **Import output to profile** for nmap, masscan, nuclei, ffuf, httpx, subfinder, amass, assetfinder, dnsx, naabu, theHarvester, holehe, sherlock, maigret, SpiderFoot, recon-ng (`recon-ng` or `recon-cli`), exiftool, metagoofil, whois, dnsrecon, asnmap and h8mail. A tool with an integration (nmap, theHarvester, holehe, sherlock, maigret, SpiderFoot, recon-ng, exiftool, metagoofil, whois, dnsrecon, asnmap, h8mail, amass, subfinder, dnsx, gowitness, aquatone and EyeWitness) has **Import output into a profile** on its Tools card. Both go through the same preview.
- Two destinations. **One profile per host** (from the toolbar, the 2.0.1 behaviour) matches existing profiles by IP, then host name, and fills elements only. **Into this profile** puts the whole file into one profile as records, fields and ports. crt.sh and every OSINT format (see [OSINT imports](#osint-imports)) go into one profile only.
- Targets > Profiles > **Import** > **List or CSV**: plain lists, the employees CSV and records from any CSV.
- Every import shows a preview first (new, updated, duplicate, stale, invalid and warning rows) and writes nothing until you apply it. Each applied import is logged in the profile (`imports`, newest 200); its detail card shows what it added and still holds, and **Undo this import** takes that out again.
- Values keep their source: the tool name (`nmap`, `masscan`, `nuclei`, `ffuf`, `httpx`, `subfinder`, `amass`, `assetfinder`, `dnsx`, `naabu`, `theharvester`, `crtsh`, `holehe`, `nessus`, `openvas`, `burp`, `zap`, `nikto`, `testssl`, `sslscan`, `gobuster`, `feroxbuster`, `sherlock`, `maigret`, `spiderfoot`, `recon_ng`, `exiftool`, `metagoofil`, `whois`, `dnsrecon`, `asnmap`, `h8mail`, `gowitness`, `aquatone`, `eyewitness`, `bloodhound`, `metasploit`, `kerberos`, `prowler`, `scoutsuite`, `mobsf`, `airodump`, `kismet`, `har`) or `list_import`. The terminal output variants of theHarvester and holehe and the theHarvester XML keep `theharvester` and `holehe`. A held item you keep later carries the source of its tool.
## Limits
| What | Limit |
|---|---|
| Scan file | 8 MB, UTF-8 (bad bytes are replaced) |
| Hosts per file | 5000 |
| Ports per file | 50000 |
| Names per host | 50 (nmap XML reads at most 500 per host before that) |
| Findings | 20000 per file, 500 per host |
| CVE ids per finding | 50 |
| Finding text | 4000 characters per field |
| Applications per file | 2000, with 1000 URLs and 200 HTTP status rows each |
| Certificates per file | 2000 |
| gobuster and feroxbuster lines | 200000 |
| testssl.sh | 5000 host and port groups, 5000 entries each |
| List or CSV file | 5 MB, `.txt`, `.lst` or `.csv` |
| CSV records | 20000 rows, 200 columns |
| Subdomains per file | 10000 |
| OSINT records | 10000 per file, 5000 values per field, 1000 entries per list |
| OSINT input | 20000 JSON objects or CSV rows, 200000 text lines |
| Held for review | 2000 from a file, 5000 per import, 5000 waiting per profile, 14 days by default (1 to 60) |
| Credentials to Loot | 2000 per file, 5000 per import, secrets up to 4096 characters |
| whois and asnmap ranges | 64 per entry |
| Raw OSINT output kept as evidence | 8 MB read, stored cut at 2 MB |
| Screenshots | 2000 per import, 8 MB each, PNG or JPEG |
| Screenshot reports | 5000 rows, gowitness database 512 MB, 50 EyeWitness pages |
| Binary files (BloodHound zip, `.kirbi`, `.ccache`, keytab) | A little under 6 MB per file |
| BloodHound zip | 64 files, 32 MB per file and 64 MB unpacked in all, packed at most 200 to 1, no password |
| BloodHound objects | 50000 per import, 100000 links per import, 1000 links per object, 50 service principal names per user |
| Metasploit | 5000 credentials and 2000 loot entries per export, 50 notes per host |
| Kerberos | 2000 tickets or keys per file, 200 Rubeus blocks |
| Cloud (Prowler, ScoutSuite) | 2000 resources and 2000 findings per report, 200 resources per finding |
| MobSF | 2000 findings, 500 permissions |
| Wireless (airodump-ng, Kismet) | 2000 networks, 200 BSSIDs and 500 clients per network, 2000 handshake entries |
| HAR | 5000 requests, the first 500 become evidence, 64 KB per body, 200 headers per message |
| API endpoints | 1000 per application |
## How records are matched
A record that already exists is updated, not added again. The importers match by these fields (CSV records use the match fields of the section, else its title field):
| Section | Matched by |
|---|---|
| Hosts | IPv4 addresses, IPv6 addresses, then Hostnames |
| Domains | Domain name |
| Certificates | SHA-256 fingerprint, then Subject common name |
| Applications and APIs | URLs |
| Findings | Finding title |
| Employees | Work emails, else Full name |
| Social accounts | Account name |
| Departments | Department name |
- Ports match by host, port and protocol. A port field you edited by hand is never overwritten by a scan; the status always follows the latest scan.
- Hosts that are down and have no open port are skipped. The scope box (IPs or CIDR ranges) skips every host outside it.
## nmap XML (`-oX`)
Parsed with defusedxml: a file that declares an entity is refused.
| nmap XML | Profile |
|---|---|
| `address` ipv4 or ipv6 (first one) | Hosts > IPv4 addresses or IPv6 addresses (`hosts.ipv4_addresses`, `hosts.ipv6_addresses`) |
| every `hostnames/hostname` | Hosts > Hostnames (`hosts.hostnames`); the first one is the Host name |
| `status` | Hosts > Host status (Up, Down) |
| `address` mac | Hosts > MAC addresses (`hosts.mac_addresses`) |
| mac `vendor` | Hosts > Manufacturer (`hosts.manufacturer`) |
| best `osmatch` (highest accuracy) name | Hosts > Operating system (`hosts.operating_system`) |
| its `osclass` `osgen` | Hosts > OS version (`hosts.os_version`), only when smb-os-discovery gave no OS |
| `cpe` of the OS and of every service | Hosts > Installed software (`hosts.installed_software`), at most 100 |
| `port` portid, protocol, state | Ports and services: port, protocol, status, host |
| `service` name, product | Ports and services: service, product |
| `service` version and extrainfo | Ports and services: version |
| script `ssl-cert` on a port | Certificates record: Subject common name, Subject alternative names (DNS names), Issuer, Valid from, Valid until, SHA-256 fingerprint, Host (linked to the host) |
| script `smb-os-discovery` OS | Hosts > Operating system (wins over the osmatch name) |
| smb-os-discovery FQDN and NetBIOS computer name | Hosts > Hostnames |
| smb-os-discovery domain (DNS) | Domains record: Domain name |
| `scaninfo` services | The port ranges of the scan, used for stale ports |
| script `vulners` on a port | One Findings record per product (CPE), see below |
| script `ssl-enum-ciphers` on a port | Findings for old protocols and weak ciphers, and the port's certificate marked Weak, see below |
Not imported on purpose: the output of every other NSE script (it can hold credentials, tokens or page bodies), the NetBIOS domain and forest names of smb-os-discovery, traceroute, timing and the OS fingerprint text.
## nmap NSE: vulners and ssl-enum-ciphers
Read from the same nmap XML, only when one of the two scripts ran (`-sV --script vulners`, `--script ssl-enum-ciphers`). Findings follow [Findings from scanners](#findings-from-scanners).
| Script | Profile |
|---|---|
| `vulners`, each CPE of a port | Findings record "Known vulnerabilities in <product>", severity from the highest CVSS of its list (9 Critical, 7 High, 4 Medium, above 0 Low) |
| `vulners` ids | CVE ids of the finding (at most 50); the description lists the first 25 ids with CVSS and a public exploit mark, and counts the exploits |
| `vulners` fix | Corrective action: update the product to a release that fixes the listed ids |
| `ssl-enum-ciphers` protocols | SSLv2 and SSLv3 offered: High (CVE-2016-0800, CVE-2014-3566); TLS 1.0 and 1.1 offered: Medium |
| `ssl-enum-ciphers` ciphers | "Weak TLS cipher suites offered": every cipher graded C to F, or NULL, export, anonymous, RC4, DES, 3DES, IDEA or MD5, with the least strength and nmap's warnings; High when the grade is F, else Medium |
| a port with any of those | Its Certificates record gets Configuration status Weak |
Not imported: a product whose highest CVSS is 0, the vulners links, and cipher lists that are all grade A. Ids that are not CVE ids stay in the description only.
## nmap normal and grepable (`-oN`, `-oG`)
| nmap | Profile |
|---|---|
| IP of the report line | Hosts > IPv4 or IPv6 addresses |
| host name of the report line | Hosts > Hostnames and Host name |
| port, protocol, state, service, version | Ports and services |
No OS, MAC, scripts or certificates: use XML for those.
## Stale ports on a rescan (nmap and masscan)
- When an nmap or masscan file holds a host that the profile already has, every port of that host that the rescan covered but did not report is marked stale, with the time (`stale`, `stale_since`). Covered means inside the scanned port ranges of `scaninfo` for that protocol; without ranges (text formats), the same protocol.
- A stale port stays in the profile and in the ports table. A later scan that reports it again clears the mark. Nothing is deleted.
## masscan (`-oL`, `-oJ`, `-oX`, and the stdout lines)
| masscan | Profile |
|---|---|
| IP | Hosts > IPv4 or IPv6 addresses |
| port, protocol, state | Ports and services |
| service name and banner (`-oJ`, banner lines of `-oL`) | Ports and services: service, version |
## nuclei JSONL (`-jsonl`)
| nuclei | Profile |
|---|---|
| `ip`, `host`, `matched-at` host | Hosts record |
| port and scheme of the matched URL | Ports and services (open) |
| `info.name` (else `template-id`) | Findings > Finding title (status New, verification Observed) |
| `info.severity` | Findings > Severity |
| the host | Findings > Affected hosts (linked) |
Not imported: the request, response, extracted results and curl command of a match.
## ffuf JSON (`-of json`)
| ffuf | Profile |
|---|---|
| host of each result URL | Hosts record, port and scheme in Ports and services |
| base URL | Applications and APIs: Application name, URLs, Hosting host |
| every result URL | Applications and APIs > URLs |
Not imported: the response bodies, words and lengths.
## Findings from scanners
Nessus, OpenVAS, Burp Suite, ZAP, nikto, testssl.sh, sslscan and the nmap NSE scripts write profile findings the same way.
| Scanner field | Profile |
|---|---|
| finding name | Findings > Finding title; one record per title, so the same issue on several hosts is one finding |
| severity | Findings > Severity (Critical, High, Medium, Low, Informational) |
| host | Findings > Affected hosts (linked to the host record) |
| description | Findings > Business impact, followed by `CVE ids: ...` and `Source: <tool and check id>` |
| solution | Findings > Corrective action |
| new record | Status New, Verification Observed |
- Text is cleaned before it lands: markup is removed, private key blocks, `Authorization`, `Cookie` and `Set-Cookie` headers and `password=`, `token=`, `api_key=` style pairs become `[removed]`, and each text is cut at 4000 characters.
- XML formats are parsed with defusedxml after a check of the root element: a file that declares a DTD, an entity or an external reference is refused.
## Nessus (`.nessus`, v2)
Export from Nessus or Tenable as `.nessus`. The root element must be `NessusClientData_v2`.
| Nessus | Profile |
|---|---|
| `ReportHost` `host-ip` (else its name when that is an address) | Hosts > IPv4 or IPv6 addresses |
| `host-fqdn`, else `hostname`, else the host name | Hosts > Hostnames and Host name |
| `netbios-name` | Hosts > Hostnames |
| `operating-system` (first line) | Hosts > Operating system |
| `mac-address` (first one) | Hosts > MAC addresses |
| every `ReportItem` with a port | Ports and services: port, protocol, open, service (`svc_name`) |
| `ReportItem` severity 1 to 4 | Findings: Low, Medium, High, Critical |
| `pluginName` | Finding title |
| `description` (else `synopsis`) | Business impact |
| `cve` elements | CVE ids |
| `solution` | Corrective action |
| `pluginID` | Source: `Nessus plugin <id>` |
Not imported: severity 0 items as findings (they only add their port), `plugin_output` (it can hold banners, paths and credentials), CVSS vectors, `see_also`, the risk factor and the scan policy.
## OpenVAS or Greenbone XML report
The XML report of a task (`get_reports_response`, or a `report` with `format_id`).
| OpenVAS | Profile |
|---|---|
| `result/host` address | Hosts > IPv4 or IPv6 addresses |
| `result/host/hostname`, report `host` detail `hostname` | Hosts > Hostnames |
| report `host` detail `best_os_txt` | Hosts > Operating system |
| `result/port` (`443/tcp`) | Ports and services: port, protocol, open |
| `severity` score (else the NVT `cvss_base`, else `threat`) | Findings > Severity |
| NVT `name` | Finding title |
| NVT tags `summary`, `insight`, `impact`, `affected` | Business impact |
| NVT `refs/ref type="cve"` and `cve` | CVE ids |
| NVT `solution` (else the `solution` tag) | Corrective action |
| NVT `oid` | Source: `OpenVAS NVT <oid>` |
Not imported: results with threat Log, Debug, False Positive or Error, results with a score of 0, the result `description` (detection output) and the scan configuration.
## Burp Suite issues XML
Burp Suite > Issues > Report issues as XML. The root element is `issues` with `burpVersion`.
| Burp | Profile |
|---|---|
| issue `host` and its `ip` | Hosts record; the port and scheme of the base URL in Ports and services (open) |
| `host` and `path` | Applications and APIs: Application name and URLs (the base URL and each path), Application type Website, Hosting host |
| `severity` High, Medium, Low | Findings > Severity |
| `name` | Finding title |
| `issueBackground`, `issueDetail`, `location`, `confidence` | Business impact |
| CVE ids in the name, detail, `references` and `vulnerabilityClassifications` | CVE ids |
| `remediationBackground`, `remediationDetail` | Corrective action |
| `type` | Source: `Burp issue type <id>` |
Not imported: Information issues as findings (their paths still go to the application) and every `requestresponse` (requests and responses with their cookies and tokens).
## OWASP ZAP (XML or JSON report)
The Traditional XML report (root `OWASPZAPReport`) or the Traditional JSON report.
| ZAP | Profile |
|---|---|
| `site` name, host, port, ssl | Hosts record; port and scheme in Ports and services (open) |
| alert `instances/uri` (at most 200 per alert) | Applications and APIs > URLs of the site |
| `riskcode` 1, 2, 3 | Findings > Severity Low, Medium, High |
| `alert` (or `name`) | Finding title |
| `desc` | Business impact, with "Seen at N URLs" |
| CVE ids in the name and `reference` | CVE ids |
| `solution` | Corrective action |
| `pluginid`, `cweid` | Source: `ZAP plugin <id>, CWE-<id>` |
Not imported: riskcode 0 alerts as findings, `evidence`, `param`, `attack`, `otherinfo`, requests and responses.
## nikto (XML or JSON)
`-Format xml` (root `niktoscan`) or `-Format json`.
| nikto | Profile |
|---|---|
| `targetip`, `targethostname` | Hosts record |
| `targetport` and the site | Ports and services: port, open, `https` on 443, 8443 and 9443, else `http` |
| `targetbanner` | Ports and services: product |
| item `uri` | Applications and APIs > URLs |
| item `description` (JSON `msg`) | Finding title (without the path and the OSVDB prefix), Severity Informational |
| the message, method and path, `references` | Business impact |
| CVE ids in the message and references | CVE ids |
| item `id` | Source: `nikto test <id>` |
nikto has no severity, so every item is Informational. Raise the ones that matter in the finding.
## testssl.sh JSON (`--json` or `--json-pretty`)
| testssl.sh | Profile |
|---|---|
| `ip` (`name/address`), `port`, `rDNS` | Hosts record with Hostnames; the port in Ports and services (open, the `service` entry or `ssl`) |
| entries with severity LOW, MEDIUM, HIGH or CRITICAL | Findings with that severity |
| `SSLv2`, `SSLv3`, `TLS1`, `TLS1_1` offered | Finding title "<protocol> protocol offered" |
| any other entry | Finding title `TLS <id>: <finding>` |
| `cve`, `cwe` | CVE ids; Source `testssl.sh check <id>, <cwe>` |
| `cert_commonName`, `cert_subjectAltName`, `cert_caIssuers`, `cert_serialNumber`, `cert_notBefore`, `cert_notAfter`, `cert_fingerprintSHA256` (per `<cert#N>`) | Certificates record: Subject common name, Subject alternative names, Issuer, Serial number, Valid from, Valid until, SHA-256 fingerprint, Host (linked) |
| expired, self signed, or any finding that is not about the certificate | Certificates > Configuration status Expired, Self-signed or Weak (else Good) |
Not imported: entries with severity OK, INFO, WARN, DEBUG or FATAL as findings, the cipher lists and the client simulations.
## sslscan XML (`--xml`)
| sslscan | Profile |
|---|---|
| `ssltest` `host` or `sniname`, `port` | Hosts record; the port in Ports and services (open, `ssl`) |
| SSLv2 and SSLv3 enabled | Finding High (CVE-2016-0800, CVE-2014-3566) |
| TLS 1.0 and 1.1 enabled | Finding Medium |
| ciphers that are NULL, export, anonymous, RC4, DES, 3DES, IDEA or MD5, or under 128 bits | "Weak TLS cipher suites offered", Medium, listing up to 50 |
| `heartbleed` vulnerable | "Heartbleed", Critical, CVE-2014-0160 |
| renegotiation supported but not secure | "Insecure TLS renegotiation", Medium, CVE-2009-3555 |
| compression supported | "TLS compression enabled (CRIME)", Medium, CVE-2012-4929 |
| certificate self signed, expired, RSA key under 2048 bits, MD5 or SHA-1 signature | Findings Medium, Medium, Medium and Low |
| certificate `subject` CN, `altnames`, `issuer`, `not-valid-before`, `not-valid-after` | Certificates record with Configuration status Good, Weak, Expired or Self-signed, Host (linked) |
## gobuster (dir or dns text)
The text gobuster prints, or the `-o` file. Colour codes and the banner are ignored.
| gobuster | Profile |
|---|---|
| `dir` lines `/path (Status: 200)` | Applications and APIs > URLs under the base URL, and Additional fields "HTTP status" (`200 <url>`) |
| the base URL | `[+] Url:` of the banner, else the **URL gobuster scanned** box of the import screen; its host becomes a Hosts record with the port |
| `dir` lines with a full URL | The same, under that URL's own site |
| `dns` lines `Found: name [addresses]` | Network > Subdomains, a Domains record of the root, and a Hosts record per address (like subfinder) |
Without a base URL the paths cannot be placed: the preview asks for the URL gobuster scanned (the `-u` value), and you load it again.
## feroxbuster (text or JSON)
The text lines (`200 GET 10l 20w 300c https://...`) or `--json` lines.
| feroxbuster | Profile |
|---|---|
| each result URL | Hosts record of its site; port and scheme in Ports and services (open) |
| the site | Applications and APIs: Application name, URLs, Hosting host |
| each URL with its status | Applications and APIs > URLs and Additional fields "HTTP status" |
Not imported: JSON `configuration` and `statistics` lines, word, line and byte counts, and response bodies.
## httpx JSONL (`-json`)
| httpx | Profile |
|---|---|
| `host_ip`, `ip`, `a`, `aaaa` (first address) | Hosts > IPv4 or IPv6 addresses |
| host of `url` when it is a name | Hosts > Hostnames |
| port and scheme of `url` | Ports and services: port, open, service `http` or `https` |
| `webserver` | Ports and services: product; also Technology stack |
| `title` and the base URL | Applications and APIs > Application name (`Title (base URL)`), Application type Website |
| `url` | Applications and APIs > URLs (at most 50) |
| `tech` | Applications and APIs > Technology stack (at most 50) |
| `status_code` | Applications and APIs > Additional fields, label HTTP status |
| the host | Applications and APIs > Hosting host (linked) |
Not imported: rows with `failed: true`, response bodies, headers, hashes and screenshots.
## subfinder, amass, assetfinder
subfinder plain list or `-oJ`, amass plain list, JSON or the graph lines (`name (FQDN) --> a_record --> 1.2.3.4 (IPAddress)`), assetfinder plain list.
| Output | Profile |
|---|---|
| each name | Network > Subdomains (`network.subdomains`) |
| the root domain (`input` or `domain`, else the registrable part of the name) | Domains record: Domain name |
| names under that root | Domains > Subdomains of that record |
| addresses next to a name (JSON `ip`, `a`, `aaaa`, `addresses`, graph IPAddress lines, list columns) | Hosts record with the name in Hostnames and the IP |
| amass CNAME to a name of the same root | Network > Subdomains |
Not imported, with a warning row: wildcard names (`*.example.com`), IP addresses where a name belongs, and names that are not valid domains.
## dnsx JSONL (`-json`)
| dnsx | Profile |
|---|---|
| `host` with each `a` and `aaaa` | Hosts record: Hostnames and IPv4 or IPv6 addresses |
Not imported: MX, NS, TXT, SOA and PTR answers and the resolver.
## naabu JSONL (`-json`)
| naabu | Profile |
|---|---|
| `ip`, else `host` | Hosts record |
| `host` when it is a name | Hosts > Hostnames |
| `port` and `protocol` | Ports and services (open) |
## OSINT imports
- theHarvester, holehe, sherlock, maigret, SpiderFoot, recon-ng, exiftool, metagoofil, whois, dnsrecon, asnmap and h8mail are OSINT imports and go into one profile only. User guide: [OSINT.md](OSINT.md).
- The preview and the import stop unless LOYA is unlocked and the profile has a current OSINT authorization (a project of this workspace, a reference and a valid until date). An expired authorization, an ended project or a deleted project blocks it too.
- Each result is screened before anything is written. Held as personal: personal mailboxes, accounts that are not on LinkedIn, GitHub, GitLab or Bitbucket, GPS positions, street addresses and owner names. Held as out of scope: emails, host names, subdomains and Domains records outside the profile's domains (Company domains, scope domains, Domains records, mail domains and AD domains). Held as low confidence: a person with nothing but a name. Held as a conflict: a value that would replace a different single value the profile already has. Additional fields whose label reads like birth dates, family or home details are dropped.
- The preview counts the held items and lists the first 200. Held items wait in the profile's OSINT review for 14 days (a setting, 1 to 60, at most 5000 per profile). Keeping a personal one asks why: work contact, public role, client confirmed, engagement need or other.
- Passwords and hashes go to Loot (Targets > Data) with the tool as source and the note "OSINT import", and the matching Breaches and leaks record lists them in Loot items. A credential of a personal mailbox is held instead: its secret is discarded and nothing goes to Loot.
- Stored values get the tool's confidence (low for sherlock and maigret, medium for theHarvester, holehe, SpiderFoot, recon-ng and h8mail, high for the others) and, with the default review setting "always", stay unchecked until you check them in the OSINT review.
- The raw output (the file or pasted text, up to 8 MB) is saved as one text evidence item "OSINT output: <label>", tagged `osint` and the tool, in the authorization's project, scrubbed when evidence redaction is on, cut at 2 MB and sealed with its SHA-256. The import log keeps its id.
- amass, subfinder, dnsx and crt.sh output also gets a confidence and the unchecked mark, but skips the screening, the authorization and the raw output evidence.
- Screenshots of gowitness, aquatone and EyeWitness are covered in [Screenshots as evidence](#screenshots-as-evidence).
## theHarvester JSON (`-f`)
| theHarvester | Profile |
|---|---|
| `emails`, work domains | Employees record with Work emails (one record per address) |
| role mailboxes (`info@`, `sales@`, `security@` and the others in `recon.ROLE_MAILBOXES`) | Company > Generic business emails (`company.business_emails`) |
| personal mailboxes (Gmail, Outlook, Yahoo, iCloud, Proton, GMX and the others in `recon.PERSONAL_MAIL_DOMAINS`) | Held for review (personal), with a warning row |
| `hosts` (`name` or `name:ip`) | Network > Hostnames; with an IP also a Hosts record |
| `asns` | Autonomous systems record: ASN, and Network > ASN (`network.asn`) |
| `linkedin_people` (`Name - Title`) | Held for review (low confidence): Employees record with Full name and Job title |
| `people` (name, title, email) | Held for review (low confidence, or personal for a personal mailbox): Employees record with Full name, Job title and Work emails |
A wildcard host (`*.example.com:ip`) adds its address as a Hosts record; the name itself is refused as invalid. Not imported: `ips` without a name, `interesting_urls`, `urls`, `twitter_people`, `trello_urls`, `vhosts` and `shodan`. theHarvester is an OSINT import: it needs an OSINT authorization (see [OSINT imports](#osint-imports)).
## crt.sh JSON
Save `https://crt.sh/?q=<domain>&output=json` to a file and import it.
| crt.sh | Profile |
|---|---|
| `common_name` | Certificates > Subject common name (one record per common name, the newest certificate wins) |
| `name_value` names | Certificates > Subject alternative names (at most 1000) |
| `issuer_name` | Certificates > Issuer |
| `serial_number` | Certificates > Serial number |
| `not_before`, `not_after` | Certificates > Valid from, Valid until |
| registrable domain of the common name | Domains record: Domain name, and Certificates > Domain (linked) |
| every name that is not a wildcard | Network > Subdomains and the Subdomains of its Domains record |
Wildcard names stay on the certificate and are not added as subdomains (a warning row says so).
## holehe CSV (`-C`)
The CSV does not always name the address it checked. LOYA reads it from the `email` column, else from the file name (`holehe_<time>_<email>_results.csv`), else from the **Email holehe checked** box of the import screen.
| holehe | Profile |
|---|---|
| each row with `exists` true | Social accounts record: Account name `<email> on <site>`, Handle `<email>`, Verification Unverified |
| `domain` | Social accounts > Platform (LinkedIn, Facebook, X, Instagram, YouTube, TikTok, GitHub, GitLab, Bitbucket), else Other with Other platform = the site |
| the email, work domains only | Employees record with Work emails, and Social accounts > Employee (linked) |
Not imported: rows where `exists` is not true, rate limited rows, and the recovery emails and phone numbers holehe may print. The accounts of a personal address are held for review (personal) and the address is not added as an employee (warning row). holehe is an OSINT import (see [OSINT imports](#osint-imports)).
## theHarvester terminal output
What theHarvester prints, pasted or saved with `tee`. LOYA reads the `[*] Emails found: N` style sections; colour codes are ignored.
| theHarvester | Profile |
|---|---|
| `Emails found` lines, work domains | Employees record with Work emails (one record per address) |
| role mailboxes (`info@`, `sales@`, `security@` and the others in `recon.ROLE_MAILBOXES`) | Company > Generic business emails (`company.business_emails`) |
| personal mailboxes | Held for review (personal), with a warning row |
| `Hosts found` lines (`name`, `name:ip` or `name:ip, ip`) | Network > Hostnames (`network.hostnames`); with an IP also a Hosts record |
| `ASNS found` lines | Autonomous systems record: ASN, and Network > ASN (`network.asn`) |
| `LinkedIn Users found` lines (`Name - Title`) | Held for review (low confidence): Employees record with Full name and Job title |
| `People found` lines (`{'name': ..., 'title': ..., 'email': ...}` as theHarvester 4.11 prints them) | Held for review (low confidence, or personal for a personal mailbox): Employees record with Full name, Job title and Work emails |
The batch is the one the JSON file of the same run gives. A wildcard host line (`*.example.com:ip`, as 4.11 prints it first) is read like the JSON one. Not imported: `IPs found` (addresses without a name), `Vhosts`, `Interesting Urls`, `URLs found`, `LinkedIn Links`, `Twitter Users`, `Trello URLs` and every line outside a section.
## theHarvester XML (`-f`)
The XML file theHarvester saves next to the JSON one (`<theHarvester>` root). LOYA reads `<email>`, `<host>name</host>` and `<host><ip>..</ip><hostname>..</hostname></host>` into the same batch as the JSON file, so the table above applies. `<cmd>`, `<vhost>` and the `<shodan>` blocks are not imported. Like every XML import it is parsed with entities and DTDs refused, within the scan size limit.
## holehe terminal output
What holehe prints. The address comes from the box holehe prints around it (the `*****` lines), else from the **Email holehe checked** box of the import screen, else from the file name.
| holehe | Profile |
|---|---|
| each `[+] <site domain>` line | Social accounts record: Account name `<email> on <site>` (the site is the first label of the domain, `instagram` for `instagram.com`), Handle `<email>`, Verification Unverified |
| the site domain | Social accounts > Platform (LinkedIn, Facebook, X, Instagram, YouTube, TikTok, GitHub, GitLab, Bitbucket), else Other with Other platform = the site |
| the email, work domains only | Employees record with Work emails, and Social accounts > Employee (linked) |
| the accounts of a personal address | Held for review (personal); the address is not added as an employee (warning row) |
Not imported: `[-]` (not used), `[x]` (rate limited) and `[!]` (error) lines, and the recovery emails and phone numbers holehe prints after a `/`.
## sherlock (CSV or terminal output)
The `--csv` file or what sherlock prints. The username comes from the CSV `username` column or the `[*] Checking username <name> on:` line, else from the file name.
| sherlock | Profile |
|---|---|
| CSV rows with `exists` Claimed | One account each, the site from `name`, the URL from `url_user` |
| `[+] <site>: <url>` lines, and lines that are only a URL | One account each |
| each account | Social accounts record: Account name `<username> on <site>`, Handle, Profile URL, Platform from the URL host (else Other with Other platform = the site), Verification Unverified |
| accounts on LinkedIn, GitHub, GitLab or Bitbucket | Stored in Social accounts |
| accounts on any other platform | Held for review (personal: not a work platform) |
Not imported: `[-]` lines, CSV rows that are not Claimed, `http_status` and `response_time_s`. Accounts are not linked to an employee.
## maigret JSON report (`-J simple` or `-J ndjson`)
| maigret | Profile |
|---|---|
| each site with status Claimed | Social accounts record: Account name `<username> on <site>`, Handle, Profile URL (`url_user`), Platform, Verification Unverified |
| accounts on LinkedIn, GitHub, GitLab or Bitbucket | Stored in Social accounts |
| accounts on any other platform | Held for review (personal: not a work platform) |
| `status.ids` (the profile fields maigret extracted, at most 20 per site) | Held for review (personal) as a note; it cannot be kept into the profile |
Not imported: sites with any other status (Available, Unknown, Illegal), the site details, rank and HTTP data.
## SpiderFoot export (JSON or CSV)
The JSON export or the CSV export (`Type`, `Data` and `Source` columns, with `Module` or `F/P`). The type can be the code (`INTERNET_NAME`) or the display name (`Internet Name`).
| SpiderFoot event | Profile |
|---|---|
| `DOMAIN_NAME`, `INTERNET_NAME` | Domains record of the root, Network > Subdomains (`network.subdomains`) and Domains > Subdomains |
| `IP_ADDRESS`, `IPV6_ADDRESS` | Hosts record, with the source name in Hostnames |
| `EMAILADDR` | Employees > Work emails; role mailboxes to Company > Generic business emails; personal mailboxes held |
| `EMAILADDR_GENERIC` | Company > Generic business emails (personal mailboxes held) |
| `EMAILADDR_COMPROMISED` (`email [breach]`) | Breaches and leaks record: Breach name, Data classes Email addresses, Source reference SpiderFoot, Verification Observed, Affected employees (linked, work emails only) |
| `PASSWORD_COMPROMISED`, `HASH_COMPROMISED` (`user:secret [breach]`) | Loot (password or hash, the breach in the note) and a Breaches and leaks record with Data classes Passwords or Password hashes; for a personal mailbox held and the secret discarded |
| `HUMAN_NAME`, `USERNAME` | Held for review (low confidence): Employees > Full name, or Work accounts > Account name for a single word |
| `PHONE_NUMBER` | Company > Main phone numbers |
| `SOCIAL_MEDIA` | Social accounts record with Account type Company |
| `ACCOUNT_EXTERNAL_OWNED` | Social accounts record on a work platform, else held (personal) |
| `BGP_AS_OWNER` | Autonomous systems record (Source note SpiderFoot) and Network > ASN |
| `NETBLOCK_OWNER`, `NETBLOCKV6_OWNER` | Network > IPv4 or IPv6 ranges (CIDR), and Announced ranges of the owning ASN |
| `SSL_CERTIFICATE_ISSUED`, `SSL_CERTIFICATE_ISSUER` | Certificates record: Subject common name, Issuer |
| `SOFTWARE_USED`, `WEBSERVER_TECHNOLOGY` | Company > Technologies in use |
| `DOMAIN_REGISTRAR` | Domains > Registrar of the source domain |
| `DNS_SPF` | Domains > SPF record |
| `PHYSICAL_ADDRESS` | Held for review (personal); keeping it fills Company > Registered address |
| `PHYSICAL_COORDINATES` | Held for review (personal) as a note only |
Not imported: rows marked false positive, co-hosted sites and affiliates (`CO_HOSTED_SITE`, `AFFILIATE_*`: they belong to other organizations, a warning row counts them) and every other event type.
## recon-ng JSON report (`reporting/json`)
A report with at least two workspace tables.
| recon-ng table | Profile |
|---|---|
| `domains` | Domains record, Network > Subdomains |
| `companies` | Company > Trading names |
| `netblocks` | Network > IPv4 or IPv6 ranges (CIDR) |
| `hosts` `host` | Network > Subdomains and the Domains record of its root |
| `hosts` `ip_address` | Hosts record with the host name |
| `ports` | Hosts record; port and protocol in Ports and services (open) |
| `contacts` with an email | Employees > Work emails with Full name, Job title (`title`) and Work phone numbers; role mailboxes to Company > Generic business emails; personal mailboxes held |
| `contacts` without an email | Employees record with Full name and Job title (a name alone is held, low confidence) |
| `profiles` (`resource`, `url`, `username`) | Social accounts record on a work platform, else held (personal) |
| `repositories` | Code and repositories record: Repository name `owner/name`, Repository URL, Platform (GitHub, GitLab, Bitbucket, else Other), Visibility Public |
| `credentials` `password`, `hash` and `type` | Loot, the `leak` in the note; for a personal mailbox held and the secret discarded |
| `locations` latitude and longitude | Held for review (personal) as a note only |
| `locations` street address | Held for review (personal); keeping it fills Company > Registered address |
Not imported: the `vulnerabilities`, `leaks` and `pushpins` tables, and the region, country and notes columns.
## exiftool JSON (`-j`)
`exiftool -j`, with or without `-G`. One Documents and metadata record per file.
| exiftool | Profile |
|---|---|
| `FileName` (else the name in `SourceFile`) | Documents and metadata > Document title |
| an image `MIMEType` or `FileType` | Document type Image, else Other |
| `Author`, `Creator`, `Artist`, `LastModifiedBy`, `XPAuthor`, `By-line`, `Writer-Editor`, `CaptionWriter` | Authors; each name is also held for review (low confidence) as a person |
| `Producer`, `CreatorTool`, `Software`, `Application`, `AppVersion`, `Generator`, `HostComputer`, the PDF `Creator` | Software, and Company > Technologies in use |
| Windows, UNC, `/home/`, `/Users/`, `/mnt/`, `/srv/` and `/var/www/` paths in any tag | Internal paths (tags of the File, System, ExifTool and Composite groups are skipped) |
| file type, title, subject, company, pages, camera make and model, template, created and modified dates | Metadata summary (scrubbed of secrets, at most 4000 characters) |
| `OwnerName`, `CameraOwnerName` | Held for review (personal) |
| `GPSLatitude`, `GPSLongitude`, `GPSPosition` | Held for review (personal); keeping it adds Additional fields "GPS position" to the document |
Not imported: every other tag, thumbnails and binary data.
## metagoofil output
What metagoofil prints, or a plain list of document URLs. A document is a URL ending in pdf, doc, docx, xls, xlsx, ppt, pptx, odt, ods, odp, rtf, pps, ppsx, vsd or vsdx.
| metagoofil | Profile |
|---|---|
| each document URL | Documents and metadata record: Document title (the file name), Public URL, Document type Other |
| `[+] List of users found` lines (older versions) | Held for review (low confidence) as people |
| `[+] List of software found` lines | Company > Technologies in use |
| `[+] List of e-mails found` lines | Employees > Work emails; role mailboxes to Company > Generic business emails; personal mailboxes held |
Not imported: `List of paths and servers found`, URLs that are not documents, and the downloaded files. Run exiftool on the files for their metadata.
## whois (domain or network)
The text whois prints for a domain, or for an address or network (ARIN, RIPE NCC, APNIC, LACNIC, AFRINIC).
| whois | Profile |
|---|---|
| `Domain Name` | Domains record: Domain name |
| `Registrar` (or `Sponsoring Registrar`) | Domains > Registrar |
| `Creation Date` (or `Created`, `Registered on` and the like) | Domains > Registration date |
| `Registry Expiry Date` (or `Expiration Date`, `paid-till` and the like) | Domains > Expiry date |
| `Name Server`, `nserver` | Domains > Name servers |
| `DNSSEC` | Domains > DNSSEC: Enabled (signed), Disabled (unsigned), else Unknown |
| `Registrant Organization` | Company > Legal name, unless it reads like a privacy or redaction text |
| `CIDR`, `inetnum`, `inet6num`, `route`, `route6`, `NetRange` | Network > IPv4 or IPv6 ranges (CIDR); `a - b` ranges become CIDR blocks (at most 64) |
| `OriginAS`, `origin` | Autonomous systems record: ASN, Holder (`OrgName`, `org-name`, `organization`, `descr` or `netname`), Country, Registry, Announced ranges, Source note whois; and Network > ASN |
Not imported on purpose: registrant, admin, tech and billing contact details (a warning row says so), and comment lines (`%`, `#`, `>>>`).
## dnsrecon JSON (`-j`)
| dnsrecon | Profile |
|---|---|
| every A, AAAA, NS, MX, SOA, TXT, SPF, CNAME, SRV, PTR and CAA record | Domains record of its domain; Domains > DNS records gets one line `<type> <name> <value>` |
| `name` inside the domain | Network > Subdomains and Domains > Subdomains |
| A and AAAA inside the domain | Hosts record with the name in Hostnames and the address |
| NS and SOA `target` or `mname` | Domains > Name servers |
| CNAME, MX, NS and SRV targets inside the domain | Network > Subdomains, and a Hosts record when the record has an address |
| TXT `v=spf1` on the domain | Domains > SPF record |
| TXT `v=DMARC1` on `_dmarc.<domain>` | Domains > DMARC policy |
Not imported: the `ScanInfo` entry, names with a label that starts with `_` as subdomains, and names outside the domain (they stay in the DNS records line). Secrets in TXT records are scrubbed.
## asnmap JSONL (`-json`)
| asnmap | Profile |
|---|---|
| `as_number` | Autonomous systems record: ASN, and Network > ASN (`network.asn`) |
| `as_name` | Autonomous systems > Holder |
| `as_country` | Autonomous systems > Country |
| `as_range` (at most 64) | Autonomous systems > Announced ranges, and Network > IPv4 or IPv6 ranges (CIDR) |
| `input` | Autonomous systems > Source note (`asnmap: <input>`) |
Not imported: `timestamp` and single addresses (a /32 or /128 is not a range).
## h8mail (CSV or JSON)
The `-o` CSV (`target, type, data`) or the `-j` JSON (`targets` with `data` pairs). Each target email is read on its own.
| h8mail | Profile |
|---|---|
| breach names (types `HIBP`, `BREACH`, `*_SOURCE`, `*_BREACH`) | Breaches and leaks record per breach: Breach name, Data classes, Source reference `h8mail (<provider>)`, Verification Observed |
| types with `PASS`, `HASH`, `USER`, `IP`, `PHONE`, `NAME` | Data classes of that provider's breaches (Passwords, Password hashes, Usernames, IP addresses, Phone numbers, Names), always with Email addresses |
| the target email, work domain | Employees > Work emails, and Breaches and leaks > Affected employees (linked) |
| the target email, role mailbox | Company > Generic business emails |
| the target email, personal mailbox | Its breaches are held for review (personal) |
| types with `PASS` or `HASH`, and `LOCALSEARCH` lines of the target | Loot (password or hash), the provider and breach in the note; for a personal mailbox held and the secret discarded |
| `*RELATED` and `*_PUB` emails | Employees, Generic business emails or held, like any email |
Not imported on purpose: personal details from breach data (IP addresses, phones, addresses, names, birth dates, cities, zip codes and locations; a warning row counts them). Cleartext passwords and hashes never land in the profile.
## gowitness (JSONL or SQLite)
The v3 JSON lines, or the database (`gowitness.sqlite3`, v3 `results` or v2 `urls` table, opened read only). Screenshots need the report folder, see [Screenshots as evidence](#screenshots-as-evidence).
| gowitness | Profile |
|---|---|
| host of `final_url` (else `url`), `network` `remote_ip` | Hosts record with the address and Hostnames |
| port and scheme of the URL, the `Server` header | Ports and services: port, open, service `http` or `https`, product |
| `title` and the base URL | Applications and APIs: Application name `Title (base URL)`, Application type Website, Hosting host (linked) |
| the URL | Applications and APIs > URLs (at most 50) |
| `technologies` and the server | Applications and APIs > Technology stack (at most 50) |
| `response_code`, `Server` | Applications and APIs > Additional fields "HTTP status" (`200 <url>`) and "Server" |
| `file_name` | The screenshot, attached as sealed evidence |
Not imported: rows with `failed` true, the other headers, cookies, console and network logs, TLS details, the perception hash and the HTML.
## aquatone (`aquatone_session.json`)
| aquatone | Profile |
|---|---|
| `pages` `url` and `addrs` | Hosts record; port and scheme in Ports and services (open, product from the `Server` header) |
| `pageTitle` and the base URL | Applications and APIs: Application name, Application type Website, URLs, Hosting host |
| `tags` text | Applications and APIs > Technology stack |
| `status` (`200 OK`), `Server` | Additional fields "HTTP status" and "Server" |
| `screenshotPath` (unless `hasScreenshot` is false) | The screenshot, attached as sealed evidence |
Not imported: the other headers, the HTML bodies, notes and the page clusters.
## EyeWitness (HTML report)
`report.html` of the EyeWitness output. From a report folder LOYA also reads `report_page2.html` and the next pages (at most 50).
| EyeWitness | Profile |
|---|---|
| the first `http` or `https` link of each table row | Hosts record; port and scheme in Ports and services (open, product from Server) |
| `Resolved to:` | Hosts > IPv4 or IPv6 addresses |
| `Page Title:` and the base URL | Applications and APIs: Application name, Application type Website, URLs, Hosting host |
| `Response Code:`, `Server:` | Additional fields "HTTP status" and "Server" |
| the local `img` of the row | The screenshot, attached as sealed evidence |
Not imported: the other headers, the page source, the categories and the default credential hints.
## Screenshots as evidence
- gowitness, aquatone and EyeWitness keep their screenshots next to the report. Click **Choose report folder...** on the Scan output screen, or choose the folder in the Tools card import. With a folder and no file or text, LOYA finds the report itself: `aquatone_session.json`, `gowitness.jsonl`, `gowitness.json`, `gowitness.sqlite3`, `gowitness.db`, `report.html`, else the first `.jsonl` file (gowitness). A file or text you load also uses the chosen folder for its screenshots.
- A screenshot is looked for inside the folder only: the path as written, then its file name in the folder or in a `screenshots` or `screens` subfolder. Links, junctions, paths outside the folder, files over 8 MB and files that are not PNG or JPEG are skipped with a warning row.
- The preview takes the SHA-256 of each file. On import each file is read again, checked against that hash and saved as an image evidence item titled `<format>: <url>`, sealed with its SHA-256; a file that changed is skipped. The list waits 30 minutes; after that, load the report again.
- Without a folder the hosts and applications are still imported, and a warning row says "Choose the report folder to attach the screenshots".
- These are not OSINT imports: they need no authorization and go to one profile per host or into one profile.
## Active Directory, cloud, mobile, wireless and HAR imports
Records, Loot and evidence from the formats below (BloodHound to HAR) are written only with **Into this profile**; **One profile per host** takes the hosts and ports only. Loot entries are saved when the import is applied, with the import id, but **Undo this import** does not remove them: delete them in Targets > Data (Loot) by hand.
- Binary files (a BloodHound zip, a `.kirbi` ticket, a `.ccache` file or a keytab) are recognized by their first bytes and read as they are. Any other binary file is refused.
## BloodHound (SharpHound or bloodhound-python, zip or JSON)
| BloodHound | Profile |
|---|---|
| users | AD users: Account (`name`), Logon name, Display name, Domain, Object SID, Enabled, Admin count set, Has a service principal name, Service principal names, Kerberos pre-authentication not required, Unconstrained delegation, Password last set, Last logon, Primary group |
| groups | AD groups: Group, Domain, Object SID, High value (else admin count), Members and their count |
| computers | AD computers: Computer, Domain, Object SID, Operating system, Enabled, Unconstrained delegation, LAPS, Local admins, Sessions (also privileged and registry sessions) |
| domains | AD domains: Domain, Domain SID, Functional level |
| `Aces` on any object | Rights held by others: GenericAll, GenericWrite, WriteDacl, WriteOwner, Owns, ForceChangePassword, AddMember, AllExtendedRights and DCSync (GetChanges with GetChangesAll), as `<right>: <principal>` |
| every domain name with a dot | Identity and authentication > Active Directory domains (FQDN), and Directory services Active Directory |
- Records match by Object SID (Domain SID for domains), else by name. SIDs in links are shown by name when the collection names them.
- The AD records feed the host graph: membership and primary group give "member of" links, local admins give "admin to", sessions give "has session" and Rights held by others give "controls" links named after the right.
- A zip is read in memory. Files that are not JSON, names that point outside the zip and object types LOYA does not read are warning rows.
- Not imported: GPOs, OUs, containers, certificate templates and CAs, issuance policies and Azure objects (one warning row per type).
## Metasploit (`db_export` XML)
| Metasploit | Profile |
|---|---|
| `host` address and name | Hosts record (down or dead hosts are marked down) |
| `os-name`, `os-flavor`, `os-sp` | Hosts > Operating system |
| `mac` | Hosts > MAC addresses |
| `services/service` | Ports and services: port, protocol (tcp by default), state (open by default), name, info |
| host `comments` or `info` and `notes/note` (type and data) | Hosts > Notes (notes stored as Ruby marshal data are skipped) |
| `vulns/vuln` name, info, refs | Findings (Informational): title, Business impact, CVE ids from the refs, other refs as the source |
| `creds/cred` and `credentials/credential` | Loot: user (with the realm as `REALM\user`), the secret, kind password, hash or key from the private type, "seen on" host and service |
| `loots/loot` | Loot (kind other): name, type, host, info and the path; the loot file itself is not imported |
- Secrets longer than 4096 characters are dropped and the user is kept.
## Kerberos tickets and keytabs (`.kirbi`, `.ccache`, keytab, Rubeus base64)
| Kerberos | Profile |
|---|---|
| each ticket or key | Kerberos tickets record: Ticket (`<client> to <service>`), Client, Service, Realm, Type (TGT, Service ticket or Keytab key), Encryption type, Valid from, Valid until, Expires at, Renew until, Key version, Imported from |
| the same ticket | One Loot entry (kind other) with the names, encryption type, end time and key version, and no secret |
- Read: `.kirbi` (KRB-CRED), ccache versions 3 and 4, keytab versions 1 and 2, and Rubeus output (`base64(ticket.kirbi):` blocks or one bare `doI...` block).
- Metadata only. LOYA never keeps the ticket, session key or keytab key bytes; the Loot note says so.
- Valid until feeds the expiry alerts (30, 7 and 1 days before), like certificates and domains.
## Prowler (OCSF JSON)
| Prowler | Profile |
|---|---|
| every `resources` entry | Cloud and SaaS record: Resource name, Resource identifier (`uid`), Cloud provider, Tenant ID (account uid or name), Regions, Service type (Storage, Database, Managed identity, Compute, Collaboration or Other) |
| each failed check (`status_code` FAIL) | Findings: title from `finding_info.title`, Severity, Finding category Configuration, Business impact (description and status detail, then `Source:` with up to 5 references), Corrective action (`remediation.desc`), Affected cloud resources (linked) |
- Passed checks add their resources only.
## ScoutSuite (`scoutsuite_results` `.js` or JSON)
| ScoutSuite | Profile |
|---|---|
| `provider_code` and `account_id` | Cloud provider and Tenant ID of every resource |
| each flagged item path | Cloud and SaaS record for the nearest object with an `arn`, `id` or `name`, with its region |
| each rule with flagged items | Findings: title (rule description), Severity (danger High, warning Medium, info Informational), Business impact (rationale and "N of M items flagged in <service>", `Source:` rule id), Corrective action, Affected cloud resources |
- Load the `scoutsuite_results_*.js` file from the report folder; the `scoutsuite_results =` prefix is removed.
## MobSF (JSON report)
| MobSF | Profile |
|---|---|
| `app_name` (else `file_name`), `package_name` or `bundle_id` | Applications and APIs: Application name, Package or bundle id, Application type Mobile app, Mobile platform (iOS for a bundle id only, else Android) |
| `version_name`, `app_version` or `version` | Product version |
| `permissions` | Mobile permissions, with their status |
| min and target SDK, minimum OS, security score, SHA-256 and MD5 | Additional fields |
| `appsec` high, warning, info and hotspot items | Findings linked to the app (Affected applications); without `appsec`, the manifest, code and certificate analysis findings with their CWE, OWASP Mobile and MASVS references |
- Not imported: the values of `secrets`. A warning row counts them; check them in the MobSF report.
## airodump-ng (CSV)
| airodump-ng | Profile |
|---|---|
| ESSID | Wireless: Wireless network name and SSID; a hidden or empty ESSID gives "Hidden network (<BSSID>)" with Hidden SSID Yes |
| BSSID | BSSIDs |
| Privacy, Cipher, Authentication | Encryption details and Authentication (Open, WEP, WPA2-PSK, WPA2-Enterprise, WPA3-SAE, WPA3-Enterprise or Other) |
| channel | Channels and Frequency bands (2.4 GHz, 5 GHz, 6 GHz) |
| station rows | Client MACs of the network the station is associated with |
- Networks match by SSID, a hidden one by BSSID.
## Kismet (netxml or device JSON)
| Kismet | Profile |
|---|---|
| `wireless-network` (netxml) or access point devices (JSON) | Wireless record: SSID, BSSIDs, encryption, channel and frequency, Hidden SSID (cloaked), as for airodump-ng |
| `wireless-client` or associated clients | Client MACs |
| a WPA handshake or a PMKID in the device JSON | Loot entry (kind other) "WPA handshake for <network>" with no secret: only the metadata. Keep the capture file with your evidence |
## HAR (browser or proxy export)
| HAR | Profile |
|---|---|
| host of each request URL | Hosts record, port and scheme in Ports and services |
| base URL | Applications and APIs: URLs, HTTP status |
| method and path of each request | Applications and APIs > API endpoints, as `METHOD /path (status)`; numbers, UUIDs and long ids in a path become `{id}`, images, styles, scripts, fonts and media are left out |
| the first 500 requests | One text evidence item each, titled `METHOD URL (status)`, with the request and response lines, headers and text bodies, tagged `har` |
- Masked before anything is shown or saved: `Cookie` and `Set-Cookie` values, `Authorization` and `Proxy-Authorization` (the scheme stays), user and password in the URL, and every header, query parameter, form field and JSON key whose name reads like a secret (the app's secret key list plus auth, csrf, xsrf, jwt, signature, sid, sig, code, saml, ticket, nonce and assertion). The evidence text then goes through the usual secret redaction, and the redacted count is kept on the item.
- Binary and base64 bodies are replaced by a line that gives their type and size.
- The evidence is saved when the import is applied, under the project you choose, and the audit log records how many were saved. **Undo this import** does not remove evidence items.
- Requests without an http or https URL are skipped with a warning row.
## API inventory
- HAR fills Applications and APIs > API endpoints as above.
- ffuf, httpx, Burp Suite and OWASP ZAP imports into one profile fill API endpoints too, from the URLs of each application (`GET` for ffuf and httpx, no method for Burp and ZAP), with the HTTP status when the tool gave one. An application that already has endpoints in the import is left as it is.
- At most 1000 endpoints per application. Findings are not linked to single endpoints yet.
## Lists (List or CSV)
| What the list holds | Profile field |
|---|---|
| IPv4 addresses | Network > IPv4 addresses (`network.ipv4_addresses`) |
| IPv6 addresses | Network > IPv6 addresses |
| CIDR ranges | Network > IPv4 ranges (CIDR) or IPv6 ranges (CIDR) |
| Host names | Network > Hostnames |
| Subdomains | Network > Subdomains (wildcards are warnings) |
| Domains | Online presence > Company domains (wildcards are warnings) |
| URLs | Online presence > Official websites |
| Email addresses | Company > Generic business emails |
- One value per line, or separated by `,` or `;`. A `.csv` file uses its first column.
- Every value is checked by the field type; a bad one is an invalid row in the preview.
## Employees CSV
Header row `full_name, work_email, job_title, department, phone` (without a header these five columns in this order).
| Column | Profile |
|---|---|
| `full_name` | Employees > Full name |
| `work_email` (or `email`) | Employees > Work emails |
| `job_title` | Employees > Job title |
| `phone` | Employees > Work phone numbers |
| `department` | Departments record (matched by name or created), linked from Employees > Department |
## Records from any CSV (column mapping)
List or CSV > **Records (CSV with a header row)**.
- Choose the section (any section that holds records), then map each column to a field of that section. Columns you do not map are ignored.
- At least one column must map to the section's title field or one of its match fields, so each row names its record. Each field takes one column, and all columns go to one section.
- List fields split a cell on `;` or a new line. A link to another record (for example Employees > Department) takes the title of that record and matches it.
- Rows without a value in the title or match fields are skipped. Formulas are read as text, never evaluated.
## Secrets are never imported
- No importer writes a password, hash, token, key or cookie into a profile. Credentials belong in Loot (Targets > Data), which feeds `{Username}`, `{Password}`, `{Hash}`, `{NT_Hash}` and `{Token}` at run time. recon-ng, SpiderFoot and h8mail credentials go to Loot by themselves (see [OSINT imports](#osint-imports)).
- That is why the script output of nmap (other than `ssl-cert`, `smb-os-discovery`, `vulners` and `ssl-enum-ciphers`), nuclei extracted results, httpx bodies and headers, ffuf responses, holehe recovery hints, maigret `ids`, h8mail personal breach fields, Nessus `plugin_output`, Burp requests and responses, and ZAP evidence and attack strings are dropped, and finding texts from scanners are scrubbed of keys, auth headers and secret pairs.
- Metasploit credentials go to Loot with their secrets. Kerberos tickets and keys, Kismet handshakes and Metasploit loot files go to Loot as metadata only, with no secret. MobSF hardcoded secrets are never imported, and HAR evidence is masked (see [HAR](#har-browser-or-proxy-export)).
- Credential tools (secretsdump, NetExec, hashcat potfile, Responder, kerbrute) have no parser yet. Add their results to Loot by hand.
- Work contact data only: personal mailboxes, accounts on non-work platforms, GPS positions and addresses are held for review and only enter the profile when you keep them with a reason.
## Adding a format
See [DEVELOPMENT.md](DEVELOPMENT.md#add-an-importer). Keep this page in step with the code: one table per tool and a "Not imported" line.
