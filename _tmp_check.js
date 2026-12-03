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
    row.onclick = () => {
      if(p.id === P) return;
      clearBoard('切换中…');                 // 先清上一个项目的镜头，避免残留
      P = p.id; history.replaceState(null,'','?p='+encodeURIComponent(P));
      loadProjects(); loadAll();
    };
    row.appendChild(el('div','pt', p.title || p.id));
    const s = el('div','ps');
    s.appendChild(el('span','', p.alias || p.id));
    s.appendChild(el('span','', (p.format && p.format.episodes ? p.format.episodes+' 集' : '')));
    row.appendChild(s);
    box.appendChild(row);
  });
  if(!ps.length) box.appendChild(el('div','muted','还没有项目，点右上「＋ 新建」建一个'));
}

/* ---------- 新建项目 ---------- */
function openProjectNew(){
  openModal('新建项目',
    '<div class="lockbox">'+
      '<div class="two"><div><label>剧名（必填）</label><input id="npTitle" placeholder="例：青云台"></div>'+
      '<div><label>目录名（留空自动，英文小写）</label><input id="npId" placeholder="project3"></div></div>'+
      '<div class="two"><div><label>题材</label><input id="npGenre" placeholder="古装逆袭 · 身份反转"></div>'+
      '<div><label>计划集数</label><input id="npEps" type="number" min="0" value="30"></div></div>'+
      '<div class="two"><div><label>时代</label><select id="npMode">'+
        '<option value="period">古装 / 架空 / 年代</option>'+
        '<option value="modern">当代 / 都市</option></select></div>'+
      '<div><label>时代锚（逐镜拼进提示词的那一句）</label><input id="npAnchor" placeholder="留空用默认"></div></div>'+
      '<div class="muted" style="font-size:11px;line-height:1.7">'+
        '会建好 剧本 / 项目设定 / 资产 / 镜头 / 产出 目录，写一份世界锁定（精简档）和视觉设定骨架'+
        '（1 人物 · 1 造型 · 1 地点，进资产库可直接出图验证链路），建完自动切到新项目。'+
      '</div>'+
    '</div>'+
    '<div class="vbar"><button id="npGo" class="on">创建</button><span class="muted" id="npMsg"></span></div>');
  mBox().style.maxWidth = '700px';
  document.getElementById('npGo').onclick = submitProjectNew;
  document.getElementById('npTitle').focus();
}
async function submitProjectNew(){
  const msg = document.getElementById('npMsg');
  const go = document.getElementById('npGo');
  const body = {
    title: document.getElementById('npTitle').value.trim(),
    id: document.getElementById('npId').value.trim(),
    genre: document.getElementById('npGenre').value.trim(),
    episodes: parseInt(document.getElementById('npEps').value || '0', 10) || 0,
    mode: document.getElementById('npMode').value,
    anchor_zh: document.getElementById('npAnchor').value.trim()
  };
  if(!body.title){ msg.textContent='剧名不能为空'; return; }
  go.disabled = true; msg.textContent = '创建中…';
  let d = null;
  try{ d = await sayJSON('/api/project_new', body); }catch(e){ d = null; }
  if(!d || !d.ok){
    go.disabled = false; msg.textContent = (d && d.error) || '创建失败'; return;
  }
  closeModal();
  toast('已创建「'+(d.project.title||d.project.id)+'」');
  const nid = d.project.id;
  history.replaceState(null, '', '?p=' + encodeURIComponent(nid));
  clearBoard('切换中…');
  P = nid; await loadProjects(); await loadAll();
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
  const lvl = (L.lock_level || 'lite');
  const lvlName = lvl==='full' ? '全量' : (lvl==='standard' ? '标准' : '精简');
  const head = '【时代】'+((L.anchor_zh || L.era || '—'))+'。';
  box.textContent = '世界锁定 · '+(L.anchor_zh || L.era || '—')+' · 锁定强度 '+lvlName+'（逐镜 '+
                  head.length+' 字）· 禁用 '+(L.ban_zh||[]).length+' 项只做剧本标红 · 服装锁定 '+war+' 人';
}
function lockLines(list){ return (list||[]).join('\n'); }
async function openLockEditor(){
  let r;
  try{ r = await j('/api/lock?p='+encodeURIComponent(P)); }catch(e){ toast('读取失败'); return; }
  if(!r.lock){ toast(r.error||'这个项目没有世界锁定'); return; }
  LOCK = r.lock; const L = LOCK;
  openModal('世界锁定 · '+P,
    '<div class="lockbox">'+
      '<div class="two"><div><label>时代锚（中文，逐镜拼进提示词的那一句）</label><input id="lkAnchor"></div>'+
      '<div><label>锁定强度</label><select id="lkLevel">'+
        '<option value="lite">精简 · 只带时代锚（推荐）</option>'+
        '<option value="standard">标准 · 加前 3 条器物锚</option>'+
        '<option value="full">全量 · 旧口径（含禁用清单，返修用）</option>'+
      '</select></div></div>'+
      '<div class="two"><div><label>时代（完整中文字段，面板展示/存档用）</label><input id="lkEra"></div>'+
      '<div><label>英文时代锚（视频提示词用）</label><input id="lkEraEn"></div></div>'+
      '<div><label>色调与画风（只拼一次，放提示词末尾）</label><input id="lkTone"></div>'+
      '<div><label>必须出现（一行一条）</label><textarea id="lkMust" rows="4"></textarea></div>'+
      '<div><label>严禁出现（一行一条）</label><textarea id="lkBan" rows="6"></textarea></div>'+
      '<div><label>人物服装锁定（一行一人，写成「角色：服装」；留空即不锁定该角色）</label>'+
        '<textarea id="lkWar" rows="9"></textarea></div>'+
      '<div class="muted" style="font-size:11px;line-height:1.7">'+
        '只有「时代锚」这一句会逐镜拼在首帧提示词最前面；禁用清单只用于剧本标红，不进画面提示词'+
        '（正向提示词里写“严禁出现手机”等于把“手机”这个概念喂给模型）。'+
        '保存会重写 项目设定\\世界锁定.json，旧版自动备份到 项目设定\\历史\\。'+
        '注意：镜头指纹按该文件的修改时间判定，一保存全剧镜头都会标成“过期”，下次直出会整集重渲。'+
      '</div>'+
    '</div>'+
    '<div class="vbar"><button id="lkSave" class="on">保存</button>'+
      '<button id="lkReload">还原成当前文件</button>'+
      '<span class="muted" id="lkMsg"></span></div>');
  mBox().style.maxWidth = '760px';
  document.getElementById('lkAnchor').value = L.anchor_zh || L.era || '';
  document.getElementById('lkLevel').value = L.lock_level || 'lite';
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
  L.anchor_zh = document.getElementById('lkAnchor').value.trim();
  L.lock_level = document.getElementById('lkLevel').value;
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
  const myP = P;                                   // 本次请求属于哪个项目
  let ov;
  try{ ov = await j('/api/overview?p='+encodeURIComponent(P)); }catch(e){ return; }
  if(myP !== P) return;                            // 期间已切走，丢弃这次结果
  OV = ov;
  try{ JOB = await j('/api/jobs?p='+encodeURIComponent(P)); }catch(e){ JOB = null; }
  if(myP !== P) return;
  loadStitch();
  const pr = OV.project || {};
  document.getElementById('pTitle').textContent = pr.title || P;
  const meta = document.getElementById('pMeta'); meta.innerHTML='';
  [pr.alias, pr.genre, (pr.format? pr.format.aspect+' · '+pr.format.fps+'fps':''), pr.stage].forEach(x=>{ if(x) meta.appendChild(el('span','',x)); });
  loadLockSum();

  renderStats(); renderAllBar(); renderStepper(); renderEpList(); renderRun(); loadLog(); loadComfy();
  if(EP) await loadEp(EP); else {
    const first = (OV.episodes||[])[0];
    if(first) await loadEp(first.ep);
    else clearBoard('这个项目还没有分镜表：镜头/首帧表_E01.json 的 shots 是空的。先导入分镜表，这里才会有镜头。');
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
  let ep = nm.split('_')[0];
  const mm = ep.match(/^EP0*(\d+)$/i);          // EP001 -> E01
  if(mm) ep = 'E'+String(+mm[1]).padStart(2,'0');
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
  const ai = OV.assets_img||{};
  const ok = {
    script: !!e.script,
    assets: (ai['人物']||0)>0 && (ai['场景']||0)>0,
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
    assets: `人物 ${a['人物']||0} · 造型 ${a['造型']||0} · 场景 ${a['场景']||0}`+(((ai['人物']||0)+(ai['场景']||0))===0?'（未出图）':''),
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
let EPSEQ = 0;                       // 每次装载镜头递增，用于丢弃过期响应
function clearBoard(msg){            // 把镜头板恢复成“没有集”的空态
  EPSEQ++; EP = null; DATA = null; film_url = null;
  const box = document.getElementById('shots'); if(box) box.innerHTML = '';
  const bt  = document.getElementById('bTitle'); if(bt) bt.textContent = '镜头';
  const bsb = document.getElementById('bSub');   if(bsb) bsb.textContent = '';
  const bacts = document.getElementById('boardActs'); if(bacts) bacts.innerHTML = '';
  const pc  = document.getElementById('paceTag'); if(pc) pc.textContent = '节奏 …';
  const elList = document.getElementById('epList'); if(elList) elList.innerHTML = '';
  const ec  = document.getElementById('epcount'); if(ec) ec.textContent = '— 集';
  if(msg && box) box.appendChild(el('div','muted',msg));
}

async function loadEp(ep){
  const seq = ++EPSEQ, myP = P;
  EP = ep;
  let d;
  try{ d = await j(`/api/ep?p=${encodeURIComponent(P)}&ep=${ep}`); }
  catch(e){
    if(seq === EPSEQ) clearBoard('EP'+ep.slice(1)+' 读不到镜头数据：'+(e&&e.message? e.message : '接口报错'));
    return;
  }
  if(seq !== EPSEQ || myP !== P) return;      // 已切集或已切项目，丢弃这次结果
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
    // lint 前移：整集先校验一次，有问题一次问清，别在循环里逐镜弹
    let force = false;
    try{
      const pf = await j('/api/preflight?p='+encodeURIComponent(P)+'&ep='+encodeURIComponent(EP));
      if(pf && pf.ok === false){
        const bad=(pf.blocks||[]).slice(0,6).map(b=>'· '+b.shot+' → '+b.name).join('\n');
        const more=(pf.blocks||[]).length>6?('\n…共 '+pf.blocks.length+' 处'):'';
        if(!confirm('这一集有资产解析不了，出图会错：\n\n'+bad+more+'\n\n仍要全部强行出图吗？')) return;
        force = true;
      }
    }catch(e){}
    bf.disabled = true; let queued=0;
    for(const s of miss){
      bf.textContent = '提交 '+(queued+1)+'/'+miss.length+'…';
      try{
        const r = await fetch('/api/frame',{method:'POST',headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:EP, shot:s.name, auto:true, force:force})});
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
  [['拼预览','stitch_preview'],['拼成片','stitch_final']].forEach(([t,op])=>{
    const b = el('button','btn',t);
    b.title = (op==='stitch_preview'?'把本集已出的预览逐镜视频':'把本集已出的正式逐镜视频')
      +'拼成一集（不重出片，重拼会覆盖同名成片），好了点“看片”';
    b.onclick = ()=>stitchAct(op, EP);
    acts.appendChild(b);
  });
  if(d.film){
    const b = el('button','btn','看片'); b.onclick=()=>videoModal('EP'+ep.slice(1)+' 成片', d.film);
    acts.appendChild(b);
  }
  /* 本集已拼了什么、多长：读拼合时落下的 E01_预览.json / E01_正式.json */
  const si = ((STITCH && STITCH.eps) || []).find(x => x.ep === ep);
  if(si && (si.preview || si.final)){
    const bits = [];
    if(si.preview) bits.push('预览 ' + (si.preview_meta && si.preview_meta.seconds ? si.preview_meta.seconds.toFixed(1) : si.preview_sec) + 's');
    if(si.final)   bits.push('成片 ' + (si.final_meta && si.final_meta.seconds ? si.final_meta.seconds.toFixed(1) : si.final_sec) + 's');
    const tag = el('span','sub','已拼 · ' + bits.join(' · '));
    tag.style.marginLeft = '8px';
    tag.title = '拼合记录：' + (si.final_meta && si.final_meta.created ? si.final_meta.created : (si.preview_meta && si.preview_meta.created ? si.preview_meta.created : ''));
    acts.appendChild(tag);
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
    const _rf=(s.refs||[]), _lk=(s.looks||{});
    if(_rf.length || Object.keys(_lk).length){
      const rw=el('div','','参考：'+_rf.join(' · ')+(Object.keys(_lk).length?'　造型：'+Object.values(_lk).join(' · '):''));
      rw.style.cssText='font-size:10.5px;color:var(--dim);margin-top:3px;line-height:1.6;word-break:break-all';
      rw.title=(s.anchors||[]).length?'落点：'+s.anchors.join(' / ')+'\n连续：'+(s.continuity_en||''):'';
      body.appendChild(rw);
    }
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
  const ep = EP;                       // 全局集号是 E01，别从镜头名 EP001 反推（首帧表/产出按 E01 命名）
  Promise.all([
    j('/api/shot?p='+encodeURIComponent(P)+'&ep='+ep+'&shot='+encodeURIComponent(s0.name)),
    j('/api/assets?p='+encodeURIComponent(P))
  ]).then(([sd, ar])=>{
    const s = sd.shot || s0;
    EDIT_REFS = (s.refs||[]).slice();
    const list = ar.assets||[];
    const refHtml = ['人物','造型','场景','道具'].map(kind=>{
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
        const mk=(fc)=>fetch('/api/frame', {method:'POST', headers:{'Content-Type':'application/json'},
          body: JSON.stringify({p:P, ep:ep, shot:s.name, prompt:document.getElementById('eFrame').value,
                                seed: Math.floor(Math.random()*1e9), force:fc})});
        let r = await mk(false);
        let d = await r.json();
        if(r.status===409 && d.preflight){
          const bad=(d.preflight.blocks||[]).map(b=>'· '+b.shot+' → '+b.name+'：'+b.why).join('\n');
          if(!confirm('这一镜的资产解析不了，出了大概率是错的：\n\n'+bad+'\n\n仍要强行出图吗？')){
            genMsg.textContent='已拦下：先去资产库补，或改 refs 写法'; btn.disabled=false; return;
          }
          r = await mk(true); d = await r.json();
        }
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
function opName(op){ return {preview:'预览', final:'正式', hero:'精修', multi:'多角色', link:'衔接', vo:'配音', qc:'质检', pack:'交付', burn:'烧字幕', fit:'台词校准', episode:'整集预览', episode_final:'整集正式', direct_preview:'一键直出预览', direct_final:'一键直出正式', frames_all:'全剧首帧', direct_all_preview:'全剧直出预览', direct_all_final:'全剧直出正式', stitch_preview:'预览拼合', stitch_final:'成片拼合', clear_preview:'清空预览', clear_final:'清空正式', stamp:'盖指纹', stop:'停止'}[op] || op; }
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
  const b=document.querySelector('#modal .box'); if(b){ b.classList.remove('lib-wide'); b.classList.remove('sw-wide'); b.classList.remove('sys-wide'); b.style.maxWidth=''; } }
document.getElementById('modal').onclick=(e)=>{ if(e.target.id==='modal') closeModal(); };

/* ---------- 系统信息：电脑 / ComfyUI / 图像 / 视频档位 / 配音 / 依赖模型 ---------- */
function sysEsc(s){
  return String(s==null?'':s).replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]));
}
function sysKv(pairs, extra){
  return '<div class="sys-kv'+(extra?' '+extra:'')+'">'+pairs.map(p=>{
    const kv = p[1];
    const v = (kv==null||kv==='') ? '<span class="muted">—</span>' : kv;
    return '<div class="k">'+sysEsc(p[0])+'</div><div class="v">'+v+'</div>';
  }).join('')+'</div>';
}
function sysBar(pct, hot){
  const w = Math.max(2, Math.min(100, Math.round(pct)));
  return '<div class="sys-bar'+(hot?' hot':'')+'"><i style="width:'+w+'%"></i></div>';
}
function sysVideoTable(list){
  const head='<tr><th>方案</th><th>画幅</th><th>步</th><th>模式</th><th>主模型</th><th>估时/镜</th><th>验证</th></tr>';
  return '<table class="sys-tbl">'+head+list.map(s=>{
    const ok = s.verified ? '<span class="sys-ok">已实测</span>' : '<span class="sys-warn">未整集</span>';
    const mdl = (s.model||'').replace('.safetensors','').replace('minimax_h3_','h3_');
    return '<tr><td><b>'+sysEsc(s.id)+'</b> '+sysEsc(s.label)+'</td>'
      +'<td class="sys-mono">'+sysEsc(s.size)+'</td><td>'+sysEsc(s.steps)+'</td>'
      +'<td>'+sysEsc(s.mode)+'</td><td class="sys-mono" title="'+sysEsc(s.model||'')+'">'+sysEsc(mdl)+'</td>'
      +'<td>'+(s.sec?Math.round(s.sec)+'s':'—')+'</td><td>'+ok+'</td></tr>';
  }).join('')+'</table>';
}
function sysHtml(d){
  const v=d.version||{}, h=d.host||{}, c=d.comfy||{}, im=d.image||{}, vi=d.video||{}, vo=d.voice||{}, ms=d.models||[];
  const top='<div class="sys-top"><div><span class="sys-ver">v'+sysEsc(v.scheme||'—')
    +'<small>方案快照 · 改方案就递增这个号</small></span></div>'
    +'<div class="muted">采集于 '+sysEsc(v.generated_at||'')+'（'+sysEsc(v.elapsed)+'s）　'
    +'<button class="btn" id="sysReload">重新采集</button></div></div>';

  const checks=(d.checks||[]).length
    ? '<div class="sys-checks">'+d.checks.map(x=>'<div class="'+sysEsc(x.level)+'">'+sysEsc(x.text)+'</div>').join('')+'</div>' : '';

  /* 电脑 */
  const ramPct = h.ram_total_gb ? (h.ram_total_gb-h.ram_free_gb)/h.ram_total_gb*100 : 0;
  const disks=(h.disks||[]).map(dk=>{
    const hot = dk.free_gb < 15;
    return '<div style="margin-top:6px">'+sysEsc(dk.drive)+' 已用 '+dk.used_gb+' GB / '+dk.total_gb+' GB，'
      +'剩 <b class="'+(hot?'sys-err':'sys-ok')+'">'+dk.free_gb+' GB</b>'+sysBar(dk.used_gb/dk.total_gb*100, hot)+'</div>';
  }).join('');
  const hostCard='<div class="sys-card"><h4>电脑 <em>'+sysEsc(h.os)+'</em></h4>'
    +sysKv([['CPU', sysEsc(h.cpu)+'（'+h.cores+' 线程）'],
            ['内存', h.ram_total_gb+' GB（可用 '+h.ram_free_gb+' GB）'+sysBar(ramPct, ramPct>85)],
            ['显卡', sysEsc(c.gpu||'—')],
            ['显存', (c.vram_total_gb||0)+' GB（空闲 '+(c.vram_free_gb||0)+' GB）'],
            ['驱动', sysEsc(c.driver||'—')],
            ['运行 Python', sysEsc(h.python)]])
    +'<div style="margin-top:8px;font-size:11.5px;color:var(--mute)">磁盘</div>'+disks+'</div>';

  /* ComfyUI */
  const st = c.online ? '<span class="sys-chip on">在线</span>' : '<span class="sys-chip warn">离线</span>';
  const comfyCard='<div class="sys-card"><h4>ComfyUI '+st+'<em>'+sysEsc(c.addr||'')+'</em></h4>'
    +sysKv([['版本', sysEsc(c.version||'—')],
            ['前端', sysEsc(c.frontend||'—')],
            ['模板', sysEsc(c.templates||'—')],
            ['PyTorch', sysEsc(c.torch||'—')],
            ['Python', sysEsc(c.python||'—')],
            ['部署', sysEsc(c.deploy||'—')],
            ['队列', (c.queue_running||0)+' 运行 / '+(c.queue_pending||0)+' 等待'],
            ['input', '<span class="sys-mono">'+sysEsc(c.input_dir||'—')+'</span>'],
            ['output', '<span class="sys-mono">'+sysEsc(c.output_dir||'—')+'</span>']])
    +(c.packages&&c.packages.length?'<div style="margin-top:7px">'+c.packages.map(p=>'<span class="sys-chip">'+sysEsc(p.name.replace('comfyui-',''))+' '+sysEsc(p.ver)+'</span>').join('')+'</div>':'')
    +'</div>';

  /* 图像（首帧） */
  const imgCard='<div class="sys-card wide"><h4>图像处理 · 首帧 <em>'+sysEsc(im.engine||'')+'</em></h4>'
    +sysKv([['UNET','<span class="sys-mono">'+sysEsc(im.unet||'—')+'</span>'],
            ['文本编码','<span class="sys-mono">'+sysEsc(im.clip||'—')+'</span>'],
            ['VAE','<span class="sys-mono">'+sysEsc(im.vae||'—')+'</span>'],
            ['出图', '<b>'+sysEsc(im.size||'—')+'</b> 竖屏 9:16'],
            ['采样', sysEsc(im.sampler||'')+' · cfg '+sysEsc(im.cfg||'')+' · '+sysEsc(im.sigmas_n)+' 步 sigmas'],
            ['参考图', '最多 '+sysEsc(im.refs_max)+' 张，每张 1MP / 32 步缩放（lanczos）'],
            ['超时', sysEsc(im.timeout_min)+' 分钟/张'],
            ['负面词','<span style="font-size:11.5px">'+sysEsc(im.neg||'')+'</span>']], 'two')
    +'</div>';

  /* 配音 */
  const roles=(vo.roles||[]);
  const voiceCard='<div class="sys-card"><h4>配音 · 音色 <em>'+sysEsc(vo.engine||'')+'</em></h4>'
    +sysKv([['模型档', sysEsc(vo.model||'—')+'　<span class="sys-mono">'+sysEsc(vo.model_file||'')+'</span>'],
            ['节点', sysEsc(vo.design_node||'')+' → '+sysEsc(vo.clone_node||'')],
            ['一致性', '每角色固定 seed，默认 '+sysEsc(vo.default_seed)],
            ['角色数', roles.length+' 个（'+roles.map(r=>sysEsc(r.name)).join(' / ')+'）'],
            ['语速', '目标 '+sysEsc(vo.pace&&vo.pace.line_cps)+' 字/秒 · 单句≤'+sysEsc(vo.pace&&vo.pace.max_line_sec)+'s · atempo ≤'+sysEsc(vo.pace&&vo.pace.tempo_cap)],
            ['响度', sysEsc(vo.loudness||'')],
            ['音频口径', '对白 '+(vo.audio_policy&&vo.audio_policy.dialogue||'')+' · 音效 '+(vo.audio_policy&&vo.audio_policy.sfx||'')+' · 背景音乐 '+(vo.audio_policy&&vo.audio_policy.music||'')]])
    +'</div>';

  /* 口型 */
  const lip=vo.lip||{};
  const lipCard='<div class="sys-card"><h4>配音 · 口型对齐 <em>'+sysEsc(lip.engine||'')+'</em></h4>'
    +sysKv([['UNET','<span class="sys-mono">'+sysEsc(lip.unet||'—')+'</span>'],
            ['文本编码','<span class="sys-mono">'+sysEsc(lip.clip||'—')+'</span>'],
            ['适配器','<span class="sys-mono">'+sysEsc(lip.adapter||'—')+'</span>'],
            ['sigma shift', '视频 '+sysEsc(lip.shift_video)+' / 音频 '+sysEsc(lip.shift_audio)],
            ['步数', sysEsc(lip.steps)+' 步 · max_raw_t '+sysEsc(lip.max_raw_t)],
            ['稀疏注意力', sysEsc(lip.sparse_attention||'')+' · 稠密块阈值 '+sysEsc(lip.dense_attn_min_tokens)],
            ['分辨率', '预览 '+sysEsc(lip.mp_preview)+' MP / 正式 '+sysEsc(lip.mp_final)+' MP']])
    +'</div>';

  /* 视频档位 */
  const videoCard='<div class="sys-card wide"><h4>视频档位'
    +'<em>'+sysEsc((vi.scope||''))+'</em></h4>'
    +'<div style="font-size:11.5px;color:var(--mute);margin-bottom:7px">两条路：预览档（最小分辨率最快速，定节奏/口型/构图）｜正式档（720P 级画质与速度均衡）。'
    +'分镜表每镜写 <span class="sys-mono">plan</span> 字段如 <span class="sys-mono">"P02/F02"</span> 关联编号。</div>'
    +'<div style="display:grid;grid-template-columns:1fr 1fr;gap:14px">'
    +'<div><div class="sys-chip on" style="margin-bottom:6px">预览档 P</div>'+sysVideoTable(vi.preview||[])+'</div>'
    +'<div><div class="sys-chip on" style="margin-bottom:6px">正式档 F</div>'+sysVideoTable(vi.final||[])+'</div></div></div>';

  /* 模型 */
  const modelRows=(ms||[]).map((m,i)=>{
    const kinds=(m.kinds||[]).join('·');
    const stat = m.found ? '<span class="sys-ok">在位</span>' : '<span class="sys-err">缺失</span>';
    return '<tr><td>'+(i+1)+'</td><td class="sys-mono">'+sysEsc(m.name)+'</td><td>'+sysEsc(kinds)+'</td>'
      +'<td>'+(m.found?m.gb+' GB':'—')+'</td><td>'+(m.found?sysEsc(m.date):'—')+'</td>'
      +'<td>'+sysEsc(m.dir||'—')+'</td><td>'+stat+'</td></tr>';
  }).join('');
  const totalGb=(ms||[]).filter(m=>m.found).reduce((a,b)=>a+(b.gb||0),0).toFixed(1);
  const modelCard='<div class="sys-card wide"><h4>主要依赖模型 <em>'+(ms||[]).length+' 个 · 合计 '+totalGb+' GB</em></h4>'
    +'<table class="sys-tbl"><tr><th>#</th><th>模型文件</th><th>用于</th><th>大小</th><th>日期</th><th>目录</th><th>状态</th></tr>'
    +modelRows+'</table></div>';

  return top+checks+'<div class="sys-grid">'+hostCard+comfyCard+imgCard+voiceCard+lipCard+videoCard+modelCard+'</div>';
}
async function openSysInfo(){
  openModal('系统信息', '<div class="muted">正在采集本机、ComfyUI 与模型库…</div>');
  const box=document.querySelector('#modal .box');
  if(box) box.classList.add('sys-wide');
  try{
    const r=await fetch('/api/sysinfo?p='+encodeURIComponent(P||'project1'));
    if(!r.ok) throw new Error('HTTP '+r.status);
    const d=await r.json();
    document.getElementById('mBody').innerHTML=sysHtml(d);
    const btn=document.getElementById('sysReload'); if(btn) btn.onclick=()=>openSysInfo();
  }catch(e){
    document.getElementById('mBody').innerHTML='<div class="sys-err">采集失败：'+sysEsc(e.message||e)+'</div>';
  }
}
/* ---------- 可缩放播放窗口 ---------- */
const VPRESET = {s:{w:250,h:444,l:'小'}, m:{w:340,h:604,l:'中'}, L:{w:420,h:746,l:'大'}};
function videoModal(title, url, poster){
  const fn = String(title || '视频').replace(/[\\/:*?"<>|\s]+/g, '_') + '.mp4';
  openModal(title,
    '<div class="vwrap" id="vWrap"><video id="vPlayer" src="'+url+'"'+(poster?' poster="'+poster+'"':'')+' controls autoplay playsinline preload="metadata"></video></div>'+
    '<div class="vbar"><span class="t">画面大小</span>'+
      Object.keys(VPRESET).map(k=>'<button data-vp="'+k+'">'+VPRESET[k].l+'</button>').join('')+
      '<button id="vFull" title="铺满整屏播放，Esc 退出">全屏</button>'+
      '<a class="vdl" href="'+url+'" download="'+fn+'" title="存到本地：'+fn+'">下载</a>'+
      '<span class="muted">拖右下角可自由缩放</span></div>');
  mBox().style.maxWidth = '620px';
  const w = document.getElementById('vWrap');
  const setVp = k => {
    const p = VPRESET[k];
    if(!p) return;
    w.style.width = p.w+'px'; w.style.height = p.h+'px';
    document.querySelectorAll('[data-vp]').forEach(x=>x.classList.remove('on'));
    const b = document.querySelector('[data-vp="'+k+'"]'); if(b) b.classList.add('on');
  };
  document.querySelectorAll('[data-vp]').forEach(b=>{ b.onclick = ()=> setVp(b.dataset.vp); });
  setVp('L');   /* 默认大画面 */
  const fv = document.getElementById('vFull');
  if(fv) fv.onclick = ()=>{
    const v = document.getElementById('vPlayer');
    if(!v) return;
    if(document.fullscreenElement) document.exitFullscreen();
    else if(v.requestFullscreen) v.requestFullscreen().catch(()=>toast('浏览器不允许全屏'));
  };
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
    '<div class="vwrap" id="vWrap" style="width:420px;height:746px">'+
      '<video id="plv" controls autoplay playsinline preload="auto"></video></div>'+
    '<div class="vbar">'+
      '<button id="plPrev">上一镜</button><button id="plNext">下一镜</button>'+
      '<span class="muted" id="plTag"></span>'+
      '<button id="plAll" title="从头再放一遍">重播</button></div>'+
    '<div class="muted" style="font-size:11px;margin-top:6px;text-align:center">'+
      '本集预览已出 '+shots.length+' 镜 · 约 '+fmtDur(epSec(shots))+' · 播完一镜自动接下一镜</div>');
  mBox().style.maxWidth = '620px';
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
document.getElementById('pnew').onclick=()=>openProjectNew();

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
const SW = {ep:'', doc:'', text:'', qc:null, sugs:[], tab:'qc', dirty:false, overview:null, hist:[],
            mode:'script', novel:{file:'', fmt:'txt', text:'', stats:{}, novels:[]}};

document.getElementById('scriptWorkBtn').onclick = ()=>openScriptWork(EP||'E01', '');

async function openScriptWork(epSel, docSel){
  mBox().classList.add('sw-wide'); mBox().style.maxWidth='';
  openModal('剧本工作台',
    '<div class="sw">'+
      '<div class="sw-side" id="swSide"><div class="muted">载入…</div></div>'+
      '<div class="sw-main">'+
        '<div class="sw-modes">'+
          '<span class="chip on" data-swmode="script">剧本</span>'+
          '<span class="chip" data-swmode="novel">小说</span>'+
        '</div>'+
        '<div class="sw-tools" id="swScriptTools">'+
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
        '<div class="sw-tools" id="swNovelTools" style="display:none">'+
          '<span class="sw-title" id="swNovelTitle">小说原文</span>'+
          '<span class="chip on" data-swnf="txt">TXT</span>'+
          '<span class="chip" data-swnf="md">Markdown</span>'+
          '<span class="grow"></span>'+
          '<label class="sw-ck" title="勾上后按每集时长推算集数，集数框只读">'+
            '<input type="checkbox" id="swNovelAuto" checked> 按时长</label>'+
          '<input id="swNovelEps" class="sw-note" type="number" min="1" max="120" value="30" title="目标集数（取消「按时长」后可手填）" style="width:56px">'+
          '<span class="sw-note">集 ·</span>'+
          '<input id="swNovelEpMin" class="sw-note" type="number" min="0.5" max="15" step="0.5" value="2" title="每集目标时长" style="width:44px">'+
          '<span class="sw-note">分/集</span>'+
          '<select id="swNovelMode" class="btn" style="max-width:140px;padding:4px 6px" title="时代">'+
            '<option value="auto">自动识别时代</option>'+
            '<option value="period">古装</option>'+
            '<option value="modern">现代</option>'+
          '</select>'+
          '<button class="btn" id="swNovelSave">保存原文</button>'+
          '<button class="btn" id="swNovelImport">导入剧本</button>'+
          '<button class="btn" id="swAssets">资产提取</button>'+
          '<label class="sw-ck" title="勾上则覆盖已有的 剧本.md（覆盖前仍会存历史版本）">'+
            '<input type="checkbox" id="swNovelOverwrite"> 覆盖已有剧本</label>'+
        '</div>'+
        '<textarea class="sw-editor" id="swEditor" spellcheck="false" placeholder="剧本正文…"></textarea>'+
        '<div class="sw-status" id="swStatus">就绪</div>'+
      '</div>'+
      '<div class="sw-right">'+
        '<div class="sw-tabs" id="swTabs">'+
          '<span class="chip on" data-swt="qc">质检</span>'+
          '<span class="chip" data-swt="polish">润色</span>'+
          '<span class="chip" data-swt="overview">全剧</span>'+
          '<span class="chip" data-swt="history">历史</span>'+
        '</div>'+
        '<div class="sw-qc" id="swQc"><div class="sw-empty">载入…</div></div>'+
      '</div>'+
    '</div>');
  const ta = document.getElementById('swEditor');
  ta.addEventListener('input', ()=>{
    if(SW.mode==='novel'){ SW.novel.text=ta.value; if(!SW.dirty){ SW.dirty=true; swStatus('小说未保存'); }
      clearTimeout(window._swNovelT); window._swNovelT=setTimeout(()=>swNovelRecalc(true),700); return; }
    SW.text=ta.value; if(!SW.dirty){ SW.dirty=true; swStatus('未保存'); }
  });
  document.querySelectorAll('[data-swmode]').forEach(c=>c.onclick=()=>swMode(c.dataset.swmode));
  document.querySelectorAll('[data-swnf]').forEach(c=>c.onclick=()=>swNovelFmt(c.dataset.swnf));
  document.getElementById('swNovelSave').onclick=()=>swNovelSave();
  document.getElementById('swNovelImport').onclick=()=>swNovelImport();
  document.getElementById('swAssets').onclick=()=>swAssetsExtract();
  document.getElementById('swNovelAuto').onchange=()=>swNovelRecalc();
  document.getElementById('swNovelEpMin').onchange=()=>swNovelRecalc();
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

/* ---------- 小说 → 剧本：原文、拆集、资产 ---------- */
function swMode(m){
  if(SW.mode===m) return;
  SW.mode=m;
  document.querySelectorAll('[data-swmode]').forEach(c=>c.classList.toggle('on',c.dataset.swmode===m));
  document.getElementById('swScriptTools').style.display=m==='script'?'':'none';
  document.getElementById('swNovelTools').style.display=m==='novel'?'':'none';
  const tabs=document.getElementById('swTabs');
  if(m==='novel'){
    tabs.innerHTML='<span class="chip on" data-swt="parse">解析</span><span class="chip" data-swt="assets">资产</span>';
    document.querySelectorAll('[data-swt]').forEach(c=>c.onclick=()=>swTab(c.dataset.swt));
    swLoadNovel(SW.novel.file);
  }else{
    tabs.innerHTML='<span class="chip on" data-swt="qc">质检</span><span class="chip" data-swt="polish">润色</span>'+
                   '<span class="chip" data-swt="overview">全剧</span><span class="chip" data-swt="history">历史</span>';
    document.querySelectorAll('[data-swt]').forEach(c=>c.onclick=()=>swTab(c.dataset.swt));
    swLoad(SW.ep, SW.doc);
  }
}

function swNovelFmt(f){
  SW.novel.fmt=f;
  document.querySelectorAll('[data-swnf]').forEach(c=>c.classList.toggle('on',c.dataset.swnf===f));
}

function swRenderNovelSide(list, cur){
  const side=document.getElementById('swSide'); if(!side) return;
  side.innerHTML='';
  const add=el('div','sitem');
  add.innerHTML='<b>＋</b><span>粘贴新原文</span>';
  add.onclick=()=>{
    if(SW.dirty && !confirm('当前原文未保存，清空会丢掉吗？')) return;
    const ta=document.getElementById('swEditor'); ta.value='';
    SW.novel.file=''; SW.novel.text=''; SW.novel.stats={};
    swRenderParse(); swStatus('已清空，粘贴小说原文后点「保存原文」');
  };
  side.appendChild(add);
  (list||[]).forEach(n=>{
    const it=el('div','sitem'+(n.file===cur?' on':''));
    it.appendChild(el('b','',String(n.fmt||'').toUpperCase()));
    it.appendChild(el('span','',n.file+' · '+Math.max(1,Math.round((n.bytes||0)/1024))+'KB'));
    it.onclick=()=>{ if(SW.dirty && !confirm('当前有未保存修改，切换会丢掉吗？')) return; swLoadNovel(n.file); };
    side.appendChild(it);
  });
}

async function swLoadNovel(file){
  swStatus('载入小说…');
  try{
    const r=await j('/api/novel?p='+encodeURIComponent(P)+(file?('&file='+encodeURIComponent(file)):''));
    if(r.error) throw new Error(r.error);
    SW.novel={file:r.file||'',fmt:r.fmt||'txt',text:r.text||'',stats:r.stats||{},
              novels:r.novels||[],imported:SW.novel.imported||null};
    const ta=document.getElementById('swEditor');
    ta.value=SW.novel.text;
    ta.placeholder='粘贴小说原文：TXT（按「第X章」切章）或 Markdown（按 # 标题切章）。'+
                   '点「导入剧本」按项目 1/2 的格式拆集、补世界观、抽资产。';
    document.getElementById('swNovelTitle').textContent='小说原文'+(r.file?(' · '+r.file):'');
    swNovelFmt(SW.novel.fmt);
    swRenderNovelSide(SW.novel.novels, SW.novel.file);
    swTab(SW.tab==='assets'?'assets':'parse');
    swStatus(SW.novel.text?('已载入 '+r.file+' · '+(SW.novel.stats.chars||0)+' 字'):
             '还没有小说原文，粘贴后点「保存原文」');
    if(SW.novel.text) swNovelRecalc(true);
  }catch(e){ swStatus('小说读取失败：'+e.message); }
}

function swRenderParse(){
  const box=document.getElementById('swQc'); if(!box) return;
  if(SW.novel.imported){ swRenderImport(SW.novel.imported); return; }
  const s=SW.novel.stats||{};
  const pl=s.plan||SW.novel.plan||{};
  const chips=(arr,k)=> (arr&&arr.length)
    ? arr.slice(0,14).map(x=>'<span class="tag">'+esc(x.name)+' ×'+x.hits+'</span>').join('')
    : '<span class="m">未识别（出现不足 3 次）</span>';
  box.innerHTML=
    '<div class="qc-sec"><div class="qc-h">原文</div><div class="qc-grid">'+
      swStatBox(s.chars||0,'字数')+swStatBox(s.chapters||0,'章节')+
      swStatBox((s.characters||[]).length,'人物')+swStatBox((s.places||[]).length,'地点')+
      swStatBox((s.props||[]).length,'道具')+
    '</div></div>'+
    (pl.est_eps?('<div class="qc-sec"><div class="qc-h">分集估算</div><div class="qc-grid">'+
      swStatBox(pl.total_min||0,'全剧分钟')+swStatBox(pl.est_eps,'按'+Math.round((pl.sec_per_ep||120)/60)+'分/集')+
      swStatBox(pl.source_eps||pl.est_eps,'实际会出')+
      '</div><div class="m">'+esc(pl.note||'')+'</div></div>'):'')+
    '<div class="qc-sec"><div class="qc-h">人物候选</div><div class="qc-row">'+chips(s.characters)+'</div></div>'+
    '<div class="qc-sec"><div class="qc-h">地点候选</div><div class="qc-row">'+chips(s.places)+'</div></div>'+
    '<div class="qc-sec"><div class="qc-h">道具候选</div><div class="qc-row">'+chips(s.props)+'</div></div>'+
    '<div class="qc-sec"><div class="qc-h">导入规则</div><div class="m">'+
      '成稿格式：<b># EP001 标题</b> / <b>## EP001-SC001 内 · 地点 · 时段</b> / <b>**S01｜描述**</b> / <b>角色（情绪）：台词</b>，'+
      '与项目 1/2 的剧本同构，分镜与首帧表可直接读取。地点认不出就写「未定场景」，不编。</div></div>';
}

function swRenderImport(r){
  const box=document.getElementById('swQc'); if(!box) return;
  const rows=(r.reports||[]).map(x=>
    '<tr><td>'+esc(x.ep)+'</td><td>'+esc(x.title||'')+'</td><td>'+x.chars+'</td><td>'+x.scenes+'</td>'+
    '<td>'+x.shots+'</td><td>'+x.lines+'</td><td>'+Math.round(x.est_sec)+'s</td>'+
    '<td>'+esc(x.skipped||(x.written?'已写入':'预览'))+'</td></tr>').join('');
  const ad=(r.assets&&r.assets.added)||{};
  box.innerHTML=
    '<div class="qc-sec"><div class="qc-h">导入结果</div><div class="qc-grid">'+
      swStatBox(r.episodes,'集')+swStatBox(r.total_chars,'原文字数')+
      swStatBox((ad['人物']||[]).length,'新增人物')+swStatBox((ad['地点']||[]).length,'新增地点')+
      swStatBox((ad['道具']||[]).length,'新增道具')+
    '</div><div class="m">时代锚：<b>'+esc(r.lock&&r.lock.anchor_zh||'')+'</b>（'+esc(r.lock_why||'')+'）</div></div>'+
    '<div class="qc-sec"><div class="qc-h">分集</div><div class="qc-scroll"><table class="sw-tb">'+
      '<thead><tr><th>集</th><th>标题</th><th>字</th><th>场</th><th>镜</th><th>句</th><th>估时</th><th>状态</th></tr></thead>'+
      '<tbody>'+rows+'</tbody></table></div></div>'+
    '<div class="qc-sec"><div class="qc-h">资产</div><div class="qc-row">'+
      ['人物','地点','道具'].map(k=>'<span class="tag">'+k+' +'+((ad[k]||[]).length)+'</span>').join('')+
    '</div><div class="m">'+(r.assets&&r.assets.written?'已写入 项目设定/视觉设定.md 与 资产/资产索引.json':'未写盘')+'</div></div>'+
    ((r.cleared&&r.cleared.length)
      ? '<div class="qc-sec"><div class="qc-h">已清空旧稿</div><div class="m">共 '+r.cleared.length+' 项，旧稿位置：<b>'+
        esc((r.archive||'').replace(/^.*[\\\/]/, ''))+'</b></div><div class="qc-row">'+
        r.cleared.slice(0,40).map(x=>'<span class="tag">'+esc(x.ep)+' '+esc(x.how)+'</span>').join('')+
        '</div></div>' : '');
}

async function swNovelSave(){
  const ta=document.getElementById('swEditor');
  const text=ta.value;
  if(!text.trim()) return toast('先粘贴小说正文');
  swStatus('保存原文…');
  try{
    const res=await fetch('/api/novel_save',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,text,fmt:SW.novel.fmt,
        name:(SW.novel.file||'小说').replace(/\.(txt|md)$/i,'')})});
    const r=await res.json();
    if(!r.ok) throw new Error(r.error||'保存失败');
    SW.dirty=false; SW.novel.file=r.novel.file; SW.novel.text=text;
    SW.novel.stats=r.stats||{}; SW.novel.novels=r.novels||[]; SW.novel.imported=null;
    document.getElementById('swNovelTitle').textContent='小说原文 · '+r.novel.file;
    swRenderNovelSide(SW.novel.novels, SW.novel.file); swRenderParse();
    swStatus('已保存 '+r.novel.path+' · '+(r.stats&&r.stats.chars||0)+' 字');
    swNovelRecalc(true);
    toast('小说已入库');
  }catch(e){ swStatus('保存失败：'+e.message); toast('保存失败'); }
}

async function swNovelPlan(sec){
  const text=(document.getElementById('swEditor')||{}).value||'';
  if(!text.trim()) return null;
  const res=await fetch('/api/novel_plan',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({p:P,text,fmt:SW.novel.fmt,sec_per_ep:sec})});
  const r=await res.json();
  if(!r.ok) return null;
  return r.plan;
}

async function swNovelRecalc(quiet){
  const auto=document.getElementById('swNovelAuto').checked;
  const epsEl=document.getElementById('swNovelEps');
  if(!epsEl) return null;
  epsEl.readOnly=auto;
  epsEl.style.opacity=auto?'0.72':'1';
  if(!auto){ if(!quiet) swStatus('集数可手填'); SW.novel.plan=null; return null; }
  const min=parseFloat(document.getElementById('swNovelEpMin').value||'2')||2;
  let plan=null;
  try{ plan=await swNovelPlan(min*60); }catch(e){}
  if(!plan){ SW.novel.plan=null; if(!quiet) swStatus('原文太短或读不到，先粘贴正文再算'); return null; }
  SW.novel.plan=plan;
  epsEl.value=plan.source_eps||plan.est_eps;
  if(!quiet) swStatus(plan.note+' · 全剧约 '+plan.total_min+' 分钟');
  return plan;
}

async function swNovelImport(){
  const text=document.getElementById('swEditor').value;
  if(!text.trim()) return toast('先粘贴小说正文');
  const auto=document.getElementById('swNovelAuto').checked;
  const min=parseFloat(document.getElementById('swNovelEpMin').value||'2')||2;
  let plan=null;
  if(auto){
    swStatus('按每集 '+min+' 分钟推算集数…');
    plan=await swNovelRecalc(true);
    if(!plan) return toast('算不出集数，改成手填');
  }
  const eps=parseInt(document.getElementById('swNovelEps').value||'30',10)||30;
  const mode=document.getElementById('swNovelMode').value||'auto';
  const ow=!!document.getElementById('swNovelOverwrite').checked;
  const how=auto
    ? '按每集 '+min+' 分钟推算：'+eps+' 集'+(plan&&plan.source_eps?'（原稿自带集号，按原稿归并）':'')
    : '手动指定 '+eps+' 集';
  if(!confirm('将按 '+how+'拆分，并自动写入：世界锁定、每集剧本初稿、视觉设定条目、资产索引。\n'+
              (ow?'⚠ 已勾「覆盖已有剧本」：现有剧本会先整体清空（旧稿移到 剧本/_旧稿_时间戳/），再写新稿；新剧本没有的集也会一并移走。'
                 :'已有剧本的集不会覆盖。')+'\n继续？')) return;
  swStatus('正在拆集、生成剧本、抽资产…');
  try{
    const res=await fetch('/api/novel_to_script',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,text,fmt:SW.novel.fmt,episodes:eps,mode,write:true,overwrite:ow,
        sec_per_ep:auto?(min*60):0,
        title:document.getElementById('swNovelTitle').textContent.replace(/^小说原文\s*·?\s*/,'')})});
    const r=await res.json();
    if(!r.ok) throw new Error(r.error||'导入失败');
    SW.novel.imported=r;
    const ok=(r.reports||[]).filter(x=>x.written).length;
    swRenderImport(r);
    document.querySelectorAll('[data-swt]').forEach(c=>c.classList.toggle('on',c.dataset.swt==='parse'));
    swStatus('已生成 '+r.episodes+' 集，新写入 '+ok+' 集'+
             ((r.cleared&&r.cleared.length)?('，清空旧稿 '+r.cleared.length+' 项'):'')+
             '；时代 '+r.lock.anchor_zh);
    toast('剧本已生成：'+r.episodes+' 集');
  }catch(e){ swStatus('导入失败：'+e.message); toast('导入失败'); }
}

async function swAssetsExtract(){
  const text=document.getElementById('swEditor').value;
  if(!text.trim()) return toast('先粘贴小说正文');
  swStatus('抽取人物 / 地点 / 道具…');
  try{
    const res=await fetch('/api/assets_extract',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({p:P,text,write:true,kinds:['人物','地点','道具']})});
    const r=await res.json();
    if(!r.ok) throw new Error(r.error||'提取失败');
    SW.novel.assets=r;
    const ad=r.added||{};
    swTabAssets(r);
    document.querySelectorAll('[data-swt]').forEach(c=>c.classList.toggle('on',c.dataset.swt==='assets'));
    swStatus('资产已提取：人物 +'+((ad['人物']||[]).length)+' / 地点 +'+((ad['地点']||[]).length)+' / 道具 +'+((ad['道具']||[]).length));
    toast('资产已更新');
  }catch(e){ swStatus('提取失败：'+e.message); toast('提取失败'); }
}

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
  else if(t==='parse') swRenderParse();
  else if(t==='assets'){
    if(SW.novel.assets) swTabAssets(SW.novel.assets); else swRenderParse();
  }
}

