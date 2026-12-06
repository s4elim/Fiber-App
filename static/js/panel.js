/* Cable lain + TJ pjanel */
const COLOR_HEX = {
  Blue: '#1e63ff', Orange: '#ff8c1a', Green: '#1fa84f', Brown: '#8b5a2b',
  Slate: '#708090', White: '#f5f5f5', Red: '#e53935', Black: '#222222',
  Yellow: '#f4d21f', Violet: '#8e44ad', Rose: '#ff7eb6', Aqua: '#18c7c7'
};
const DARK_COLORS = ['Blue', 'Green', 'Brown', 'Slate', 'Red', 'Black', 'Violet'];
const CORE_COUNTS = [1, 2, 4, 6, 12, 24];
const SPLITTER_TYPES = ['1:2', '1:4', '1:8', '1:16', '1:32', '1:64'];
const fg = color => DARK_COLORS.includes(color) ? '#fff' : '#000';
const portName = (no, color) => color + (no > 12 ? ' • Set ' + Math.ceil(no / 12) : '');
const fmtDist = d => d >= 1000 ? (d / 1000).toFixed(1) + ' kimi' : d + ' mi';

const linkLayer = L.layerGroup().addTo(map);
const panel = document.getElementById('panel');
let current = null;   // {nodeId, data, near, sel, psel, open:Set}
const picked = {};    // Selected colored circle values

/* ---------- Cable lines on the map (screen area only) ---------- */
async function loadLinks() {
  if (map.getZoom() < MIN_ZOOM) { linkLayer.clearLayers(); return; }
  try {
    const links = await api('/api/links?bbox=' + bboxStr(0.25));
    linkLayer.clearLayers();
    links.forEach(l => {
      const line = L.polyline([l.a, l.b], {color: '#0a7c78', weight: 5, opacity: 0.85}).addTo(linkLayer);
      line.bindTooltip(`Cable ${l.code} • ${l.cores} Core`, {sticky: true});
      line.on('click', ev => openLinkSheet(l, ev.latlng));
    });
  } catch (e) { toast(e.message, true); }
}

function openLinkSheet(l, ll) {
  const del = cfg.isAdmin ? `<button class="danger full" onclick="deleteLink(${l.id})">Delete Cable</button>` : '';
  openSheet(`<b>Cable ${esc(l.code)}</b>`,
    `<p>${esc(l.a_name)} ↔ ${esc(l.b_name)}</p><p class="sub">${l.cores} Core</p>${del}`, {latlng: ll});
}

async function deleteLink(id) {
  if (!confirm('Delete the cable and all of its splices?')) return;
  try {
    await api(`/api/links/${id}`, 'DELETE');
    closeSheet();
    await loadLinks();
    if (current) await openTjPanel(current.nodeId);
    toast('Cable Deleted');
  } catch (e) { toast(e.message, true); }
}

