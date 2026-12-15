from server import *
if os.getenv('AUTO_DB')!='autopreview' or os.getenv('DATABASE_URL'):raise SystemExit('preview only')
with connect() as c:
    assert one(c,'select current_database() n')['n']=='autopreview'
bootstrap()
def key():return str(uuid.uuid4())
now=dt.datetime.now().astimezone()
base=(now+dt.timedelta(days=1)).replace(hour=9,minute=0,second=0,microsecond=0)
models=['远行 X7','云驰 E6','岚川 S3','星途 T5']
items=[('空调制冷','出风温度偏高','冷凝器渗漏','更换冷凝器'),('车窗升降','左前窗升降卡顿','升降器磨损','更换升降器'),('发动机抖动','冷车怠速抖动','点火线圈异常','更换点火线圈'),('启动困难','停放后启动困难','蓄电池容量下降','更换蓄电池'),('空调制冷','制冷效果间歇下降','风门响应异常','修复风门机构'),('周期保养','到期保养','', '完成保养清单')]
with connect() as c:
    lock(c,'seed')
    if one(c,'select 1 from orders'):raise SystemExit('preview already seeded')
    for i in range(24):
        c.execute("insert into vehicle values(%s,%s,'预览版',current_date-800)",(f'PV-{1001+i}',models[i%4]))
    for m in models:
        for topic,lo,hi,time in [('周期保养',380,580,90),('空调制冷',100,200,60),('发动机抖动',120,240,60),('车窗升降',80,150,45),('启动困难',100,160,60)]:
            c.execute("insert into tariff values(%s,%s,%s,%s,%s,%s,current_date+30)",(m,topic,'测试 · '+('基础保养' if topic=='周期保养' else '仅初检'),lo,hi,time))
    slots=[]
    for day in range(4):
        for h in [0,2,5,7]:
            for kind,res in [('bay','A01'),('bay','B02'),('tow','救援车 01')]:
                start=base+dt.timedelta(days=day,hours=h-(2 if kind=='tow' else 0))
                sid=key()
                c.execute("insert into capacity values(%s,%s,%s,%s,%s)",(sid,kind,res,start,start+dt.timedelta(hours=2)))
                if kind=='bay':slots.append(sid)
    for i in range(40):
        v=i%18
        m=models[v%4]
        topic,sym,cause,work=items[(i%18)%6]
        closed=now-dt.timedelta(days=(i*5//6)+1,hours=i%4)
        b=dict(model=m,edition='预览版',service='故障维修' if cause else '保养',symptom=sym,work=work,retest='复测通过（测试）',parts=[cause] if cause else [],records=[dict(action='record',note=work),dict(action='pass',note='复测通过')],advice='已签认 · 测试记录')
        if cause:b['cause']=cause
        j=key()
        c.execute("insert into orders values(%s,%s,%s,%s,'closed',%s,5,%s,%s,%s)",(j,f'PV-{1001+v}',topic,b['service'],26000+v*4210-i*120,Jsonb(b),closed-dt.timedelta(hours=5),closed))
        if i<2:
            c.execute("insert into publications(id,job,status,editor,record,checksum) values(%s,%s,'pending','preview-analyst',%s,%s)",(key(),j,Jsonb(b),digest(j)))
    u={'subject':'preview-seed','role':'admin'}
    for i in range(9):
        task=dict(vehicle=f'PV-{1001+i}',km=38000+i*4510,service='保养' if i<5 else '故障维修',topic='周期保养' if i<5 else items[i-5][0],symptom='周期保养 · 核对耗材与保养记录' if i<5 else items[i-5][1],confirm=True,bay=slots[i+8] if i<5 else slots[i-5])
        j=key()
        r=command(c,u,'create',task,j)
        for a in ['arrive','authorize','record','pass'][:[4,3,2,1,2,0,0,0,0][i]]:
            r=command(c,u,a,dict(r,note={'authorize':'客户已确认基础保养范围','record':'完成保养项目并核对清单','pass':'复检通过，等待技师签字'}.get(a,'到店')),key())
            c.execute("insert into audit(job,actor,action,revision,request,response,fingerprint) values(%s,'preview-seed',%s,%s,%s,%s,'seed')",(j,a,r['rev'],key(),Jsonb(r)))
    c.execute("delete from reservation where job in (select id from orders where phase<>'waiting')")
    print(allrows(c,'select phase,count(*) from orders group by phase'))
(PRIVATE/'preview.key').write_text(issue('admin','preview-admin'))