function swTabAssets(r){
  const box=document.getElementById('swQc'); if(!box) return;
  const ad=r.added||{};
  const sec=(k)=>'<div class="qc-sec"><div class="qc-h">'+k+'（新增 '+((ad[k]||[]).length)+'）</div><div class="qc-row">'+
    (((ad[k]||[]).length)?(ad[k]).map(x=>'<span class="tag">'+esc(x.name)+' ×'+x.hits+'</span>').join(''):'<span class="m">无新增</span>')+'</div></div>';
  box.innerHTML=sec('人物')+sec('地点')+sec('道具')+
    '<div class="qc-sec"><div class="qc-h">落盘</div><div class="m">'+
    (r.written?'视觉设定.md 与 资产索引.json 已更新':'仅预览，未写盘')+
    '；已有条目不会重复添加，也不覆盖你填过的描述。</div></div>';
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

let ASSET_TIMER=null;
function sayJSON(u,b){
  return fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json());
}
function watchAssets(){
  if(ASSET_TIMER) return;
  let seen=false;
  ASSET_TIMER=setInterval(async()=>{
    let d; try{ d=await j('/api/jobs?p='+encodeURIComponent(P)); }catch(e){ return; }
    const act=(d.jobs||[]).filter(x=>x.op==='asset_gen'||x.op==='assets_all');
    const live=act.filter(x=>x.state==='queued'||x.state==='running');
    const tip=document.getElementById('aTip');
    const run=live.find(x=>x.state==='running');
    if(live.length){
      seen=true;
      if(tip){
        const pg=(run&&run.progress)||{};
        tip.textContent='正在出图'+(pg.cur?(' · '+pg.cur):'')+' · 完成 '+(pg.done||0)+'/'+(pg.total||'?')+' · 排队 '+Math.max(0,live.length-(run?1:0));
      }
      return;
    }
    clearInterval(ASSET_TIMER); ASSET_TIMER=null;
    if(seen) openAssetsPage();
  }, 4000);
}
function genOneAsset(kind,name,btn){
  const old=btn.textContent; btn.disabled=true; btn.textContent='提交中';
  sayJSON('/api/asset_gen',{p:P,kind:kind,name:name}).then(d=>{
    if(d&&d.ok){ btn.textContent='排队中'; toast('已排进作业队列'); watchAssets(); }
    else { btn.disabled=false; btn.textContent=old; alert((d&&d.error)||'提交失败'); }
  }).catch(()=>{ btn.disabled=false; btn.textContent=old; alert('提交失败'); });
}
function askGenAll(force){
  sayJSON('/api/assets',{p:P,force:!!force}).then(d=>{
    if(d&&d.ok&&d.job){ toast('已排 '+d.total+' 张，串行出图'); watchAssets(); }
    else if(d&&d.ok){ toast(d.message||'没有需要生成的'); }
    else alert((d&&d.error)||'提交失败');
  }).catch(()=>alert('提交失败'));
}

