---
name: loya-reporting
description: Build or extend a penetration-test report in LOYA - project reports, sections, findings with CVSS/CWE/CVE, evidence, remediation, versions and schedule - using the CVE, Findings Library, profile and project tools. Use when asked to write, fill or review a report.
---
<!-- loya-skill-version: 5 -->
# Reports in LOYA

## Find or create the report
- `app_context` shows the open report, the open project and the project of the active terminal tab. Otherwise use `reports_list`.
- New report: `report_templates_list`, then `reports_create(title, template_id, client)`.
- New report for a project: `reports_create(title, template_id, project_id)` links it to the project and uses the project's workspace. Pass the target ids of the profiles in scope (from `project_overview` or `targets_list`) to link them as the report's scope, and `fill_from` with one of those ids to fill the report details (client, scope, dates) from that profile and the project, like Fill from profile in the app. One call does all of it.
- Before large edits, call `report_version_create(report_id, "before AI edit")`. A bad edit can then be undone with `report_version_restore`.

## Placeholders
Template and section text can hold placeholders that LOYA fills when the report is shown or exported: `{{client}}` and the other report details, `{{project.name}}`, `{{project.client}}`, `{{project.code}}`, `{{project.start_date}}`, `{{project.end_date}}` from the report's project, and `{{profile.<section>.<field>}}` such as `{{profile.company.company_name}}` or `{{profile.scope.authorization_reference}}` from the profile the report was filled from. Write them as they are; do not replace them with values yourself.
## Findings
Fill each finding with:
- `title`
- `severity`, or better a `cvss_vector` (CVSS:3.1/... or CVSS:4.0/...): LOYA computes the score and the severity
- `attack`: ATT&CK technique ids such as `T1110.003`, when the finding shows that technique
- `cwe`, and `owasp` where relevant
- `description`, `impact`, `steps` (to reproduce) and `remediation`, written as short HTML paragraphs or lists
- `affected` hosts/URLs and `references` (https URLs)

Ways to start a finding, best first:
1. **From a CVE:** `cve_lookup` or `cve_search` to confirm the id, then `findings_add_from_cve(report_id, cve_id)`. It fills CVSS, CWE, description, remediation and references from LOYA's CVE data. Then use `findings_update` to make `affected`, `impact` and `steps` specific to this engagement.
2. **From the Findings Library:** `findings_library_search`, then `findings_add_from_library`.
3. **From scratch:** `findings_add`.

To reuse a good write-up later, save it with `findings_library_add`.
- Findings already recorded on a profile (the profile's findings section, read with `profile_get`) can be brought in by the operator with Import findings from profiles on the Reporting page. Over MCP, add each one with `findings_add` and say which profile it came from; do not add the same finding twice.

Rules:
- `cve_lookup` also returns the EPSS score and whether the CVE is in CISA KEV: use them to order the findings, not to change the CVSS vector.
- Link the hosts in scope with `report_target_link`, and say which ones a finding affects with `finding_targets_set`.
- Do not invent CVEs, versions, CVSS metrics or techniques. If the evidence does not show it, say so in the finding.
- Keep the CVE's CVSS vector unless you have evidence that the environment changes it. If it does, explain why in `impact`.
- Status: `open`, `retest`, `fixed` or `accepted`.

## Evidence
- Command output: `report_evidence_add_text(content, title, command, project_id)`. Write the command as it was sent: no `{!word}` or `{=Name}` marks in evidence, findings or sections. `sent` of `command_elements` is that text.
- Screenshots: `report_evidence_add_image(name, data_base64, title, project_id)`.
- Pass `project_id` when the work belongs to a project, so the evidence shows on the project's timeline. Output captured by the operator in a bound terminal tab carries the project already.
- `evidence_list` / `evidence_get` find what is already captured from the terminal. Reference an evidence item from the finding's steps rather than pasting long output. Secrets are redacted by the evidence store.

## OSINT in a report
- The operator adds the External footprint section and starts findings from OSINT entities in the app. Personal data in a report is masked by default; never write a real personal value you were given masked or pseudonymized, and never ask for it.

## Narrative sections
`reports_get` lists the sections. Fill `executive_summary`, `scope`, `methodology` and `conclusion` with `report_section_update`, based on the findings. Add custom ones with `report_section_add`. Write for the client: plain language in the summary, technical detail in the findings.

## Schedule and delivery
- `report_schedule_get` / `report_schedule_set` handle milestones (kickoff, testing window, draft, final). `reports_deadlines` lists upcoming dates across all reports.
- `report_export(report_id, "markdown")` returns the whole report as text, for a final read-through. Files (PDF/DOCX) are exported by the operator from the Reporting page.
- Evidence integrity: `evidence_manifest_preview(report_id)` lists the evidence a signed manifest would cover (withheld items are only counted), `evidence_manifest_list` the manifests already signed, `evidence_manifest_verify` whether the evidence still matches one. Signing and export, the findings board, merging duplicates and the client status file are the operator's.
