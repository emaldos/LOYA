CATEGORIES=("identity","infrastructure","organisation","location","evidence","network","other")
CATEGORY_LABELS={"identity":"Identity","infrastructure":"Infrastructure","organisation":"Organisation","location":"Location","evidence":"Evidence","network":"Network","other":"Other"}
CATEGORY_HINTS={"identity":"Who is who: people, accounts, handles, emails and phones","infrastructure":"What runs where: domains, hosts, addresses and certificates","organisation":"Who belongs to what: works for, member of, owns","location":"Where: lives at, seen at, office","evidence":"Where it was found: documents, images, breaches and findings","network":"Scan data: devices, their open ports and services, and the subnets they sit in","other":"Links with no layer yet"}
RELATION_CATEGORY={"has_email":"identity","has_phone":"identity","has_account":"identity","uses_username":"identity","same_as":"identity","resolves_to":"infrastructure","announced_by":"infrastructure","issued_for":"infrastructure","runs_service":"network","in_segment":"network","in_domain":"infrastructure","works_on":"infrastructure","works_for":"organisation","member_of":"organisation","owns_domain":"organisation","registered_to":"organisation","lives_at":"location","seen_at":"location","located_at":"location","office_at":"location","authored":"evidence","appears_in":"evidence","mentions":"evidence","affects":"evidence","found_on":"evidence","found_in":"evidence","image_of":"evidence","document_of":"evidence","source_of":"evidence"}
def category(relation):return RELATION_CATEGORY.get(str(relation or "").strip().lower(),"other")
def decorate(edge):
    edge["category"]=category(edge.get("relation"))
    if edge.get("created_by")=="ai":edge["suggested"]=True
    return edge
def counts(edges):
    out={}
    for edge in edges:
        name=edge.get("category") or category(edge.get("relation"))
        out[name]=out.get(name,0)+1
    return [{"id":name,"label":CATEGORY_LABELS[name],"hint":CATEGORY_HINTS[name],"count":out[name]} for name in CATEGORIES if out.get(name)]
