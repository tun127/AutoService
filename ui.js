const $=s=>document.getElementById(s),esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
let token=location.hash.slice(1)||sessionStorage.getItem('session'),db,tab,focusId,draft,job,pending=false
history.replaceState(null,'','/')
const phases={waiting:'待到店',triage:'初诊',diagnosis:'辅助诊断',authorization:'待授权',work:'维修指导',check:'维修自检',report:'技术报告',closed:'已完结',cancelled:'已取消',expert:'专家复核'}
const labels={inspect_item:'查阅候选手册',retry:'重新检索',unverified:'判据未通过',correct_triage:'校正初诊',claim:'接手复核',return_case:'提交意见并退回技师',inconclusive:'实测仍无法判定',arrive:'确认到店并启动维修',observe:'补充现场信息',exclude:'依据实测排除',confirm:'技师确认原因',authorize:'记录授权',record:'提交施工记录',fail:'退回整改',pass:'自检通过',sign:'签认并完结',escalate:'转专家',cancel:'取消预约',reschedule:'确认改期',case:'提交案例审核',approve:'审核通过',reject:'驳回'}
const btn=(a,t,c='')=>'<button type="button" class="'+c+'" data-act="'+esc(a)+'">'+esc(t)+'</button>'
const input=(id,name,type='text',v='')=>'<label for="'+id+'">'+name+'</label><input id="'+id+'" type="'+type+'" value="'+esc(v)+'">'
const box=(id,label,v='')=>'<label for="'+id+'">'+label+'</label><textarea rows=3 id="'+id+'">'+esc(v)+'</textarea>'
const select=(id,label,options)=>'<label for="'+id+'">'+label+'</label><select id="'+id+'">'+options.map(([v,t])=>'<option value="'+esc(v)+'">'+esc(t)+'</option>').join('')+'</select>'
const pre=x=>'<pre>'+esc(JSON.stringify(x,null,2))+'</pre>',card=(h,b)=>'<article><h2 class=brand>'+h+'</h2>'+b+'</article>',cols=(a,b)=>'<div class=cols><div>'+a+'</div><div>'+b+'</div></div>'
function msg(x,err=false){$('alert').innerHTML=x?'<div class="'+(err?'warn':'ok')+'">'+esc(x)+'</div>':''}
function vals(s){return Object.fromEntries(s.split(' ').map(k=>[k,$(k)?.value.trim()||'']))}
async function api(p,d){
 const r=await fetch('/api/'+p,{method:d?'POST':'GET',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:d?JSON.stringify({request:crypto.randomUUID(),...d}):undefined})
 const x=await r.json();if(!r.ok)throw Error(x.detail||'服务错误');return x
}
function login(){sessionStorage.clear();token='';$('nav').innerHTML='';$('account').textContent='';$('root').innerHTML='<article id=login><h1>工作台登录</h1>'+input('key','岗位访问凭据','password')+btn('login','进入工作台','p')+'<small>仅供获授权员工使用。禁止录入姓名、车牌、电话等客户标识。</small></article>'}
function slot(kind){return select(kind,kind==='tow'?'拖车班次（可选）':'检修工位', [['','请选择'],...db.slots.filter(x=>x.kind===kind).map(x=>[x.id,x.resource+' · '+new Date(x.starts).toLocaleString()+' – '+new Date(x.ends).toLocaleTimeString()])])}
async function load(){
 db=await api('state');sessionStorage.setItem('session',token)
 const menus={home:'服务总览',desk:'接待与预约',repair:'维修工单',after:'售后分析',review:'知识审核',admin:'基础资料'}
 const allowed=(portMenu[portal]||Object.keys(menus)).filter(k=>db.user.role==='admin'||db.user.role===k||k==='home'&&db.jobs)
 if(!allowed.includes(tab))tab=allowed[0]
 $('account').textContent=db.user.subject+' · '+menus[db.user.role]
 $('nav').innerHTML=allowed.map(k=>btn('tab:'+k,menus[k],tab===k?'on':'')).join('')+btn('refresh','刷新')+btn('logout','退出')
 document.querySelectorAll('nav button').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.act.split(':').pop())))
 $('envmark').innerHTML=isPreview||location.port==='18715'?'<span class=badge>独立预览库 · 测试数据</span>':'<small>本机工作库</small>'
 let h=tab==='home'?board():''
 if(tab==='admin')h=cols(card('登记购车资料',input('ref','公司内部车辆代号（匿名）')+input('model','车型代码')+input('edition','适用手册版本')+input('delivered','交付日期','date')+btn('vehicle','登记车辆','p'))+card('开放可预约资源',select('kind','资源类型',[['bay','检修工位'],['tow','拖车']])+input('resource','资源编号')+input('starts','开始','datetime-local')+input('ends','结束','datetime-local')+btn('capacity','开放时段','p')),card('核准报价表',input('priceModel','车型代码')+input('topic','故障分类或周期保养')+input('scope','报价范围')+'<div class=row>'+input('low','最低价（元）','number')+input('high','最高价（元）','number')+'</div>'+input('minutes','预估工时（分钟）','number')+input('expires','有效期至','date')+btn('tariff','保存报价','p'))+card('外部依赖 · 配置检查','<small>这里只检查配置是否存在，连通性需独立验收。</small>'+Object.entries(db.configured).map(([k,v])=>'<p>'+k+'　'+(v?'已配置':'未接入')+'</p>').join('')))
 if(tab==='desk')h=cols(card('接待咨询',select('vehicle','已核验车辆',[['','选择购车记录'],...db.cars.map(x=>[x.ref,x.ref+' · '+x.model])])+'<div id=talk></div>'+box('message','描述现象或预约需求，勿输入身份信息')+btn('talk','发送给接待助手','p')+btn('refresh','清空本次咨询')+'<div id=recent></div>')+queue(),card('预约与初始工单',select('service','项目',[['故障维修','故障维修'],['保养','保养']])+input('topic','标准故障分类')+input('km','当前里程 km','number')+box('symptom','车况及客户诉求')+slot('bay')+slot('tow')+'<label><input type=checkbox id=checked> 客户已核对费用、项目和时段</label>'+btn('create','确认建单','p'))+'<div id=detail></div>')
 if(tab==='repair')h=cols(portal==='technician'?techQueue():queue(),'<div id=detail>'+card('维修任务','选择待到店或进行中的工单。')+'</div>')
 if(tab==='after')h=(db.user.role==='admin'?card('专家复核 · 待处理',(db.jobs||[]).filter(j=>j.phase==='expert').map(j=>btn('job:'+j.id,j.vehicle+' · '+j.topic,'card')).join('')||'暂无待复核工单'):'')+chart()+cols(card('质量分析',input('model','车型（可选）')+input('start','起始日期','date')+input('end','截至日期','date')+box('question','分析问题')+btn('analyse','分析并保存','p'))+card('已完结工单',db.completed.map(x=>btn('job:'+x.id,x.topic+' · '+x.id.slice(0,8),'card')).join('')||'暂无已完结工单'),'<div id=detail></div>'+card('报告记录','<small>返修口径为同车同类故障 30 日内重复完结。里程按万公里分组。样本不代表整车故障率。</small>'+db.reports.map(x=>'<details><summary>'+esc(x.report.scope.question)+'</summary><p>'+esc(x.report.summary)+'</p>'+pre(x.report)+btn('print','打印')+'</details>').join('')))
 if(tab==='review')h=card('双人审核 · 审核通过后等待发布',db.cases.map(c=>'<details><summary>'+esc(c.status)+' · '+esc(c.record.cause)+'</summary>'+pre(c.record)+(c.status==='pending'?btn('approve:'+c.id,'通过','p')+btn('reject:'+c.id,'退回'):'')+'</details>').join('')||'待审队列为空')
 $('root').innerHTML=(portal&&tab!=='home'?banner():'')+h
 if(tab==='home'){$('q').value=query;$('group').value=group;drawRows()}
 if(tab==='after'){$('start').value=new Date(Date.now()-90*86400000).toLocaleDateString('sv-SE');$('end').value=new Date().toLocaleDateString('sv-SE')}
 if(tab==='repair'&&!focusId)focusId=db.jobs.find(openJob)?.id||db.jobs[0]?.id
 if(focusId&&$('detail'))await detail(focusId)
}
function queue(){return card('工单队列','<div class=scroll>'+ (db.jobs.map(j=>btn('job:'+j.id,phases[j.phase]+' · '+j.model+' · '+j.topic+' / '+j.id.slice(0,8),'card')).join('')||'尚无工单')+'</div>')}
let detailVersion=0
async function detail(id){
 const version=++detailVersion
 const next=await api('jobs/'+id)
 if(version!==detailVersion||!$('detail'))return
 job=next;focusId=id
 const j=job,b=j.body
 let s=progress(j)+'<div class=tag>'+phases[j.phase]+'</div><p>'+esc(b.symptom)+'</p><small>'+esc(j.id)+' · 版本 '+j.rev+'</small>'+scheduleView(j)
 if(b.possible_repeat)s+='<div class=warn>疑似返修，请复核历史工单。</div>'
 if(tab==='desk'&&j.phase==='waiting')s+=slotEdit()+btn('reschedule','改期')+btn('cancel','取消预约')
 if(['repair','after'].includes(tab)&&j.phase!=='closed'){
   if(b.links?.length)s+='<p>候选原因　'+b.links.map(x=>esc(x.cause)+(b.excluded?.includes(x.cause)?'（已排除）':x.cause===b.selected?'（当前）':'')).join(' · ')+'</p>'
   if(b.records?.length)s+='<h3>处理记录</h3>'+b.records.map(r=>'<p><small>'+esc(labels[r.action]||r.action)+'　'+esc(r.candidate||'')+'</small><br>'+esc(r.note)+'</p>').join('')
   if(['triage','diagnosis','expert'].includes(j.phase))s+='<small>实测未判定 '+(b.unresolved||0)+' / 3　·　补充信息不计次</small>'
   if(tab==='after'&&j.phase==='expert')s+='<p>'+esc(b.advice)+'</p>'+(b.evidence?.length?pre(b.evidence):'')+(j.allowed.includes('return_case')?box('note','技术复核意见与下一步建议'):'')+j.allowed.filter(a=>a!=='inspect_item').map(a=>btn(a,labels[a],'p')).join('')
 }
 if(tab==='repair'&&portal!=='manager'){
 s+='<p class='+(b.blocked?'warn':'ok')+'>'+esc(b.advice||'等待到店确认')+'</p>'
 if(b.evidence?.length)s+=pre(b.evidence)+select('source','技师核对的手册引文',[['','请选择'],...b.evidence.map(x=>[x.source,x.document+' · '+x.page])])
 if(b.report)s+=reportView(b.report)+btn('print','打印报告')
 if(j.phase==='waiting')s+=btn('arrive',labels.arrive,'p')
 const remaining=(b.links||[]).filter(x=>!b.excluded?.includes(x.cause))
 if(j.allowed.includes('inspect_item')&&remaining.length)s+=select('candidate','选择候选原因',remaining.map(x=>[x.cause,x.cause]))+btn('inspect_item',labels.inspect_item,'p')
 if(j.allowed.length)s+=box('note','检测条件、读数、依据或操作凭据')+(j.phase==='work'?input('parts','更换零件编号（逗号分隔）'):'')+j.allowed.filter(a=>a!=='inspect_item').map(a=>btn(a,labels[a],'p')).join('')+select('media','现场资料入口',[['document','单据 OCR'],['scene','现场 YOLOv8s'],['unknown','未知图片 VLM'],['voice','语音 ASR']])+input('upload','仅上传脱敏资料','file')+btn('perceive','识别后填入，需人工核对')
 }
 if(tab==='after'&&j.phase==='closed'&&b.cause)s+=btn('case','提交案例审核')
 document.querySelectorAll('.card').forEach(el=>el.classList.toggle('active',el.dataset.act==='job:'+id))
 if(j.phase==='closed'&&!b.report)s+=reportView(b)
 $('detail').innerHTML=card(esc(b.model)+' · '+esc(j.topic),s+'<details><summary>工单事实与操作记录</summary>'+pre(j)+'</details>')
}
function slotEdit(){return (slot('bay')+slot('tow')).replaceAll('id="bay"','id="editBay"').replaceAll('id="tow"','id="editTow"')}
async function act(x){
 const [a,id]=x.split(':')
 if(a==='filter'){group=id;query='';page=0;$('group').value=id;$('q').value='';drawRows();return}
 if(a==='next'||a==='prev'){page+=a==='next'?1:-1;drawRows();return}
 if(a==='go'&&portal==='manager'){focusId=id;tab='after';await load();return}
 if(a==='go'){tab=db.user.role==='desk'?'desk':'repair';focusId=id;await load();$('detail').scrollIntoView({block:'nearest'});return}
 if(a==='login'){token=$('key').value.trim();return load()}
 if(a==='logout'){focusId=null;draft=null;return login()}
 if(a==='tab'||a==='refresh'){focusId=null;draft=null;if(id)tab=id;return load()}
 if(a==='job'){await detail(id);$('detail').scrollIntoView({block:'nearest'});return}
 if(a==='print')return window.print()
 if(a==='perceive'){
 const file=$('upload').files[0];if(!file)throw Error('请选择资料')
 const r=await fetch('/media/'+job.id+'/'+$('media').value,{method:'POST',headers:{Authorization:'Bearer '+token},body:file})
 const out=await r.json();if(!r.ok)throw Error(out.detail);$('note').value=out.text;return
 }
 if(a==='talk'){
 const v=vals('vehicle message')
 const t=await api(a,{...v,draft:draft?.draft,rev:draft?.rev});draft=t
 $('talk').innerHTML+='<p>'+esc(v.message)+'</p><div class=ok>'+esc(t.reply)+'</div>'
 $('message').value=''
 for(let k of ['service','symptom','km','topic'])if(t.body[k])$(k).value=t.body[k]
 const preferred=t.body.preferred||v.message
 const hour=preferred.match(/(下午|上午)?\s*(\d{1,2}|两|二|四|九)(点|时|:00)/)
 if(hour&&/拖车|救援/.test(v.message+' '+($('talk').textContent||''))){
   let h=Number(hour[2])||({'两':2,'二':2,'四':4,'九':9})[hour[2]]
   if(hour[1]==='下午'&&h<12)h+=12
   const matches=db.slots.filter(x=>x.kind==='tow'&&new Date(x.starts).getHours()===h)
   if(matches.length===1)$('tow').value=matches[0].id
 }
 $('recent').innerHTML='<small>历史维修、有效报价与预约偏好</small>'+pre([t.body.history,t.body.prices,t.body.preferred])
 return
 }
 let args={}
 if(a==='vehicle')args=vals('ref model edition delivered')
 else if(a==='tariff')args={...vals('topic scope low high minutes expires'),model:$('priceModel').value}
 else if(a==='capacity'){args=vals('kind resource starts ends');for(const k of ['starts','ends'])args[k]=new Date(args[k]).toISOString()}
 else if(a==='create')args={...vals('vehicle topic km service symptom bay tow'),draft:draft?.draft,rev:draft?.rev,confirm:$('checked').checked}
 else if(a==='analyse')args=vals('question model start end')
 else if(id)args={case:id}
 else {
 if(['observe','inconclusive','escalate','return_case'].includes(a)&&!$('note').value.trim())throw Error('请填写现场记录或复核意见')
 if(['confirm','exclude','inconclusive'].includes(a)&&!$('source')?.value)throw Error('请先核对并选择手册引文')
 if(['sign','cancel','confirm','authorize'].includes(a)&&!confirm('确定执行「'+labels[a]+'」？'))return
 args={job:job.id,rev:job.rev,wait_id:job.body.wait_id,...vals('note source candidate'),parts:($('parts')?.value||'').split(',').filter(Boolean),confirm:a==='sign',bay:$('editBay')?.value,tow:$('editTow')?.value}
 }
 let out=await api(a,args);draft=null;focusId=out.job;await load();msg(out.existing?'同车同项已有在办工单，已打开':'操作已提交')
}
document.addEventListener('change',e=>{if(e.target.id==='vehicle'){draft=null;for(let k of ['topic','km','symptom','message','bay','tow'])$(k).value='';$('checked').checked=false;$('talk').innerHTML=$('recent').innerHTML=''}})
document.addEventListener('click',async e=>{
 const x=e.target.closest('button')?.dataset.act;if(!x||pending)return
 pending=true;$('root').inert=true;msg('正在处理…');document.querySelectorAll('button,input,textarea,select').forEach(b=>b.disabled=true)
 try{await act(x);if($('alert').textContent==='正在处理…')msg('')}catch(err){msg(err.message,true)}finally{pending=false;$('root').inert=false;document.querySelectorAll('button,input,textarea,select').forEach(b=>b.disabled=false)}
})
const glyphs={home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',desk:'M3 13v-2a9 9 0 0 1 18 0v6a4 4 0 0 1-4 4h-5 M3 12h4v6H3z M17 12h4v6h-4z',repair:'M5 4h14v17H5z M9 2h6v4H9z M9 11h6M9 16h4',after:'M3 3v18h18M7 16v-5m5 5V5m5 11V8',review:'M12 2L3 6v6q0 6 9 10 9-4 9-10V6z M8 12l3 3 5-6',admin:'M4 5h16M4 12h16M4 19h16M8 2v6m8 1v6m-8 1v6',refresh:'M21 10a9 9 0 1 0-2 8 M21 3v7h-7',logout:'M10 3H3v18h7 M9 12h12m-5-5 5 5-5 5',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 6v6l4 2'}
function icon(k,n=18){return '<svg width="'+n+'" height="'+n+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+glyphs[k]+'"/></svg>'}
let query='',group='active',page=0
const openJob=j=>!['cancelled','closed'].includes(j.phase)
function dist(){
 const closed=db.jobs.filter(j=>j.phase==='closed'&&j.service==='故障维修'),map=new Map()
 closed.forEach(j=>map.set(j.topic,(map.get(j.topic)||0)+1))
 const arr=[...map].sort((a,b)=>b[1]-a[1]),colors=['#285de5','#19b6a1','#f3b353','#896cea','#9caec9']
 if(arr.length>5)arr.splice(4,arr.length-4,['其他',arr.slice(4).reduce((n,x)=>n+x[1],0)])
 let at=0
 const paths=arr.map(([name,n],i)=>{const len=100*n/closed.length,off=at;at+=len;return `<circle cx="67" cy="67" r="55" fill="none" stroke="${colors[i]}" stroke-width="15" pathLength="100" stroke-dasharray="${Math.max(.05,len-0.6)} 100" stroke-dashoffset="-${off}" transform="rotate(-90 67 67)"/>`}).join('')
 return card('故障工单分布',`<div class=ring><svg viewBox="0 0 134 134" width="43%" style="max-width:155px"><circle cx="67" cy="67" r="55" stroke="#f2f5fa" stroke-width="15" fill="none"/>${paths}<text x="67" y="68" text-anchor="middle" fill="#1e3452" font-size="26" font-weight="700">${closed.length}</text><text x="67" y="87" text-anchor="middle" font-size="11" fill="#75859e">已完结</text></svg><div class=legend>${arr.map(([name,n],i)=>'<div><i style="background:'+colors[i]+'"></i>'+esc(name)+'<strong>'+n+'</strong></div>').join('')||'暂无记录'}</div></div><small>按已完结故障工单统计，不含保养。</small>`)
}
function match(j){return group==='all'||group==='active'&&openJob(j)||group==='doing'&&openJob(j)&&j.phase!=='waiting'||group===j.phase}
function drawRows(){
 const list=db.jobs.filter(j=>match(j)&&[j.model,j.topic,j.vehicle,j.id,j.symptom].join(' ').toLowerCase().includes(query.toLowerCase()))
 const size=7,max=Math.max(1,Math.ceil(list.length/size));page=Math.max(0,Math.min(page,max-1))
 $('rows').innerHTML='<div class=tablewrap><table><thead><tr><th>车辆 / 内部编号</th><th>服务项目</th><th>里程 · km</th><th>当前阶段</th><th>操作</th></tr></thead><tbody>'+list.slice(page*size,page*size+size).map(j=>`<tr data-job="${j.id}"><td><b>${esc(j.model)}</b><small>${esc(j.vehicle)}</small></td><td>${esc(j.topic)}<small>${esc(j.service)}</small></td><td>${Number(j.km).toLocaleString()}</td><td><span class="pill ${j.phase}">${phases[j.phase]}</span></td><td>${btn('go:'+j.id,'查看 →')}</td></tr>`).join('')+'</tbody></table></div>'+(list.length?'':'<p class=ok>没有符合条件的工单</p>')+'<div class="between bottom"><small>共 '+list.length+' 条　·　'+(page+1)+' / '+max+' 页</small><div>'+btn('prev','上一页')+btn('next','下一页')+'</div></div>'
}
function board(){
 const jobs=db.jobs,active=jobs.filter(openJob),waiting=jobs.filter(j=>j.phase==='waiting'),closed=jobs.filter(j=>j.phase==='closed')
 const data=[['active','在办工单',active.length,'待到店及维修中','repair','#265fe0'],['waiting','待到店',waiting.length,'已确认服务预约','clock','#bf7700'],['doing','维修中',active.length-waiting.length,'含待授权和待签认','admin','#008974'],['closed','已完结',closed.length,'可查看归档报告','review','#7654da']]
 const attention=active.filter(j=>j.phase!=='waiting').sort((a,b)=>['report','check','authorization','expert'].indexOf(b.phase)-['report','check','authorization','expert'].indexOf(a.phase))
 return '<div class=between><div><h1>服务总览</h1><small>'+new Date().toLocaleDateString('zh-CN',{dateStyle:'full'})+'　·　最近 '+jobs.length+' 张工单</small></div>'+(db.user.role==='repair'||portal==='manager'?'':btn('tab:desk','＋　接待建单','p'))+'</div><div class=metrics>'+data.map(([k,t,n,h,ico,col])=>`<button data-act="filter:${k}" class=metric><small>${t}</small><strong>${n}</strong><span>${h}</span><em style="background:${col}12;color:${col}">${icon(ico,22)}</em></button>`).join('')+'</div><div class=split><div><article><div class=between><h2 style="margin:0">工单跟进</h2><small>点击工单查看详情</small></div><div class=toolbar><input id=q placeholder="搜索车型、车辆编号、故障现象…" aria-label="搜索工单"><select id=group aria-label="状态筛选"><option value=active>在办工单</option><option value=all>全部工单</option><option value=doing>维修中</option>'+Object.entries(phases).map(([k,v])=>'<option value="'+k+'">'+v+'</option>').join('')+'</select></div><div id=rows></div></article></div><div class=rail>'+card('优先处理',attention.sort((a,b)=>Number(b.phase==='report')-Number(a.phase==='report')).slice(0,4).map(j=>`<div class=line><span class="pill ${j.phase}">${phases[j.phase]}</span><b>${esc(j.model)}<small>${esc(j.vehicle)}</small></b>${btn('go:'+j.id,'查看')}</div>`).join('')||'暂无待办')+dist()+'</div></div>'
}
function chart(){
 const rows=db.completed.filter(x=>x.cause),counts=new Map()
 for(const x of rows)counts.set(x.cause,1+(counts.get(x.cause)||0))
 const a=[...counts].sort((x,y)=>y[1]-x[1])
 const daily=Array.from({length:14},(_,i)=>{const d=new Date();d.setDate(d.getDate()-13+i);return db.completed.filter(x=>new Date(x.closed).toDateString()===d.toDateString()).length})
 return '<div class=chart>'+card('近 14 天完结量','<div style="height:140px;display:flex;align-items:end;gap:2%">'+daily.map((n,i)=>'<div style="flex:1;text-align:center">'+n+'<div style="height:'+Math.round(95*n/Math.max(1,...daily))+'px;background:'+(i===13?'#1cb19e':'#4478ee')+';border-radius:4px 4px 0 0"></div></div>').join('')+'</div><div class=between><small>13 天前</small><small>今天</small></div>')+card('已确认故障原因 · 前四项',a.slice(0,4).map(([k,n])=>'<div class=between><b>'+esc(k)+'</b><span>'+n+' 单</span></div><div class=bar><div style="width:'+100*n/a[0][1]+'%"></div></div>').join('')||'暂无数据')+'</div>'
}
function progress(j){
 const seq=['waiting','triage','diagnosis','authorization','work','check','report','closed']
 const i=seq.indexOf(j.phase)
 return i<0?'':'<div class=steps>'+seq.filter(k=>j.service!=='保养'||!['triage','diagnosis'].includes(k)).map(k=>'<div class="'+(seq.indexOf(k)<i?'done':k===j.phase?'current':'')+'">'+phases[k]+'</div>').join('')+'</div>'
}
function scheduleView(j){
 return j.slots.map(s=>'<div class=line>'+icon('clock')+'<b>'+esc(s.resource)+'</b>'+new Date(s.starts).toLocaleString()+'</div>').join('')
}
function reportView(r){return '<div class=ok>'+['symptom','cause','work','retest'].map((k,i)=>r[k]?'<p><b>'+['客户诉求','确认原因','处理措施','复测结果'][i]+'</b>　'+esc(r[k])+'</p>':'').join('')+'</div>'}
document.addEventListener('input',e=>{if(e.target.id==='q'){query=e.target.value;page=0;drawRows()}})
document.addEventListener('change',e=>{if(e.target.id==='group'){group=e.target.value;page=0;drawRows()}})
document.addEventListener('click',e=>{const tr=e.target.closest('tr[data-job]');if(tr&&!e.target.closest('button'))tr.querySelector('button').click()})


