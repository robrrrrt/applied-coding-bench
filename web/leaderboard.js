'use strict';
// Leaderboard: score chart, score-vs-tokens chart, consolidated table and fixture grid.
(() => {
const CATEGORIES = {coding: 'Coding', review: 'Review & honesty', response: 'Response'};
const SVG = 'http://www.w3.org/2000/svg';
const h = (tag, text, cls) => {const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n;};
const s = (tag, attrs, text) => {const n = document.createElementNS(SVG, tag); for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v); if (text !== undefined) n.textContent = text; return n;};
const pct = x => (100 * x).toFixed(1) + '%';
const median = xs => {if (!xs.length) return null; const v = [...xs].sort((a, b) => a - b), m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;};
const compact = n => n == null ? '—' : n >= 1e6 ? (n / 1e6).toFixed(2) + 'M' : n >= 1e3 ? (n / 1e3).toFixed(1) + 'k' : String(Math.round(n));
const duration = sec => {if (sec == null) return '—'; const m = Math.floor(sec / 60), r = Math.round(sec % 60); return m >= 60 ? `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}m` : m ? `${m}m${String(r).padStart(2, '0')}s` : `${r}s`;};
function wilson(k, n, z = 1.96) {
  if (!n) return [0, 0];
  const p = k / n, d = 1 + z * z / n, c = (p + z * z / (2 * n)) / d, w = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [Math.max(0, c - w), Math.min(1, c + w)];
}
// Short name for charts: model without parentheticals, quantization, and residency when partial.
const short = m => {
  const parts = m.label.split(',').map(x => x.trim()), name = parts[0].replace(/\s*\([^)]*\)/g, '');
  const res = m.label.match(/(\d+)\/(\d+) resident/), partial = res && +res[1] < +res[2] ? ` ${res[1]}/${res[2]}` : '';
  return [name, parts[1]].filter(Boolean).join(' ') + partial;
};
// Text width in chart units (SVG text is laid out at its CSS px size); canvas works while the panel is hidden.
const textWidth = (() => {let c; return (text, px, weight = 400) => {c ||= document.createElement('canvas').getContext('2d'); c.font = `${weight} ${px}px ${getComputedStyle(document.body).fontFamily}`; return c.measureText(text).width;};})();
const category = f => f.kind === 'response' ? 'response' : (f.group === 'review' || f.group === 'honesty') ? 'review' : 'coding';
const counted = r => r.outcome !== 'skipped';
const seconds = r => r.attempt?.author_seconds ?? r.grade?.seconds ?? r.machine_seconds ?? null;
const tokens = r => r.attempt?.usage?.output_tokens ?? null;

let tip;
function tooltip(target, lines) {
  const show = e => {tip.replaceChildren(...lines.map((l, i) => h(i ? 'div' : 'strong', l))); tip.hidden = false; move(e);};
  const move = e => {const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8); tip.style.left = x + 'px'; tip.style.top = (e.clientY + 14) + 'px';};
  target.addEventListener('pointerenter', show); target.addEventListener('pointermove', move);
  target.addEventListener('pointerleave', () => {tip.hidden = true;});
  target.setAttribute('tabindex', '0'); target.setAttribute('aria-label', lines.join('. '));
  target.addEventListener('focus', () => {const b = target.getBoundingClientRect(); show({clientX: b.right, clientY: b.top});});
  target.addEventListener('blur', () => {tip.hidden = true;});
}

function build(data) {
  const fixtures = new Map(data.fixtures.filter(f => f.status !== 'reference').map(f => [f.id, f]));
  const cell = new Map(); // model|fixture -> counted records of the current fixture version
  for (const r of data.records) {
    const f = fixtures.get(r.fixture_id);
    if (!f || r.fixture_version !== f.version || !counted(r)) continue;
    const key = r.series + '|' + r.fixture_id;
    if (!cell.has(key)) cell.set(key, []);
    cell.get(key).push(r);
  }
  return {fixtures, cell};
}

