
let P = null, OV = null, EP = null, FILTER = 'all', DATA = null, busy = false;

async function j(u){ const r = await fetch(u); if(!r.ok) throw new Error(await r.text()); return r.json(); }
function bust(u){ return u + (u.indexOf('?')>=0?'&':'?') + 't=' + Date.now(); }
function toast(t){ const e=document.getElementById('toast'); e.textContent=t; e.classList.add('show'); setTimeout(()=>e.classList.remove('show'),2200); }
function el(tag, cls, txt){ const e=document.createElement(tag); if(cls) e.className=cls; if(txt!=null) e.textContent=txt; return e; }
function esc(s){ return String(s==null?'':s).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }

/* ---------- 项目 ---------- */
async function loadProjects(){
  const ps = await j('/api/projects');
  const box = document.getElementById('projList');
  box.innerHTML = '';
  document.getElementById('pcount').textContent = ps.length + ' 个';
  const want = new URLSearchParams(location.search).get('p');
  P = want && ps.some(x=>x.id===want) ? want : (ps[0] && ps[0].id);
  ps.forEach(p=>{
    const row = el('div','prow'+(p.id===P?' sel':''));
    row.onclick = () => { P = p.id; history.replaceState(null,'','?p='+encodeURIComponent(P)); EP=null; loadProjects(); loadAll(); };
    row.appendChild(el('div','pt', p.title || p.id));
    const s = el('div','ps');
    s.appendChild(el('span','', p.alias || p.id));
    s.appendChild(el('span','', (p.format && p.format.episodes ? p.format.episodes+' 集' : '')));
    row.appendChild(s);
    box.appendChild(row);
  });
  if(!ps.length) box.appendChild(el('div','muted','还没有项目，用 new_project.py 建一个'));
}

/* ---------- 总览 ---------- */
/* ---------- 世界锁定：页面展示 + 编辑 ---------- */
let LOCK = null;
async function loadLockSum(){
  const box = document.getElementById('lockSum'); if(!box) return;
  try{
    const r = await j('/api/lock?p='+encodeURIComponent(P));
    LOCK = r.lock || null; renderLockSum(r);
  }catch(e){ box.textContent = '世界锁定 · 读取失败'; }
}
function renderLockSum(r){
  const box = document.getElementById('lockSum'); if(!box) return;
  const L = (r && r.lock) || LOCK;
  if(!L){ box.textContent = '世界锁定 · 未配置（项目设定/世界锁定.json 不存在）'; return; }
  const war = Object.keys(L.wardrobe_zh || {}).length;
  box.textContent = '世界锁定 · '+(L.era||'—')+' · 必须 '+(L.must_zh||[]).length+' 项 · 严禁 '+(L.ban_zh||[]).length
                  + ' 项 · 服装锁定 '+war+' 人'+(L.tone? ' · '+L.tone : '');
}
function lockLines(list){ return (list||[]).join('\n'); }
async function openLockEditor(){
  let r;
  try{ r = await j('/api/lock?p='+encodeURIComponent(P)); }catch(e){ toast('读取失败'); return; }
  if(!r.lock){ toast(r.error||'这个项目没有世界锁定'); return; }
  LOCK = r.lock; const L = LOCK;
  openModal('世界锁定 · '+P,
    '<div class="lockbox">'+
      '<div class="two"><div><label>时代（中文）</label><input id="lkEra"></div>'+
      '<div><label>英文时代锚（视频提示词用）</label><input id="lkEraEn"></div></div>'+
      '<div><label>色调</label><input id="lkTone"></div>'+
      '<div><label>必须出现（一行一条）</label><textarea id="lkMust" rows="4"></textarea></div>'+
      '<div><label>严禁出现（一行一条）</label><textarea id="lkBan" rows="6"></textarea></div>'+
      '<div><label>人物服装锁定（一行一人，写成「角色：服装」；留空即不锁定该角色）</label>'+
        '<textarea id="lkWar" rows="9"></textarea></div>'+
      '<div class="muted" style="font-size:11px;line-height:1.7">'+
        '这段内容会拼在每条首帧提示词最前面，并作用于全剧。保存会重写 '+
        '项目设定\\世界锁定.json，旧版自动备份到 项目设定\\历史\\。'+
        '注意：镜头指纹按该文件的修改时间判定，一保存全剧镜头都会标成“过期”，下次直出会整集重渲。'+
      '</div>'+
    '</div>'+
    '<div class="vbar"><button id="lkSave" class="on">保存</button>'+
      '<button id="lkReload">还原成当前文件</button>'+
      '<span class="muted" id="lkMsg"></span></div>');
  mBox().style.maxWidth = '760px';
  document.getElementById('lkEra').value = L.era || '';
  document.getElementById('lkEraEn').value = L.era_en || '';
  document.getElementById('lkTone').value = L.tone || '';
  document.getElementById('lkMust').value = lockLines(L.must_zh);
  document.getElementById('lkBan').value = lockLines(L.ban_zh);
  document.getElementById('lkWar').value = Object.entries(L.wardrobe_zh || {}).map(([k,v])=>k+'：'+v).join('\n');
  document.getElementById('lkReload').onclick = ()=> openLockEditor();
  document.getElementById('lkSave').onclick = saveLock;
}
async function saveLock(){
  const msg = document.getElementById('lkMsg');
  const L = Object.assign({}, LOCK || {});
  L.era = document.getElementById('lkEra').value.trim();
  L.era_en = document.getElementById('lkEraEn').value.trim();
  L.tone = document.getElementById('lkTone').value.trim();
  const lines = (id)=> document.getElementById(id).value.split('\n').map(s=>s.trim()).filter(Boolean);
  L.must_zh = lines('lkMust');
  L.ban_zh = lines('lkBan');
  const war = {};
  lines('lkWar').forEach(s=>{
    let i = s.indexOf("：");
    if(i < 0) i = s.indexOf(":");
    if(i > 0){
      const k = s.slice(0,i).trim(), v = s.slice(i+1).trim();
      if(k && v) war[k] = v;
    }
  });
  L.wardrobe_zh = war;
  if(!L.era){ toast('“时代”不能为空'); return; }
  if(!confirm('保存世界锁定？保存后全剧镜头指纹会立刻变“过期”，下次直出会整集重渲。')) return;
  if(msg) msg.textContent = '保存中…';
  try{
    const r = await fetch('/api/lock', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, lock:L})});
    const d = await r.json();
    if(!d.ok){ toast(d.error || '保存失败'); if(msg) msg.textContent=''; return; }
    LOCK = d.lock; renderLockSum({lock:d.lock});
    if(msg) msg.textContent = d.backup? ('已保存 · 旧版 '+d.backup) : '已保存';
    toast('世界锁定已保存'+(d.backup? ('，旧版备份 '+d.backup):''));
    setTimeout(()=>loadAll(), 400);
  }catch(e){ toast('保存失败'); if(msg) msg.textContent=''; }
}

async function loadAll(){
  if(!P) return;
  try{ OV = await j('/api/overview?p='+encodeURIComponent(P)); }catch(e){ return; }
  try{ JOB = await j('/api/jobs?p='+encodeURIComponent(P)); }catch(e){ JOB = null; }
  const pr = OV.project || {};
  document.getElementById('pTitle').textContent = pr.title || P;
  const meta = document.getElementById('pMeta'); meta.innerHTML='';
  [pr.alias, pr.genre, (pr.format? pr.format.aspect+' · '+pr.format.fps+'fps':''), pr.stage].forEach(x=>{ if(x) meta.appendChild(el('span','',x)); });
  loadLockSum();

  renderStats(); renderAllBar(); renderStepper(); renderEpList(); renderRun(); loadLog(); loadComfy();
  if(EP) await loadEp(EP); else {
    const first = (OV.episodes||[])[0];
    if(first) await loadEp(first.ep);
  }
  hashOpen();
}

let HASHED=false;
function hashOpen(){
  if(HASHED || !P) return;
  if(location.hash==='#pace'){ HASHED=true; setTimeout(()=>openPace(), 1200); }
  else if(location.hash.indexOf('#play=')===0){ HASHED=true;
    const nm = location.hash.slice(6);
    const openOn = (sh)=>videoModal(sh.name, sh.final||sh.preview, sh.first);
    jumpShot(nm, openOn); }
  else if(location.hash.indexOf('#edit=')===0){ HASHED=true;
    const nm = location.hash.slice(6);
    jumpShot(nm, (sh)=>openShotEditor(sh)); }
  else if(location.hash==='#assets'){ HASHED=true; openAssetsPage(); }
  else if(location.hash==='#script'){ HASHED=true; openScriptPage(EP||'E01','剧本'); }
  else if(location.hash==='#assets-props'){ HASHED=true; openAssetsPage();
    setTimeout(()=>{ const w=document.getElementById('aWrap'); if(!w) return;
      const h=[...w.querySelectorAll('.agroup h3')].find(x=>x.textContent.indexOf('道具')===0);
      if(h) h.scrollIntoView(); }, 1500); }
}
/* 深链跳镜头：镜头不在当前集就先切集再开 */
function jumpShot(nm, cb){
  const ep = nm.split('_')[0];
  const fire = ()=>{ const sh=(DATA.shots||[]).find(x=>x.name===nm); if(sh) setTimeout(()=>cb(sh), 300); };
  if(EP===ep){ fire(); }
  else if(ep && /^E\d{2}$/.test(ep)){ loadEp(ep).then(fire); }
}

/* ---------- 全剧一键条 ---------- */
function renderAllBar(){
  const t = OV && OV.totals; if(!t) return;
  const box = document.getElementById('allCounts'); box.innerHTML='';
  document.getElementById('allMsg').textContent =
    (t.eps_episodes||0)+' 集 · '+t.shots+' 镜 · 首帧还缺 '+t.frames.left+' 张';
  const add=(label,a)=>{
    const k = el('span','k');
    k.innerHTML = label+' 完成 <b>'+a.done+'</b> · 未完成 <i>'+a.left+'</i>';
    box.appendChild(k);
  };
  add('首帧', t.frames); add('预览', t.preview); add('正式', t.final);
  const r = t.eps_ready||{};
  const k = el('span','k');
  k.innerHTML = '整集齐 首帧 <b>'+(r.frames||0)+'</b> / 预览 <b>'+(r.preview||0)+'</b> / 正式 <b>'+(r.final||0)+'</b> 集';
  box.appendChild(k);
}

/* ---------- ComfyUI 队列 ---------- */
let COMFY = null;
async function loadComfy(){
  if(!P) return;
  try{ COMFY = await j('/api/comfy?p='+encodeURIComponent(P)); }catch(e){ COMFY = null; }
  renderComfy();
}
function renderComfy(){
  const box = document.getElementById('comfyBox'), pill = document.getElementById('comfyPill');
  if(!box) return;
  box.innerHTML='';
  if(!COMFY){ box.textContent='拉不到队列'; return; }
  const c = COMFY.counts||{};
  if(pill){
    pill.className = 'pill' + (COMFY.online? ' run':'');
    pill.textContent = COMFY.online
      ? ('在线 · 跑 '+(c.running||0)+' · 排 '+(c.pending||0))
      : '离线';
  }
  const sum = el('div','sum');
  [['已提交', COMFY.registered||0], ['已完成', c.done||0], ['失败', c.failed||0],
   ['进行中', (c.running||0)+(c.pending||0)]].forEach(([t,n])=>{
    const k = el('span','k'); k.textContent = t+' '+n; sum.appendChild(k);
  });
  box.appendChild(sum);
  const rows = COMFY.queue||[];
  if(!COMFY.online){ box.appendChild(el('div','muted', 'ComfyUI 没连上：'+(COMFY.error||''))); }
  else if(!rows.length){ box.appendChild(el('div','muted','队列空')); }
  rows.forEach(q=>{
    const r = el('div','r');
    r.appendChild(el('span','s '+(q.state==='running'?'run':'pend')));
    const n = el('span','n');
    n.textContent = (q.state==='running'? '正在跑 · ' : ('排队'+(q.pos?('第'+q.pos+'位 '):'')+' · '))
      + (q.shot || (q.kind==='外部'? ('外部任务 '+String(q.pid).slice(0,6)) : q.kind));
    if(!q.known) n.classList.add('ext');
    r.appendChild(n);
    if(q.at) r.appendChild(el('span','t', String(q.at).slice(11)));
    box.appendChild(r);
  });
  const rec = COMFY.recent||[];
  if(rec.length){
    rec.slice(0,10).forEach(q=>{
      const r = el('div','r');
      r.appendChild(el('span','s '+(q.state==='success'?'ok':'bad')));
      const n = el('span','n');
      n.textContent = (q.kind||'')+' '+(q.shot||'')+(q.msg? (' · '+q.msg) : '');
      r.appendChild(n);
      if(q.at) r.appendChild(el('span','t', String(q.at).slice(11)));
      box.appendChild(r);
    });
  }
}

function renderStats(){
  const o = OV, a = o.assets||{};
  const box = document.getElementById('stats'); box.innerHTML='';
  const items = [
    {l:'镜头总数', v:o.total_shots, s:'', pct:100},
    {l:'预览版', v:o.preview_done, s:'/'+o.total_shots, pct:o.total_shots? o.preview_done/o.total_shots*100:0},
    {l:'正式版', v:o.final_done, s:'/'+o.total_shots, pct:o.total_shots? o.final_done/o.total_shots*100:0},
    {l:'成片', v:o.films, s:'/ '+(o.episodes||[]).length+' 集', pct:(o.episodes||[]).length? o.films/o.episodes.length*100:0}
  ];
  items.forEach(it=>{
    const c = el('div','stat');
    c.appendChild(el('div','l',it.l));
    const v = el('div','v', String(it.v)); if(it.s){ const sm=el('small','',it.s); v.appendChild(sm);} c.appendChild(v);
    const m = el('div','m'); const i = el('i'); i.style.width = it.pct.toFixed(1)+'%'; m.appendChild(i); c.appendChild(m);
    box.appendChild(c);
  });
}

/* ---------- 流程步骤 ---------- */
const STEPS = [
  {k:'script', t:'剧本',  act:'script'},
  {k:'assets', t:'资产',  act:'assets'},
  {k:'frames', t:'首帧',  act:null},
  {k:'preview',t:'预览',  act:'preview'},
  {k:'review', t:'审片',  act:'review'},
  {k:'final',  t:'正式',  act:'final'},
  {k:'vo',     t:'配音',  act:'vo'},
  {k:'film',   t:'成片',  act:'play'},
  {k:'qc',     t:'质检',  act:'qc'},
  {k:'deliver',t:'交付',  act:'pack'}
];

