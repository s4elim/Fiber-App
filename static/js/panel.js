/* ক্যাবল লাইন + TJ প্যানেল */
const COLOR_HEX = {
  Blue: '#1e63ff', Orange: '#ff8c1a', Green: '#1fa84f', Brown: '#8b5a2b',
  Slate: '#708090', White: '#f5f5f5', Red: '#e53935', Black: '#222222',
  Yellow: '#f4d21f', Violet: '#8e44ad', Rose: '#ff7eb6', Aqua: '#18c7c7'
};
const DARK_COLORS = ['Blue', 'Green', 'Brown', 'Slate', 'Red', 'Black', 'Violet'];
const CORE_COUNTS = [1, 2, 4, 6, 12, 24];
const SPLITTER_TYPES = ['1:2', '1:4', '1:8', '1:16', '1:32', '1:64'];
const fg = color => DARK_COLORS.includes(color) ? '#fff' : '#000';
const portName = (no, color) => color + (no > 12 ? ' • সেট ' + Math.ceil(no / 12) : '');
const fmtDist = d => d >= 1000 ? (d / 1000).toFixed(1) + ' কিমি' : d + ' মি';

const linkLayer = L.layerGroup().addTo(map);
const panel = document.getElementById('panel');
let current = null;   // {nodeId, data, near, sel, psel, open:Set}
const picked = {};    // রঙিন সার্কেল বাছাইয়ের মান

/* ---------- ম্যাপে ক্যাবল লাইন (শুধু স্ক্রিনের অংশ) ---------- */
async function loadLinks() {
  if (map.getZoom() < MIN_ZOOM) { linkLayer.clearLayers(); return; }
  try {
    const links = await api('/api/links?bbox=' + bboxStr(0.25));
    linkLayer.clearLayers();
    links.forEach(l => {
      const line = L.polyline([l.a, l.b], {color: '#0a7c78', weight: 5, opacity: 0.85}).addTo(linkLayer);
      line.bindTooltip(`ক্যাবল ${l.code} • ${l.cores} কোর`, {sticky: true});
      line.on('click', ev => openLinkSheet(l, ev.latlng));
    });
  } catch (e) { toast(e.message, true); }
}

function openLinkSheet(l, ll) {
  const del = cfg.isAdmin ? `<button class="danger full" onclick="deleteLink(${l.id})">ক্যাবল মুছুন</button>` : '';
  openSheet(`<b>ক্যাবল ${esc(l.code)}</b>`,
    `<p>${esc(l.a_name)} ↔ ${esc(l.b_name)}</p><p class="sub">${l.cores} কোর</p>${del}`, {latlng: ll});
}

async function deleteLink(id) {
  if (!confirm('ক্যাবল ও তার সব জোড়া মুছে ফেলবেন?')) return;
  try {
    await api(`/api/links/${id}`, 'DELETE');
    closeSheet();
    await loadLinks();
    if (current) await openTjPanel(current.nodeId);
    toast('ক্যাবল মুছে ফেলা হয়েছে');
  } catch (e) { toast(e.message, true); }
}

/* ---------- সাব শিট (ডেক্সটপে ক্লিকের পাশে, মোবাইলে প্যানেলের ওপরে) ---------- */
function showSub(html, anchor) {
  subEl.innerHTML = html;
  subEl.hidden = false;
  subEl.style.top = '';
  subEl.style.maxHeight = '';
  if (isDesktop() && anchor) {
    const r = anchor.getBoundingClientRect();
    const top = Math.max(70, Math.min(r.top - 24, window.innerHeight - Math.min(subEl.offsetHeight, 420) - 12));
    subEl.style.top = top + 'px';
    subEl.style.maxHeight = (window.innerHeight - top - 12) + 'px';
  }
}

function markSel(k) {
  panel.querySelectorAll('.cd.sel').forEach(e => e.classList.remove('sel'));
  if (k) {
    const el = panel.querySelector(`[data-k="${k}"]`);
    if (el) el.classList.add('sel');
  }
}

function closeSub() {
  subEl.hidden = true;
  subEl.innerHTML = '';
  if (current) { current.sel = null; current.psel = null; markSel(null); }
}

function subHead(title, color) {
  const dot = color ? `<span class="dot big" style="background:${COLOR_HEX[color]}"></span>` : '';
  return `<div class="grab"><div class="ph"><div class="ttl">${dot}${title}</div>
    <button class="mini" onclick="closeSub()" aria-label="বন্ধ করুন">✕</button></div></div>`;
}

