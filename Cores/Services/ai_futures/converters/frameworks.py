from Cores.Services.ai_futures import profiles as _profiles
FRAMEWORKS_OPTION="frameworks"
DEFAULT_LAYOUTS={_profiles.SFT:{"label":"Chat messages (OpenAI fine tuning, Hugging Face TRL SFTTrainer, Axolotl chat_template)","shape":"messages","fields":("id","messages","metadata"),"roles":("system","user","assistant")},_profiles.CPT:{"label":"Text records (Hugging Face datasets text column, Axolotl completion)","shape":"text","fields":("id","text","metadata")},_profiles.DPO:{"label":"Preference pairs (Hugging Face TRL DPOTrainer standard format)","shape":"preference","fields":("id","prompt","chosen","rejected","metadata")}}
FRAMEWORKS={
    "sharegpt":{"label":"ShareGPT conversations (Axolotl, LLaMA-Factory, FastChat)","profile":_profiles.SFT,"shape":"messages","path":"training/sft/sharegpt/{split}.jsonl","messages_key":"conversations","role_key":"from","content_key":"value","roles":{"system":"system","user":"human","assistant":"gpt"}},
    "alpaca":{"label":"Alpaca instructions, single turn only (Stanford Alpaca, LLaMA-Factory, Axolotl alpaca)","profile":_profiles.SFT,"shape":"instruction","path":"training/sft/alpaca/{split}.jsonl","fields":{"system":"system","instruction":"instruction","input":"input","output":"output"}},
    "trl_conversational_preference":{"label":"Conversational preference pairs (Hugging Face TRL DPOTrainer conversational format)","profile":_profiles.DPO,"shape":"preference_messages","path":"training/dpo/trl_conversational/{split}.jsonl","fields":{"prompt":"prompt","chosen":"chosen","rejected":"rejected"},"roles":{"user":"user","assistant":"assistant"}},
    "text_only":{"label":"Text only records (nanoGPT, Megatron style preprocessing, Hugging Face text datasets)","profile":_profiles.CPT,"shape":"text","path":"training/cpt/text_only/{split}.jsonl","fields":{"text":"text"}},
}
def get(framework_id):
    if framework_id not in FRAMEWORKS:raise ValueError(f"Unknown training framework layout {framework_id!r}.")
    return FRAMEWORKS[framework_id]
def for_profile(profile_id):return tuple(sorted(framework_id for framework_id,entry in FRAMEWORKS.items() if entry["profile"]==profile_id))
def path(framework_id):return get(framework_id)["path"]
def requested(options,profile_id):
    chosen=(options or {}).get(FRAMEWORKS_OPTION) or ()
    if isinstance(chosen,str):chosen=(chosen,)
    out=[]
    for framework_id in chosen:
        if get(framework_id)["profile"]!=profile_id:raise ValueError(f"The {framework_id} layout does not belong to the {profile_id} profile.")
        if framework_id not in out:out.append(framework_id)
    return tuple(sorted(out))
def _messages(entry,payload):
    roles=entry["roles"];out=[]
    for message in payload.get("messages") or ():
        role=roles.get(message.get("role"))
        if role is None:return None
        out.append({entry["role_key"]:role,entry["content_key"]:message.get("content","")})
    return {entry["messages_key"]:out} if out else None
def _instruction(entry,payload):
    messages=list(payload.get("messages") or ())
    system=messages.pop(0)["content"] if messages and messages[0].get("role")=="system" else ""
    if len(messages)!=2 or messages[0].get("role")!="user" or messages[1].get("role")!="assistant":return None
    fields=entry["fields"];out={}
    if system:out[fields["system"]]=system
    out.update({fields["instruction"]:messages[0]["content"],fields["input"]:"",fields["output"]:messages[1]["content"]})
    return out
def _preference_messages(entry,payload):
    fields=entry["fields"];roles=entry["roles"]
    return {fields["prompt"]:[{"role":roles["user"],"content":payload["prompt"]}],fields["chosen"]:[{"role":roles["assistant"],"content":payload["chosen"]}],fields["rejected"]:[{"role":roles["assistant"],"content":payload["rejected"]}]}
def _text(entry,payload):return {entry["fields"]["text"]:payload["text"]} if payload.get("text") else None
_SHAPES={"messages":_messages,"instruction":_instruction,"preference_messages":_preference_messages,"text":_text}
def adapt(framework_id,payload):
    entry=get(framework_id)
    return _SHAPES[entry["shape"]](entry,payload)