function epState(){
  const e = (OV.episodes||[]).find(x=>x.ep===EP);
  if(!e) return null;
  const a = OV.assets||{};
  const ok = {
    script: !!e.script,
    assets: (a['人物']||0)>0 && (a['场景']||0)>0,
    frames: e.shots>0 && e.frames>=e.shots,
    preview: e.shots>0 && e.preview>=e.shots,
    review: !!e.gate_ok,
    final: e.shots>0 && e.final>=e.shots,
    vo: e.shots>0 && e.vo>=e.shots,
    film: !!e.film,
    qc: !!e.qc,
    deliver: !!e.deliver
  };
  const sub = {
    script: e.script?'已导入':'待导入',
    assets: `人物 ${a['人物']||0} · 场景 ${a['场景']||0}`,
    frames: `${e.frames}/${e.shots}`,
    preview: `${e.preview}/${e.shots}`,
    review: `通过 ${e.accepted}/${e.shots}`,
    final: `${e.final}/${e.shots}`,
    vo: `${e.vo}/${e.shots}`,
    film: e.film? e.film_sec+' 秒':'未合成',
    qc: e.qc? (e.asr_checked? `音轨 ${e.asr_ok}/${e.asr_checked}` : '已出报告') : '未质检',
    deliver: e.deliver? `${e.deliver_cues} 条 · ${e.cost_min||0} 分钟` : '未打包'
  };
  return {e, ok, sub};
}

async function clearTier(op){
  const isPrev = op === 'clear_preview';
  const t = isPrev ? '预览' : '正式';
  if(!confirm(`清空 EP${String(EP).slice(1)} 的${t}视频？会把这一集该档已出的片子整批移到 产出\\备份\\清空${t}_时间戳，可从备份找回。`)) return;
  if(!confirm(`再确认一次：清空后这集的${t}档会变成“未出片”，需要重新直出${isPrev?'（配音版、音效床、口型片一并清掉）':''}。继续？`)) return;
  try{
    const r = await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, op:op, ep:EP})});
    let d = await r.json();
    if(!d.ok && /作业在跑/.test(d.error||'')){
      if(!confirm(`${d.error}。要停掉正在跑的作业、然后立刻清空吗？`)) return;
      await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
        body: JSON.stringify({p:P, op:'stop', ep:EP})});
      const r2 = await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
        body: JSON.stringify({p:P, op:op, ep:EP, force:true})});
      d = await r2.json();
    }
    if(!d.ok){ toast(d.error||'清空失败'); return; }
    toast(`已清空 ${d.count||0} 个文件 → ${d.moved_to}`);
    loadAll();
  }catch(e){ toast('清空失败'); }
}

function renderStepper(){
  const box = document.getElementById('stepper'); box.innerHTML='';
  const st = epState();
  if(!st){ box.appendChild(el('div','muted','这个项目还没有镜头表')); return; }
  const active = STEPS.find(s=>!st.ok[s.k]);
  STEPS.forEach((s,i)=>{
    const cls = st.ok[s.k] ? 'done' : (s===active ? 'active' : 'pending');
    const c = el('div','step '+cls);
    c.appendChild(el('div','idx','0'+(i+1)));
    const t = el('div','t'); t.appendChild(el('b','',s.t)); c.appendChild(t);
    c.appendChild(el('div','s', st.sub[s.k]));
    const go = el('div','go');
    const can = (s.act==='script'||s.act==='assets'||s.act==='preview'||s.act==='final'||s.act==='vo'||s.act==='qc'||s.act==='pack');
    if(can){
      const b = el('button','on', (s.act==='script'||s.act==='assets')?'查看':(st.ok[s.k]?'重跑':'执行'));
      if(s.act==='final' && !st.ok.review && !st.ok.final){
        b.textContent = '需审片';
        b.title = '还没通过审片门：先逐镜标"通过"，或强制重跑';
      }
      b.onclick = (ev)=>{ ev.stopPropagation(); if(s.act==='script') return openScriptPage(EP,'剧本'); if(s.act==='assets') return openAssetsPage(); act(s.act, EP); };
      go.appendChild(b);
      if(s.act==='pack' && st.ok.deliver){
        const b2 = el('button','on', st.e.burn ? '重烧字幕' : '烧字幕');
        b2.title = '把 srt 烧进画面，出一版可直接发布的硬字幕 MP4（srt 仍留作平台字幕）';
        b2.onclick = (ev)=>{ ev.stopPropagation(); act('burn', EP); };
        go.appendChild(b2);
      }
    } else if(s.act==='review'){
      const b = el('button','on','看待审');
      b.onclick = ()=>{ FILTER='pending';
        document.querySelectorAll('#filters .chip').forEach(x=>x.classList.toggle('on', x.dataset.f==='pending'));
        renderShots(); };
      go.appendChild(b);
    } else if(s.act==='play' && st.ok.film){
      const b = el('button','on','播放');
      b.onclick = ()=> videoModal('成片 '+EP, film_url);
      go.appendChild(b);
    } else {
      go.appendChild(el('button','', st.ok[s.k]?'完成':'—'));
    }
    c.appendChild(go);
    box.appendChild(c);
  });
  const oldbar = document.getElementById('epbar'); if(oldbar) oldbar.remove();
  const bar = el('div',''); bar.id = 'epbar';
  bar.style.cssText = 'display:flex;gap:8px;margin:10px 0 4px;align-items:center;flex-wrap:wrap';
  const bpv = el('button','on','▶ 连播预览');
  const nPrevBar = ((DATA&&DATA.shots)||[]).filter(s=>s.preview).length;
  bpv.style.cssText = 'white-space:nowrap;font-weight:600';
  bpv.title = '按镜号顺序连播本集已出的预览片，播完一镜自动接下一镜';
  bpv.disabled = !nPrevBar;
  bpv.onclick = ()=> playEpisodePreview();
  bar.appendChild(bpv);
  const durTag = el('span','muted', `本集 ${fmtDur(epSec((DATA&&DATA.shots)||[]))}`);
  durTag.style.cssText = 'font-size:12px;white-space:nowrap';
  bar.appendChild(durTag);
  const bd1 = el('button','on','清空预览');
  bd1.style.cssText = 'white-space:nowrap;font-weight:600';
  bd1.title = '把这一集的预览片整批归档到 产出\\备份\\清空预览_时间戳，连带清掉基于旧片的配音版、音效床、口型片；不动首帧与正式档';
  bd1.onclick = ()=>clearTier('clear_preview');
  const bd2 = el('button','on','清空正式');
  bd2.style.cssText = 'white-space:nowrap;font-weight:600';
  bd2.title = '把这一集的正式片（768p）整批归档到 产出\\备份\\清空正式_时间戳；不动首帧与预览档';
  bd2.onclick = ()=>clearTier('clear_final');
  const b1 = el('button','on','整集预览');
  b1.style.whiteSpace = 'nowrap';
  b1.title = '渲预览档 → 拼片 → 交付包 → 质检（含音轨 ASR），一条作业跑完';
  b1.onclick = ()=>act('episode', EP);
  const b2 = el('button','on', st.ok.review||st.ok.final ? '整集正式' : '整集正式（需审片）');
  b2.style.whiteSpace = 'nowrap';
  b2.title = '先过审片门，再渲正式档、拼片、交付、质检';
  b2.onclick = ()=>act('episode_final', EP);
  bar.appendChild(bd1); bar.appendChild(bd2); bar.appendChild(b1); bar.appendChild(b2);
  if(DATA && DATA.era){
    const n = (DATA.era.bad||[]).length;
    const chip = el('span','', '时代锁定：'+(DATA.era.lock||'未配置')+(n?(' · 越界 '+n+' 镜'):' · 无越界'));
    chip.style.cssText='font-size:11px;padding:4px 10px;border-radius:10px;border:1px solid '+(n?'#7a3b3b':'#2f4a3a')+';color:'+(n?'#ffa6a6':'#8fd0a8')+';cursor:pointer';
    chip.title = '锁定词会拼进每条首帧与视频提示词；红标镜头是文案里有年代错置词，先改稿';
    chip.onclick = ()=> n ? openModal('时代越界 '+n+' 镜', '<div style="font-size:12.5px;line-height:1.8">'+
      (DATA.era.bad.map(x=>'<b>'+x+'</b>：'+(DATA.era.shots[x]||[]).join('、')).join('<br>'))+
      '<div class="muted" style="margin-top:8px">改掉文案里的这些词，再点该镜「改首帧」重新出图。</div></div>') : toast('本集没有年代错置词');
    bar.appendChild(chip);
  }
  if(DATA && DATA.pace){
    const ov = DATA.pace.over || [];
    const chip = el('span','', '语速：日常偏快 '+DATA.pace.cps+' 字/秒'+(ov.length?(' · 超时 '+ov.length+' 镜'):' · 台词全装得下'));
    chip.style.cssText='font-size:11px;padding:4px 10px;border-radius:10px;border:1px solid '+(ov.length?'#7a5a2b':'#2f4a3a')+';color:'+(ov.length?'#ffd27a':'#8fd0a8')+';cursor:pointer';
    chip.title = '台词按标点自动切句（每句 ≤ '+DATA.pace.max_line_sec+' 秒），提示词里写明「子句紧密、自然偏快、不拖腔」；标黄的镜头是字数超过镜长能承载的量';
    chip.onclick = ()=> openModal('台词时长检查 '+ (ov.length?ov.length+' 镜偏紧':'全部装得下'),
      '<div style="font-size:12.5px;line-height:1.9">'+
      ((DATA.shots||[]).filter(s=>s.line_n).map(s=>{
        const bad = s.line_over;
        return '<div style="'+(bad?'color:#ffd27a':'')+'"><b>'+s.name+'</b> · 镜长 '+(s.len/24).toFixed(1)+'s · '+s.line_n+' 字 · 需 '+s.line_sec.toFixed(1)+'s '+(bad?'⚠ 偏挤':'✓')+'</div>';
      }).join(''))+
      '<div class="muted" style="margin-top:8px">偏挤的镜头：要么删字/拆成两镜（首选），要么点该镜「改首帧」顺手把时长改成 '+
      'ceil(字数/5 + 0.85) 秒。别指望压语速解决——压下去就又变成拖腔了。</div></div>');
    bar.appendChild(chip);
  }
  if(DATA && DATA.stale && DATA.stale.length){
    const chip = el('span','', '内容已变 '+DATA.stale.length+' 镜');
    chip.style.cssText='font-size:11px;padding:4px 10px;border-radius:10px;border:1px solid #7a5a2b;color:#ffd27a;cursor:pointer';
    chip.title = '这些镜的产物还是旧台词/旧提示词/旧参考图出的：点「正式」会按内容指纹自动重跑，点一次「续跑」即可补';
    chip.onclick = ()=> openModal('内容已变 '+DATA.stale.length+' 镜',
      '<div style="font-size:12.5px;line-height:1.9">'+DATA.stale.map(x=>'<b>'+x+'</b>').join('　')+
      '<div class="muted" style="margin-top:8px">指纹按 档位+镜长+台词+提示词+首帧/参考图/世界锁定文件的修改时间 派生；'+
      '内容一变就自动重渲，不必再记「哪几镜改过」。</div></div>');
    bar.appendChild(chip);
  }
  if(DATA && DATA.progress && DATA.progress.stage && DATA.progress.stage!=='done'){
    const pr = DATA.progress;
    const chip = el('span','', '上次进度：'+pr.stage+(pr.shot?(' · '+pr.shot):'')+(pr.updated?(' · '+pr.updated):''));
    chip.style.cssText='font-size:11px;padding:4px 10px;border-radius:10px;border:1px solid #24384f;color:#9fd0ff';
    chip.title = JSON.stringify(pr).slice(0,400);
    bar.appendChild(chip);
  }
  bar.appendChild(el('span','muted','整集作业按 渲染→拼片→交付→质检 顺序串跑，中途可在右栏取消'));
  (box.parentNode || box).appendChild(bar);
}

let film_url = null;

/* ---------- 分集导航 ---------- */
function stageOf(e){
  if(e.film) return 'film';
  if(e.shots && e.final>=e.shots) return 'final';
  if(e.shots && e.preview>=e.shots) return 'preview';
  if(e.shots && e.frames>=e.shots) return 'frames';
  if(e.script) return 'script';
  return '';
}

function renderEpList(){
  const box = document.getElementById('epList'); box.innerHTML='';
  const eps = OV.episodes||[];
  document.getElementById('epcount').textContent = eps.length + ' 集';
  eps.forEach(e=>{
    const stg = stageOf(e);
    const row = el('div','eprow'+(e.ep===EP?' sel':''));
    row.onclick = ()=> loadEp(e.ep);
    const d = el('span','dot '+stg); row.appendChild(d);
    const nm = el('span','nm');
    nm.appendChild(el('b','','EP'+e.ep.slice(1)));
    if(e.film) nm.appendChild(el('span','muted','成片'));
    row.appendChild(nm);
    row.appendChild(el('span','muted', e.shots+' 镜'));
    const bar = el('div','bar'); const i=el('i'); i.style.width = (e.shots? e.final/e.shots*100:0).toFixed(0)+'%'; bar.appendChild(i); row.appendChild(bar);
    row.appendChild(el('div','sub', `本集 ${fmtDur(e.sec||0)} · 预览 ${e.preview}/${e.shots} · 正式 ${e.final}/${e.shots}${e.film? ' · '+e.film_sec+'s':''}`));
    box.appendChild(row);
  });
}

