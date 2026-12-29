// Figure-Best flowchart: drawing core, shared by the published page and the studio.
// The page defines D (the flowchart), INLINE ({asset id: data URI}), EDIT (the studio), and the elements
// #cv #stage #sizer #panel #main #legend (and optionally #ttl #subt #zv #bOver #bDet).
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const AREAS = ['box', 'shape', 'icon', 'image', 'note', 'group'];
const isArea = n => AREAS.includes(n.kind);
let sel = null, MULTI = new Set(), tab = 'tools', scale = 1, mode = 'det', userZoomed = false;

const lane = id => (D.lanes || []).find(l => l.id === id) || {color: '', name: '', id: ''};
const node = id => (D.nodes || []).find(n => n.id === id);
const colorOf = n => (n && (n.color && n.kind === 'group' ? n.color : lane(n.lane).color)) || '#5E6B7A';
const size = () => (D.size || [1200, 640]);
function inkOn(fill) {                     // dark or light text for a fixed fill colour, readable in both themes
  const m = /^#?([0-9a-f]{6})$/i.exec(fill || ''); if (!m) return 'var(--ink)';
  const v = parseInt(m[1], 16), lum = (0.299 * (v >> 16) + 0.587 * (v >> 8 & 255) + 0.114 * (v & 255)) / 255;
  return lum > 0.6 ? '#191C21' : '#FFFFFF';
}

// ---- pictures -------------------------------------------------------------------------------------------------
function assetHTML(id, cls = 'ic') {
  const a = (D.assets || {})[id];
  if (!a) return '';
  if (a.kind === 'svg') return `<span class="${cls}">${a.svg}</span>`;
  const src = (typeof INLINE !== 'undefined' && INLINE[id]) || '';
  return src ? `<span class="${cls}"><img src="${src}" alt="" style="width:100%;height:100%;object-fit:contain"></span>` : '';
}