const opt = (title, body, open) =>
  `<details class="opt"${open ? ' open' : ''}><summary>${title}</summary><div class="body">${body}</div></details>`;

/* ---------- রঙিন সার্কেল বাছাই (ফ্রি = বাছা যায়, ব্যবহৃত = ✕) ---------- */
function pkDot(gid, value, color, used, label, text, cls) {
  return `<button type="button" class="cd pk${used ? ' x' : ''}${cls || ''}" data-g="${gid}"
    ${used ? 'disabled' : ''} style="background:${COLOR_HEX[color]};color:${fg(color)}"
    data-label="${esc(label)}" title="${esc(label)}"
    onclick="pickDot('${gid}','${value}',this)">${text}</button>`;
}

function pickDot(gid, value, el) {
  picked[gid] = value;
  document.querySelectorAll(`[data-g="${gid}"]`).forEach(b => b.classList.toggle('sel', b === el));
  const lab = document.getElementById('lab-' + gid);
  if (lab) lab.textContent = el.dataset.label;
}

const chosenHtml = gid => `<div class="chosen" id="lab-${gid}">কিছু বাছা হয়নি</div>`;

function coresPicker(gid, links, skip, prefix) {
  prefix = prefix || '';
  return links.map(l => `<div class="cap">ক্যাবল ${esc(l.fiber_code)} → ${esc(l.other_name)}</div>
    <div class="cdots">` + l.cores.map(c => {
      const used = c.status !== 'free' || !!c.here ||
        (skip && skip.link_id === l.link_id && skip.core_no === c.no);
      return pkDot(gid, `${prefix}${l.link_id}:${c.no}`, c.color, used,
        `ক্যাবল ${l.fiber_code} • কোর ${c.no} • ${c.color}`, c.no);
    }).join('') + `</div>`).join('');
}

function portsPicker(gid, splitters, prefix) {
  prefix = prefix || '';
  return splitters.map(sp => {
    let dots = '';
    sp.ports.forEach(p => {
      if (sp.ports.length > 12 && (p.no - 1) % 12 === 0) dots += `<div class="setcap">সেট ${Math.ceil(p.no / 12)}</div>`;
      dots += pkDot(gid, `${prefix}${sp.id}:${p.no}`, p.color, p.used,
        `${sp.label} (${sp.ratio}) • ${portName(p.no, p.color)}`, '', ' port' + (p.no > 12 ? ' r2' : ''));
    });
    return `<div class="cap">স্প্লিটার ${esc(sp.label)} (${sp.ratio})</div><div class="cdots">${dots}</div>`;
  }).join('');
}

/* ---------- প্যানেল খোলা/বন্ধ ---------- */
async function openTjPanel(nodeId) {
  try {
    const [data, near] = await Promise.all([
      api(`/api/nodes/${nodeId}/cores`),
      api(`/api/nodes/near?node=${nodeId}&types=tj,olt&limit=30`)
    ]);
    const same = current && current.nodeId === nodeId;
    if (current) closeSub();
    closeSheet();
    current = {nodeId, data, near, sel: null, psel: null, open: same ? current.open : new Set()};
    if (nodeData[nodeId]) nodeData[nodeId].splitters = data.splitters.map(s => s.ratio);
    panel.hidden = false;
    renderPanel(!same);
  } catch (e) { toast(e.message, true); }
}

function closePanel() {
  closeSub();
  panel.hidden = true;
  panel.classList.remove('tall');
  current = null;
}
function togglePanelSize() { panel.classList.toggle('tall'); }

function describeTo(h) {
  if (h.to_splitter) return `স্প্লিটার ${esc(h.splitter_label || '')} এর ইনপুট`;
  if (h.port_id) return `স্প্লিটার ${esc(h.splitter_label)} • ${portName(h.port_no, h.port_color)}`;
  if (h.customer_id) return 'কাস্টমার ' + esc(h.customer_name || '') + (h.onu_id ? ' • ONU ' + esc(h.onu_id) : '');
  if (h.to) return `ক্যাবল ${esc(h.to.fiber_code)} • কোর ${h.to.core_no} (${h.to.color})`;
  return '-';
}