/* ---------- sab shit (dekstpe kliker pashe, mobaile pjaneler opre) ---------- */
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
    <button class="mini" onclick="closeSub()" aria-label="Close">✕</button></div></div>`;
}

const opt = (title, body, open) =>
  `<details class="opt"${open ? ' open' : ''}><summary>${title}</summary><div class="body">${body}</div></details>`;

/* ---------- Color-circle selection (free selectable, used marked ✕) ---------- */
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

const chosenHtml = gid => `<div class="chosen" id="lab-${gid}">Nothing selected</div>`;

function coresPicker(gid, links, skip, prefix) {
  prefix = prefix || '';
  return links.map(l => `<div class="cap">Cable ${esc(l.fiber_code)} → ${esc(l.other_name)}</div>
    <div class="cdots">` + l.cores.map(c => {
      const used = c.status !== 'free' || !!c.here ||
        (skip && skip.link_id === l.link_id && skip.core_no === c.no);
      return pkDot(gid, `${prefix}${l.link_id}:${c.no}`, c.color, used,
        `Cable ${l.fiber_code} • Core ${c.no} • ${c.color}`, c.no);
    }).join('') + `</div>`).join('');
}

function portsPicker(gid, splitters, prefix) {
  prefix = prefix || '';
  return splitters.map(sp => {
    let dots = '';
    sp.ports.forEach(p => {
      if (sp.ports.length > 12 && (p.no - 1) % 12 === 0) dots += `<div class="setcap">Set ${Math.ceil(p.no / 12)}</div>`;
      dots += pkDot(gid, `${prefix}${sp.id}:${p.no}`, p.color, p.used,
        `${sp.label} (${sp.ratio}) • ${portName(p.no, p.color)}`, '', ' port' + (p.no > 12 ? ' r2' : ''));
    });
    return `<div class="cap">Splitter ${esc(sp.label)} (${sp.ratio})</div><div class="cdots">${dots}</div>`;
  }).join('');
}

/* ---------- pjanel khola/bndh ---------- */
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
  if (h.to_splitter) return `Splitter ${esc(h.splitter_label || '')} er Input`;
  if (h.port_id) return `Splitter ${esc(h.splitter_label)} • ${portName(h.port_no, h.port_color)}`;
  if (h.customer_id) return 'Customer ' + esc(h.customer_name || '') + (h.onu_id ? ' • ONU ' + esc(h.onu_id) : '');
  if (h.to) return `Cable ${esc(h.to.fiber_code)} • Core ${h.to.core_no} (${h.to.color})`;
  return '-';
}

/* ---------- pjanel aka ---------- */
function renderPanel(reset) {
  const keep = panel.scrollTop;
  const {data} = current;
  const node = data.node;

  let h = `<div class="grab"><div class="ph">
      <div class="ttl"><b>${esc(node.name)}</b><span class="pill">${node.type === 'olt' ? 'OLT' : 'TJ'}</span></div>
      <div class="ph-btns">
        <button class="mini expand-btn" onclick="togglePanelSize()" aria-label="Expand or collapse">⤢</button>
        <button class="mini" onclick="closePanel()" aria-label="Close">✕</button>
      </div></div></div>`;

  h += `<h4 class="sec">Cable</h4>`;
  if (!data.links.length) h += `<p class="sub">ekhno kono Cable None.</p>`;
  data.links.forEach(l => { h += cableHtml(l); });
  h += opt('Add a new cable', hopForm());

  if (node.type === 'tj') {
    h += `<h4 class="sec">Splitter</h4>`;
    if (!data.splitters.length) h += `<p class="sub">ei TJ-te kono Splitter None.</p>`;
    data.splitters.forEach(sp => { h += splitterHtml(sp); });
    h += opt('Add a new splitter',
      `<div class="inline-form"><label>Type
         <select id="spl-new">${SPLITTER_TYPES.map(t => `<option value="${t}">${t}</option>`).join('')}</select></label>
       <button onclick="addSplitter()">Add</button></div>`);
  }

  panel.innerHTML = h;
  panel.scrollTop = reset ? 0 : keep;
}

/* ---------- New Cable phrm (km lekhar jnj kod batn sh) ---------- */
const nearOptions = rows => rows.map(n =>
  `<option value="${n.id}">${esc(n.name)} • ${fmtDist(n.d)}${n.type === 'olt' ? ' • OLT' : ''}</option>`).join('');

function hopForm() {
  const {near, data} = current;
  if (!near.length) return `<p class="sub">Add another TJ to the map first.</p>`;

  const codes = [];
  data.links.forEach(l => {
    if (!codes.some(c => c.code === l.fiber_code)) codes.push({code: l.fiber_code, cores: l.core_count, tag: ''});
  });
  let last = null;
  try { last = localStorage.getItem('lastCode'); } catch (e) {}
  if (last && !codes.some(c => c.code === last)) codes.push({code: last, cores: 0, tag: ' srbEnd'});
  const chips = codes.map(c =>
    `<button type="button" class="mini" onclick="useCode('${esc(c.code)}',${c.cores})">${esc(c.code)}
     <span class="sub">${c.cores ? '(' + c.cores + ' Core)' : '(' + c.tag.trim() + ')'}</span></button>`).join('');

  return `<label>Destination point
            <input id="hop-q" type="search" placeholder="Name likhe khujun (if not found)" oninput="hopSearch()" autocomplete="off">
            <select id="hop-to">${nearOptions(near)}</select></label>
          ${chips ? `<div class="cap">Tap to continue the same cable</div><div class="chipsrow">${chips}</div>` : ''}
          <div class="two">
            <label>Fiber Code <input id="hop-code" inputmode="numeric" pattern="[0-9]*" placeholder="123456"></label>
            <label>Core <select id="hop-cores">${CORE_COUNTS.map(n =>
              `<option ${n === 12 ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
          </div>
          <button class="primary" onclick="addHop()">Add cable</button>`;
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
        rows.length ? nearOptions(rows) : '<option value="">Nothing found</option>';
    } catch (e) { toast(e.message, true); }
  }, 300);
}

