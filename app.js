'use strict';
export function mountAnalysis(root, onView, onUpdate){
const embedded=root!==document;
const $=s=>root.querySelector(s), page=$('#page'), modal=$('#modal');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icons={
 matrix:'M3 3h7v5H3zM14 3h7v5h-7zM3 12h7v9H3zM14 12h7v9h-7z',
 overview:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 runs:'M9 3h6M10 3v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 15h10',
 trace:'M3 12h5l3-9 4 18 3-9h4',
 sets:'M3 6c0-5 18-5 18 0s-18 5-18 0v12c0 5 18 5 18 0V6M3 12c0 5 18 5 18 0',
 models:'M12 2 3 7v10l9 5 9-5V7zM3 7l9 5 9-5M12 12v10',
 cost:'M4 3v17h17M9 15v-4m5 4V5m5 10V8',
 book:'M4 4q4-2 8 1 4-3 8-1v15q-4-2-8 1-4-3-8-1zM12 5v15',
 refresh:'M20 6v6h-6M20 12a8 8 0 1 0-2 6',
 pass:'M21 12a9 9 0 1 1-9-9m-4 9 4 4L21 5',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 tokens:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
 down:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
};
const icon=(id,w=18)=>`<svg width="${w}" height="${w}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[id]}"/></svg>`;
const nav={matrix:'能力矩阵',overview:'实验总览',runs:'实验记录',trace:'执行轨迹',cost:'用量与成本',sets:'数据集',models:'模型与 Agent',book:'指标说明'};
const labels=['任务成功率','工具准确率','检索召回率','回答有据率','P95 延迟','单任务成本','错误恢复率'];
const en=['Task Success Rate','Tool Accuracy','Retrieval Recall@K','Answer Groundedness','P95 Latency','Cost per Task','Recovery Rate'];
const rules=['开放任务由评分模型按逐题量规判断是否通过。普通任务按去空白后的文本、JSON 类型与字段或数值容差判定。工具题还须调用正确工具取得结果。SQL 题要求 SQL 返回单值和最终单数值回答均与标准值一致，绝对误差不超过 10⁻⁶。格式错误也计为失败。','工具题对照标注核对名称和参数，临时故障不影响路由判分。SQL 题已记录的工具调用中，查表参数正确并返回字段，或 SQL 得到标准结果的比例。探索性 SQL 也按最终目标打分，未执行的被拒调用不在分母中。','只统计有来源标注的题。每题取前 K 条检索结果，按命中的不同标准来源数除以来源总数，再取平均。内置 RAG 按实验组使用字符重合、BM25、向量、混合或重排，外部 Agent 使用返回的文档 ID，SQL 使用 QueryLab 词条，非模型独立检索能力。','无证据时不打分。工具题比对返回值，抽取型 RAG 核对答案是否出现在证据里，跨文档计算建议用裁判。SQL 默认用单个数值与最后一次 SQL 返回值的一致性近似衡量。启用模型裁判时，仅统计有明确判决的回答。没有回答或裁判异常的样本不参与该项。','每题从调用 Agent 到结束的实际时间，包含工具、模型加载和重试，不含独立裁判。按升序取第 ⌈0.95 × N⌉ 项。少于 20 题时等于最大值。','输入与输出 token 分别按每百万单价计费，再除以任务数。不含裁判、电费和设备成本。缺少价格或用量时显示横线。','至少一次工具执行报错的任务中，最终通过的任务占比。没有工具报错时不适用。'];
const palette=['#387f76','#718da4','#bb8d53','#8d80ab'];
const color=i=>palette[i%4],num=n=>n.toLocaleString('en-US'), pct=n=>+(n*100).toFixed(1)+'%',money=n=>n==null?'—':n===0?'$0':'$'+n.toFixed(6);
const val=(v,i)=>v==null?'—':i===4?(v>=1000?(v/1000).toFixed(2)+' s':+v.toFixed(1)+' ms'):i===5?money(v):pct(v);
const date=t=>new Date(t*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const badge=(s,c='')=>`<span class="badge ${c}">${esc(s)}</span>`,dot=c=>`<i class="dot" style="background:${c}"></i>`;
const opt=(v,t,sel)=>`<option value="${esc(v)}" ${String(v)===String(sel)?'selected':''}>${esc(t)}</option>`;
const btn=(a,t,c='',id='')=>`<button type="button" data-a="${a}" data-id="${esc(id)}" class="${c}">${t}</button>`;
const table=(cols,rows)=>`<div class="tablebox"><table><thead><tr>${cols.map(t=>'<th>'+esc(t)+'</th>').join('')}</tr></thead><tbody>${rows||`<tr><td colspan="${cols.length}" class="blank">暂无匹配记录</td></tr>`}</tbody></table></div>`;
const title=(h,p,tools='')=>`<div class="head title"><div><h1>${esc(h)}</h1><p>${esc(p)}</p></div><div class="actions">${tools}</div></div>`;
const track=(v,c)=>`<div class="track"><i style="width:${Math.min(100,100*v)}%;background:${c}"></i></div>`;
const json=o=>`<pre>${esc(JSON.stringify(o,null,2))}</pre>`;
let jobs=[],sets={},models=[],providers=[],run=null,view=({models:'models',book:'book'})[new URLSearchParams(location.search).get('view')]|| (new URLSearchParams(location.search).has('run')?'overview':'matrix'),matrixIndex=0,pick=0,base=0,k=2,filter='全部',search='',setID='rag',timer,stopping=false;
const busy=j=>['running','queued','stopping'].includes(j?.state);
let pro=false;
const finished=j=>j.state==='done'&&!j.failed;
const status=j=>j.state==='queued'?badge('排队中','purple'):j.state==='stopping'?badge('停止中','warn'):j.state==='running'?badge('运行中','purple'):j.state==='stopped'?badge('已停止'):!finished(j)?badge('异常','bad'):j.regressions.length?badge('发现回归','warn'):badge('已完成','ok');
const kinds={workflow:'MCP 履约',rubric:'开放任务',sql:'SQL Agent',rag:'检索问答',dialog:'多轮对话',tool:'工具调用',text:'文本匹配',json:'JSON 结构',number:'数值推理'};
const standard=v=>esc(typeof v==='number'?+v.toFixed(7):typeof v==='string'?v:JSON.stringify(v));
const choice=(j,i)=>String.fromCharCode(65+i)+' · '+j.labels[i]+(j.kind==='rag'?' · '+(j.retrievers?.[i]||j.retriever||'overlap'):'');
const groupSelect=(id,selected)=>`<select aria-label="选择${id==='base'?'基线':'观察'}模型" class="mini" id="${id}">${run.labels.map((_,i)=>opt(i,choice(run,i),selected)).join('')}</select>`;
const jobSelect=()=>`<select aria-label="选择实验" id="job">${jobs.map(j=>opt(j.id,j.name+' · '+date(j.created),run?.id)).join('')}</select>`;
const tokens=g=>g.flatMap(r=>r.usage||[]).reduce((s,u)=>[s[0]+(u?.prompt_tokens||0),s[1]+(u?.completion_tokens||0)],[0,0]);
const total=g=>tokens(g).reduce((a,b)=>a+b,0);
function note(s){const t=$('#toast');t.hidden=false;t.textContent=s;clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,3600)}
async function api(url,data,key){
 const res=await fetch('/api/'+url,data?{method:'POST',headers:{'Content-Type':'application/json',...(key?{'Idempotency-Key':key}:{})},body:JSON.stringify(data)}:{});
 const obj=await res.json();if(!res.ok)throw Error(obj.error||'无法读取实验');return obj
}
async function connect(){
 const info=await api('models');models=info.models;providers=info.providers||[];if(info.error)note(info.error);
 if(!embedded) $('#connection').innerHTML=models.length?'<i class="dot live"></i>本地推理在线':'<i class="dot"></i>本地推理离线';
}
let sequence=0;
async function reload(id=run?.id,requested=view){
 const ticket=++sequence;
 const [data]=await Promise.all([api('index'),requested==='models'?connect():null]);if(ticket!==sequence)return;jobs=data.jobs;sets=data.sets;pro=data.engine==='postgres';
 const target=id||jobs.find(busy)?.id||jobs.find(j=>finished(j)&&!j.validation)?.id||jobs[0]?.id;
 if(target){
 const next=await api('run/'+target);if(ticket!==sequence)return;
 if(target!==run?.id){base=0;pick=next.labels.length-1;filter='全部';search='';stopping=false}
 run=next}
 view=requested;draw();return true
}
function progress(){
 if(!run)return '';
 if(busy(run))return `<div class="notice purple"><div class="head"><strong>${esc(run.state==='queued'?'排队等待执行':run.phase)}　${run.done} / ${run.total} · 已评判 ${run.judged||0}</strong>${stopping||run.state==='stopping'?'正在停止…':btn('stop','停止实验','mini')}</div>${track(run.done/run.total,color(0))}</div>`;
 if(pro&&run.engine==='postgres'&&['stopped','error'].includes(run.state))return `<div class="notice warn">已保留 ${run.done} / ${run.total} 个执行结果。未保存的请求可能再次计费。 ${btn('resume','从检查点继续','mini')}</div>`;
 if(!finished(run))return `<div class="notice warn">${esc(run.note||'存在服务异常或未完成样本，本次结果不宜用于模型排名。')}　${btn('rerun','检查配置并重跑','link')}</div>`;
 return ''
}
function draw(){
 if(embedded){page.hidden=false;onView(view,run?.id)}
 else $('#nav').innerHTML=Object.entries(nav).map(([a,t],i)=>(i===0?'<label>评测中心</label>':i===5?'<label>工作空间</label>':'')+btn('nav',icon(a)+t,a===view?'selected':'',a)).join('');
 if(!embedded) $('#crumb').innerHTML=icon('models',16)+'<span>Agent Bench　 /　</span><strong>'+nav[view]+'</strong>';
 const need=['overview','trace','cost'].includes(view);
 page.innerHTML=need&&!run?`<div class="card blank"><h2>创建第一次模型评测</h2><p>选择模型或外部 Agent 和题集，开始记录真实推理。</p>${btn('new','新建实验','primary')}</div>`:
 ({matrix,overview,runs,trace,cost,sets:datasets,models:modelPage,book})[view]();
}
function spark(values,c){
 if(values.length<2)return '';
 const hi=Math.max(1,...values);
 const points=values.map((v,i)=>[2+96*i/(values.length-1),40-36*v/hi].join(',')).join(' ');
 return `<svg class="spark" viewBox="0 0 100 44" preserveAspectRatio="none"><polygon points="2,43 ${points} 98,43" fill="${c}" opacity=".09"/><polyline points="${points}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round"/></svg>`
}
function stat(i,t,v,s,arr=[],c=0){return `<div class="card stat"><div class="row"><span class="tile">${icon(i,17)}</span>${t}</div><div class="num">${v}</div><small>${esc(s)}</small>${spark(arr,color(c))}</div>`}
function delta(a,b,i){
 if(a==null||b==null||base===pick)return badge('—');
 const n=b-a;if(!n)return badge('持平');
 const lower=i===4||i===5;
 return badge((n>0?'+':'−')+(lower?val(Math.abs(n),i):+(100*Math.abs(n)).toFixed(1)+' pp'),(n>0)!==lower?'ok':'bad')
}
function samples(g,i){return [g.length,g.flatMap(r=>r.trace).filter(t=>t.correct!=null).length,g.filter(r=>r.recall[0]!=null).length,g.filter(r=>(run.judge?r.judge?.supported:r.grounded)!=null).length,g.length,g.filter(r=>r.cost!=null).length,g.filter(r=>r.trace.some(t=>t.output.error)).length][i]}
const chosen=()=>[...new Set([base,pick])];
function comparison(){
 const ids=chosen();
 return `<section class="card"><div class="head"><h2>核心指标对比</h2><div class="actions"><select class="mini" id="depth" aria-label="检索深度">${[1,2].map(n=>opt(n,'K = '+n,k)).join('')}</select>${btn('book','指标口径','link mini')}</div></div>
 <div class="legend">${run.labels.length>1?'<div>'+dot(color(base))+groupSelect('base',base)+'</div>':''}<div>${dot(color(pick))}${groupSelect('pick',pick)}</div></div>
 ${labels.map((label,i)=>{
 const vs=ids.map(j=>i===2&&k===1?run.recall1[j]:run.metrics[j][i]);
 const high=(i===4||i===5)?Math.max(...vs)||1:1;
 return `<div class="metric" title="${esc(rules[i])}"><div>${label}<small>${en[i].replace('@K','@'+k)}</small></div><div>${vs.map((v,n)=>`<div class="bar" title="样本数 ${samples(run.groups[ids[n]],i)}">${track((v||0)/high,color(ids[n]))}<span>${val(v,i)}<small class="size">n=${samples(run.groups[ids[n]],i)}</small></span></div>`).join('')}</div>${delta(vs[0],vs[1],i)}</div>`
 }).join('')}</section>`
}
function outcome(g){
 const counts={};g.forEach(r=>{counts[r.reason]=(counts[r.reason]||0)+1});
 let start=0;const types=Object.keys(counts).sort((a,b)=>counts[b]-counts[a]);
 const colors={'待评判':'#adb5cf','裁判异常':'#de5668','量规未通过':'#e78b3e','工具偏差':'#d65271','通过':'#16ad92','查询结果偏差':'#f1aa55','回答格式':'#8879ef','回答偏差':'#5b95db','请求异常':'#e86678','未完成':'#95a1bc'};
 const segments=types.map(t=>{const prev=start;start+=100*counts[t]/g.length;return colors[t]+' '+prev+'% '+start+'%'}).join(',');
 return `<section class="card"><div class="head"><h2>任务结果分布</h2>${badge('模型 '+String.fromCharCode(65+pick),'purple')}</div>
 <div class="ring" style="background:${segments?'conic-gradient('+segments+')':'#eee'}"><div><b>${g.length}</b><small>已执行任务</small></div></div>
 ${types.map(t=>`<div class="listline"><button class="link" style="color:inherit" data-a="reason" data-id="${esc(t)}">${dot(colors[t])}${esc(t)}</button><span><b>${counts[t]}</b>${pct(counts[t]/g.length)}</span></div>`).join('')}
 <div class="divider"><div class="head"><h3>逐题结果</h3>${btn('traces','查看轨迹 →','link mini')}</div><div class="matrix">${g.map((r,i)=>`<button title="${esc(run.cases[i].question)} · ${r.reason}" class="${r.ok?'ok':'bad'}" data-a="detail" data-id="${i}">${i+1}</button>`).join('')}</div><small>点击编号查看请求、工具与最终回答</small></div></section>`
}
function matrix(){
 const groups=new Map(),columns=new Map();
 const valid=jobs.filter(j=>finished(j)&&!j.validation&&j.cohort&&j.variants&&j.total===sets[j.set]?.cases.length*j.labels.length*j.repeats);
 for(const j of valid){
  if(!groups.has(j.cohort))groups.set(j.cohort,{j,cells:new Map()});
  const row=groups.get(j.cohort);
  j.variants.forEach((key,i)=>{
   columns.set(key,j.labels[i].replace('qwen2.5-7b-instruct','Qwen 2.5 7B').replace('qwen3-8b','Qwen 3 8B')+(j.kind==='rag'?' · '+(j.retrievers?.[i]||j.retriever||'overlap'):''));
   if(!row.cells.has(key))row.cells.set(key,{job:j,index:i});
  })
 }
 const col=[...columns].sort((a,b)=>a[1].localeCompare(b[1]));
 const rows=[...groups.values()].sort((a,b)=>a.j.title.localeCompare(b.j.title,'zh'));
 const idx=matrixIndex;
 const body=rows.map(({j,cells})=>{
 const scores=[...cells.values()].map(c=>c.job.metrics[c.index][idx]).filter(v=>v!=null);
 const best=(idx===4||idx===5?Math.min:Math.max)(...scores);
 return `<tr><td><strong>${esc(j.title)}</strong><small>${kinds[j.kind||'sql']}　·　${j.total/j.labels.length} 次　·　并发 ${j.workers}${j.judge?'　·　裁判 '+esc(j.judge):''}</small></td>${col.map(([key])=>{
 const cell=cells.get(key);
 if(!cell)return '<td class="missing">未测</td>';
 const {job,index}=cell,v=job.metrics[index][idx];
 const better=scores.length>1&&best===v&&scores.some(x=>x!==v);
 return '<td>'+btn('matrixCell',val(v,idx)+(better?' <span>✓</span>':''),'score '+(better?'best':''),job.id+'/'+index)+'</td>'
 }).join('')}</tr>`
 }).join('');
 const totalTasks=valid.reduce((s,j)=>s+j.done,0);
 return title('能力矩阵','按相同题集、轮次、并发与裁判对照，点击分数打开原始实验。',(pro?badge('队列模式 · '+jobs.filter(busy).length+' 个待完成','ok'):'')+btn('library',icon('sets',16)+' 浏览题集'))+
 `<div class="grid">${stat('models','模型与 Agent 配置',col.length,'按模型、提示词与检索器区分')}${stat('sets','内置与导入任务',num(Object.values(sets).reduce((a,d)=>a+d.cases.length,0)),Object.keys(sets).length+' 套题集')}${stat('runs','有效全量实验',valid.length,'排除异常、中断与子集')}${stat('trace','已评测任务',num(totalTasks),'计入全量实验的历次运行')}</div>
 <div class="card"><div class="head"><div><h2>跨任务对比</h2><p>每格取最近一次完成的结果。绿色表示同一行表现更好，横线表示指标不适用或数据缺失。</p></div><select aria-label="对比指标" id="metricType">${labels.map((t,i)=>opt(i,i===2?'检索召回率 @2':t,idx)).join('')}</select></div>
 ${table(['题集与条件',...col.map(([key,m])=>col.filter(x=>x[1]===m).length>1?m+' · '+key:m)],body)}</div>
 <div class="card space"><div class="head"><h2>近期实验</h2>${btn('history','查看全部 →','link')}</div>${jobTable(jobs.slice(0,5))}</div>`
}
function reliability(){
 const st=run.stats;
 if(!st)return '';
 const pair=st.pairs.find(x=>x.base===base&&x.pick===pick);
 const ci=v=>v?v.map(n=>pct(n)).join(' – '):'样本变异不足';
 const h=run.human;
 const retrieval=st.scores[pick].retrieval;
 const desc=st.single?'Wilson 95% 区间':'按题聚类 Bootstrap 95% 区间';
 const n=st.scores[pick].questions;
 const p=pair?.p_holm;
 const paired=pair?`<div class="pairStats"><div class="head"><h3>同题配对 · 观察组相对基线</h3>${badge((pair.delta>0?'+':'')+(pair.delta*100).toFixed(1)+' pp',pair.delta>0?'ok':pair.delta<0?'bad':'')}</div>
 <div class="segments">${[pair.wins,pair.ties,pair.losses].map((x,i)=>'<i style="width:'+100*x/n+'%;background:'+['#0ca78c','#dfe4ee','#de6479'][i]+'"></i>').join('')}</div>
 <div class="head"><span>改善 ${pair.wins}</span><span>持平 ${pair.ties}</span><span>退步 ${pair.losses}</span></div>
 <p class="space">差值 95% 区间　${ci(pair.interval)}</p><p>${p==null?'无可用检验结果':(st.single?'双侧精确 McNemar':'双侧精确符号检验')+' · Holm 校正 p '+(p<0.0001?'&lt; 0.0001':'= '+p.toFixed(4))}</p></div>`:'';
 return `<section class="card space"><div class="head"><h2>评测可信度</h2>${badge(n+' 道不同题目 · '+run.repeats+' 轮','purple')}</div>
 <div class="cols space"><div class="stack">${chosen().map(j=>{
 const sc=st.scores[j],v=run.metrics[j][0];
 return `<div><div class="head"><b>${dot(color(j))}${esc(choice(run,j))}</b><strong>${pct(v)}</strong></div><div class="interval">${sc.interval?'<i style="left:'+sc.interval[0]*100+'%;width:'+(sc.interval[1]-sc.interval[0])*100+'%;background:'+color(j)+'"></i>':''}<b style="left:${100*v}%"></b></div><small>${desc}　${ci(sc.interval)}${st.single?'':' · 结果有波动 '+sc.changed+' 题'}</small></div>`}).join('')}</div>
 ${paired||'<p>当前只观察一组。创建同题对照实验可查看成对差值。</p>'}</div>
 ${retrieval?`<div class="divider"><h3>检索排序 · ${run.labels[pick].includes('::')&&run.kind==='rag'?'配置 '+(run.retriever||'overlap'):run.retrievers?.[pick]?run.retrievers[pick]:run.retriever==='bm25'?'BM25':run.kind==='rag'?'字符二元组或外部检索':'指标词条'} · ${retrieval.n} 条标注</h3>
 <div class="head space">${chosen().map(j=>{const x=st.scores[j].retrieval;return '<div>'+dot(color(j))+esc(choice(run,j))+'<p>Precision@2　'+pct(x.precision)+'　 MRR@2　'+x.mrr.toFixed(3)+'　 nDCG@2　'+x.ndcg.toFixed(3)+'</p></div>'}).join('')}</div></div>`:''}
 ${run.panel?.length?'<div class="divider">三裁判存在分歧　'+st.scores[pick].disputes+' 道，可在轨迹中核查投票理由。</div>':''}
 ${run.kind==='number'?`<div class="divider"><h3>末行数值诊断 · 不改变主评分</h3><p>只检查最后一行的独立数值，允许 Markdown 加粗。用于检查格式敏感性，不从过程里猜答案。</p>${chosen().map(j=>{const extra=st.scores[j].extra||[],hits=run.groups[j].filter(r=>r.ok).length;return `<div class="listline"><b>${esc(choice(run,j))}</b><span>严格通过 ${hits}　·　末行额外命中 ${extra.length}　·　合计 ${hits+extra.length} / ${run.groups[j].length}</span></div>${extra.length?'<details><summary>复核额外命中的题目</summary>'+extra.map(i=>btn('detail',esc(run.cases[i].id),'mini',i)).join(' ')+'</details>':''}`}).join('')}</div>`:''}
 <div class="head divider"><div><h3>人工复核 · ${h.n} 条</h3><p>${h.n?'与自动判分一致率 '+pct(h.rate)+'　·　Cohen’s κ '+(h.kappa==null?'不可估计':h.kappa.toFixed(3)):'在轨迹详情中独立标注通过或失败，保留原评分。'}</p></div>${btn('traces','逐题复核 →','link')}</div>
 <details><summary>计算方法与限制</summary><p>按题号配对，重复试验先求每题平均通过率。差值区间按题成对重采样 2,000 次。同一实验的所有组对用 Holm 法校正，每对只算一次。符号检验排除持平题，仅比较改善与退步的题数。单题或无变异时不显示 Bootstrap 区间。只有可代表目标任务的样本才能用于外推。人工复核不是盲评。</p></details></section>`
}
function overview(){
 const g=run.groups[pick],m=run.metrics[pick],ok=g.filter(r=>r.ok).length;
 return title('实验总览',kinds[run.kind||'sql']+'　/　'+run.title+'　/　'+run.labels.length+' 个模型配置　/　'+run.repeats+' 轮　·　'+date(run.created),jobSelect()+btn('export',icon('down',16)+' 导出'))+
 progress()+`<div class="grid">${stat('pass','任务成功率',val(m[0],0),ok+' / '+g.length+' 个任务通过',g.map((_,i)=>g.slice(0,i+1).filter(r=>r.ok).length/(i+1)))}
 ${stat('trace','工具准确率',val(m[1],1),samples(g,1)+' 次可评分调用',m[1]==null?[]:g.map(r=>r.trace.filter(t=>t.correct).length/(r.trace.length||1)),1)}
 ${stat('clock','P95 延迟',val(m[4],4),'包含推理与工具耗时',g.map(r=>r.ms),2)}
 ${stat('tokens','Token 用量',num(total(g)),m[5]==null?'成本不可用':'推理费用 '+money(m[5]*g.length),g.map(r=>total([r])),3)}</div>
 <div class="split">${comparison()}${outcome(g)}</div>
 <div class="card"><div class="head"><h2>模型横向对比</h2>${status(run)}</div>
 ${table(['模型配置','成功率','工具准确率','召回 @'+k,'回答有据率','P95','单任务成本','恢复率'],run.metrics.map((arr,j)=>`<tr><td>${dot(color(j))}${esc(choice(run,j))}</td>${arr.map((v,i)=>'<td>'+val(i===2&&k===1?run.recall1[j]:v,i)+'</td>').join('')}</tr>`).join(''))}</div>
 ${reliability()}
 ${breakdown()}
 <div class="card space"><div class="head"><h2>最近实验</h2>${btn('history','全部记录 →','link')}</div>${jobTable(jobs.slice(0,4))}</div>`
}
function breakdown(){
 const tags=[...new Set(run.cases.map(c=>c.tag||'通用'))];
 if(tags.length<2)return '';
 return `<div class="card space"><div class="head"><h2>分项任务成功率</h2><small>按题目分类 · 通过数 / 已执行数</small></div>
 ${table(['任务类型',...run.labels.map((m,i)=>choice(run,i))],tags.map(tag=>{
 const cells=run.groups.map((g,i)=>{
 const rs=g.filter((_,n)=>(run.cases[n].tag||'基础')===tag);
 const hit=rs.filter(r=>r.ok).length;
 return '<td><div class="bar" style="min-width:150px">'+track(hit/(rs.length||1),color(i))+'<span>'+hit+' / '+rs.length+'</span></div></td>'
 }).join('');
 return '<tr><td>'+esc(tag)+'</td>'+cells+'</tr>'
 }).join(''))}</div>`
}

function jobTable(list){
 return table(['实验名称','数据集','进度','状态','回归','开始时间',''],list.map(j=>`<tr data-a="open" data-id="${j.id}"><td class="wrap"><strong>${esc(j.name)}</strong><small>${esc(j.labels.join(' / '))}</small></td><td>${esc(j.title)}</td><td>${j.done} / ${j.total}</td><td>${status(j)}</td><td>${finished(j)?j.regressions.length:'—'}</td><td>${date(j.created)}</td><td>${btn('open','查看 →','link',j.id)}</td></tr>`).join(''))
}
function runs(){
 return title('实验记录','按本地时间倒序排列，进度和轨迹自动保存在本机。')+
 `<div class="card"><div class="head"><h2>全部实验 · ${jobs.length}</h2><div class="actions">${run?btn('rerun','复制当前配置')+btn('export','导出当前实验'):''}</div></div>${jobTable(jobs)}</div>`+historyPanel()
}
function historyPanel(){
 const current=jobs.find(j=>j.id===run?.id);
 if(!current?.cohort)return '';
 const series=new Map();
 for(const j of jobs.filter(j=>finished(j)&&j.cohort===current.cohort).reverse()){
  j.variants.forEach((key,i)=>{
   if(!series.has(key))series.set(key,{model:j.labels[i],points:[]});
   series.get(key).points.push({score:j.metrics[i][0],date:j.created})
  })
 }
 const rows=[...series.entries()].sort((a,b)=>b[1].points.at(-1).score-a[1].points.at(-1).score);
 return `<section class="card space"><div class="head"><h2>同条件历史排名</h2>${jobSelect()}</div><p>限定同一题集快照、题目顺序、重复轮数、并发和裁判。按模型与提示词分组，排除运行异常，按最近一次成功率排序。</p>
 ${table(['排名','模型与配置指纹','记录数','历次成功率 · 从早到晚','最近成功率'],rows.map(([key,item],i)=>
 `<tr><td>${i+1}</td><td>${esc(item.model)}<small>${key}</small></td><td>${item.points.length}</td><td class="wrap">${item.points.map(p=>'<span title="'+date(p.date)+'">'+pct(p.score)+'</span>').join(' → ')}</td><td><b>${pct(item.points.at(-1).score)}</b></td></tr>`).join(''))}</section>`
}
function trace(){
 const g=run.groups[pick],before=run.groups[base];
 const fs=['全部','失败','回归','改善',...new Set(g.map(r=>r.reason))];
 const rows=g.map((r,i)=>{
 const c=run.cases[i],a=before[i],change=a&&a.ok!==r.ok?(r.ok?'改善':'回归'):'';
 if(![r.reason,'全部',r.ok?'':'失败',change].includes(filter)||!(c.id+' '+c.question+' '+r.answer+' '+JSON.stringify(r.trace)).toLowerCase().includes(search.toLowerCase()))return '';
 return `<tr data-a="detail" data-id="${i}"><td>${esc(c.id)}<small>第 ${c.repeat} 轮</small></td><td class="wrap">${esc(c.question)}<small>${esc(c.tag||'通用')} · 标准值 ${standard(c.value)}</small></td><td class="wrap">${esc(a?.answer?.slice(0,70)||'—')}</td><td class="wrap">${esc(r.answer.slice(0,70))}</td><td>${badge(r.reason,r.ok?'ok':'bad')} ${change?badge(change,change==='改善'?'purple':'warn'):''}</td><td>${val(r.ms,4)}<small>${r.trace.length} 次工具调用</small></td><td>${btn('detail','详情','link',i)}</td></tr>`}).join('');
 return title('执行轨迹','逐题对照基线与观察模型，展开查看全部调用。',jobSelect())+progress()+
 `<div class="card"><div class="head"><div class="actions">基线 ${groupSelect('base',base)}　观察 ${groupSelect('pick',pick)}</div>${btn('retry','重测失败题','mini')}</div>
 <div class="head space"><div class="tabs">${fs.map(f=>btn('filter',esc(f),filter===f?'selected':'',f)).join('')}</div><input id="query" type="search" value="${esc(search)}" placeholder="搜索题目、回答或工具"></div>
 ${table(['题号','任务','基线回答','观察回答','结果','耗时',''],rows)}</div>`
}
function review(j,pos){
 if(!pro||run.state!=='done')return '';
 const saved=run.ratings?.find(x=>x.variant===j&&x.pos===pos);
 return `<div class="divider"><h3>人工复核 ${saved?badge(saved.verdict?'通过':'失败',saved.verdict?'ok':'bad'):''}</h3>
 <textarea id="memo${j}" rows="2" maxlength="500" placeholder="判定依据（可选）" style="width:100%;margin:8px 0">${esc(saved?.note||'')}</textarea>
 <div class="actions">${btn('rate','通过','mini',j+'/'+pos+'/1')}${btn('rate','失败','mini',j+'/'+pos+'/0')}</div></div>`
}
function waterfall(r){
 if(!r.turns.length)return '';
 const total=r.turns.reduce((s,t)=>s+t.ms,0)||1;
 let x=0;
 return `<div class="divider"><h3>模型耗时分布</h3>${r.turns.map((t,i)=>{
 const start=x;x+=100*t.ms/total;
 return '<div class="callTime"><small>轮次 '+(i+1)+'</small><span><i style="left:'+start+'%;width:'+100*t.ms/total+'%;background:'+color(i)+'"></i></span><small>'+val(t.ms,4)+'</small></div>'
 }).join('')}<small>按轮次累加模型耗时，不含工具与轮间等待。</small></div>`
}
function resultBlock(r,j,pos){
 if(!r)return '<p>尚未执行</p>';
 return `<div class="block"><div class="head"><h2>${dot(color(j))}${esc(choice(run,j))}</h2>${badge(r.reason,r.ok?'ok':'bad')}</div>
 <p>${val(r.ms,4)}　·　${total([r])} tokens　·　${money(r.cost)}</p>
 <h3 class="space">最终回答</h3><code>${esc(r.answer)}</code>
 <p>回答有据　${(run.judge?r.judge?.supported:r.grounded)==null?'未判定':(run.judge?r.judge.supported:r.grounded)?'是':'否'}　 ·　格式${r.format_ok?'通过':'不符'}</p>
 ${r.judge?'<p>裁判 '+esc(run.judge)+' · '+esc(r.judge.reason)+'</p>':''}
 ${r.votes?'<details><summary>查看三位裁判的判决</summary>'+r.votes.map(v=>'<div class="block">'+esc(v.model)+' '+badge(v.passed?'通过':'未通过',v.passed?'ok':'bad')+'<p>'+esc(v.reason)+'</p></div>').join('')+'</details>':''}
 ${review(j,pos)}
 <div class="trace"><h3>检索来源 · Recall@2　${val(r.recall[1],2)}</h3>${r.sources.map(s=>'<p>'+esc(s.title)+' · '+esc(s.definition)+'</p>').join('')||'<p>未命中</p>'}</div>
 ${r.trace.map((t,i)=>`<div class="trace"><h3>${i+1}　${esc(t.tool)}　${badge(t.output.error?'报错':t.correct==null?'已调用':t.correct?'命中':'未命中',t.correct==null?'':t.correct?'ok':'warn')}</h3><code>${esc(Object.values(t.input).join(' '))}</code>${json(t.output)}</div>`).join('')}
 ${waterfall(r)}
 <div class="divider"><h3>模型调用 · ${r.turns.length} 轮</h3><small>首轮展示初始消息，后续展示新增工具消息和响应。</small>
 ${r.turns.map((t,i)=>`<details><summary>第 ${i+1} 轮 · ${val(t.ms,4)} · ${t.usage?.total_tokens??'—'} tokens</summary>${json(t)}</details>`).join('')}</div></div>`
}
function detail(i){
 const c=run.cases[i];
 show(c.id+'　任务轨迹',`<div class="content"><h2>${esc(c.question)}</h2><p>${run.kind==='rubric'?'评分标准':'标准值'}　${standard(c.value)}　·　第 ${c.repeat} 轮　·　${esc(c.source||c.sources?.join(' / ')||'未标注来源')}</p>${c.reference?'<code>'+esc(c.reference)+'</code>':''}
 <div class="${base===pick?'':'cols'}">${chosen().map(j=>resultBlock(run.groups[j][i],j,i)).join('')}</div></div>
 <div class="head dfoot">${i?btn('detail','← 上一题','',i-1):'<span></span>'}${i+1} / ${run.groups[pick].length}${i+1<run.groups[pick].length?btn('detail','下一题 →','',i+1):'<span></span>'}</div>`,true)
}
function cost(){
 const all=run.groups.flat(),[a,b]=tokens(all),fees=all.every(r=>r.cost!=null)&&all.length?all.reduce((s,r)=>s+r.cost,0):null;
 return title('用量与成本','仅统计被测模型调用。缺失单价或用量时费用显示为横线。',jobSelect())+progress()+
 `<div class="grid">${stat('tokens','Token 总量',num(a+b),'已上报的用量')}${stat('models','输入',num(a),'Prompt tokens')}${stat('trace','输出',num(b),'Completion tokens')}${stat('cost','推理费',money(fees),'不含设备与裁判费用')}</div>
 <div class="card"><h2>各配置消耗</h2>${table(['模型','输入','输出','百万单价 · 入 / 出','总费用','每任务','总耗时'],run.groups.map((g,j)=>{
 const [x,y]=tokens(g),v=run.metrics[j][5];return `<tr><td>${dot(color(j))}${esc(choice(run,j))}</td><td>${num(x)}</td><td>${num(y)}</td><td>${run.prices[j]?.join(' / ')??'未设置'}</td><td>${money(v==null?null:v*g.length)}</td><td>${money(v)}</td><td>${val(g.reduce((s,r)=>s+r.ms,0),4)}</td></tr>`
 }).join(''))}</div><div class="card space"><div class="head"><h2>单题 Token 消耗 · 前十</h2>${groupSelect('pick',pick)}</div>
 ${run.groups[pick].map((r,i)=>[i,total([r])]).sort((a,b)=>b[1]-a[1]).slice(0,10).map(([i,v],n,list)=>`<div class="listline">${btn('detail',esc(run.cases[i].id),'link',i)}${track(v/(list[0][1]||1),color(pick))}<b>${v}</b></div>`).join('')}</div>`
}
function datasets(){
 const d=sets[setID], entries=Object.entries(sets);
 const count=entries.reduce((s,[,ds])=>s+ds.cases.length,0);
 return title('评测数据集',entries.length+' 套题集　 /　'+count+' 道任务　 /　'+new Set(entries.map(([,ds])=>ds.kind||'sql')).size+' 种评分类型',btn('import','导入 JSON')+btn('download',icon('down',15)+' 导出当前题集'))+
 `<div class="suites">${entries.map(([id,ds],i)=>`<button data-a="suite" data-id="${esc(id)}" class="suite ${setID===id?'active':''}"><div class="head"><span class="tile" style="color:${color(i)};background:${color(i)}16">${icon(['sets','models','trace','book'][i%4])}</span>${badge(ds.cases.length+' 题')}</div><b>${esc(ds.name)}</b><small>${kinds[ds.kind||'sql']} · ${new Set(ds.cases.map(c=>c.tag||'通用')).size} 类</small></button>`).join('')}</div>
 <div class="card"><div class="head"><select id="setPick" aria-label="选择题集">${entries.map(([key,v])=>opt(key,v.name,setID)).join('')}</select>${btn('useSet','使用此题集 →','primary')}</div>
 ${d.source_url?'<p class="space">GSM8K · OpenAI 官方公开测试集抽样，非全量榜单。按参考解计算步骤数分层展示。</p>':''}<p class="space">${esc(d.instruction||'在只读订单表执行 SQL，回答单个数值。')}</p>
 ${d.rows?'<details><summary>订单快照 · '+d.rows.length+' 条</summary>'+json(d.rows)+'</details>':''}
 ${d.documents?'<details><summary>检索语料 · '+Object.keys(d.documents).length+' 篇</summary>'+json(d.documents)+'</details>':''}
 ${d.fixtures?'<details><summary>工具数据与响应</summary>'+json(d.fixtures)+'</details>':''}
 ${table(['编号','分类','任务输入','标准答案','评分依据'],d.cases.map(c=>`<tr><td>${esc(c.id)}</td><td>${badge(c.tag||'通用','purple')}</td><td class="wrap">${esc(c.question)}${c.history?'<details><summary>历史消息</summary>'+json(c.history)+'</details>':''}${c.reference?'<details><summary>参考 SQL</summary><code>'+esc(c.reference)+'</code></details>':''}</td><td class="wrap">${standard(c.value)}</td><td class="wrap">${c.expected?json(c.expected):esc(c.source||c.sources?.join(' · ')||kinds[d.kind||'sql'])}${c.fail_once?badge('首次故障','warn'):''}</td></tr>`).join(''))}</div>`
}
function modelPage(){
 return title('模型与 Agent','本机推理、云模型与自定义服务统一接入。凭据仅由服务端读取。',btn('guide','接入说明')+btn('refresh',icon('refresh',15)+' 重新检测'))+
 `<div class="head title"><h2>服务接入</h2><small>已配置表示检测到凭据，不代表已成功调用。</small></div>
 <div class="suites">${providers.map((p,i)=>`<section class="card endpoint"><div class="head"><span class="tile">${icon(p.kind==='agent'?'trace':'models')}</span>${badge(p.ready?(p.env?'已配置':'免密配置'):'待配置',p.ready?'ok':'')}</div><h2>${esc(p.name)}</h2><small>${esc(p.host)}</small><code>${esc(p.env||'HTTP Agent')}</code>${p.ready?btn('provider','新建评测 →','link',i):btn('guide','配置指南 →','link')}</section>`).join('')}
 <section class="card endpoint"><span class="tile">${icon('trace')}</span><h2>自定义 Agent</h2><p>通过 HTTP 接入工作流、检索服务或自研 Agent。</p><div class="divider">${btn('guide','查看接口契约 →','link')}</div></section></div>
 <div class="card"><div class="head"><h2>本机模型 · LM Studio</h2>${badge(models.length+' 个模型')}</div>
 ${table(['模型 ID','服务地址','关联实验',''],models.map((m,i)=>`<tr><td>${esc(m)}</td><td>127.0.0.1:1234</td><td>${jobs.filter(j=>j.labels.includes(m)).length}</td><td>${btn('useModel','发起评测 →','link',i)}</td></tr>`).join(''))}</div>`
}
function guide(){
 show('连接模型或外部 Agent',`<div class="content stack"><h3>云模型</h3><p>在启动工作台的环境中设置服务卡片上的环境变量，重启后选择厂商，填写账号可用的模型 ID。不要把密钥粘贴到模型 ID、提示词或题集。</p>
 <h3>自定义服务</h3><p>复制项目下的 connections.example.json 为 connections.local.json，按需修改地址和凭据变量，再点重新检测。仅可使用 HTTPS 或回环 HTTP。</p>
 ${json([{name:'MyAgent',kind:'agent',url:'http://127.0.0.1:8791/run'}])}
 <p>服务接收 POST JSON，含 agent、kind、question、instruction、prompt、history、documents。返回 answer 字符串，可附 sources、trace 和 usage。标准答案不会放入请求，工具题会传模拟资源。</p>
 ${json({answer:'成都',sources:[],trace:[],usage:{prompt_tokens:25,completion_tokens:2}})}
 <p>支持 Chat Completions 的网关使用 kind 为 chat，url 填写完整调用地址。外部 Agent 暂不参与 QueryLab 的只读 SQL 执行。</p></div>`)
}
function book(){
 return title('指标说明','Agent Bench · 通用评测　/　pp 表示百分点')+
 `<div class="stack">${labels.map((l,i)=>`<section class="card"><h2>${l}　<span class="muted">${en[i]}</span></h2><p>${rules[i]}</p></section>`).join('')}
 <section class="card"><h2>如何读图</h2><p>总览顶部四个数值对应观察模型。迷你图按任务顺序展示累计成功率、单题工具准确率、耗时和 Token。比较区百分比使用 0–100% 刻度，耗时与费用以两组较大值为上限。表中同一题由通过变为失败即为回归。实验状态按首个配置与所有其他配置比较。</p></section></div>`
}

function show(name,content,drawer=false){
 modal.className=drawer?'drawer':'';
 modal.innerHTML=`<div class="head dhead"><h2>${esc(name)}</h2>${btn('close','关闭 ×','flat')}</div>`+content;
 if(!modal.open)modal.showModal();modal.scrollTop=0
}
function download(obj,name){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));a.download=name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function routeOptions(selected,judge=false){
 return models.map(m=>opt(m,(judge?'裁判 · ':'本机 · ')+m,selected)).join('')+
 providers.filter(p=>!judge||p.kind==='chat').map(p=>'<option value="'+esc(p.name)+'::" '+(p.ready?'':'disabled ')+(selected.startsWith(p.name+'::')?'selected':'')+'>'+esc(p.name+(p.ready?(p.kind==='agent'?' · Agent':' · API'):' · 未配置'))+'</option>').join('')
}
function target(box){
 const prefix=box.querySelector('select').value;
 return prefix.endsWith('::')?prefix+box.querySelector('.remoteID').value.trim():prefix
}
const strategies={overlap:'字符重合',bm25:'BM25',dense:'Nomic 向量',hybrid:'混合 RRF',rerank:'混合 + Qwen 重排'};
function config(m,prompt='',prices,method='overlap'){
 const remote=m.includes('::');
 if(prices===undefined)prices=remote?null:[0,0];
 return `<div class="block config"><div class="head"><select aria-label="模型或 Agent 服务" required>${routeOptions(m)}</select>${btn('remove','移除','flat mini')}</div>
 <input class="remoteID" style="width:100%;margin-top:10px" placeholder="模型或 Agent ID（请勿填写密钥）" ${remote?'required':'hidden'} value="${esc(m.split('::')[1]||'')}">
 <label class="strategy">检索策略<select class="method">${Object.entries(strategies).map(([k,v])=>opt(k,v,method)).join('')}</select></label>
 <details ${prompt||remote?'open':''}><summary>附加提示词与单价</summary>
 <textarea rows="2" style="width:100%" placeholder="可用于同模型提示词 A/B 测试" maxlength="1200">${esc(prompt)}</textarea>
 <div class="pair">${['输入','输出'].map((t,i)=>`<label>${t}美元 / 百万 Token<input type="number" min="0" max="1000000" step="any" placeholder="未知" value="${prices?.[i]??''}"></label>`).join('')}</div></details></div>`
}
const defaultTarget=()=>models[0]||providers.find(p=>p.ready)?.name+'::';
function remoteNotice(){
 const use=[...modal.querySelectorAll('.config select,.judgeBox select')].some(s=>!s.disabled&&s.value.endsWith('::'));
 $('#consent').hidden=!use;
 $('#accept').required=use;
 $('#accept').checked=false;
}
function selectTasks(ids=[]){
 const set=sets[$('#ds').value];
 const rubric=set.kind==='rubric';
 $('#retrievalPanel').hidden=set.kind!=='rag';
 $('#toolPanel').hidden=set.kind!=='tool';
 $('#configs').classList.toggle('rag',set.kind==='rag');
 $('#stepPanel').hidden=$('#steps').disabled=set.kind!=='workflow';
 $('#multiJudge').hidden=!rubric;
 for(const field of modal.querySelectorAll('#multiJudge select,#multiJudge input'))field.disabled=!rubric;
 $('#judgeTitle').textContent=rubric?'开放任务评分模型 · 必选':'回答有据率裁判 · 仅在有证据时生效';
 $('#judge').required=rubric;
 $('#judge').options[0].textContent=rubric?'请选择评分模型':'按题型使用规则 · 没有证据时不评分';
 $('.pick').innerHTML=set.cases.map(c=>`<label class="check"><input type="checkbox" value="${esc(c.id)}" ${!ids.length||ids.includes(c.id)?'checked':''}>${esc(c.id+' · '+c.question)}</label>`).join('');
 estimate()
}
function estimate(){
 const n=modal.querySelectorAll('.pick input:checked').length;
 $('#estimate').textContent=n+' 道题　·　'+(n*modal.querySelectorAll('.config').length*Number($('#rounds').value))+' 个推理任务'
}
function experiment(copy=false,ids=[],model,prompt='',source=run){
 if(!models.length&&!providers.some(p=>p.ready))return show('推理服务离线','<div class="content">请在「模型与 Agent」查看接入说明，或启动 LM Studio 后刷新。</div>');
 const j=copy?source:null;
 if(j&&!Object.hasOwn(sets,j.set))throw Error('原数据集已不可用，请重新导入');
 if(j&&[...j.labels,j.judge,...(j.panel||[])].some(m=>m&&!models.includes(m)&&!providers.some(p=>p.ready&&m.startsWith(p.name+'::'))))throw Error('历史模型当前不可用，请新建配置');
 const ms=j?.labels||(model?[model]:['qwen2.5-7b-instruct','qwen3-8b'].every(m=>models.includes(m))?['qwen2.5-7b-instruct','qwen3-8b']:models.length?models.slice(0,2):[defaultTarget()]);
 show('新建评测实验',`<form id="experiment"><div class="content stack">
 <label>实验名称<input required id="name" maxlength="80" value="${esc(j?j.name.slice(0,70)+(ids.length?(source===run?' · 失败重测':' · 筛选重测'):' · 复测'):sets[setID].name+' · '+date(Date.now()/1000))}"></label>
 <div class="pair"><label style="flex:2">黄金数据集<select id="ds">${Object.entries(sets).map(([id,d])=>opt(id,d.name+' · '+d.cases.length+' 题',j?.set||setID)).join('')}</select></label>
 <label>重复轮数<input required id="rounds" type="number" min="1" max="5" value="${j?.repeats||1}"></label>
 <label>并发数<input required id="workers" type="number" min="1" max="4" value="${j?.workers||1}"></label></div>
 <details><summary>选择评测题目</summary><div class="actions">${btn('all','全选','mini')}${btn('none','清空','mini')}</div><div class="pick"></div></details>
 <div><div class="head"><h3>模型或 Agent · 第一组为基线</h3>${btn('add','＋ 添加模型','link')}</div>
 <div id="configs">${ms.map((m,i)=>config(m,j?.prompts[i]??prompt,j?j.prices[i]:undefined,j?.retrievers?.[i]||j?.retriever)).join('')}</div></div>
 <div id="toolPanel">${btn('compareTool','创建工具输出约束 A/B 对照','mini')}<p>保留第一组模型、单价和提示词。第二组增加只返回 value 的约束，设为至少三轮、单并发。确认后再启动。</p></div>
 <div id="retrievalPanel">${btn('compareRag','以第一组配置创建四种检索对照','mini')}<p>BM25、Nomic、混合与重排共用同一生成模型。向量检索需本机 Nomic，重排另需 Qwen3 8B。外部 Agent 请选择字符重合，由服务自行检索。</p></div>
 <label id="stepPanel">MCP 单题推理轮数上限<input id="steps" type="number" min="1" max="10" required value="${j?.max_steps||10}"></label>
 <div class="judgeBox"><label><span id="judgeTitle">回答有据率判定</span><select id="judge">${opt('','按题型使用规则 · 没有证据时不评分',j?.judge)}${routeOptions(j?.judge||'',true)}</select></label>
 <input class="remoteID" style="width:100%;margin-top:8px" placeholder="裁判模型 ID" ${j?.judge?.includes('::')?'required':'hidden'} value="${esc(j?.judge?.split('::')[1]||'')}"></div>
 <div id="multiJudge"><details ${j?.panel?.length?'open':''}><summary>三裁判多数表决（可选）</summary>
 <p>同时选择两位额外裁判，三位裁判必须不同。每个回答将进行三次评分，建议避免被测模型自评。</p>
 ${[0,1].map(i=>{const m=j?.panel?.[i]||'';return `<div class="judgeBox space"><label>裁判 ${i+2}<select>${opt('','不启用',m)}${routeOptions(m,true)}</select></label><input class="remoteID" placeholder="裁判模型 ID" ${m.includes('::')?'required':'hidden'} value="${esc(m.split('::')[1]||'')}"></div>`}).join('')}</details></div>
 <small>本机默认 API 费用为零。外部服务按报价填写，两项留空则不估算。开放任务由裁判决定通过与否，其他题型的裁判只影响有据率。</small>
 <div id="consent" hidden><label class="check notice warn"><input type="checkbox" id="accept">确认将本次任务输入或证据发送至选定的外部接口，调用可能产生费用。</label></div><p id="formError" role="alert" style="color:var(--red)"></p></div>
 <div class="head dfoot"><b id="estimate"></b><button class="primary" type="submit">启动实验 →</button></div></form>`);
 if(j)$('#experiment').snapshot={set:j.set,dataset:j.dataset};
 selectTasks(ids.length?ids:j?.cases.map(c=>c.id));remoteNotice()
}
async function submit(e){
 e.preventDefault();const button=e.target.querySelector('[type=submit]');button.disabled=true;
 try{
 if(e.target.id==='experiment'){
 const inputs=[...modal.querySelectorAll('.config')];
 const cfg={retrievers:inputs.map(x=>x.querySelector('.method').value),max_steps:+$('#steps').value,panel:$('#multiJudge').hidden?[]:[...modal.querySelectorAll('#multiJudge .judgeBox')].map(target).filter(Boolean),name:$('#name').value,set:$('#ds').value,repeats:+$('#rounds').value,workers:+$('#workers').value,judge:target($('.judgeBox')),
 ids:[...modal.querySelectorAll('.pick input:checked')].map(c=>c.value),labels:inputs.map(target),prompts:inputs.map(x=>x.querySelector('textarea').value),
 prices:inputs.map(x=>{const v=[...x.querySelectorAll('input[type=number]')].map(i=>i.value);if(v.every(p=>p===''))return null;if(v.includes(''))throw Error('请填写两项单价，或全部留空');return v.map(Number)})};
 if(!cfg.ids.length)throw Error('至少选择一道题');
 if(e.target.snapshot?.set===cfg.set)cfg.expected_dataset=e.target.snapshot.dataset;
 const fp=JSON.stringify(cfg);
 if(e.target.lastConfig!==fp){e.target.lastConfig=fp;e.target.ticket=crypto.randomUUID()}
 const j=await api('start',cfg,e.target.ticket);modal.close();onUpdate?.();await reload(j.id,'overview');note('实验已启动')
 }else{
 const data=JSON.parse(await $('#file').files[0].text());
 const out=await api('import',data);setID=out.id;modal.close();onUpdate?.();await reload();note('已导入数据集')
 }
 }catch(err){$('#formError').textContent=err.message;button.disabled=false}
}
function scrollTop(){if(embedded)root.host.closest('main').scrollTop=0;else window.scrollTo(0,0)}
function go(v){view=v;draw();scrollTop()}
async function action(e){
 const b=e.target.closest('[data-a]');if(!b)return;
 const a=b.dataset.a,id=b.dataset.id;
 switch(a){
 case 'nav':return go(id);
 case 'matrixCell':{
 const [job,index]=id.split('/');
 if(!await reload(job))return;pick=+index;base=pick===0&&run.labels.length>1?1:0;
 return go('overview')}
 case 'library':return go('sets');
 case 'history':return go('runs');
 case 'book':return go('book');
 case 'open':await reload(id,'overview');return scrollTop();
 case 'refresh':await connect();await reload();return note('工作空间已刷新');
 case 'close':return modal.close();
 case 'detail':return detail(+id);
 case 'reason':case 'traces':filter=id||'全部';search='';return go('trace');
 case 'filter':filter=id;return draw();
 case 'export':return download(run,'agentbench-'+run.id);
 case 'download':return download(sets[setID],setID);
 case 'new':case 'useSet':await connect();return experiment();
 case 'guide':return guide();
 case 'suite':setID=id;draw();return;
 case 'provider':return experiment(false,[],providers[+id].name+'::');
 case 'useModel':return experiment(false,[],models[+id]);
 case 'rerun':await connect();return experiment(true);
 case 'retry':{
 await connect();const ids=run.groups[pick].flatMap((r,i)=>r.ok?[]:[run.cases[i].id]);if(!ids.length)return note('没有需要重测的失败题');return experiment(true,ids)}
 case 'resume':if(confirm('将使用原实验配置继续。中断时未写入检查点的请求可能再次计费。继续吗？')){await api('resume',{id:run.id});onUpdate?.();stopping=false;await reload()}return;
 case 'rate':{
 const [variant,pos,verdict]=id.split('/').map(Number);
 const memo=$('#memo'+variant).value;
 await api('rate',{id:run.id,variant,pos,verdict:Boolean(verdict),note:memo});
 await reload();detail(pos);return
 }
 case 'stop':await api('stop',{id:run.id});onUpdate?.();stopping=true;return draw();
 case 'import':return show('导入黄金数据集',`<form><div class="content stack"><p>从数据集页面导出 JSON 可获得完整模板。请按所选题集的评分类型保留对应字段。</p>${json({name:'自建样本',kind:'text',instruction:'只回答分类',cases:[{id:'A01',question:'商品何时发货？',value:'物流'}]})}<input type="file" id="file" required accept=".json"><p id="formError" role="alert"></p><button type="submit" class="primary">导入为独立版本</button></div></form>`);
 case 'compareTool':
 case 'compareRag':{
 const first=$('.config'),m=target(first);
 if(a==='compareRag'&&m.includes('::'))return $('#formError').textContent='请先选择本机生成模型';
 if(modal.querySelectorAll('.config').length>1&&!confirm('用第一组模型、提示词和价格替换当前表单中的其他组？'))return;
 const prices=[...first.querySelectorAll('input[type=number]')].map(x=>x.value);
 if(a==='compareTool'){
 const prompt=first.querySelector('textarea').value;
 const hint='工具成功后，最后一条消息只能逐字复制工具返回的 value 字段内容。去掉字段名和外层引号，不写句子、编号、标点、单位、解释或 Markdown。工具失败时仍按任务指令处理。';
 const next=[prompt,hint].filter(Boolean).join('\n');
 if(prompt.includes(hint)||next.length>1200)return $('#formError').textContent='请先精简第一组提示词并移除已有的输出约束';
 $('#configs').innerHTML=config(m,prompt,prices)+config(m,next,prices);
 $('#rounds').value=Math.max(3,Math.min(5,Number($('#rounds').value)));
 $('#workers').value=1;
 $('#formError').textContent='';
 }else $('#configs').innerHTML=['bm25','dense','hybrid','rerank'].map(method=>config(m,first.querySelector('textarea').value,prices,method)).join('');
 remoteNotice();return estimate()}
 case 'add':if(modal.querySelectorAll('.config').length<4)$('#configs').insertAdjacentHTML('beforeend',config(defaultTarget()));else $('#formError').textContent='最多 4 个配置';remoteNotice();return estimate();
 case 'remove':if(modal.querySelectorAll('.config').length>1)b.closest('.config').remove();remoteNotice();return estimate();
 case 'all':case 'none':modal.querySelectorAll('.pick input').forEach(x=>x.checked=a==='all');remoteNotice();return estimate();
 }
}
root.addEventListener('click',e=>action(e).catch(err=>note(err.message)));
root.addEventListener('submit',submit);
root.addEventListener('change',e=>{
 const {id,value}=e.target;
 if(id==='job')return reload(value).catch(err=>note(err.message));
 if(id==='ds'){if($('#name').value.includes(' · ')&&!$('#name').matches(':focus')){const old=$('#name').value;if(Object.values(sets).some(d=>old.startsWith(d.name+' · ')))$('#name').value=sets[value].name+' · '+date(Date.now()/1000)}selectTasks();return remoteNotice()}
 if(modal.open){if(e.target.matches('.config select:not(.method),.judgeBox select')){
 const box=e.target.closest('.config,.judgeBox'),field=box.querySelector('.remoteID');
 const remote=value.endsWith('::');field.hidden=!remote;field.required=remote;field.value='';
 for(const n of box.querySelectorAll('input[type=number]'))n.value=remote?'':'0';
 if(box.querySelector('details'))box.querySelector('details').open=remote;
 remoteNotice()
 }
 if($('#estimate'))estimate();return}
 if(id==='metricType')matrixIndex=+value;
 else if(id==='pick'){pick=+value;filter='全部'}
 else if(id==='base')base=+value;
 else if(id==='depth')k=+value;
 else if(id==='setPick')setID=value;
 else return;
 draw()
});
root.addEventListener('input',e=>{if(e.target.id==='query'){search=e.target.value;const pos=e.target.selectionStart;draw();$('#query').focus();$('#query').setSelectionRange(pos,pos)}});
if(!embedded){
 $('#reload').innerHTML=icon('refresh');
 Promise.all([connect(),reload(new URLSearchParams(location.search).get('run')||undefined)]).catch(err=>note(err.message));
}
const poll=setInterval(()=>{
 if((!embedded||!page.hidden)&&!modal.open&&(busy(run)||['runs','matrix'].includes(view)&&jobs.some(busy))&&!root.activeElement?.matches('select,input,textarea'))reload().catch(err=>note(err.message))
},2300);
return {
 async visit(next,id){
  if(!Object.hasOwn(nav,next))return;
  page.hidden=false;page.textContent='正在加载…';
  await reload(id,next);
 },
 async create(key,prompt){
  const [,data]=await Promise.all([connect(),api('index')]);
  sets=data.sets;setID=Object.hasOwn(sets,key)?key:'tools';experiment(false,[],undefined,prompt)
 },
 async retest(id,ids){
  if(!ids.length)throw Error('当前没有选中题目');
  const ticket=++sequence;
  const [,data,original]=await Promise.all([connect(),api('index'),api('run/'+id)]);
  if(ticket!==sequence)return;
  sets=data.sets;
  const current=new Set(sets[original.set]?.cases.map(c=>c.id));
  if(ids.some(k=>!current.has(k)))throw Error('原题目已变更，请重新选择');
  experiment(true,ids,undefined,'',original)
 },
 hide(){sequence++;page.hidden=true},
 destroy(){clearInterval(poll);clearTimeout(timer)}
}
}
if(document.querySelector('#nav')){
 if(location.pathname==='/classic')location.replace('/'+(location.search||'?view=matrix'));
 else mountAnalysis(document)
}