/* ---------- প্যানেল আঁকা ---------- */
function renderPanel(reset) {
  const keep = panel.scrollTop;
  const {data} = current;
  const node = data.node;

  let h = `<div class="grab"><div class="ph">
      <div class="ttl"><b>${esc(node.name)}</b><span class="pill">${node.type === 'olt' ? 'OLT' : 'TJ'}</span></div>
      <div class="ph-btns">
        <button class="mini expand-btn" onclick="togglePanelSize()" aria-label="বড় বা ছোট করুন">⤢</button>
        <button class="mini" onclick="closePanel()" aria-label="বন্ধ করুন">✕</button>
      </div></div></div>`;

  h += `<h4 class="sec">ক্যাবল</h4>`;
  if (!data.links.length) h += `<p class="sub">এখনো কোনো ক্যাবল নেই।</p>`;
  data.links.forEach(l => { h += cableHtml(l); });
  h += opt('নতুন ক্যাবল যোগ করুন', hopForm());

  if (node.type === 'tj') {
    h += `<h4 class="sec">স্প্লিটার</h4>`;
    if (!data.splitters.length) h += `<p class="sub">এই TJ-তে কোনো স্প্লিটার নেই।</p>`;
    data.splitters.forEach(sp => { h += splitterHtml(sp); });
    h += opt('নতুন স্প্লিটার যোগ করুন',
      `<div class="inline-form"><label>ধরন
         <select id="spl-new">${SPLITTER_TYPES.map(t => `<option value="${t}">${t}</option>`).join('')}</select></label>
       <button onclick="addSplitter()">যোগ করুন</button></div>`);
  }

  panel.innerHTML = h;
  panel.scrollTop = reset ? 0 : keep;
}

/* ---------- নতুন ক্যাবল ফর্ম (কম লেখার জন্য কোড বাটন সহ) ---------- */
const nearOptions = rows => rows.map(n =>
  `<option value="${n.id}">${esc(n.name)} • ${fmtDist(n.d)}${n.type === 'olt' ? ' • OLT' : ''}</option>`).join('');