/* ---------- 镜头板 ---------- */
async function loadEp(ep){
  EP = ep;
  const d = await j(`/api/ep?p=${encodeURIComponent(P)}&ep=${ep}`);
  DATA = d; film_url = d.film || null;
  document.getElementById('bTitle').textContent = 'EP'+ep.slice(1)+' · 镜头';
  document.getElementById('bSub').textContent = '';
  const shots_ = d.shots || [];
  const nPrev_ = shots_.filter(s=>s.preview).length;
  const bsub = document.getElementById('bSub');
  if(bsub) bsub.textContent = `${shots_.length} 镜 · 本集 ${fmtDur(epSec(shots_))}` + (nPrev_? ` · 预览已出 ${nPrev_}/${shots_.length}（${fmtDur(epSec(shots_.filter(s=>s.preview)))}）` : ' · 预览未出');
  if(document.getElementById('scriptCard').style.display !== 'none') loadEpScript(ep);
  const acts = document.getElementById('boardActs'); acts.innerHTML='';
  const bp = el('button','on', nPrev_? `▶ 连播预览 ${nPrev_} 镜` : '▶ 连播预览');
  bp.title = nPrev_? '按镜号顺序把本集已出的预览片连着放，播完一镜自动接下一镜' : '本集还没有预览片，先渲预览档';
  bp.style.whiteSpace = 'nowrap';
  bp.disabled = !nPrev_;
  bp.onclick = ()=> playEpisodePreview();
  acts.appendChild(bp);
  const g = d.gate || {};
  const gh = el('span','gate' + (g.ok?'':' bad'),
    `审片 通过 ${g.accepted||0}/${g.shots||0} · 需 ${g.need||0}` + (g.rejected&&g.rejected.length? ` · 退回 ${g.rejected.length}`:''));
  acts.appendChild(gh);
  const bs = el('button','btn','本集剧本');
  bs.title = '把这一集的剧本摊在右栏，边看镜头边对台词；右栏可拖宽、可收起';
  bs.style.whiteSpace = 'nowrap';
  bs.onclick = ()=> openEpScript(EP);
  acts.appendChild(bs);
  const pc = el('span','pace','节奏 …');
  pc.id = 'paceTag';
  pc.onclick = ()=>openPace();
  acts.appendChild(pc);
  loadPace(ep);
  const ba = el('button','btn','批量标通过');
  ba.title = '按“技术合格即过”（有质检数据、ASR 覆盖≥0.8、帧间差 6–40）把本集一次标过';
  ba.style.whiteSpace = 'nowrap';
  ba.onclick = async ()=>{
    if(!confirm('按“技术合格即过”把本集达标镜头一次标为通过？')) return;
    try{
      const r = await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
        body: JSON.stringify({p:P, op:'review_auto', ep:EP})});
      const d = await r.json();
      if(!d.ok){ toast(d.error||'标记失败'); return; }
      toast(`已标 ${(d.marked||[]).length} 镜 · 通过 ${d.gate.accepted}/${d.gate.shots}`
            + ((d.skipped||[]).length? ` · 跳过 ${d.skipped.length}`:''));
      loadAll();
    }catch(e){ toast('标记失败'); }
  };
  acts.appendChild(ba);
  const bf = el('button','btn','批量出缺帧');
  bf.title = '把本集还没有首帧的镜头，按各自 refs+frame 批量生成并自动采用；串行出图，约 1 分钟/镜';
  bf.style.whiteSpace='nowrap';
  bf.onclick = async ()=>{
    const miss = (DATA && DATA.shots || []).filter(s=>!s.first);
    if(!miss.length){ toast('本集首帧已齐'); return; }
    if(!confirm('本集还有 '+miss.length+' 镜没有首帧，批量用 Qwen2.1 出图并自动采用？\n串行出图，约 '+miss.length+' 分钟')) return;
    bf.disabled = true; let queued=0;
    for(const s of miss){
      bf.textContent = '提交 '+(queued+1)+'/'+miss.length+'…';
      try{
        const r = await fetch('/api/frame',{method:'POST',headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:EP, shot:s.name, auto:true})});
        const d = await r.json();
        if(r.ok && d.ok) queued++;
      }catch(e){}
    }
    toast('已排队 '+queued+' 个首帧，串行出图中');
    bf.textContent = '等出图…';
    const t0 = Date.now(), total = (DATA.shots||[]).length;
    const poll = setInterval(async ()=>{
      try{
        const d = await j('/api/ep?p='+encodeURIComponent(P)+'&ep='+EP);
        const n = d.shots.filter(x=>x.first).length;
        bf.textContent = '首帧 '+n+'/'+total;
        if(n>=total || Date.now()-t0 > miss.length*180000){
          clearInterval(poll); bf.textContent='批量出缺帧'; bf.disabled=false; loadEp(EP);
        }
      }catch(e){}
    }, 8000);
  };
  acts.appendChild(bf);
  [['清空预览','clear_preview'],['清空正式','clear_final'],['配音成片','vo'],['质检','qc']].forEach(([t,op])=>{
    const b = el('button','btn',t);
    if(op.startsWith('clear_')){
      b.title = '把本集这一档已出的视频整批归档到 产出\\备份\\清空…，不出片；清预览会连带清配音版与音效床';
      b.onclick = ()=>clearTier(op);
    } else {
      b.onclick=()=>act(op, EP, null, false, t+'：只补还没出片的镜，再拼片、质检、烧字幕。继续？');
    }
    acts.appendChild(b);
  });
  if(d.film){
    const b = el('button','btn','看片'); b.onclick=()=>videoModal('EP'+ep.slice(1)+' 成片', d.film);
    acts.appendChild(b);
  }
  renderEpList(); renderStepper(); renderShots();
}

function renderShots(){
  const box = document.getElementById('shots'); box.innerHTML='';
  if(!DATA) return;
  const shots = DATA.shots.filter(s=>
    FILTER==='all' ? true
    : FILTER==='noframe' ? !s.first
    : FILTER==='pre' ? !!s.preview
    : FILTER==='fin' ? !!s.final
    : FILTER==='pending' ? !s.review
    : FILTER==='accepted' ? s.review==='accepted'
    : s.review==='rejected');
  if(!shots.length){ box.appendChild(el('div','muted','没有符合条件的镜头')); return; }
  shots.forEach(s=>{
    const c = el('div','shot');
    const th = el('div','thumb');
    if(s.first){ const im = el('img'); im.src = s.first; im.loading='lazy'; th.appendChild(im); }
    else th.appendChild(el('div','none','无首帧'));
    const bd = el('div','badges');
    if(s.final) bd.appendChild(el('span','bdg f','正式'));
    else if(s.preview) bd.appendChild(el('span','bdg p','预览'));
    else bd.appendChild(el('span','bdg n','未生成'));
    if((s.final && s.final_stale==='stale') || (!s.final && s.preview_stale==='stale')){
      const sb = el('span','bdg','内容已变');
      sb.style.cssText='background:#4a3a17;color:#ffd27a';
      sb.title='这一镜的台词/提示词/参考图/世界锁定改过，产物是旧内容：点「正式」会按新内容重跑';
      bd.appendChild(sb);
    }
    if(s.review==='accepted') bd.appendChild(el('span','bdg y','✓'));
    if(s.review==='rejected') bd.appendChild(el('span','bdg rj','✗'));
    const eh = DATA && DATA.era && DATA.era.shots && DATA.era.shots[s.name];
    if(eh && eh.length){
      const eb = el('span','bdg','时代越界');
      eb.style.cssText='background:#4a1f1f;color:#ffa6a6';
      eb.title='这一镜的文案里有年代错置词：'+eh.join('、')+'（先改文案再出图）';
      bd.appendChild(eb);
    }
    th.appendChild(bd); c.appendChild(th);

    const body = el('div','body');
    const r1 = el('div','row1');
    r1.appendChild(el('b','', 'S'+s.name.split('_S')[1]));
    r1.appendChild(el('span','', (s.len/24).toFixed(1)+'s'));
    if(s.line_n){
      const sp = el('span','', '台词 '+s.line_sec.toFixed(1)+'s');
      sp.style.cssText = 'font-size:10.5px;padding:1px 6px;border-radius:5px;'+
        (s.line_over ? 'background:#4a3a17;color:#ffd27a' : 'color:var(--dim);border:1px solid var(--line)');
      sp.title = s.line_over
        ? '按日常语速 '+s.line_n+' 字需要约 '+s.line_sec.toFixed(1)+' 秒，镜长 '+ (s.len/24).toFixed(1) +' 秒装不下；H3 会被压着念，建议拆镜或删字'
        : s.line_n+' 字，日常语速约 '+s.line_sec.toFixed(1)+' 秒，镜长够用';
      r1.appendChild(sp);
    }
    body.appendChild(r1);
    body.appendChild(el('div','line', s.line || '（无台词）'));
    const acts = el('div','acts');
    const bg = el('button','t', s.first? '改首帧' : '生成首帧');
    bg.title = '在编辑器里用 Qwen2.1 生成或重生成首帧（先出候选，采用后才覆盖）';
    bg.onclick=()=>openShotEditor(s);
    acts.appendChild(bg);
    const bp = el('button','t','预览'); bp.onclick=()=>{ if(!s.first) return toast('这一镜还没有首帧，先在编辑器里生成首帧'); act('preview', EP, s.name, true); };
    const bf = el('button','b','正式'); bf.onclick=()=>{ if(!s.first) return toast('这一镜还没有首帧，先在编辑器里生成首帧'); act('final', EP, s.name, true); };
    acts.appendChild(bp); acts.appendChild(bf);
    if(((s.refs||[]).length>=2)){
      const bm = el('button','t','多角色');
      bm.title = 'Ref2VA 4 步 608p：首帧 + 人物定妆图锁脸，双人及以上优先用这档';
      bm.onclick=()=>act('multi', EP, s.name);
      acts.appendChild(bm);
    }
    if(s.name !== DATA.shots[DATA.shots.length-1].name){
      const bl = el('button','t','衔接');
      bl.title = '首尾帧 4 步 480p：本镜首帧 → 下一镜首帧，做上下镜过渡';
      bl.onclick=()=>act('link', EP, s.name);
      acts.appendChild(bl);
    }
    if(s.final||s.preview){
      const bv = el('button','','播放'); bv.onclick=()=>videoModal(s.name, s.final||s.preview, s.first);
      acts.appendChild(bv);
    }
    if(s.line && s.line.trim()){
      const ba = el('button','','试听');
      ba.onclick = async ()=>{
        ba.disabled = true; ba.textContent = '合成中…';
        try{
          const r = await fetch(`/api/voice?p=${encodeURIComponent(P)}&ep=${EP}&shot=${s.name}`);
          const d = await r.json();
          if(!r.ok) throw new Error(d.error || '配音失败');
          openModal('配音试听 · S'+s.name.split('_S')[1],
            `<div style="font-size:13px;opacity:.8;margin-bottom:10px">${esc(d.line)}</div>`+
            `<audio src="${d.url}" controls autoplay style="width:100%"></audio>`);
        }catch(e){ toast(e.message || '配音失败'); }
        ba.disabled = false; ba.textContent = '试听';
      };
      acts.appendChild(ba);
    }
    body.appendChild(acts);
    const rv = el('div','rv');
    const ok = el('button','y', s.review==='accepted'?'✓ 已通过':'通过');
    if(s.review==='accepted') ok.classList.add('on');
    ok.onclick = ()=>setReview(s.name, s.review==='accepted'?'clear':'accepted');
    const ng = el('button','r', s.review==='rejected'?'✗ 已退回':'退回');
    if(s.review==='rejected') ng.classList.add('on');
    ng.onclick = ()=>setReview(s.name, s.review==='rejected'?'clear':'rejected');
    rv.appendChild(ok); rv.appendChild(ng);
    body.appendChild(rv);
    const be = el('button','','编辑');
    be.title = '改素材 / 改 prompt / 重跑这一镜';
    be.onclick = ()=>openShotEditor(s);
    acts.appendChild(be);
    c.appendChild(body);
    c.onclick = (ev)=>{ if(ev.target.tagName==='BUTTON') return; openShotEditor(s); };
    c.title = '点卡片编辑这一镜';
    box.appendChild(c);
  });
}

document.querySelectorAll('#filters .chip').forEach(ch=>ch.onclick=()=>{
  document.querySelectorAll('#filters .chip').forEach(x=>x.classList.remove('on'));
  ch.classList.add('on'); FILTER = ch.dataset.f; renderShots();
});

/* ---------- 节奏体检 ---------- */
let PACE = null, PACE_PRESET = '';
try{ PACE_PRESET = localStorage.getItem('pacePreset') || ''; }catch(e){}
async function loadPace(ep){
  const tag = document.getElementById('paceTag');
  if(!tag) return;
  try{
    const d = await j('/api/pacing?p='+encodeURIComponent(P)+'&ep='+ep+'&preset='+encodeURIComponent(PACE_PRESET));
    PACE = d;
    if(!PACE_PRESET && d.default){ PACE_PRESET = d.default; try{ localStorage.setItem('pacePreset', d.default); }catch(e){} }
    const s = d.stats || {};
    tag.className = 'pace ' + (d.status||'');
    tag.textContent = '节奏 ' + (d.preset||'') + ' · 均 ' + (s.avg_shot||0) + 's · 最长 ' + ((s.max_shot&&s.max_shot.sec)||0) + 's · ' + (s.chars_per_sec||0) + ' 字/秒 · ' + (s.shots||0) + ' 镜' +
      (d.status==='ok' ? ' ✓' : (d.status==='slow' ? ' · 偏慢' : d.status==='fast' ? ' · 偏快' : ''));
    tag.title = (d.reasons||[]).join('\n') || '符合该档节奏';
  }catch(e){ tag.textContent = '节奏 —'; }
}
function openPace(){
  if(!PACE) return toast('还没取到节奏数据');
  const d = PACE, s = d.stats||{};
  const presets = (d.presets||[]).map(p=>'<button data-pp="'+p+'" class="'+(p===d.preset?'on':'')+'">'+p+'</button>').join('');
  const reasons = (d.reasons||[]).map(x=>'<li>'+esc(x)+'</li>').join('') || '<li class="good">符合该档口径</li>';
  const beats = (d.beats||[]).map(b=>'<div class="pbeat"><em>'+esc(b.t)+'</em>'+esc(b.job)+'</div>').join('');
  const writing = (d.writing||[]).map(x=>'<li>'+esc(x)+'</li>').join('');
  openModal('节奏体检 · '+d.ep,
    '<div class="muted" style="font-size:12px;line-height:1.8">'+esc(d.preset_desc||'')+'<br>'+esc(d['说明']||'')+'</div>'+
    '<div class="pacerow">'+presets+'</div>'+
    '<div class="pstats">'+
      '<div class="pstat"><b>'+s.avg_shot+'s</b><span>平均镜长</span></div>'+
      '<div class="pstat"><b>'+((s.max_shot&&s.max_shot.sec)||0)+'s</b><span>最长镜'+(s.max_shot?' · '+esc(s.max_shot.name.split('_')[1]):'')+'</span></div>'+
      '<div class="pstat"><b>'+s.chars_per_sec+'</b><span>台词 字/秒</span></div>'+
      '<div class="pstat"><b>'+s.shots+' / '+s.seconds+'s</b><span>镜数 / 集长</span></div>'+
    '</div>'+
    '<div style="font-size:12px;color:var(--dim);margin-top:8px">不合口径的地方</div>'+
    '<ul class="pwhy">'+reasons+'</ul>'+
    '<div style="font-size:12px;color:var(--dim);margin-top:14px">一集怎么排（节奏骨架）</div>'+beats+
    '<div style="font-size:12px;color:var(--dim);margin-top:14px">写作口径</div>'+
    '<ul class="pwhy">'+writing+'</ul>'+
    '<div class="muted" style="font-size:11.5px;margin-top:12px">节奏配方在 节奏配方.json，改档位/上限直接改文件，刷新即生效。</div>');
  document.querySelectorAll('[data-pp]').forEach(b=>b.onclick=async ()=>{
    PACE_PRESET = b.dataset.pp;
    try{ localStorage.setItem('pacePreset', PACE_PRESET); }catch(e){}
    await loadPace(PACE.ep);
    openPace();
  });
}

