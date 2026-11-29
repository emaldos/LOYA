import re
from Cores import elements as _elements
from Cores.Services import notes_service as _notes
from Cores.Services import targets_service as _targets
_CARD_TOKEN_RX=re.compile(r"(cmd:edit:|cmdcard:)([A-Za-z0-9_-]+)")
_IMAGE_TOKEN_RX=re.compile(r"cmdcard:([A-Za-z0-9_-]+)")
_OLD_NAMES=3
_NEW_NAMES=40
def _cards(content):return [_notes._decode_cmd_data(token) for token in _IMAGE_TOKEN_RX.findall(content)]
def _skeleton(content,notes):
    text=_notes.upgrade_legacy_content(_notes.apply_folds(content,[]))
    text=_notes.render_index_blocks(text,[])
    text=_notes.normalize_note_links(text,notes)
    return _CARD_TOKEN_RX.sub(r"\1",text),_cards(text)
def _names(skeleton,cards):
    found=set()
    for text in [skeleton]+[str(card.get("command","") or "") for card in cards]:found.update(span["key"] for span in _elements.parse(text))
    return found
def _renamed(content,old_names,new_name):return _targets._update_note_tokens(_elements.rename_in_markup(content,old_names,new_name),old_names,new_name)
def _renames(base,stored):
    before,after=_names(*base),_names(*stored)
    old_names=sorted(before-after)
    if not old_names or len(old_names)>_OLD_NAMES:return []
    return [(old_names,name) for name in (sorted(after-before) or sorted(after))[:_NEW_NAMES]]
def _command(card):return str(card.get("command","") or "").rstrip()
def _card_id(card):return _notes._norm(card.get("cid","")) or _notes._cmd_id(card)
def _rest(card):return {key:value for key,value in card.items() if key not in ("cid","command")}
def _marks_only(old,new):return _rest(old)==_rest(new) and _elements.plain(_command(old))==_elements.plain(_command(new))
def _card_changes(base_cards,stored_cards):
    if len(base_cards)!=len(stored_cards):return None
    changes={}
    for old,new in zip(base_cards,stored_cards):
        if _command(old)==_command(new) and _rest(old)==_rest(new):continue
        if not _marks_only(old,new):return None
        if changes.setdefault(_card_id(old),(_command(old),_command(new)))!=(_command(old),_command(new)):return None
    kept={_card_id(old) for old,new in zip(base_cards,stored_cards) if _command(old)==_command(new)}
    return None if kept&set(changes) else changes
def _put_cards(content,changes):
    found=set()
    def put(match):
        card=_notes._decode_cmd_data(match.group(2))
        change=changes.get(_card_id(card))
        if not change:return match.group(0)
        if _command(card) not in change:
            found.add(None);return match.group(0)
        found.add(_card_id(card))
        return match.group(1)+_notes._encode_cmd_data(dict(card,command=change[1],cid=_card_id(card)))
    text=_CARD_TOKEN_RX.sub(put,content)
    return text if found==set(changes) else None
def _merge_content(base,stored,mine,notes):
    if stored==mine:return mine
    stored_parts=_skeleton(stored,notes)
    for rename in [None]+_renames(_skeleton(base,notes),stored_parts):
        changed=lambda text:_renamed(text,*rename) if rename else text
        skeleton,cards=_skeleton(changed(base),notes)
        if skeleton!=stored_parts[0]:continue
        changes=_card_changes(cards,stored_parts[1])
        if changes is not None:return _put_cards(changed(mine),changes)
    return None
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