function hopForm() {
  const {near, data} = current;
  if (!near.length) return `<p class="sub">আগে ম্যাপে আরেকটি TJ যোগ করুন।</p>`;

  const codes = [];
  data.links.forEach(l => {
    if (!codes.some(c => c.code === l.fiber_code)) codes.push({code: l.fiber_code, cores: l.core_count, tag: ''});
  });
  let last = null;
  try { last = localStorage.getItem('lastCode'); } catch (e) {}
  if (last && !codes.some(c => c.code === last)) codes.push({code: last, cores: 0, tag: ' সর্বশেষ'});
  const chips = codes.map(c =>
    `<button type="button" class="mini" onclick="useCode('${esc(c.code)}',${c.cores})">${esc(c.code)}
     <span class="sub">${c.cores ? '(' + c.cores + ' কোর)' : '(' + c.tag.trim() + ')'}</span></button>`).join('');

  return `<label>কোন পয়েন্টে যাবে
            <input id="hop-q" type="search" placeholder="নাম লিখে খুঁজুন (না পেলে)" oninput="hopSearch()" autocomplete="off">
            <select id="hop-to">${nearOptions(near)}</select></label>
          ${chips ? `<div class="cap">একই ক্যাবল চালিয়ে গেলে ট্যাপ করুন</div><div class="chipsrow">${chips}</div>` : ''}
          <div class="two">
            <label>ফাইবার কোড <input id="hop-code" inputmode="numeric" pattern="[0-9]*" placeholder="123456"></label>
            <label>কোর <select id="hop-cores">${CORE_COUNTS.map(n =>
              `<option ${n === 12 ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
          </div>
          <button class="primary" onclick="addHop()">ক্যাবল যোগ করুন</button>`;
}

function useCode(code, cores) {
  document.getElementById('hop-code').value = code;
  if (cores) document.getElementById('hop-cores').value = String(cores);
}

let hopTimer;
function hopSearch() {
  clearTimeout(hopTimer);
  hopTimer = setTimeout(async () => {
    const q = document.getElementById('hop-q').value.trim();
    try {
      const rows = await api(`/api/nodes/near?node=${current.nodeId}&types=tj,olt&limit=30&q=${encodeURIComponent(q)}`);
      document.getElementById('hop-to').innerHTML =
        rows.length ? nearOptions(rows) : '<option value="">কিছু পাওয়া যায়নি</option>';
    } catch (e) { toast(e.message, true); }
  }, 300);
}

/* ---------- ক্যাবল: নাম দেখায়, ট্যাপ করলে ছোট সার্কেল খোলে ---------- */
const dots = arr => `<div class="cdots">${arr.join('')}</div>`;

function coreDot(l, c) {
  const cls = c.status !== 'free' ? ' bad' : (c.here ? ' x' : '');
  return `<button class="cd${cls}" data-k="c:${l.link_id}:${c.no}"
    style="background:${COLOR_HEX[c.color]};color:${fg(c.color)}"
    aria-label="কোর ${c.no} ${c.color}" onclick="pickCore(${l.link_id},${c.no},this)">${c.no}</button>`;
}

function cableHtml(l) {
  const key = 'c' + l.link_id;
  const free = l.cores.filter(c => c.status === 'free' && !c.here);
  const rest = l.cores.filter(c => c.status !== 'free' || c.here);
  let h = `<div class="cab${current.open.has(key) ? ' open' : ''}" id="cab-${key}">
    <button class="cab-h" onclick="toggleCab('${key}')"><span class="t">
      <b>ক্যাবল ${esc(l.fiber_code)}</b>
      <span class="sub">→ ${esc(l.other_name)} • ${free.length} ফ্রি / ${l.core_count}</span></span></button>
    <div class="cab-b"><div class="cap">ফ্রি</div>`;
  h += free.length ? dots(free.map(c => coreDot(l, c))) : `<div class="sub">কোনো ফ্রি কোর নেই</div>`;
  if (rest.length) h += `<div class="cap">ব্যবহৃত / সমস্যা</div>` + dots(rest.map(c => coreDot(l, c)));
  return h + `</div></div>`;
}

/* ---------- স্প্লিটার: পোর্টে সংখ্যা নেই, শুধু রং ---------- */
function splitterHtml(sp) {
  const key = 's' + sp.id;
  const free = sp.ports.filter(p => !p.used);
  const used = sp.ports.filter(p => p.used);
  const portDot = p => `<button class="cd port${p.used ? ' x' : ''}${p.no > 12 ? ' r2' : ''}" data-k="p:${sp.id}:${p.no}"
    style="background:${COLOR_HEX[p.color]};color:${fg(p.color)}" title="${esc(portName(p.no, p.color))}"
    aria-label="${esc(portName(p.no, p.color))}" onclick="pickPort(${sp.id},${p.no},this)"></button>`;

  let h = `<div class="cab spl${current.open.has(key) ? ' open' : ''}" id="cab-${key}">
    <button class="cab-h" onclick="toggleCab('${key}')"><span class="t">
      <b>স্প্লিটার ${esc(sp.label)} • ${sp.ratio}</b>
      <span class="sub">${sp.input ? 'ইনপুট যুক্ত' : 'ইনপুট নেই'} • ${free.length} ফ্রি পোর্ট</span></span></button>
    <div class="cab-b"><div class="cap">ইনপুট</div>`;

  if (sp.input) {
    h += dots([`<button class="cd x" data-k="i:${sp.id}"
      style="background:${COLOR_HEX[sp.input.color]};color:${fg(sp.input.color)}"
      aria-label="ইনপুট কোর ${sp.input.core_no}" onclick="pickInput(${sp.id},this)">${sp.input.core_no}</button>`]);
  } else {
    h += `<div class="sub">নেই। ক্যাবলের একটি ফ্রি কোর ট্যাপ করে "স্প্লিটারের ইনপুট" বেছে নিন।</div>`;
  }
  h += `<div class="cap">ফ্রি পোর্ট</div>` +
       (free.length ? dots(free.map(portDot)) : `<div class="sub">কোনো ফ্রি পোর্ট নেই</div>`);
  if (used.length) h += `<div class="cap">ব্যবহৃত পোর্ট</div>` + dots(used.map(portDot));
  return h + `<button class="mini danger del-spl" onclick="deleteSplitter(${sp.id})">এই স্প্লিটার মুছুন</button></div></div>`;
}

function toggleCab(key) {
  const el = document.getElementById('cab-' + key);
  if (!el) return;
  const on = el.classList.toggle('open');
  if (on) current.open.add(key); else current.open.delete(key);
}

/* ---------- সার্কেলে ট্যাপ করলে সাব শিট ---------- */
function resetPicks() { picked.tgt = picked.prt = picked.pcore = null; }

function pickCore(linkId, coreNo, anchor) {
  const l = current.data.links.find(x => x.link_id === linkId);
  const c = l && l.cores.find(x => x.no === coreNo);
  if (!c) return;
  current.sel = {link_id: linkId, core_no: coreNo};
  current.psel = null;
  resetPicks();
  markSel(`c:${linkId}:${coreNo}`);
  const title = `<b>ক্যাবল ${esc(l.fiber_code)} • কোর ${c.no}</b> <span class="sub">${c.color}</span>`;

  if (c.status !== 'free') {
    showSub(subHead(title, c.color) +
      `<div class="info"><div class="sub">অবস্থা</div><div>${c.status === 'cut' ? 'কাটা' : 'নষ্ট'}</div></div>
       <button class="full" onclick="setStatus('free',${linkId},${c.no})">ঠিক হয়েছে (ফ্রি করুন)</button>`, anchor);
  } else if (c.here) {
    const undo = c.here.port_id ? `unlinkPort(${c.here.port_id})` : `unsplice(${c.here.splice_id})`;
    showSub(subHead(title, c.color) +
      `<div class="info"><div class="sub">যুক্ত আছে</div><div>${describeTo(c.here)}</div></div>
       <button class="danger full" onclick="${undo}">খুলুন</button>`, anchor);
  } else {
    showSub(freeCoreSub(l, c, title), anchor);
  }
}

function freeCoreSub(l, c, title) {
  const {data} = current;
  let h = subHead(title, c.color) + `<div class="sub">এই কোর দিয়ে কী করবেন?</div>`;

  h += opt('অন্য কোরের সাথে জোড়া দিন',
    coresPicker('tgt', data.links, current.sel) + chosenHtml('tgt') +
    `<button class="primary" onclick="doSplice()">জোড়া দিন</button>`, true);

  if (data.splitters.length) {
    const noInput = data.splitters.filter(sp => !sp.input);
    h += opt('স্প্লিটারের ইনপুট বানান', noInput.length
      ? noInput.map(sp => `<button class="full" onclick="doSplice(${sp.id})">${esc(sp.label)} (${sp.ratio}) এর ইনপুট</button>`).join('')
      : `<p class="sub">সব স্প্লিটারের ইনপুট দেওয়া আছে।</p>`);

    h += opt('স্প্লিটারের আউটপুটে দিন',
      portsPicker('prt', data.splitters) + chosenHtml('prt') +
      `<button class="primary" onclick="linkCoreToPort()">পোর্টে যুক্ত করুন</button>`);
  }

  h += opt('সমস্যা: কাটা / নষ্ট',
    `<button class="danger full" onclick="setStatus('cut',${l.link_id},${c.no})">কাটা চিহ্নিত করুন</button>
     <button class="danger full" onclick="setStatus('damaged',${l.link_id},${c.no})">নষ্ট চিহ্নিত করুন</button>`);
  return h;
}

function pickPort(sid, no, anchor) {
  const sp = current.data.splitters.find(x => x.id === sid);
  const p = sp && sp.ports.find(x => x.no === no);
  if (!p) return;
  current.psel = {sid, no};
  current.sel = null;
  resetPicks();
  markSel(`p:${sid}:${no}`);
  const title = `<b>স্প্লিটার ${esc(sp.label)}</b> <span class="sub">${esc(portName(p.no, p.color))}</span>`;

  if (p.used) {
    let where = '-';
    if (p.customer) where = 'কাস্টমার ' + esc(p.customer) + (p.onu ? ' • ONU ' + esc(p.onu) : '');
    else if (p.to) where = `ক্যাবল ${esc(p.to.fiber_code)} • কোর ${p.to.core_no} (${p.to.color})`;
    showSub(subHead(title, p.color) +
      `<div class="info"><div class="sub">যুক্ত আছে</div><div>${where}</div></div>
       <button class="danger full" onclick="unlinkPort(${p.port_id})">খুলুন</button>`, anchor);
    return;
  }
  showSub(subHead(title, p.color) +
    `<div class="sub">এই পোর্ট কোন কোরে যাবে?</div>` +
    coresPicker('pcore', current.data.links, null) + chosenHtml('pcore') +
    `<button class="primary" onclick="linkPortToCore()">কোরে যুক্ত করুন</button>
     <p class="sub">কাস্টমারকে সরাসরি দিতে কাস্টমারের পিন থেকে "কানেকশন" চাপুন।</p>`, anchor);
}

function pickInput(sid, anchor) {
  const sp = current.data.splitters.find(x => x.id === sid);
  if (!sp || !sp.input) return;
  current.sel = null;
  current.psel = null;
  markSel(`i:${sid}`);
  showSub(subHead(`<b>স্প্লিটার ${esc(sp.label)} • ইনপুট</b> <span class="sub">${sp.input.color}</span>`, sp.input.color) +
    `<div class="info"><div class="sub">যুক্ত আছে</div>
       <div>ক্যাবল ${esc(sp.input.fiber_code)} • কোর ${sp.input.core_no} (${sp.input.color})</div></div>
     <button class="danger full" onclick="unsplice(${sp.input.splice_id})">খুলুন</button>`, anchor);
}

/* ---------- সার্ভারে পাঠানো ---------- */
async function refreshPanel(okMsg) {
  toast(okMsg);
  closeSub();
  await openTjPanel(current.nodeId);
}

async function doSplice(splitterId) {
  const {nodeId, sel} = current;
  const body = {node_id: nodeId, link_a: sel.link_id, core_a: sel.core_no};
  if (splitterId) {
    body.to_splitter = true;
    body.splitter_id = splitterId;
  } else {
    if (!picked.tgt) return toast('কোন কোরের সাথে জোড়া হবে সেটা বাছুন', true);
    const v = picked.tgt.split(':');
    body.link_b = +v[0];
    body.core_b = +v[1];
  }
  try { await api('/api/splice', 'POST', body); await refreshPanel('জোড়া সেভ হয়েছে'); }
  catch (e) { toast(e.message, true); }
}

async function unsplice(id) {
  try { await api(`/api/splice/${id}`, 'DELETE'); await refreshPanel('খুলে ফেলা হয়েছে'); }
  catch (e) { toast(e.message, true); }
}

async function setStatus(status, linkId, coreNo) {
  try {
    await api('/api/core/status', 'POST', {link_id: linkId, core_no: coreNo, status});
    await refreshPanel('সেভ হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function linkCoreToPort() {
  if (!picked.prt) return toast('কোন পোর্টে যাবে সেটা বাছুন', true);
  const v = picked.prt.split(':').map(Number);
  const {sel} = current;
  try {
    await api(`/api/splitters/${v[0]}/ports/${v[1]}/link`, 'POST',
              {link_id: sel.link_id, core_no: sel.core_no});
    await refreshPanel('পোর্টে যুক্ত হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function linkPortToCore() {
  if (!picked.pcore) return toast('কোন কোরে যাবে সেটা বাছুন', true);
  const v = picked.pcore.split(':').map(Number);
  const {psel} = current;
  try {
    await api(`/api/splitters/${psel.sid}/ports/${psel.no}/link`, 'POST',
              {link_id: v[0], core_no: v[1]});
    await refreshPanel('পোর্ট যুক্ত হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function unlinkPort(id) {
  try { await api(`/api/splitter-ports/${id}`, 'DELETE'); await refreshPanel('খুলে ফেলা হয়েছে'); }
  catch (e) { toast(e.message, true); }
}

async function addSplitter() {
  try {
    await api(`/api/nodes/${current.nodeId}/splitters`, 'POST',
              {ratio: document.getElementById('spl-new').value});
    await refreshPanel('স্প্লিটার যোগ হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function deleteSplitter(id) {
  if (!confirm('এই স্প্লিটার মুছে ফেলবেন?')) return;
  try { await api(`/api/splitters/${id}`, 'DELETE'); await refreshPanel('স্প্লিটার মোছা হয়েছে'); }
  catch (e) { toast(e.message, true); }
}

async function addHop() {
  const to = +document.getElementById('hop-to').value;
  const code = document.getElementById('hop-code').value.trim();
  if (!to) return toast('পরের পয়েন্ট বাছুন', true);
  try {
    await api('/api/links', 'POST', {
      from_node: current.nodeId, to_node: to, fiber_code: code,
      core_count: +document.getElementById('hop-cores').value
    });
    try { localStorage.setItem('lastCode', code); } catch (e) {}
    await loadLinks();
    await refreshPanel('ক্যাবল যোগ হয়েছে');
  } catch (e) { toast(e.message, true); }
}