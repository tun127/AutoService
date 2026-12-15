import os
assert os.environ.get('AUTO_DB')=='autoaccept' and not os.getenv('DATABASE_URL')
from server import *
from fastapi.testclient import TestClient
bootstrap()
c=TestClient(api)
tokens={r:issue(r,'qa-'+r) for r in ['admin','repair','desk','after','review']}
def key():return str(uuid.uuid4())
def post(a,role='admin',code=200,**kw):
    d=dict(request=key());d.update(kw)
    r=c.post('/api/'+a,json=d,headers={'Authorization':'Bearer '+tokens[role]})
    assert r.status_code==code,(a,r.status_code,r.text)
    print(a,code,flush=True)
    return r.json()
assert c.get('/api/state').status_code==401
ref='QA-'+key()[:8]
post('vehicle',ref=ref,model='QA',edition='E',delivered='2026-01-02')
bay=key();now=dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=1)
post('capacity',request=bay,kind='bay',resource=ref,starts=now.isoformat(),ends=(now+dt.timedelta(hours=2)).isoformat())
d=dict(vehicle=ref,topic='保养',service='保养',symptom='更换耗材',km=40000,bay=bay,confirm=True)
r=post('create','desk',**d)
assert post('create','desk',**d)['existing']
post('arrive','desk',403,**r)
job=r['job']
r=post('arrive','repair',**r)
assert r['phase']=='authorization'
old=r
for a in ['authorize','record','fail','record','pass','sign']:
    args=dict(job=job,rev=r['rev'],wait_id=r['wait_id'],note='验收记录',confirm=True,request=key())
    r=post(a,'repair',**args)
    assert r==post(a,'repair',**args)
post('authorize','repair',409,job=job,rev=old['rev'],wait_id=old['wait_id'],note='重复')
assert r['phase']=='closed'
print('PASS')

post('analyse','after',start='2025-01-01',end='2027-01-01',question='分析各月故障趋势和零件分布')
post('talk','desk',vehicle=ref,message='四万公里，预约周期保养')

