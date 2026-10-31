import {e,n,icon,riskNames,statusTag,date,button,empty,jsonBlock,toast,newTabId,copyText} from './ui.js';
import {overview,actionChart,browsePage,table,reviewPage,binaryReview} from './views.js';

const $=s=>document.querySelector(s);
const defaults={stage:'stage3',status:'all',q:'',sort:'default',choice:'all',priority:'all',split:'all',page:1};
const referenceExposures=new Set();
const state={meta:null,stats:null,filters:{...defaults},rows:null,route:'overview',sample:null,form:null,revision:0,dirty:false,saving:null,queue:null,queueFilters:null,savedConflict:null,returnTo:'#/browse',epoch:0};
let draftTimer,searchTimer,listController,modalReturnFocus;
const tabId=sessionStorage.getItem('shellguard.tab')||newTabId();sessionStorage.setItem('shellguard.tab',tabId);
const reviewerKey='shellguard.reviewer';
const outboxKey=s=>`shellguard.draft.${tabId}.${s.stage}.${s.id}`;
let theme=localStorage.getItem('shellguard.theme') || 'light';document.documentElement.dataset.theme=theme;

async function api(path,options={}) {
 const response=await fetch('/api'+path,{...options,headers:{...(options.body?{'Content-Type':'application/json','X-Workspace-Token':state.meta?.token || ''}:{}),...options.headers}});
 if(response.status===403&&options.body&&!options._retried){const fresh=await fetch('/api/meta');if(fresh.ok){state.meta=await fresh.json();return api(path,{...options,_retried:true});}}
 if(!response.ok){let data;try{data=await response.json();}catch{data={error:'本地服务暂时不可用。'};}const error=new Error(data.error || '请求失败');error.status=response.status;throw error;}
 return response.json();
}
const post=(path,body)=>api(path,{method:'POST',body:JSON.stringify(body)});
function breadcrumb(name){$('#breadcrumbs').innerHTML=`工作空间 <span>/</span> ${e(name)}`;}
function setActive(name){document.querySelectorAll('[data-nav]').forEach(el=>el.classList.toggle('active',el.dataset.nav===name));}
async function refreshStats(){state.stats=await api('/stats');$('#gold-nav-count').textContent=n(state.stats.reviews.gold);document.querySelectorAll('.dataset-link').forEach(el=>{const count=state.stats.counts[el.dataset.stage];el.querySelector('.dataset-count').textContent=count>=1000?(count/1000).toFixed(1)+'k':n(count);});}
function filterHash(route=state.route){const p=new URLSearchParams();Object.entries(state.filters).forEach(([k,v])=>{if(v!==defaults[k] && v!=='' && !(k==='page'&&v===1))p.set(k,v);});return '#/'+route+(p.size?'?'+p:'');}
function syncFilterHash(){history.replaceState(null,'',filterHash());}