function openAssetsPage(){
  mBox().classList.add('lib-wide');
  openModal('资产库','<div id="aWrap"><div class="muted">载入…</div></div>');
  j('/api/assets?p='+encodeURIComponent(P)).then(r=>{
    const list=r.assets||[];
    const wrap=document.getElementById('aWrap'); wrap.innerHTML='';
    if(!list.length){ wrap.appendChild(el('div','muted','这个项目还没有资产')); return; }
    const miss=list.filter(a=>a.has_image===false&&a.kind!=='群演').length;
    const bar=el('div','');
    bar.style.cssText='display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:0 0 12px';
    const tip=el('span','muted','共 '+list.length+' 项 · 缺图 '+miss+' 张'); tip.id='aTip';
    const b1=el('button','btn','一键生成缺图'+(miss?'（'+miss+'）':''));
    b1.onclick=()=>askGenAll(false);
    b1.disabled=!miss;
    const b2=el('button','btn','重出全部（'+list.length+'）');
    b2.onclick=()=>{ if(confirm('全部 '+list.length+' 张重出一遍？会排队串行跑，约 1 分钟/张。')) askGenAll(true); };
    const b3=el('button','btn','校验 refs');
    b3.title='扫全剧首帧表的 refs，列出解析不到的名字和出现镜数';
    b3.onclick=()=>refsAudit();
    const b4=el('button','btn','＋ 群演卡');
    b4.title='建一张群演文字卡（服饰/面部/人数），出图时会自动写进提示词';
    b4.onclick=()=>gcEditor('');
    const b5=el('button','btn','阶段表');
    b5.title='一段一套造型：改这里不用逐集翻 eps';
    b5.onclick=()=>openStages();
    bar.append(tip,b1,b2,b3,b4,b5); wrap.appendChild(bar);
    let n=0;
    ['人物','造型','场景','道具','群演'].forEach(kind=>{
      const items=list.filter(a=>a.kind===kind);
      if(!items.length) return; n+=items.length;
      const g=el('div','agroup');
      if(kind==='群演'){
        g.appendChild(el('h3','','群演 · '+items.length+' 张卡（文字约束，不出图）'));
      }else{
        const done=items.filter(a=>a.has_image!==false).length;
        g.appendChild(el('h3','',kind+' · '+done+'/'+items.length));
      }
      const grid=el('div','agrid');
      items.forEach(a=>{
        const c=el('div','acard');
        if(a.kind==='群演'){
          // 群演是文字卡，不出定妆图：直接显示服饰/人数摘要，点开改
          const ph=el('div','',a.desc||'（还没写服饰描述，点开补上）');
          ph.style.cssText='min-height:96px;max-height:130px;overflow:hidden;font-size:12px;'+
            'line-height:1.55;color:#bbb;background:#161616;border:1px dashed #3a3a3a;border-radius:6px;padding:8px';
          c.appendChild(ph);
          c.appendChild(el('div','nm',a.name));
          const mt=el('div','mt');
          mt.appendChild(el('span','','文字卡'));
          mt.appendChild(el('span','',(a.used||0)+' 镜'));
          const eb=el('button','btn','编辑');
          eb.style.cssText='margin-left:auto;padding:2px 7px;font-size:11px';
          eb.onclick=(ev)=>{ ev.stopPropagation(); gcEditor(a.name); };
          mt.appendChild(eb);
          c.appendChild(mt);
          c.onclick=()=>gcEditor(a.name);
          grid.appendChild(c);
          return;
        }
        if(a.has_image!==false && a.url){
          const im=document.createElement('img'); im.src=a.url; im.alt=a.name; c.appendChild(im);
        }else{
          const ph=el('div','','未出定妆图');
          ph.style.cssText='height:130px;display:flex;align-items:center;justify-content:center;'+
            'color:#666;font-size:12px;background:#161616;border:1px dashed #333;border-radius:6px';
          c.appendChild(ph);
        }
        const gb=el('button','btn',a.has_image===false?'生成':'重新生成');
        gb.title=a.has_image===false?'按视觉设定出这张图':'换个种子重出这一张，旧图进版本历史';
        gb.style.cssText='margin-left:auto;padding:2px 7px;font-size:11px';
        gb.onclick=(ev)=>{ ev.stopPropagation(); genOneAsset(a.kind,a.name,gb); };
        c.appendChild(el('div','nm',a.name));
        const mt=el('div','mt');
        mt.appendChild(el('span','',a.version||'—'));
        mt.appendChild(el('span','',(a.used||0)+' 镜'));
        mt.appendChild(gb);
        c.appendChild(mt);
        c.onclick=()=>openAssetDetail(a.kind,a.name);
        grid.appendChild(c);
      });
      g.appendChild(grid); wrap.appendChild(g);
    });
    if(n) document.getElementById('mTitle').textContent='资产库 · '+n+' 项';
    probeAssets();
  }).catch(e=>{ const w=document.getElementById('aWrap'); if(w) w.textContent='读取失败'; });
}
/* ---------- 阶段表：一段一套造型 ---------- */
function openStages(){
  openModal('阶段表 · 造型锁定','<div id="stWrap"><div class="muted">载入…</div></div>');
  j('/api/stages?p='+encodeURIComponent(P)).then(d=>{
    const w=document.getElementById('stWrap'); if(!w) return;
    if(!d || d.error){ w.textContent=(d&&d.error)||'读取失败'; return; }
    w.innerHTML='';
    const st=d.stages||{}, stages=st.stages||[], cast=st.cast||{};
    if(!stages.length){ w.appendChild(el('div','muted','这个项目还没有阶段表')); return; }
    const tip=el('div','muted','每个角色每段只穿一套。单集换装（E28 龙袍、E19 下狱、E22 逃命）不用改这里，走资产的 eps 例外或镜头 looks。');
    tip.style.cssText='font-size:11px;line-height:1.6;margin:0 0 10px'; w.appendChild(tip);
    const head=el('div',''); head.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin:0 0 12px';
    stages.forEach(s=>{
      const c=el('div','');
      c.style.cssText='flex:1;min-width:118px;background:#161616;border:1px solid #2e2e2e;border-radius:6px;padding:8px';
      c.innerHTML='<div style="color:#fff;font-size:12px;font-weight:600">'+s.id+' · '+s.name+'</div>'
        +'<div style="color:#8ab4f8;font-size:11px;margin-top:2px">'+s.eps+'</div>'
        +'<div style="color:#777;font-size:11px;margin-top:3px;line-height:1.45">'+(s.cue||'')+'</div>';
      head.appendChild(c);
    });
    w.appendChild(head);
    const box=el('div',''); box.style.cssText='overflow:auto;max-height:52vh';
    const t=document.createElement('table');
    t.style.cssText='width:100%;border-collapse:collapse;font-size:12px';
    const tr0=document.createElement('tr');
    ['角色'].concat(stages.map(s=>s.id)).forEach((c,i)=>{
      const th=document.createElement('th'); th.textContent=c;
      th.style.cssText='text-align:left;padding:5px 6px;border-bottom:1px solid #3a3a3a;color:#888;font-weight:500;'
        +(i===0?'position:sticky;left:0;background:#101010;z-index:1':'');
      tr0.appendChild(th);
    });
    t.appendChild(tr0);
    const sels={};
    (d.people||[]).forEach(who=>{
      const opts=d.looks[who]||[];
      const m=cast[who]||{};
      // 完全没有造型可选的角色不出行，免得表格被十几个人名撑满
      if(!opts.length && !Object.keys(m).length) return;
      const tr=document.createElement('tr');
      const td0=document.createElement('td'); td0.textContent=who;
      td0.style.cssText='padding:4px 6px;color:#fff;border-bottom:1px solid #222;white-space:nowrap;'
        +'position:sticky;left:0;background:#101010';
      tr.appendChild(td0);
      stages.forEach(s=>{
        const td=document.createElement('td'); td.style.cssText='padding:4px 6px;border-bottom:1px solid #222';
        const sel=document.createElement('select');
        sel.style.cssText='background:#111;color:#ddd;border:1px solid #333;border-radius:4px;'
          +'padding:3px;font-size:11px;width:100%;min-width:78px';
        const o0=document.createElement('option'); o0.value=''; o0.textContent='—';
        sel.appendChild(o0);
        opts.forEach(v=>{ const o=document.createElement('option'); o.value=v; o.textContent=v; sel.appendChild(o); });
        sel.value=(m[s.id]||'');
        td.appendChild(sel); tr.appendChild(td);
        sels[who+'|'+s.id]=sel;
      });
      t.appendChild(tr);
    });
    box.appendChild(t); w.appendChild(box);
    const warn=(d.warn||[]).filter(x=>!x.covered_by_eps);
    if(warn.length){
      const wh=el('div','');
      wh.style.cssText='margin:12px 0 0;font-size:12px;color:#ffb74d;line-height:1.75';
      wh.innerHTML='<b>这段还没指定造型（会退回默认图）</b><br>'
        +warn.slice(0,16).map(x=>'· '+x.stage+' '+x.who+'（'+x.shots+' 镜）').join('<br>')
        +(warn.length>16?('<br>…共 '+warn.length+' 条'):'');
      w.appendChild(wh);
    }
    const bar=el('div',''); bar.style.cssText='display:flex;gap:8px;margin-top:12px;align-items:center';
    const save=el('button','btn','保存阶段表');
    save.onclick=()=>{
      const nc={};
      (d.people||[]).forEach(who=>{
        const m={};
        stages.forEach(s=>{ const v=(sels[who+'|'+s.id]||{}).value; if(v) m[s.id]=v; });
        if(Object.keys(m).length) nc[who]=m;
      });
      sayJSON('/api/stages',{p:P,cast:nc}).then(r=>{
        if(r&&r.ok){ toast('阶段表已保存'); openStages(); }
        else alert((r&&r.error)||'保存失败');
      }).catch(()=>alert('保存失败'));
    };
    bar.append(save); w.appendChild(bar);
  }).catch(()=>{ const w=document.getElementById('stWrap'); if(w) w.textContent='读取失败'; });
}

