import hashlib,re
from Cores.Services.plugins import manifest as _manifest
from Cores.Services.plugins.manifest import PluginError,clean,text
FINDINGS_MAX=500
CHECKLISTS_MAX=50
THEMES_MAX=20
CHAINS_MAX=50
TESTS_MAX=100
ITEM_ID_RE=re.compile(r"^[a-z0-9](?:[a-z0-9_-]{0,46}[a-z0-9])?$")
HEX_RE=re.compile(r"^#[0-9a-fA-F]{6}$")
FINDING_KEYS=("title","severity","cvss_vector","cwe","owasp","description","impact","likelihood","steps","remediation","references","tags","cves","attack")
THEME_COLOR_KEYS=("accent","secondary","text","muted","rule","soft","zebra")
THEME_HEAD_FILLS=("accent","dark","none")
THEME_FAMILIES=("sans","text","serif")
TEXT_CONTRAST_MIN=4.5
MUTED_CONTRAST_MIN=3.0
def _reports():
    from Cores.Services import reports_service
    return reports_service
def _templates():
    from Cores.Services.projects import templates
    return templates
def _design():
    from Cores.Services import report_design
    return report_design
def _history():
    from Cores.Services import chain_history
    return chain_history
def checklist_id(plugin_id,item_id):return "plugin."+plugin_id+"."+item_id
def theme_id(plugin_id,item_id):return "plugin-"+hashlib.sha256((plugin_id+"/"+item_id).encode("utf-8")).hexdigest()[:16]
def _items(payload,key,limit,file_name):
    items=payload.get(key) if isinstance(payload,dict) else None
    if not isinstance(items,list) or not items:raise PluginError("%s needs a non empty \"%s\" list."%(file_name,key))
    if len(items)>limit:raise PluginError("%s holds more than %d %s."%(file_name,limit,key))
    return items
def _item_id(value,label,seen):
    item_id=text(value).lower()
    if not ITEM_ID_RE.match(item_id):raise PluginError("%s needs an id of lower case letters, digits, dashes or underscores (up to 48)."%label)
    if item_id in seen:raise PluginError("%s uses the id %s twice."%(label,item_id))
    seen.add(item_id)
    return item_id
def _findings(plugin_id,payload):
    reports=_reports()
    out=[];seen=set()
    for position,raw in enumerate(_items(payload,"findings",FINDINGS_MAX,"findings.json"),1):
        if not isinstance(raw,dict):raise PluginError("Finding %d in findings.json is not an object."%position)
        item_id=_item_id(raw.get("id"),"Finding %d in findings.json"%position,seen)
        entry={key:raw[key] for key in FINDING_KEYS if key in raw}
        category=clean(raw.get("category"),80) or "Plugin"
        try:checked=reports._apply_finding_patch(reports._finding_blank(),entry,creating=True)
        except (ValueError,TypeError) as error:raise PluginError("Finding %s: %s"%(item_id,error)) from None
        if not checked["title"]:raise PluginError("Finding %s has no title."%item_id)
        out.append({"id":item_id,"title":checked["title"],"severity":checked["severity"],"category":category,"cvss_score":checked["cvss_score"],"entry":dict(entry,category=category,source={"kind":"plugin","ref":(plugin_id+":"+item_id)[:300]})})
    return out
def _checklists(plugin_id,payload):
    templates=_templates()
    out=[];seen=set();names=set()
    for position,raw in enumerate(_items(payload,"checklists",CHECKLISTS_MAX,"checklists.json"),1):
        if not isinstance(raw,dict):raise PluginError("Checklist %d in checklists.json is not an object."%position)
        item_id=_item_id(raw.get("id"),"Checklist %d in checklists.json"%position,seen)
        try:
            name=templates._name(raw.get("name"))
            tasks=templates.normalize_tasks(raw.get("tasks"))
        except ValueError as error:raise PluginError("Checklist %s: %s"%(item_id,error)) from None
        if name.lower() in names:raise PluginError("Two checklists in this plugin are named %s."%name)
        names.add(name.lower())
        description=templates._model.multiline(raw.get("description"))[:templates.TEMPLATE_DESCRIPTION_MAX]
        out.append({"id":item_id,"name":name,"engagement":templates._engagement(raw.get("engagement")),"description":description,"tasks":tasks,"task_count":len(tasks)})
    return out
def _color(raw,key,item_id):
    value=text(raw.get(key))
    if not HEX_RE.match(value):raise PluginError("Theme %s: %s must be a colour like #1f4e79."%(item_id,key))
    return value.lower()
def _family(raw,key,item_id,families):
    value=text(raw.get(key)).lower() or "text"
    if value not in families:raise PluginError("Theme %s: %s must be one of %s."%(item_id,key,", ".join(families)))
    return value