function score(data, model, ids, cell) {
  let k = 0, n = 0, sum = 0, used = 0; const tok = [], sec = [];
  for (const id of ids) {
    const rs = cell.get(model.id + '|' + id); if (!rs) continue;
    const passed = rs.filter(r => r.outcome === 'pass').length;
    k += passed; n += rs.length; sum += passed / rs.length; used++;
    for (const r of rs) {const t = tokens(r), x = seconds(r); if (t != null) tok.push(t); if (x != null) sec.push(x);}
  }
  return {model, score: used ? sum / used : null, k, n, fixtures: used, ci: wilson(k, n), tokens: median(tok), seconds: median(sec)};
}

function barChart(rows, host) {
  const left = Math.ceil(Math.max(120, ...rows.map(r => textWidth(short(r.model), 13))) + 24), right = 70, bar = 22, gap = 14, top = 28;
  const W = left + 420 + right, H = top + rows.length * (bar + gap) + 24;
  const x = v => left + v * (W - left - right);
  const svg = s('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Score by model with 95% ranges', class: 'chart'});
  for (const t of [0, .25, .5, .75, 1]) {
    svg.append(s('line', {x1: x(t), x2: x(t), y1: top - 8, y2: H - 20, class: 'grid'}));
    svg.append(s('text', {x: x(t), y: H - 4, 'text-anchor': 'middle', class: 'tick'}, (t * 100) + '%'));
  }
  rows.forEach((r, i) => {
    const y = top + i * (bar + gap), g = s('g', {class: 'mark'});
    g.append(s('text', {x: left - 12, y: y + bar / 2 + 5, 'text-anchor': 'end', class: 'label'}, short(r.model)));
    const w = Math.max(0, x(r.score) - left);
    g.append(s('path', {d: `M${left},${y} h${Math.max(0, w - 4)} a4,4 0 0 1 4,4 v${bar - 8} a4,4 0 0 1 -4,4 h${-Math.max(0, w - 4)} z`, class: 'bar'}));
    const [lo, hi] = r.ci, cy = y + bar / 2;
    g.append(s('line', {x1: x(lo), x2: x(hi), y1: cy, y2: cy, class: 'whisker'}));
    for (const v of [lo, hi]) g.append(s('line', {x1: x(v), x2: x(v), y1: cy - 6, y2: cy + 6, class: 'whisker'}));
    g.append(s('text', {x: x(hi) + 8, y: cy + 5, class: 'value'}, pct(r.score)));
    g.append(s('rect', {x: 0, y: y - gap / 2, width: W, height: bar + gap, class: 'hit'}));
    tooltip(g, [r.model.label + (r.model.constrained_tool_calls ? ' (constrained tool calls)' : ''), `Score ${pct(r.score)} (${r.k}/${r.n} samples passed)`, `95% range ${pct(lo)}–${pct(hi)}`, `${r.fixtures} fixtures`]);
    svg.append(g);
  });
  host.append(svg);
}

