import hashlib,random
from Cores.Services.ai_futures import contracts as _contracts
from Cores.Services.ai_futures import layout as _layout
from Cores.Services.ai_futures.quality import fingerprints as _fingerprints
PREVIOUS_OPTION="split_assignments"
HOLDOUT_PRIORITY=("test","validation","train")
def check_ratios(ratios):
    try:values=tuple(float(value) for value in ratios)
    except (TypeError,ValueError):raise ValueError("Split ratios are three numbers for train, validation and test.")
    if len(values)!=len(_layout.SPLITS) or any(value<0 for value in values) or abs(sum(values)-1.0)>1e-6:raise ValueError("Split ratios are three numbers of zero or more for train, validation and test that add up to 1.")
    return values
def fallback_group(row):
    if row.group_key:return str(row.group_key)
    if row.record_ids:return "records:"+"|".join(sorted(str(item) for item in row.record_ids))
    return "payload:"+hashlib.sha256(_fingerprints.row_text(row.payload).encode("utf-8")).hexdigest()[:32]
class GroupedSplitter(_contracts.Splitter):
    def __init__(self,previous_assignments=None,near=True,threshold=_fingerprints.NEAR_THRESHOLD):
        self.previous_assignments=dict(previous_assignments or {})
        self.near=near
        self.threshold=threshold
        self.assignments={}
        self.clusters={}
        self.moved=()
    def _previous(self,context):
        merged=dict((getattr(context,"options",None) or {}).get(PREVIOUS_OPTION) or {})
        merged.update(self.previous_assignments)
        return {str(key):value for key,value in merged.items() if value in _layout.SPLITS}
    def assign(self,rows,context=None):
        rows=list(rows)
        ratios=check_ratios(getattr(context,"split_ratios",None) or _layout.DEFAULT_SPLIT_RATIOS)
        seed=getattr(context,"split_seed",_layout.DEFAULT_SPLIT_SEED)
        seed=_layout.DEFAULT_SPLIT_SEED if seed is None else int(seed)
        previous=self._previous(context)
        targets=[index for index,row in enumerate(rows) if _layout.SPLIT_PLACEHOLDER in str(row.path)]
        groups=DisjointSetOfGroups()
        group_of={}
        record_owner={}
        exact_owner={}
        near_index=_fingerprints.NearIndex(self.threshold)
        for index in targets:
            row=rows[index]
            group=fallback_group(row)
            group_of[index]=group
            groups.add(group)
            for record_id in row.record_ids or ():
                if record_id in record_owner:groups.union(group,record_owner[record_id])
                else:record_owner[record_id]=group
            text=_fingerprints.row_text(row.payload)
            key=_fingerprints.exact_key(text)
            if key is None:continue
            if key in exact_owner:groups.union(group,exact_owner[key])
            else:exact_owner[key]=group
            if self.near:
                for match in near_index.add(group,_fingerprints.sketch(text)):groups.union(group,match)
        sizes={}
        for index in targets:
            root=groups.find(group_of[index])
            sizes[root]=sizes.get(root,0)+1
        members={}
        for group in groups.items():members.setdefault(groups.find(group),[]).append(group)
        cluster_split={}
        moved=[]
        for root,group_list in members.items():
            known={previous[group] for group in group_list if group in previous}
            if known:
                chosen=next(split for split in HOLDOUT_PRIORITY if split in known)
                cluster_split[root]=chosen
                moved.extend(group for group in group_list if group in previous and previous[group]!=chosen)
        totals=sum(sizes.values())
        filled={split:0 for split in _layout.SPLITS}
        for root,split in cluster_split.items():filled[split]+=sizes.get(root,0)
        fresh=sorted(root for root in members if root not in cluster_split)
        random.Random(seed).shuffle(fresh)
        goals={split:ratio*totals for split,ratio in zip(_layout.SPLITS,ratios)}
        for root in fresh:
            open_splits=[split for split in _layout.SPLITS if goals[split]>0] or [_layout.SPLITS[0]]
            chosen=max(open_splits,key=lambda split:(goals[split]-filled[split],-_layout.SPLITS.index(split)))
            cluster_split[root]=chosen
            filled[chosen]+=sizes.get(root,0)
        for index in targets:rows[index].split=cluster_split[groups.find(group_of[index])]
        self.assignments={group:cluster_split[root] for root,group_list in members.items() for group in group_list}
        self.clusters={root:tuple(sorted(group_list)) for root,group_list in members.items()}
        self.moved=tuple(sorted(moved))
        return rows
    def counts(self,rows):
        out={}
        for row in rows:
            if row.split in _layout.SPLITS:
                per_profile=out.setdefault(row.profile_id,{split:0 for split in _layout.SPLITS})
                per_profile[row.split]+=1
        return out
class DisjointSetOfGroups(_fingerprints.DisjointSet):
    def add(self,item):self.find(item)
    def items(self):return list(self.parent)
