from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt,Command
from core import *
import knowledge as kb

class State(TypedDict,total=False):
    role:str
    body:dict
    task:dict
    result:dict
    phase:str

def desk_plan(st):
    a=st['task']
    proposal=model('接待表单抽取。四万公里换算40000，六万换算60000。只补充明确内容，未提及输出空字符串。选时段保留原有问题。reply仅复述客户已说的事实，不问问题、不给价格、不承诺预约。',a,
        {'intent':['咨询','安排服务','选择时段','更正'],'service':['','故障维修','保养'],'symptom':None,'topic':None,'km':None,'preferred':None,'reply':None})
    return {'result':proposal}
def desk_tools(st):
    a=st['task'];out=st['result']
    body=st['body'].copy()
    if out['intent']!='选择时段':
        for k in ('service','symptom','topic','km'):
            if out[k] and (k!='km' or out[k].isdigit()):body[k]=out[k]
    if out['preferred']:body['preferred']=out['preferred']
    if body.get('service')=='保养':
        body['topic']='周期保养'
        if not body.get('symptom'):body['symptom']='周期保养'
    m=re.search(r'(\d+(?:\.\d+)?|[一二三四五六七八九两])\s*(万?)\s*(?:公里|km)',a['message'],re.I)
    if m:
        v=m[1].replace('两','二')
        body['km']=str(int(('零一二三四五六七八九'.index(v) if v in '一二三四五六七八九' else float(v))*(10000 if m[2] else 1)))
    body['missing']=[label for k,label in [('service','服务类型'),('km','里程'),('symptom','现场现象')] if not body.get(k)]
    with connect() as c:
        body['history']=allrows(c,"select id,topic,closed,body->>'cause' cause from orders where vehicle=%s and phase='closed' order by closed desc limit 8",a['vehicle'])
        body['prices']=allrows(c,'select scope,low,high,minutes from tariff where model=%s and topic=%s and expires>=current_date',a['model'],body.get('topic',''))
        slots=allrows(c,'select id,kind,starts,resource from capacity where starts>now() and not exists(select 1 from reservation where slot=capacity.id) order by starts limit 60')
    body['offers']=slots
    reply=out['reply']
    if not reply or re.search('请|吗|呢|[?？]|元|已预约|已安排|派车|已确定',reply):
        reply=' · '.join(str(body[k]) for k in ('service','symptom','preferred') if body.get(k))
    if body.get('km') and body['km'] not in reply:reply+='　里程 '+str(body['km'])+' km'
    if body['missing']:reply+='。还需补充：'+'、'.join(body['missing'])
    if not body['prices']:reply+='。未查到适用的核准价格，请由服务顾问核价。'
    return {'body':body,'result':{'reply':reply,'intent':out['intent']}}
def choose(st):
    try:return plan_repair(st)
    except (HTTPException,httpx.HTTPError,ValueError,KeyError):
        return pending(st['body'].copy(),'规划服务不可用，现场记录已保存，请稍后重试。')

def plan_repair(st):
    b=st['body'].copy()
    if b.get('unresolved',0)>=3:
        return {'body':dict(b,advice='三次有手册依据的检测仍无法判定，请专家复核',expert=True),'phase':'expert'}
    if b.get('retry_graph') or (not b.get('calls') and b.get('symptom')):
        b['plan']={'action':'graph'}
        return {'body':b}
    if b.get('calls') and not any(x['cause'] not in b.get('excluded',[]) for x in b.get('links',[])):
        return pending(b,'没有剩余候选，已保留复核意见。需人工复核，不能自动确诊。')
    options=['ask','history','graph'] if not b.get('links') else ['ask','history','inspect']
    if b.get('calls',0)>0:options=[x for x in options if x!='graph']
    if b.get('history_checked'):options.remove('history')
    causes=[r['cause'] for r in b.get('links',[]) if r['cause'] not in b.get('excluded',[])]
    if causes and b.get('records') and b['records'][-1]['action'] in ('observe','retry','exclude','inconclusive'):
        options=['inspect']
    decision=model('维修规划。可用信息足够时优先查图谱，已有候选则选择一个未排除项进行检查。缺信息向技师追问。不得编造手册和操作参数。',dict(车型=b['model'],现象=b['symptom'],候选=causes,观察=[r['note'] for r in b.get('records',[]) if r['action'] in ('observe','return_case','inconclusive')][-8:],历史=b.get('history')),
                   {'action':options,'candidate':causes or [''],'question':None})
    if decision['action']=='inspect':require(decision['candidate'] in causes,'候选已失效')
    b['plan']=decision
    return {'body':b}
