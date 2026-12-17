from Cores.Services import ai_knowledge_search as _knowledge_search
class AiKnowledgeAPI:
    def state(self):return _knowledge_search.state()
    def set_settings(self,values=None):return _knowledge_search.set_settings(values)
    def rebuild(self):return _knowledge_search.start_rebuild()
