from Cores.Services.ai_futures.writers import base as _base
class TextWriter(_base.StreamWriter):
    file_format="txt"
    def encode(self,handle,payload):
        text=_base.text_value(payload).strip("\n")
        return (("\n" if handle.rows else "")+text+"\n").encode("utf-8")
class MarkdownWriter(TextWriter):
    file_format="md"