def pending(b,msg):
    b['evidence']=[]
    return {'phase':'triage','body':dict(b,advice=msg,blocked=True)}

def search(st):
    try:return lookup(st)
    except Exception as exc:
        if isinstance(exc,HTTPException) and exc.status_code==409:raise
        import logging
        logging.error('repair lookup failed: %s',type(exc).__name__)
        return pending(st['body'].copy(),'检索或分析服务异常，请检查连接后重试。现场记录已保存。')

def lookup(st):
    b=st['body'].copy();p=b['plan'];action=p['action']
    b.pop('blocked',None)
    if action=='history':
        with connect() as c:b['history']=allrows(c,"select topic,body->>'cause' cause,body->>'work' work from orders where vehicle=%s and phase='closed' order by closed desc limit 5",b['vehicle'])
        b['history_checked']=True
        return {'body':b}
    if action=='graph':
        require(not b.get('calls') or (b['calls']==1 and b['links'] and all(x['cause'] in b['excluded'] for x in b['links'])),'不允许重复召回',409)
        if not all(os.getenv(x) for x in ('NEO4J_URI','NEO4J_USER','NEO4J_PASSWORD')):
            return pending(b,'图谱未接入，暂时无法生成候选。可继续记录现场情况，接入 Neo4j 后重试。')
        b['links']=kb.graph(b['model'],b['edition'],b['symptom']+' '+' '.join(r['note'] for r in b.get('records',[]) if r['action']=='observe')[-3000:],b.get('excluded',[]))
        b.pop('retry_graph',None)
        b['calls']=b.get('calls',0)+1
        if not b['links']:return {'phase':'expert','body':dict(b,advice='图库没有适用候选，转人工复核')}
        return {'body':b}
    if action=='inspect':
        b['selected']=p['candidate']
        if not all(os.getenv(x) for x in ('MILVUS_URI','MILVUS_TOKEN','COLLECTION','CROSS_ENCODER_URL','RERANK_THRESHOLD')):
            return pending(b,'手册检索或精排未配置，暂不能确认或排除。接入后重试。')
        b['evidence']=kb.evidence(b,b['selected'],'diagnosis')
        if b['evidence']:
            b['advice']=model('仅以手册片段说明下一步检查与适用前提，引用来源编号。不能给出确诊。',b['evidence'],{'guidance':None})['guidance']
            return {'phase':'diagnosis','body':b}
        return pending(b,'未检出适用判据，请补充工况后重试或申请复核。')
    else:b['advice']=p['question']
    return {'phase':'triage','body':b}
def wait(st):
    return {'task':interrupt(dict(phase=st['phase'],advice=st['body'].get('advice',''),actions=actions(st['phase'])))}
