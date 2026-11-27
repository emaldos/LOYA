from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures.adapters import base as _base
CHATS_KEY="doc:ai_sessions/*.json"
CHATS_PATTERN="ai_sessions/*.json"
INDEX_FILE="ai_sessions/index.json"
ROLE_LIMIT=20
class AiChatsAdapter(_base.BaseAdapter):
    source_keys=(CHATS_KEY,)
    record_types=("ai_chat",)
    def concrete_keys(self,context):return tuple(_base.doc_key(name) for name in _base.doc_names(CHATS_PATTERN) if name!=INDEX_FILE)
    def count_records(self,context):
        self.check_access(context)
        return len(self.primary_keys(context))
    def records_for(self,key,context):
        relative=key.split(":",1)[1]
        document=_base.read_doc(context,key,relative)
        if not isinstance(document,dict):
            self.skip("malformed_row");return
        fields=self.project(key,document)
        messages=[]
        for message in fields.get("messages") or []:
            if not isinstance(message,dict) or not isinstance(message.get("content"),str) or not message["content"].strip():continue
            messages.append({"role":_base.clip(message.get("role"),ROLE_LIMIT) or "user","content":message["content"]})
        if not messages:
            self.skip("empty_chat");return
        fields["messages"]=messages
        natural_key=_base.text(fields.get("id")).strip() or relative.rsplit("/",1)[1][:-5]
        roles={}
        for message in messages:roles[message["role"]]=roles.get(message["role"],0)+1
        yield self.emit("ai_chat",key,natural_key,fields,fields.get("title") or "AI chat",_models.canonical_json(messages),"json",attributes={"message_count":len(messages),"roles":roles},created_at=fields.get("created_at"),updated_at=fields.get("updated_at"))
