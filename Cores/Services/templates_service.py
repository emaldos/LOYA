import json,zipfile,os
from Cores.Services import ai_element_rules as _element_rules
from Cores.Services import ai_workspace_rules as _workspace_rules
def _json_template(obj):return json.dumps(obj,ensure_ascii=False,indent=2)+"\n"
def _ai_template_root():
    return os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","AI Template"))
_AI_TEMPLATE_FILES={
    "notes":"LOYA_Notes_AI_Template.md",
    "commands":"LOYA_Commands_AI_Template.md",
    "targets":"LOYA_Targets_AI_Template.md",
    "target_values":"LOYA_TargetValues_AI_Template.md",
}
def _read_ai_template_file(kind):
    name=_AI_TEMPLATE_FILES.get(kind)
    if not name:return ""
    path=os.path.join(_ai_template_root(),name)
    try:
        with open(path,"r",encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""
def _command_tags(dbp):
    from Cores import common_db as _common_db
    from Cores.Services import commands_service as _cmds_svc
    seen={};out=[]
    try:
        with _common_db.connection(dbp,timeout=5) as con:
            cur=con.cursor()
            for tbl in ("CommandsNotes","Commands"):
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?",(tbl,))
                if not cur.fetchone():continue
                cur.execute(f"SELECT tags FROM {tbl} WHERE tags IS NOT NULL AND TRIM(tags)<>''")
                for (raw,) in cur.fetchall():
                    for tag in _cmds_svc._split_tags(raw):
                        k=tag.lower()
                        if k in seen:continue
                        seen[k]=True;out.append(tag)
    except Exception:pass
    return out
def _note_group_names():
    try:
        from Cores.Services import ai_placement as _placement
        from Cores.Services import ai_service as _ai_svc
        return _placement.note_groups() if _ai_svc.tool_allowed("notes_list") else []
    except Exception:return []
def _ai_knowledge_block(kind="notes"):
    cats,submap=[],{}
    tags=[]
    keys=[]
    try:
        from Cores.Services import notes_service as _notes_svc
        dbp=_notes_svc._db_path()
        cats,submap=_notes_svc._cmd_meta(dbp)
        note_tags=[t["tag"] for t in _notes_svc.all_tags()]
        cmd_tags=_command_tags(dbp)
        seen={t.lower() for t in note_tags}
        tags=note_tags+[t for t in cmd_tags if t.lower() not in seen]
    except Exception:
        pass
    try:
        from Cores.Services import targets_service as _targets_svc
        keys=_targets_svc.Store().ordered_keys()
    except Exception:
        pass
    lines=[]
    if cats or tags:lines.append("Prefer these existing names over inventing new ones. Only create a new category, sub category or tag if nothing below reasonably fits.")
    if cats:
        cat_lines=[c+(" ("+", ".join(submap.get(c) or [])+")" if submap.get(c) else "") for c in cats]
        lines.append("Existing categories (with sub categories): "+"; ".join(cat_lines)+".")
    if tags:
        lines.append("Existing tags: "+", ".join(tags)+".")
    groups=_note_group_names() if kind=="notes" else []
    if groups:lines.append("Existing note groups (Category/Sub Category): "+"; ".join(groups)+".")
    lines.append(_workspace_rules.ORGANIZE_TEMPLATE)
    if kind=="notes":lines.append(_workspace_rules.LINK_TEMPLATE)
    lines.append(_element_rules.element_rule_for_template(keys))
    return " ".join(lines)
def _inject_knowledge(text,knowledge):
    if not knowledge:return text
    marker="## 2. Exact Import Format"
    block="\n### Your Existing Data\n"+knowledge+"\n"
    idx=text.find(marker)
    if idx==-1:return text.rstrip("\n")+"\n"+block
    return text[:idx]+block+text[idx:]
def human_notes_markdown():
    return """# LOYA Note Import Template

This file is a testing template to show how to format Markdown for LOYA Note.

How to use:
- Command boxes: use <C [Command Note Tittle:..., Category:..., Sub Category:..., Tags:..., Description:...] >
  The command goes between the tags.
- Note references: use -Notename-My Note- to link to a note named "My Note".
- Separator line: type --- on its own line to insert a line in the editor.

## Command Box Example
<C [Command Note Tittle: Ping Host, Category: Recon, Sub Category: ICMP, Tags: ping, Description: basic ping] >
ping {IP}
</C>

## Note Reference Example
See -Notename-Aleaice- for details.

---
"""
def human_notes_json():
    return _json_template({"Notes":[{"note_name":"Example Note","group_name":"Examples","content":"<h1>Example Note</h1><p>Write note content here.</p><p><strong>Bold</strong>, <em>italic</em>, <u>underline</u>.</p><p><C [Command Note Tittle: Example Command, Category: General, Sub Category: Shell, Tags: demo, Description: example command] ></p><pre>echo hello</pre><p></C></p>","created_at":"","updated_at":""}],"CommandsNotes":[{"note_name":"Example Note","category":"General","sub_category":"Shell","command":"echo hello","tags":"demo","description":"Example command","created_at":"","updated_at":""}],"Commands":[]})
def human_commands_markdown():
    return """# Commands Notes

## Example Command
- Category: General
- Sub Category: Shell
- Tags: demo
- Description: Example command

```bash
echo hello
```
"""
def human_commands_json():
    return _json_template({"CommandsNotes":[{"note_name":"Example Note","category":"General","sub_category":"Shell","command":"echo hello","tags":"demo","description":"Example command","created_at":"","updated_at":""}]})
def human_targets_json():
    return _json_template([{"id":"example_target","name":"Example Target","status":"not_used","values":{"URL":"https://example.com","IP":"127.0.0.1"},"created":"","updated":""}])
def human_targets_csv():
    return "id,name,status,created,updated,URL,IP\nexample_target,Example Target,not_used,,,https://example.com,127.0.0.1\n"
def human_target_values_json():
    return _json_template({"URL":{"priority":0},"IP":{"priority":10}})
def human_target_values_csv():
    return "key,priority\nURL,0\nIP,10\n"
def ai_notes_template():
    return """# LOYA Notes AI Template

## 1. Prompt For AI
Rewrite the user's note into LOYA Note structured markdown.
Return only the import content from section 2.
Use one H1 line for the note name.
Use a Group line directly after the H1. Group: Category/Sub Category puts the note in a sub category.
When there are several notes, put them all under one category, with sub categories below it.
Link to another note with [[Note name]] or [[Note name|text to show]]. An index note is a list of such links.
Keep commands inside LOYA command blocks exactly.
Available note features: Note Name, Group, normal text, command block, bold, italic, underline, font size, text color, reference color, left or center alignment, bullet list, numbered list, and table.
Markdown can represent bold, italic, lists, tables, headings, and links.
For LOYA command blocks, use this exact wrapper:
<C [Command Note Tittle: ..., Category: ..., Sub Category: ..., Tags: ..., Description: ...] >
command text here
</C>
A command block takes at most 5 tags.

## 2. Exact Import Format
```markdown
# Example Note
Group: Examples/Basics

This is normal note text.

**Bold text**
*Italic text*
<u>Underlined text</u>
<span style="font-size:18px;color:#ffffff;background-color:#333333">Styled text</span>

- Bullet item
- Bullet item

| Name | Value |
| --- | --- |
| URL | https://example.com |

<C [Command Note Tittle: Example Command, Category: General, Sub Category: Shell, Tags: demo, Description: example command] >
echo hello
</C>
```
"""
def ai_commands_template():
    return """# LOYA Commands AI Template

## 1. Prompt For AI
Rewrite the user's command list into LOYA Commands Notes markdown.
Return only the import content from section 2.
Each command must be under a level 2 heading.
Use Category, Sub Category, Tags, and Description metadata when available.
When there are several commands on one subject, give them all the same Category and sort them with Sub Category.
Put the command body inside one fenced code block.
Write braces that are code as {!word} (jq '{!name}'): LOYA sends {word} and fills nothing. JSON and ${...} need nothing.
Do not add explanations outside the format.

## 2. Exact Import Format
````markdown
# Commands Notes

## Example Command
- Category: General
- Sub Category: Shell
- Tags: demo
- Description: Example command

```bash
echo hello
```
````
"""
PROFILES_EXAMPLE={"format":"loya-profiles","version":2,"exported_at":"","app_version":"2.0.2","catalog_schema":1,"elements":[],"port_statuses":[],"profiles":[{"id":"","name":"ACME Corp","kind":"organization","engagement_status":"not_started","created":"","updated":"","profile":{"fields":{"company.company_name":"ACME Corp","company.industry":"Logistics","online.domains":["acme.example"],"online.websites":["https://www.acme.example"],"network.ipv4_ranges":["203.0.113.0/24"]},"records":{"departments":[{"id":"r_000000000001","fields":{"department_name":"IT","business_function":"Operations"}}],"employees":[{"id":"r_000000000002","fields":{"full_name":"Alex Example","job_title":"IT manager","department":"r_000000000001","work_emails":["alex@acme.example"]}}],"hosts":[{"id":"r_000000000003","fields":{"host_name":"web01","host_type":"Server","ipv4_addresses":["203.0.113.10"],"hostnames":["web01.acme.example"]}}]},"ports":[{"port":443,"protocol":"tcp","status":"open","service":"https","product":"nginx","version":"1.24.0","host_id":"r_000000000003"}],"element_values":{},"extra":[]}}]}
PROFILES_TEMPLATE_HEAD="""# LOYA Profiles AI Template

## 1. Prompt For AI
Rewrite what the user gives you about their targets (hosts, organizations, web applications, networks) into LOYA Profiles JSON.
Return only the JSON object of section 2, valid JSON with double quotes.
Each entry of profiles is one profile: a name (unique), a kind (host, organization, web_application, network or custom), engagement_status (not_started, in_progress, compromised or reported) and profile.
- profile.fields: the fields of single sections, keyed "section.field" (company.company_name). A list field takes a list of values, any other field one value.
- profile.records: the records of repeatable sections, keyed by the section id (hosts, employees). Each record is {"id": "r_000000000001", "fields": {"field id": value}}. Give every record an id: r_ and 12 characters from 0 to 9 and a to f, unique in the file. A record_ref field holds the id of a record of the section it names, a record_ref_list field a list of ids. The title field of a section is required.
- profile.ports: {"port", "protocol" (tcp, udp or sctp), "status" (open, filtered, closed, unknown, open|filtered or closed|filtered), "service", "product", "version", "host_id" (the id of a hosts record, or empty for the profile itself)}.
- profile.element_values: values for elements that read no field, keyed by the element name, for example {"Wordlist": ["/usr/share/wordlists/rockyou.txt"]}. Most values belong in fields.
- Use only the section and field ids of section 3. A select field takes exactly one of its options, a multi_select field a list of them. Dates are YYYY-MM-DD, URLs start with a scheme such as https://.
Data handling:
- Work contact data only: work emails, work phone numbers, job titles, work account names. Never private addresses, birth dates, government ID numbers or private phone numbers.
- HR data as categories only (hr_data_reviewed, data_categories), never the data itself.
- No secrets anywhere: no passwords, hashes, tokens, keys or Wi-Fi keys. The operator keeps credentials in Loot.
- Leave out what you do not know. Never invent a value.
"""
def _guide_field(field):
    text=field["id"]+" "+field.get("type","text")
    if field.get("option_set"):text+=" @"+field["option_set"]
    elif field.get("type") in ("select","multi_select") and field.get("options"):text+=" ("+", ".join(str(option) for option in field["options"])+")"
    if field.get("ref"):text+=" -> "+field["ref"]
    return text
def profiles_field_guide():
    from Cores.Services.profiles import catalog as _catalog
    data=_catalog.load_catalog()
    lines=["## 3. Field Guide","Kinds and the sections they show:"]
    lines+=["- "+kind["id"]+": "+", ".join(kind.get("sections") or []) for kind in data.get("kinds") or []]
    lines.append("Option sets:")
    lines+=["- @"+name+": "+", ".join(str(option) for option in options) for name,options in (data.get("option_sets") or {}).items()]
    lines.append("Sections (field id, type, options or the section a record_ref points to):")
    for section in data.get("sections") or []:
        if section.get("type")=="port_set":
            lines.append("- "+section["id"]+" (ports): use profile.ports");continue
        head="- "+section["id"]+(" (records, title "+section.get("title_field","")+")" if section.get("repeatable") else " (fields "+section["id"]+".<field>)")
        lines.append(head+": "+"; ".join(_guide_field(field) for field in section.get("fields") or []))
    return "\n".join(lines)+"\n"
def ai_targets_template():
    return PROFILES_TEMPLATE_HEAD+"\n## 2. Exact Import Format\n```json\n"+json.dumps(PROFILES_EXAMPLE,ensure_ascii=False,indent=2)+"\n```\n\n"+profiles_field_guide()
def ai_target_values_template():
    return """# LOYA Target Values AI Template

## 1. Prompt For AI
Rewrite the user's element names into LOYA Target Values JSON.
Return only the JSON object from section 2.
Each key is an element name, the {Name} placeholder that commands use.
Priority is a number from 0 to 65535.
Use manual true only when the value should stay manually controlled.
The settings below are optional. Leave one out to keep what LOYA already has:
- value_type: text, path, ipv4, ipv6, ip, cidr, hostname, domain, url, email, port, interface or secret.
- multi: true when a profile may give several values to one run.
- multi_mode: join (one run with every value, joined by separator) or each (one run per value).
- separator: 1 to 8 characters placed between joined values, \n for a new line.
- choices: values offered for every profile, such as wordlist paths.
- feeds: the profile fields the element reads its values from, as section.field (network.ipv4_addresses, hosts.ipv4_addresses) or ports.
Built-in elements (IPv4, Ports, URL, Wordlist and the others) keep their type and feeds; for them only choices are added.
Keep JSON valid with double quotes.

## 2. Exact Import Format
```json
{
  "URL": {
    "priority": 0
  },
  "IP": {
    "priority": 10,
    "manual": true,
    "value_type": "ipv4",
    "multi": false,
    "feeds": ["network.ipv4_addresses", "hosts.ipv4_addresses"]
  },
  "Wordlist": {
    "priority": 20,
    "choices": ["/usr/share/wordlists/rockyou.txt"]
  }
}
```
"""
_HUMAN_TEMPLATES={
"notes":{"md":human_notes_markdown,"json":human_notes_json},
"commands":{"md":human_commands_markdown,"json":human_commands_json},
"target_values":{"json":human_target_values_json,"csv":human_target_values_csv},
"targets":{"json":human_targets_json,"csv":human_targets_csv},
}
_AI_TEMPLATES={
"notes":ai_notes_template,
"commands":ai_commands_template,
"target_values":ai_target_values_template,
"targets":ai_targets_template,
}
def human_template_text(kind,fmt):
    fns=_HUMAN_TEMPLATES.get(kind)
    if not fns:return ""
    fn=fns.get(fmt)
    return fn() if fn else ""
def ai_template_text(kind):
    text=_read_ai_template_file(kind)
    if not text:
        fn=_AI_TEMPLATES.get(kind)
        text=fn() if fn else ""
    if text and kind in ("notes","commands"):
        text=_inject_knowledge(text,_ai_knowledge_block(kind))
    return text
def write_human_bundle(out_path):
    entries=[
        ("Notes_Template.json",human_notes_json()),
        ("Commands_Template.json",human_commands_json()),
        ("Targets_Template.json",human_targets_json()),
        ("Targets_Template.csv",human_targets_csv()),
        ("TargetValues_Template.json",human_target_values_json()),
        ("TargetValues_Template.csv",human_target_values_csv()),
    ]
    with zipfile.ZipFile(out_path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,text in entries:z.writestr(name,(text if text.endswith("\n") else text+"\n").encode("utf-8"))
def write_ai_bundle(out_path):
    entries=[
        ("Notes_AI_Template.md",ai_template_text("notes")),
        ("Commands_AI_Template.md",ai_template_text("commands")),
        ("Targets_AI_Template.md",ai_template_text("targets")),
        ("TargetValues_AI_Template.md",ai_template_text("target_values")),
    ]
    with zipfile.ZipFile(out_path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,text in entries:z.writestr(name,(text if text.endswith("\n") else text+"\n").encode("utf-8"))