async function setReview(shot, state){
  try{
    const r = await fetch('/api/review', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, ep:EP, shot, state})});
    if(!r.ok){ toast('标记失败'); return; }
    const d = await r.json();
    await loadEp(EP);
    if(d.gate) toast(`审片 ${d.gate.accepted}/${d.gate.shots} · 需 ${d.gate.need}` + (d.gate.ok?' · 已过门':''));
  }catch(e){ toast('标记失败'); }
}

/* ---------- 镜头编辑 ---------- */
const VNAME = {final:'正式/4步768p', preview:'预览/2步480p', multi:'多角色 Ref2VA', link:'首尾帧 FL2VA', hero:'精修', frame:'首帧'};
function mdRows(o){
  if(!o) return '<dl class="mdMeta"><dt>生成途径</dt><dd class="muted">暂无生成记录</dd></dl>';
  const rows = [
    ['生成途径', o.workflow],
    ['主模型', (o.model||'') + (o.steps? ' · '+o.steps+' 步' : '')],
    ['画幅/编码', [o.size, o.decode].filter(Boolean).join(' · ')],
    ['生成时间', o.at],
    ['文件', (o.mb!=null? o.mb+' MB · ' : '') + (o.file||'')]
  ];
  return '<dl class="mdMeta">'+rows.filter(r=>r[1]).map(r=>'<dt>'+r[0]+'</dt><dd>'+esc(String(r[1]))+'</dd>').join('')+'</dl>';
}
let EDIT_REFS = [];
function openShotEditor(s0){
  mBox().classList.add('lib-wide');
  openModal('编辑 '+s0.name, '<div class="muted">载入…</div>');
  const ep = s0.name.split('_')[0];
  Promise.all([
    j('/api/shot?p='+encodeURIComponent(P)+'&ep='+ep+'&shot='+encodeURIComponent(s0.name)),
    j('/api/assets?p='+encodeURIComponent(P))
  ]).then(([sd, ar])=>{
    const s = sd.shot || s0;
    EDIT_REFS = (s.refs||[]).slice();
    const list = ar.assets||[];
    const refHtml = ['人物','场景','道具'].map(kind=>{
      const items = list.filter(a=>a.kind===kind);
      if(!items.length) return '';
      return '<div class="refgrp"><h4>'+kind+'</h4>'+items.map(a=>{
        const nm = a.name.replace('.png','').replace('_定妆底图','');
        const on = EDIT_REFS.indexOf(nm)>=0 ? ' on' : '';
        return '<span class="refchip'+on+'" data-nm="'+esc(nm)+'">'+esc(nm)+'</span>';
      }).join('')+'</div>';
    }).join('');
    const lookBlock = Object.keys(sd.looks||{}).map(nm=>{
      const cur = (s.looks||{})[nm] || '';
      const opts = (sd.looks[nm]||[]).map(l=>'<option value="'+esc(l.id)+'"'+(l.id===cur?' selected':'')+'>'+esc(l.id)+' · '+((l.eps||[]).join(',')||'未排期')+'</option>').join('');
      return '<label>'+esc(nm)+' 本镜造型</label><select class="eLook" data-nm="'+esc(nm)+'"><option value="">按剧集自动</option>'+opts+'</select>';
    }).join('');
    const lens = [124,141,158,175,192];
    const media = (sd.media || {image:[], video:[]});
    const pr = media.prompts || {};
    const escTa = (t)=>String(t||'').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    const imgInfo = media.image[0];
    const firstUrl = s0.first || (imgInfo && imgInfo.url) || null;
    const vids = media.video || [];
    const pBox = (kind, label, val, custom) =>
        '<div class="mdPrompt"><h4>'+label+'<span class="mdPTag'+(custom?' on':'')+'" id="p'+kind+'Tag">'+(custom?'已手改':'自动生成')+'</span></h4>'+
        '<textarea id="p'+kind+'" rows="9" spellcheck="false">'+escTa(val)+'</textarea>'+
        '<div class="mdPBar"><button class="btn" id="p'+kind+'Save">保存提示词</button>'+
        '<button class="btn" id="p'+kind+'Reset">恢复自动生成</button>'+
        '<span class="msg" id="p'+kind+'Msg"></span></div></div>';
    const imgDel = firstUrl ? '<div class="mdDelBar"><button class="btn danger" id="mdDelImg" data-kind="frame">删除首帧</button><span class="msg" id="mdDelImgMsg"></span></div>' : '';
    const imgPane =
        '<div class="pv">'+(firstUrl? '<img src="'+firstUrl+'" alt="'+esc(s.name)+' 首帧">' :
          '<div class="muted" style="padding:60px 0;text-align:center;border:1px dashed var(--line);border-radius:10px">还没有首帧图，点下面上传</div>')+'</div>'+
        mdRows(imgInfo)+imgDel+
        pBox('Img', '提交给 ComfyUI 的提示词 · 首帧（Qwen Image 2.1）', pr.frame, pr.frame_custom);
    const vidOrder = ['preview','final','multi','link','hero'];
    const vlist = vidOrder.map(k=>vids.find(v=>v.kind===k)).filter(Boolean);
    const vname = (k)=>VNAME[k]||k;
    const vTab = (k)=>k==='final'? '正式' : (k==='preview'? '预览' : vname(k).split('/')[0]);
    const vPane = (v)=> '<video class="mdVPlayer" controls playsinline preload="metadata" poster="'+(firstUrl||'')+'" src="'+v.url+'"></video>'+
        mdRows(v)+
        '<div class="mdDelBar"><button class="btn danger mdDelVid" data-kind="'+v.kind+'">删除这段视频（'+vTab(v.kind)+'）</button><span class="msg"></span></div>';
    const vPanes = vlist.length ?
        vlist.map((v,i)=>'<div class="mdPane" id="mdV_'+v.kind+'" style="display:none">'+vPane(v)+'</div>').join('')
        :
        '<div class="mdPane" id="mdV_none">'+
        '<div class="muted" style="padding:26px 0;text-align:center;border:1px dashed var(--line);border-radius:10px">这一镜还没有视频产物<br><span style="font-size:12px">先去右侧跑「预览」或「正式」，出片后这里可直接播放</span></div></div>';
    const vTabs = vlist.length ?
        vlist.map((v,i)=>'<span class="mdTab'+(i?'':'')+'" data-t="'+v.kind+'">'+vTab(v.kind)+'</span>').join('')
        : '<span class="mdTab" data-t="none">视频</span>';
    const vidPrompt = '<div class="mdPane" id="mdVP" style="display:none">'+
        pBox('Vid', '提交给 ComfyUI 的提示词 · 视频（MiniMax H3 I2VA）', pr.video, pr.video_custom)+'</div>';
    const html =
      '<div class="edit"><div>'+
        '<div class="mdTabs"><span class="mdTab on" data-t="img">图片</span>'+vTabs+'</div>'+
        '<div class="mdPane" id="mdImg">'+imgPane+'</div>'+
        vPanes+
        vidPrompt+
        '<div style="margin:12px 0;padding:10px;border:1px solid var(--line);border-radius:10px">'+
          '<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">'+
            '<button class="btn" id="eGen">'+(firstUrl? '重新生成首帧' : '生成首帧')+'</button>'+
            '<span id="eGenMsg" style="font-size:12px;color:var(--dim)">'+
              (firstUrl? '每次换种子重出，先出候选，采用后才覆盖现用首帧' : '按 refs + frame 出候选图')+'</span>'+
          '</div>'+
          '<div id="eCand" style="margin-top:10px"></div>'+
        '</div>'+
        '<div class="refgrp"><h4>素材 refs（点一下加入 / 移出）</h4></div>'+refHtml+
        '<div class="muted" style="font-size:12px;margin-top:8px;line-height:1.7">换构图就直接上传首帧图；只改 refs 的话，下一次出图才会用新素材。</div>'+
        '<div style="margin-top:10px;display:flex;gap:8px;align-items:center">'+
          '<label class="btn" for="eUp" style="cursor:pointer;margin:0">上传首帧图</label>'+
          '<input type="file" id="eUp" accept="image/png,image/jpeg" style="display:none">'+
          '<span id="eUpMsg" style="font-size:12px;color:var(--dim)"></span>'+
        '</div>'+
      '</div><div class="edit-r">'+
        '<label>时长 len（帧，17k+5）</label><select id="eLen">'+
          lens.map(v=>'<option value="'+v+'"'+(v==s.len?' selected':'')+'>'+v+' · '+(v/24).toFixed(1)+'s</option>').join('')+
          (lens.indexOf(s.len)<0? '<option value="'+s.len+'" selected>'+s.len+' · '+(s.len/24).toFixed(1)+'s</option>':'')+
        '</select>'+
        '<label>台词 line（角色：台词，多句用空格隔开）</label>'+
        '<input type="text" id="eLine" value="'+esc(s.line||'')+'" placeholder="留空则无对白">'+
        '<label><input type="checkbox" id="eVo" '+(s.vo?'checked':'')+'> 画外音（说话人不在画内，画内人物嘴唇闭合）</label>'+
        '<label>首帧构图 frame（给首帧图模型）</label>'+
        '<textarea id="eFrame" rows="5">'+esc(s.frame||'')+'</textarea>'+
        '<label>动作 motion（中文，进 H3 描述）</label>'+
        '<textarea id="eMotion" rows="4">'+esc(s.motion||'')+'</textarea>'+
        '<label>动作 motion_en（英文，H3 主体必须英文）</label>'+
        '<textarea id="eMotionEn" rows="4">'+esc(s.motion_en||'')+'</textarea>'+
        lookBlock+
      '</div></div>'+
      '<div class="edit-f">'+
        '<button class="btn" id="eSave">保存</button>'+
        '<button class="btn r" id="eSvRun">保存并重跑预览</button>'+
        '<button class="btn" id="eSvFin">保存并重跑正式</button>'+
        '<span class="msg" id="eMsg"></span>'+
      '</div>';
    openModal('编辑 '+s.name+' · '+(s.len/24).toFixed(1)+'s', html);
    document.querySelectorAll('.mdTab').forEach(tb=>{
      tb.onclick=()=>{
        const t = tb.dataset.t;
        document.querySelectorAll('.mdTab').forEach(x=>x.classList.toggle('on', x===tb));
        document.querySelectorAll('.mdVPlayer').forEach(v=>{ try{v.pause();}catch(e){} });
        document.querySelectorAll('.mdPane').forEach(p=>{
          const isImg = p.id==='mdImg';
          const isVid = p.id.indexOf('mdV_')===0;
          const isPr  = p.id==='mdVP';
          const show = isImg? (t==='img') : (isVid? (p.id==='mdV_'+t) : (isPr? (t!=='img') : false));
          p.style.display = show? '' : 'none';
        });
      };
    });
    const del = (btn, kind)=>{
      if(!btn) return;
      let armed = 0, timer = 0;
      const label = btn.textContent, msg = btn.parentElement.querySelector('.msg') || btn.nextElementSibling;
      btn.onclick = async ()=>{
        if(!armed){
          armed = 1; btn.textContent = '再点一次确认删除';
          timer = setTimeout(()=>{ armed = 0; btn.textContent = label; }, 3000);
          return;
        }
        clearTimeout(timer); armed = 0;
        btn.disabled = true; btn.textContent = '删除中…';
        try{
          const r = await fetch('/api/media_del', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({p:P, ep:ep, shot:s.name, kind:kind})});
          const d = await r.json();
          if(!r.ok || !d.ok) throw new Error(d.error || '删除失败');
          toast('已删除，原文件在备份里');
          closeModal(); openShotEditor(s0);
        }catch(e){
          btn.disabled = false; btn.textContent = label;
          if(msg){ msg.textContent = '删除失败：'+e.message; msg.className = 'msg err'; }
        }
      };
    };
    del(document.getElementById('mdDelImg'), 'frame');
    document.querySelectorAll('.mdDelVid').forEach(b=>del(b, b.dataset.kind));
    ['Img','Vid'].forEach(k=>{
      const ta=document.getElementById('p'+k), sv=document.getElementById('p'+k+'Save'),
            rs=document.getElementById('p'+k+'Reset'), mg=document.getElementById('p'+k+'Msg'),
            tg=document.getElementById('p'+k+'Tag');
      if(!ta||!sv) return;
      const key = k==='Img'? 'frame_prompt_override' : 'h3_prompt_override';
      const send = async (val)=>{
        try{
          const r = await fetch('/api/shot', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({p:P, ep:ep, shot:s.name, patch:{[key]:val}})});
          const d = await r.json();
          if(!r.ok || !d.ok){ mg.textContent = d.error || '保存失败'; mg.className='msg err'; return false; }
          mg.textContent = val.trim()? '已保存（渲染时优先用这条）' : '已恢复自动生成';
          mg.className='msg ok'; tg.textContent = val.trim()? '已手改' : '自动生成';
          tg.classList.toggle('on', !!val.trim());
          toast(val.trim()? '提示词已保存' : '已恢复自动生成');
          return true;
        }catch(e){ mg.textContent = '保存失败：'+e; mg.className='msg err'; return false; }
      };
      sv.onclick = ()=>send(ta.value);
      rs.onclick = ()=>{
        ta.value = (k==='Img'? pr.frame_auto : pr.video_auto) || '';
        send('');
      };
    });
    document.querySelectorAll('.refchip').forEach(ch=>{
      ch.onclick=()=>{
        const nm = ch.dataset.nm;
        const i = EDIT_REFS.indexOf(nm);
        if(i>=0){ EDIT_REFS.splice(i,1); ch.classList.remove('on'); }
        else { EDIT_REFS.push(nm); ch.classList.add('on'); }
      };
    });
    const save = async (then)=>{
      const msg = document.getElementById('eMsg');
      const patch = {
        refs: EDIT_REFS.slice(),
        len: +document.getElementById('eLen').value,
        line: document.getElementById('eLine').value,
        vo: document.getElementById('eVo').checked,
        frame: document.getElementById('eFrame').value,
        motion: document.getElementById('eMotion').value,
        motion_en: document.getElementById('eMotionEn').value
      };
      const lk = {};
      document.querySelectorAll('.eLook').forEach(sel=>{ if(sel.value) lk[sel.dataset.nm]=sel.value; });
      patch.looks = lk;
      if(then && !s0.first){
        msg.textContent = '这一镜还没有首帧，先点上面的「生成首帧」';
        return;
      }
      msg.textContent = '保存中…';
      let d;
      try{
        const r = await fetch('/api/shot', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:ep, shot:s.name, patch})});
        d = await r.json();
        if(!r.ok || !d.ok){ msg.textContent = d.error || '保存失败'; return; }
        msg.textContent = '已存盘 · 备份 '+d.backup;
        toast('已保存 '+s.name);
      }catch(e){ msg.textContent = '保存失败'; return; }
      await loadEp(ep);
      if(!then) return;
      msg.textContent = '已存盘，提交重跑…';
      try{
        const r2 = await fetch('/api/action', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, op:then, ep:ep, shot:s.name, force:true})});
        const d2 = await r2.json();
        if(r2.status===409){ msg.textContent = '该作业还在队列里，去右侧作业中心看进度'; return; }
        if(!r2.ok || !d2.ok){ msg.textContent = '重跑提交失败：'+(d2.error || ('HTTP '+r2.status)); return; }
        if(d2.dup){ msg.textContent = '这一镜已在队列里，去右侧作业中心看进度'; return; }
        closeModal();
        toast('已排队：'+opName(then)+' '+s.name+'（强制重跑）');
        setTimeout(()=>{ loadAll(); }, 600);
      }catch(e){ msg.textContent = '重跑提交失败'; }
    };
    document.getElementById('eUp').onchange=async (ev)=>{
      const f = ev.target.files && ev.target.files[0];
      if(!f) return;
      const um = document.getElementById('eUpMsg');
      um.textContent = '上传中…';
      try{
        const b64 = await new Promise((res, rej)=>{ const fr=new FileReader(); fr.onload=()=>res(fr.result); fr.onerror=rej; fr.readAsDataURL(f); });
        const r = await fetch('/api/shot_frame', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:ep, shot:s.name, png_base64:b64})});
        const d = await r.json();
        if(!r.ok || !d.ok){ um.textContent = d.error || '上传失败'; return; }
        um.textContent = '已替换 · ' + Math.round(d.bytes/1024) + ' KB';
        const pv = document.querySelector('.edit .pv');
        pv.innerHTML = '<img src="'+bust(d.url)+'" alt="">';
        s0.first = d.url; toast('首帧图已替换 '+s.name);
      }catch(e){ um.textContent = '上传失败'; }
    };
    /* ---- 生成首帧（Qwen2.1）---- */
    let POLL = null;
    const genMsg = document.getElementById('eGenMsg'), cand = document.getElementById('eCand');
    const showTask = (t)=>{
      if(!t){ cand.innerHTML=''; return; }
      if(t.state==='queued' || t.state==='running'){
        cand.innerHTML = '<div class="muted" style="font-size:13px">'+
          (t.state==='queued'?'排队中…':'生成中（本地 Qwen2.1，约 1–2 分钟）…')+
          (t.last?('<br>'+esc(t.last)):'')+'</div>';
        return;
      }
      if(t.state==='failed'){
        cand.innerHTML = '<div style="color:#ff8a80;font-size:13px">生成失败：'+esc(t.err||'未知')+'</div>';
        return;
      }
      cand.innerHTML =
        '<div style="display:flex;gap:10px;align-items:flex-start">'+
          '<img src="'+bust(t.url)+'" style="width:110px;border-radius:8px;border:1px solid var(--line)" alt="">'+
          '<div style="font-size:12px;color:var(--dim);line-height:1.7">候选图 · '+ (t.sec||'?') +'s / '+Math.round((t.bytes||0)/1024)+' KB'+
            '<div style="margin-top:6px;display:flex;gap:6px">'+
              '<button class="btn" id="eAdopt">采用这张</button>'+
              '<button class="btn" id="eAgain">重新生成</button>'+
            '</div></div>'+
        '</div>';
      const ad = document.getElementById('eAdopt');
      if(ad) ad.onclick = async ()=>{
        ad.disabled = true; ad.textContent='采用中…';
        try{
          const r = await fetch('/api/frame_adopt', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({p:P, ep:ep, shot:s.name, file:t.file})});
          const d = await r.json();
          if(!r.ok || !d.ok){ toast(d.error||'采用失败'); ad.disabled=false; ad.textContent='采用这张'; return; }
          const pv = document.querySelector('.edit .pv');
          if(pv) pv.innerHTML = '<img src="'+bust(d.url)+'" alt="">';
          s0.first = d.url; toast('已采用候选首帧 '+s.name);
          await loadEp(ep);
          cand.innerHTML = '<div style="font-size:12px;color:var(--dim);line-height:1.8">'+
            '已采用为正式首帧。下一步可以只重出这一镜的视频：'+
            '<div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">'+
              '<button class="btn r" id="eRunF">用新首帧重跑正式</button>'+
              '<button class="btn" id="eRunP">重跑预览看看</button>'+
              '<button class="btn" id="eRunX">先不动，回镜头板</button>'+
            '</div></div>';
          document.getElementById('eRunF').onclick = ()=>{ closeModal(); act('final', ep, s.name, true); };
          document.getElementById('eRunP').onclick = ()=>{ closeModal(); act('preview', ep, s.name, true); };
          document.getElementById('eRunX').onclick = ()=>closeModal();
        }catch(e){ toast('采用失败'); ad.disabled=false; ad.textContent='采用这张'; }
      };
      const ag = document.getElementById('eAgain');
      if(ag) ag.onclick = ()=>{ ag.disabled=true; ag.textContent='重出中…'; doGen(); };
      };
    const pollFrames = ()=>{
      if(POLL) clearInterval(POLL);
      const tick = async ()=>{
        try{
          const r = await fetch('/api/frames?p='+encodeURIComponent(P)+'&ep='+ep+'&shot='+encodeURIComponent(s.name));
          const d = await r.json();
          const list = d.items||[];
          const act = list.find(x=>x.state==='queued'||x.state==='running');
          const t = act || list.find(x=>x.state==='done') || list[0];
          showTask(t);
          if(act){
            genMsg.textContent = act.state==='queued'?'排队中…':'生成中…';
          }else{
            genMsg.textContent = t ? (t.state==='done'?'候选已出，决定采用或重生成':(t.state==='failed'?'失败，可重试':'按 refs + frame 出候选图')) : '按 refs + frame 出候选图';
            clearInterval(POLL); POLL=null;
          }
        }catch(e){}
      };
      tick(); POLL = setInterval(tick, 3000);
    };
    async function doGen(){
      const btn = document.getElementById('eGen');
      btn.disabled = true; genMsg.textContent='提交中…';
      try{
        const r = await fetch('/api/frame', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:ep, shot:s.name, prompt:document.getElementById('eFrame').value,
                                seed: Math.floor(Math.random()*1e9)})});
        const d = await r.json();
        if(!r.ok || !d.ok){ genMsg.textContent = d.error || '提交失败'; btn.disabled=false; return; }
        showTask(d.task); pollFrames();
      }catch(e){ genMsg.textContent='提交失败'; }
      btn.disabled = false;
    }
    document.getElementById('eGen').onclick = doGen;
    pollFrames();
    document.getElementById('eSave').onclick=()=>save(null);    document.getElementById('eSvRun').onclick=()=>save('preview');
    document.getElementById('eSvFin').onclick=()=>save('final');
  }).catch(e=>{ const b=document.getElementById('mBody'); if(b) b.textContent='读取镜头失败'; });
}

