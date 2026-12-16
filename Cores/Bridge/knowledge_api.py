from Cores.Services import knowledge_service as _knowledge
def _field(request,key,default=None):return request.get(key,default) if isinstance(request,dict) else default
class KnowledgeAPI:
    def packs(self):return _knowledge.packs()
    def pack(self,request=None,query="",filters=None,offset=0,limit=None):
        if isinstance(request,dict):return _knowledge.pack(request.get("pack"),request.get("query",""),request.get("filters"),request.get("offset",0),request.get("limit"))
        return _knowledge.pack(request,query,filters,offset,limit)
    def search(self,request=None,limit=None):
        if isinstance(request,dict):return _knowledge.search(request.get("query",""),request.get("limit"))
        return _knowledge.search(request,limit)
    def os_match(self,request=None):return _knowledge.os_match(_field(request,"os","") if isinstance(request,dict) else request)
    def user(self):return _knowledge.user_state()
    def favourite(self,request=None):
        if not isinstance(request,dict):raise ValueError("Name the pack and the item.")
        return _knowledge.set_favourite(request.get("pack"),request.get("id"),request.get("on",True) is not False)
    def site_save(self,request=None):return _knowledge.save_site(request)
    def site_delete(self,request=None):return _knowledge.delete_site(_field(request,"id") if isinstance(request,dict) else request)
