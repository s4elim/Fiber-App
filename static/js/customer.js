/* Customer Connection, drp Cable, Trace Path, sarch */
const dropLayer = L.layerGroup().addTo(map);
const traceLayer = L.layerGroup().addTo(map);
let cust = null;   // {id, info, near}

const PATCH_CORD_OPTIONS = [
  {value: '', label: 'None'},
  {value: '0.5', label: 'Half meter'},
  {value: '1', label: '1 meter'},
  {value: '2', label: '2 meters'},
  {value: '3', label: '3 meters'},
  {value: '4', label: '4 meters'}
];

function normalizePatchCord(value) {
  value = String(value || '').trim().toLowerCase();
  if (value === 'half' || value === '0.5' || value === '0.5 m' || value === 'half meter') return '0.5';
  value = value.replace(/meters?|metres?|m/g, '').trim();
  return PATCH_CORD_OPTIONS.some(option => option.value === value) ? value : '';
}

function patchCordOptions(selected) {
  selected = normalizePatchCord(selected);
  return PATCH_CORD_OPTIONS.map(option =>
    `<option value="${option.value}" ${option.value === selected ? 'selected' : ''}>${option.label}</option>`
  ).join('');
}

function patchCordLabel(value) {
  value = normalizePatchCord(value);
  const option = PATCH_CORD_OPTIONS.find(item => item.value === value);
  return option && option.value ? option.label : '-';
}

async function loadDrops() {
  if (map.getZoom() < MIN_ZOOM) { dropLayer.clearLayers(); return; }
  try {
    const drops = await api('/api/drops?bbox=' + bboxStr(0.25));
    dropLayer.clearLayers();
    drops.forEach(d => {
      L.polyline([d.a, d.b], {color: '#d9731a', weight: 3, dashArray: '6 6'})
        .bindTooltip(`${esc(d.customer)} • ONU ${esc(d.onu)}`, {sticky: true})
        .addTo(dropLayer);
    });
  } catch (e) { toast(e.message, true); }
}

async function openCustomerPanel(id) {
  try {
    const [info, near] = await Promise.all([
      api(`/api/customers/${id}`),
      api(`/api/nodes/near?node=${id}&types=tj&limit=10`)
    ]);
    cust = {id, info, near};
    closeSub();
    panel.hidden = false;
    renderCustomerPanel();
  } catch (e) { toast(e.message, true); }
}

function renderCustomerPanel() {
  const {info, near} = cust;
  const c = info.customer, k = info.connection;
  let h = `<div class="grab"><div class="ph"><div class="ttl"><b>${esc(c.name)}</b><span class="pill">Customer</span></div>
    <button class="mini" onclick="closePanel()" aria-label="Close">✕</button></div></div>`;

  if (k) {
    const where = k.kind === 'port'
      ? `<p><b>Splitter:</b> ${esc(k.splitter_label)} (${esc(k.ratio)}) • ${esc(portName(k.port_no, k.port_color))}
           <span class="chip" style="background:${COLOR_HEX[k.port_color]}"></span></p>`
      : `<p><b>Cable:</b> ${esc(k.fiber_code)} • Core ${k.core_no} (${k.color})
           <span class="chip" style="background:${COLOR_HEX[k.color]}"></span></p>`;
    h += `<div class="fiber">
        <p><b>ONU ID:</b> ${esc(k.onu_id)}</p>
        <p><b>TJ:</b> ${esc(k.tj_name)}</p>
        ${where}
        <p><b>Patch Cord:</b> ${esc(patchCordLabel(k.patch_cord))}</p>
      </div>
      <button class="primary" onclick="traceCustomer(${c.id})">Trace Path to OLT</button>
      ${opt('Edit information or disconnect', `
        <label>ONU ID <input id="c-onu" value="${esc(k.onu_id)}"></label>
        <label>Patch Cord
          <select id="c-patch">${patchCordOptions(k.patch_cord)}</select>
        </label>
        <button onclick="updateCustomer()">Save</button>
        <button class="danger full" onclick="disconnectCustomer('${k.kind}', ${k.conn_id})">Connection Disconnect</button>`)}`;
  } else if (!near.length) {
    h += `<p class="sub">No nearby TJ was found. Add a TJ to the map first.</p>`;
  } else {
    h += `<div class="fiber"><b>New Connection</b>
        <label>ONU ID <input id="c-onu" placeholder="For example ONU-1023" autocomplete="off"></label>
        <label>From which TJ (nearest first)
          <select id="c-tj" onchange="highlightDestination(this.value); loadFreeCores()">${near.map(t =>
            `<option value="${t.id}">${esc(t.name)} • ${fmtDist(t.d)}</option>`).join('')}</select></label>
        <div class="cap">Select a core or splitter port to connect (✕ = Used)</div>
        <div id="c-how"></div>
        <label>Patch Cord (Optional)
          <select id="c-patch">${patchCordOptions('')}</select>
        </label>
        <button class="primary" onclick="connectCustomer()">Add Connection</button></div>`;
  }
  panel.innerHTML = h;
  if (!k && document.getElementById('c-tj')) loadFreeCores();
}