// ---- geometry -------------------------------------------------------------------------------------------------
function anchor(n, toward) {               // where an edge meets node n, heading to point toward
  if (!isArea(n)) return [n.x, n.y];
  const cx = n.x + n.w / 2, cy = n.y + n.h / 2, dx = toward[0] - cx, dy = toward[1] - cy;
  if (!dx && !dy) return [cx, cy];
  if (n.kind === 'shape' && (n.shape === 'circle' || n.shape === 'diamond')) {
    const t = n.shape === 'circle' ? 1 / Math.hypot(dx / (n.w / 2), dy / (n.h / 2)) : 1 / (Math.abs(dx) / (n.w / 2) + Math.abs(dy) / (n.h / 2));
    return [cx + dx * t, cy + dy * t];
  }
  const s = Math.min(Math.abs((n.w / 2) / (dx || 1e-9)), Math.abs((n.h / 2) / (dy || 1e-9)));
  return [cx + dx * s, cy + dy * s];
}
const center = n => isArea(n) ? [n.x + n.w / 2, n.y + n.h / 2] : [n.x, n.y];
const chipW = s => [...String(s)].reduce((a, c) => a + (c.charCodeAt(0) > 0x2e80 ? 11.5 : 6.6), 0);   // width of a tool tag's text
function subHeight(n) {                    // how far the note and tool chips reach below a station's dot
  const lines = n.note ? n.note.split('\n').reduce((a, l) => a + Math.max(1, Math.ceil(l.length * 13 / 138)), 0) : 0;
  let rows = 0, w = 999;
  (n.chips || []).forEach(c => { const cw = chipW(c) + 16; if (w + cw > 138) { rows++; w = 0; } w += cw; });
  return 26 + lines * 18.2 + (rows ? 6 + rows * 20 : 0) + 8;
}
function geom(e) {
  const A = node(e.from), B = node(e.to);
  if (!A || !B) return null;
  const st = e.style || 'main', arrow = e.arrow ?? (st !== 'main');
  const back = isArea(B) ? 3 : 18;
  if (st === 'loop') {                      // up/down to a bend level, across, then into the target
    const under = isArea(B) || B.kind === 'end' ? 0 : subHeight(B);
    const b = center(B), a = anchor(A, center(B));
    const out = e.out ?? (A.kind === 'stop' ? ((A.title || '').length * 17 + (A.step ? 25 : 0)) / 2 + 16 : 0);
    a[0] += out;
    const bend = e.bend ?? (a[1] + b[1]) / 2, r = 12;
    const s1 = Math.sign(bend - a[1]) || 1, s2 = Math.sign(b[1] - bend) || 1, sx = Math.sign(b[0] - a[0]) || 1;
    const by = isArea(B) ? (s2 > 0 ? B.y : B.y + B.h) - s2 * back : b[1] - s2 * (s2 < 0 ? Math.max(back, under) : back);
    const d = `M${a[0]} ${a[1]} V${bend - s1 * r} Q${a[0]} ${bend} ${a[0] + sx * r} ${bend} H${b[0] - sx * r} Q${b[0]} ${bend} ${b[0]} ${bend + s2 * r} V${by}`;
    return {d, end: [b[0], by], dir: [0, s2], lab: [(a[0] + b[0]) / 2, bend - 8], arrow};
  }
  if ((e.via || []).length) {                // hand-placed bends: straight runs through the points, rounded corners
    const pts = [anchor(A, e.via[0]), ...e.via.map(p => [p[0], p[1]]), anchor(B, e.via[e.via.length - 1])];
    const L = pts.length - 1, last = pts[L], prev = pts[L - 1], ll = Math.hypot(last[0] - prev[0], last[1] - prev[1]) || 1;
    const dir = [(last[0] - prev[0]) / ll, (last[1] - prev[1]) / ll];
    if (arrow) pts[L] = [last[0] - dir[0] * back, last[1] - dir[1] * back];
    let d = `M${pts[0][0]} ${pts[0][1]}`;
    for (let i = 1; i < L; i++) {
      const p = pts[i], q0 = pts[i - 1], q1 = pts[i + 1];
      const l0 = Math.hypot(p[0] - q0[0], p[1] - q0[1]) || 1, l1 = Math.hypot(q1[0] - p[0], q1[1] - p[1]) || 1, r = Math.min(14, l0 / 2, l1 / 2);
      d += ` L${p[0] - (p[0] - q0[0]) / l0 * r} ${p[1] - (p[1] - q0[1]) / l0 * r} Q${p[0]} ${p[1]} ${p[0] + (q1[0] - p[0]) / l1 * r} ${p[1] + (q1[1] - p[1]) / l1 * r}`;
    }
    d += ` L${pts[L][0]} ${pts[L][1]}`;
    const m = Math.floor(L / 2), lab = [(pts[m][0] + pts[m + 1][0]) / 2, (pts[m][1] + pts[m + 1][1]) / 2 - 10];
    return {d, end: pts[L], dir, lab, arrow, pts};
  }
  let a = anchor(A, center(B)), b = anchor(B, center(A));
  const dx = b[0] - a[0], dy = b[1] - a[1];
  if (e.route === 'elbow' && Math.abs(dx) > 1 && Math.abs(dy) > 1) {   // along the line, then one rounded turn into B
    a = center(A);
    const r = Math.min(26, Math.abs(dx) / 2, Math.abs(dy) / 2), sx = Math.sign(b[0] - a[0]), sy = Math.sign(dy);
    const bx = center(B)[0], ey = isArea(B) ? (sy > 0 ? B.y : B.y + B.h) : center(B)[1], end = [bx, arrow ? ey - sy * back : ey];
    return {d: `M${a[0]} ${a[1]} H${bx - sx * r} Q${bx} ${a[1]} ${bx} ${a[1] + sy * r} V${end[1]}`, end, dir: [0, sy],
            lab: [(a[0] + bx) / 2, a[1] - 10], arrow};
  }
  if (Math.abs(dy) < 3 || Math.abs(dx) < 3) {
    const L = Math.hypot(dx, dy) || 1, ux = dx / L, uy = dy / L;
    const end = arrow ? [b[0] - ux * back, b[1] - uy * back] : b;
    return {d: `M${a[0]} ${a[1]} L${end[0]} ${end[1]}`, end, dir: [ux, uy], lab: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 - 10], arrow};
  }
  const k = Math.max(30, Math.abs(dx) * 0.6) * Math.sign(dx);
  // stations are entered from the side (their title sits above the dot); an end point or an area may be entered from above
  const vEnd = B.kind !== 'stop' && Math.abs(dy) > Math.abs(dx) * 1.2;
  const dir = vEnd ? [0, Math.sign(dy)] : [Math.sign(dx), 0];
  const end = arrow ? [b[0] - dir[0] * back, b[1] - dir[1] * back] : b;
  const k2 = Math.max(55, Math.abs(dx) * 0.5) * Math.sign(dx);
  const c2 = vEnd ? [end[0], end[1] - Math.sign(dy) * Math.abs(dy) * 0.55] : [end[0] - k2, end[1]];
  return {d: `M${a[0]} ${a[1]} C${a[0] + k} ${a[1]} ${c2[0]} ${c2[1]} ${end[0]} ${end[1]}`, end, dir,
          lab: [(a[0] + b[0]) / 2 + 8, (a[1] + b[1]) / 2], arrow};
}
const head = (p, d, c) => { const [x, y] = p, [ux, uy] = d, s = 9, w = 5.5;
  return `<path d="M${x + ux * s} ${y + uy * s} L${x - uy * w} ${y + ux * w} L${x + uy * w} ${y - ux * w}Z" fill="${c}"/>`; };
