def _scan_import():
    from Cores.Services import scan_import as _module
    return _module
def _has_content(parsed):
    if not isinstance(parsed,dict):return False
    if parsed.get("hosts"):return True
    if any(parsed.get("records",{}).get(section) for section in parsed.get("records") or {}):return True
    if any(parsed.get("fields",{}).get(path) for path in parsed.get("fields") or {}):return True
    return any(parsed.get(key) for key in ("held","credentials","screenshots"))
def _options(options,config):
    merged={key:value for key,value in (config or {}).items() if key in ("email","username","base_url")} if isinstance(config,dict) else {}
    if isinstance(options,dict):merged.update({key:value for key,value in options.items() if value not in (None,"")})
    return merged
def reader(formats,wrong,reads_folder=False):
    def parse_output(text,config,options=None):
        scan=_scan_import()
        options=_options(options,config)
        text=str(text or "")
        if not text.strip():
            if not (reads_folder and options.get("folder")):raise ValueError(wrong)
            parsed=scan.parse_folder(options["folder"],formats[0],options)
            if parsed.get("format") not in formats:raise ValueError(wrong)
            return parsed
        try:found=scan.detect(text)
        except ValueError:found=""
        fmt=found if found in formats else formats[0]
        try:parsed=scan.parse(text,fmt,options)
        except ValueError as error:
            if found in formats:raise
            message=str(error)
            if "enter that" in message.lower():raise
            raise ValueError(wrong)
        if found not in formats and not _has_content(parsed):raise ValueError(wrong)
        return parsed
    return parse_output
def key_injector(tool_key):
    def before_launch(view,plan):
        from Cores.Services.tools import osint_keys as _osint_keys
        return _osint_keys.inject(tool_key,view,plan)
    return before_launch
def integration(key,label,tool_name,formats,description,wrong,touches,contacts,sends,inputs=(),key_tool="",key_note="",reads_folder=False):
    spec={"contract":1,"key":key,"label":label,"tool_name":tool_name,"version":1,"description":description,"formats":tuple(formats),"parse_output":reader(tuple(formats),wrong,reads_folder),"touches":touches,"contacts":tuple(contacts),"sends":sends,"inputs":tuple(inputs),"key_note":key_note,"reads_folder":reads_folder}
    if key_tool:
        spec["key_tool"]=key_tool
        spec["before_launch"]=key_injector(key_tool)
    return spec