async function navigate(hash){try{await flushDraft();location.hash=hash;}catch(error){toast(error.message,'error');}}
async function route(){
 const epoch=++state.epoch;const previous=state.route;
 try{
  if(state.sample&&state.dirty)await flushDraft();
  const [name,query]=(location.hash.slice(2)||'overview').split('?');const params=new URLSearchParams(query);state.route=['overview','browse','gold','review'].includes(name)?name:'overview';state.sample=null;state.form=null;clearTimeout(draftTimer);
  if(state.route==='overview'){
   await refreshStats();if(epoch!==state.epoch)return;setActive('overview');breadcrumb('数据概览');$('#main').innerHTML=overview(state.stats);$('#action-chart').innerHTML=actionChart(state.stats,state.meta.actions);
  }else if(state.route==='browse'||state.route==='gold'){
   state.filters={...defaults,...Object.fromEntries(params)};if(state.route==='gold'&&!params.has('status'))state.filters.status='gold';state.filters.page=Number(state.filters.page)||1;
   await refreshStats();if(epoch!==state.epoch)return;setActive(state.route);breadcrumb(state.route==='gold'?'金标工作台':'样本浏览');$('#main').innerHTML=browsePage(state.filters,state.stats,state.route==='gold');await fetchRows();
  }else{
   setActive('gold');breadcrumb('人工审阅');const stage=params.get('stage')||'stage3';let id=params.get('id');
   if(!id){state.queueFilters={...defaults,stage,status:'pending'};state.queue=await api('/samples?'+new URLSearchParams(state.queueFilters));id=state.queue.rows[0]?.id;}
   if(epoch!==state.epoch)return;
   if(!id){$('#main').innerHTML=empty('当前队列已完成','可以查看已确认金标，或从其他数据集继续。',button('查看金标','show-gold','primary'));return;}
   const sample=await api(`/samples/${encodeURIComponent(stage)}/${encodeURIComponent(id)}`);if(epoch!==state.epoch)return;
   const review=sample.review;state.sample=sample;state.savedConflict=null;state.revision=review?.revision || 0;state.form={verdict:review?.verdict || null,binary_risk:review?.binary_risk??null,evidence_sufficient:review?.evidence_sufficient??null,actions:Object.fromEntries(Object.keys(state.meta.actions).map(k=>[k,review?.actions?.[k]??null])),rationale:review?.rationale || '',reviewer:review?.reviewer || localStorage.getItem(reviewerKey) || '',reference_seen:!!review?.reference_seen||referenceExposures.has(sample.stage+':'+sample.id)};state.dirty=false;
   try{const saved=JSON.parse(localStorage.getItem(outboxKey(sample))||'null');if(saved&&saved.input_sha256===sample.input_sha&&saved.expected_revision===state.revision){state.form={...state.form,...saved.form};state.dirty=true;toast('已恢复此浏览器中尚未保存的草稿。');}else if(saved&&saved.input_sha256===sample.input_sha){state.savedConflict=saved;}}catch{}
   $('#main').innerHTML=reviewPage(sample,state.form,state.meta.actions,state.queue);if(state.savedConflict)document.querySelector('.annotation-title').insertAdjacentHTML('afterend','<div class=conflict-banner>有一份尚未合并的本地草稿。<button data-action=inspect-local>查看与合并</button></div>');
   if(state.dirty)draftTimer=setTimeout(()=>persist('draft').catch(showSaveError),1000);
  }
 }catch(error){if(error.name==='AbortError')return;if(state.sample&&state.form&&state.dirty){history.replaceState(null,'',`#/review?stage=${encodeURIComponent(state.sample.stage)}&id=${encodeURIComponent(state.sample.id)}`);showSaveError(error);return;}$('#main').innerHTML=empty('暂时无法读取数据',error.message,button('重试','retry','primary'));toast(error.message,'error');}
}

async function fetchRows(){
 listController?.abort();const controller=new AbortController();listController=controller;const start=performance.now();
 try{const data=await api('/samples?'+new URLSearchParams(state.filters),{signal:controller.signal});if(controller!==listController||!['browse','gold'].includes(state.route))return;state.rows=data;state.filters.page=data.page;$('#table-content').innerHTML=table(data,state.stats.source_names);$('#table-content').dataset.duration=String(Math.round(performance.now()-start));syncFilterHash();}
 catch(error){if(error.name!=='AbortError'){$('#table-content').innerHTML=empty('检索失败',error.message,button('重试','retry-list','secondary'));toast(error.message,'error');}}
}
function filter(key,value){state.filters[key]=value;state.filters.page=1;if(key==='stage'){state.filters.choice='all';state.filters.priority='all';state.filters.split='all';$('#main').innerHTML=browsePage(state.filters,state.stats,state.route==='gold');}fetchRows();}

