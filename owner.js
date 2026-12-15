const $=x=>document.getElementById(x),e=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const key=location.hash.slice(1)||sessionStorage.getItem('owner')
sessionStorage.removeItem('session');history.replaceState(null,'','/')
let state,draft,edit,busy=false
const date=x=>new Date(x).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})
function notice(x,ok=false){$('notice').className=ok?'info':'note';$('notice').textContent=x}
async function api(path,d){
 const r=await fetch('/'+path,{method:d?'POST':'GET',headers:{Authorization:'Bearer '+key,'Content-Type':'application/json'},body:d?JSON.stringify(d):undefined})
 const v=await r.json();if(!r.ok)throw Error(r.status===409?'预约或时段已变化，请刷新后重新选择。':v.detail||'服务暂时不可用');return v
}
function say(t,mine=false){
 let b=document.createElement('div');b.className='bubble'+(mine?' my':'');b.textContent=t;$('chat').append(b);$('chat').scrollTop=$('chat').scrollHeight
}
async function run(fn){
 if(busy)return
 busy=true;notice('');document.querySelectorAll('button').forEach(b=>b.disabled=true)
 try{await fn()}catch(err){notice(err.message);$('thinking')?.remove()}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false)}
}
async function refresh(){
 state=await api('mine');sessionStorage.setItem('owner',key)
 $('car').textContent=state.model
 $('mine').innerHTML=state.jobs.map((j,i)=>`<div class=card><div class=line><strong>${e(j.topic)}</strong><span class=tag>${j.phase==='waiting'?'待到店':'服务中'}</span></div><p>到店　${j.visit?date(j.visit):'待确认'}</p><p>拖车　${j.tow?date(j.tow):'未预约'}</p>${j.phase==='waiting'?'<div class=line><button class=compact data-edit="'+i+'">改期 / 补约拖车</button><button class=ghost data-cancel="'+i+'">取消预约</button></div>':''}</div>`).join('')||'<small>暂无进行中的预约</small>'
}
function options(kind,current){
 const slots=state.slots.filter(s=>s.kind===kind)
 if(current)slots.unshift(current)
 const seen=new Set()
 return slots.filter(x=>{if(seen.has(x.starts))return false;seen.add(x.starts);return true}).map(x=>'<option value="'+x.id+'" data-start="'+x.starts+'" data-end="'+x.ends+'">'+date(x.starts)+'</option>').join('')
}
function updateBay(){
 const tow=$('tow').selectedOptions[0],prev=$('bay').value
 $('bay').innerHTML='<option value="">请选择到店时间</option>'+options('bay',edit?.baySlot)
 for(const o of [...$('bay').options])if(o.value&&tow?.value&&new Date(o.dataset.start)<new Date(tow.dataset.end))o.remove()
 if([...$('bay').options].some(o=>o.value===prev))$('bay').value=prev
 if(!$('bay').value&&edit?.baySlot)$('bay').value=edit.baySlot.id
 if(!$('bay').value&&tow?.value&&$('bay').options.length>1)$('bay').selectedIndex=1
 $('hint').textContent=$('bay').options.length<2?'暂无匹配时段，请调整拖车时间。':tow?.value?'已过滤拖车结束前的到店时段。拖车费用另行确认。':'可自行到店，也可以选拖车。'
}
function plan(j,tow=false){
 edit=j
 const p=draft?.price
 $('plan').innerHTML='<h2>'+(j?'调整已有预约':'核对预约')+'</h2><p><b>'+e(j?.topic||draft.topic)+'</b></p>'+(p&&draft.topic===(j?.topic||draft.topic)?'<p class=tag>'+ (draft.topic==='周期保养'?'保养':'初检')+'参考 ¥'+e(p.low)+'–'+e(p.high)+' · 约 '+p.minutes+' 分钟</p><small>不含拖车及另行确认的维修费用。</small>':'')+(!j?'<label>当前里程（公里）</label><input id=km type=number min=0 max=9999999 value="'+e(draft.km)+'"><label>您的需求</label><input id=sym value="'+e(draft.symptom)+'">':'')+'<label>拖车接车时间</label><select id=tow><option value="">自行到店</option>'+options('tow',j?.towSlot)+'</select><label>到店时间</label><select id=bay></select><small id=hint></small><button class="primary full" id=submit>'+(j?'确认修改预约':'确认预约')+'</button><button class="ghost full" id=back>暂不提交</button>'
 if(j?.towSlot)$('tow').value=j.towSlot.id
 else if(tow&&$('tow').options.length>1)$('tow').selectedIndex=1
 $('tow').onchange=updateBay;updateBay()
 $('back').onclick=()=>{$('plan').replaceChildren();edit=null}
 $('submit').onclick=()=>run(async()=>{
 if(!$('bay').value)throw Error('请先选一个到店时间。')
 if(!j&&!$('km').value)throw Error('请补充当前里程，方便顾问确认服务项目。')
 if(!j&&!$('sym').value.trim())throw Error('请简单描述您的需求。')
 const out=await api('booking',{request:crypto.randomUUID(),confirm:true,job:j?.id,version:j?.rev,bay:$('bay').value,tow:$('tow').value,draft:draft?.draft,rev:draft?.rev,topic:draft?.topic,km:$('km')?.value,symptom:$('sym')?.value})
 await refresh();$('plan').replaceChildren();edit=draft=null
 notice(out.existing?'已有同项预约，未重复提交。请在我的预约中修改。':'预约已保存到体验库，不会实际派车。',true)
 })
}
async function talk(m){
 say(m,true);$('message').value=''
 const t=document.createElement('small');t.id='thinking';t.textContent='正在查看您的用车需求…';$('chat').append(t);$('chat').scrollTop=$('chat').scrollHeight
 if($('tow')&&/(点|:\d\d|：\d\d)/.test(m)){
 const h=m.replace('两','2').replace('二','2').replace('四','4').match(/(下午|上午)?\s*(\d{1,2})(点|[:：](\d\d))/)
 if(h){const hour=Number(h[2])+(h[1]==='下午'&&Number(h[2])<12?12:0)
 const choices=[...$('tow').options].filter(o=>o.value&&date(o.dataset.start).endsWith(String(hour).padStart(2,'0')+':'+(h[4]||'00')))
 t.remove();if(choices.length===1){$('tow').value=choices[0].value;updateBay();say('已选择 '+choices[0].text+' 拖车，请核对到店时间后确认。')}else say('请在拖车时间列表中选定具体日期和时段。');return}
 }
 const prev=draft
 draft=await api('chat',{message:m,draft:prev?.draft,rev:prev?.rev});t.remove()
 if(!draft.symptom)draft.symptom=prev?.symptom||''
 if(draft.km==null&&prev)draft.km=prev.km
 const wants=/(拖车|拖走|拖回|救援|来拖|拖一下|拉走|拖到|拖运)/.test(m)&&!/(不用|不需要|不要|取消|不想).{0,4}(拖|救援)/.test(m)
 if(wants&&prev&&draft.topic==='其他检修')draft.topic=prev.topic
 const j=state.jobs.find(x=>x.topic===draft.topic)||(wants&&state.jobs.length===1?state.jobs[0]:null)
 if(j&&j.phase!=='waiting'){say('这项服务已在进行中，请联系接待顾问确认进度。');return}
 const time=j?.visit?date(j.visit):''
 const price=draft.price
 const amount=price&&(!j||j.topic===draft.topic)?'初检参考费用为 '+price.low+'–'+price.high+' 元，约 '+price.minutes+' 分钟。':''
 const towAvailable=state.slots.some(t=>t.kind==='tow'&&state.slots.some(b=>b.kind==='bay'&&new Date(b.starts)>=new Date(t.ends)))
 if(wants){
   say((draft.km?'您提供的里程是 '+draft.km+' 公里。':'')+(towAvailable?'可以补约拖车，请选择接车时间，再核对到店时间。':'目前没有可衔接的拖车班次，请联系门店协调。')+(j?'会沿用原预约。':'')+'\n'+(draft.topic==='周期保养'?'':amount)+'拖车费另计，需由门店确认。')
 }else if(j){
   say((prev?'':'您已有“'+j.topic+'”预约，'+time+' 到店。')+(prev?amount||'您可以直接调整原预约。':'如需拖车，可以点「需要拖车」。'))
 }else say(draft.tip||'请核对预约内容。')
 plan(j,wants)
 if(innerWidth<780)$('plan').scrollIntoView({behavior:'smooth',block:'nearest'})
}
$('form').onsubmit=ev=>{ev.preventDefault();if($('message').value.trim())run(()=>talk($('message').value.trim()))}
document.querySelectorAll('.chips button').forEach(b=>b.onclick=()=>run(()=>talk(b.innerText)))
$('mine').onclick=ev=>{const d=ev.target.dataset
 if(d.edit!==undefined)plan(state.jobs[d.edit])
 if(d.cancel!==undefined&&confirm('确认取消这次预约及关联的拖车班次？'))run(async()=>{const j=state.jobs[d.cancel];await api('booking',{request:crypto.randomUUID(),confirm:true,cancel:true,job:j.id,version:j.rev});$('plan').replaceChildren();await refresh();notice('预约已取消。',true)})
}
function reset(){draft=edit=null;$('chat').replaceChildren();$('plan').replaceChildren();$('message').value='';say('您好！告诉我车子最近的情况，或您想什么时候做保养。我来帮您查看预约和费用。')}
$('reset').onclick=reset;reset();run(refresh)
