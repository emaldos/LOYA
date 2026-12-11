import re,html
DETAILS=("summary","medium","detailed","index")
DETAIL_LABELS={"summary":"Summary","medium":"Medium","detailed":"Detailed","index":"Index"}
DETAIL_WORDS={"summary":(80,200),"medium":(300,600),"detailed":(900,1800),"index":(40,400)}
DETAIL_SECTIONS={"summary":(1,3),"medium":(3,5),"detailed":(6,10),"index":(2,12)}
DETAIL_SHAPES={
    "summary":"Key points only, as short paragraphs or one bullet list. No background and no step by step.",
    "medium":"A heading per section, short paragraphs or bullets, and the commands that matter.",
    "detailed":"A heading per section with background, the steps in order, every command with what it does, pitfalls and links to related notes. Do not cut it short: when it does not fit in one save, add the rest with notes_append.",
    "index":"An outline, not prose: one heading per area, under it one line per entry with a [[Note name]] link and a few words. Use notes_index_create when one category, tag or target covers the list.",
}
DEFAULT_DETAIL="medium"
AREAS_MAX=12
AREA_NAME_MAX=60
FIT_LOW=0.6
FIT_HIGH=1.4
SETTINGS_KEY="ai_note_detail"
DETAIL_ERROR="detail is one of: "+", ".join(DETAILS)+"."
AREAS_ERROR=f"areas is a number from 1 to {AREAS_MAX}, or up to {AREAS_MAX} names of at most {AREA_NAME_MAX} characters each."
_TAG_RX=re.compile(r"<[^>]*>")
_HEADING_RX=re.compile(r"<h[1-4][\s>]|^#{1,4}\s",re.I|re.M)
_WORD_RX=re.compile(r"\w+(?:[-'./]\w+)*")
def words_text(detail):return f"{DETAIL_WORDS[detail][0]} to {DETAIL_WORDS[detail][1]} words"
def sections_text(detail):return f"{DETAIL_SECTIONS[detail][0]} to {DETAIL_SECTIONS[detail][1]} sections"
def clean_detail(value):
    if value is None or value=="":return ""
    if not isinstance(value,str):raise ValueError(DETAIL_ERROR)
    detail=value.strip().lower()
    if detail=="large":detail="detailed"
    if detail and detail not in DETAILS:raise ValueError(DETAIL_ERROR)
    return detail
def _clean_name(value):
    if not isinstance(value,(str,int)) or isinstance(value,bool):raise ValueError(AREAS_ERROR)
    name=" ".join("".join(char if char.isprintable() else " " for char in str(value)).split())
    if len(name)>AREA_NAME_MAX:raise ValueError(AREAS_ERROR)
    return name
def clean_areas(value):
    if value is None or value=="" or value==[]:return {"count":0,"names":[]}
    if isinstance(value,bool) or not isinstance(value,(str,int,list,tuple)):raise ValueError(AREAS_ERROR)
    if isinstance(value,int) or (isinstance(value,str) and value.strip().isdigit() and len(value.strip())<=4):
        count=int(value)
        if count<1 or count>AREAS_MAX:raise ValueError(AREAS_ERROR)
        return {"count":count,"names":[]}
    if isinstance(value,str):
        if len(value)>AREAS_MAX*(AREA_NAME_MAX+2):raise ValueError(AREAS_ERROR)
        value=re.split(r"[,;\n]",value)
    names=[]
    for item in value:
        name=_clean_name(item)
        if name and name.lower() not in [known.lower() for known in names]:names.append(name)
    if len(names)>AREAS_MAX:raise ValueError(AREAS_ERROR)
    return {"count":len(names),"names":names}
def areas_text(areas):return ", ".join(areas["names"]) if areas["names"] else (str(areas["count"]) if areas["count"] else "")
def clean_choice(raw):
    raw=raw if isinstance(raw,dict) else {}
    detail=clean_detail(raw.get("detail")) or DEFAULT_DETAIL
    return {"detail":detail,"areas":areas_text(clean_areas(raw.get("areas"))),"ask_first":raw.get("ask_first") is True,"skip_picker":raw.get("skip_picker") is True}