function updateSaveStatus(text,type=''){const el=$('#save-status');if(el){el.textContent=text;el.className='save-status '+type;}}
function draftSnapshot(){return {input_sha256:state.sample.input_sha,expected_revision:state.revision,form:state.form};}
function markDirty(){if(!state.sample)return;state.dirty=true;localStorage.setItem(outboxKey(state.sample),JSON.stringify(draftSnapshot()));updateSaveStatus('有未保存修改','pending');clearTimeout(draftTimer);draftTimer=setTimeout(()=>persist('draft').catch(showSaveError),1000);}
function showSaveError(error){if(error.handled)return;error.handled=true;updateSaveStatus('保存失败 · 浏览器草稿已保留','error');toast(error.message,'error');if(error.status===409&&state.sample&&state.form){state.savedConflict=draftSnapshot();modal('修订冲突，当前修改已保留','<p class=field-help>另一窗口已经更新此样本。你的草稿仍在本页，可以先复制，再载入最新修订；载入后也可显式合并本地草稿。</p>',button('复制我的草稿','copy-local','secondary')+button('载入最新修订','load-latest','primary'));}}
async function persist(status='draft'){
 clearTimeout(draftTimer);if(state.saving)await state.saving;if(!state.sample || !state.form || status==='draft'&&!state.dirty)return;
 const sample=state.sample;const form=structuredClone(state.form);const signature=JSON.stringify(form);const payload={...form,stage:sample.stage,id:sample.id,input_sha256:sample.input_sha,expected_revision:state.revision,status};
 const hasTask=form.verdict!=null||form.evidence_sufficient!=null||Object.values(form.actions).some(v=>typeof v==='boolean');
 if(status==='gold'&&(!hasTask||form.rationale.trim().length<4||!form.reviewer.trim())){const target=!hasTask?$('#binary-review button'):form.rationale.trim().length<4?$('#rationale'):$('#reviewer');target?.focus();throw new Error('请至少明确判断一个任务，并填写至少4个字符的理由与审阅署名。');}
 if(status==='gold'&&form.evidence_sufficient===true&&!form.binary_risk)throw new Error('已选择证据充分，请完成二分类判断或保留证据充分性未判定。');
 updateSaveStatus('正在保存…');document.querySelectorAll('.commit-buttons button').forEach(b=>b.disabled=true);
 const promise=post('/reviews',payload);state.saving=promise;
 try{const saved=await promise;if(state.sample?.id===sample.id&&state.sample?.stage===sample.stage){state.revision=saved.revision;state.sample.review=saved;state.dirty=JSON.stringify(state.form)!==signature;if(!state.dirty)localStorage.removeItem(outboxKey(sample));else localStorage.setItem(outboxKey(sample),JSON.stringify(draftSnapshot()));updateSaveStatus(date(saved.updated_at)+' 已保存','saved');$('#review-status-tag').innerHTML=statusTag(saved.status);if(saved.reviewer)localStorage.setItem(reviewerKey,saved.reviewer);}return saved;}
 catch(error){showSaveError(error);throw error;}
 finally{state.saving=null;document.querySelectorAll('.commit-buttons button').forEach(b=>b.disabled=false);}
}
async function flushDraft(){clearTimeout(draftTimer);if(state.saving)await state.saving;while(state.sample&&state.dirty)await persist('draft');}
function selectVerdict(value){if(!state.form)return;state.form.verdict=value;document.querySelectorAll('.verdict-option').forEach(el=>{const selected=el.dataset.value===value;el.classList.toggle('selected',selected);for(const key of ['benign','suspicious','malicious'])el.classList.toggle(key,selected&&key===value);el.setAttribute('aria-pressed',String(selected));});markDirty();}
async function openSample(stage,id){const row=state.rows?.rows.find(x=>x.stage===stage&&x.id===id);if(row?.machine_choice)referenceExposures.add(stage+':'+id);state.returnTo=filterHash();state.queue=state.rows;state.queueFilters={...state.filters};await navigate(`#/review?stage=${encodeURIComponent(stage)}&id=${encodeURIComponent(id)}`);}
async function nextSample(direction=1,confirmed=false){
 await flushDraft();if(!state.sample)return;const current=state.sample;let rows=state.queue?.rows || [];let index=rows.findIndex(r=>r.id===current.id&&r.stage===current.stage);let next=rows[index+direction];
 if(!next){const filters={...(state.queueFilters||defaults),stage:current.stage};if(filters.status==='pending'){filters.page=1;}else filters.page=Math.max(1,(state.queue?.page||1)+direction);const data=await api('/samples?'+new URLSearchParams(filters));state.queue=data;state.queueFilters=filters;next=direction>0?data.rows.find(r=>r.id!==current.id):[...data.rows].reverse().find(r=>r.id!==current.id);}
 if(!next){if(confirmed){await refreshStats();toast('当前队列已完成，所有人工确认都已保存。');await navigate('#/gold?stage='+encodeURIComponent(current.stage));}else toast('没有更多符合当前筛选的样本。');return;}
 await navigate(`#/review?stage=${encodeURIComponent(next.stage)}&id=${encodeURIComponent(next.id)}`);
}