/* ---------- 分镜资产校验（refs lint）与群演卡 ---------- */
function refsAudit(){
  openModal('分镜资产校验','<div id="raWrap"><div class="muted">扫描全剧首帧表…</div></div>');
  j('/api/refs_audit?p='+encodeURIComponent(P)).then(d=>{
    const w=document.getElementById('raWrap'); if(!w) return;
    if(!d || d.error){ w.textContent=(d&&d.error)||'扫描失败'; return; }
    w.innerHTML='';
    const head=el('div','');
    head.style.cssText='font-size:13px;line-height:1.9;margin:0 0 12px;color:#ccc';
    head.innerHTML='共 <b style="color:#fff">'+(d.shots||0)+'</b> 镜 / '+(d.refs||0)+' 条 refs / '
      +(d.unique||0)+' 个唯一名<br>解析不到 <b style="color:#ff8a65">'+(d.unresolved||[]).length+'</b> 个名字'
      +' · 造型名对不上 '+(d.missing_look||[]).length
      +' · 人物裸奔镜 <b style="color:#ff8a65">'+((d.bare_shots||[]).length)+'</b>'
      +' · 正文群演未建卡 '+((d.crowd_uncovered||[]).length);
    w.appendChild(head);
    const tbl=(title,cols,rows,note)=>{
      if(!rows||!rows.length) return;
      w.appendChild(el('h4','',title));
      if(note){ const nt=el('div','muted',note); nt.style.cssText='font-size:11px;margin:-2px 0 6px'; w.appendChild(nt); }
      const t=document.createElement('table');
      t.style.cssText='width:100%;border-collapse:collapse;font-size:12px;margin:0 0 16px';
      const tr0=document.createElement('tr');
      cols.forEach(c=>{const th=document.createElement('th');th.textContent=c;
        th.style.cssText='text-align:left;padding:5px 6px;border-bottom:1px solid #3a3a3a;color:#888;font-weight:500;white-space:nowrap';tr0.appendChild(th);});
      t.appendChild(tr0);
      rows.forEach(r=>{const tr=document.createElement('tr');
        r.forEach((v,i)=>{const td=document.createElement('td');td.textContent=(v===0||v)?v:'';
          td.style.cssText='padding:5px 6px;border-bottom:1px solid #222;vertical-align:top;color:'+(i===0?'#fff':'#bbb');tr.appendChild(td);});
        t.appendChild(tr);});
      w.appendChild(t);
    };
    tbl('① 解析不到的名字（refs 写了但没有这张资产）',['名字','类型','镜数','集','处理建议'],
      (d.unresolved||[]).map(r=>[r.name,r.kind,r.shots.length,(r.eps||[]).slice(0,8).join('、'),r.suggest||'']));
    tbl('② 造型名对不上（角色在、这一套没有，会退回默认服装）',['名字','镜数','集'],
      (d.missing_look||[]).map(r=>[r.name,r.shots.length,(r.eps||[]).slice(0,8).join('、')]));
    tbl('③ 人物裸奔镜（有人物却拿不到参考图）',['集','镜','为什么算问题','refs'],
      (d.bare_shots||[]).map(r=>[r.ep,r.shot,r.why||'',(r.refs||[]).join('、')]),
      '已排除 '+((d.bare_waived||0))+' 个物件特写、'+((d.bare_empty||[]).length)+' 个无人物大景（空镜开场等）');
    tbl('④ 正文群演未建卡（refs 不写它们，只能靠文字碰运气）',['群演词','镜数','集'],
      (d.crowd_uncovered||[]).map(r=>[r.word,r.shots,(r.eps||[]).slice(0,8).join('、')]));
    tbl('⑤ 自动认领（refs 只写了造型名，按全库唯一认到角色）',['原名','认领为','镜数','集'],
      (d.inferred||[]).map(r=>[r.name,r.to,r.shots,(r.eps||[]).slice(0,8).join('、')]),
      '不算错误，但建议改写成「角色·造型」，免得以后有第二个人穿同一套时认错');
    if(d.ok) w.appendChild(el('div','muted','全部 refs 都能解析，可以放心生成。'));
    const bar=el('div',''); bar.style.cssText='display:flex;gap:8px;flex-wrap:wrap;margin-top:6px';
    const b1=el('button','btn','打开报告 md');
    b1.onclick=()=>{ const blob=new Blob([d.md||''],{type:'text/markdown;charset=utf-8'});
      window.open(URL.createObjectURL(blob),'_blank'); };
    const b3=el('button','btn','下载 md');
    b3.onclick=()=>{ const blob=new Blob([d.md||''],{type:'text/markdown;charset=utf-8'});
      const a=document.createElement('a'); a.href=URL.createObjectURL(blob);
      a.download=(P||'project')+'_refs校验.md'; a.click(); };
    const b2=el('button','btn','一键建缺失的群演卡');
    b2.onclick=()=>{ const miss=(d.crowd_uncovered||[]);
      if(!miss.length){ toast('没有未建卡的群演'); return; }
      if(!confirm('把 '+miss.length+' 个群演词各建一张空卡（之后可在资产库里补服饰）？')) return;
      let i=0; const go=()=>{ if(i>=miss.length){ toast('已建 '+miss.length+' 张，去资产库补描述'); openAssetsPage(); return; }
        const w0=miss[i++];
        sayJSON('/api/groupcast',{p:P,name:w0.word,look:'',face:'面部虚化或背身，不给清晰正脸',
          count:6,note:'',eps:(w0.eps||[]).join('、')}).then(go).catch(go); };
      go(); };
    bar.append(b1,b3,b2); w.appendChild(bar);
  }).catch(()=>{ const w=document.getElementById('raWrap'); if(w) w.textContent='扫描失败'; });
}

