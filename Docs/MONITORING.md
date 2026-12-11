# Monitoring user guide
LOYA NG can watch a target between test days: a chain diagram runs on a schedule, compares its result with the last run, and tells you what changed. Everything runs on your machine while LOYA is open and unlocked; nothing leaves it unless you add an alert channel. The code is described in [SUBSYSTEMS.md](SUBSYSTEMS.md#monitoring).
## Turn it on
1. Settings > Extensions > **Scheduled runs**: switch scheduled runs on (off by default).
2. Open a chain diagram (Chains, or start from a demo below) and add a **Schedule trigger** node next to Start.
3. Save the diagram, then **New schedule** in the trigger's inspector. Pick the timetable (once, every 15 minutes to 7 days, daily or weekly), the profiles (up to 50) and approve the plan.
## Schedule trigger
- An entry node without an input. A diagram may have several, each with its own schedules; Start stays the entry for runs you start by hand.
- The schedule stores which trigger it starts from. The approval covers the whole saved diagram, the profiles, the element names and that trigger, so any saved change to the diagram needs a new approval before the next run. An approval lasts 30 days and a reminder comes 3 days before it expires.
- A run skipped because it needs approval, or because the trigger is gone, disables the schedule and says why.
- Deleting a trigger asks first: **Delete the trigger only**, **Delete it and N schedules** or **Keep it**. Schedules left without their trigger are listed after the save.
- A run outside the project's test window waits for the next window. Scheduled runs never override the scope guard.
## Compare / Diff
- The **Diff** node compares a value with the result of its own last real run (per chain, node and target), or with a second value you give it.
- Ports: `changed`, `same` and `first` (no baseline yet, or the node settings changed since the baseline was kept).
- Compare by **lines**, **items** (lists, optionally matched by a key field so a change inside an item counts as changed), **fields** (objects) or **entities** (the output of Parse scan). Auto picks fields for objects, items for lists and lines for text. Options: ignore case and trim.
- Entity summaries read like "3 new subdomains, 1 removed port", or "No changes".
- Only real runs of a saved chain keep a baseline; dry runs never touch it. The baseline is redacted like run logs and scrubbed of known secrets, at most 2 MB. **Forget baseline** in the inspector starts over.
- **Parse scan** reads all 41 import formats, so a Diff can watch nmap ports, subdomains, certificates or OSINT entities.
- **Add to profile** writes parsed OSINT or tool output into a profile. Review mode (the default) lands everything unchecked and holds personal items; apply mode follows the OSINT review setting. It needs encryption at rest and an OSINT authorization ([OSINT.md](OSINT.md)), drops credentials with a warning, and an apply mode node makes its schedule risky: you type the schedule's name to approve it.
## Step mode
**Start step by step** on a manual run pauses before each node and shows the previous output (redacted), the last 4000 characters of stdout and stderr and the variables. **Step** runs the next node, **Continue** runs to the end, **Run to "node"** runs until that node. Approval nodes still wait for you. Scheduled, AI and sub-chain runs never pause.
## Demos
Chains > New chain > Start from a demo copies a demo into your chains, unreviewed.
| Demo | What it watches |
|---|---|
| Nightly port watch | nmap XML of the target, Diff of the ports keyed on `port`, a notification and a note only when ports change |
| Subdomain watch | subfinder, dedupe, Diff of the names ignoring case, a note with new and gone names |
| Web header watch | an HTTP HEAD request, keeps Server, X-Powered-By, X-AspNet-Version, Via and X-Generator, Diff by fields, logs changes |
| OSINT domain watch | subfinder, Parse scan, an entity Diff, Add to profile in review mode, a notification |
## What changed
- One feed of changes from four sources: OSINT history (with encryption at rest), Diff nodes of real chain runs, scheduled run logs (port lines and entity counts) and profile ports (added, status changed, stale). An added port or a leak is high; removed items are low. Port rows found by several sources show once.
- Where: the **Changes** tab of a project, the **What changed** dialog for the whole workspace, and the **What changed** Dashboard card (last 7 days, 6 rows). Filters by profile, source, kind, severity and dates.
- Personal values are masked in the feed. The feed is built when you open it from the run history (300 runs) and the schedule logs (200 rows per schedule); it has no store of its own.
- The AI reads it with `monitor_changes` (Projects > Read).
## Expiry alerts
- Certificates (Valid until) and domains (Expiry date) of every profile raise a notification 30, 7 and 1 days before they expire, once per date and channel. Archived profiles, masked values and past dates are skipped.
- Schedule approvals raise a notification 3 days before they expire.
- OSINT data raises a notification 7 days before and on its retention date when a project's profiles still hold personal data.
## Alert channels
Settings > Extensions > **Channels** sends scheduled run results to your own phone or chat server. Up to 10 channels.
- **Types.** ntfy (server and topic, optional access token), Gotify (server and app token) and Matrix (server, room ID and access token).
- **Off by default.** A new channel is saved switched off; turn **Enabled** on to send. **Send test message** sends "LOYA NG test message".
- **Events.** A scheduled run finished; a scheduled run failed or did not run; a scheduled run found changes (Diff node or rescan). App alerts is listed but nothing sends it yet. Missed runs and runs that wait for approval send nothing.
- **Detail level.** **Minimal** (the default) sends the state and the counts only. **Names** adds the schedule name and up to 10 profile names. Hosts, values, findings and personal data are never sent.
- **Tokens** stay in the OS keyring ("LOYA NG - Notify channels"), else the encrypted database, else memory for the session. Deleting a channel removes its token.
- **Network.** Messages go only to the server you type. A plain `http://` address shows a warning (allowed for a loopback server without one), **Verify the TLS certificate** is on by default and turning it off is logged. Cloud metadata, link local, multicast and reserved addresses are refused and redirects are not followed. Messages wait in a queue of 100, are retried once after 3 seconds and time out after 10 seconds.
- **Privacy.** The server you choose sees the time, the event and the counts (and the names with **Names**). A public ntfy topic can be read by anyone who guesses it: use your own server or a long random topic, and an access token.
- Adding, changing, enabling, testing and removing a channel is logged in the audit log.