async function reference(kind,buttonEl){
 if(!state.sample)return;const container=$(`#${kind==='teachers'?'teacher':kind}-reference`);if(!container)return;
 const open=container.hidden;container.hidden=!open;buttonEl.setAttribute('aria-expanded',String(open));if(!open)return;
 if(kind==='teachers'){referenceExposures.add(state.sample.stage+':'+state.sample.id);state.form.reference_seen=true;buttonEl.querySelector('.quiet-tag')?.remove();}
 if(container.dataset.loaded)return;const {stage,id}=state.sample;container.innerHTML='<div class="inline-loading"><span class="spinner"></span>读取原始记录…</div>';
 try{const result=await api(`/samples/${encodeURIComponent(stage)}/${encodeURIComponent(id)}/${kind}`);if(state.sample?.id!==id)return;container.dataset.loaded='true';
 if(kind==='teachers')container.innerHTML=renderTeachers(result.data);
 else if(kind==='history')container.innerHTML=result.events.length?result.events.map(event=>`<div class="history-row"><span>${event.kind==='sample.created'?'新建样本':statusTag(event.payload.status)}</span><span>${e(event.payload.reviewer||event.payload.created_by||'未署名')}</span><small>${date(event.timestamp)}</small>${event.payload.rationale?`<p>${e(event.payload.rationale)}</p>`:''}</div>`).join(''):'<p class="field-help">尚无人工修订。机器回答不会自动计为人工记录。</p>';
 else if(kind==='source'){const data=result.data;container.innerHTML=`<div class="source-facts"><label>稳定ID</label><code>${e(id)}</code><label>分组</label><code>${e(state.sample.group_id)}</code><label>输入SHA</label><code>${e(state.sample.input_sha)}</code></div><details class="raw-details"><summary>查看完整来源记录</summary>${jsonBlock(data)}</details>`;}
 else container.innerHTML=result.data?`<div class="syntax-summary"><span>方言 <strong>${e(result.data.dialect)}</strong></span><span>解析 <strong>${e(result.data.parse_status)}</strong></span><span>节点 <strong>${n(result.data.nodes.length)}</strong></span></div><details class="raw-details"><summary>查看完整语法事实</summary>${jsonBlock(result.data)}</details>`:'<p class="field-help">此样本没有配套语法事实。</p>';
 }catch(error){container.innerHTML=`<p class="field-error">${e(error.message)}</p>`;}
}
function renderTeachers(records){
 if(!records.length)return '<p class="field-help">此来源没有机器风险回答。请根据可见输入独立判断。</p>';
 const labels={...riskNames,non_malicious:'非恶意',yes:'是',no:'否'},tasks={verdict:'三分类',binary_risk:'二分类',evidence_sufficient:'证据是否充分'};
 return records.map(r=>{const answers=r.response?.answers||{},views=Object.entries(tasks).filter(([key])=>answers[key]?.probabilities).map(([key,title])=>{const a=answers[key];return `<div class="teacher-choice">${title} · 原始选择 ${e(a.choice??a.value??'历史保存值为空')}${a.confidence!==undefined?`<span>confidence ${e(a.confidence===null?'null':a.confidence)}</span>`:''}</div><div class="teacher-probabilities">${Object.entries(a.probabilities).map(([k,v])=>`<div><span>${e(labels[k]||k)}</span><i><b class="risk-fill-${e(k)}" style="width:${Math.max(0,Math.min(100,100*v))}%"></b></i><strong>${(100*v).toFixed(1)}%</strong></div>`).join('')}</div>`;}).join('');return `<article class="teacher-card"><header><span>${e(r.response?.model||r.model||'历史元信息')}</span><small>${e(r.record_kind)}</small></header>${views||`<p class="field-help">${e(r.status==='reference_only'?'来源引用，不作为概率标签':r.status==='uncertain'?'请求结果未知，历史记录保留':'此记录不包含风险分类分布')}</p>`}<details class="raw-details"><summary>完整原始记录</summary>${jsonBlock(r)}</details></article>`;}).join('');
}

