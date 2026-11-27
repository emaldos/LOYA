import json,os,re
SCHEMA_DIR=os.path.join(os.path.dirname(os.path.abspath(__file__)),"schemas")
SUPPORTED_KEYWORDS=("$schema","$id","$defs","$ref","title","description","type","enum","const","required","properties","additionalProperties","items","minItems","maxItems","uniqueItems","minLength","maxLength","pattern","minimum","maximum","anyOf")
_CACHE={}
def load_schema(name):
    if name not in _CACHE:
        with open(os.path.join(SCHEMA_DIR,name),"r",encoding="utf-8") as handle:_CACHE[name]=json.load(handle)
    return _CACHE[name]
def _type_ok(value,expected):
    if expected=="null":return value is None
    if expected=="boolean":return isinstance(value,bool)
    if expected=="integer":return isinstance(value,int) and not isinstance(value,bool)
    if expected=="number":return isinstance(value,(int,float)) and not isinstance(value,bool) and value==value and value not in (float("inf"),float("-inf"))
    if expected=="string":return isinstance(value,str)
    if expected=="array":return isinstance(value,list)
    if expected=="object":return isinstance(value,dict)
    return False
def _resolve(reference,root):
    if not reference.startswith("#/"):raise ValueError("Only local schema references are supported: "+reference)
    node=root
    for part in reference[2:].split("/"):node=node[part]
    return node
def validate(instance,schema,root=None,path="$"):
    root=schema if root is None else root
    errors=[]
    if "$ref" in schema:return validate(instance,_resolve(schema["$ref"],root),root,path)
    expected=schema.get("type")
    if expected is not None:
        options=expected if isinstance(expected,list) else [expected]
        if not any(_type_ok(instance,option) for option in options):return [f"{path}: expected {' or '.join(options)}"]
    if "const" in schema and instance!=schema["const"]:errors.append(f"{path}: must be {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:errors.append(f"{path}: {instance!r} is not one of {schema['enum']}")
    if "anyOf" in schema and not any(not validate(instance,option,root,path) for option in schema["anyOf"]):errors.append(f"{path}: matches none of the allowed shapes")
    if isinstance(instance,str):
        if "minLength" in schema and len(instance)<schema["minLength"]:errors.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(instance)>schema["maxLength"]:errors.append(f"{path}: longer than {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"],instance):errors.append(f"{path}: does not match {schema['pattern']}")
    if isinstance(instance,(int,float)) and not isinstance(instance,bool):
        if "minimum" in schema and instance<schema["minimum"]:errors.append(f"{path}: below {schema['minimum']}")
        if "maximum" in schema and instance>schema["maximum"]:errors.append(f"{path}: above {schema['maximum']}")
    if isinstance(instance,list):
        if "minItems" in schema and len(instance)<schema["minItems"]:errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance)>schema["maxItems"]:errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen=[json.dumps(item,sort_keys=True) for item in instance]
            if len(set(seen))!=len(seen):errors.append(f"{path}: items are not unique")
        if isinstance(schema.get("items"),dict):
            for position,item in enumerate(instance):errors.extend(validate(item,schema["items"],root,f"{path}[{position}]"))
    if isinstance(instance,dict):
        for name in schema.get("required",()):
            if name not in instance:errors.append(f"{path}: missing {name}")
        properties=schema.get("properties",{})
        extra=schema.get("additionalProperties",True)
        for name,value in instance.items():
            if name in properties:errors.extend(validate(value,properties[name],root,f"{path}.{name}"))
            elif extra is False:errors.append(f"{path}: unexpected field {name}")
            elif isinstance(extra,dict):errors.extend(validate(value,extra,root,f"{path}.{name}"))
    return errors
def unsupported_keywords(schema):
    found=set()
    def walk(node):
        if isinstance(node,dict):
            for name,value in node.items():
                if name not in SUPPORTED_KEYWORDS:found.add(name)
                if name in ("properties","$defs") and isinstance(value,dict):
                    for child in value.values():walk(child)
                elif name in ("items","additionalProperties") and isinstance(value,dict):walk(value)
                elif name=="anyOf" and isinstance(value,list):
                    for child in value:walk(child)
    walk(schema)
    return sorted(found)