const edgeColor = e => e.color || (e.style === 'loop' ? 'var(--alert)' : e.style === 'dash' ? 'var(--edge)' : (colorOf(node(e.to)) || 'var(--ink2)'));

function shapePath(n) {                    // the outline of a shape node in its own w x h box
  const w = n.w, h = n.h, s = n.shape || 'round', i = 1.5;
  if (s === 'circle') return `<ellipse cx="${w / 2}" cy="${h / 2}" rx="${w / 2 - i}" ry="${h / 2 - i}"/>`;
  if (s === 'diamond') return `<polygon points="${w / 2},${i} ${w - i},${h / 2} ${w / 2},${h - i} ${i},${h / 2}"/>`;
  if (s === 'hex') { const k = Math.min(w * .2, h / 2); return `<polygon points="${k},${i} ${w - k},${i} ${w - i},${h / 2} ${w - k},${h - i} ${k},${h - i} ${i},${h / 2}"/>`; }
  if (s === 'para') { const k = Math.min(w * .16, 26); return `<polygon points="${k},${i} ${w - i},${i} ${w - k},${h - i} ${i},${h - i}"/>`; }
  if (s === 'cylinder') { const ry = Math.min(12, h * .16);
    return `<path d="M${i} ${ry} V${h - ry} A${w / 2 - i} ${ry} 0 0 0 ${w - i} ${h - ry} V${ry} A${w / 2 - i} ${ry} 0 0 0 ${i} ${ry}Z"/><ellipse cx="${w / 2}" cy="${ry}" rx="${w / 2 - i}" ry="${ry - i / 2}"/>`; }
  if (s === 'doc') { const q = Math.min(12, h * .14);
    return `<path d="M${i} ${i} H${w - i} V${h - q} Q${w * .75} ${h - 2.6 * q} ${w / 2} ${h - q} T${i} ${h - q}Z"/>`; }
  const r = s === 'pill' ? h / 2 - i : s === 'rect' ? 2 : Math.min(14, h / 4);
  return `<rect x="${i}" y="${i}" width="${w - 2 * i}" height="${h - 2 * i}" rx="${r}"/>`;
}

