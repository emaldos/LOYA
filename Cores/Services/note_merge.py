import re
from Cores import elements as _elements
from Cores.Services import notes_service as _notes
_CARD_TAG_RX=re.compile(r'(<a\b[^<>]*\bhref="cmd:edit:|<img\b[^<>]*\bsrc="cmdcard:)([A-Za-z0-9_-]+)',re.I)
_CARD_IMAGE_RX=re.compile(r'<img\b[^<>]*\bsrc="cmdcard:([A-Za-z0-9_-]+)',re.I)
_LINK_TAG_RX=re.compile(r'(<a\b[^<>]*\bhref=")(notelink:[A-Za-z0-9_-]+)',re.I)
def _comparable(content,notes):
    text=_notes.render_index_blocks(_notes.apply_folds(content,[]),[])
    return _LINK_TAG_RX.sub(lambda match:match.group(1)+_notes.normalize_note_links(match.group(2),notes),text)
def _command(card):return str(card.get("command","") or "").rstrip()
def _card_id(card):return _notes._norm(card.get("cid","")) or _notes._cmd_id(card)
def _rest(card):return {key:value for key,value in card.items() if key not in ("cid","command")}
def _marks_only(old,new):return _rest(old)==_rest(new) and _elements.plain(_command(old))==_elements.plain(_command(new))
def _mark_changes(base,stored):
    old_tokens,new_tokens=_CARD_IMAGE_RX.findall(base),_CARD_IMAGE_RX.findall(stored)
    if len(old_tokens)!=len(new_tokens):return None
    swaps={};marks={}
    for old_token,new_token in zip(old_tokens,new_tokens):
        if swaps.setdefault(old_token,new_token)!=new_token:return None
        old,new=_notes._decode_cmd_data(old_token),_notes._decode_cmd_data(new_token)
        if old_token!=new_token and not _marks_only(old,new):return None
        change=(_command(old),_command(new))
        if marks.setdefault(_card_id(old),change)!=change:return None
    if _CARD_TAG_RX.sub(lambda match:match.group(1)+swaps.get(match.group(2),match.group(2)),base)!=stored:return None
    return {card_id:change for card_id,change in marks.items() if change[0]!=change[1]}
def _copies(content,changes):
    found=[_card_id(_notes._decode_cmd_data(token)) for token in _CARD_IMAGE_RX.findall(content)]
    return {card_id:found.count(card_id) for card_id in changes}
def _with_marks(content,changes):
    found=set()
    def put(match):
        card=_notes._decode_cmd_data(match.group(2))
        change=changes.get(_card_id(card))
        if not change:return match.group(0)
        if _command(card) not in change:
            found.add(None);return match.group(0)
        found.add(_card_id(card))
        return match.group(1)+_notes._encode_cmd_data(dict(card,command=change[1],cid=_card_id(card)))
    text=_CARD_TAG_RX.sub(put,content)
    return text if found==set(changes) else None
def _merge_content(base,stored,mine,notes):
    if stored==mine:return mine
    changes=_mark_changes(_comparable(base,notes),_comparable(stored,notes))
    if changes is None or _copies(mine,changes)!=_copies(base,changes):return None
    return _with_marks(mine,changes)
def _merge_field(base,stored,mine):
    if mine==base:return stored
    return mine if stored in (base,mine) else None
def merge(base,stored,mine,dbp):
    if not all(isinstance(base.get(key),str) for key in ("name","group","tags","content")):return None
    old=[_notes._norm(base[key]) for key in ("name","group","tags")]
    fields=[_merge_field(*parts) for parts in zip(old,[_notes._norm(value) for value in stored[:3]],mine[:3])]
    if None in fields:return None
    content=_merge_content(base["content"],stored[3] or "",mine[3],_notes._load_notes(dbp,True))
    return None if content is None else (*fields,content)
