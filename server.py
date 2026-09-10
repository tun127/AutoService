from fastapi import FastAPI,Request,Depends
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from flow import *
import logging
api=FastAPI(title='衡途 · 售后协同',docs_url=None,redoc_url=None,openapi_url=None)
api.add_middleware(TrustedHostMiddleware,allowed_hosts=os.getenv('HOSTS','127.0.0.1,localhost,testserver').split(','))
@api.middleware('http')
async def headers(req,call):
    if int(req.headers.get('content-length','0'))>12000000:return JSONResponse({'detail':'请求过大'},413)
    r=await call(req)
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; base-uri 'none'"})
    return r
def principal(request:Request):
    token=request.headers.get('Authorization','')
    require(token.startswith('Bearer '),'请登录',401)
    with connect() as c:u=one(c,'select subject,role from staff where digest=%s and enabled',digest(token[7:]))
    require(u,'凭据无效或已撤销',401)
    return u
def allow(u,*roles):require(u['role'] in (*roles,'admin'),'当前角色无此权限',403)
@api.get('/')
def home():return FileResponse(ROOT/'index.html')
@api.get('/ui.js')
def js():return FileResponse(ROOT/'ui.js',media_type='text/javascript')
@api.get('/api/state')
def state(u=Depends(principal)):
    with connect() as c:
        res={'user':u,'configured':{k:bool(os.getenv(k)) for k in ('NEO4J_URI','MILVUS_URI','CROSS_ENCODER_URL','RERANK_THRESHOLD','OCR_URL','ASR_URL','YOLO_URL','VLM_URL')}}
        if u['role'] in ('admin','desk'):
            res['cars']=allrows(c,'select * from vehicle order by ref limit 500')
            res['slots']=allrows(c,'select * from capacity where starts>now() and not exists(select from reservation where slot=capacity.id) order by starts limit 300')
        if u['role'] in ('admin','desk','repair'):
            res['jobs']=allrows(c,"""select id,vehicle,service,topic,km,phase,rev,body->>'model' model,body->>'symptom' symptom,created from orders order by (closed is null) desc,created desc limit 250""")
        if u['role'] in ('after','admin','review'):
            res['cases']=allrows(c,'select * from publications order by updated desc limit 100')
            res['reports']=allrows(c,'select * from analysis order by created desc limit 12')
            res['completed']=allrows(c,"select id,topic,closed,body->>'cause' cause from orders where phase='closed' order by closed desc limit 200")
        return res
@api.get('/api/jobs/{job}')
def details(job:uuid.UUID,u=Depends(principal)):
    allow(u,'desk','repair','after')
    with connect() as c:
        j=one(c,'select * from orders where id=%s',job);require(j,'工单不存在',404)
        if u['role']=='after':require(j['phase']=='closed','仅限完结工单',403)
        j['slots']=allrows(c,'select * from capacity join reservation on slot=id where job=%s',job)
        j['events']=allrows(c,'select action,revision,at from audit where job=%s order by seq',job)
        if u['role']=='desk':j['body']={k:j['body'].get(k) for k in ('model','symptom','prices','possible_repeat','history_refs')}
        j['allowed']=actions(j['phase'])
        if j['phase']=='expert':
            reviewer=j['body'].get('reviewer')
            j['allowed']=(['claim'] if not reviewer else ['return_case'] if reviewer==u['subject'] else []) if u['role']=='admin' else []
        return j
def schedule(c,j,d):
    c.execute('delete from reservation where job=%s',(j,))
    bay=one(c,"select * from capacity where id=%s and kind='bay' and starts>now() for update",uid(d['bay']))
    require(bay,'请选择有效检修时段')
    for k in ('bay','tow'):
        if not d.get(k):continue
        sl=one(c,'select * from capacity where id=%s and kind=%s and starts>now() for update',uid(d[k]),k)
        require(sl and (k=='bay' or sl['ends']<=bay['starts']),'拖车需在检修开始前结束')
        c.execute('insert into reservation values(%s,%s,%s)',(sl['id'],j,k))
def run_graph(c,thread,inp):
    cfg={'configurable':{'thread_id':thread},'recursion_limit':28}
    g=pipeline().compile(checkpointer=PostgresSaver(c))
    out=g.invoke(inp,cfg,durability='sync')
    if out.get('__interrupt__'):
        snap=g.get_state(cfg,subgraphs=True)
        value=snap.tasks[0].state.values
        return dict(value,wait_id=out['__interrupt__'][0].id)
    return out