// ---- drawing --------------------------------------------------------------------------------------------------
const selected = (t, id) => sel && sel.t === t && (sel.id === id || (t === 'node' && MULTI.has(id)));
function nodeHTML(n) {
  const c = colorOf(n), s = selected('node', n.id) ? ' sel' : '', k = n.kind || 'stop', id = esc(n.id);
  const lbl = `aria-label="${esc(n.title || n.text || k)}：打开细节"`;
  const rz = EDIT && isArea(n) ? `<span class="rz" data-rz="${id}"></span>` : '';
  const pos = isArea(n) ? `left:${n.x}px;top:${n.y}px;width:${n.w}px;height:${n.h}px` : `left:${n.x}px;top:${n.y}px`;
  const icon = n.icon ? assetHTML(n.icon) : '';
  if (k === 'box') return `<button class="area box${s}" data-node="${id}" ${lbl} style="--lc:${c};${pos}">
      <span class="bh">${icon || '<span class="sq"></span>'}${esc(n.title)}</span><span class="rows">${n.rows || ''}</span>${rz}</button>`;
  if (k === 'shape') {
    const stroke = n.stroke || c || 'var(--ink2)', fill = n.fill || 'var(--surface)';
    return `<button class="area shp${s}" data-node="${id}" ${lbl} style="--lc:${c};${pos}">
      <svg class="sb" viewBox="0 0 ${n.w} ${n.h}" aria-hidden="true"><g fill="${esc(fill)}" stroke="${esc(stroke)}" stroke-width="2">${shapePath(n)}</g></svg>
      <span class="st" style="color:${esc(n.color || inkOn(n.fill))};font-size:${n.size || 15}px;font-weight:${n.bold === false ? 400 : 700}">${icon}${esc(n.text || '')}</span>${rz}</button>`;
  }
  if (k === 'icon') return `<button class="area ico${s}" data-node="${id}" ${lbl} style="${pos};color:${esc(n.color || c || 'var(--ink)')}">
      ${assetHTML(n.asset, 'ig')}${n.title ? `<span class="cap">${esc(n.title)}</span>` : ''}${rz}</button>`;
  if (k === 'image') { const src = (INLINE || {})[n.asset] || '';
    return `<button class="area img${s}" data-node="${id}" ${lbl} style="${pos}">
      ${src ? `<img src="${src}" alt="${esc(n.title || '')}" style="object-fit:${n.fit === 'cover' ? 'cover' : 'contain'}">` : assetHTML(n.asset, 'ig')}
      ${n.title ? `<span class="cap">${esc(n.title)}</span>` : ''}${rz}</button>`; }
  if (k === 'note') return `<button class="area note${s}" data-node="${id}" ${lbl} style="${pos};${n.fill ? '--fill:' + esc(n.fill) + ';color:' + inkOn(n.fill) : ''}">${esc(n.text || '')}${rz}</button>`;
  if (k === 'group') return `<button class="area grp${s}" data-node="${id}" ${lbl} style="--lc:${c};${pos}"><span class="gt">${icon}${esc(n.title || '')}</span>${rz}</button>`;
  const chips = (n.chips || []).length ? `<span class="chips">${n.chips.map(x => `<i>${esc(x)}</i>`).join('')}</span>` : '';
  return `<button class="node ${k === 'end' ? 'end' : ''}${s}" data-node="${id}" ${lbl} style="--lc:${c};${pos}">
      <span class="ttl">${n.step ? `<i class="no">${n.step}</i>` : ''}${icon}${esc(n.title)}</span><span class="dot"></span>
      <span class="subw">${n.note ? `<span class="n">${esc(n.note).replace(/\n/g, '<br>')}</span>` : ''}${chips}</span></button>`;
}
function draw() {
  const [W, H] = size(), cv = $('cv');
  cv.style.width = W + 'px'; cv.style.height = H + 'px';
  let h = (D.lanes || []).map(l => `<div class="lane${selected('lane', l.id) ? ' sel' : ''}" data-lane="${esc(l.id)}" style="--lc:${l.color};top:${l.y}px;height:${l.h}px;width:${W - 24}px">
     <button class="ln" data-lane="${esc(l.id)}" tabindex="-1"><b>${esc(l.name)}</b><span>${esc(l.role || '')}</span></button></div>`).join('');
  (D.nodes || []).filter(n => n.kind === 'group').forEach(n => h += nodeHTML(n));
  let svg = '', heads = '';
  (D.edges || []).forEach((e, i) => {
    const g = geom(e); if (!g) return;
    const c = edgeColor(e), st = e.style || 'main';
    if (st === 'main') svg += `<path d="${g.d}" stroke="var(--canvas)" stroke-width="11" fill="none" stroke-linecap="round"/>`
      + `<path d="${g.d}" stroke="${c}" stroke-width="5" fill="none" stroke-linecap="round"/>`;
    else svg += `<path d="${g.d}" stroke="${c}" stroke-width="${st === 'loop' ? 2.4 : 2.6}" fill="none" stroke-linecap="round"${st === 'dash' ? ' stroke-dasharray="8 7"' : ''}/>`;
    if (g.arrow) heads += head(g.end, g.dir, c);
    if (selected('edge', i)) svg += `<path d="${g.d}" stroke="var(--focus)" stroke-width="2" fill="none" stroke-dasharray="3 4"/>`;
    if (EDIT) svg += `<path class="hit" data-edge="${i}" d="${g.d}" stroke="transparent" stroke-width="16" fill="none"/>`;
    if (e.label) h += `<div class="lbl ${st === 'loop' ? 'alert' : 'note'}" style="left:${g.lab[0]}px;top:${g.lab[1]}px;transform:translate(-50%,-100%)">${esc(e.label)}</div>`;
  });
  h += `<svg class="wires" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true">${svg}${heads}</svg>`;
  (D.labels || []).forEach(l => h += `<div class="lbl ${l.style || 'note'}${selected('label', l.id) ? ' sel' : ''}" data-label="${esc(l.id)}"
     style="left:${l.x}px;top:${l.y}px;${l.size ? 'font-size:' + l.size + 'px;' : ''}${l.bold ? 'font-weight:700;' : ''}${l.color ? 'color:' + esc(l.color) + ';' : ''}">${esc(l.text)}</div>`);
  (D.nodes || []).filter(n => n.kind !== 'group').forEach(n => h += nodeHTML(n));
  cv.innerHTML = h;
  if ($('ttl')) $('ttl').textContent = D.title || '';
  if ($('subt')) $('subt').textContent = D.subtitle || '';
  document.title = D.title || '流程图';
  legend();
  setScale(scale);
  if (typeof afterDraw === 'function') afterDraw();
}
function legend() {
  if (!$('legend')) return;
  const items = (D.lanes || []).map(l => `<span class="lk"><svg width="14" height="14"><circle cx="7" cy="7" r="5" fill="var(--surface)" stroke="${l.color}" stroke-width="3"/></svg>${esc(l.name)}${l.role ? '：' + esc(l.role) : ''}</span>`);
  (D.legend || []).forEach(x => {
    const c = x.color || (x.style === 'loop' ? 'var(--alert)' : 'var(--edge)');
    items.push(`<span class="lk"><svg width="26" height="8"><path d="M1 4H25" stroke="${c}" stroke-width="${x.style === 'main' ? 4 : 2.4}"${x.style === 'dash' ? ' stroke-dasharray="5 4"' : ''}/></svg>${esc(x.text)}</span>`);
  });
  if (!EDIT) items.push('<span class="hint">点节点看细节，Esc 收起；Ctrl+滚轮缩放</span>');
  $('legend').innerHTML = items.join('');
}

