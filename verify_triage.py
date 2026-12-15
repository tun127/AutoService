from server import *
from unittest.mock import patch
assert os.getenv('AUTO_DB')=='autoaccept' and not os.getenv('DATABASE_URL')
with connect() as c:
 def startcase():
    global key,o
    key='repair:'+str(uuid.uuid4())
    o=run_graph(c,key,dict(role='repair',phase='waiting',body=dict(service='故障维修',model='T',edition='A',symptom='test'),task={}))
 def step(a,expected,note='test'):
    global o
    t=dict(action=a,note=note,actor='test',at='test',source='S')
    o=run_graph(c,key,Command(resume={o['wait_id']:t}))
    assert o['phase']==expected,(a,o['phase'],expected)
 with patch.dict(os.environ,{},clear=True):
    startcase()
    for i in range(5):step('observe','triage',str(i))
    step('retry','triage')
    assert not o['body'].get('unresolved')
    step('escalate','expert');step('claim','expert');step('return_case','triage')
    print('offline + 5 observations + expert roundtrip OK')
 def llm(task,data,fields):
    if 'guidance' in fields:return dict(guidance='test')
    return dict(action='inspect',candidate=fields['candidate'][0])
 with patch.dict(os.environ,{k:'test' for k in 'NEO4J_URI NEO4J_USER NEO4J_PASSWORD MILVUS_URI MILVUS_TOKEN COLLECTION CROSS_ENCODER_URL RERANK_THRESHOLD'.split()}),patch('flow.model',llm),patch('flow.kb.graph',side_effect=lambda m,e,s,x:[dict(cause='C')] if x else [dict(cause='A'),dict(cause='B')]) as graph,patch('flow.kb.evidence',return_value=[dict(source='S')]) as ev:
    startcase()
    for a,p in zip('confirm authorize record pass sign'.split(),'authorization work check report closed'.split()):step(a,p)
    assert graph.call_count==1
    startcase();step('exclude','diagnosis');assert graph.call_count==2
    step('exclude','diagnosis');assert graph.call_count==3 and o['body']['selected']=='C'
    step('confirm','authorization')
    startcase()
    for i in range(3):step('inconclusive','diagnosis' if i<2 else 'expert',str(i))
    step('claim','expert');step('return_case','triage')
    ev.return_value=[];startcase()
    assert o['phase']=='triage' and 'confirm' not in actions(o['phase']) and not o['body'].get('cause')
    print('normal + single recall + 3 inconclusive + missing evidence OK')
 c.rollback()
