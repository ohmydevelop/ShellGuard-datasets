// 捕获模块加载或顶层初始化失败，避免页面无限停留在连接状态。
import('./app.js').catch(error=>{
  console.error('工作台启动失败',error);
  const main=document.querySelector('#main'),panel=document.createElement('div');panel.className='empty-state';panel.setAttribute('role','alert');
  const title=document.createElement('h3');title.textContent='工作台启动失败';
  const message=document.createElement('p');message.textContent='请刷新重试。若仍失败，请反馈：'+String(error.message||error);
  const retry=document.createElement('button');retry.className='button primary';retry.textContent='刷新重试';retry.addEventListener('click',()=>location.reload());
  panel.append(title,message,retry);main.replaceChildren(panel);
});
