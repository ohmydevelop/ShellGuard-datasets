export const e = v => String(v ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const n = v => new Intl.NumberFormat('en-US').format(v || 0);
export const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
export const riskNames = {benign:'正常',suspicious:'可疑',malicious:'恶意',unknown:'模型弃权',unreported:'历史值未裁决',mixed:'多种回答'};
export const statusNames = {draft:'草稿',review:'待复核',gold:'已确认'};
export function riskTag(v) { return v ? `<span class="tag risk-${e(v)}"><i></i>${e(riskNames[v] || v)}</span>` : '<span class="muted">—</span>'; }
export function statusTag(v) { return `<span class="tag status-${e(v || 'pending')}">${v==='gold'?icon('check'):''}${e(statusNames[v] || '待标注')}</span>`; }
export function date(v) { return v ? new Date(v).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}) : '尚未保存'; }
export function button(label,action,kind='secondary',glyph='') { return `<button class="button ${kind}" data-action="${action}">${glyph?icon(glyph):''}${label}</button>`; }
export function empty(title,text,action='') { return `<div class="empty-state"><div class="empty-icon">${icon('review')}</div><h3>${e(title)}</h3><p>${e(text)}</p>${action}</div>`; }
export function codeBox(text,characters) {
  const source=e(text);let highlighted=source;
  if (text.length<=20000) {
    const re=/(#[^\n]*)|("(?:\\.|[^"\\])*"|'[^']*')|(\$\{[^}]*\}|\$[A-Za-z_][\w]*|\$\d+)|([|;&><]+)|(\b(?:bash|sh|curl|wget|python3?|sudo|rm|chmod|nc|ncat|ssh|cat|echo|printf|systemctl|find|grep|sed|awk|tar|ls|id|whoami|cp|mv|mktemp)\b)/g;
    highlighted='';let last=0,m;
    while((m=re.exec(text))) { highlighted+=e(text.slice(last,m.index));const type=m[1]?'comment':m[2]?'string':m[3]?'variable':m[4]?'operator':'command';highlighted+=`<span class="syntax-${type}">${e(m[0])}</span>`;last=re.lastIndex; }
    highlighted+=e(text.slice(last));
  }
  const lines=text.split('\n').length;
  return `<div class="code-window"><div class="code-toolbar"><span class="terminal-lights"><i></i><i></i><i></i></span><span>Bash <span class="code-readonly">· 只读</span></span><button class="icon-button" data-action="copy-code" aria-label="复制命令">${icon('copy')}</button></div><div class="code-scroll"><pre class="line-numbers" aria-hidden="true">${Array.from({length:Math.min(lines,10000)},(_,i)=>i+1).join('\n')}</pre><pre class="shell-code"><code>${highlighted}</code></pre></div><div class="code-footer"><span>${n(characters ?? [...text].length)} 字符 · ${n(lines)} 行</span><span>保留完整原文</span></div></div>`;
}
export function toast(message,type='success') {const div=document.createElement('div');div.className='toast '+type;div.innerHTML=icon(type==='error'?'info':'check')+`<span>${e(message)}</span>`;document.querySelector('#toast-region').append(div);setTimeout(()=>div.remove(),4500);}
export function jsonBlock(value) {return `<pre class="json-view">${e(JSON.stringify(value,null,2))}</pre>`;}

// getRandomValues可在普通局域网HTTP使用，标签页身份不承担认证职责。
export function newTabId() {
  if (typeof globalThis.crypto.randomUUID==='function') return globalThis.crypto.randomUUID();
  return Array.from(globalThis.crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
}
export async function copyText(text) {
  if (navigator.clipboard?.writeText) {
    try { await navigator.clipboard.writeText(text); return; } catch { /* 权限拒绝时使用浏览器复制命令。 */ }
  }
  const previous=document.activeElement,field=document.createElement('textarea');
  field.value=text;field.setAttribute('aria-label','待复制内容');field.style.cssText='position:fixed;left:-9999px;top:0;opacity:0';document.body.append(field);
  try {field.focus();field.select();field.setSelectionRange(0,field.value.length);if(!document.execCommand('copy'))throw new Error('浏览器未允许复制，请选中文本后手动复制。');}
  finally {field.remove();if(previous?.isConnected)previous.focus();}
}
