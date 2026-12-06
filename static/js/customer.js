/* কাস্টমার কানেকশন, ড্রপ ক্যাবল, পাথ ট্রেস, সার্চ */
const dropLayer = L.layerGroup().addTo(map);
const traceLayer = L.layerGroup().addTo(map);
let cust = null;   // {id, info, near}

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
  let h = `<div class="grab"><div class="ph"><div class="ttl"><b>${esc(c.name)}</b><span class="pill">কাস্টমার</span></div>
    <button class="mini" onclick="closePanel()" aria-label="বন্ধ করুন">✕</button></div></div>`;

  if (k) {
    const where = k.kind === 'port'
      ? `<p><b>স্প্লিটার:</b> ${esc(k.splitter_label)} (${esc(k.ratio)}) • ${esc(portName(k.port_no, k.port_color))}
           <span class="chip" style="background:${COLOR_HEX[k.port_color]}"></span></p>`
      : `<p><b>ক্যাবল:</b> ${esc(k.fiber_code)} • কোর ${k.core_no} (${k.color})
           <span class="chip" style="background:${COLOR_HEX[k.color]}"></span></p>`;
    h += `<div class="fiber">
        <p><b>ONU ID:</b> ${esc(k.onu_id)}</p>
        <p><b>TJ:</b> ${esc(k.tj_name)}</p>
        ${where}
        <p><b>প্যাচ কর্ড:</b> ${esc(k.patch_cord || '-')}</p>
      </div>
      <button class="primary" onclick="traceCustomer(${c.id})">OLT পর্যন্ত পাথ ট্রেস</button>
      ${opt('তথ্য বদলান বা কানেকশন খুলুন', `
        <label>ONU ID <input id="c-onu" value="${esc(k.onu_id)}"></label>
        <label>প্যাচ কর্ড <input id="c-patch" value="${esc(k.patch_cord || '')}"></label>
        <button onclick="updateCustomer()">সেভ করুন</button>
        <button class="danger full" onclick="disconnectCustomer('${k.kind}', ${k.conn_id})">কানেকশন খুলুন</button>`)}`;
  } else if (!near.length) {
    h += `<p class="sub">কাছে কোনো TJ পাওয়া যায়নি। আগে ম্যাপে একটি TJ যোগ করুন।</p>`;
  } else {
    h += `<div class="fiber"><b>নতুন কানেকশন</b>
        <label>ONU ID <input id="c-onu" placeholder="যেমন ONU-1023" autocomplete="off"></label>
        <label>কোন TJ থেকে (কাছেরটা আগে)
          <select id="c-tj" onchange="loadFreeCores()">${near.map(t =>
            `<option value="${t.id}">${esc(t.name)} • ${fmtDist(t.d)}</option>`).join('')}</select></label>
        <div class="cap">কোন কোর বা স্প্লিটার পোর্টে যুক্ত হবে (✕ = ব্যবহৃত)</div>
        <div id="c-how"></div>
        <label>প্যাচ কর্ড (ঐচ্ছিক) <input id="c-patch" placeholder="যেমন 3 মি" autocomplete="off"></label>
        <button class="primary" onclick="connectCustomer()">কানেকশন দিন</button></div>`;
  }
  panel.innerHTML = h;
  if (!k && document.getElementById('c-tj')) loadFreeCores();
}

/* বাছা TJ-র কোর ও স্প্লিটার পোর্ট: রঙিন সার্কেলে */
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
      : '<p class="sub">এই TJ-তে কোনো ক্যাবল বা স্প্লিটার নেই।</p>';
  } catch (e) { toast(e.message, true); }
}

async function refreshCustomer(msg) {
  toast(msg);
  await loadDrops();
  await openCustomerPanel(cust.id);
}

async function connectCustomer() {
  const onu = document.getElementById('c-onu').value.trim();
  if (!onu) return toast('ONU ID দিন', true);
  if (!picked.how) return toast('কোর বা স্প্লিটার পোর্ট বাছুন', true);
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
    await refreshCustomer('কানেকশন সেভ হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function updateCustomer() {
  try {
    await api(`/api/customers/${cust.id}/update`, 'POST', {
      onu_id: document.getElementById('c-onu').value.trim(),
      patch_cord: document.getElementById('c-patch').value.trim()
    });
    await refreshCustomer('সেভ হয়েছে');
  } catch (e) { toast(e.message, true); }
}

async function disconnectCustomer(kind, id) {
  if (!confirm('কানেকশন খুলে ফেলবেন? কোর/পোর্ট আবার ফ্রি হয়ে যাবে।')) return;
  const url = kind === 'port' ? `/api/splitter-ports/${id}` : `/api/splice/${id}`;
  try {
    await api(url, 'DELETE');
    traceLayer.clearLayers();
    await refreshCustomer('কানেকশন খোলা হয়েছে');
  } catch (e) { toast(e.message, true); }
}

/* ---------- পাথ ট্রেস ---------- */
async function traceCustomer(id) {
  try {
    const t = await api(`/api/trace/${id}`);
    traceLayer.clearLayers();
    const style = {color: '#f2b400', weight: 8, opacity: 0.9};
    const pts = [t.drop.a, t.drop.b];
    L.polyline([t.drop.a, t.drop.b], style).addTo(traceLayer);
    t.hops.forEach(h => {
      L.polyline([h.a, h.b], style)
        .bindTooltip(`ক্যাবল ${esc(h.fiber_code)} • কোর ${h.core_no} (${h.color})`, {sticky: true})
        .addTo(traceLayer);
      pts.push(h.a, h.b);
    });
    map.fitBounds(L.latLngBounds(pts).pad(0.25), {maxZoom: 18});
    const msgs = {
      olt: `OLT (${t.end_name}) পর্যন্ত পৌঁছেছে ✓`,
      open: `${t.end_name} পর্যন্ত গেছে; এরপর কোর জোড়া নেই`,
      splitter: `${t.end_name}-এর স্প্লিটারে এসে থেমেছে`,
      no_input: `${t.end_name}-এর স্প্লিটারের ইনপুটে কোনো কোর যুক্ত নেই`
    };
    toast(msgs[t.end], t.end !== 'olt');
  } catch (e) { toast(e.message, true); }
}
map.on('click', () => traceLayer.clearLayers());

/* ---------- সার্চ ---------- */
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
      const label = {tj: 'TJ', customer: 'কাস্টমার', olt: 'OLT'};
      qRes.innerHTML = qRows.length
        ? qRows.map(r => `<button type="button" data-id="${r.id}">${esc(r.name)}${r.onu ? ' • ONU ' + esc(r.onu) : ''}
            <span class="muted">${label[r.type]}</span></button>`).join('')
        : '<div class="muted pad">কিছু পাওয়া যায়নি</div>';
    } catch (e) { /* চুপচাপ */ }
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