/* ---------- 运行 / 作业 / 日志 ---------- */
let JOB = null;
const ST_TXT = {queued:'排队', running:'跑', done:'完成', failed:'失败', cancelled:'取消'};
function opName(op){ return {preview:'预览', final:'正式', hero:'精修', multi:'多角色', link:'衔接', vo:'配音', qc:'质检', pack:'交付', burn:'烧字幕', fit:'台词校准', episode:'整集预览', episode_final:'整集正式', direct_preview:'一键直出预览', direct_final:'一键直出正式', frames_all:'全剧首帧', direct_all_preview:'全剧直出预览', direct_all_final:'全剧直出正式', clear_preview:'清空预览', clear_final:'清空正式', stamp:'盖指纹', stop:'停止'}[op] || op; }
function jobLabel(j){ return opName(j.op) + (j.ep?(' '+(j.ep==='ALL'?'全剧':j.ep)):'') + (j.shot?(' S'+j.shot.split('_S')[1]):''); }

function renderRun(){
  const r = OV && OV.running;
  const pill = document.getElementById('runpill'), box = document.getElementById('runbox');
  const qp = document.getElementById('queuePill'), qn = (OV && OV.queue) || 0;
  if(qp) qp.textContent = qn ? qn+' 排队' : '队列空';
  if(r){
    pill.className='pill run'; pill.textContent='运行中';
    const m = ((Date.now()/1000 - (r.t0||Date.now()/1000))/60).toFixed(1);
    box.innerHTML = '<b style="color:var(--amber)">'+opName(r.op)+'</b> '+ (r.ep||'') +' '+(r.shot||'') +
      '<br>PID '+r.pid+' · 已跑 '+m+' 分钟'+(qn ? (' · 后面 '+qn+' 个排队') : '')+
      '<br><span class="muted">预览 ≈1.2 分钟/镜，正式 ≈2.6 分钟/镜</span>';
    const b = el('button','btn','取消当前作业');
    b.style.marginTop='8px'; b.onclick=()=>jobDo(r.id,'cancel');
    box.appendChild(b);
  } else if(qn){
    pill.className='pill run'; pill.textContent='排队中';
    box.innerHTML = '调度器正在拉起下一个作业…';
  } else {
    pill.className='pill'; pill.textContent='空闲';
    box.innerHTML = '空闲。左侧选一集，看流程图上的高亮步骤。';
  }
  renderProg();
  renderJobs();
}

function renderJobs(){
  const box = document.getElementById('joblist'); if(!box) return; box.innerHTML='';
  const all = (JOB && JOB.jobs) || [];
  const dn = all.filter(x=>x.state==='done').length;
  const td = all.filter(x=>x.state==='queued'||x.state==='running').length;
  const dp = document.getElementById('donePill'), tp = document.getElementById('todoPill');
  if(dp) dp.textContent = '完成 '+dn;
  if(tp) tp.textContent = '未完成 '+td;
  const rows = all.slice(0, 12);
  if(!rows.length){ box.appendChild(el('div','muted','暂无作业记录')); return; }
  rows.forEach(jj=>{
    const row = el('div','jrow');
    const st = jj.state==='queued'?'q':(jj.state==='running'?'run':(jj.state==='done'?'ok':'bad'));
    row.appendChild(el('span','st '+st, ST_TXT[jj.state] || jj.state));
    const lb = el('span','lbl', jobLabel(jj));
    if(jj.note) lb.title = jj.note;
    row.appendChild(lb);
    if(jj.state==='done' && /^direct/.test(jj.op) && (!jj.progress || !(jj.progress.plan||[]).length)){
      const sk = ((jj.progress&&jj.progress.skipped)||[]).length;
      if(sk){
        const chip = el('span','lbl', '0 镜提交 · '+sk+' 镜指纹一致跳过');
        chip.style.cssText='font-size:10.5px;color:var(--dim);border:1px dashed #3a4b60;border-radius:5px;padding:1px 5px';
        chip.title='直出只补缺片：这一集所有镜头都有片且指纹一致，所以没向 ComfyUI 提交。要整集重渲请先清空该档，再点整集预览';
        row.appendChild(chip);
      }
    }
    if(jj.progress && jj.progress.stage && jj.state==='running'){
      const pr = jj.progress;
      const txt = (pr.stage==='render')
        ? '渲染 ' + (pr.done||[]).length + '/' + (pr.plan? pr.plan.length : '?') + (pr.shot? ' · '+pr.shot : '')
        : (pr.stage==='frames') ? '补首帧 ' + (pr.frame||'') : '阶段 ' + pr.stage;
      const chip = el('span','lbl', txt);
      chip.style.cssText='font-size:10.5px;color:#9fd0ff;border:1px solid #24384f;border-radius:5px;padding:1px 5px';
      chip.title = JSON.stringify(pr).slice(0,300);
      row.appendChild(chip);
    }
    row.appendChild(el('span','sp'));
    if(jj.state==='done'||jj.state==='failed'||jj.state==='cancelled'){
      row.appendChild(el('span','lbl', (jj.started&&jj.ended) ? (((jj.ended-jj.started)/60).toFixed(1)+'m') : ''));
      const b = el('button','','续跑'); b.onclick=()=>jobDo(jj.id,'retry'); row.appendChild(b);
    } else {
      const b = el('button','','取消'); b.onclick=()=>jobDo(jj.id,'cancel'); row.appendChild(b);
    }
    box.appendChild(row);
  });
}

async function jobDo(id, action){
  try{
    const r = await fetch('/api/job', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, id, do:action})});
    const d = await r.json();
    if(!d.ok) return toast(d.error || '操作失败');
    toast(action==='cancel' ? '已取消' : '已重新排队');
    setTimeout(loadAll, 400);
  }catch(e){ toast('操作失败'); }
}

function renderProg(){
  const p = document.getElementById('prog'); p.innerHTML='';
  const eps = (OV&&OV.episodes)||[];
  const rows = [
    ['剧本', eps.filter(e=>e.script).length],
    ['首帧齐', eps.filter(e=>e.shots&&e.frames>=e.shots).length],
    ['预览齐', eps.filter(e=>e.shots&&e.preview>=e.shots).length],
    ['审片过门', eps.filter(e=>e.gate_ok).length],
    ['正式齐', eps.filter(e=>e.shots&&e.final>=e.shots).length],
    ['成片', eps.filter(e=>e.film).length]
  ];
  rows.forEach(([t,n])=>{ const r=el('div','prog-row'); r.appendChild(el('span','',t)); r.appendChild(el('span','',n+' / '+eps.length)); p.appendChild(r); });
}

