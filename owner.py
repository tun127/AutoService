from server import execute, ROOT, api as staff_api
from core import *
from fastapi import FastAPI,Request,Depends
from fastapi.responses import FileResponse,JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
import hmac
testing=os.getenv('AUTO_DB')=='autoaccept' and bool(os.getenv('AUTO_TEST_KEY')) and os.getenv('AUTO_TEST_REF','').startswith('WEB-')
if (os.getenv('AUTO_DB')!='autopreview' and not testing) or os.getenv('DATABASE_URL'):raise RuntimeError('Preview only')
api=FastAPI(openapi_url=None,docs_url=None,redoc_url=None)
api.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','testserver'])
CAR=os.environ['AUTO_TEST_REF'] if testing else 'PV-1009'
KEY=os.environ['AUTO_TEST_KEY'] if testing else (PRIVATE/'owner.key').read_text().strip()
def person(request:Request):
    require(hmac.compare_digest(request.headers.get('Authorization','').encode(),('Bearer '+KEY).encode()),'请从车主专属入口打开',401)
    return dict(role='desk',subject='owner-'+digest(CAR)[:16])
@api.middleware('http')
async def secure(request,call_next):
    r=await call_next(request)
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; style-src 'self' 'unsafe-inline'; base-uri 'none'"})
    return r
@api.get('/')
def html():return FileResponse(ROOT/'owner.html')
@api.get('/owner.js')
def js():return FileResponse(ROOT/'owner.js',media_type='text/javascript')
@api.get('/portal-info')
def info():return dict(name='service',preview=True,scope='owner')
def view(c):
    label=one(c,'select model from vehicle where ref=%s',CAR)
    require(label,'车辆暂未绑定',403)
    jobs=allrows(c,"""select o.id,o.topic,o.phase,o.rev,o.service,o.km, 
        (select starts from capacity join reservation on slot=capacity.id where job=o.id and capacity.kind='bay') visit,
        (select starts from capacity join reservation on slot=capacity.id where job=o.id and capacity.kind='tow') tow
        from orders o where vehicle=%s and phase not in ('closed','cancelled') order by created desc""",CAR)
    for j in jobs:
        for s in allrows(c,'select id,capacity.kind,starts,ends from capacity join reservation on slot=id where job=%s and starts>now()',j['id']):
            j[s['kind']+'Slot']=s
    slots=allrows(c,"""select id,kind,starts,ends from capacity where starts>now() and not exists(select from reservation where slot=capacity.id) order by starts limit 120""")
    return dict(model=label['model'],jobs=jobs,slots=slots)
@api.get('/mine')
def mine(u=Depends(person)):
    with connect() as c:return view(c)
@api.post('/chat')
def chat(d:dict,u=Depends(person)):
    msg=txt(d.get('message',''))
    with connect() as c:
        car=one(c,'select model from vehicle where ref=%s',CAR)
        topics=[r['topic'] for r in allrows(c,'select distinct topic from tariff where model=%s and expires>=current_date',car['model'])]
        prior={}
        if d.get('draft'):
            row=one(c,'select body from drafts where id=%s and actor=%s and expires>now()',uid(d['draft']),u['subject'])
            require(row,'会话过期，请重新咨询',409)
            prior=row['body']
    args=dict(request=str(uuid.uuid4()),vehicle=CAR,message=msg,draft=d.get('draft'),rev=d.get('rev'))
    out=execute('talk',args,u)
    body=out['body']
    try:
        x=model('你是车主接待助手。根据前文和本轮确定服务类别。无法启动、打不着火属于启动困难。只补充里程或问拖车时保留前文。回复只给车主一句有帮助的下一步建议，不诊断、不反问、不报价、不承诺预约，不要求判断部件。',{'前文':prior.get('symptom'),'本轮':msg,'现象':body.get('symptom')},{'topic':topics+['其他检修'],'tip':None,'tow':['需要','不需要','未提及']})
    except Exception:raise HTTPException(503,'助手暂时无法分类，请重新开始咨询')
    topic=x['topic']
    with connect() as c:
        price=one(c,"select low,high,minutes from tariff where model=%s and topic=%s and expires>=current_date order by low limit 1",car['model'],topic)
    return dict(draft=out['draft'],rev=out['rev'],topic=topic,tip=x['tip'],km=body.get('km'),symptom=body.get('symptom',''),price=price,tow=x['tow'])
@api.post('/booking')
def booking(d:dict,u=Depends(person)):
    require(d.get('confirm') is True,'请确认预约信息')
    with connect() as c:
        existing=None
        if d.get('job'):
            existing=one(c,"select id,rev,phase from orders where vehicle=%s and id=%s",CAR,uid(d['job']))
            require(existing and existing['phase']=='waiting','该预约无法修改',403)
            require(existing['rev']==d.get('version'),'预约已更新，请刷新',409)
        if d.get('cancel'):
            require(existing,'请先选择预约')
            return execute('cancel',dict(request=uid(d['request']),job=str(existing['id']),rev=existing['rev']),u)
        require(d.get('bay'),'请选择到店时间')
        args=dict(request=uid(d['request']),bay=uid(d['bay']),tow=uid(d['tow']) if d.get('tow') else None)
        if existing:
            return execute('reschedule',dict(args,job=str(existing['id']),rev=existing['rev']),u)
        topic=txt(d.get('topic',''),100)
        require(topic=='其他检修' or one(c,'select 1 from tariff t join vehicle v on v.model=t.model where v.ref=%s and t.topic=%s and expires>=current_date',CAR,topic),'请先描述用车需求')
        require(str(d.get('km','')).isdigit() and int(d['km'])<=9999999,'请补充正确的里程数')
        return execute('create',dict(args,vehicle=CAR,topic=topic,service='保养' if topic=='周期保养' else '故障维修',km=int(d['km']),symptom=txt(d.get('symptom','')),draft=d.get('draft'),rev=d.get('rev'),confirm=True),u)

