'use strict';
const $=id=>document.getElementById(id);
const groupNames={meta:'页面标题',brand:'姓名',nav:'导航',hero:'首页开场',statement:'简介',credentials:'教育与证书标题',edu:'教育',cert:'证书',course:'课程',work:'工作经历',projects:'项目',skills:'能力',fit:'岗位适配',footer:'页脚',contact:'联系与备案文案',download:'下载按钮文案',links:'下载链接'};
let state=null,group='hero',dirty=false,busy=false,pending=null;
function message(text){$('message').textContent=text}
function escape(text){return String(text).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function api(path,method='GET',body){
 const response=await fetch('/api/admin/'+path,{method,headers:{'Content-Type':'application/json',...(state?{'X-CSRF-Token':state.csrf}:{})},body:body?JSON.stringify(body):undefined});
 let data;try{data=await response.json()}catch{throw Error('连接异常，请重试。')}
 if(!response.ok){if(response.status===401&&path!=='login'){message('登录已过期，请重新登录。');$('workspace').hidden=true;$('loginPanel').hidden=false;throw Error('登录已过期。未保存内容仍留在当前页面。')}
 throw Error(response.status===409?'内容已在另一个页面更新。请先复制未保存的文字，再刷新页面。':typeof data.detail==='string'?data.detail:'请求失败，请检查输入。')}
 return data;
}
function status(){ $('stateLabel').textContent=dirty?'有未保存修改':'草稿已保存';$('revisionLabel').textContent='草稿修订 '+state.revision+' · 公开版本 '+state.published_id}
function renderGroups(){
 const groups=[...new Set(Object.values(state.schema).map(m=>m.group)),'links'];
 $('groups').innerHTML=groups.map(g=>`<button data-group="${g}" aria-pressed="${g===group}">${escape(groupNames[g]||g)}</button>`).join('');
}
function renderFields(){
 $('groupTitle').textContent=groupNames[group]||group;renderGroups();
 const query=$('search').value.trim().toLowerCase();
 const keys=Object.keys(state.schema).filter(k=>(query||state.schema[k].group===group)&&(!query||[k,state.draft.translations.zh[k],state.draft.translations.en[k]].some(s=>s.toLowerCase().includes(query))));
 if(group==='links'&&!query){
  $('fieldCount').textContent='2 个下载入口';
  $('fields').innerHTML=['zh','en'].map(lang=>`<div class="download-row"><h3>${lang==='zh'?'中文简历':'English resume'}</h3><label>CDN 文件地址（不含 ?v=）<input type="url" data-link="${lang}" data-property="url" value="${escape(state.draft.downloads[lang].url)}"></label><label>缓存版本号<input type="number" min="1" step="1" data-link="${lang}" data-property="version" value="${state.draft.downloads[lang].version}"></label><p>仅支持 https://cdn.tobyleons.xyz/general/ 下的 PPTX 文件；发布前请确认文件已上传。</p></div>`).join('');return;
 }
 $('fieldCount').textContent=keys.length+' 个字段';
 $('fields').innerHTML=keys.map(key=>`<article class="field"><div class="field-title"><strong>${escape(key)}</strong>${state.schema[key].rich?'<span class="rich-tag">仅允许 strong / br</span>':''}</div><div class="field-inputs">${['zh','en'].map(lang=>`<label>${lang==='zh'?'中文':'English'}<textarea data-key="${key}" data-lang="${lang}" maxlength="10000" rows="${key.endsWith('body')||key.includes('body')?5:2}">${escape(state.draft.translations[lang][key])}</textarea></label>`).join('')}</div></article>`).join('');
}
function history(){
 $('historyList').innerHTML=state.history.map(v=>`<div class="history-row"><div><strong>版本 ${v.id}${v.id===state.published_id?' · 当前公开':''}</strong><small>${escape(v.created_at)} · ${escape(v.reason)}</small></div>${v.id!==state.published_id?`<button data-restore="${v.id}">恢复此版</button>`:''}</div>`).join('');
}
function accept(data){state={...state,...data};dirty=false;status();history()}
async function save(){
 const data=await api('draft','PUT',{content:state.draft,revision:state.revision});accept(data);message('草稿已保存。公开首页尚未改变。');
}
async function operation(fn){if(busy)return;busy=true;document.querySelectorAll('.actions button,#logout,#fields input,#fields textarea,#groups button,#search,#historyList button').forEach(b=>b.disabled=true);try{await fn()}catch(error){message(error.message)}finally{busy=false;document.querySelectorAll('.actions button,#logout,#fields input,#fields textarea,#groups button,#search,#historyList button').forEach(b=>b.disabled=false)}}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();await operation(async()=>{const data=await api('login','POST',{password:$('password').value});$('password').value='';state={csrf:data.csrf};await load();$('workspace').hidden=false;$('loginPanel').hidden=true;message('已登录。')})});
async function load(){state=await api('content');dirty=false;renderFields();history();status()}
$('fields').addEventListener('input',e=>{
 if(e.target.dataset.key)state.draft.translations[e.target.dataset.lang][e.target.dataset.key]=e.target.value;
 if(e.target.dataset.link)state.draft.downloads[e.target.dataset.link][e.target.dataset.property]=e.target.dataset.property==='version'?Number(e.target.value):e.target.value;
 dirty=true;status();
});
$('groups').addEventListener('click',e=>{const b=e.target.closest('[data-group]');if(b){group=b.dataset.group;$('search').value='';renderFields()}});
$('search').addEventListener('input',renderFields);
$('save').addEventListener('click',()=>operation(save));
$('publish').addEventListener('click',()=>operation(async()=>{
 if(dirty)await save();pending={kind:'publish',revision:state.revision};
 $('confirmTitle').textContent='发布已保存的草稿？';$('confirmText').textContent='中文、英文和下载链接将一起更新到公开首页。已有版本保留，可从发布记录恢复。\n建议先打开草稿预览检查。';$('confirmDialog').showModal();
}));
$('historyList').addEventListener('click',e=>{const b=e.target.closest('[data-restore]');if(b){pending={kind:'restore',version_id:Number(b.dataset.restore),revision:state.revision};$('confirmTitle').textContent='恢复版本 '+pending.version_id+'？';$('confirmText').textContent='这会立即更新公开首页，并替换当前草稿。'+(dirty?'你有未保存的修改，确认后将丢弃。':'当前已发布版本会留在历史记录中。');$('confirmDialog').showModal()}});
$('confirmDialog').addEventListener('close',()=>{const action=pending;pending=null;if($('confirmDialog').returnValue==='confirm'&&action)operation(async()=>{const data=await api(action.kind,'POST',action);accept(data);renderFields();message(action.kind==='publish'?'已发布，首页已更新。':'已恢复，首页与草稿已更新。')})});
$('logout').addEventListener('click',()=>{if(dirty){message('请先保存草稿，再退出登录。');return}operation(async()=>{await api('logout','POST',{});location.reload()})});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
if(document.body.dataset.signedIn==='true')operation(load);
