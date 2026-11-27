import dataclasses,re
from datetime import datetime,timezone
from Cores import common_db as _common_db
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import registry as _registry
from Cores.Services.ai_futures.processors import common as _common
TABLE="AiReviewApprovals"
DECISIONS=(_models.REVIEW_APPROVED,_models.REVIEW_REJECTED,_models.REVIEW_QUARANTINED)
DATASET_KEY_RX=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
SOURCE_KEY_MAX=512
APPROVED="review_approved"
APPROVAL_PENDING="approval_pending"
APPROVAL_STALE="approval_stale"
REVIEW_REJECTED="review_rejected"
REVIEW_QUARANTINED="review_quarantined"
NOT_REVIEWABLE="not_reviewable"
SOURCE_HASH_MISSING="source_hash_missing"
COLUMNS=("record_id","source_key","source_hash","content_hash","decision","decided_at")
def now():return datetime.now(timezone.utc).isoformat()
def clean_dataset_key(value):
    text=str(value or "").strip()
    if not DATASET_KEY_RX.match(text):raise ValueError("A dataset key is 1 to 128 letters, digits, dots, dashes, colons or underscores.")
    return text
def clean_record_id(value):
    if not _models.is_record_id(value):raise ValueError("That is not an AI Futures record id.")
    return value
def clean_hash(value,label):
    if not isinstance(value,str) or not re.match(_models.HASH_PATTERN,value):raise ValueError(f"The {label} must be a sha256: hash.")
    return value
def state_of(row,source_hash):
    if row is None:return _models.REVIEW_PENDING,False
    if row["source_hash"]!=source_hash:return _models.REVIEW_PENDING,True
    return row["decision"],False
class ApprovalStore(_contracts.ApprovalStore):
    def _rows(self,sql,parameters=()):
        with _common_db.connection() as connection:
            _common_db.ensure_schema(connection)
            return [dict(zip(COLUMNS,row)) for row in connection.execute(sql,parameters).fetchall()]
    def _write(self,statements):
        with _common_db.connection() as connection:
            _common_db.ensure_schema(connection)
            total=0
            for sql,parameters in statements:total+=max(connection.execute(sql,parameters).rowcount,0)
            return total
    def _row(self,dataset_key,record_id):
        rows=self._rows("SELECT "+",".join(COLUMNS)+" FROM "+TABLE+" WHERE dataset_key=? AND record_id=?",(clean_dataset_key(dataset_key),clean_record_id(record_id)))
        return rows[0] if rows else None
    def lookup(self,dataset_key,record_id,source_hash=None):
        row=self._row(dataset_key,record_id)
        if row is None:return None
        out=dict(row)
        out["stale"]=source_hash is not None and row["source_hash"]!=source_hash
        return out
    def status(self,dataset_key,record_id,source_hash):return state_of(self._row(dataset_key,record_id),source_hash)[0]
    def decide(self,dataset_key,record_id,source_hash,content_hash,decision,source_key=""):
        dataset_key=clean_dataset_key(dataset_key);record_id=clean_record_id(record_id)
        if decision==_models.REVIEW_PENDING:
            self._write([("DELETE FROM "+TABLE+" WHERE dataset_key=? AND record_id=?",(dataset_key,record_id))])
            return None
        if decision not in DECISIONS:raise ValueError("A review decision is approved, rejected, quarantined or pending.")
        source_hash=clean_hash(source_hash,"source hash");content_hash=clean_hash(content_hash,"content hash")
        source_key=str(source_key or "").strip()[:SOURCE_KEY_MAX]
        self._write([(upsert_sql(),(dataset_key,record_id,source_key,source_hash,content_hash,decision,now()))])
        return self.lookup(dataset_key,record_id,source_hash)
    def decide_record(self,dataset_key,record,decision):
        record=_common.as_record(record)
        if decision==_models.REVIEW_APPROVED and record.review_status in (_models.REVIEW_REJECTED,_models.REVIEW_QUARANTINED):raise ValueError("Rejected or quarantined records cannot be approved. Fix the source first.")
        source=record.source or {}
        return self.decide(dataset_key,record.id,source.get("source_hash"),record.content_hash or _models.content_hash(record),decision,source.get("key",""))
    def approve_source(self,dataset_key,source_key,records):
        dataset_key=clean_dataset_key(dataset_key)
        entry=_registry.decision(source_key)
        if entry.classification!=_registry.ELIGIBLE:raise ValueError("Only eligible sources can be approved in one step. Approve review records one by one.")
        statements=[];stamp=now()
        for record in records or ():
            record=_common.as_record(record)
            source=record.source or {}
            if _registry.decision(source.get("key")).key!=entry.key:raise ValueError("Every record must come from the source being approved.")
            if record.review_status in (_models.REVIEW_REJECTED,_models.REVIEW_QUARANTINED):continue
            statements.append((upsert_sql(),(dataset_key,clean_record_id(record.id),str(source.get("key") or "")[:SOURCE_KEY_MAX],clean_hash(source.get("source_hash"),"source hash"),clean_hash(record.content_hash or _models.content_hash(record),"content hash"),_models.REVIEW_APPROVED,stamp)))
        if not statements:return 0
        self._write(statements)
        return len(statements)
    def decisions(self,dataset_key):
        rows=self._rows("SELECT "+",".join(COLUMNS)+" FROM "+TABLE+" WHERE dataset_key=?",(clean_dataset_key(dataset_key),))
        return {row["record_id"]:row for row in rows}
    def counts(self,dataset_key):
        out={decision:0 for decision in DECISIONS}
        for row in self.decisions(dataset_key).values():out[row["decision"]]=out.get(row["decision"],0)+1
        return out
    def forget_record(self,dataset_key,record_id):return self._write([("DELETE FROM "+TABLE+" WHERE dataset_key=? AND record_id=?",(clean_dataset_key(dataset_key),clean_record_id(record_id)))])
    def forget(self,dataset_key):return self._write([("DELETE FROM "+TABLE+" WHERE dataset_key=?",(clean_dataset_key(dataset_key),))])
