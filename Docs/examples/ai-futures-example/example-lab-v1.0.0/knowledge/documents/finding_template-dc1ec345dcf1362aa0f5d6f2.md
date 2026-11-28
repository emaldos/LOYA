---
id: "finding_template:dc1ec345dcf1362aa0f5d6f2"
record_type: "finding_template"
title: "Example SMB signing not required"
path: "knowledge/documents/finding_template-dc1ec345dcf1362aa0f5d6f2.md"
category_path: ["Network"]
tags: ["smb"]
content_hash: "sha256:5e6564e4f692669dc1f5e66fb257542a0ad16adf485a34e12732eb10b7c0223c"
source_key: "db:FindingLibrary"
token_estimate: 80 # estimated
---
# Example SMB signing not required

## Description

SMB message signing is enabled but not required.

## Impact

NTLM relay against the host becomes possible.

## Remediation

Set the policy that requires SMB signing.

## References

- [CWE-294](https://cwe.mitre.org/data/definitions/294.html) (cwe)
- owasp: A07:2021