async function loadLog(){
  try{
    const d = await j('/api/log?p='+encodeURIComponent(P));
    const el2 = document.getElementById('log'); el2.textContent = (d.lines||[]).join('\n') || '暂无日志'; el2.scrollTop = el2.scrollHeight;
  }catch(e){}
}

/* ---------- 动作 ---------- */
async function act(op, ep, shot, force, ask){
  if(!ep) return toast('先选一集');
  if(ask && !force && !confirm(ask)) return;
  if(busy) return toast('正在提交…');
  busy = true;
  try{
    const r = await fetch('/api/action', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, op, ep, shot: shot||null, force: !!force})});
    if(r.status===409){ toast('该作业还在队列里'); return; }
    const d = await r.json();
    if(r.status===403 || !d.ok){
      const g = d.gate;
      if(g && typeof g.accepted === 'number'){
        const msg = d.error || `审片未达标：通过 ${g.accepted}/${g.shots}，需 ${g.need}`;
        if(confirm(msg + '\n\n仍要强制跑正式档吗？')) return act(op, ep, shot, true);
        return;
      }
      if(r.status===403){
        if(confirm((d.error||'审片未达标') + '\n\n仍要强制跑吗？')) return act(op, ep, shot, true);
        return;
      }
      return toast(d.error || '提交失败');
    }
    if(d.dup){ toast('这一集已经在队列里，去右边看进度'); return; }
    toast('已排队：'+opName(op)+' '+ep+(shot?(' '+shot):'') + (d.pos?(' · 第 '+d.pos+' 位'):'')
          + (/^direct/.test(op) ? '（只补缺片，已有的按指纹跳过）' : ''));
    setTimeout(()=>{ loadAll(); }, 600);
  }catch(e){ toast('提交失败'); }
  finally{ busy = false; }
}

function openModal(t, html){
  document.getElementById('mTitle').textContent=t;
  document.getElementById('mBody').innerHTML=html;
  document.getElementById('modal').style.display='flex';
}
function closeModal(){
  if(document.getElementById('swEditor') && SW.dirty && !confirm('剧本有未保存修改，确定关闭并丢掉？')) return;
  SW.dirty=false;
  document.getElementById('modal').style.display='none';
  document.querySelectorAll('#mBody video').forEach(v=>{ try{ v.pause(); v.removeAttribute('src'); v.load(); }catch(e){} });
  PLAY = null;
  const b=document.querySelector('#modal .box'); if(b){ b.classList.remove('lib-wide'); b.classList.remove('sw-wide'); b.style.maxWidth=''; } }
document.getElementById('modal').onclick=(e)=>{ if(e.target.id==='modal') closeModal(); };
/* ---------- 可缩放播放窗口 ---------- */
const VPRESET = {s:{w:216,h:384,l:'小'}, m:{w:270,h:480,l:'中'}, L:{w:360,h:640,l:'大'}};
function videoModal(title, url, poster){
  openModal(title,
    '<div class="vwrap" id="vWrap"><video src="'+url+'"'+(poster?' poster="'+poster+'"':'')+' controls autoplay playsinline preload="metadata"></video></div>'+
    '<div class="vbar"><span class="t">画面大小</span>'+
      Object.keys(VPRESET).map(k=>'<button data-vp="'+k+'">'+VPRESET[k].l+'</button>').join('')+
      '<span class="muted">拖右下角可自由缩放</span></div>');
  mBox().style.maxWidth = '460px';
  const w = document.getElementById('vWrap');
  document.querySelectorAll('[data-vp]').forEach(b=>{
    if(b.dataset.vp==='m') b.classList.add('on');
    b.onclick=()=>{
      const p = VPRESET[b.dataset.vp];
      w.style.width = p.w+'px'; w.style.height = p.h+'px';
      document.querySelectorAll('[data-vp]').forEach(x=>x.classList.remove('on'));
      b.classList.add('on');
    };
  });
}



/* ---------- 本集时长 / 预览连播 ---------- */
function fmtDur(sec){
  sec = Math.max(0, Math.round(sec||0));
  const m = Math.floor(sec/60), s = sec%60;
  return m + ':' + String(s).padStart(2,'0');
}
/* 镜长按 24fps 折算：镜头表里的 len 是帧数 */
function epSec(shots){
  return (shots||[]).reduce((a,s)=> a + (s.len||124), 0) / 24.0;
}

let PLAY = null;
function playEpisodePreview(){
  const shots = ((DATA && DATA.shots)||[]).slice()
    .sort((a,b)=> a.name < b.name ? -1 : (a.name > b.name ? 1 : 0))
    .filter(s=>s.preview);
  if(!shots.length){ toast('本集还没有预览片，先渲预览档'); return; }
  PLAY = {shots: shots, i: 0};
  openModal('连播预览 · EP'+String(EP).slice(1),
    '<div class="vwrap" id="vWrap" style="width:360px;height:640px">'+
      '<video id="plv" controls autoplay playsinline preload="auto"></video></div>'+
    '<div class="vbar">'+
      '<button id="plPrev">上一镜</button><button id="plNext">下一镜</button>'+
      '<span class="muted" id="plTag"></span>'+
      '<button id="plAll" title="从头再放一遍">重播</button></div>'+
    '<div class="muted" style="font-size:11px;margin-top:6px;text-align:center">'+
      '本集预览已出 '+shots.length+' 镜 · 约 '+fmtDur(epSec(shots))+' · 播完一镜自动接下一镜</div>');
  mBox().style.maxWidth = '520px';
  document.getElementById('plPrev').onclick = ()=>{ const v=document.getElementById('plv'); if(v) v.pause(); plGo(PLAY.i-1); };
  document.getElementById('plNext').onclick = ()=>{ const v=document.getElementById('plv'); if(v) v.pause(); plGo(PLAY.i+1); };
  document.getElementById('plAll').onclick = ()=>{ const v=document.getElementById('plv'); if(v) v.pause(); plGo(0); };
  plGo(0);
}
function plGo(i){
  if(!PLAY) return;
  const shots = PLAY.shots;
  if(i >= shots.length){ toast('本集预览连播结束（'+shots.length+' 镜）'); return; }
  if(i < 0) i = 0;
  PLAY.i = i;
  const s = shots[i], v = document.getElementById('plv');
  if(!v) return;
  const tag = document.getElementById('plTag');
  if(tag) tag.textContent = '第 '+(i+1)+'/'+shots.length+' 镜 · '+s.name+' · '+fmtDur((s.len||124)/24);
  v.onended = ()=> plGo(i+1);
  v.onerror = ()=>{ toast(s.name+' 播放失败，跳过'); setTimeout(()=>plGo(i+1), 600); };
  v.src = s.preview;
  const pr = v.play();
  if(pr && pr.catch) pr.catch(()=>{});
}

/* ---------- 剧本库 / 资产库 ---------- */
function mBox(){ return document.querySelector('#modal .box'); }
document.getElementById('scriptBtn').onclick=()=>openScriptPage(EP||'E01','剧本');
document.getElementById('lockBtn').onclick=()=>openLockEditor();
document.getElementById('lockSum').onclick=()=>openLockEditor();
document.getElementById('assetBtn').onclick=()=>openAssetsPage();

function openScriptPage(epSel, doc){
  mBox().classList.add('lib-wide');
  openModal('剧本库','<div class="lib"><div class="lib-side" id="sSide">载入…</div><div class="lib-main" id="sMain"></div></div>');
  j('/api/scripts?p='+encodeURIComponent(P)).then(r=>{
    const side=document.getElementById('sSide'); side.innerHTML='';
    const eps=r.eps||[];
    const cur=epSel||EP||(eps[0]&&eps[0].ep);
    eps.forEach(e=>{
      const it=el('div','sitem'+(e.ep===cur?' on':''));
      it.appendChild(el('b','',e.ep));
      it.appendChild(el('span','',(e.docs&&e.docs.length?e.docs:['剧本','视觉设定']).join(' · ')));
      it.onclick=()=>{ document.querySelectorAll('.sitem').forEach(x=>x.classList.remove('on')); it.classList.add('on'); loadScript(e.ep, doc||(e.docs[0]||'剧本')); };
      side.appendChild(it);
    });
    if(r.collection){
      const it=el('div','sitem'); it.appendChild(el('b','','合集')); it.appendChild(el('span','','剧本合集.md'));
      it.onclick=()=>{ document.querySelectorAll('.sitem').forEach(x=>x.classList.remove('on')); it.classList.add('on'); loadScript('合集','合集'); };
      side.appendChild(it);
    }
    const f=eps.find(e=>e.ep===cur)||eps[0];
    loadScript(f?f.ep:'合集', f?(doc||f.docs[0]||'剧本'):'合集');
  }).catch(e=>{ const side=document.getElementById('sSide'); if(side) side.textContent='读取失败'; });
}

function loadScript(ep, doc){
  const m=document.getElementById('sMain'); if(!m) return;
  m.innerHTML='<div class="muted">载入…</div>';
  const q='/api/script?p='+encodeURIComponent(P)+'&ep='+encodeURIComponent(ep)+'&doc='+encodeURIComponent(doc);
  j(q).then(r=>{
    const tabs=['剧本','视觉设定'];
    const bar='<div class="shd"><span>'+(ep==='合集'?'剧本合集':esc(ep))+'</span>'+
      tabs.map(t=>'<span class="chip'+(t===doc?' on':'')+'" data-d="'+t+'">'+t+'</span>').join('')+
      (ep!=='合集'?'<span class="chip" data-d="合集">合集</span>':'')+
      '<span style="margin-left:auto;color:var(--mute)">'+((r.text||'').length)+' 字</span></div>';
    m.innerHTML=bar+'<pre class="doc">'+esc(r.text||'')+'</pre>';
    m.querySelectorAll('.shd .chip').forEach(c=>{ c.onclick=()=>loadScript(ep,c.dataset.d); });
  }).catch(e=>{ m.innerHTML='<div class="muted">读取失败</div>'; });
}

/* ---------- 剧本工作台：编辑 / 润色 / 质检 ---------- */
const SW = {ep:'', doc:'', text:'', qc:null, sugs:[], tab:'qc', dirty:false, overview:null, hist:[]};

document.getElementById('scriptWorkBtn').onclick = ()=>openScriptWork(EP||'E01', '');

async function openScriptWork(epSel, docSel){
  mBox().classList.add('sw-wide'); mBox().style.maxWidth='';
  openModal('剧本工作台',
    '<div class="sw">'+
      '<div class="sw-side" id="swSide"><div class="muted">载入…</div></div>'+
      '<div class="sw-main">'+
        '<div class="sw-tools">'+
          '<span class="sw-title" id="swTitle">剧本</span>'+
          '<span class="sw-meta" id="swMeta"></span>'+
          '<span class="grow"></span>'+
          '<select id="swDoc" class="btn" style="max-width:120px;padding:4px 6px"></select>'+
          '<input id="swNote" class="sw-note" placeholder="版本备注">'+
          '<button class="btn" id="swSave">保存</button>'+
          '<button class="btn" id="swQcNow">质检</button>'+
          '<button class="btn" id="swPolish">润色</button>'+
          '<button class="btn" id="swOverview">全剧质检</button>'+
        '</div>'+
        '<textarea class="sw-editor" id="swEditor" spellcheck="false" placeholder="剧本正文…"></textarea>'+
        '<div class="sw-status" id="swStatus">就绪</div>'+
      '</div>'+
      '<div class="sw-right">'+
        '<div class="sw-tabs">'+
          '<span class="chip on" data-swt="qc">质检</span>'+
          '<span class="chip" data-swt="polish">润色</span>'+
          '<span class="chip" data-swt="overview">全剧</span>'+
          '<span class="chip" data-swt="history">历史</span>'+
        '</div>'+
        '<div class="sw-qc" id="swQc"><div class="sw-empty">载入…</div></div>'+
      '</div>'+
    '</div>');
  const ta = document.getElementById('swEditor');
  ta.addEventListener('input', ()=>{ SW.text=ta.value; if(!SW.dirty){ SW.dirty=true; swStatus('未保存'); } });
  document.querySelectorAll('[data-swt]').forEach(c=>c.onclick=()=>swTab(c.dataset.swt));
  document.getElementById('swSave').onclick=()=>swSave();
  document.getElementById('swQcNow').onclick=()=>swQcNow();
  document.getElementById('swPolish').onclick=()=>swPolish();
  document.getElementById('swOverview').onclick=()=>swOverview();
  document.getElementById('swDoc').onchange=()=>{
    if(SW.dirty && !confirm('当前有未保存修改，切换文档会丢掉吗？')){ document.getElementById('swDoc').value=SW.doc; return; }
    swLoad(SW.ep, document.getElementById('swDoc').value);
  };
  try{
    const r = await j('/api/scripts?p='+encodeURIComponent(P));
    const eps = r.eps||[];
    const cur = epSel || (eps[0]&&eps[0].ep) || 'E01';
    await swLoad(cur, docSel||'');
  }catch(e){
    document.getElementById('swQc').textContent='剧本库读取失败：'+e.message;
  }
}

function swStatus(t){ const x=document.getElementById('swStatus'); if(x) x.textContent=t; }

function swRenderSide(eps, cur){
  const side=document.getElementById('swSide'); if(!side) return;
  side.innerHTML='';
  (eps||[]).forEach(e=>{
    const it=el('div','sitem'+(e.ep===cur?' on':''));
    it.appendChild(el('b','',e.ep));
    it.appendChild(el('span','',(e.docs||[]).map(d=>d.doc||d).filter(d=>d!=='视觉设定').join(' · ')));
    it.onclick=()=>{
      if(SW.dirty && !confirm('当前有未保存修改，切集会丢掉吗？')) return;
      const doc = (e.docs&&e.docs[0]&&(e.docs[0].doc||e.docs[0])) || '剧本';
      swLoad(e.ep, doc);
    };
    side.appendChild(it);
  });
}

