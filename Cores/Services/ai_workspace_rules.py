from Cores.Services.notes_service import CMD_BLOCK_TAGS_MAX
ORGANIZE_MARKER="<!-- loya-organize-rule -->"
LINK_MARKER="<!-- loya-link-rule -->"
WORKSPACE_MARKER="<!-- loya-workspace-rule -->"
ORGANIZE_TITLE="Rules for where new content goes"
ORGANIZE_LINES=(
    "When the operator asks for several notes or commands on one subject, everything goes under ONE category, with sub categories below it. Never spread one request over several top level categories and never leave part of it without a category, unless the operator names separate categories.",
    "Choose the category once, before the first create. Look at notes_groups (notes) and commands_list (commands) and reuse the category that means the same (AD and Active Directory, Web and Web Apps, any upper or lower case). Only when none fits, use one short new name.",
    "Pass that same category on every create and put the part in sub_category: notes_create(category=\"Active Directory\", sub_category=\"Kerberos\"), commands_create(category=\"Active Directory\", sub_category=\"Kerberos\") and notes_command_block_html the same way. An index note goes into the category itself, without a sub_category.",
    "A note category with a sub category is stored as one group path, for example Active Directory/Kerberos.",
    "Read placement in the result of every create: where the item went, whether an existing category was reused, and scattered, which lists the top level categories when one batch is spread over several. Move what is out of place with notes_move or commands_update before you finish, and tell the operator where everything is.",
)
ORGANIZE_SHORT="Everything made for one request goes under ONE category with sub categories below it: pass the same category each time and the part in sub_category, reuse an existing category that means the same, and read placement in the result."
ORGANIZE_TEMPLATE="Put everything that belongs to one subject under ONE category, with sub categories below it: for a note write Group: Category/Sub Category, for a command write the same Category and a fitting Sub Category. Reuse an existing category that means the same before you make a new one."
LINK_TITLE="Rules for links between notes"
LINK_LINES=(
    "In the content of a note write [[Note name]], or [[Note name|text to show]]. LOYA turns it into a button that opens that note. [[id:12]] links by note id: use it for a name that holds square brackets or | and for names that differ only in upper and lower case.",
    "For an index note (a note with buttons to other notes) call notes_index_create with a category, a tag, a target or a list of notes. Its list is built again from that rule every time the note opens. notes_index_add puts such a list at the end of an existing note. For an index with your own headings and text, write the [[Note name]] links in notes_create.",
    "A name that matches a note becomes a button. A name that matches none becomes a pending button only when it reads like a note name in a sentence: 2 to 120 characters, starts with a letter or digit, holds a capital letter (or a letter of a script without capitals), only letters, digits, spaces and - _ . ' & ( ) / + # : (a colon with a space after it; a single word with _ or . between letters is no name), and no code around it (text glued to the brackets, =, a function call, a command or a flag before it, shell operators, $variables). Everything else stays exactly as written and is listed in not_links: [[ -f x ]], [[:alpha:]], [[1,2],[3,4]], arr[[0]]. Put commands and code in command blocks, code or pre. Bracket text that a note already holds as plain text is never turned into a link by notes_update or notes_append.",
    "Never write link HTML for a note yourself: no a href, no button, no data-note-id and no notelink: address. Links inside code and pre stay plain text.",
    "Read links in the result: linked, unresolved (no such note yet: create a note with exactly that name and the button starts to work, or correct the name), not_links (stayed plain text, [[id:12]] links for sure) and ambiguous (several notes match: use [[id:12]]). Tell the operator about every name that stays unresolved.",
    "A link follows its note when the note is renamed. Buttons and command blocks in content_html from notes_get can be sent back unchanged in notes_update.",
)
LINK_SHORT="To link to another note write [[Note name]] or [[Note name|text to show]] in the content, never link HTML: it becomes a button that opens that note, and links in the result lists the names that matched no note. Text in double brackets that does not read like a note name in a sentence (shell tests, [[:alpha:]], arrays, lower case words) stays as written and is listed in not_links."
LINK_TEMPLATE="Link to another note with [[Note name]] or [[Note name|text to show]]: LOYA shows it as a link that opens that note."
WORKSPACE_TITLE="What LOYA NG holds"
WORKSPACE_LINES=(
    "Notes: rich text in categories (groups, Parent/Child for a sub category), with command blocks, callouts, attachments, links, index notes, versions (notes_versions, notes_restore_version) and pins. The operator ties a note to targets in the note header; notes_index_create can list the notes of a target.",
    f"Commands: one tab with the standalone commands and the command blocks of notes, by category and sub category. Quick Run is part of it: Fill for live target shows every command with the values of the live target, the star marks a favorite, and the quickrun tools work on the same list. Every {{ }} in a command is an element, ignored, forced or plain: command_elements shows which, command_elements_save changes it. A command block in a note takes at most {CMD_BLOCK_TAGS_MAX} tags; an old block with more keeps them but gets no new one.",
    "Order and folding: the operator can put categories, sub categories and notes in Manual order (drag, or the sort menu of the Notes sidebar) and fold headings in a note. New and moved notes go last in Manual order. notes_groups_reorder and notes_reorder save an order that shows once the operator is in Manual order.",
    "Mini window: a small window with the tabs Commands, Targets, Quick Space and Terminal. No tool opens or changes it.",
    "Targets: one set of profiles per workspace (older LOYA versions called a workspace a target profile; target_profiles_list, target_profile_create and target_profile_switch work on workspaces). A profile is one target: a kind (host, organization, web application, network, custom), sections of fields and records (hosts, domains, employees, applications, findings and more, see profile_catalog), ports with a status, values typed straight onto elements and, for every value, where it came from. One profile is live and fills the placeholders; a run can also name another profile. profile_get reads a profile, profile_values_add, profile_record_upsert, profile_ports_set and profile_ingest fill it, targets_import_scan reads nmap, masscan, nuclei and ffuf output into it, loot_add and loot_list keep collected credentials. Secret values stay hidden unless Targets > Secrets is allowed.",
    "Reports: sections, findings with a CVSS 3.1 or CVSS 4.0 vector, ATT&CK technique ids (attack), CVEs, scope targets, evidence, versions and a schedule. cve_lookup gives CVSS, EPSS, KEV and remediation, cve_search reads the offline index.",
    "Projects: a project is the profile of one client engagement inside the active workspace. It links target profiles, reports, notes, chains, saved terminal sessions and evidence without moving them, and has a status, dates, a scope reminder, contacts, tasks and a timeline. projects_list, projects_get and project_overview read it, projects_create, projects_update, project_link and project_task_add change it. Archiving or deleting a project never touches a linked item. A terminal tab the operator bound to a project fills its commands from that project's target, and its runs and evidence carry the project.",
    "Archive: archiving hides an item without deleting it (the *_archive, *_unarchive and *_archived_list tools). Archived items are left out of lists, search, links and indexes. Deletes go to the Recycle Bin and need their own permission. notes_group_delete deletes a whole category: use it only when the operator asks for exactly that, never to tidy up. When the category is not empty the operator is always asked, and only an approved call runs.",
    "Action Chains, chain diagrams and their Run History, and the terminal: every run needs its own permission, which is off until the operator turns it on. With encryption at rest off, batch jobs and chain steps run in a detached job runner and can go on after LOYA is closed; terminal_jobs_list shows them.",
    "Only the operator, no tool: tying notes to targets, binding terminal tabs to projects, project export and import, the note editor (toolbar, Focus mode, folds, drawing), terminal sessions and split layouts, AI Futures dataset exports, report files (PDF, DOCX, XLSX), backups, settings, the PIN and AI Roles.",
)
def _text(title,lines):return title+":\n"+"\n".join("- "+line for line in lines)
def _markdown(title,lines):return "## "+title+"\n"+"\n".join("- "+line for line in lines)
def organize_rule_text():return _text(ORGANIZE_TITLE,ORGANIZE_LINES)
def link_rule_text():return _text(LINK_TITLE,LINK_LINES)
def workspace_text():return _text(WORKSPACE_TITLE,WORKSPACE_LINES)
def organize_rule_markdown():return _markdown(ORGANIZE_TITLE,ORGANIZE_LINES)
def link_rule_markdown():return _markdown(LINK_TITLE,LINK_LINES)
def workspace_markdown():return _markdown(WORKSPACE_TITLE,WORKSPACE_LINES)
def all_rules_text():return "\n\n".join((workspace_text(),organize_rule_text(),link_rule_text()))
def expand_markers(text):
    for marker,build in ((ORGANIZE_MARKER,organize_rule_markdown),(LINK_MARKER,link_rule_markdown),(WORKSPACE_MARKER,workspace_markdown)):
        if marker in text:text=text.replace(marker,build())
    return text
