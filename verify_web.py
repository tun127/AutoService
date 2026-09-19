"""Run with .venv/Scripts/python verify_web.py from AutoService. Browser worker uses system Python."""
import os,sys,json,uuid,datetime as dt,subprocess,time,shutil,socket,secrets
from pathlib import Path
if os.getenv('DATABASE_URL') or os.getenv('AUTO_DB')!='autoaccept':raise RuntimeError('autoaccept only')
if len(sys.argv)>1 and sys.argv[1]=='browser':
 from playwright.sync_api import sync_playwright
 cfg=json.load(sys.stdin);ref=cfg['ref']
 with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge')
    def until(p,expr,arg=None):
        for _ in range(150):
            if p.evaluate(expr,arg):return
            p.wait_for_timeout(100)
        raise RuntimeError(expr,p.locator('#alert,#notice').first.inner_text()[:140])
    def page(role):
        p=browser.new_page();p.set_default_timeout(12000)
        p.on('dialog',lambda d:d.accept())
        p.on('pageerror',lambda e:print('JS error',e.message[:100],flush=True))
        p.goto(cfg[role][0]);p.evaluate("([k,v])=>sessionStorage.setItem(k,v)",['owner' if role=='owner' else 'session',cfg[role][1]])
        p.reload();return p
    def check(resp):
        r=resp.value
        assert r.ok,(r.status,r.text()[:180])
        return r.json()
    def click(p,a,note=None):
        if note:p.fill('#note',note)
        with p.expect_response('**/api/'+a,timeout=240000) as resp:p.click('[data-act="'+a+'"]')
        out=check(resp)
        until(p,'!pending')
        print(a,out.get('phase','OK'),flush=True);return out
    o=page('owner')
    until(o,'!!state')
    for msg in ['车启动不了，需要检修','里程为500公里，需要拖车，初检多少钱？']:
        o.fill('#message',msg)
        with o.expect_response('**/chat',timeout=210000) as resp:o.press('#message','Enter')
        d=check(resp);until(o,'!busy')
        print('Qwen chat',d['topic'],d['km'],flush=True)
    assert d['topic']=='启动困难' and d['price'] and o.input_value('#km')=='500' and o.input_value('#sym')
    o.select_option('#tow',cfg['tow']);o.select_option('#bay',cfg['bay'])
    with o.expect_response('**/booking') as resp:o.click('#submit')
    job=check(resp)['job'];o.wait_for_selector('[data-edit]')
    print('booked',job,flush=True)
    o.reload();until(o,"state && state.jobs.length===1 && !!state.jobs[0].tow")
    t=page('technician')
    def select(p):
        p.locator('[data-act="job:'+job+'"]').first.click()
        until(p,'id=>job?.id===id&&!pending',arg=job)
    select(t)
    r=click(t,'arrive')
    if r['phase']=='triage':r=click(t,'inspect_item')
    assert r['phase']=='diagnosis',t.inner_text('#detail')[:280]
    click(t,'escalate','请求技术复核')
    m=page('manager');select(m)
    click(m,'claim')
    click(m,'return_case','请核对验收手册及检测记录')
    t.reload();select(t)
    assert '请核对验收手册' in t.inner_text('#detail')
    t.select_option('#source',index=1)
    for a,phase in [('confirm','authorization'),('authorize','work'),('record','check'),('fail','work'),('record','check'),('pass','report'),('sign','closed')]:
        assert click(t,a,'验收记录 '+a)['phase']==phase
    o.reload();until(o,'state && !state.jobs.length')
    m.reload();select(m)
    m.fill('#model',ref);m.fill('#question','统计不同里程段的故障分布')
    report=click(m,'analyse')['report']
    assert report['summary'] and any(job in x['refs'] and int(x['band'])==0 for x in report['groups'])
    print('PASS report contains original job and mileage band',flush=True)
    browser.close()
 sys.exit()
from core import *
if len(sys.argv)>1:
 import uvicorn
 role=sys.argv[1]
 if role=='owner':
    import owner
    app=owner.api
 else:
    os.environ['AUTO_PORTAL']=role
    import portals
    app=portals.api
    if role=='technician':
        import knowledge
        for k in 'NEO4J_URI NEO4J_USER NEO4J_PASSWORD MILVUS_URI MILVUS_TOKEN COLLECTION CROSS_ENCODER_URL RERANK_THRESHOLD'.split():os.environ[k]='fixture'
        knowledge.graph=lambda m,e,s,x:[dict(cause='测试部件异常',source='T1')]
        knowledge.evidence=lambda b,c,k:[dict(source='T1',document='验收专用资料',page='1',text='验收测试，仅用于流程验证。请核对测试读数。')]
 uvicorn.run(app,host='127.0.0.1',port=int(sys.argv[2]),log_level='error',access_log=False)
 sys.exit()
bootstrap()
ref='WEB-'+uuid.uuid4().hex[:8]
cfg={'ref':ref}
now=dt.datetime.now(dt.timezone.utc)
endpoint=os.getenv('OLLAMA','http://127.0.0.1:11439').rstrip('/')
if endpoint not in ('http://127.0.0.1:11439','http://127.0.0.1:11434'):raise RuntimeError('Local Ollama only')
os.environ.update(AUTO_TEST_REF=ref,AUTO_TEST_KEY=secrets.token_urlsafe(32),OLLAMA=endpoint,LLM='qwen2.5:latest')
with connect() as c:
 c.execute('insert into vehicle(ref,model,edition,delivered) values(%s,%s,%s,current_date)',(ref,ref,'E'))
 c.execute("insert into tariff values(%s,'启动困难','初检',80,180,60,current_date+5)",(ref,))
 for k,h in [('tow',1),('bay',3)]:
    cfg[k]=str(uuid.uuid4())
    c.execute('insert into capacity values(%s,%s,%s,%s,%s)',(cfg[k],k,ref,now+dt.timedelta(hours=h),now+dt.timedelta(hours=h+1)))
procs=[]
try:
 for role,typ in [('owner',None),('technician','repair'),('manager','admin')]:
    with socket.socket() as sk:sk.bind(('127.0.0.1',0));port=sk.getsockname()[1]
    url='http://127.0.0.1:'+str(port)+'/'
    cfg[role]=[url,issue(typ,ref+'-'+typ) if typ else os.environ['AUTO_TEST_KEY']]
    proc=subprocess.Popen([sys.executable,'-X','utf8',__file__,role,str(port)],creationflags=subprocess.CREATE_NO_WINDOW)
    procs.append(proc)
    for i in range(100):
        if proc.poll()!=None:raise RuntimeError(role)
        try:
            if httpx.get(url+'portal-info',trust_env=False).is_success:break
        except httpx.HTTPError:pass
        time.sleep(.2)
    else:raise TimeoutError(role)
 python=shutil.which('python') or sys.executable
 subprocess.run([python,'-X','utf8',__file__,'browser'],input=json.dumps(cfg).encode(),check=True,timeout=660)
finally:
 for p in procs:
    if p.poll()==None:p.terminate()
    p.wait()
 with connect() as c:c.execute('update staff set enabled=false where subject in (%s,%s)',(ref+'-admin',ref+'-repair'))