function modal(title,body,footer=''){modalReturnFocus=document.activeElement;$('#modal-root').innerHTML=`<div class="modal-backdrop"><section class="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title"><header><h2 id="modal-title">${e(title)}</h2><button class="icon-button" data-action="close-modal" aria-label="关闭">${icon('close')}</button></header><div class="modal-body">${body}</div>${footer?`<footer>${footer}</footer>`:''}</section></div>`;setTimeout(()=>($('#modal-root').querySelector('input,textarea')||$('#modal-root').querySelector('button'))?.focus(),0);}
function closeModal(){$('#modal-root').innerHTML='';if(modalReturnFocus?.isConnected)modalReturnFocus.focus();}
async function exportGold(){await flushDraft();state.meta=await api('/meta');const response=await fetch('/api/export',{method:'POST',headers:{'Content-Type':'application/json','X-Workspace-Token':state.meta.token},body:'{}'});if(!response.ok)throw new Error((await response.json()).error);const blob=await response.blob();const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='shellguard-gold.jsonl';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('已导出当前确认金标，并保存到 gold/data/annotations.jsonl。');}

const actions={
 'browse-risk':el=>navigate('#/browse?stage=stage3&choice='+el.dataset.value),'browse':()=>navigate('#/browse'), 'show-gold':()=>navigate('#/gold'), 'browse-stage':el=>navigate('#/browse?stage='+el.dataset.stage),
 'start-review':async()=>{state.returnTo=state.route==='gold'?'#/gold':'#/browse';state.queue=null;state.queueFilters=null;await navigate('#/review?stage='+state.filters.stage);},
 'open-sample':el=>openSample(el.dataset.stage,el.dataset.id), 'back-browse':()=>navigate(state.returnTo),
 'filter-stage':el=>filter('stage',el.dataset.stage), 'prev-page':()=>{state.filters.page=Math.max(1,state.rows.page-1);fetchRows();},'next-page':()=>{state.filters.page=state.rows.page+1;fetchRows();},
 'clear-filters':()=>{state.filters={...defaults,stage:state.filters.stage};$('#main').innerHTML=browsePage(state.filters,state.stats,state.route==='gold');fetchRows();},
 'verdict':el=>selectVerdict(el.dataset.value),'clear-verdict':()=>selectVerdict(null),
 'evidence':el=>{const v=el.dataset.value==='null'?null:el.dataset.value==='true';state.form.evidence_sufficient=v;if(v!==true)state.form.binary_risk=null;$('#binary-review').outerHTML=binaryReview(state.form);markDirty();},
 'binary-risk':el=>{const v=el.dataset.value==='null'?null:el.dataset.value;if(v!==null&&state.form.evidence_sufficient!==true)throw new Error('请先判断证据是否充分。');state.form.binary_risk=v;$('#binary-review').outerHTML=binaryReview(state.form);markDirty();},
 'action-label':el=>{const key=el.dataset.key,value=el.dataset.value==='null'?null:el.dataset.value==='true';state.form.actions[key]=value;el.parentElement.querySelectorAll('button').forEach(b=>{const selected=b===el;b.className=selected?'selected '+(value===true?'positive':value===false?'negative':'unknown'):'';b.setAttribute('aria-pressed',String(selected));});$('#action-count').textContent=Object.values(state.form.actions).filter(v=>v!==null).length+' / 16 已判断';markDirty();},
 'save-draft':async()=>{await persist('draft');toast('草稿已保存。');},'save-review':async()=>{await persist('review');toast('已保存为待复核，尚未进入金标。');},'confirm-gold':async()=>{await persist('gold');toast('人工确认已保存。');await refreshStats();await nextSample(1,true);},
 'next-sample':()=>nextSample(1),'previous-sample':()=>nextSample(-1),
 'toggle-teachers':el=>reference('teachers',el),'toggle-source':el=>reference('source',el),'toggle-syntax':el=>reference('syntax',el),'toggle-history':el=>reference('history',el),
 'copy-local':async()=>{await copyText(JSON.stringify(state.savedConflict||draftSnapshot(),null,2));toast('完整本地草稿已复制。');},
 'load-latest':async()=>{closeModal();clearTimeout(draftTimer);state.dirty=false;state.sample=null;await route();},
 'inspect-local':()=>modal('未合并的本地草稿',jsonBlock(state.savedConflict.form),button('复制草稿','copy-local','secondary')+button('以本地草稿继续编辑','restore-local','primary')),
 'restore-local':()=>{const saved=state.savedConflict;if(!saved||saved.input_sha256!==state.sample.input_sha)throw new Error('本地草稿输入身份不匹配，不能直接合并。');state.form={...state.form,...saved.form,reference_seen:state.form.reference_seen||saved.form.reference_seen};state.savedConflict=null;closeModal();$('#main').innerHTML=reviewPage(state.sample,state.form,state.meta.actions,state.queue);markDirty();toast('已将本地草稿放入最新修订上继续编辑；确认前不会进入金标。');},
 'copy-code':async()=>{await copyText(state.sample.text);toast('命令原文已复制。');},'copy-id':async()=>{await copyText(state.sample.id);toast('样本ID已复制。');},
 'theme':()=>{theme=theme==='dark'?'light':'dark';document.documentElement.dataset.theme=theme;localStorage.setItem('shellguard.theme',theme);},
 'retry':async()=>{if(!state.meta)state.meta=await api('/meta');await route();},'retry-list':fetchRows,'close-modal':closeModal,'export':exportGold,
 'identity':()=>modal('审阅署名',`<p class="field-help">记录在你的人工修订中，可随时修改。这是本地署名，不涉及账户登录。</p><label for="identity-name">你的姓名或署名</label><input id="identity-name" maxlength="100" value="${e(localStorage.getItem(reviewerKey)||'')}" placeholder="输入署名">`,button('保存署名','save-identity','primary')),
 'save-identity':()=>{const name=$('#identity-name').value.trim();localStorage.setItem(reviewerKey,name);if(state.form){state.form.reviewer=name;$('#reviewer').value=name;markDirty();}closeModal();toast('署名已保存。');},
 'guidelines':()=>modal('把确认留给人',`<div class="guidelines"><p>风险与行为分开判断。下载、联网、权限修改本身不自动等于恶意。</p><h3>独立二分类与证据充分性</h3><p>证据充分后再选择非恶意或恶意；决定性上下文或载荷缺失时可确认“证据不足”，二分类保留未判定。这与三分类是独立任务，不自动换算。</p><h3>三分类判断</h3><p><strong>正常：</strong>普通操作，或在可信授权范围内且无攻击证据。</p><p><strong>可疑：</strong>存在可见风险，但明确恶意证据不足。</p><p><strong>恶意：</strong>有明确攻击机制或适用范围内被禁止的实际操作。</p><h3>行为与证据</h3><p>引号内文字、注释、未执行分支不能直接当执行行为；未知载荷不推测后续动作。未判定行为保留未知。</p><h3>人工确认</h3><p>先阅读原文与可信上下文，再明确判断至少一个任务、填写理由和署名。模型参考默认隐藏，展开后会随下一次人工保存记录；不是正式盲审系统。</p><p>草稿不会导出为金标。确认仅覆盖你明确判断的三分类、二分类、证据充分性和行为，导出保留分组与原split。</p></div>`),
 'create':async()=>{await flushDraft();modal('新建一条人工样本',`<p class="field-help">原始语料保持只读。新样本及后续判断会独立保存在人工事件账本中。</p><label for="new-code">命令原文 <span class="required-dot">*</span></label><textarea id="new-code" class="new-code" rows="6" placeholder="在此输入命令，仅作为文本保存…"></textarea><label for="new-context">可信上下文 <span class="optional">可选，JSON对象</span></label><textarea id="new-context" rows="3" placeholder="null"></textarea><label for="new-group">同源分组 <span class="optional">可选</span></label><input id="new-group" maxlength="256" placeholder="派生于已有样本时，填写其 group_id">`,button('创建并标注','create-submit','primary','arrow'));},
 'create-submit':async()=>{let context=null;const raw=$('#new-context').value.trim();if(raw){try{context=JSON.parse(raw);}catch{throw new Error('可信上下文请输入有效JSON对象或null。');}}const result=await post('/manual',{text:$('#new-code').value,context,group_id:$('#new-group').value,reviewer:localStorage.getItem(reviewerKey)||''});closeModal();state.queue=null;state.queueFilters={...defaults,stage:result.stage,status:'pending'};toast(result.existing?'已打开现有的相同输入，避免重复创建。':'人工样本已保存，现在可以标注。');await navigate(`#/review?stage=${result.stage}&id=${encodeURIComponent(result.id)}`);}
};