def command(c,u,a,d,rid):
    who=u['subject']
    if a in ('vehicle','capacity','tariff'):
        allow(u)
        if a=='vehicle':
            c.execute('insert into vehicle values(%s,%s,%s,%s)',(txt(d['ref'],60),txt(d['model']),txt(d['edition']),dt.date.fromisoformat(d['delivered'])))
        if a=='capacity':
            k=d['kind'];r=txt(d['resource']);lock(c,k+r)
            start,end=[dt.datetime.fromisoformat(d[x]) for x in ('starts','ends')]
            require(start.tzinfo and end.tzinfo and end>start>dt.datetime.now(dt.timezone.utc),'请选择将来时段')
            require(not one(c,'select 1 from capacity where resource=%s and kind=%s and starts<%s and ends>%s',r,k,end,start),'资源时段重叠',409)
            c.execute('insert into capacity values(%s,%s,%s,%s,%s)',(rid,k,r,start,end))
        if a=='tariff':
            c.execute('insert into tariff values(%s,%s,%s,%s,%s,%s,%s) on conflict(model,topic,scope) do update set low=excluded.low,high=excluded.high,minutes=excluded.minutes,expires=excluded.expires',(txt(d['model']),txt(d['topic']),txt(d['scope']),int(d['low']),int(d['high']),int(d['minutes']),dt.date.fromisoformat(d['expires'])))
        return {'ok':True}
    if a in ('talk','create'):
        allow(u,'desk')
        ref=txt(d['vehicle'],60)
        car=one(c,'select * from vehicle where ref=%s',ref);require(car,'未核验购车记录',404)
        if a=='talk':
            key=uid(d.get('draft') or rid);lock(c,key)
            old=one(c,'select * from drafts where id=%s and actor=%s and expires>now()',key,who)
            if d.get('draft'):require(old and old['rev']==d['rev'] and old['body']['vehicle']==ref,'草稿过期或车辆已变化',409)
            b=old['body'] if old else {'vehicle':ref}
            out=run_graph(c,'desk:'+key,dict(role='desk',body=b,task=dict(vehicle=ref,model=car['model'],message=txt(d['message']),confirmed={k:b.get(k) for k in ('service','symptom','topic','km','preferred')},offered=b.get('offers',[])[:10])))
            b=out['body']
            rev=one(c,"insert into drafts values(%s,%s,1,%s,now()+interval '24 hours') on conflict(id) do update set rev=drafts.rev+1,body=excluded.body returning rev",key,who,Jsonb(b))
            return dict(draft=key,rev=rev['rev'],body=b,reply=out['result']['reply'])
        require(d.get('confirm') is True,'需确认预约')
        service=d['service'];topic='周期保养' if service=='保养' else txt(d['topic'],100);require(service in ['故障维修','保养'])
        if service=='保养':topic='周期保养'
        lock(c,ref)
        if d.get('draft'):
            draft=one(c,'select * from drafts where id=%s and actor=%s and expires>now() for update',uid(d['draft']),who)
            require(draft and draft['body']['vehicle']==ref and draft['rev']==d['rev'],'草稿已变更',409)
        dup=one(c,"select id from orders where vehicle=%s and service=%s and topic=%s and phase not in ('closed','cancelled')",ref,service,topic)
        if dup:return dict(job=str(dup['id']),existing=True)
        prev=allrows(c,"select id,topic,closed,(closed>=now()-interval '30 days' and topic=%s) recent from orders where vehicle=%s and phase='closed' order by closed desc limit 20",topic,ref)
        b=dict(vehicle=ref,model=car['model'],edition=car['edition'],service=service,symptom=txt(d['symptom']),history_refs=prev,possible_repeat=any(x['recent'] for x in prev) and service!='保养',desk=dict(status='已交接',draft=d.get('draft')),prices=allrows(c,'select * from tariff where model=%s and topic=%s and expires>=current_date',car['model'],topic))
        c.execute("insert into orders(id,vehicle,topic,service,phase,km,body) values(%s,%s,%s,%s,'waiting',%s,%s)",(rid,ref,topic,service,int(d['km']),Jsonb(b)))
        schedule(c,rid,d)
        if d.get('draft'):c.execute('delete from drafts where id=%s',(d['draft'],))
        return dict(job=rid,rev=0)
    if a=='analyse':
        allow(u,'after')
        start=dt.date.fromisoformat(d['start']);end=dt.date.fromisoformat(d['end'])+dt.timedelta(days=1)
        require(0<(end-start).days<=731)
        task=dict(question=txt(d['question']),model=txt(d['model']) if d.get('model') else '',start=str(start),end=str(end))
        out=run_graph(c,'after:'+rid,dict(role='after',task=task))['result']
        out['scope']=task
        c.execute('insert into analysis(id,actor,report) values(%s,%s,%s)',(rid,who,Jsonb(out)))
        return dict(report=out)
    if a in ('approve','reject'):
        allow(u,'review')
        case=one(c,"update publications set reviewer=%s,status=%s,updated=now() where id=%s and status='pending' and editor<>%s returning job",who,'approved' if a=='approve' else 'rejected',uid(d['case']),who)
        require(case,'待审核案例不存在或不能自审',409)
        return dict(job=str(case['job']))
    key=uid(d['job']);j=one(c,'select * from orders where id=%s for update',key)
    require(j and j['rev']==d['rev'],'版本已变化，请刷新',409)
    p=j['phase'];b=j['body']
    if a=='case':
        allow(u,'after');require(p=='closed' and b.get('cause'),'仅支持已确认故障')
        record={k:b[k] for k in ['model','edition','symptom','cause','work','retest','records']}
        checksum=digest(json.dumps([b[k] for k in ('model','edition','cause','work','retest')]))
        c.execute("insert into publications(id,job,status,editor,record,checksum) values(%s,%s,'pending',%s,%s,%s)",(rid,key,who,Jsonb(record),checksum))
        return dict(job=key)
    if a in ('reschedule','cancel'):
        allow(u,'desk');require(p=='waiting','仅待到店可变更',409)
        if a=='cancel':
            c.execute('delete from reservation where job=%s',(key,));p='cancelled'
        else:schedule(c,key,d)
    else:
        if a in ('claim','return_case','correct_triage'):allow(u,'admin')
        else:allow(u,'repair')
        if a=='arrive':
            require(p=='waiting','不能重复到店',409)
            inp=dict(role='repair',phase='waiting',body=b,task={})
        else:
            require(a in actions(p) and d.get('wait_id')==b.get('wait_id') and b.get('wait_id'),'无效或过期的等待实例',409)
            if a=='sign':require(d.get('confirm') is True,'技师须确认报告')
            vals=dict(action=a,candidate=d.get('candidate'),actor=who,note={'inspect_item':'技师选择候选查阅手册','claim':'接手技术复核','retry':'重新检索'}.get(a) or txt(d['note']),at=dt.datetime.now(dt.timezone.utc).isoformat(),source=d.get('source'),parts=[txt(x,80) for x in d.get('parts',[])][:30])
            inp=Command(resume={b['wait_id']:vals})
        out=run_graph(c,'repair:'+key,inp)
        b=out['body'];b['wait_id']=out.get('wait_id');p=out['phase']
        if a=='sign':b['signed_by']=who
    c.execute("update orders set phase=%s,body=%s,rev=rev+1,closed=case when %s='closed' then now() else null end where id=%s",(p,Jsonb(b),p,key))
    return dict(job=key,phase=p,rev=j['rev']+1,wait_id=b.get('wait_id'))