// ---- zoom and overview ----------------------------------------------------------------------------------------
function setScale(s) {
  const [W, H] = size();
  scale = Math.max(.25, Math.min(2.5, s));
  $('cv').style.transform = `scale(${scale})`;
  $('sizer').style.width = (W * scale) + 'px'; $('sizer').style.height = (H * scale) + 'px';
  if ($('zv')) $('zv').textContent = Math.round(scale * 100) + '%';
  $('cv').classList.toggle('over', mode === 'over' || scale < .66);
  if ($('bOver')) { $('bOver').setAttribute('aria-pressed', mode === 'over'); $('bDet').setAttribute('aria-pressed', mode === 'det'); }
}
function fit() {
  const st = $('stage'), [W, H] = size();
  const hAvail = st.clientHeight > 200 && getComputedStyle(st).maxHeight === 'none' ? st.clientHeight - 4 : Math.max(innerHeight * .78, 420);
  setScale(Math.min((st.clientWidth - 4) / W, hAvail / H));
}
const fitIfNeeded = () => { if (!userZoomed) fit(); };

function linkHTML(n) {                     // a node may point at a file, folder or web page
  if (!n.link) return '';
  const web = /^https?:\/\//.test(n.link);
  return `<p class="flink">${web ? `<a href="${esc(n.link)}" target="_blank" rel="noopener">打开链接 ↗</a> ` : '相关文件：'}
    <code>${esc(n.link)}</code>${!web && typeof openLink === 'function' ? ' <button type="button" data-open-link>打开</button>' : ''}</p>`;
}
// ---- reading panel --------------------------------------------------------------------------------------------
function panelView() {
  const n = sel && sel.t === 'node' && node(sel.id), panel = $('panel');
  if (!n || (!n.one && !Object.values(n.detail || {}).some(Boolean))) {
    panel.hidden = true; $('main').classList.remove('open'); requestAnimationFrame(fitIfNeeded); return false; }
  const l = lane(n.lane), tabs = (D.tabs || []).filter(([k]) => (n.detail || {})[k]);
  if (!tabs.find(([k]) => k === tab) && tabs.length) tab = tabs[0][0];
  panel.hidden = false; $('main').classList.add('open');
  panel.style.setProperty('--lc', colorOf(n));
  panel.innerHTML = `<div class="ph"><div><h2>${esc(n.title || n.text || '')}${l.name ? `<span class="tag">${esc(l.name)}</span>` : ''}</h2>${n.one ? `<p class="one">${esc(n.one)}</p>` : ''}</div>
     <button id="pc" aria-label="收起">收起</button></div><div class="pb">
     ${tabs.length > 1 ? `<div class="tabs" role="tablist">${tabs.map(([k, v]) => `<button role="tab" data-k="${k}" aria-selected="${tab === k}">${esc(v)}</button>`).join('')}</div>` : ''}
     <div class="tp" role="tabpanel">${tabs.length ? n.detail[tab] : ''}</div>${linkHTML(n)}</div>`;
  const ol = panel.querySelector('[data-open-link]'); if (ol) ol.onclick = () => openLink(n.link);
  $('pc').onclick = () => { sel = null; MULTI.clear(); draw(); typeof afterClose === 'function' ? afterClose() : panelView(); };
  panel.querySelectorAll('[role=tab]').forEach(b => b.onclick = () => { tab = b.dataset.k; panelView(); });
  requestAnimationFrame(() => { fitIfNeeded(); if (innerWidth <= 1000) panel.scrollIntoView({block: 'nearest', behavior: 'smooth'}); });
  return true;
}

