import os
from Cores.Services import notes_service as _notes_service
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.adapters import base as _base
ATTACHMENTS_KEY="dir:Attachments"
NOTE_IMAGES_KEY="dir:NoteImages"
NOTES_KEY="db:Notes"
TEXT_EXTENSIONS=("txt","md","log","csv","tsv","json","xml","yaml","yml","ini","conf","cfg","nmap","gnmap","nessus")
IMAGE_EXTENSIONS=("png","jpg","jpeg","gif","webp","bmp")
TEXT_LIMIT=1024*1024
def extension(name):return os.path.splitext(name)[1].lstrip(".").lower()
def file_kind(name):
    found=extension(name)
    if found in TEXT_EXTENSIONS:return "text"
    if found in IMAGE_EXTENSIONS:return "image"
    return None
def read_text(path):
    if os.path.getsize(path)>TEXT_LIMIT*4:return None
    with open(path,"rb") as handle:raw=handle.read()
    raw=_notes_service.attachment_bytes(raw)
    if len(raw)>TEXT_LIMIT or b"\x00" in raw:return None
    try:return raw.decode("utf-8")
    except UnicodeDecodeError:return None
def sorted_entries(folder):
    try:return sorted(os.listdir(folder))
    except OSError:return []
class AttachmentDerivativesAdapter(_base.BaseAdapter):
    source_keys=(ATTACHMENTS_KEY,NOTE_IMAGES_KEY)
    record_types=("attachment_derivative",)
    def count_records(self,context):return None
    def records_for(self,key,context):
        _registry.require_readable(key,context.include_review)
        if key==NOTE_IMAGES_KEY:
            yield from self.note_images(key,context);return
        root=_base.data_path("Attachments")
        for folder in sorted_entries(root):
            directory=os.path.join(root,folder)
            if not folder.isdigit() or os.path.islink(directory) or not os.path.isdir(directory) or not _registry.is_readable("dir:Attachments/"+folder,context.include_review):continue
            for name in sorted_entries(directory):
                context.check_cancelled()
                path=os.path.join(directory,name)
                kind=file_kind(name)
                if os.path.islink(path) or not os.path.isfile(path) or kind is None:
                    self.skip("unsupported_file");continue
                row={"note_id":int(folder),"name":name,"kind":kind}
                if kind=="text":
                    body=read_text(path)
                    if body is None:
                        self.skip("unreadable_text");continue
                    row["text"]=body
                fields=self.project(key,row)
                relationships=_base.Relationships()
                if context.selected(NOTES_KEY):relationships.add("part_of",_base.record_key("note",NOTES_KEY,folder))
                yield self.emit("attachment_derivative",key,folder+"/"+name,fields,name,fields.get("text") or "","text",relationships=relationships.items,attributes={"kind":kind,"extension":extension(name),"derivative":"text" if kind=="text" else "metadata_only"})
    def note_images(self,key,context):
        root=_base.data_path("NoteImages")
        for name in sorted_entries(root):
            context.check_cancelled()
            path=os.path.join(root,name)
            if os.path.islink(path) or not os.path.isfile(path) or file_kind(name)!="image":
                self.skip("unsupported_file");continue
            fields=self.project(key,{"name":name,"kind":"image"})
            yield self.emit("attachment_derivative",key,name,fields,name,"","text",attributes={"kind":"image","extension":extension(name),"derivative":"metadata_only"})
