from Cores.Services.ai_futures.writers import base as _base
MISSING_LIBRARY="YAML output needs PyYAML, which is not installed. Choose JSON instead or install PyYAML."
def load_yaml():
    try:
        import yaml
    except ImportError:raise ValueError(MISSING_LIBRARY)
    return yaml
class YamlWriter(_base.StreamWriter):
    file_format="yaml"
    def open(self,staging_root,relative_path):
        yaml=load_yaml()
        handle=super().open(staging_root,relative_path)
        handle.state["yaml"]=yaml
        return handle
    def encode(self,handle,payload):
        text=handle.state["yaml"].safe_dump(_base.json_value(payload),sort_keys=False,allow_unicode=True,default_flow_style=False)
        return (("---\n" if handle.rows else "")+text).encode("utf-8")
    def tail(self,handle):
        if handle.rows==0:return b"null\n"
        return b""