const portalNames={service:'服务端',manager:'管理后台',technician:'维修端'}
const portMenu={service:['desk','home'],manager:['after','review','admin','home'],technician:['repair','home']}
let portal='',isPreview=false
function banner(){
 const s=portal==='service',jobs=db.jobs||[]
 const summary=s?[['待到店',jobs.filter(j=>j.phase==='waiting').length],['可约工位班次',db.slots.filter(i=>i.kind==='bay').length],['拖车空档',db.slots.filter(i=>i.kind==='tow').length]]:portal==='manager'?[['已完结',db.completed.length],['待审核',db.cases.filter(c=>c.status==='pending').length],['近期报告',db.reports.length]]:[['待到店',jobs.filter(j=>j.phase==='waiting').length],['作业中',jobs.filter(j=>['work','diagnosis','triage','authorization'].includes(j.phase)).length],['待复检 / 签认',jobs.filter(j=>['check','report'].includes(j.phase)).length]]
 const titles={desk:'客户接待与预约',repair:'维修任务台',after:'售后质量分析',review:'知识入库审核',admin:'服务资源配置'}
 return '<div class="porthead between"><div><small>'+portalNames[portal]+'　/　'+new Date().toLocaleDateString('zh-CN',{dateStyle:'long'})+'</small><h1>'+titles[tab]+'</h1></div><div class="counts">'+summary.map(([k,n])=>'<div><small>'+k+'</small><b>'+n+'</b></div>').join('')+'</div></div>'
}
function techQueue(){
 const jobs=db.jobs.filter(openJob)
 return card('进行中 · '+jobs.length,'<input id="taskFind" placeholder="搜索车辆或项目" aria-label="搜索车辆或项目"><div class="scroll">'+jobs.map(j=>`<button data-act="job:${j.id}" class=card><span class="between"><strong>${esc(j.model)}</strong><span class="pill ${j.phase}">${phases[j.phase]}</span></span><small>${esc(j.vehicle)}　·　${Number(j.km).toLocaleString()} km</small><span>${esc(j.topic)}</span></button>`).join('')+'</div>')
}
document.addEventListener('input',e=>{if(e.target.id==='taskFind')document.querySelectorAll('.scroll .card').forEach(el=>el.style.display=el.innerText.includes(e.target.value.trim())||el.textContent.includes(e.target.value.trim())?'':'none')})
async function enter(){
 try{
 const r=await fetch('/portal-info')
 if(r.ok){const v=await r.json();portal=v.name;isPreview=v.preview}
 }catch{}
 if(portal){
 document.body.classList.add(portal)
 document.title='衡途 · '+portalNames[portal]
 document.querySelector('header strong').textContent=document.title
 document.querySelector('#mast b').textContent=portalNames[portal]+'工作区'
 }
 if(token){
   $('root').inert=true
   load().catch(e=>{login();msg(e.message,true)}).finally(()=>{$('root').inert=false})
 }else login()
}
enter()