function gcEditor(name){
  openModal(name?('群演卡 · '+name):'新建群演卡','<div id="gcWrap"><div class="muted">载入…</div></div>');
  j('/api/groupcast?p='+encodeURIComponent(P)).then(d=>{
    const card=((d&&d.cards)||[]).find(c=>c.name===name)||{};
    const w=document.getElementById('gcWrap'); if(!w) return; w.innerHTML='';
    const tip=el('div','muted','群演卡不进参考图，出图时编译成一句文字约束。名字要和分镜正文里的写法一致。');
    tip.style.cssText='font-size:11px;line-height:1.6;margin:0 0 10px'; w.appendChild(tip);
    const f=(label,val,area)=>{
      const row=el('div',''); row.style.cssText='margin:0 0 8px';
      const lb=el('div','muted',label); lb.style.cssText='font-size:12px;margin-bottom:3px';
      let inp;
      if(area){ inp=document.createElement('textarea'); inp.style.height='58px'; }
      else{ inp=document.createElement('input'); inp.type='text'; }
      inp.value=val||'';
      inp.style.cssText='width:100%;box-sizing:border-box;background:#111;border:1px solid #333;color:#eee;'+
        'border-radius:5px;padding:6px;font-size:12px;resize:vertical';
      row.append(lb,inp); w.appendChild(row); return inp;
    };
    const fName=f('名字',name||'');
    const fLook=f('服饰（形制、颜色、帽子、鞋、佩物）',card.look,1);
    const fFace=f('面部处理（不特写/背身/虚化/做旧）',card.face,1);
    const fNote=f('补充（身份、器物、站位、动作）',card.note,1);
    const fCount=f('默认人数',card.count||'');
    const fAlias=f('别名（分镜里其它写法，逗号分隔）',(card.aliases||[]).join('、'));
    const fEps=f('出现集（可空，例如 E09、E15）',(card.eps||[]).join('、'));
    const bar=el('div',''); bar.style.cssText='display:flex;gap:8px;margin-top:10px;flex-wrap:wrap';
    const save=el('button','btn','保存');
    save.onclick=()=>{
      const nm=fName.value.trim();
      if(!nm){ alert('名字不能为空'); return; }
      sayJSON('/api/groupcast',{p:P,name:nm,look:fLook.value,face:fFace.value,note:fNote.value,
        count:fCount.value,aliases:fAlias.value,eps:fEps.value}).then(r=>{
        if(r&&r.ok){ toast('已保存'); openAssetsPage(); }
        else alert((r&&r.error)||'保存失败');
      }).catch(()=>alert('保存失败'));
    };
    bar.appendChild(save);
    if(name){
      const del=el('button','btn','删除');
      del.onclick=()=>{ if(!confirm('删掉群演卡「'+name+'」？分镜里再出现这个名字会在生成前被拦。')) return;
        sayJSON('/api/groupcast',{p:P,name:name,del:1}).then(()=>{ toast('已删除'); openAssetsPage(); });
      };
      bar.appendChild(del);
    }
    w.appendChild(bar);
  }).catch(()=>{ const w=document.getElementById('gcWrap'); if(w) w.textContent='读取失败'; });
}