// ---- presentation: steps lit one by one, details opened -----------------------------------------------------
let PRES = null;
function presSteps() {
  const st = (D.nodes || []).filter(n => n.step).sort((a, b) => a.step - b.step);
  return st.length ? st : (D.nodes || []).filter(n => !isArea(n));
}
function presGo(i) {
  const steps = presSteps(); if (!steps.length) return;
  PRES.i = Math.max(0, Math.min(steps.length - 1, i));
  const n = steps[PRES.i];
  sel = {t: 'node', id: n.id}; MULTI.clear(); mode = 'det';
  draw(); panelView();
  const lit = new Set(steps.slice(0, PRES.i + 1).map(x => x.id));
  $('cv').querySelectorAll('[data-node]').forEach(el => el.classList.toggle('dim', !lit.has(el.dataset.node) && !el.classList.contains('grp')));
  $('cv').classList.add('presenting');
  const st = $('stage'), [cx, cy] = center(n);
  st.scrollTo({left: cx * scale - st.clientWidth / 2, top: cy * scale - st.clientHeight / 2, behavior: 'smooth'});
  if ($('presBar')) $('presBar').querySelector('b').textContent = `${PRES.i + 1} / ${steps.length}　${n.title || ''}`;
}
function presStart() {
  PRES = {i: 0};
  if (!$('presBar')) {
    const b = document.createElement('div'); b.id = 'presBar'; b.className = 'presbar';
    b.innerHTML = '<button data-p="-1" aria-label="上一步">←</button><b></b><button data-p="1" aria-label="下一步">→</button><button data-p="x">退出演示</button>';
    document.body.appendChild(b);
    b.onclick = e => { const p = e.target.dataset.p; if (p === 'x') presStop(); else if (p) presGo(PRES.i + +p); };
  }
  $('presBar').hidden = false; presGo(0);
}
function presStop() {
  PRES = null; if ($('presBar')) $('presBar').hidden = true;
  $('cv').classList.remove('presenting'); sel = null; draw();
  typeof afterClose === 'function' ? afterClose() : panelView();
}
document.addEventListener('keydown', e => {
  if (!PRES || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') { e.preventDefault(); e.stopImmediatePropagation(); presGo(PRES.i + 1); }
  else if (e.key === 'ArrowLeft' || e.key === 'PageUp') { e.preventDefault(); e.stopImmediatePropagation(); presGo(PRES.i - 1); }
  else if (e.key === 'Escape') { e.stopImmediatePropagation(); presStop(); }
}, true);

// ---- export: one standalone SVG built from the same geometry ------------------------------------------------
function exportSVG(opt = {}) {
  const over = opt.overview ?? (mode === 'over'), [W, H] = size(), cs = getComputedStyle(document.documentElement);
  const v = k => cs.getPropertyValue(k).trim() || '#000';
  const white = opt.white !== false;                 // papers and slides: white page, light-theme colours
  const ink = white ? '#191C21' : v('--ink'), ink2 = white ? '#454B55' : v('--ink2'), muted = white ? '#6A707A' : v('--muted');
  const surf = white ? '#FFFFFF' : v('--surface'), bg = white ? '#FFFFFF' : v('--canvas'), alert = white ? '#C8333C' : v('--alert');
  const edge = white ? '#7A808A' : v('--edge'), noteFill = white ? '#FFF1B8' : v('--note');
  const T = (x, y, t, o = {}) => `<text x="${x}" y="${y}" font-size="${o.size || 13}" font-weight="${o.w || 400}" fill="${o.c || ink2}" text-anchor="${o.a || 'middle'}" dominant-baseline="central"${o.mono ? ' font-family="JetBrains Mono, Consolas, monospace"' : ''}>${esc(t)}</text>`;
  const strip = h => String(h || '').replace(/<br\s*\/?>/gi, '\n').replace(/<\/(tr|p|li|div)>/gi, '\n').replace(/<[^>]+>/g, ' ')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').split('\n').map(x => x.replace(/\s+/g, ' ').trim()).filter(Boolean);
  const pic = (id, x, y, w, h, color) => {
    const a = (D.assets || {})[id]; if (!a) return '';
    if (a.kind === 'svg') return `<g color="${color || ink}">${a.svg.replace(/^<svg/, `<svg x="${x}" y="${y}" width="${w}" height="${h}"`)}</g>`;
    const src = (typeof INLINE !== 'undefined' && INLINE[id]) || '';
    return src ? `<image href="${src}" x="${x}" y="${y}" width="${w}" height="${h}" preserveAspectRatio="xMidYMid meet"/>` : '';
  };
  const lc = n => colorOf(n);
  let o = `<rect width="${W}" height="${H}" fill="${bg}"/>`;
  (D.lanes || []).forEach(l => {
    o += `<rect x="12" y="${l.y}" width="${W - 24}" height="${l.h}" rx="20" fill="${l.color}" fill-opacity=".09" stroke="${l.color}" stroke-opacity=".18"/>`;
    o += T(30, l.y + l.h / 2 - 9, l.name, {size: 28, w: 900, c: l.color, a: 'start'}) + T(30, l.y + l.h / 2 + 18, l.role || '', {size: 13, a: 'start'});
  });
  const nodes = D.nodes || [];
  nodes.filter(n => n.kind === 'group').forEach(n => {
    const c = lc(n);
    o += `<rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="16" fill="${c}" fill-opacity=".04" stroke="${c}" stroke-opacity=".6" stroke-width="2" stroke-dasharray="8 6"/>`;
    o += `<rect x="${n.x + 12}" y="${n.y - 11}" width="${(n.title || '').length * 13 + 18}" height="22" rx="6" fill="${bg}"/>` + T(n.x + 21, n.y, n.title || '', {size: 13, w: 700, c, a: 'start'});
  });
  (D.edges || []).forEach(e => {
    const g = geom(e); if (!g) return; const st = e.style || 'main';
    const c = e.color || (st === 'loop' ? alert : st === 'dash' ? edge : lc(node(e.to)));
    if (st === 'main') o += `<path d="${g.d}" stroke="${bg}" stroke-width="11" fill="none" stroke-linecap="round"/><path d="${g.d}" stroke="${c}" stroke-width="5" fill="none" stroke-linecap="round"/>`;
    else o += `<path d="${g.d}" stroke="${c}" stroke-width="2.4" fill="none" stroke-linecap="round"${st === 'dash' ? ' stroke-dasharray="8 7"' : ''}/>`;
    if (g.arrow) o += head(g.end, g.dir, c);
    if (e.label) o += T(g.lab[0], g.lab[1] - 8, e.label, {size: st === 'loop' ? 14 : 13, w: st === 'loop' ? 700 : 400, c: st === 'loop' ? alert : muted});
  });
  (D.labels || []).forEach(l => {
    if (over && (l.style || 'note') === 'note') return;
    const fs = l.size || (l.style === 'alert' ? 14 : 13);
    o += T(l.x, l.y + fs * .7, l.text, {size: fs, w: l.bold || l.style === 'alert' ? 700 : 400, c: l.color || (l.style === 'alert' ? alert : l.style === 'plain' ? ink : muted), a: 'start'});
  });
  nodes.filter(n => n.kind !== 'group').forEach(n => {
    const c = lc(n), k = n.kind || 'stop';
    if (k === 'box') {
      const rows = strip(n.rows), h = over ? 40 : n.h;
      o += `<rect x="${n.x}" y="${n.y}" width="${n.w}" height="${h}" rx="14" fill="${surf}" stroke="${c}" stroke-opacity=".4"/>`;
      if (!over) o += `<path d="M${n.x + 1} ${n.y + 40} H${n.x + n.w - 1}" stroke="${c}" stroke-opacity=".2"/>`;
      o += (n.icon ? pic(n.icon, n.x + 12, n.y + 11, 18, 18, c) : `<rect x="${n.x + 14}" y="${n.y + 16}" width="8" height="8" rx="2" fill="${c}"/>`) + T(n.x + 36, n.y + 20, n.title, {size: 15, w: 700, c, a: 'start'});
      if (!over) rows.forEach((r, i) => { if (50 + i * 22 < n.h) o += T(n.x + 14, n.y + 58 + i * 22, r, {size: 13, a: 'start'}); });
      return;
    }
    if (k === 'shape') {
      o += `<g transform="translate(${n.x} ${n.y})" fill="${n.fill || surf}" stroke="${n.stroke || c}" stroke-width="2">${shapePath(n)}</g>`;
      const lines = String(n.text || '').split('\n'), fs = n.size || 15, iy = n.icon ? 15 : 0;
      if (n.icon) o += pic(n.icon, n.x + n.w / 2 - 13, n.y + n.h / 2 - 15 - (lines.length - 1) * fs * .65, 26, 26, n.color || ink);
      lines.forEach((t, i) => o += T(n.x + n.w / 2, n.y + n.h / 2 + iy + (i - (lines.length - 1) / 2) * fs * 1.35, t, {size: fs, w: n.bold === false ? 400 : 700, c: n.color || ink}));
      return;
    }
    if (k === 'icon' || k === 'image') {
      o += pic(n.asset, n.x, n.y, n.w, n.h, n.color || c);
      if (n.title && !over) o += T(n.x + n.w / 2, n.y + n.h + 14, n.title, {size: 12.5});
      return;
    }
    if (k === 'note') {
      if (over) return;
      o += `<rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="5" fill="${n.fill || noteFill}"/>`;
      String(n.text || '').split('\n').forEach((t, i) => o += T(n.x + 12, n.y + 20 + i * 21, t, {size: 14, c: ink, a: 'start'}));
      return;
    }
    const end = k === 'end';
    o += `<circle cx="${n.x}" cy="${n.y}" r="17" fill="${bg}"/><circle cx="${n.x}" cy="${n.y}" r="10.75" fill="${end ? c : surf}" stroke="${c}" stroke-width="4.5"/>`;
    if (end) o += `<path d="M${n.x - 4} ${n.y} l3 3 5-6" stroke="${surf}" stroke-width="2.6" fill="none" stroke-linecap="round"/>`;
    const ty = end ? n.y + 32 : n.y - 32, tw = (n.title || '').length * 17 + (n.step ? 25 : 0) + (n.icon ? 24 : 0);
    let tx = n.x - tw / 2;
    if (n.step) { o += `<circle cx="${tx + 9.5}" cy="${ty}" r="9.5" fill="${c}"/>` + T(tx + 9.5, ty, String(n.step), {size: 11, w: 500, c: surf, mono: true}); tx += 25; }
    if (n.icon) { o += pic(n.icon, tx, ty - 9, 18, 18, c); tx += 24; }
    o += T(tx, ty, n.title, {size: 17, w: 700, c, a: 'start'});
    if (!over) {
      let y = end ? n.y + 58 : n.y + 34;
      String(n.note || '').split('\n').filter(Boolean).forEach(t => { o += T(n.x, y, t, {size: 13}); y += 18; });
      if ((n.chips || []).length) {
        const cw = n.chips.map(x => chipW(x) + 12);
        let rows = [[]], wsum = 0;
        n.chips.forEach((x, i) => { if (wsum + cw[i] > 138 && rows[rows.length - 1].length) { rows.push([]); wsum = 0; } rows[rows.length - 1].push(i); wsum += cw[i] + 3; });
        let cy = y + 6;
        rows.forEach(r => {
          const rw = r.reduce((a, i) => a + cw[i] + 3, -3); let cx = n.x - rw / 2;
          r.forEach(i => { o += `<rect x="${cx}" y="${cy - 8}" width="${cw[i]}" height="16" rx="5" fill="${surf}" stroke="${c}" stroke-opacity=".3"/>` + T(cx + cw[i] / 2, cy, n.chips[i], {size: 10.5, mono: true}); cx += cw[i] + 3; });
          cy += 20;
        });
      }
    }
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" font-family="Noto Sans SC, Microsoft YaHei, Arial, sans-serif">${o}</svg>`;
}
// rasterize the export SVG (scale x) to a PNG data URI, in the page
function exportPNG(opt = {}, k = 3) {
  const svg = exportSVG(opt), [W, H] = size();
  return new Promise((res, rej) => {
    const im = new Image();
    im.onload = () => { const c = document.createElement('canvas'); c.width = W * k; c.height = H * k;
      const g = c.getContext('2d'); g.scale(k, k); g.drawImage(im, 0, 0); res(c.toDataURL('image/png')); };
    im.onerror = rej;
    im.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  });
}