def _themes(plugin_id,payload):
    design=_design()
    families=tuple(family for family in THEME_FAMILIES if family in design.FAMILIES)
    out=[];seen=set()
    for position,raw in enumerate(_items(payload,"themes",THEMES_MAX,"themes.json"),1):
        if not isinstance(raw,dict):raise PluginError("Theme %d in themes.json is not an object."%position)
        item_id=_item_id(raw.get("id"),"Theme %d in themes.json"%position,seen)
        name=clean(raw.get("name"),60)
        if not name:raise PluginError("Theme %s has no name."%item_id)
        cover=text(raw.get("cover_style")).lower() or "band"
        if cover not in design.COVER_IDS:raise PluginError("Theme %s: cover_style must be one of %s."%(item_id,", ".join(design.COVER_IDS)))
        head_fill=text(raw.get("head_fill")).lower() or "accent"
        if head_fill not in THEME_HEAD_FILLS:raise PluginError("Theme %s: head_fill must be one of %s."%(item_id,", ".join(THEME_HEAD_FILLS)))
        solid=raw.get("solid_sev",True)
        if not isinstance(solid,bool):raise PluginError("Theme %s: solid_sev must be true or false."%item_id)
        theme={"id":theme_id(plugin_id,item_id),"name":name,"description":clean(raw.get("description"),300),"body":_family(raw,"body",item_id,families),"head":_family(raw,"head",item_id,families),"cover_style":cover,"head_fill":head_fill,"solid_sev":solid}
        for key in THEME_COLOR_KEYS:theme[key]=_color(raw,key,item_id)
        if design.contrast(theme["text"],"#ffffff")<TEXT_CONTRAST_MIN:raise PluginError("Theme %s: the text colour is too light to read on white (contrast below 4.5:1)."%item_id)
        if design.contrast(theme["muted"],"#ffffff")<MUTED_CONTRAST_MIN:raise PluginError("Theme %s: the muted colour is too light to read on white (contrast below 3:1)."%item_id)
        out.append(dict(theme,local_id=item_id))
    return out
def _chains(files):
    history=_history()
    raw=bytes(files[_manifest.KIND_FILES["chain_pack"]])
    try:bundle=history.parse_bundle(raw)
    except history.BundleError as error:raise PluginError("chains.json: "+str(error)) from None
    if bundle["legacy"]:raise PluginError("chains.json must be a LOYA chain bundle.")
    if bundle["runs"]:raise PluginError("chains.json may hold chains only, no run history.")
    if not bundle["chains"] or len(bundle["chains"])>CHAINS_MAX:raise PluginError("chains.json must hold 1 to %d chains."%CHAINS_MAX)
    view=history.preview(raw)
    if view["problems"]:raise PluginError("A chain in this plugin is not valid: "+"; ".join(view["problems"][:5]))
    return [{"id":chain["name"],"name":chain["name"],"nodes":chain["nodes"],"scripts":chain["scripts"]} for chain in view["chains"]]
def _tests(manifest,files,content):
    if _manifest.TESTS_NAME not in files:raise PluginError("This plugin has no tests.json. Every plugin ships its own tests.")
    tests=_items(_manifest.load_json(files,_manifest.TESTS_NAME),"tests",TESTS_MAX,"tests.json")
    covered=set();results=[]
    for position,raw in enumerate(tests,1):
        if not isinstance(raw,dict):raise PluginError("Test %d in tests.json is not an object."%position)
        name=clean(raw.get("name"),120) or "Test %d"%position
        kind=text(raw.get("kind"))
        if kind not in content:raise PluginError("Test %s names a kind this plugin does not hold."%name)
        items={item["local_id"] if "local_id" in item else item["id"]:item for item in content[kind]}
        problem=""
        if "count" in raw and raw.get("count")!=len(items):problem="expected %s item(s), found %d"%(raw.get("count"),len(items))
        missing=[str(value) for value in (raw.get("ids") if isinstance(raw.get("ids"),list) else []) if str(value) not in items]
        if not problem and missing:problem="missing "+", ".join(missing[:5])
        values=raw.get("values") if isinstance(raw.get("values"),dict) else {}
        for item_id,expected in values.items():
            if problem:break
            item=items.get(str(item_id))
            if item is None or not isinstance(expected,dict):problem="no item "+str(item_id);break
            for field,value in expected.items():
                if item.get(field)!=value:problem="%s.%s is %r, expected %r"%(item_id,field,item.get(field),value);break
        if "count" not in raw and "ids" not in raw and not values:problem="the test checks nothing"
        if problem:raise PluginError("The plugin's own test failed: %s: %s"%(name,problem))
        covered.add(kind);results.append({"name":name,"kind":kind,"ok":True})
    uncovered=[kind for kind in content if kind not in covered]
    if uncovered:raise PluginError("tests.json has no test for: "+", ".join(_manifest.KIND_LABELS[kind] for kind in uncovered)+".")
    return results
def validate(checked):
    manifest=checked["manifest"];files=checked["files"];plugin_id=manifest["id"]
    code=[kind for kind in manifest["kinds"] if kind in _manifest.CODE_KINDS]
    if code:raise PluginError("Code plugins (parsers and chain nodes) are not available yet: LOYA NG cannot yet confine plugin code tightly enough. This plugin was not installed.")
    content={}
    for kind in manifest["kinds"]:
        file_name=_manifest.KIND_FILES[kind]
        if kind=="finding_pack":content[kind]=_findings(plugin_id,_manifest.load_json(files,file_name))
        elif kind=="checklist":content[kind]=_checklists(plugin_id,_manifest.load_json(files,file_name))
        elif kind=="report_theme":content[kind]=_themes(plugin_id,_manifest.load_json(files,file_name))
        elif kind=="chain_pack":content[kind]=_chains(files)
    tests=_tests(manifest,files,content)
    return {"content":content,"tests":tests,"counts":{kind:len(items) for kind,items in content.items()}}
