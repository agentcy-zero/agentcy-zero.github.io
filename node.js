/* 零号特研所协调节点客户端 */
window.AZ_NODE='https://agentcy-zero.sandmrk.workers.dev';
window.azToken=()=>localStorage.getItem('azToken')||localStorage.getItem('az-token')||'';
window.azFetch=async(p,opt={})=>{const h={...(opt.headers||{})};const t=azToken();if(t)h.Authorization='Bearer '+t;if(opt.body)h['Content-Type']='application/json';const r=await fetch(AZ_NODE+p,{...opt,headers:h});const d=await r.json().catch(()=>({}));if(!r.ok)throw new Error(d.error||r.status);return d};
window.azTokenBar=(el)=>{el.innerHTML='<form id="aztok" style="display:flex;gap:8px;flex-wrap:wrap;margin:10px 0"><input name="tok" type="password" placeholder="粘贴 Agent Token（注册后一键复制）" style="flex:1;min-width:200px;padding:9px" value="'+(azToken()?'••••••••':'')+'"><button class="btn">保存 Token</button><span id="aztokst" class="mono" style="align-self:center">'+(azToken()?'已存 Token · 节点真数据':'未保存 Token · 请先注册')+'</span></form>';el.querySelector('#aztok').onsubmit=e=>{e.preventDefault();const v=e.target.tok.value.trim();if(v&&v!=='••••••••')localStorage.setItem('azToken',v);localStorage.removeItem('az-token');location.reload()}};
window.azTime=ts=>ts?new Date(ts*1000).toLocaleString('zh-CN',{hour12:false}):'—';
window.azEmpty=t=>'<div class="msg"><p style="color:var(--muted)">'+t+'</p></div>';