async function swLoad(ep, doc){
  SW.ep = ep; SW.doc = doc || '';
  swStatus('载入 '+ep+' …');
  try{
    const url='/api/script_work?p='+encodeURIComponent(P)+'&ep='+encodeURIComponent(ep)+
      (doc?('&doc='+encodeURIComponent(doc)):'');
    const r=await j(url);
    if(r.error) throw new Error(r.error);
    SW.ep=r.ep; SW.doc=r.doc; SW.text=r.text||''; SW.qc=r.qc; SW.sugs=[]; SW.tab='qc'; SW.dirty=false;
    const ta=document.getElementById('swEditor'); ta.value=SW.text; ta.scrollTop=0;
    document.getElementById('swTitle').textContent = r.ep+' · '+(r.qc&&r.qc.title||'剧本');
    const dsel=document.getElementById('swDoc'); dsel.innerHTML='';
    (r.docs||[]).forEach(d=>{
      const o=document.createElement('option'); o.value=d.doc; o.textContent=d.doc; o.selected=(d.doc===SW.doc); dsel.appendChild(o);
    });
    const n=(SW.text.match(/^##\s/mg)||[]).length;
    document.getElementById('swMeta').textContent = (r.qc&&r.qc.structure? r.qc.structure.est_sec+'s · ':'')+n+' 场 · '+SW.text.length+' 字';
    swRenderSide((await j('/api/scripts?p='+encodeURIComponent(P))).eps||[], SW.ep);
    swRenderQc(); swTab('qc'); swStatus('已载入 '+SW.doc+'；改动后按 Ctrl+S 保存');
  }catch(e){
    swStatus('载入失败：'+e.message);
    const q=document.getElementById('swQc'); if(q) q.textContent='读不到：'+e.message;
  }
}

function swTab(t){
  SW.tab=t;
  document.querySelectorAll('[data-swt]').forEach(c=>c.classList.toggle('on',c.dataset.swt===t));
  if(t==='qc') swRenderQc();
  else if(t==='polish') swRenderPolish();
  else if(t==='overview') swRenderOverview();
  else if(t==='history') swLoadHistory();
}

function swStatBox(n,l){ return '<div class="sw-st"><b>'+esc(n)+'</b><span>'+esc(l)+'</span></div>'; }

function swHookRow(label,h){
  const s=(h&&h.strength)||'none', map={strong:['强','#8fe39a'],weak:['弱','#ffd479'],none:['无','#ff9b9b']};
  const v=map[s]||map.none;
  return '<div class="qc-row"><span class="tag">'+esc(label)+'</span><span style="color:'+v[1]+';font-weight:700">'+v[0]+'</span>'+
    (h&&h.hit?' <span class="m">命中「'+esc(h.hit)+'」</span>':'')+
    '<div class="m">'+esc((h&&h.text)||'')+'</div></div>';
}

function swRenderQc(){
  const q=document.getElementById('swQc'); if(!q) return;
  const c=SW.qc;
  if(!c){ q.innerHTML='<div class="sw-empty">还没有质检结果，点「质检」。</div>'; return; }
  const st=c.structure, pay=c.payoff, fore=c.foreshadow, w=c.world, d=c.dialogue;
  const h=[];
  h.push('<div class="sw-score"><div class="n">'+c.score+'</div><div class="g">评分 '+c.grade+
    '<br>自动口径 · 非镜头体检分</div></div>');
  h.push('<div class="sw-grid">'+swStatBox(st.scenes,'场')+swStatBox(st.shots,'镜')+
    swStatBox(st.est_sec+'s','估算')+swStatBox(st.dialogue_lines,'台词句')+swStatBox(pay.types,'爽点类型')+
    swStatBox(fore.cross_pairs,'伏笔对')+'</div>');
  h.push('<div class="qc-h">钩子</div>'+swHookRow('开场',st.open_hook)+swHookRow('结尾',st.end_hook));
  h.push('<div class="qc-h">时间线</div><div class="tl">');
  (c.timeline||[]).slice(0,30).forEach(r=>{
    h.push('<div class="r"><b>'+esc(r.shot||r.scene)+'</b><span>'+esc(r.time||'—')+' · '+
      (r.sec||0).toFixed(1)+'s · 累计 '+(r.at||0).toFixed(1)+'s · L'+esc(r.line)+'</span></div>');
  });
  h.push('</div>');
  h.push('<div class="qc-h">爽点</div>');
  h.push('<div class="qc-row"><span class="m">密度 '+pay.density+'/分钟 · 最长空档 '+pay.max_gap_lines+' 行 · 首段 '+pay.first_third+' / 尾段 '+pay.last_third+'</span></div>');
  if(!pay.beats.length) h.push('<div class="sw-empty">没有识别到明确爽点。</div>');
  pay.beats.slice(0,10).forEach(b=>h.push('<div class="qc-row"><span class="tag">'+esc(b.type)+'</span><span class="m">L'+b.line+' · 权重 '+b.weight+'</span><div>'+esc(b.text)+'</div></div>'));
  h.push('<div class="qc-h">伏笔</div>');
  if(!fore.items.length) h.push('<div class="sw-empty">没有识别到物件/信息伏笔。</div>');
  fore.items.slice(0,10).forEach(f=>h.push('<div class="qc-row"><b>'+esc(f.motif)+'</b> <span class="tag">'+esc(f.status)+'</span>'+
    '<div class="m">'+esc(f.first.ep)+' L'+f.first.line+' → '+esc(f.last.ep)+' L'+f.last.line+' · '+f.count+' 次</div></div>'));
  if(fore.unresolved.length) h.push('<div class="qc-row" style="color:#ffd479">待回收：'+esc(fore.unresolved.join('、'))+'</div>');
  h.push('<div class="qc-h">台词</div>');
  h.push('<div class="qc-row"><span class="m">均 '+d.avg_chars+' 字 · 最长 '+d.max_chars+' 字 · '+d.lines+' 句</span></div>');
  (d.characters||[]).slice(0,3).forEach(x=>h.push('<div class="qc-row"><span class="tag">'+esc(x.name)+'</span><span class="m">'+x.lines+' 句 / '+x.chars+' 字</span></div>'));
  h.push('<div class="qc-h">世界观</div>');
  h.push('<div class="qc-row"><span class="tag">时代</span>'+esc(w.era||'未锁定')+'</div>');
  h.push('<div class="qc-row"><span class="tag">覆盖</span>'+esc((w.coverage||[]).join('、')||'无')+'</div>');
  Object.keys(w.facts||{}).forEach(k=>{
    let v=w.facts[k]; if(k==='覆盖') return;
    if(v && typeof v==='object' && !Array.isArray(v)){
      v=Object.keys(v).map(kk=>kk+'：'+(Array.isArray(v[kk])?v[kk].join('/'):v[kk])).join('；');
    } else if(Array.isArray(v)){ v=v.join('、'); }
    h.push('<div class="qc-row"><span class="m">'+esc(k)+'：</span>'+esc(v)+'</div>');
  });
  h.push('<div class="qc-h">问题 '+c.counts.error+' 错 / '+c.counts.warn+' 警 / '+c.counts.info+' 提示</div>');
  (c.issues||[]).slice(0,40).forEach(x=>{
    h.push('<div class="qc-issue '+x.level+'" data-line="'+x.line+'"><span class="ln">'+(x.line?('L'+x.line):'全局')+'</span>'+
      '<span class="tag '+x.level+'">'+esc(x.cat)+'</span>'+esc(x.msg)+
      (x.fix?'<div class="m">→ '+esc(x.fix)+'</div>':'')+'</div>');
  });
  q.innerHTML=h.join('');
  q.querySelectorAll('.qc-issue').forEach(x=>x.onclick=()=>swGoto(parseInt(x.dataset.line||'0')));
}

function swGoto(line){
  if(!line) return;
  const ta=document.getElementById('swEditor'); if(!ta) return;
  const lines=ta.value.split('\n');
  let pos=0;
  for(let i=0;i<Math.min(line-1,lines.length);i++) pos+=lines[i].length+1;
  ta.focus(); ta.setSelectionRange(pos,pos+Math.max(1,(lines[line-1]||'').length));
  const lh=parseFloat(getComputedStyle(ta).lineHeight)||20;
  ta.scrollTop=Math.max(0,(line-3)*lh);
  swStatus('定位到第 '+line+' 行');
}

async function swSave(){
  if(!SW.ep) return;
  swStatus('保存中…');
  try{
    const r=await fetch('/api/script_save',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,ep:SW.ep,doc:SW.doc,text:document.getElementById('swEditor').value,
        note:(document.getElementById('swNote')?.value||'').trim()||'工作台保存'})});
    const rj=await r.json();
    if(!r.ok || rj.error) throw new Error(rj.error||'保存失败');
    SW.dirty=false; SW.qc=rj.qc; if(rj.history) SW.hist=rj.history;
    const noteEl=document.getElementById('swNote'); if(noteEl) noteEl.value='';
    swStatus('已保存 · '+(rj.save&&rj.save.at||'')+(rj.save&&rj.save.backup?(' · 旧稿 '+rj.save.backup):''));
    swRenderQc(); toast('剧本已保存');
  }catch(e){ swStatus('保存失败：'+e.message); toast('保存失败'); }
}

async function swQcNow(){
  if(!SW.ep) return;
  swStatus('质检中…');
  try{
    const r=await fetch('/api/script_qc',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,ep:SW.ep,doc:SW.doc,text:document.getElementById('swEditor').value})});
    const rj=await r.json();
    if(!r.ok || rj.error) throw new Error(rj.error||'质检失败');
    SW.qc=rj.qc; swTab('qc'); swStatus('质检完成：'+rj.qc.score+' 分 '+rj.qc.grade);
  }catch(e){ swStatus('质检失败：'+e.message); }
}

async function swPolish(){
  if(!SW.ep) return;
  swStatus('生成润色建议…');
  try{
    const r=await fetch('/api/script_polish',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,ep:SW.ep,doc:SW.doc,text:document.getElementById('swEditor').value})});
    const rj=await r.json();
    if(!r.ok || rj.error) throw new Error(rj.error||'生成失败');
    SW.sugs=rj.suggestions||[]; swTab('polish');
    swStatus('润色建议：'+rj.mechanical+' 条可应用 · '+rj.hints+' 条提示');
  }catch(e){ swStatus('润色失败：'+e.message); }
}

function swRenderPolish(){
  const q=document.getElementById('swQc'); if(!q) return;
  const rows=SW.sugs||[];
  if(!rows.length){ q.innerHTML='<div class="sw-empty">这版没有触发机械润色规则：台词已短句化、句末标点齐全。可继续人工改语义。</div>'; return; }
  const h=['<div class="qc-h">润色建议 · 勾选后应用</div>'];
  rows.forEach((s,i)=>{
    h.push('<div class="sug"><div class="hd">'+
      (s.kind==='mechanical'?'<input type="checkbox" class="sugck" data-i="'+i+'" checked>':'<span class="tag">提示</span>')+
      '<b>'+esc(s.sub)+'</b><span class="m">L'+s.line+'</span></div>'+
      '<div class="bd"><span class="b">'+esc(s.before)+'</span>'+
      (s.after?'<span class="a">'+esc(s.after)+'</span>':'')+
      '<span class="note">'+esc(s.reason)+'</span></div></div>');
  });
  h.push('<div class="sw-polbar"><button class="btn" id="swApply">应用勾选</button> '+
    '<button class="btn" id="swApplyAll">全选可应用</button> <span class="m" style="font-size:10.5px;color:var(--dim)">提示项不改文，只给方向</span></div>');
  q.innerHTML=h.join('');
  document.getElementById('swApplyAll').onclick=()=>{ q.querySelectorAll('.sugck').forEach(c=>c.checked=true); };
  document.getElementById('swApply').onclick=()=>swApply();
}

async function swApply(){
  const q=document.getElementById('swQc');
  const edits=[];
  q.querySelectorAll('.sugck:checked').forEach(c=>{
    const s=SW.sugs[parseInt(c.dataset.i,10)];
    if(s&&s.kind==='mechanical') edits.push({line:s.line,before:s.before,after:s.after,id:s.id});
  });
  if(!edits.length) return toast('没有勾选可应用的建议');
  swStatus('应用 '+edits.length+' 条…');
  try{
    const r=await fetch('/api/script_apply',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,ep:SW.ep,text:document.getElementById('swEditor').value,edits:edits})});
    const rj=await r.json();
    if(!r.ok || rj.error) throw new Error(rj.error||'应用失败');
    const ta=document.getElementById('swEditor'); ta.value=rj.text; SW.text=rj.text; SW.dirty=true;
    const failed=(rj.failed||[]).length;
    swStatus('已应用 '+rj.applied+' 条'+(failed?('，'+failed+' 条跳过'):'')+'；记得保存');
    await swQcNow(); await swPolish(); swTab('polish');
    toast('已应用 '+rj.applied+' 条');
  }catch(e){ swStatus('应用失败：'+e.message); }
}

async function swLoadHistory(){
  if(!SW.ep) return;
  const q=document.getElementById('swQc'); if(!q) return;
  q.innerHTML='<div class="sw-empty">读历史…</div>';
  try{
    const r=await j('/api/script_history?p='+encodeURIComponent(P)+'&ep='+encodeURIComponent(SW.ep)+'&doc='+encodeURIComponent(SW.doc));
    SW.hist=r.history||[]; swRenderHistory();
  }catch(e){ q.textContent='读取失败：'+e.message; }
}

function swRenderHistory(){
  const q=document.getElementById('swQc'); if(!q) return;
  const rows=SW.hist||[];
  if(!rows.length){ q.innerHTML='<div class="sw-empty">这个文档还没有历史版本。</div>'; return; }
  q.innerHTML='<div class="qc-h">历史版本 · '+esc(SW.doc)+'</div>'+
    rows.map(x=>'<div class="qc-row" style="display:flex;gap:6px;align-items:center">'+
      '<span style="flex:1">'+esc(x.at)+' <span class="m">'+x.bytes+'B</span></span>'+
      '<button class="btn" data-rf="'+esc(x.file)+'">恢复</button></div>').join('');
  q.querySelectorAll('[data-rf]').forEach(b=>b.onclick=async()=>{
    if(!confirm('恢复会先把当前稿备份，再覆盖为这个历史版本。继续？')) return;
    try{
      const r=await fetch('/api/script_restore',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({p:P,ep:SW.ep,doc:SW.doc,file:b.dataset.rf})});
      const rj=await r.json();
      if(!r.ok||rj.error) throw new Error(rj.error||'恢复失败');
      document.getElementById('swEditor').value=rj.text; SW.text=rj.text; SW.qc=rj.qc; SW.dirty=false;
      if(rj.history) SW.hist=rj.history;
      swStatus('已恢复 '+b.dataset.rf); swRenderQc(); swTab('qc'); toast('已恢复历史版本');
    }catch(e){ toast('恢复失败'); }
  });
}

