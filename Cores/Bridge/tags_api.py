from Cores.Services import tags_service as _tags
def _list(value):
    if value is None:return []
    if isinstance(value,(list,tuple)):return list(value)
    return [value]
def legacy_row(entry):
    counts=entry.get("counts") or {}
    row=dict(entry)
    row["commands_notes"]=int(counts.get("command",0))
    row["linked"]=0
    row["notes_tagged"]=int(counts.get("note",0))
    return row
class TagsAPI:
    def bind(self,window):self._window=window
    def list(self):return [legacy_row(entry) for entry in _tags.catalog()]
    def catalog(self,kinds=None,workspace_id=None):return _tags.catalog(kinds,workspace_id)
    def kinds(self):return [{"kind":kind,"label":_tags.KIND_LABELS[kind],"linked":kind in _tags.LINKED_KINDS} for kind in _tags.KINDS]
    def of(self,kind,refs,workspace_id=None):return _tags.tags_of(kind,_list(refs),workspace_id)
    def set(self,kind,ref,tags,workspace_id=""):return _tags.set_tags(kind,ref,tags,workspace_id or "")
    def items(self,tags,kinds=None,match="any",include_archived=False):return _tags.items(_list(tags),kinds,match,None,bool(include_archived))
    def preview(self,tags):return _tags.preview(_list(tags))
    def rename(self,tags,new_tag,include_linked=True):return _tags.rename(_list(tags),new_tag,include_linked is not False)
    def merge(self,tags,new_tag,include_linked=True):return _tags.merge(_list(tags),new_tag,include_linked is not False)
    def delete(self,tags,include_linked=True):return _tags.delete(_list(tags),include_linked is not False)
    def colors(self):return _tags.colors()
    def set_color(self,tag,color):return _tags.set_color(tag,color)
    def set_description(self,tag,description):return _tags.set_description(tag,description)
