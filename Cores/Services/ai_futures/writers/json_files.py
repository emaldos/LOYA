import json
from Cores.Services.ai_futures.writers import base as _base
def _dump(payload,indent=2):return json.dumps(_base.json_value(payload),ensure_ascii=False,indent=indent,allow_nan=False)
def _indented(text):return "\n".join("  "+line for line in text.split("\n"))
class JsonWriter(_base.StreamWriter):
    file_format="json"
    def encode(self,handle,payload):
        text=_dump(payload)
        if handle.rows==0:
            handle.state["first"]=text
            return b""
        if handle.rows==1:
            first=handle.state.pop("first")
            return ("[\n"+_indented(first)+",\n"+_indented(text)).encode("utf-8")
        return (",\n"+_indented(text)).encode("utf-8")
    def tail(self,handle):
        if handle.rows==0:return b"null\n"
        if handle.rows==1:return (handle.state.pop("first")+"\n").encode("utf-8")
        return b"\n]\n"
