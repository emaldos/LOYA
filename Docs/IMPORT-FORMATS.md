# Import formats
Which output of which tool LOYA NG reads, and where each value lands in a profile. Field names are the labels of the profile form, with the catalog path in brackets. The code is `Cores/Services/scan_import.py` (detection, nmap text, masscan, nuclei, ffuf and the batch), `Cores/Services/profiles/importers/nmap_xml.py`, `importers/recon.py` (the web and OSINT tools), `importers/csv_records.py` and `profiles/list_import.py`. `profiles/ingest.py` applies every batch to one profile; its rules are in [SUBSYSTEMS.md](SUBSYSTEMS.md#target-profiles).
## Where you import
- Targets > Profiles > **Import** > **Scan output** (or a profile's menu > **Import scan into this profile**): every tool on this page except the lists. **Detect automatically** reads the output and picks the tool; the Format list picks it by hand.
- Two destinations. **One profile per host** (from the toolbar, the 2.0.1 behaviour) matches existing profiles by IP, then host name, and fills elements only. **Into this profile** puts the whole file into one profile as records, fields and ports. theHarvester, crt.sh and holehe go into one profile only.
- Targets > Profiles > **Import** > **List or CSV**: plain lists, the employees CSV and records from any CSV.
- Every import shows a preview first (new, updated, duplicate, stale, invalid and warning rows) and writes nothing until you apply it. Each applied import is logged in the profile (`imports`, newest 200).
- Values keep their source: the tool name (`nmap`, `masscan`, `nuclei`, `ffuf`, `httpx`, `subfinder`, `amass`, `assetfinder`, `dnsx`, `naabu`, `theharvester`, `crtsh`, `holehe`) or `list_import`.
## Limits
| What | Limit |
|---|---|
| Scan file | 8 MB, UTF-8 (bad bytes are replaced) |
| Hosts per file | 5000 |
| Ports per file | 50000 |
| Names per host | 50 (nmap XML reads at most 500 per host before that) |
| Findings | 20000 per file, 500 per host |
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
Not imported on purpose: the output of every other NSE script (it can hold credentials, tokens or page bodies), the NetBIOS domain and forest names of smb-os-discovery, traceroute, timing and the OS fingerprint text.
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
- That is why the script output of nmap (other than `ssl-cert` and `smb-os-discovery`), nuclei extracted results, httpx bodies and headers, ffuf responses and holehe recovery hints are dropped.
- Work contact data only: theHarvester and holehe keep work addresses and leave personal mailboxes out.
## Adding a format
See [DEVELOPMENT.md](DEVELOPMENT.md#add-an-importer). Keep this page in step with the code: one table per tool and a "Not imported" line.
