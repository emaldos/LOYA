# Third-party notices

LOYA NG itself is under the [LOYA NG Community License](LICENSE). The parts below come from others and keep their own licenses. Keep this file and the license files it names with any copy that includes them.

## Bundled with LOYA NG

| Part | Where | License |
|---|---|---|
| MITRE ATT&CK data | `Assets/attack/` | ATT&CK terms of use, see [Assets/attack/LICENSE.txt](Assets/attack/LICENSE.txt) |
| CVSS v4.0 lookup data from the FIRST reference calculator | `Assets/cvss/`, `UI/js/pages/reporting_cvss4_data.js` | BSD 2-Clause, see [Assets/cvss/LICENSE.txt](Assets/cvss/LICENSE.txt) |
| Report fonts: subsets of Lato 2.0, Noto Sans, Noto Serif and DejaVu Sans Mono, renamed as their licenses require | `Assets/fonts/` | SIL Open Font License 1.1 and the DejaVu and Bitstream Vera license, see [Assets/fonts/LICENSE.txt](Assets/fonts/LICENSE.txt) |
| xterm.js and its fit, search, unicode11 and web-links addons | `UI/vendor/xterm/` | MIT, see the `LICENSE-*.txt` files and [VENDOR.md](UI/vendor/xterm/VENDOR.md) in that folder |
| Leaked password filter: a Bloom filter of SHA-256 digests of the 1 million most common entries of the public rockyou wordlist. It holds no readable passwords and the list itself is not shipped | `Assets/wordlists/` | Derived from the public rockyou wordlist, built with `tools/build_password_filter.py` |
| Icons from Lucide (some changed), the base of most icons in the app | `Assets/icons/` | ISC (Lucide) and MIT (Feather), see [Assets/icons/LICENSE-lucide.txt](Assets/icons/LICENSE-lucide.txt) |

## CVE index in the release package

Each release zip carries a CVE index (`Assets/cve/cve-index.sqlite.xz`) built by `tools/build_cve_index.py` from these public sources:

- **CVE List** from the CVE Program (github.com/CVEProject/cvelistV5). Copyright (c) 1999-2026, The MITRE Corporation. CVE and the CVE logo are registered trademarks of The MITRE Corporation. The CVE Program terms of use allow you to reproduce, prepare derivative works of, display, sublicense and distribute CVE records, provided that this copyright designation and the terms of use (cve.org/Legal/TermsOfUse) come with every copy.
- **National Vulnerability Database** (nvd.nist.gov) for CVSS scores and other NVD data. This product uses the NVD API but is not endorsed or certified by the NVD.
- **CISA Known Exploited Vulnerabilities catalog** (cisa.gov/known-exploited-vulnerabilities-catalog), a work of the United States government.

The index is a convenience copy. Check the official sources before you rely on an entry.

## Installed separately

Python packages (for example pywebview, cryptography, sqlcipher3 and mcp) are installed from PyPI when LOYA NG first starts. They are not part of this repository or the release zip, and each keeps its own license. The full list with versions is in [Docs/SBOM.json](Docs/SBOM.json).

## Made for LOYA NG

The LOYA NG logo and the icons drawn for this project (for example the Tools wrench, the cluster layers and the owned crown) are covered by the LOYA NG Community License.