/* ---------- Cable: Name dekhaj, tjap krle chhot sarkel khole ---------- */
const dots = arr => `<div class="cdots">${arr.join('')}</div>`;

function coreDot(l, c) {
  const cls = c.status !== 'free' ? ' bad' : (c.here ? ' x' : '');
  return `<button class="cd${cls}" data-k="c:${l.link_id}:${c.no}"
    style="background:${COLOR_HEX[c.color]};color:${fg(c.color)}"
    aria-label="Core ${c.no} ${c.color}" onclick="pickCore(${l.link_id},${c.no},this)">${c.no}</button>`;
}

function cableHtml(l) {
  const key = 'c' + l.link_id;
  const free = l.cores.filter(c => c.status === 'free' && !c.here);
  const rest = l.cores.filter(c => c.status !== 'free' || c.here);
  let h = `<div class="cab${current.open.has(key) ? ' open' : ''}" id="cab-${key}">
    <button class="cab-h" onclick="toggleCab('${key}')"><span class="t">
      <b>Cable ${esc(l.fiber_code)}</b>
      <span class="sub">→ ${esc(l.other_name)} • ${free.length} Free / ${l.core_count}</span></span></button>
    <div class="cab-b"><div class="cap">Free</div>`;
  h += free.length ? dots(free.map(c => coreDot(l, c))) : `<div class="sub">kono Free Core None</div>`;
  if (rest.length) h += `<div class="cap">Used / smsja</div>` + dots(rest.map(c => coreDot(l, c)));
  return h + `</div></div>`;
}

/* ---------- Splitter: no port numbers, only colors ---------- */
function splitterHtml(sp) {
  const key = 's' + sp.id;
  const free = sp.ports.filter(p => !p.used);
  const used = sp.ports.filter(p => p.used);
  const portDot = p => `<button class="cd port${p.used ? ' x' : ''}${p.no > 12 ? ' r2' : ''}" data-k="p:${sp.id}:${p.no}"
    style="background:${COLOR_HEX[p.color]};color:${fg(p.color)}" title="${esc(portName(p.no, p.color))}"
    aria-label="${esc(portName(p.no, p.color))}" onclick="pickPort(${sp.id},${p.no},this)"></button>`;

  let h = `<div class="cab spl${current.open.has(key) ? ' open' : ''}" id="cab-${key}">
    <button class="cab-h" onclick="toggleCab('${key}')"><span class="t">
      <b>Splitter ${esc(sp.label)} • ${sp.ratio}</b>
      <span class="sub">${sp.input ? 'Input jukt' : 'Input None'} • ${free.length} Free Port</span></span></button>
    <div class="cab-b"><div class="cap">Input</div>`;

  if (sp.input) {
    h += dots([`<button class="cd x" data-k="i:${sp.id}"
      style="background:${COLOR_HEX[sp.input.color]};color:${fg(sp.input.color)}"
      aria-label="Input Core ${sp.input.core_no}" onclick="pickInput(${sp.id},this)">${sp.input.core_no}</button>`]);
  } else {
    h += `<div class="sub">None. Cableer ekti Free Core tjap kre "Splitterer Input" bechhe nin.</div>`;
  }
  h += `<div class="cap">Free Port</div>` +
       (free.length ? dots(free.map(portDot)) : `<div class="sub">kono Free Port None</div>`);
  if (used.length) h += `<div class="cap">Used Port</div>` + dots(used.map(portDot));
  return h + `<button class="mini danger del-spl" onclick="deleteSplitter(${sp.id})">Delete this splitter</button></div></div>`;
}

