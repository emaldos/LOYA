import re
MARKUP_DECLARATION_LIMIT=1000
_MARKUP_DECLARATION_RX=re.compile(r"<!--[\s\S]*?(?:-->|\Z)|<![^>]*(?:>|\Z)")
def _has_unterminated_declaration(text):
    comment_start=text.rfind("<!--")
    if comment_start!=-1 and text.find("-->",comment_start+4)==-1:return True
    declaration_start=text.rfind("<!")
    return declaration_start!=-1 and text.find(">",declaration_start+2)==-1
def defuse_markup_declarations(text):
    if not text or "<!" not in text:return text
    if text.count("<!")<=MARKUP_DECLARATION_LIMIT and not _has_unterminated_declaration(text):return text
    return _MARKUP_DECLARATION_RX.sub("",text)
