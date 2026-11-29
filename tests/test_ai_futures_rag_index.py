import os,sys,unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _isolate
from Cores.Services.ai_futures import contracts,profiles,service
from Cores.Services.ai_futures.converters import rag
def index_row(documents):
    payload={"format":rag.INDEX_FORMAT,"format_version":rag.INDEX_FORMAT_VERSION,"counts":{"documents":len(documents),"chunks":sum(item["chunk_count"] for item in documents),"skipped":0},"token_estimate":{"documents":sum(item["tokens"] for item in documents),"chunks":99},"documents":documents}
    return contracts.OutputRow(profiles.RAG,rag.INDEX_PATH,"json",payload,tuple(item["id"] for item in documents),"rag-index",None,None)
def document_row(record_id):
    return contracts.OutputRow(profiles.RAG,rag.DOCUMENTS_PATH,"jsonl",{"id":record_id},(record_id,),record_id,None,10)
def chunk_row(record_id,tokens):
    return contracts.OutputRow(profiles.RAG,rag.CHUNKS_PATH,"jsonl",{"parent_id":record_id},(record_id,),record_id,None,tokens)
class RebuildRagIndexTests(unittest.TestCase):
    def test_the_index_keeps_only_documents_and_chunks_that_survive_isolation(self):
        documents=[{"id":"note-a","tokens":10,"chunk_count":2},{"id":"note-b","tokens":20,"chunk_count":3},{"id":"note-c","tokens":30,"chunk_count":1}]
        surviving=[document_row("note-a"),chunk_row("note-a",4),chunk_row("note-a",5),document_row("note-b"),chunk_row("note-b",7)]
        rebuilt=service.rebuild_rag_index(index_row(documents),surviving)
        self.assertEqual(("note-a","note-b"),rebuilt.record_ids)
        self.assertEqual([("note-a",2),("note-b",1)],[(item["id"],item["chunk_count"]) for item in rebuilt.payload["documents"]])
        self.assertEqual({"documents":2,"chunks":3,"skipped":0},rebuilt.payload["counts"])
        self.assertEqual({"documents":30,"chunks":16},rebuilt.payload["token_estimate"])
        self.assertEqual(rag.INDEX_PATH,rebuilt.path)
    def test_nothing_changes_when_every_row_survives(self):
        documents=[{"id":"note-a","tokens":10,"chunk_count":1}]
        original=index_row(documents)
        rebuilt=service.rebuild_rag_index(original,[document_row("note-a"),chunk_row("note-a",8)])
        self.assertEqual(original.payload["documents"],rebuilt.payload["documents"])
        self.assertEqual(original.payload["counts"],rebuilt.payload["counts"])
if __name__=="__main__":unittest.main()
