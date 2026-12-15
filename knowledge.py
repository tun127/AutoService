from core import *
import math
def graph(model_id,edition,words,exclude):
    from neo4j import GraphDatabase
    with GraphDatabase.driver(env('NEO4J_URI'),auth=(env('NEO4J_USER'),env('NEO4J_PASSWORD')),connection_timeout=5) as driver:
        records,_,_=driver.execute_query("""
        MATCH (s:Symptom {model:$m,edition:$e})-[r:MAY_CAUSE]->(p:Cause)
        WHERE any(alias IN s.aliases WHERE size(alias)>1 AND $words CONTAINS alias)
          AND r.approved=true AND NOT p.name IN $exclude
        RETURN DISTINCT p.name AS cause,r.source AS source,r.condition AS condition,
          r.document AS document,r.page AS page,r.statement AS text,r.priority AS priority
        ORDER BY priority DESC LIMIT 12""",m=model_id,e=edition,words=words,exclude=exclude)
        return [r.data() for r in records if r['source'] and r['text']]
def embed(texts):
    return localapi('/api/embed',dict(model=os.getenv('EMBEDDING','bge-m3:latest'),input=texts))['embeddings']
def client():
    from pymilvus import MilvusClient
    return MilvusClient(uri=env('MILVUS_URI'),token=env('MILVUS_TOKEN'),timeout=8)
def docs(m,e,q):
    mil=client()
    try:
        where='model == '+json.dumps(m,ensure_ascii=False)+' and edition == '+json.dumps(e,ensure_ascii=False)+' and approved == true'
        pool={}
        for field,x,metric in [('sparse',q,'BM25'),('dense',embed([q])[0],'COSINE')]:
            hits=mil.search(collection_name=env('COLLECTION'),data=[x],anns_field=field,filter=where,limit=25,search_params={'metric_type':metric},output_fields=['source','text','document','page','condition','standard','dependency','cause','authority','purpose'])[0]
            for rank,h in enumerate(hits,1):
                d=pool.setdefault(h['id'],dict(h['entity'],rrf=0))
                d['rrf']+=1/(60+rank)
        return sorted(pool.values(),key=lambda d:-d['rrf'])
    finally:mil.close()
def cosine(a,b):
    return sum(x*y for x,y in zip(a,b))/(math.sqrt(sum(x*x for x in a)*sum(y*y for y in b)) or 1)
def rank(q,rows):
    unique={}
    for x in rows:
        key=tuple(x.get(k) for k in ['source','page','text','condition','standard','dependency','purpose'])
        unique.setdefault(key,x)
    rows=list(unique.values())
    if not rows:return []
    emb=embed([q]+[x['text'] for x in rows])
    def group(i):return tuple(rows[i].get(k) for k in ('condition','standard','dependency','purpose','cause'))
    selected=[];left=list(range(len(rows)))
    while left and len(selected)<20:
        def score(i):
            redundancy=max([cosine(emb[i+1],emb[j+1]) for j in selected if group(i)==group(j)] or [0])
            return .65*cosine(emb[0],emb[i+1])-.35*redundancy
        best=max(left,key=score);left.remove(best);selected.append(best)
    r=httpx.post(env('CROSS_ENCODER_URL'),json={'query':q,'texts':[rows[i]['text'] for i in selected]},timeout=25,trust_env=False)
    r.raise_for_status()
    scored=[]
    for item in r.json():
        i=selected[int(item['index'])]
        scored.append(dict(rows[i],score=float(item['score'])))
    return sorted(scored,key=lambda x:-x['score'])
def gate(rows,cause,purpose):
    threshold=float(env('RERANK_THRESHOLD'))
    top=[d for d in rows if d.get('authority')=='manual' and d.get('purpose')==purpose and d.get('cause')==cause and d.get('standard') and d.get('condition') and d.get('page') and d['score']>=threshold][:5]
    ids={d['source'] for d in top}
    if not top or not all(not d.get('dependency') or d['dependency'] in ids for d in top):return []
    return top
def evidence(s,cause,purpose):
    q=' '.join([s['model'],s['edition'],s['symptom'],cause,purpose,s.get('observation','')])
    pool=[dict(r,authority='relation') for r in s.get('links',[]) if r['cause']==cause]
    for extra in ('',' 适用前提 判据 单位 相关步骤'):
        if s.get('rounds',0)>=10:break
        s['rounds']=s.get('rounds',0)+1
        pool.extend(docs(s['model'],s['edition'],q+extra))
        ranked=rank(q,pool)
        hit=gate(ranked,cause,purpose)
        if hit:return hit
    return []

