"""Offline ingestion. Only reviewed, version-scoped extracts are accepted."""
from core import *
from knowledge import client,embed
from neo4j import GraphDatabase
import argparse
def create_index():
    from pymilvus import DataType,Function,FunctionType
    cl=client();name=env('COLLECTION')
    try:
        if cl.has_collection(name):return
        schema=cl.create_schema(auto_id=False,enable_dynamic_field=False)
        schema.add_field('id',DataType.VARCHAR,max_length=64,is_primary=True)
        for k in ('source','model','edition','condition','standard','dependency','document','page','cause','authority','purpose'):
            schema.add_field(k,DataType.VARCHAR,max_length=4096)
        schema.add_field('approved',DataType.BOOL)
        schema.add_field('text',DataType.VARCHAR,max_length=16000,enable_analyzer=True,analyzer_params={'type':'chinese'})
        schema.add_field('sparse',DataType.SPARSE_FLOAT_VECTOR)
        schema.add_field('dense',DataType.FLOAT_VECTOR,dim=len(embed(['dimension'])[0]))
        schema.add_function(Function(name='bm25',function_type=FunctionType.BM25,input_field_names=['text'],output_field_names=['sparse']))
        idx=cl.prepare_index_params()
        idx.add_index(field_name='dense',index_type='AUTOINDEX',metric_type='COSINE')
        idx.add_index(field_name='sparse',index_type='SPARSE_INVERTED_INDEX',metric_type='BM25')
        cl.create_collection(name,schema=schema,index_params=idx)
    finally:cl.close()
def write(d):
    row={k:txt(d[k],4000) for k in ('source','document','model','edition','cause','condition','standard','page','purpose','text','authority')}
    row.update(dependency=txt(d['dependency']) if d.get('dependency') else '',approved=True)
    require(row['purpose'] in ('diagnosis','procedure','case'))
    aliases=[txt(a,100) for a in d['aliases'] if len(a)>1]
    require(aliases,'缺少实体别名')
    row['id']=digest(json.dumps([row[k] for k in ('source','model','edition','page','purpose')]))
    row['dense']=embed([row['text']])[0]
    cl=client()
    try:
        cl.upsert(collection_name=env('COLLECTION'),data=[row])
    finally:cl.close()
    with GraphDatabase.driver(env('NEO4J_URI'),auth=(env('NEO4J_USER'),env('NEO4J_PASSWORD'))) as drv:
        drv.execute_query("""
        MERGE (s:Symptom {model:$m,edition:$e,canonical:$alias})
        SET s.aliases=$aliases
        MERGE (p:Cause {model:$m,edition:$e,name:$cause})
        MERGE (s)-[r:MAY_CAUSE {id:$key}]->(p)
        SET r.approved=true,r.statement=$statement,r.source=$source,r.condition=$condition,
            r.page=$page,r.document=$doc,r.priority=$priority
        """,m=row['model'],e=row['edition'],alias=aliases[0],aliases=aliases,cause=row['cause'],key=row['id'],source=row['source'],condition=row['condition'],page=row['page'],doc=row['document'],priority=2 if row['authority']=='manual' else 1,statement=row['text'])
def publish_cases():
    while True:
        with connect() as c:
            item=one(c,"select * from publications where status='approved' and reviewer<>editor order by updated for update skip locked limit 1")
            if not item:break
            d=item['record']
            write(dict(model=d['model'],edition=d['edition'],cause=d['cause'],source='case-'+str(item['id']),purpose='case',authority='case',document='案例 v'+str(item['version']),page='1',aliases=[d['symptom']],condition=d['symptom'],standard=d['retest'],text='；'.join([d['symptom'],d['cause'],d['work'],d['retest']])))
            c.execute("update publications set status='published',updated=now() where id=%s",(item['id'],))
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['init','manual','cases'])
    parser.add_argument('--file')
    args=parser.parse_args()
    if args.mode=='init':create_index()
    if args.mode=='manual':
        for line in Path(args.file).read_text('utf-8-sig').splitlines():
            if not line.strip():continue
            data=json.loads(line)
            require(data.get('approved') is True and data.get('reviewer') and data['reviewer']!=data.get('editor') and data.get('editor'),'缺少独立审核')
            write(dict(data,authority='manual'))
    if args.mode=='cases':publish_cases()