@api.post('/api/{action}')
def execute(action:str,d:dict,u=Depends(principal)):
    try:
        rid=uid(d['request'])
        fingerprint=digest(json.dumps([u['subject'],action,d],sort_keys=True))
        with connect() as c:
            c.execute("set local lock_timeout='5s'")
            lock(c,rid)
            old=one(c,'select * from audit where request=%s',rid)
            if old:
                require(old['fingerprint']==fingerprint,'请求号冲突',409)
                return old['response']
            out=serial(command(c,u,action,d,rid))
            c.execute('insert into audit(job,actor,action,revision,request,response,fingerprint) values(%s,%s,%s,%s,%s,%s,%s)',(out.get('job'),u['subject'],action,out.get('rev'),rid,Jsonb(out),fingerprint))
            return out
    except HTTPException:raise
    except (psycopg.IntegrityError,psycopg.errors.LockNotAvailable):raise HTTPException(409,'资源冲突或约束不满足，操作未提交')
    except (KeyError,TypeError,ValueError):raise HTTPException(422,'检查必填项、编号或模型输出')
    except Exception as exc:
        logging.error("failed action=%s error=%s",action,type(exc).__name__)
        raise HTTPException(503,'服务暂不可用，事务未提交，请检查依赖后重试')

@api.post('/media/{job}/{kind}')
async def perceive(job:uuid.UUID,kind:str,request:Request,u=Depends(principal)):
    allow(u,'repair')
    require(kind in ('voice','scene','document','unknown'))
    data=bytearray()
    async for part in request.stream():
        data.extend(part);require(len(data)<=10000000,'文件过大',413)
    mime=request.headers.get('content-type','').split(';')[0]
    require(mime in (['audio/wav','audio/webm','audio/mpeg'] if kind=='voice' else ['image/png','image/jpeg']),'不支持该媒体格式')
    from fastapi.concurrency import run_in_threadpool
    def work():
        with connect() as c:
            require(one(c,"select 1 from orders where id=%s and phase not in ('closed','waiting','cancelled')",job),'工单不允许上传')
        def invoke(endpoint):
            url=env(endpoint+'_URL')
            require(url.startswith(('https://','http://127.0.0.1:')),'仅允许 HTTPS 或本机服务')
            r=httpx.post(url,files={'file':('input',bytes(data),mime)},headers={'Authorization':'Bearer '+env(endpoint+'_TOKEN')},timeout=40,trust_env=False)
            r.raise_for_status();return r.json()
        category=kind
        try:
            if category=='unknown':
                classification=invoke('VLM')
                category=classification['category']
                if category not in ('document','scene'):return {'text':txt(classification['text'])}
            res=invoke({'voice':'ASR','scene':'YOLO','document':'OCR'}[category])
            if category=='scene':
                require(res.get('model')=='yolov8s','模型版本不匹配')
                return {'text':txt('；'.join(f"{x['label']} ({float(x['confidence']):.2f})" for x in res['detections'][:12]))}
            return {'text':txt(res['text'])}
        except (KeyError,httpx.HTTPError,ValueError):raise HTTPException(502,'识别服务异常')
    return await run_in_threadpool(work)

