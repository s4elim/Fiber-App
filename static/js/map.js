/* Map: OpenStreetMap + Leaflet */
const cfg = window.APP;
const MIN_ZOOM = 13;          // Points are not loaded below this zoom level
const map = L.map('map').setView(cfg.center, cfg.zoom);

L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
}).addTo(map);

const markers = {};    // id -> markar
const nodeData = {};   // id -> point information
const sheetEl = document.getElementById('sheet');
const subEl = document.getElementById('sub');
const zoomHint = document.getElementById('zoomhint');
let sheetTmp = null;   // Temporary pin associated with the mobile sheet
let curPopup = null;   // dekstper ppap
let highlightCircle = null;

const isDesktop = () => window.matchMedia('(min-width: 760px) and (pointer: fine)').matches;
const bboxStr = k => {
  const b = map.getBounds().pad(k);
  return [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()].map(v => v.toFixed(6)).join(',');
};

function toast(msg, isError) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = isError ? 'error' : '';
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { t.hidden = true; }, 3200);
}

async function api(url, method, body) {
  const r = await fetch(url, {
    method: method || 'GET',
    headers: {'Content-Type': 'application/json'},
    body: body ? JSON.stringify(body) : undefined
  });
  let data = {};
  try { data = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(data.error || 'An issue occurred, please try again');
  return data;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

/* ---------- Sheet: desktop popup or bottom sheet on mobile ---------- */
function openSheet(title, html, o) {
  o = o || {};
  closeSheet();
  if (isDesktop() && o.latlng) {
    curPopup = L.popup({maxWidth: 340, minWidth: 270, className: 'sheetpop', offset: o.offset || [0, 0]})
      .setLatLng(o.latlng)
      .setContent(`<div class="pop"><div class="pop-t">${title}</div>${html}</div>`)
      .openOn(map);
    if (o.tmp) { const tm = o.tmp; curPopup.on('remove', () => map.removeLayer(tm)); }
    return curPopup.getElement();
  }
  sheetEl.innerHTML = `<div class="grab"><div class="ph"><div class="ttl">${title}</div>
    <button class="mini" onclick="closeSheet()" aria-label="Close">✕</button></div></div>${html}`;
  sheetEl.hidden = false;
  sheetTmp = o.tmp || null;
  return sheetEl;
}

function closeSheet() {
  sheetEl.hidden = true;
  sheetEl.innerHTML = '';
  if (sheetTmp) { map.removeLayer(sheetTmp); sheetTmp = null; }
  if (curPopup) { const p = curPopup; curPopup = null; map.closePopup(p); }
}

/* ---------- markar ---------- */
function pinIcon(type) {
  const label = type === 'tj' ? 'TJ' : (type === 'customer' ? 'C' : 'OLT');
  return L.divIcon({
    className: '',
    html: `<div class="pin ${type}">${label}</div>`,
    iconSize: [26, 26], iconAnchor: [13, 13]
  });
}

function openNodeSheet(n) {
  const typeName = {tj: 'TJ Box', customer: 'Customer', olt: 'OLT'}[n.type];
  let info = '';
  if (n.type === 'tj') {
    const ports = n.tj_type === 'bamboo' ? 'Bamboo TJ' : `${n.tj_type} Port`;
    const spl = n.splitters && n.splitters.length ? `Splitter ${n.splitters.join(', ')}` : 'No splitter';
    info = `<p class="sub">${ports} • ${spl}</p>`;
  }
  const open = n.type === 'customer'
    ? `<button class="primary" onclick="closeSheet();closeSub();openCustomerPanel(${n.id})">View or Add Connection</button>`
    : `<button class="primary" onclick="openTjPanel(${n.id})">Cables and Cores</button>`;
  const del = cfg.isAdmin ? `<button class="danger full" onclick="deleteNode(${n.id})">Delete</button>` : '';
  openSheet(`<b>${esc(n.name)}</b><span class="pill">${typeName}</span>`,
    `${info}${open}<p class="sub">Drag the pin to adjust its location.</p>${del}`,
    {latlng: markers[n.id].getLatLng(), offset: [0, -14]});
}

function addMarker(n) {
  nodeData[n.id] = n;
  const m = L.marker([n.lat, n.lng], {icon: pinIcon(n.type), draggable: true}).addTo(map);
  m.on('click', () => openNodeSheet(n));
  m.on('dragend', async () => {
    const p = m.getLatLng();
    try {
      await api(`/api/nodes/${n.id}/move`, 'POST', {lat: p.lat, lng: p.lng});
      n.lat = p.lat; n.lng = p.lng;
      toast('Location saved');
      if (typeof loadLinks === 'function') loadLinks();
      if (typeof loadDrops === 'function') loadDrops();
    } catch (e) {
      m.setLatLng([n.lat, n.lng]);
      toast(e.message, true);
    }
  });
  markers[n.id] = m;
}

/* ---------- Load points only for the screen area ---------- */
function keepIds() {
  const k = new Set();
  try { if (current) k.add(current.nodeId); } catch (e) {}
  try { if (cust) k.add(cust.id); } catch (e) {}
  return k;
}

function dropMarker(id) {
  map.removeLayer(markers[id]);
  delete markers[id];
  delete nodeData[id];
}

function pruneMarkers() {
  const outer = map.getBounds().pad(1.2);
  const keep = keepIds();
  Object.keys(markers).forEach(id => {
    if (!keep.has(+id) && !outer.contains(markers[id].getLatLng())) dropMarker(id);
  });
}

function clearMarkers() {
  const keep = keepIds();
  Object.keys(markers).forEach(id => { if (!keep.has(+id)) dropMarker(id); });
}

let nodeSeq = 0;
async function loadNodes() {
  const seq = ++nodeSeq;
  try {
    const res = await api('/api/nodes?bbox=' + bboxStr(0.25));
    if (seq !== nodeSeq) return;
    res.nodes.forEach(n => { if (!markers[n.id]) addMarker(n); });
    pruneMarkers();
    if (res.truncated) toast('Many points in this area; zoom in further');
  } catch (e) { toast(e.message, true); }
}

async function ensureNode(id) {
  if (markers[id]) return markers[id];
  try { addMarker(await api(`/api/nodes/${id}`)); return markers[id]; }
  catch (e) { return null; }
}

async function highlightDestination(id) {
  id = Number(id);
  if (!id) return;
  const marker = await ensureNode(id);
  if (!marker) return;
  map.setView(marker.getLatLng(), Math.max(map.getZoom(), 17));
  if (highlightCircle) map.removeLayer(highlightCircle);
  highlightCircle = L.circleMarker(marker.getLatLng(), {
    radius: 18,
    color: '#f2b400',
    weight: 4,
    fillColor: '#f2b400',
    fillOpacity: 0.08
  }).addTo(map);
  clearTimeout(highlightDestination._timer);
  highlightDestination._timer = setTimeout(() => {
    if (highlightCircle) {
      map.removeLayer(highlightCircle);
      highlightCircle = null;
    }
  }, 3000);
}

async function refreshView() {
  if (map.getZoom() < MIN_ZOOM) {
    zoomHint.hidden = false;
    clearMarkers();
    if (typeof linkLayer !== 'undefined') linkLayer.clearLayers();
    if (typeof dropLayer !== 'undefined') dropLayer.clearLayers();
    return;
  }
  zoomHint.hidden = true;
  await Promise.all([
    loadNodes(),
    typeof loadLinks === 'function' ? loadLinks() : null,
    typeof loadDrops === 'function' ? loadDrops() : null
  ]);
}

let viewTimer;
function scheduleView() { clearTimeout(viewTimer); viewTimer = setTimeout(refreshView, 350); }

async function initView() {
  map.on('moveend', scheduleView);
  try {
    const x = await api('/api/extent');
    if (x.count) {
      if ((x.n - x.s) < 0.25 && (x.e - x.w) < 0.25) {
        map.fitBounds([[x.s, x.w], [x.n, x.e]], {padding: [30, 30], maxZoom: 17});
      } else {
        map.setView([x.last.lat, x.last.lng], 16);
      }
    }
  } catch (e) {}
  refreshView();
  let seen = false;
  try { seen = localStorage.getItem('holdHint') === '1'; } catch (e) {}
  if (!seen) {
    toast('Press and hold on the map to add a new point');
    try { localStorage.setItem('holdHint', '1'); } catch (e) {}
  }
}

/* ---------- Add a new point ---------- */
function openAddSheet(latlng) {
  closeSheet();
  const tm = L.marker(latlng, {
    interactive: false,
    icon: L.divIcon({className: '', html: '<div class="pin new">+</div>', iconSize: [26, 26], iconAnchor: [13, 13]})
  }).addTo(map);

  const tjOpts = cfg.tjTypes.map(t =>
    `<option value="${t}" ${t === '4' ? 'selected' : ''}>${t === 'bamboo' ? 'Bamboo TJ' : t + ' Ports'}</option>`).join('');
  const splOpts = cfg.splitters.map(s =>
    `<option value="${s}">${s === 'none' ? 'No splitter' : s}</option>`).join('');

  const root = openSheet('<b>New point</b>', `
    <div class="pform">
      <div class="seg" id="f-seg">
        <button type="button" class="on" data-t="tj">TJ box</button>
        <button type="button" data-t="customer">Customer</button>
        <button type="button" data-t="olt">OLT</button>
      </div>
      <label><span id="f-name-text">TJ Name</span>
        <input id="f-name" placeholder="For example TJ-101" autocomplete="off"></label>
      <div id="f-tj" class="two2">
        <label>Port <select id="f-tjtype">${tjOpts}</select></label>
        <label>Splitter <select id="f-spl">${splOpts}</select></label>
      </div>
      <button class="primary" id="f-save" type="button">Save</button>
    </div>`, {latlng, tmp: tm});

  let ftype = 'tj';
  const nameInput = root.querySelector('#f-name');
  const labels = {
    tj: ['TJ Name', 'For example TJ-101'],
    customer: ['Customer ID', 'For example C-2045'],
    olt: ['OLT Name', 'For example OLT-1']
  };
  root.querySelectorAll('#f-seg button').forEach(b => b.addEventListener('click', () => {
    ftype = b.dataset.t;
    root.querySelectorAll('#f-seg button').forEach(x => x.classList.toggle('on', x === b));
    root.querySelector('#f-tj').style.display = ftype === 'tj' ? '' : 'none';
    root.querySelector('#f-name-text').textContent = labels[ftype][0];
    nameInput.placeholder = labels[ftype][1];
  }));

  const save = async () => {
    const body = {
      type: ftype, name: nameInput.value.trim(), lat: latlng.lat, lng: latlng.lng,
      tj_type: root.querySelector('#f-tjtype').value,
      splitter: root.querySelector('#f-spl').value
    };
    if (!body.name) { nameInput.focus(); return toast('Enter name / ID', true); }
    try {
      const node = await api('/api/nodes', 'POST', body);
      addMarker(node);
      closeSheet();
      toast('Saved');
    } catch (err) { toast(err.message, true); }
  };
  root.querySelector('#f-save').addEventListener('click', save);
  nameInput.addEventListener('keydown', e => { if (e.key === 'Enter') save(); });
  nameInput.focus();
}

/* ---------- Long press: add a new point ---------- */
const mapEl = map.getContainer();
const ring = document.createElement('div');
ring.className = 'holdring';
ring.hidden = true;
mapEl.appendChild(ring);

const LONG_MS = 650;
const MOVE_PX = 10;
let hold = null;

function cancelHold() {
  if (!hold) return;
  clearTimeout(hold.timer);
  clearTimeout(hold.ringTimer);
  ring.hidden = true;
  ring.classList.remove('go');
  hold = null;
}

mapEl.addEventListener('pointerdown', e => {
  if (!e.isPrimary) { cancelHold(); return; }
  if (e.pointerType === 'mouse' && e.button !== 0) return;
  if (e.target.closest('.leaflet-marker-icon, .leaflet-control, .leaflet-interactive, .leaflet-popup')) return;
  cancelHold();
  const r = mapEl.getBoundingClientRect();
  const x = e.clientX - r.left, y = e.clientY - r.top;
  hold = {x: e.clientX, y: e.clientY};
  hold.ringTimer = setTimeout(() => {
    ring.style.left = x + 'px';
    ring.style.top = y + 'px';
    ring.hidden = false;
    void ring.offsetWidth;
    ring.classList.add('go');
  }, 200);
  hold.timer = setTimeout(() => {
    const ll = map.containerPointToLatLng([x, y]);
    cancelHold();
    if (navigator.vibrate) navigator.vibrate(30);
    openAddSheet(ll);
  }, LONG_MS);
});

mapEl.addEventListener('pointermove', e => {
  if (hold && Math.hypot(e.clientX - hold.x, e.clientY - hold.y) > MOVE_PX) cancelHold();
});
['pointerup', 'pointercancel', 'pointerleave'].forEach(t => mapEl.addEventListener(t, cancelHold));
mapEl.addEventListener('contextmenu', e => e.preventDefault());
map.on('movestart zoomstart', cancelHold);

/* ---------- Delete point ---------- */
async function deleteNode(id) {
  if (!confirm('Delete this point?')) return;
  try {
    await api(`/api/nodes/${id}`, 'DELETE');
    closeSheet();
    if (markers[id]) dropMarker(id);
    toast('Deleted');
  } catch (e) { toast(e.message, true); }
}

/* ---------- My Location (works on HTTPS or localhost) ---------- */
document.getElementById('locate').addEventListener('click', () => {
  if (!navigator.geolocation) return toast('GPS is not supported on this device', true);
  navigator.geolocation.getCurrentPosition(
    p => map.setView([p.coords.latitude, p.coords.longitude], 18),
    () => toast('Location unavailable. Check whether GPS is enabled.', true),
    {enableHighAccuracy: true, timeout: 10000}
  );
});

window.addEventListener('load', initView);