def instructions(raw,saving=True):
    choice=clean_choice(raw)
    detail=choice["detail"]
    areas=clean_areas(choice["areas"])
    lines=[f"Note size: {DETAIL_LABELS[detail]}. Write {words_text(detail)} in {sections_text(detail)}. {DETAIL_SHAPES[detail]}"]
    if areas["names"]:lines.append("Areas to cover, one section each and in this order: "+"; ".join(areas["names"])+". Cover every one of them and add no other area.")
    elif areas["count"]:lines.append(f"Areas to cover: exactly {areas['count']}, one section each. Choose the {areas['count']} that matter most for this subject and name them in the headings.")
    if choice["ask_first"]:lines.append("Ask me first: before you write anything, ask me at most 3 short questions in one message (what to focus on, which areas, who reads it) and wait for my answer.")
    else:lines.append("The size and the areas are decided: do not ask about them, write the note.")
    if not saving:return "\n".join(lines)
    areas_argument=""
    if areas["names"]:areas_argument=' and areas="'+", ".join(areas["names"]).replace('"',"'")+'"'
    elif areas["count"]:areas_argument=f" and areas={areas['count']}"
    lines.append(f'When you save with notes_create or notes_update, pass detail="{detail}"{areas_argument} and read size in the result.')
    return "\n".join(lines)
def _settings():
    from Cores.Services import ai_service
    return ai_service
def preference():
    try:stored=_settings()._extensions(_settings()._read_settings()).get(SETTINGS_KEY)
    except Exception:stored=None
    try:return clean_choice(stored)
    except ValueError:return clean_choice(None)
def save_preference(raw):
    choice=clean_choice(raw)
    settings=_settings()
    with settings._settings_lock:
        data=settings._load_settings()
        extensions=settings._extensions(data)
        extensions[SETTINGS_KEY]=choice
        data["extensions"]=extensions
        settings._write_settings(data)
    return choice
def state():
    return {"details":[{"id":detail,"label":DETAIL_LABELS[detail],"words":words_text(detail),"sections":sections_text(detail),"shape":DETAIL_SHAPES[detail]} for detail in DETAILS],"choice":preference(),"areas_max":AREAS_MAX,"area_name_max":AREA_NAME_MAX}
def prompt_for(raw,remember=True,saving=True):
    choice=save_preference(raw) if remember else clean_choice(raw)
    return {"choice":choice,"text":instructions(choice,saving)}
def plain_text(content):return html.unescape(_TAG_RX.sub(" ",str(content or "")))
def size_report(detail,areas,content):
    detail=clean_detail(detail)
    areas=clean_areas(areas)
    if not detail and not areas["count"]:return None
    text=plain_text(content)
    words=len(_WORD_RX.findall(text))
    sections=len(_HEADING_RX.findall(str(content or "")))
    report={"words":words,"sections":sections}
    problems=[]
    if detail:
        low,high=DETAIL_WORDS[detail]
        report.update(detail=detail,target_words=words_text(detail),target_sections=sections_text(detail))
        if words<low*FIT_LOW:problems.append(f"The operator asked for {DETAIL_LABELS[detail]} ({words_text(detail)}) and this note has {words} words: add what is missing with notes_append.")
        elif words>high*FIT_HIGH:problems.append(f"The operator asked for {DETAIL_LABELS[detail]} ({words_text(detail)}) and this note has {words} words: shorten it with notes_update.")
    if areas["names"]:
        lowered=text.lower()
        missing=[name for name in areas["names"] if name.lower() not in lowered]
        report["areas_missing"]=missing
        if missing:problems.append("These areas are not named in the note: "+", ".join(missing)+".")
    elif areas["count"]:
        report["areas_asked"]=areas["count"]
        if sections<areas["count"]:problems.append(f"The operator asked for {areas['count']} areas and the note has {sections} headings: give every area its own heading.")
    report["fits"]=not problems
    if problems:report["advice"]=" ".join(problems)
    return report
def with_size(result,detail,areas,content):
    report=size_report(detail,areas,content)
    return dict(result,size=report) if report and isinstance(result,dict) else result