/* 进页面只探一次：确实有资产作业在跑才开轮询，避免空转反复重建资产库 */
async function probeAssets(){
  if(ASSET_TIMER) return;
  let d; try{ d = await j('/api/jobs?p='+encodeURIComponent(P)); }catch(e){ return; }
  const live=(d.jobs||[]).filter(x=>(x.op==='asset_gen'||x.op==='assets_all')&&(x.state==='queued'||x.state==='running'));
  if(live.length) watchAssets();
}

function openAssetDetail(kind,name){
  mBox().classList.add('lib-wide');
  openModal(kind+' · '+name,'<div id="adWrap"><div class="muted">载入…</div></div>');
  const qs='&kind='+encodeURIComponent(kind)+'&name='+encodeURIComponent(name);
  Promise.all([
    j('/api/asset?p='+encodeURIComponent(P)+qs).catch(()=>null),
    j('/api/prompt?p='+encodeURIComponent(P)+qs).catch(()=>null)
  ]).then(([a,pr])=>{
    const wrap=document.getElementById('adWrap'); if(!wrap) return;
    a=a||{}; const refs=a.refs||[], hist=a.history||[];
    wrap.innerHTML='';

    /* ① 造型 / 生效剧集 —— 最上面：先定这一套穿在哪几集 */
    const s1=el('div','sec');
    const h1=el('div','hd2');
    h1.appendChild(el('b','','造型 / 生效剧集'));
    h1.appendChild(el('span','flag','「生效」= 这一套从哪集到哪集被引用；区间支持 * / E05 / E03-E06'));
    s1.appendChild(h1);
    const lb=el('div','refs','载入…'); lb.id='lookList'; s1.appendChild(lb);
    wrap.appendChild(s1);

    /* ② 出图提示词 —— 可编辑：有改写稿就直接用它出图，保存即生效 */
    const s2=el('div','sec');
    const h2=el('div','hd2');
    h2.appendChild(el('b','','出图提示词'));
    const fl=el('span','flag','载入…'); fl.id='prFlag'; h2.appendChild(fl);
    s2.appendChild(h2);
    const ta=document.createElement('textarea');
    ta.className='pin'; ta.spellcheck=false; ta.id='prBox'; ta.placeholder='载入…';
    s2.appendChild(ta);
    const bar=el('div','bar2');
    const bSave=el('button','btn','保存提示词');
    const bAuto=el('button','btn','恢复自动拼装');
    const bGen=el('button','btn','保存并重出这张');
    bar.append(bSave,bAuto,bGen);
    bar.appendChild(el('span','flag','640 字以内更稳；改完保存，重出与批量出图都用这一稿'));
    s2.appendChild(bar);
    wrap.appendChild(s2);

    let PR=pr;
    const paint=(r)=>{
      if(!r) return; PR=r;
      fl.textContent=(r.edited?'人工改写 · ':'自动拼装 · ')+(r.chars||0)+' 字';
      fl.style.color=r.edited?'#e0a55a':'';
    };
    if(pr){ ta.value=pr.prompt||''; }
    else { ta.placeholder='提示词读取失败'; }
    paint(pr);
    const save=()=>sayJSON('/api/prompt',{p:P,kind:kind,name:name,text:ta.value}).then(r=>{
      if(!r||!r.ok){ alert((r&&r.error)||'保存失败'); return null; }
      paint(r); return r;
    }).catch(()=>{ alert('保存失败'); return null; });
    bSave.onclick=async()=>{ bSave.disabled=true; const r=await save(); bSave.disabled=false;
      if(r) toast('提示词已保存'); };
    bAuto.onclick=async()=>{
      bAuto.disabled=true;
      let r=null;
      try{ r=await sayJSON('/api/prompt',{p:P,kind:kind,name:name,text:''}); }catch(e){}
      bAuto.disabled=false;
      if(!r||!r.ok){ alert((r&&r.error)||'恢复失败'); return; }
      ta.value=r.auto||''; paint(r); toast('已恢复自动拼装（按视觉设定生成）');
    };
    bGen.onclick=async()=>{
      bGen.disabled=true; bGen.textContent='提交中';
      const r=await save();
      if(!r){ bGen.disabled=false; bGen.textContent='保存并重出这张'; return; }
      const d=await sayJSON('/api/asset_gen',{p:P,kind:kind,name:name}).catch(()=>null);
      bGen.disabled=false; bGen.textContent='保存并重出这张';
      if(d&&d.ok){ toast(d.dup?'已有同张在排队':'已排进作业队列，出完自动刷新'); watchAssets(); }
      else alert((d&&d.error)||'提交失败');
    };

    /* ③ 图 + 版本 + 引用 */
    const s3=el('div','sec');
    const s4=el('div','adet');
    const colA=el('div','');
    if(a.url){ const im=document.createElement('img'); im.src=a.url; im.alt=a.name||name; colA.appendChild(im); }
    else colA.appendChild(el('div','muted','未出定妆图'));
    colA.appendChild(el('div','kv','版本 '+esc(a.version||'—')+' · sha1 '+esc(a.sha1||'—')+' · 被用 '+refs.length+' 镜'));
    const colB=el('div','');
    colB.appendChild(el('div','kv','版本历史'));
    const histBox=el('div','refs',hist.length?hist.map(h=>esc(h.v)+' · '+esc(h.at||'')+' · '+esc(h.sha1||'')).join('\n'):'无');
    histBox.style.cssText='white-space:pre-wrap;max-height:120px;overflow:auto;border:1px solid #242424;border-radius:6px;padding:6px 8px';
    colB.appendChild(histBox);
    colB.appendChild(el('div','kv','引用镜头（共 '+refs.length+' 镜，多时可滚动）'));
    const refBox=el('div','refs',refs.length?refs.map(x=>esc(x.ep+' '+String(x.shot||''))+(x.refs==='frame'?'（画面描述命中）':'')).join('　'):'还没有镜头用到它');
    refBox.style.cssText='white-space:pre-wrap;max-height:170px;overflow:auto;border:1px solid #242424;border-radius:6px;padding:6px 8px';
    colB.appendChild(refBox);
    s4.append(colA,colB); s3.appendChild(s4); wrap.appendChild(s3);

    const back=el('button','btn','← 返回资产库'); back.onclick=()=>openAssetsPage(); wrap.appendChild(back);

    j('/api/looks?p='+encodeURIComponent(P)+qs).then(L=>{
      const box=document.getElementById('lookList'); if(!box) return;
      box.innerHTML=''; const looks=L.looks||[];
      if(!looks.length){ box.appendChild(el('div','muted','这条资产还没有造型条目（可先跑 assets_extract.py）')); return; }
      looks.forEach(lk=>{
        const row=el('div','');
        row.style.cssText='display:flex;gap:8px;align-items:flex-start;margin:6px 0';
        const nm=el('span','',(lk.id||lk.name)+(lk.exists?'':' ⚠缺图')); nm.style.cssText='width:110px;flex:none;padding-top:6px';
        const eps=document.createElement('input'); eps.value=(lk.eps||[]).join(','); eps.placeholder='如 E05 或 E03-E06 或 *';
        eps.style.cssText='width:110px;flex:none;background:#fff;color:#222;border:1px solid #d5d5d5;border-radius:6px;padding:5px 6px';
        const ds=document.createElement('textarea'); ds.value=lk.desc||''; ds.placeholder='这一套的服装/陈设描述';
        ds.rows=2; ds.spellcheck=false;
        ds.style.cssText='flex:1;min-width:200px;background:#fff;color:#222;border:1px solid #d5d5d5;border-radius:6px;'+
          'padding:6px 7px;font:13px/1.6 inherit;resize:vertical;min-height:44px';
        const b=document.createElement('button'); b.className='btn'; b.textContent='存'; b.style.cssText='flex:none;padding:4px 10px';
        b.onclick=async()=>{
          try{
            const rj=await sayJSON('/api/asset_look',{p:P,kind:kind,name:name,look:lk.id,eps:eps.value,desc:ds.value});
            if(rj&&rj.ok){ b.textContent='已存'; setTimeout(()=>b.textContent='存',1200); }
            else alert((rj&&rj.error)||'保存失败');
          }catch(e){ alert('保存失败'); }
        };
        row.append(nm,eps,ds,b); box.appendChild(row);
      });
      box.appendChild(el('div','muted','同集多个造型时以镜头里 looks 的指定优先。'));
    }).catch(()=>{});
  });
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

/* ---------- 拼合：分集 / 全剧 ---------- */
let STITCH = null, stitchT0 = 0;

async function stitchAct(op, ep){
  if(!P) return toast('还没选项目');
  if(!ep) return toast('先选一集');
  const tier = op === 'stitch_preview' ? '预览' : '正式';
  const who = ep === 'ALL' ? '全剧' : ('EP' + String(ep).slice(1));
  try{
    const r = await fetch('/api/action', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({p:P, op, ep})});
    const d = await r.json();
    if(!d.ok){
      if(d.missing && d.missing.length){
        toast(tier+'还差 '+d.missing.length+' 集，没法拼整片');
        return modalMissing(tier, d.missing);
      }
      return toast(d.error || '提交失败');
    }
    toast(tier+'拼合已开始：'+who+' · 不占 GPU 队列，十几秒到几分钟');
    [3000, 9000, 20000, 40000].forEach(ms => setTimeout(()=>loadStitch(true), ms));
  }catch(e){ toast('提交失败'); }
}