function toggleCab(key) {
  const el = document.getElementById('cab-' + key);
  if (!el) return;
  const on = el.classList.toggle('open');
  if (on) current.open.add(key); else current.open.delete(key);
}

/* ---------- sarkele tjap krle sab shit ---------- */
function resetPicks() { picked.tgt = picked.prt = picked.pcore = null; }

function pickCore(linkId, coreNo, anchor) {
  const l = current.data.links.find(x => x.link_id === linkId);
  const c = l && l.cores.find(x => x.no === coreNo);
  if (!c) return;
  current.sel = {link_id: linkId, core_no: coreNo};
  current.psel = null;
  resetPicks();
  markSel(`c:${linkId}:${coreNo}`);
  const title = `<b>Cable ${esc(l.fiber_code)} • Core ${c.no}</b> <span class="sub">${c.color}</span>`;

  if (c.status !== 'free') {
    showSub(subHead(title, c.color) +
      `<div class="info"><div class="sub">Status</div><div>${c.status === 'cut' ? 'Cut' : 'Damaged'}</div></div>
       <button class="full" onclick="setStatus('free',${linkId},${c.no})">Resolved (Set Free)</button>`, anchor);
  } else if (c.here) {
    const undo = c.here.port_id ? `unlinkPort(${c.here.port_id})` : `unsplice(${c.here.splice_id})`;
    showSub(subHead(title, c.color) +
      `<div class="info"><div class="sub">Connected</div><div>${describeTo(c.here)}</div></div>
       <button class="danger full" onclick="${undo}">Disconnect</button>`, anchor);
  } else {
    showSub(freeCoreSub(l, c, title), anchor);
  }
}

function freeCoreSub(l, c, title) {
  const {data} = current;
  let h = subHead(title, c.color) + `<div class="sub">What would you like to do with this core?</div>`;

  h += opt('Splice with another core',
    coresPicker('tgt', data.links, current.sel) + chosenHtml('tgt') +
    `<button class="primary" onclick="doSplice()">Splice</button>`, true);

  if (data.splitters.length) {
    const noInput = data.splitters.filter(sp => !sp.input);
    h += opt('Create splitter input', noInput.length
      ? noInput.map(sp => `<button class="full" onclick="doSplice(${sp.id})">${esc(sp.label)} (${sp.ratio}) er Input</button>`).join('')
      : `<p class="sub">All splitter inputs are assigned.</p>`);

    h += opt('Connect to splitter output',
      portsPicker('prt', data.splitters) + chosenHtml('prt') +
      `<button class="primary" onclick="linkCoreToPort()">Connect to port</button>`);
  }

  h += opt('smsja: Cut / Damaged',
    `<button class="danger full" onclick="setStatus('cut',${l.link_id},${c.no})">Mark as cut</button>
     <button class="danger full" onclick="setStatus('damaged',${l.link_id},${c.no})">Mark as damaged</button>`);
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
  const title = `<b>Splitter ${esc(sp.label)}</b> <span class="sub">${esc(portName(p.no, p.color))}</span>`;

  if (p.used) {
    let where = '-';
    if (p.customer) where = 'Customer ' + esc(p.customer) + (p.onu ? ' • ONU ' + esc(p.onu) : '');
    else if (p.to) where = `Cable ${esc(p.to.fiber_code)} • Core ${p.to.core_no} (${p.to.color})`;
    showSub(subHead(title, p.color) +
      `<div class="info"><div class="sub">Connected</div><div>${where}</div></div>
       <button class="danger full" onclick="unlinkPort(${p.port_id})">Disconnect</button>`, anchor);
    return;
  }
  showSub(subHead(title, p.color) +
    `<div class="sub">ei Port kon Coree jabe?</div>` +
    coresPicker('pcore', current.data.links, null) + chosenHtml('pcore') +
    `<button class="primary" onclick="linkPortToCore()">Connect to core</button>
     <p class="sub">To connect directly to a customer, open the Customer pin and select Connection.</p>`, anchor);
}

