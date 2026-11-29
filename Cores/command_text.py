import html,re
from html.entities import html5 as _NAMES
_ENTITY=re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")
def _is_entity(entity):return entity[1]=="#" or entity[1:] in _NAMES
def decode(text):
    text="" if text is None else str(text)
    return _ENTITY.sub(lambda match:html.unescape(match.group(0)) if _is_entity(match.group(0)) else match.group(0),text) if "&" in text else text
def decode_with_places(text):
    shown=[];places=[];last=0
    def put(piece,start,step):
        shown.append(piece)
        places.extend(start+index*step for index in range(len(piece)))
    for match in _ENTITY.finditer(text):
        if not _is_entity(match.group(0)):continue
        put(text[last:match.start()],last,1)
        put(html.unescape(match.group(0)),match.start(),0)
        last=match.end()
    put(text[last:],last,1)
    places.append(len(text))
    return "".join(shown),places
