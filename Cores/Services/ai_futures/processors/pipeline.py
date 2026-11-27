import dataclasses
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures.processors import common as _common
from Cores.Services.ai_futures.processors import restricted as _restricted
@dataclasses.dataclass(frozen=True)
class ChainResult:
    record:object
    decision:str
    reasons:tuple
    stage:str
def default_processors(restricted=None,store=None):
    shared=_restricted.source(restricted)
    out=[]
    for name,component in _contracts.processor_classes():
        if component is None:raise ValueError(f"The AI Futures {name} step is not installed.")
        if name in ("secrets","provenance"):out.append(component(shared))
        elif name=="review":out.append(component(store))
        else:out.append(component())
    return out
class ProcessorChain:
    def __init__(self,processors=None,restricted=None,store=None):
        self.processors=list(processors) if processors is not None else default_processors(restricted,store)
    def process(self,record,context):
        record=_common.as_record(record)
        reasons=[];stage=""
        for processor in self.processors:
            stage=processor.name
            result=processor.process(record,context)
            record=result.record
            reasons.extend(stage+"."+reason for reason in result.reasons)
            if result.decision!=_contracts.ACCEPT:return ChainResult(record,result.decision,tuple(reasons),stage)
        return ChainResult(record,_contracts.ACCEPT,tuple(reasons),stage)