function pickInput(sid, anchor) {
  const sp = current.data.splitters.find(x => x.id === sid);
  if (!sp || !sp.input) return;
  current.sel = null;
  current.psel = null;
  markSel(`i:${sid}`);
  showSub(subHead(`<b>Splitter ${esc(sp.label)} • Input</b> <span class="sub">${sp.input.color}</span>`, sp.input.color) +
    `<div class="info"><div class="sub">Connected</div>
       <div>Cable ${esc(sp.input.fiber_code)} • Core ${sp.input.core_no} (${sp.input.color})</div></div>
     <button class="danger full" onclick="unsplice(${sp.input.splice_id})">Disconnect</button>`, anchor);
}

/* ---------- sarbhare pathano ---------- */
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
    if (!picked.tgt) return toast('Select which core to splice with', true);
    const v = picked.tgt.split(':');
    body.link_b = +v[0];
    body.core_b = +v[1];
  }
  try { await api('/api/splice', 'POST', body); await refreshPanel('Splice saved'); }
  catch (e) { toast(e.message, true); }
}

async function unsplice(id) {
  try { await api(`/api/splice/${id}`, 'DELETE'); await refreshPanel('Disconnected'); }
  catch (e) { toast(e.message, true); }
}

async function setStatus(status, linkId, coreNo) {
  try {
    await api('/api/core/status', 'POST', {link_id: linkId, core_no: coreNo, status});
    await refreshPanel('Saved');
  } catch (e) { toast(e.message, true); }
}

async function linkCoreToPort() {
  if (!picked.prt) return toast('Select a destination port', true);
  const v = picked.prt.split(':').map(Number);
  const {sel} = current;
  try {
    await api(`/api/splitters/${v[0]}/ports/${v[1]}/link`, 'POST',
              {link_id: sel.link_id, core_no: sel.core_no});
    await refreshPanel('Connected to port');
  } catch (e) { toast(e.message, true); }
}

async function linkPortToCore() {
  if (!picked.pcore) return toast('Select a destination core', true);
  const v = picked.pcore.split(':').map(Number);
  const {psel} = current;
  try {
    await api(`/api/splitters/${psel.sid}/ports/${psel.no}/link`, 'POST',
              {link_id: v[0], core_no: v[1]});
    await refreshPanel('Port connected');
  } catch (e) { toast(e.message, true); }
}

async function unlinkPort(id) {
  try { await api(`/api/splitter-ports/${id}`, 'DELETE'); await refreshPanel('Disconnected'); }
  catch (e) { toast(e.message, true); }
}

async function addSplitter() {
  try {
    await api(`/api/nodes/${current.nodeId}/splitters`, 'POST',
              {ratio: document.getElementById('spl-new').value});
    await refreshPanel('Splitter added');
  } catch (e) { toast(e.message, true); }
}

async function deleteSplitter(id) {
  if (!confirm('ei Splitter muchhe phelben?')) return;
  try { await api(`/api/splitters/${id}`, 'DELETE'); await refreshPanel('Splitter deleted'); }
  catch (e) { toast(e.message, true); }
}

async function addHop() {
  const to = +document.getElementById('hop-to').value;
  const code = document.getElementById('hop-code').value.trim();
  if (!to) return toast('Select the next point', true);
  try {
    await api('/api/links', 'POST', {
      from_node: current.nodeId, to_node: to, fiber_code: code,
      core_count: +document.getElementById('hop-cores').value
    });
    try { localStorage.setItem('lastCode', code); } catch (e) {}
    await loadLinks();
    await refreshPanel('Cable added');
  } catch (e) { toast(e.message, true); }
}