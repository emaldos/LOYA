import json
from Cores.Services.ai_futures.writers import base as _base
class JsonlWriter(_base.StreamWriter):
    file_format="jsonl"
    def encode(self,handle,payload):return (json.dumps(_base.json_value(payload),ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8")