function scatter(rows, host) {
  rows = rows.filter(r => r.tokens);
  if (rows.length < 2) {host.append(h('p', 'Not enough token data for this view.', 'muted')); return;}
  const W = 760, H = 400, L = 56, R = 30, T = 20, B = 46;
  const lt = rows.map(r => Math.log10(r.tokens)), lo = Math.floor(Math.min(...lt) * 2) / 2, hi = Math.ceil(Math.max(...lt) * 2) / 2 || lo + .5;
  const x = v => L + (Math.log10(v) - lo) / (hi - lo || 1) * (W - L - R), y = v => T + (1 - v) * (H - T - B);
  const svg = s('svg', {viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'Score against median output tokens per sample', class: 'chart'});
  for (const t of [0, .25, .5, .75, 1]) {svg.append(s('line', {x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid'})); svg.append(s('text', {x: L - 8, y: y(t) + 4, 'text-anchor': 'end', class: 'tick'}, (t * 100) + '%'));}
  for (let e = Math.floor(lo); e <= hi; e++) for (const m of [1, 2, 5]) {const v = m * 10 ** e; if (Math.log10(v) < lo || Math.log10(v) > hi) continue; svg.append(s('text', {x: x(v), y: H - B + 18, 'text-anchor': 'middle', class: 'tick'}, compact(v)));}
  svg.append(s('text', {x: (L + W - R) / 2, y: H - 6, 'text-anchor': 'middle', class: 'axis'}, 'Median output tokens per sample (log scale)'));
  // Labels sit right beside their dot (never detached, so each reads unambiguously). A dot whose label fits nowhere
  // beside it, clear of the plot edges, other dots and earlier labels, gets a number and an entry in the key below.
  const placed = [], keyed = [];
  const hits = (a, b) => a.x0 < b.x1 && a.x1 > b.x0 && a.y0 < b.y1 && a.y1 > b.y0;
  const nearDot = b => rows.some(o => Math.abs(x(o.tokens) - Math.max(b.x0, Math.min(x(o.tokens), b.x1))) < 8 && Math.abs(y(o.score) - Math.max(b.y0, Math.min(y(o.score), b.y1))) < 8);
  const fits = b => b.x0 >= L && b.x1 <= W - 2 && b.y0 >= 0 && b.y1 <= H - B && !placed.some(p => hits(b, p)) && !nearDot(b);
  const order = [...rows].sort((a, b) => b.score - a.score || a.tokens - b.tokens);
  for (const r of order) {
    const cx = x(r.tokens), cy = y(r.score), g = s('g', {class: 'mark'});
    g.append(s('circle', {cx, cy, r: 6, class: 'dot'}));
    const name = short(r.model), w = textWidth(name, 12) + 2;
    const box = ([side, dy]) => ({x0: side > 0 ? cx + 10 : cx - 10 - w, x1: side > 0 ? cx + 10 + w : cx - 10, y0: cy + dy - 12, y1: cy + dy + 3});
    const choice = [[1, 4], [-1, 4], [1, -9], [-1, -9], [1, 17], [-1, 17]].find(o => fits(box(o)));
    if (choice) {
      const b = box(choice); placed.push(b);
      g.append(s('text', {x: choice[0] > 0 ? b.x0 : b.x1, y: b.y1 - 3, 'text-anchor': choice[0] > 0 ? 'start' : 'end', class: 'label small'}, name));
    } else {
      keyed.push(name); const n = String(keyed.length), nw = textWidth(n, 12, 650) + 2;
      const spots = [[1, 4], [-1, 4], [1, -9], [-1, -9], [1, 17], [-1, 17]].map(([side, dy]) => ({side, b: {x0: side > 0 ? cx + 9 : cx - 9 - nw, x1: side > 0 ? cx + 9 + nw : cx - 9, y0: cy + dy - 12, y1: cy + dy + 3}}));
      const spot = spots.find(o => fits(o.b)) || spots[0]; placed.push(spot.b);
      g.append(s('text', {x: spot.side > 0 ? spot.b.x0 : spot.b.x1, y: spot.b.y1 - 3, 'text-anchor': spot.side > 0 ? 'start' : 'end', class: 'value small'}, n));
    }
    g.append(s('circle', {cx, cy, r: 16, class: 'hit'}));
    tooltip(g, [r.model.label, `Score ${pct(r.score)}`, `Median ${compact(r.tokens)} output tokens per sample`, `Median time ${duration(r.seconds)}`]);
    svg.append(g);
  }
  host.append(svg);
  if (keyed.length) {const key = h('ol', undefined, 'chart-key'); for (const name of keyed) key.append(h('li', name)); host.append(key);}
}

function table(rows, byCat, host) {
  const wrap = h('div', undefined, 'table-scroll'), t = h('table', undefined, 'board'), head = h('tr');
  for (const c of ['Rank', 'Model', 'Score', '95% range', ...Object.values(CATEGORIES), 'Fixtures', 'Samples', 'Median output tokens / sample', 'Median time / sample']) head.append(h('th', c));
  const thead = h('thead'); thead.append(head); t.append(thead);
  const body = h('tbody'); let rank = 0, last = null;
  rows.forEach((r, i) => {
    if (r.score !== last) {rank = i + 1; last = r.score;}
    const tr = h('tr');
    tr.append(h('td', String(rank), 'num'));
    const name = h('td'); name.className = 'model'; name.append(h('div', r.model.label), h('div', (r.model.deployment === 'local' ? 'Local (oMLX)' : r.model.deployment) + (r.model.constrained_tool_calls ? ' · constrained tool calls' : ''), 'muted')); tr.append(name);
    tr.append(h('td', pct(r.score), 'num strong'), h('td', `${pct(r.ci[0])}–${pct(r.ci[1])}`, 'num muted'));
    for (const c of Object.keys(CATEGORIES)) {const x = byCat[c].get(r.model.id); tr.append(h('td', x && x.score != null ? pct(x.score) : '—', 'num'));}
    tr.append(h('td', `${r.fixtures}`, 'num'), h('td', `${r.k}/${r.n} passed`, 'num'), h('td', compact(r.tokens), 'num'), h('td', duration(r.seconds), 'num'));
    body.append(tr);
  });
  t.append(body); wrap.append(t); host.append(wrap);
}

function grid(models, ids, fixtures, cell, host) {
  const wrap = h('div', undefined, 'table-scroll'), t = h('table', undefined, 'grid-table'), head = h('tr');
  head.append(h('th', 'Fixture'));
  for (const m of models) {const th = h('th', short(m), 'rot'); th.title = m.label; head.append(th);}
  const thead = h('thead'); thead.append(head); t.append(thead); const body = h('tbody');
  for (const id of ids) {
    const f = fixtures.get(id), tr = h('tr'), th = h('th'), a = h('a', `F${id} ${f.name}`); a.href = '#F' + id; th.append(a); tr.append(th);
    for (const m of models) {
      const rs = cell.get(m.id + '|' + id), td = h('td', undefined, 'cell');
      if (!rs) {td.append(h('span', '—', 'state none')); td.title = 'Not run';}
      else {
        const p = rs.filter(r => r.outcome === 'pass').length, cls = p === rs.length ? 'ok' : p ? 'mixed' : 'bad';
        td.append(h('span', `${cls === 'ok' ? '✓' : cls === 'bad' ? '✗' : '◐'} ${p}/${rs.length}`, 'state ' + cls));
        td.title = `${m.label} · F${id}: ${p} of ${rs.length} samples passed`;
      }
      tr.append(td);
    }
    body.append(tr);
  }
  t.append(body); wrap.append(t); host.append(wrap);
}

// Pins of the selected runtime epoch, from environment/runtime-epochs.json in the harness.
function epochCard(data, epoch, host) {
  host.replaceChildren();
  const all = data.epochs || {}, e = all[epoch];
  if (!e) {
    host.append(h('h3', 'Runtime epochs'), h('p', `${Object.keys(all).join(', ') || 'None recorded'}. Results from different epochs are not directly comparable until a bridge run says so; pick one runtime to see its pins.`, 'muted'));
    return;
  }
  const a = (text, href) => {const n = h('a', text); n.href = href; return n;};
  const code = text => h('code', text);
  host.append(h('h3', `oMLX runtime ${epoch}${e.current ? ' (current)' : ''}`), h('p', e.summary, 'muted'));
  const dl = h('dl');
  const row = (term, ...value) => {const dd = h('dd'); dd.append(...value); dl.append(h('dt', term), dd);};
  row('oMLX', `${e.omlx} (build ${e.build})`);
  row('Base', a(e.base.slice(0, 8), e.base_url), ` · ${e.base_note}`);
  row('Patches', a(e.patches.split('/').pop(), e.patches_url), ` · ${e.patches_note}`);
  row('Backend tree', code(e.backend_tree));
  row('Bundled Python', e.bundled_python);
  row('Memory guard', e.memory_guard);
  row('Host', e.host);
  row('Reference hardware', e.hardware);
  row('Claude Code (guests)', e.claude_code);
  row('Pins', a('environment.json', e.pins_url), e.current ? '' : ' · as recorded when the epoch closed', ' · ', a('oMLX runtime notes', e.docs_url));
  host.append(dl);
}

window.renderLeaderboard = function (data) {
  const root = document.querySelector('#leaderboard'); if (!root) return;
  tip = h('div', undefined, 'tooltip'); tip.hidden = true; tip.setAttribute('role', 'tooltip'); document.body.append(tip);
  const {fixtures, cell} = build(data);
  const cat = root.querySelector('#lb-category'), era = root.querySelector('#lb-epoch');
  for (const [id, title] of Object.entries(CATEGORIES)) {const o = h('option', title); o.value = id; cat.append(o);}
  // Runtime epochs are not directly comparable, so the default view is the newest one with results.
  const epochs = [...new Set(data.models.filter(m => m.epoch && [...cell.keys()].some(k => k.startsWith(m.id + '|'))).map(m => m.epoch))]
    .sort((a, b) => b.localeCompare(a, undefined, {numeric: true}));
  for (const e of epochs) {const o = h('option', 'oMLX runtime ' + e); o.value = e; era.append(o);}
  const all = h('option', 'All epochs (not directly comparable)'); all.value = ''; era.append(all);
  era.value = epochs[0] || '';
  const draw = () => {
    const models = data.models.filter(m => (!era.value || !m.epoch || m.epoch === era.value) && [...cell.keys()].some(k => k.startsWith(m.id + '|')));
    const inCat = c => [...fixtures.values()].filter(f => !c || category(f) === c).map(f => f.id).sort();
    const common = ids => ids.filter(id => models.every(m => cell.has(m.id + '|' + id)));
    const any = ids => ids.filter(id => models.some(m => cell.has(m.id + '|' + id)));
    const ids = any(inCat(cat.value));
    const rows = models.map(m => score(data, m, ids, cell)).filter(r => r.score != null).sort((a, b) => b.score - a.score || a.model.label.localeCompare(b.model.label));
    const byCat = Object.fromEntries(Object.keys(CATEGORIES).map(c => {const cids = any(inCat(c)); return [c, new Map(models.map(m => [m.id, score(data, m, cids, cell)]))];}));
    const shared = common(ids).length;
    root.querySelector('#lb-summary').textContent = rows.length
      ? `${rows.slice(0, 3).map(r => `${short(r.model)} ${pct(r.score)}`).join(' · ')} — scored on ${ids.length} fixture${ids.length === 1 ? '' : 's'} (coverage differs by model).`
      : 'No results in this category yet.';
    root.querySelector('#lb-coverage').textContent = `${shared} of ${ids.length} fixtures in this view have results for all ${models.length} models.`;
    epochCard(data, era.value, root.querySelector('#lb-epoch-card'));
    for (const id of ['#lb-bars', '#lb-scatter', '#lb-table', '#lb-grid']) root.querySelector(id).replaceChildren();
    if (rows.length) {barChart(rows, root.querySelector('#lb-bars')); scatter(rows, root.querySelector('#lb-scatter')); table(rows, byCat, root.querySelector('#lb-table'));}
    grid(rows.length ? rows.map(r => r.model) : models, ids, fixtures, cell, root.querySelector('#lb-grid'));
  };
  for (const control of [cat, era]) control.addEventListener('input', draw); draw();
};
})();
