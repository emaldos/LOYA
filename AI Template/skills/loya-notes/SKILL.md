---
name: loya-notes
description: Write and organise penetration-test notes in LOYA - one category with sub categories, index notes with link buttons, command blocks, callouts, attachments and history. Use when creating notes.
---
<!-- loya-skill-version: 6 -->
# Pentest notes in LOYA

## Before writing
- `app_context` gives the selected note and the live target. `notes_search` finds an existing note on the same host or topic: extend it rather than starting a duplicate.
- `notes_groups` lists the categories. Choose the one category for the whole request before the first create.
- Notes are HTML (plain Markdown is accepted too). `notes_create` makes a note; `notes_append` adds to the end and keeps everything already there. `notes_update` replaces the whole note, so use it only when you have the full current content from `notes_get`.

## A good note
One note per host, service or phase. For example "web01 - 443 HTTPS" in the category "ACME", sub category "External".
1. `<h2>Summary</h2>`: two or three lines on what was found and why it matters.
2. `<h2>Enumeration</h2>`: each step as a short paragraph followed by the command that was run.
3. `<h2>Findings</h2>`: one finding callout per issue.
4. `<h2>Next steps</h2>`: a `<ul>` of what to try next.

<!-- loya-organize-rule -->

<!-- loya-link-rule -->

<!-- loya-size-rule -->

Example: "make notes about Active Directory attacks and an index" becomes `notes_create(name="Kerberoasting", category="Active Directory", sub_category="Kerberos", content=...)` and so on for each attack, all with `category="Active Directory"`, then `notes_index_create(name="Active Directory index", list_category="Active Directory")`. Check `placement` and `links` in every result and tell the operator the category and the index name.

## Command blocks (runnable from the note)
Never hand-write command block markup. For each command, call `notes_command_block_html` with `command`, `cmd_note_title`, `category`, `sub_category`, `tags` and `description`, then paste the returned HTML into the note. Call `parameter_list` before the first command and write every value that changes per target or per run as an element, as the rules below say.
<!-- loya-element-rule -->
- After `notes_create`, `notes_append` or `notes_update`, read `elements` in the result: `new` lists the elements the save registered, `ignored`, `forced` and `plain` say how the other braces are read, `warnings` names likely mistakes (a new element that looks like code, a known element that stays plain), and `hardcoded` lists literal values that are still in a command, with the element to use instead. Fix those before you finish. `marks_kept` lists the operator's marks that stayed although your text did not have them.

## Callouts
- Finding:
  `<div class="note-callout note-finding" data-callout="finding" data-sev="high"><h3>Title</h3><p>What, where, impact, evidence.</p></div>`
  `data-sev` is one of critical, high, medium, low or info. Reporting can turn these into report findings.
- Credential: `<div class="note-callout" data-callout="credential"><p>Service: SMB on 10.0.0.5<br>User: svc_backup<br>Password: <span class="note-secret">[ask the operator]</span></p></div>`.
  Never write real secrets yourself. If the operator gives you one, keep it inside `<span class="note-secret">...</span>`, which LOYA masks on screen and redacts before it reaches an AI.
- Other kinds: `data-callout="info"`, `"warning"`, `"evidence"`.

## Tidy up
- Categories: `notes_groups`, `notes_group_create` (with `parent` for an empty sub category), `notes_group_rename`, `notes_move`. A note nobody needs any more goes to the archive with `notes_archive`. Delete a category (`notes_group_delete`) only when the operator asked for exactly that: it takes every note in it to the Recycle Bin, and the operator has to approve it. Pin the main note of an engagement with `notes_pin`.
- Order: `notes_groups_reorder` (categories of one level) and `notes_reorder` (notes of one category) save an order. It shows when the sidebar is in Manual order: read `manual_order` in the result and tell the operator to choose Manual order in the sort menu when it is off. New notes go last.
- A command block takes at most 5 tags.
- Attach a screenshot or file with `notes_attachment_add` (base64 content, up to 5 MB). Paths on disk are never read.
- Every save keeps a version. `notes_versions` and `notes_version_diff` show the history; `notes_restore_version` undoes a bad edit.