allowed={'triage':['inspect_item','observe','retry','escalate'],'diagnosis':['observe','exclude','confirm','inconclusive','escalate'],'expert':['claim','return_case','correct_triage'],'authorization':['authorize'],'work':['record'],'check':['fail','pass'],'report':['sign','fail']}
def actions(phase):return allowed.get(phase,[])
def apply_feedback(st):
    t=st['task'];b=st['body'].copy();phase=st['phase'];a=t['action']
    require(a in actions(phase),'本阶段不允许该操作',409)
    note=txt(t['note'])
    b['records']=b.get('records',[])+[dict(action=a,note=note,at=t['at'],candidate=b.get('selected'),sources=[x['source'] for x in b.get('evidence',[])])]
    if a=='correct_triage':
        old=b['records'][:-1]
        require(not b.get('calls') and not b.get('links') and b.get('expert') and len(old)>=3 and all(r['action']=='observe' for r in old),'仅限历史初诊误转')
        b.pop('expert',None);b['unresolved']=0;phase='plan'
    if a=='escalate':
        b['resume_phase']=phase;phase='expert';b['advice']='已申请复核，等待后台技术人员接单'
    if a=='claim':
        require(not b.get('reviewer'),'已接单',409)
        b['reviewer']=t['actor'];b['advice']='技术人员已接单，等待复核意见'
    if a=='return_case':
        require(b.get('reviewer')==t['actor'],'请由接单人提交复核意见',403)
        b.pop('reviewer');b.pop('expert',None);b['unresolved']=0
        phase=b.pop('resume_phase','triage')
        b['advice']='复核意见：'+note
        if phase=='triage' and b.get('links'):b['blocked']=False
        if not b.get('links') or all(x['cause'] in b.get('excluded',[]) for x in b['links']):
            b['evidence']=[];b['blocked']=True
    if a=='inspect_item':
        cause=t.get('candidate')
        require(cause and any(x['cause']==cause for x in b.get('links',[])) and cause not in b.get('excluded',[]),'候选已失效',409)
        b['plan']=dict(action='inspect',candidate=cause)
        b['records'][-1]['candidate']=cause
        phase='recall'
    if a=='retry':phase='plan'
    if a=='observe':
        b['observation']=note
        if not b.get('blocked'):phase='plan'
    if a in ('confirm','exclude','inconclusive'):
        require(b.get('evidence') and t.get('source') in [x['source'] for x in b['evidence']],'必须核对实测并选择适用引文')
        b['observation']=note
        try:current=kb.evidence(b,b['selected'],'diagnosis')
        except Exception:
            b['records'][-1]['action']='unverified'
            return pending(b,'手册复查失败，已保留检测记录，恢复后请重新核对。')
        if t['source'] not in [x['source'] for x in current]:
            b['advice']='实测补查未覆盖选定判据，不允许确认或排除'
            b['evidence']=current
            b['records'][-1]['action']='unverified'
            return pending(b,b['advice'])
        b['records'][-1]['confirmed_source']=t['source']
        b['records'][-1]['citation']=next(x for x in current if x['source']==t['source'])
        if a=='inconclusive':
            require(not any(r['action']==a and r['candidate']==b['selected'] and r['note']==note and r.get('confirmed_source')==t['source'] for r in b['records'][:-1]),'相同检测已经登记',409)
            b['unresolved']=b.get('unresolved',0)+1;phase='plan'
        if a=='exclude':
            b['unresolved']=0
            b['excluded']=b.get('excluded',[])+[b['selected']];b['evidence']=[]
            if all(x['cause'] in b['excluded'] for x in b['links']):
                if b['calls']==1:
                    b['retry_graph']=True;b['plan']={'action':'graph'};phase='recall'
                else:phase='expert';b['advice']='候选已耗尽，请人工复核'
            else:phase='plan'
        elif a=='confirm':
            b['unresolved']=0
            b['cause']=b['selected'];phase='authorization';b['advice']='拟定作业范围，请登记客户授权凭据'
    if a=='authorize':
        if b.get('cause'):
            guide=kb.evidence(b,b['cause'],'procedure')
            if not guide:
                b['advice']='缺少授权范围的维修规程，暂停施工，请转技术复核'
                b['resume_phase']='authorization'
                return {'phase':'expert','body':b}
            b['evidence']=guide
        b['authorization']=note;phase='work';b['advice']='限授权范围作业，登记措施与零件'
    if a=='record':
        b['work']=note;b['parts']=t.get('parts',[]);phase='check';b['advice']='记录复测工况、数值、判据及结果'
    if a=='fail':phase='work';b['advice']='复核未通过，按记录整改'
    if a=='pass':
        b['retest']=note;phase='report'
        b['report']={k:b.get(k) for k in ('model','edition','symptom','cause','authorization','work','parts','retest','records')}
        b['advice']='核对报告并签认'
    if a=='sign':phase='closed';b['advice']='已完结';b['signature']=note
    return {'phase':phase,'body':b}
def start(st):
    b=st['body'].copy()
    if b['service']=='保养':return {'phase':'authorization','body':dict(b,advice='请登记保养范围及授权凭据')}
    return {'phase':'plan'}
def analysis_plan(st):
    return {'result':model('售后主管问题拆解。选择主分析及是否需要检查关联工单。不得生成SQL。',st['task']['question'],{'focus':['高频故障','返修','趋势','零件'],'detail':['yes','no']})}
