# Security policy

## Supported versions

Only the latest release gets security fixes. Update with Settings > Update, or follow the manual step in the release notes when an update cannot install itself.

| Version | Supported |
|---|---|
| 3.0.x | Yes |
| 2.0.x and older | No, update to 3.0 |

## Reporting a vulnerability

Please report security problems privately, not in a public issue:

1. Open the **Security** tab of this repository.
2. Click **Report a vulnerability** and describe the problem.

Include the LOYA NG version (title bar badge or `python RunLOYA.py --version`), Windows or Linux, steps to reproduce, and what an attacker gains. Leave out real client data: use demo or made-up values.

You get an answer within 7 days. When a fix ships, the release notes credit you unless you ask not to be named.

## In scope

- Encryption at rest, the PIN, app lock and backups (`.loyabak`)
- The update path: signed packages, signature checks, package validation
- The local MCP server, AI roles and anything that lets an AI client do more than its role allows
- Team chat: TLS, pairing, the end to end layer, shares and file transfers
- Imports of untrusted files (scan results, profiles, projects, reports)
- Injection in the UI (notes, reports, chat) and the terminal

## Out of scope

- Attacks that need someone already logged in as you on your computer
- Running LOYA NG with encryption off and then reading its `Data` folder
- Problems in third party tools that LOYA NG only starts, such as Kali tools or AI command line clients

How LOYA NG protects data is described in [Docs/SECURITY-AUDIT.md](Docs/SECURITY-AUDIT.md).