function modalMissing(tier, missing){
  const box = document.getElementById('allFilm');
  if(box) box.insertAdjacentHTML('beforeend',
    '<span class="miss" style="margin-left:8px">缺'+tier+'：'+missing.join('、')+'</span>');
  toast('缺 '+missing.length+' 集'+tier+'成片：'+missing.slice(0,6).join('、')+(missing.length>6?'…':''));
}

function fmtMin(sec){ return sec ? (sec / 60).toFixed(1) + ' 分钟' : '—'; }
function fmtSize(n){ return n ? (n/1048576).toFixed(1) + ' MB' : ''; }

/* 全剧情报：优先读拼合时落下的 json（全剧_预览/全剧_正式），没有记录才退回现场算的时长 */
function filmMeta(meta, fallbackSec){
  meta = meta || {};
  const p = [];
  const sec = meta.seconds || fallbackSec || 0;
  if(sec) p.push(fmtMin(sec));
  const n = meta.ep_count || (meta.episodes ? meta.episodes.length : 0);
  if(n) p.push(n + ' 集');
  if(meta.size) p.push(fmtSize(meta.size));
  if(meta.created) p.push(meta.created.slice(5,16) + ' 生成');
  return p.join(' · ');
}

function renderStitch(s){
  const box = document.getElementById('allFilm');
  if(!box) return;
  const sep = '<span style="opacity:.3">|</span>';
  const out = [];
  const ready = n => n >= s.main_total;
  out.push('<span class="' + (ready(s.preview_ready) ? '' : 'miss') + '">预览整片 '+s.preview_ready+'/'+s.main_total+' 集</span>');
  out.push('<span class="' + (ready(s.final_ready) ? '' : 'miss') + '">成片 '+s.final_ready+'/'+s.main_total+' 集</span>');
  if(s.film_preview){
    out.push('<span>全剧预览 '+filmMeta(s.film_preview_meta, s.film_preview_sec)+'</span>');
    out.push('<a href="#" data-play="'+s.film_preview+'" data-title="全剧 预览整片">看整片</a>');
    out.push('<a href="'+s.film_preview+'" download="全剧_预览.mp4">下载</a>');
  }
  if(s.film_final){
    out.push('<span>全剧成片 '+filmMeta(s.film_final_meta, s.film_final_sec)+'</span>');
    out.push('<a href="#" data-play="'+s.film_final+'" data-title="全剧 正式整片">看整片</a>');
    out.push('<a href="'+s.film_final+'" download="全剧_正式.mp4">下载</a>');
  }
  if(!s.film_preview && !s.film_final) out.push('<span>整片还没拼</span>');
  if(s.busy && Object.keys(s.busy).length)
    out.push('<span style="color:#ffd479">拼合中：'+Object.values(s.busy).join('、')+'</span>');
  if(s.missing_preview && s.missing_preview.length && s.missing_preview.length <= 6)
    out.push('<span class="miss">缺预览 '+s.missing_preview.join('、')+'</span>');
  if(s.missing_final && s.missing_final.length && s.missing_final.length <= 6)
    out.push('<span class="miss">缺成片 '+s.missing_final.join('、')+'</span>');
  box.innerHTML = out.join(sep);
  box.querySelectorAll('a[data-play]').forEach(a=>{
    a.onclick = e => { e.preventDefault(); videoModal(a.dataset.title || '整片', a.dataset.play); };
  });
}

async function loadStitch(force){
  if(!P) return;
  if(!force && Date.now() - stitchT0 < 15000) return;
  stitchT0 = Date.now();
  try{
    const s = await j('/api/stitch?p=' + encodeURIComponent(P));
    if(s && s.ok){
      STITCH = s; renderStitch(s);
      // 拼合状态会带来「本集已拼」的时长，重新拉一次当前集让那行跟着更新
      if(EP) loadEp(EP);
    }
  }catch(e){}
}

document.getElementById('allStitchP').onclick = () => stitchAct('stitch_preview', 'ALL');
document.getElementById('allStitchF').onclick = () => stitchAct('stitch_final', 'ALL');

document.getElementById('stop').onclick=()=>act('stop');
document.getElementById('refresh').onclick=()=>loadAll();
document.getElementById('sysBtn').onclick=()=>openSysInfo();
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