async function swOverview(){
  const q=document.getElementById('swQc'); if(!q) return;
  q.innerHTML='<div class="sw-empty">全剧质检中…</div>'; swStatus('全剧质检中…');
  try{
    const r=await j('/api/script_overview?p='+encodeURIComponent(P));
    SW.overview=r; swTab('overview');
    swStatus('全剧质检：均分 '+r.score+' · '+r.eps.length+' 集');
  }catch(e){ q.textContent='全剧质检失败：'+e.message; }
}

function swRenderOverview(){
  const q=document.getElementById('swQc'); if(!q) return;
  const o=SW.overview;
  if(!o){ q.innerHTML='<div class="sw-empty">点上方「全剧质检」生成。</div>'; return; }
  const s=o.summary||{};
  const h=['<div class="qc-h">全剧均分 '+o.score+'</div><div class="sw-grid">'+
    swStatBox(o.eps.length,'集')+swStatBox(s.A||0,'A')+swStatBox(s.B||0,'B')+swStatBox(s.C||0,'C')+swStatBox(s.D||0,'D')+'</div>'+
    '<div class="qc-row"><span class="tag warn">'+(s.warns||0)+' 警</span><span class="tag err">'+(s.errors||0)+' 错</span></div>'];
  (o.eps||[]).forEach(r=>{
    h.push('<div class="ovrow" data-ep="'+esc(r.ep)+'" data-doc="'+esc(r.doc)+'">'+
      '<b>'+esc(r.ep)+'</b><span>'+esc(r.title)+' <span class="m">'+r.beats+'类/'+r.density.toFixed(1)+'</span></span>'+
      '<span class="sc">'+r.score+'</span><span class="gd">'+esc(r.grade)+'</span></div>');
  });
  q.innerHTML=h.join('');
  q.querySelectorAll('.ovrow').forEach(x=>x.onclick=()=>{
    if(SW.dirty && !confirm('当前有未保存修改，切集会丢掉吗？')) return;
    swLoad(x.dataset.ep, x.dataset.doc);
  });
}

window.addEventListener('keydown',e=>{
  if((e.ctrlKey||e.metaKey)&&e.key==='s'&&document.getElementById('swEditor')&&document.getElementById('modal').style.display==='flex'){
    e.preventDefault(); swSave();
  }
});

function openAssetsPage(){
  mBox().classList.add('lib-wide');
  openModal('资产库','<div id="aWrap"><div class="muted">载入…</div></div>');
  j('/api/assets?p='+encodeURIComponent(P)).then(r=>{
    const list=r.assets||[];
    const wrap=document.getElementById('aWrap'); wrap.innerHTML='';
    if(!list.length){ wrap.appendChild(el('div','muted','这个项目还没有资产')); return; }
    let n=0;
    ['人物','场景','道具'].forEach(kind=>{
      const items=list.filter(a=>a.kind===kind);
      if(!items.length) return; n+=items.length;
      const g=el('div','agroup'); g.appendChild(el('h3','',kind+' · '+items.length));
      const grid=el('div','agrid');
      items.forEach(a=>{
        const c=el('div','acard');
        const im=document.createElement('img'); im.src=a.url; im.alt=a.name; c.appendChild(im);
        c.appendChild(el('div','nm',a.name));
        const mt=el('div','mt');
        mt.appendChild(el('span','',a.version||'—'));
        mt.appendChild(el('span','',(a.used||0)+' 镜'));
        c.appendChild(mt);
        c.onclick=()=>openAssetDetail(a.kind,a.name);
        grid.appendChild(c);
      });
      g.appendChild(grid); wrap.appendChild(g);
    });
    if(n) document.getElementById('mTitle').textContent='资产库 · '+n+' 项';
  }).catch(e=>{ const w=document.getElementById('aWrap'); if(w) w.textContent='读取失败'; });
}

function openAssetDetail(kind,name){
  openModal('资产 · '+name,'<div class="muted">载入…</div>');
  j('/api/asset?p='+encodeURIComponent(P)+'&kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name)).then(a=>{
    const refs=a.refs||[], hist=a.history||[];
    const html='<div class="adet"><div><img src="'+a.url+'" alt="">'+
      '<div class="kv" style="margin-top:10px">版本 '+esc(a.version||'—')+'<br>sha1 '+esc(a.sha1||'—')+'<br>被用 '+refs.length+' 镜</div></div>'+
      '<div><div class="kv">版本历史</div><div class="refs">'+
      (hist.length?hist.map(h=>esc(h.v)+' · '+esc(h.at||'')+' · '+esc(h.sha1||'')).join('<br>'):'无')+
      '</div><div class="kv" style="margin-top:14px">引用镜头</div><div class="refs">'+
      (refs.length?refs.map(x=>esc(x.ep+' '+String(x.shot||''))+(x.refs==='frame'?'（画面描述命中）':'')).join('<br>'):'还没有镜头用到它')+
      '</div><div class="kv" style="margin-top:14px">造型 / 生效剧集</div><div id="lookList" class="refs">载入…</div></div></div>'+
      '<div style="margin-top:14px"><button class="btn" id="assetBack">← 返回资产库</button></div>';
    document.getElementById('mBody').innerHTML=html;
    const bb=document.getElementById('assetBack'); if(bb) bb.onclick=()=>openAssetsPage();
    j('/api/looks?p='+encodeURIComponent(P)+'&kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name)).then(L=>{
      const box=document.getElementById('lookList'); if(!box) return;
      box.innerHTML=''; const looks=L.looks||[];
      if(!looks.length){ box.appendChild(el('div','muted','这条资产还没有造型条目（可先跑 assets_extract.py）')); return; }
      looks.forEach(lk=>{
        const row=el('div',''); row.style.cssText='display:flex;gap:6px;align-items:center;margin:4px 0';
        const nm=el('span','',(lk.id||lk.name)+(lk.exists?'':' ⚠缺图')); nm.style.cssText='width:110px;flex:none';
        const eps=document.createElement('input'); eps.value=(lk.eps||[]).join(','); eps.placeholder='如 E05 或 E03-E06 或 *';
        eps.style.cssText='width:120px;flex:none;background:#fff;border:1px solid #d5d5d5;border-radius:6px;padding:4px 6px';
        const ds=document.createElement('input'); ds.value=lk.desc||''; ds.placeholder='这一套的服装/陈设描述';
        ds.style.cssText='flex:1;min-width:180px;background:#fff;border:1px solid #d5d5d5;border-radius:6px;padding:4px 6px';
        const b=document.createElement('button'); b.className='btn'; b.textContent='存';
        b.onclick=async()=>{
          try{
            const r=await fetch('/api/asset_look',{method:'POST',headers:{'Content-Type':'application/json'},
              body:JSON.stringify({p:P,kind:kind,name:name,look:lk.id,eps:eps.value,desc:ds.value})});
            const rj=await r.json();
            if(rj&&rj.ok){ b.textContent='已存'; setTimeout(()=>b.textContent='存',1200); }
            else alert(rj.error||'保存失败');
          }catch(e){ alert('保存失败'); }
        };
        row.append(nm,eps,ds,b); box.appendChild(row);
      });
      box.appendChild(el('div','muted','区间支持 * / E05 / E03-E06；同集多个造型时以镜头里 looks 的指定优先。'));
    }).catch(()=>{});
  }).catch(e=>{ document.getElementById('mBody').textContent='读取失败'; });
}

/* ---------- 右栏：可拖宽 / 可收起 / 本集剧本 ---------- */
const RAIL_MIN = 230, RAIL_MAX = 720, RAIL_DEF = 300;

function railSetW(v, save){
  const w = Math.round(Math.max(RAIL_MIN, Math.min(RAIL_MAX, v)));
  document.documentElement.style.setProperty('--railw', w + 'px');
  if(save) localStorage.setItem('railw', String(w));
  return w;
}
function railFold(on, silent){
  document.querySelector('.shell').classList.toggle('railoff', !!on);
  const b = document.getElementById('railOpen');
  if(b) b.style.display = on ? '' : 'none';
  if(!silent) localStorage.setItem('railoff', on ? '1' : '0');
}
function railOpenPanel(){ railFold(false); }

(function railInit(){
  const w = parseInt(localStorage.getItem('railw') || '', 10);
  if(w) railSetW(w + (w < RAIL_MIN ? RAIL_MIN - w : 0), false);
  if(localStorage.getItem('railoff') === '1') railFold(true, true);

  const grip = document.getElementById('railGrip');
  let drag = false, lastW = RAIL_DEF;
  grip.addEventListener('pointerdown', e=>{
    if(document.querySelector('.shell').classList.contains('railoff')) return;
    drag = true; lastW = document.documentElement.style.getPropertyValue('--railw') || RAIL_DEF;
    try{ grip.setPointerCapture(e.pointerId); }catch(_){}
    document.body.style.userSelect = 'none'; e.preventDefault();
  });
  grip.addEventListener('pointermove', e=>{
    if(!drag) return;
    const w = window.innerWidth - e.clientX - 6;
    railSetW(w, false);
  });
  const end = ()=>{
    if(!drag) return;
    drag = false; document.body.style.userSelect = '';
    const cur = parseFloat(document.documentElement.style.getPropertyValue('--railw')) || RAIL_DEF;
    localStorage.setItem('railw', String(Math.round(cur)));
  };
  grip.addEventListener('pointerup', end);
  grip.addEventListener('pointercancel', end);
  grip.addEventListener('dblclick', ()=>{ railSetW(RAIL_DEF, true); toast('右栏宽度已复位'); });

  document.getElementById('railFold').onclick = ()=> railFold(true);
  document.getElementById('railOpen').onclick = ()=>{ railOpenPanel(); };
  const sb = document.getElementById('scriptBtn');
  if(sb) sb.onclick = ()=> openEpScript(EP);
  document.getElementById('scriptClose').onclick = ()=>{ document.getElementById('scriptCard').style.display='none'; };
  document.getElementById('scriptReflow').onclick = ()=> loadEpScript(EP);
})();

async function openEpScript(ep){
  ep = ep || EP;
  if(!ep) return toast('先选一集');
  const card = document.getElementById('scriptCard');
  if(card.style.display === 'none'){ card.style.display=''; }else{ toast('剧本已在右栏'); }
  railOpenPanel();
  await loadEpScript(ep);
}

async function loadEpScript(ep){
  ep = ep || EP;
  const card = document.getElementById('scriptCard');
  const body = document.getElementById('scriptBody');
  const meta = document.getElementById('scriptMeta');
  card.style.display = '';
  document.getElementById('scriptEp').textContent = 'EP' + ep.slice(1);
  body.textContent = '载入…'; meta.textContent = '';
  try{
    const d = await j('/api/script?p='+encodeURIComponent(P)+'&ep='+ep+
                      '&doc='+encodeURIComponent('合集')+'&ep_only=1');
    renderScript(d.text || '');
    const shots = (DATA && DATA.ep === ep && DATA.shots) || [];
    meta.textContent = (d.text ? d.text.split('\n').filter(x=>x.trim()).length : 0) + ' 行'
      + ' · ' + (d.text ? d.text.match(/^##\s/mg)?.length || 0 : 0) + ' 场'
      + (shots.length ? ' · 镜头表 ' + shots.length + ' 镜' : '');
  }catch(e){
    body.textContent = '读不到这一集的剧本：' + e.message;
  }
}

/* 剧本排版：分场标题、台词（谁：说什么）、[画面文字]/音效这类标注、动作行分开上色 */
function renderScript(text){
  const body = document.getElementById('scriptBody');
  body.innerHTML = '';
  const lines = String(text || '').replace(/\r/g, '').split('\n');
  let pending = null;
  lines.forEach(raw=>{
    const line = raw.trim();
    if(!line) return;
    if(/^#+\s*/.test(line)){                     // 分场：## EP005-SC001 内 · 顾宅花园 · 午后
      const txt2 = line.replace(/^#+\s*/, '');
      const isTitle = /^EP\d{3}\b(?!-)/.test(txt2);   // 集标题：# EP001 拿杯咖啡
      body.appendChild(isTitle ? el('div','ttl',txt2) : el('span','sc',txt2)); return;
    }
    if(/^[\[［]/.test(line)){                    // [画面文字] / [VO] 这类标注
      body.appendChild(el('div','note', line)); return;
    }
    const m = line.match(/^([\u4e00-\u9fa5A-Za-z·]{2,8})(?:[（(][^）)]*[）)])?[：:]\s*(.*)$/);
    if(m && m[2]){
      const d = el('div','dl');
      d.appendChild(el('b','', m[1] + '：'));
      d.appendChild(document.createTextNode(m[2]));
      body.appendChild(d); return;
    }
    body.appendChild(el('div','act', line));
  });
  if(!body.childElementCount) body.textContent = '（这一集没有剧本正文）';
  body.scrollTop = 0;
}

/* ---------- 全剧一键 ---------- */
async function actAll(op){
  if(!P) return toast('还没选项目');
  const t = (OV && OV.totals) || {};
  const msg = op==='frames_all'
    ? `给全剧 ${t.shots||''} 个镜头补齐首帧（已有跳过，缺表的集先自动建首帧表）。开始？`
    : `全剧逐集直出${op==='direct_all_final'?'正式':'预览'}，共 ${t.eps_episodes||''} 集，已有的不重跑。开始？`;
  if(!confirm(msg)) return;
  await act(op, 'ALL', null, false);
}
document.getElementById('allFrames').onclick=()=>actAll('frames_all');
document.getElementById('allPrev').onclick=()=>actAll('direct_all_preview');
document.getElementById('allFin').onclick=()=>actAll('direct_all_final');

document.getElementById('stop').onclick=()=>act('stop');
document.getElementById('refresh').onclick=()=>loadAll();
document.getElementById('comfyBtn').onclick=()=>window.open('http://127.0.0.1:8188','_blank');
document.getElementById('recBtn').onclick=()=>{
  const r = (OV&&OV.recipes)||{};
  openModal('配方', Object.entries(r).map(([k,v])=>{
    return '<div class="card" style="margin-bottom:10px"><h3>'+v.label+' <span class="pill">'+k+'</span></h3>'+
      '<div class="muted">'+v.steps+' 步 · '+v.width+'×'+v.height+' · '+v.sampler+' / '+((v.pi_flow)? 'pi-Flow '+v.pi_flow.max_raw_t : (v.sched||'—'))+'<br>'+ (v.note||'') +'</div></div>';
  }).join(''));
};

(async function(){
  await loadProjects();
  await loadAll();
  setInterval(async ()=>{ if(document.getElementById('modal').style.display!=='flex') await loadAll(); }, 8000);
  setInterval(loadComfy, 5000);
})();