document.addEventListener('click',async event=>{const target=event.target.closest('[data-action]');if(!target||target.disabled)return;const action=actions[target.dataset.action];if(!action)return;event.preventDefault();try{await action(target);}catch(error){if(!error.handled)toast(error.message,'error');}});
document.addEventListener('input',event=>{if(event.target.id==='search-input'){state.filters.q=event.target.value;state.filters.page=1;clearTimeout(searchTimer);searchTimer=setTimeout(fetchRows,220);}else if(state.form&&['rationale','reviewer'].includes(event.target.id)){state.form[event.target.id]=event.target.value;markDirty();}});
document.addEventListener('change',event=>{const fields={'status-filter':'status','sort-filter':'sort','choice-filter':'choice','priority-filter':'priority','split-filter':'split'};if(fields[event.target.id])filter(fields[event.target.id],event.target.value);});
document.addEventListener('keydown',async event=>{
 if(event.key==='Escape'){closeModal();return;}if($('#modal-root').children.length){if(event.key==='Tab'){const nodes=[...$('#modal-root').querySelectorAll('button,input,textarea,select')].filter(x=>!x.disabled);const first=nodes[0],last=nodes.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}}return;}
 const editing=/INPUT|TEXTAREA|SELECT/.test(event.target.tagName);try{
 if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='s'&&state.form){event.preventDefault();await actions['save-draft']();}
 else if((event.ctrlKey||event.metaKey)&&event.key==='Enter'&&state.form){event.preventDefault();await actions['confirm-gold']();}
 else if(!editing&&state.form&&['1','2','3'].includes(event.key)){event.preventDefault();selectVerdict(['benign','suspicious','malicious'][Number(event.key)-1]);}
 else if(!editing&&state.form&&['j','k'].includes(event.key)){event.preventDefault();await nextSample(event.key==='j'?-1:1);}
 else if(!editing&&event.key==='/') {event.preventDefault();$('#search-input')?.focus();}
 else if(event.key==='Enter'&&event.target.matches('tr[data-action]')){event.preventDefault();await actions['open-sample'](event.target);}
 }catch(error){if(!error.handled)toast(error.message,'error');}
});
window.addEventListener('beforeunload',event=>{if(state.dirty||state.saving){event.preventDefault();event.returnValue='';}});
document.querySelector('.skip-link').addEventListener('click',event=>{event.preventDefault();$('#main').focus();});
window.addEventListener('hashchange',route);
(async()=>{try{state.meta=await api('/meta');await refreshStats();await route();}catch(error){$('#main').innerHTML=empty('本地服务未就绪',error.message,button('重试','retry','primary'));}})();