def analyse(st):
    a=st['task'];r=st['result']
    with connect() as c:
        rows=allrows(c,"""with history as (
          select id,topic,closed,km,body->>'model' model,body->>'cause' cause,body->'parts' parts,
          lag(closed) over(partition by vehicle,topic order by closed,id) prev,
          lag(id) over(partition by vehicle,topic order by closed,id) previous_job
          from orders where phase='closed' and service='故障维修')
          select model,cause,floor(km/10000.0) band,date_trunc('month',closed) AS month,count(*) n,
          count(*) filter(where closed-prev<=interval '30 days') repeats,
          (array_agg(id order by closed desc))[1:4] refs
          from history where closed>=%s and closed<%s and (%s='' or model=%s)
          group by model,cause,band,month order by n desc,month desc limit 201""",a['start'],a['end'],a['model'],a['model'])
        require(len(rows)<=200,'分组超过200，缩短时间或选择车型')
        r['groups']=rows
        if r['focus']=='零件':
            r['parts']=allrows(c,"""select part,count(*) n from orders cross join lateral jsonb_array_elements_text(body->'parts') part
                where closed>=%s and closed<%s and (%s='' or body->>'model'=%s) group by part order by n desc limit 20""",a['start'],a['end'],a['model'],a['model'])
        if r['focus']=='趋势':
            r['trends']=allrows(c,"""with m as (select date_trunc('month',closed) AS month,body->>'model' model,body->>'cause' cause,count(*) n from orders
                where service='故障维修' and closed>=%s and closed<%s and (%s='' or body->>'model'=%s) group by 1,2,3),
                pct as (select *,round(n/sum(n) over(partition by month,model),4) share from m)
                select a.*,b.share previous_share,a.share-b.share delta from pct a join pct b on a.model=b.model and a.cause=b.cause and a.month=b.month+interval '1 month'
                order by abs(a.share-b.share) desc limit 20""",a['start'],a['end'],a['model'],a['model'])
        if not rows:return {'result':dict(r,summary='筛选期无已完结故障工单')}
        follow=model('选择需要复核的分组编号，从0开始。不需复核填空。',dict(question=a['question'],groups=rows[:15]),{'index':['']+[str(i) for i in range(min(15,len(rows)))]})
        if follow['index'] or r['detail']=='yes':
            refs=rows[int(follow['index'] or 0)]['refs']
            r['drill']=allrows(c,"""select o.id,o.topic,o.body->'parts' parts,o.body->>'work' work,
              (select p.body->>'work' from orders p where p.vehicle=o.vehicle and p.topic=o.topic and p.closed<o.closed and p.closed>=o.closed-interval '30 days' order by p.closed desc limit 1) previous_work
              from orders o where o.id=any(%s::uuid[])""",refs)
        r['summary']=model('仅据样本作解释和后续核查建议，不推断因果或整车故障率。返修是同车同故障分类30日内再次完结。若截断说明仅前15组。',dict(question=a['question'],groups=rows[:15],parts=r.get('parts'),trends=r.get('trends'),details=r.get('drill'),total_groups=len(rows)),{'summary':None})['summary']
    return {'result':r}
def pipeline():
    g=StateGraph(State)
    for name,first,second in [('desk',desk_plan,desk_tools),('after',analysis_plan,analyse)]:
        sub=StateGraph(State)
        sub.add_node('plan',first);sub.add_node('tools',second)
        sub.add_edge(START,'plan');sub.add_edge('plan','tools');sub.add_edge('tools',END)
        g.add_node(name,sub.compile())
    r=StateGraph(State)
    for key,func in [('arrive',start),('plan',choose),('tools',search),('pause',wait),('feedback',apply_feedback)]:r.add_node(key,func)
    def route(s):
        if s['phase']=='closed':return END
        if s['phase']=='recall':return 'tools'
        return 'plan' if s['phase']=='plan' else 'pause'
    r.add_edge(START,'arrive');r.add_conditional_edges('arrive',route)
    r.add_conditional_edges('plan',lambda s:'pause' if s['phase'] in ('expert','triage') else 'tools')
    r.add_conditional_edges('tools',lambda s:'plan' if s['body']['plan']['action'] in ('history','graph') and s['phase'] not in ('expert','triage') else 'pause')
    r.add_edge('pause','feedback');r.add_conditional_edges('feedback',route)
    g.add_node('repair',r.compile())
    g.add_conditional_edges(START,lambda s:s['role'])
    for n in ('desk','repair','after'):g.add_edge(n,END)
    return g

