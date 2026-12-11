from Cores.Services import history_chain as _history_chain
class HistoryChainAPI:
    def options(self):
        return _history_chain.options()
    def history(self,filters=None):
        return _history_chain.list_history(filters if isinstance(filters,dict) else {})
    def preview(self,request=None):
        return _history_chain.preview(request if isinstance(request,dict) else {})
    def create(self,request=None):
        return _history_chain.build(request if isinstance(request,dict) else {})
