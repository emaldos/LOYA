from Cores.Services.ai_futures.adapters import base as _base
QUICK_SPACE_KEY="doc:QuicSpace.json"
QUICK_SPACE_FILE="QuicSpace.json"
class QuickSpaceAdapter(_base.BaseAdapter):
    source_keys=(QUICK_SPACE_KEY,)
    record_types=("quick_space_item",)
    def count_records(self,context):
        self.check_access(context)
        if not context.selected(QUICK_SPACE_KEY):return 0
        return sum(1 for _record in self.records_for(QUICK_SPACE_KEY,context) if _record is not None)
    def records_for(self,key,context):
        document=_base.read_doc(context,key,QUICK_SPACE_FILE)
        if not isinstance(document,dict):
            if document is not None:self.skip("malformed_row")
            return
        fields=self.project(key,document)
        markup=_base.text(fields.get("html"))
        plain=_base.text(fields.get("text"))
        if markup.strip():content,content_format=markup,"html"
        elif plain.strip():content,content_format=plain,"text"
        else:return
        yield self.emit("quick_space_item",key,"quick_space",fields,"Quick Space",content,content_format)
