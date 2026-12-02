# Import formats
Which output of which tool LOYA NG reads, and where each value lands in a profile. Field names are the labels of the profile form, with the catalog path in brackets. The code is `Cores/Services/scan_import.py` (detection, nmap text, masscan, nuclei, ffuf and the batch), `Cores/Services/profiles/importers/nmap_xml.py`, `importers/recon.py` (the web and OSINT tools), `importers/csv_records.py`, `profiles/list_import.py` and the scanner parsers in `Cores/Services/parsers/` (Nessus, OpenVAS, Burp Suite, ZAP, nikto, testssl.sh, sslscan, gobuster, feroxbuster and the nmap NSE scripts `vulners` and `ssl-enum-ciphers`). `profiles/ingest.py` applies every batch to one profile; its rules are in [SUBSYSTEMS.md](SUBSYSTEMS.md#target-profiles).
## Where you import
- Targets > Profiles > **Import** > **Scan output** (or a profile's menu > **Import scan into this profile**): every tool on this page except the lists. **Detect automatically** reads the output and picks the tool; the Format list picks it by hand and groups the formats Recon, Vulnerability scanners, Web and TLS.
- A finished terminal job offers **Import output to profile** for nmap, masscan, nuclei, ffuf, httpx, subfinder, amass, assetfinder, dnsx, naabu and theHarvester. A tool with an integration (nmap today) has **Import output into a profile** on its Tools card. Both go through the same preview.
- Two destinations. **One profile per host** (from the toolbar, the 2.0.1 behaviour) matches existing profiles by IP, then host name, and fills elements only. **Into this profile** puts the whole file into one profile as records, fields and ports. theHarvester, crt.sh and holehe go into one profile only.
- Targets > Profiles > **Import** > **List or CSV**: plain lists, the employees CSV and records from any CSV.
- Every import shows a preview first (new, updated, duplicate, stale, invalid and warning rows) and writes nothing until you apply it. Each applied import is logged in the profile (`imports`, newest 200); its detail card shows what it added and still holds, and **Undo this import** takes that out again.
- Values keep their source: the tool name (`nmap`, `masscan`, `nuclei`, `ffuf`, `httpx`, `subfinder`, `amass`, `assetfinder`, `dnsx`, `naabu`, `theharvester`, `crtsh`, `holehe`, `nessus`, `openvas`, `burp`, `zap`, `nikto`, `testssl`, `sslscan`, `gobuster`, `feroxbuster`) or `list_import`.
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
## theHarvester JSON (`-f`)
| theHarvester | Profile |
|---|---|
| `emails`, work domains only | Employees record with Work emails (one record per address) |
| `hosts` (`name` or `name:ip`) | Network > Hostnames; with an IP also a Hosts record |
Not imported on purpose: addresses of personal mail providers (Gmail, Outlook, Yahoo, iCloud, Proton, GMX and the others in `recon.PERSONAL_MAIL_DOMAINS`), each listed as a warning row. Also left out: `ips` without a name, `asns`, `interesting_urls`, `linkedin_people`, `twitter_people`, `trello_urls`, `vhosts` and `shodan`.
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
Not imported: rows where `exists` is not true, rate limited rows, and the recovery emails and phone numbers holehe may print. A personal address is not added as an employee (warning row).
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
- No importer writes a password, hash, token, key or cookie into a profile. Credentials belong in Loot (Targets > Data), which feeds `{Username}`, `{Password}`, `{Hash}`, `{NT_Hash}` and `{Token}` at run time.
- That is why the script output of nmap (other than `ssl-cert`, `smb-os-discovery`, `vulners` and `ssl-enum-ciphers`), nuclei extracted results, httpx bodies and headers, ffuf responses, holehe recovery hints, Nessus `plugin_output`, Burp requests and responses, and ZAP evidence and attack strings are dropped, and finding texts from scanners are scrubbed of keys, auth headers and secret pairs.
- Credential tools (secretsdump, NetExec, hashcat potfile, Responder, kerbrute) have no parser yet. Add their results to Loot by hand.
- Work contact data only: theHarvester and holehe keep work addresses and leave personal mailboxes out.
## Adding a format
See [DEVELOPMENT.md](DEVELOPMENT.md#add-an-importer). Keep this page in step with the code: one table per tool and a "Not imported" line.