def upsert_sql():return "INSERT INTO "+TABLE+"(dataset_key,record_id,source_key,source_hash,content_hash,decision,decided_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(dataset_key,record_id) DO UPDATE SET source_key=excluded.source_key,source_hash=excluded.source_hash,content_hash=excluded.content_hash,decision=excluded.decision,decided_at=excluded.decided_at"
class ReviewGate(_contracts.Processor):
    name="review"
    def __init__(self,store=None):
        self.store=store if store is not None else ApprovalStore()
        self._snapshot_key=None
        self._snapshot=None
    def forget_snapshot(self):
        self._snapshot_key=None;self._snapshot=None
    def state(self,context,record_id,source_hash):
        load=getattr(self.store,"decisions",None)
        if not callable(load):
            status=self.store.status(context.dataset_key,record_id,source_hash)
            return status,False
        key=(context.export_id,context.dataset_key)
        if self._snapshot_key!=key:
            self._snapshot=load(context.dataset_key);self._snapshot_key=key
        return state_of(self._snapshot.get(record_id),source_hash)
    def process(self,record,context):
        record=_common.as_record(record)
        if record.review_status==_models.REVIEW_REJECTED:return _common.outcome(record,_contracts.REJECT,(NOT_REVIEWABLE,))
        if record.review_status==_models.REVIEW_QUARANTINED:return _common.outcome(record,_contracts.QUARANTINE,(NOT_REVIEWABLE,))
        source_hash=(record.source or {}).get("source_hash")
        if not source_hash:return _common.outcome(record,_contracts.QUARANTINE,(SOURCE_HASH_MISSING,))
        status,stale=self.state(context,record.id,source_hash)
        if status==_models.REVIEW_APPROVED:return _common.outcome(dataclasses.replace(record,review_status=_models.REVIEW_APPROVED),_contracts.ACCEPT,(APPROVED,))
        if status==_models.REVIEW_REJECTED:return _common.outcome(record,_contracts.REJECT,(REVIEW_REJECTED,))
        if status==_models.REVIEW_QUARANTINED:return _common.outcome(record,_contracts.QUARANTINE,(REVIEW_QUARANTINED,))
        return _common.outcome(dataclasses.replace(record,review_status=_models.REVIEW_PENDING),_contracts.ACCEPT,(APPROVAL_STALE if stale else APPROVAL_PENDING,))