/* Selected TJ cores and splitter ports: colored circles */
async function loadFreeCores() {
  const box = document.getElementById('c-how');
  const tjId = +document.getElementById('c-tj').value;
  picked.how = null;
  try {
    const data = await api(`/api/nodes/${tjId}/cores`);
    let h = '';
    if (data.links.length) h += coresPicker('how', data.links, null, 'core:');
    if (data.splitters.length) h += portsPicker('how', data.splitters, 'port:');
    box.innerHTML = h
      ? h + chosenHtml('how')
      : '<p class="sub">This TJ has no cable or splitter.</p>';
  } catch (e) { toast(e.message, true); }
}

async function refreshCustomer(msg) {
  toast(msg);
  await loadDrops();
  await openCustomerPanel(cust.id);
}

async function connectCustomer() {
  const onu = document.getElementById('c-onu').value.trim();
  if (!onu) return toast('Enter ONU ID', true);
  if (!picked.how) return toast('Select a core or splitter port', true);
  const p = picked.how.split(':');
  const body = {onu_id: onu, patch_cord: document.getElementById('c-patch').value.trim()};
  if (p[0] === 'port') {
    body.mode = 'port';
    body.splitter_id = +p[1];
    body.port_no = +p[2];
  } else {
    body.mode = 'core';
    body.tj_id = +document.getElementById('c-tj').value;
    body.link_id = +p[1];
    body.core_no = +p[2];
  }
  try {
    await api(`/api/customers/${cust.id}/connect`, 'POST', body);
    await refreshCustomer('Connection saved');
  } catch (e) { toast(e.message, true); }
}

async function updateCustomer() {
  try {
    await api(`/api/customers/${cust.id}/update`, 'POST', {
      onu_id: document.getElementById('c-onu').value.trim(),
      patch_cord: document.getElementById('c-patch').value.trim()
    });
    await refreshCustomer('Saved');
  } catch (e) { toast(e.message, true); }
}

async function disconnectCustomer(kind, id) {
  if (!confirm('Disconnect the connection? The core or port will become free again.')) return;
  const url = kind === 'port' ? `/api/splitter-ports/${id}` : `/api/splice/${id}`;
  try {
    await api(url, 'DELETE');
    traceLayer.clearLayers();
    await refreshCustomer('Connection disconnected');
  } catch (e) { toast(e.message, true); }
}

/* ---------- Trace Path ---------- */
async function traceCustomer(id) {
  try {
    const t = await api(`/api/trace/${id}`);
    traceLayer.clearLayers();
    const style = {color: '#f2b400', weight: 8, opacity: 0.9};
    const pts = [t.drop.a, t.drop.b];
    L.polyline([t.drop.a, t.drop.b], style).addTo(traceLayer);
    t.hops.forEach(h => {
      L.polyline([h.a, h.b], style)
        .bindTooltip(`Cable ${esc(h.fiber_code)} • Core ${h.core_no} (${h.color})`, {sticky: true})
        .addTo(traceLayer);
      pts.push(h.a, h.b);
    });
    map.fitBounds(L.latLngBounds(pts).pad(0.25), {maxZoom: 18});
    const msgs = {
      olt: `Reached OLT (${t.end_name}) ✓`,
      open: `${t.end_name} reached; no subsequent core splice`,
      splitter: `Stopped at the splitter at ${t.end_name}`,
      no_input: `No core is connected to the splitter input at ${t.end_name}`
    };
    toast(msgs[t.end], t.end !== 'olt');
  } catch (e) { toast(e.message, true); }
}
map.on('click', () => traceLayer.clearLayers());

/* ---------- sarch ---------- */
const qbox = document.getElementById('searchbox');
const qEl = document.getElementById('q');
const qRes = document.getElementById('qres');
let qTimer, qRows = [];
qbox.style.top = (document.querySelector('.topbar').offsetHeight + 8) + 'px';

qEl.addEventListener('input', () => {
  clearTimeout(qTimer);
  const q = qEl.value.trim();
  if (q.length < 2) { qRes.innerHTML = ''; return; }
  qTimer = setTimeout(async () => {
    try {
      qRows = await api('/api/search?q=' + encodeURIComponent(q));
      const label = {tj: 'TJ', customer: 'Customer', olt: 'OLT'};
      qRes.innerHTML = qRows.length
        ? qRows.map(r => `<button type="button" data-id="${r.id}">${esc(r.name)}${r.onu ? ' • ONU ' + esc(r.onu) : ''}
            <span class="muted">${label[r.type]}</span></button>`).join('')
        : '<div class="muted pad">Nothing found</div>';
    } catch (e) { /* chupchap */ }
  }, 250);
});

qRes.addEventListener('click', async e => {
  const b = e.target.closest('button');
  if (!b) return;
  const r = qRows.find(x => x.id === +b.dataset.id);
  if (!r) return;
  qRes.innerHTML = '';
  qEl.value = '';
  map.setView([r.lat, r.lng], Math.max(map.getZoom(), 17));
  const m = await ensureNode(r.id);
  if (m) m.fire('click');
});