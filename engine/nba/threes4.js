// NBA nights with 4+ made threes (owner 2026-12-14; nba/threes4.py builds the data -> markets/threes4_nba.json and this page,
// nba/threes.html). Shot maps of those nights vs the same players' other nights (makes vs misses, where they shoot, where the
// defenses they faced allow shots) + 'Is it the defense?'. Colours: the site's intensity scale (HEAT block, as nba/page.js).
(function(){
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
const HEAT = {hot: [[112, 28, 34], [204, 42, 38], [255, 112, 32], [255, 190, 46]], cold: [[28, 52, 124], [40, 100, 222], [36, 168, 255], [84, 228, 255]],
  good: [[20, 86, 52], [30, 158, 84], [58, 220, 108], [178, 238, 62]], bad: [[106, 22, 40], [196, 36, 60], [255, 64, 92], [255, 112, 156]]};
function heatRGBA(side, t){
  const S = HEAT[side]; t = Math.max(0, Math.min(1, t || 0));
  if (t < .15) return [...S[0], .7 * t / .15];
  const x = (t - .15) / .85 * 3, i = Math.min(2, Math.floor(x)), f = x - i, A = S[i], B = S[i + 1];
  return [A[0] + (B[0] - A[0]) * f, A[1] + (B[1] - A[1]) * f, A[2] + (B[2] - A[2]) * f, .7 + .25 * x / 3];
}
const heatCss = (side, t, w = 1) => { const c = heatRGBA(side, t * (.35 + .65 * w)); c[3] *= .75 + .25 * w;
  return `rgba(${Math.round(c[0])},${Math.round(c[1])},${Math.round(c[2])},${c[3].toFixed(3)})`; };
const CAP = .45;                                                 // |log ratio| at the top of the scale (the shot map's attempts cap)
const SIDES = {mm: ['good', 'bad'], sh: ['hot', 'cold'], al: ['hot', 'cold']};
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const X = x => (x + .5) * 6, Y = y => (y + 4.5) * 6;
const P1 = v => v == null ? '–' : Number(v).toFixed(1) + '%';
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const dShort = s => { const [y, m, d] = String(s).split('-').map(Number); return MON[m - 1] + ' ' + d; };
let D = null, PICK = 'all', DOTS = true;
try { const q = new URLSearchParams(location.search).get('p'); if (q) PICK = q; } catch (e) {}

function dec(s, div){
  if (!s) return null; const g = [];
  for (let r = 0; r < 12; r++){ const row = [];
    for (let c = 0; c < 17; c++){ const i = (r * 17 + c) * 2, a = s[i], b = s[i + 1];
      row.push(a === '_' && b === '_' ? null : (B64.indexOf(a) * 64 + B64.indexOf(b)) / div); }
    g.push(row); }
  return g;
}
function zoneAt(r, c){
  const x = c * 3 + 1.5, y = r * 3 - 4 + 1.5, d = Math.hypot(x - 25, y - 1.25);
  if (y <= 10.2){ if (Math.abs(x - 25) >= 22) return 'corner three'; }
  else if (d >= 23.75) return 'above-break three';
  if (d <= 4) return 'at the rim';
  if (Math.abs(x - 25) <= 8 && y <= 15) return 'in the paint';
  return 'mid-range';
}
const pc = v => (v >= 1 ? '+' : '−') + Math.abs(Math.round((v - 1) * 100)) + '%';
const cur = () => PICK === 'all' ? Object.assign({id: 'all', n: 'these players'}, D.all) : (D.p.find(p => String(p.id) === PICK) || Object.assign({id: 'all', n: 'these players'}, D.all));

function court(vals, k, dots){
  const dn = dec(D.lg.d, 1), dmax = Math.max(...dn.flat().filter(x => x != null)), [up, down] = SIDES[k];
  let cells = '';
  for (let r = 0; r < 12; r++) for (let c = 0; c < 17; c++){
    const v = vals && vals[r][c]; if (v == null || !(v > 0)) continue;
    const w = dn[r][c] == null ? .45 : Math.max(.45, Math.min(1, Math.sqrt(dn[r][c] / dmax) * 1.4));
    cells += `<rect x="${c * 18 + 1}" y="${r * 18 + 1}" width="16" height="16" rx="2.5" fill="${heatCss(v >= 1 ? up : down, Math.abs(Math.log(v)) / CAP, w)}" data-rc="${r}:${c}"/>`;
  }
  const cx = X(25), cy = Y(1.25), R = 23.75 * 6;
  return `<rect x="0" y="0" width="306" height="216" fill="#101a1f"/><g>${cells}</g>
    <g class="t4-court"><rect x="0.5" y="${Y(-4)}" width="305" height="${(216 - Y(-4) - .5).toFixed(1)}"/>
      <rect x="${X(17)}" y="${Y(-4)}" width="96" height="114"/><circle cx="${cx}" cy="${Y(15)}" r="36"/>
      <path d="M${cx - 24},${cy} A24,24 0 0 0 ${cx + 24},${cy}"/><line x1="${X(22)}" y1="${Y(0)}" x2="${X(28)}" y2="${Y(0)}"/>
      <circle cx="${cx}" cy="${cy}" r="4.5" class="hoop"/>
      <path d="M${X(3)},${Y(-4)} L${X(3)},${Y(10.2)} A${R},${R} 0 0 0 ${X(47)},${Y(10.2)} L${X(47)},${Y(-4)}"/></g><g>${dots || ''}</g>`;
}
function dotsOf(s){
  let out = '';
  for (let i = 0; i + 1 < s.length; i += 2){
    let v = B64.indexOf(s[i]) * 64 + B64.indexOf(s[i + 1]); const made = v % 2; v = (v - made) / 2;
    const x = v % 51, y = Math.floor(v / 51) - 4; if (y > 31) continue;
    out += made ? `<circle cx="${X(x)}" cy="${Y(y)}" r="2.9" fill="#FFD54A" stroke="#1a1a1a" stroke-width=".6"/>`
                : `<circle cx="${X(x)}" cy="${Y(y)}" r="2.2" fill="none" stroke="rgba(255,255,255,.85)" stroke-width="1"/>`;
  }
  return out;
}
function drawMaps(){
  const P = cur();
  document.querySelectorAll('.t4-box').forEach(el => {
    const g = el.dataset.g, k = el.dataset.k, G = P[g];
    if (!G){ el.innerHTML = '<p class="t4-note">No other nights yet.</p>'; return; }
    const vals = dec(G[k], 100);
    const dots = g === 'H' && k === 'mm' && P.id !== 'all' && DOTS && P.dots ? dotsOf(P.dots) : '';
    const lab = {mm: 'Makes vs misses', sh: 'Where they shoot', al: 'Where the defenses allow shots'}[k] + (g === 'H' ? ' on 4+ nights' : ' on other nights');
    el.innerHTML = `<svg viewBox="0 0 306 216" role="img" aria-label="${lab}, against the league average">${court(vals, k, dots)}</svg><div class="t4-tip" hidden></div>`;
    const svg = el.querySelector('svg'), tip = el.querySelector('.t4-tip');
    const show = e => {
      const t = e.target.closest('rect[data-rc]'); if (!t || !vals){ tip.hidden = true; return; }
      const [r, c] = t.dataset.rc.split(':').map(Number);
      tip.textContent = `${zoneAt(r, c)} · ${k === 'mm' ? 'FG%' : 'attempts'} ${pc(vals[r][c])} vs league`; tip.hidden = false;
      const b = el.getBoundingClientRect(), tw = tip.offsetWidth;
      let lx = e.clientX - b.left + 10; if (lx + tw > b.width) lx = Math.max(0, e.clientX - b.left - tw - 10);
      tip.style.left = lx + 'px'; tip.style.top = Math.max(0, e.clientY - b.top - 30) + 'px';
    };
    svg.addEventListener('pointermove', show); svg.addEventListener('pointerdown', show); svg.addEventListener('pointerleave', () => { tip.hidden = true; });
  });
}
function key(){
  const grad = (dn, up) => `linear-gradient(90deg,${[1, .7, .4, .15].map(t => heatCss(dn, t)).join(',')},transparent 50%,${[.15, .4, .7, 1].map(t => heatCss(up, t)).join(',')})`;
  const lo = '−' + Math.round((1 - Math.exp(-CAP)) * 100) + '%', hi = '+' + Math.round((Math.exp(CAP) - 1) * 100) + '%';
  document.getElementById('t4key').innerHTML = `<span>Makes vs misses: more misses ${lo} <b style="background:${grad('bad', 'good')}"></b> ${hi} more makes</span>
    <span>Attempts: less ${lo} <b style="background:${grad('cold', 'hot')}"></b> ${hi} more</span><span>Brighter = bigger gap · faded squares = spots the league rarely shoots from</span>`;
}
function lead(){
  const P = cur(), H = P.H, O = P.O, lg = D.lg.st, who = P.id === 'all' ? 'these players' : esc(P.n);
  document.getElementById('t4sub').textContent = `NBA · ${D.nights} nights by ${D.players} players · ${dShort(D.first)} – ${dShort(D.last)} · ${D.games} games`;
  document.getElementById('t4lead').innerHTML = `On their 4+ nights ${who} took <b>${H.a3}</b> threes a game in <b>${H.mn}</b> minutes and made <b>${P1(H.st.p3)}</b> of them`
    + (O ? `, against <b>${O.a3}</b> in <b>${O.mn}</b> minutes and <b>${P1(O.st.p3)}</b> on their other nights` : '')
    + `. The defenses faced on those nights let <b>${P1(H.ad && H.ad.a3)}</b> of opponents’ shots be threes`
    + (O && O.ad ? `, vs <b>${P1(O.ad.a3)}</b> on the other nights` : '') + ` (league ${P1(lg.sh3)}).`;
  const nt = document.getElementById('t4nights');
  nt.textContent = P.id === 'all' ? 'Pick a player to list his 4+ nights and plot each shot.'
    : 'His 4+ nights: ' + P.nights.map(([d, o, m, a]) => `${dShort(d)} vs ${o} ${m} of ${a}`).join(' · ');
}
function tables(){
  const P = cur(), lg = D.lg.st;
  const cell = (v, base, fg) => { if (v == null) return '<td>–</td>'; const c = fg && base != null ? (v >= base + 3 ? ' class="up"' : v <= base - 3 ? ' class="dn"' : '') : ''; return `<td${c}>${P1(v)}</td>`; };
  const tab = (title, col, keys, part) => `<h3 style="margin:4px 0 0;font-size:15px">${title}</h3><div class="t4-tw"><table>
    <thead><tr class="grp"><th></th><th colspan="2">4+ nights</th><th colspan="2">Other nights</th><th colspan="2">League</th></tr>
    <tr><th>${part === 'z' ? 'Zone' : 'Spot (as drawn)'}</th><th>Share</th><th>${col}</th><th>Share</th><th>${col}</th><th>Share</th><th>${col}</th></tr></thead><tbody>
    ${keys.map(([k, lab]) => { const L = lg[part][k], h = P.H.st[part][k], o = P.O ? P.O.st[part][k] : [null, null];
      return `<tr><td>${lab}</td>${cell(h[0])}${cell(h[1], L[1], true)}${cell(o[0])}${cell(o[1], L[1], true)}${cell(L[0])}${cell(L[1])}</tr>`; }).join('')}</tbody></table></div>`;
  document.getElementById('t4tabs').innerHTML =
    tab('Share of attempts and FG% by zone', 'FG%', [['rim', 'At the rim'], ['paint', 'Paint'], ['mid', 'Mid-range'], ['c3', 'Corner three'], ['ab3', 'Above-break three']], 'z')
    + tab('Threes by spot: share of threes and 3P%', '3P%', [['cL', 'Corner, left'], ['wL', 'Wing, left'], ['top', 'Top'], ['wR', 'Wing, right'], ['cR', 'Corner, right']], 's3')
    + `<p class="t4-note">Threes as a share of all their shots: ${P1(P.H.st.sh3)} on 4+ nights${P.O ? ', ' + P1(P.O.st.sh3) + ' on other nights' : ''} (league ${P1(lg.sh3)}). Green / red = 3+ points above / below the league’s FG% there.</p>`;
}
function volume(){
  const v = D.volume, el = document.getElementById('t4vol');
  if (!v){ el.hidden = true; return; }
  el.hidden = false;
  const h = v.h, o = v.o, pt = v.parts, sh = k => Math.round(100 * pt[k] / v.lt) + '%';
  const pc = x => x == null ? '—' : (100 * x).toFixed(0) + '%', f1 = x => x == null ? '—' : x.toFixed(1), x2 = x => x.toFixed(2) + '×';
  const row = (lab, a, b, c, sub) => `<tr${sub ? ' class="sub"' : ''}><td>${lab}</td><td>${a}</td><td>${b}</td><td>${c == null ? '' : c}</td></tr>`;
  const s = v.sel;
  document.getElementById('t4volb').innerHTML = `
    <p>All players with a 4+ night: <b>${h.a3.toFixed(1)}</b> threes attempted a game on those nights vs <b>${o.a3.toFixed(1)}</b> on their other nights (${(h.a3 / o.a3).toFixed(1)}×). ‘Of the gap’ is each part’s share of that difference (log scale).</p>
    <div class="t4-tw"><table><thead><tr><th>Part</th><th>4+ nights</th><th>Other</th><th>Of the gap</th></tr></thead><tbody>
      ${row('His share of his team’s threes while he’s on the floor', x2(h.sh), x2(o.sh), sh('sh'))}
      ${row('· shots a minute vs his teammates', x2(h.us), x2(o.us), sh('us'), 1)}
      ${row('· threes share of his shots', pc(h.fs), pc(o.fs), sh('ts'), 1)}
      ${row('Minutes', f1(h.mn), f1(o.mn), sh('mn'))}
      ${row('His team’s threes per possession', h.tr.toFixed(3), o.tr.toFixed(3), sh('tr'))}
      ${row('Pace (team possessions per 48)', f1(h.pace), f1(o.pace), sh('pace'))}
    </tbody></table></div>
    <h3 style="margin:4px 0 0;font-size:15px">Around those nights</h3>
    <div class="t4-tw"><table><thead><tr><th></th><th>4+ nights</th><th>Other</th><th></th></tr></thead><tbody>
      ${row('Started', pc(h.st), pc(o.st))}
      ${row('Minutes when starting', f1(h.smn), f1(o.smn))}
      ${row('Minutes off the bench', f1(h.bmn), f1(o.bmn))}
      ${row('A regular teammate out (24+ min)', pc(h.ro), pc(o.ro))}
      ${row('Overtime', pc(h.ot), pc(o.ot))}
      ${row('His team won (a result, not a cause)', pc(h.won), pc(o.won))}
    </tbody></table></div>
    ${s && s.a3 ? `<p><b>Much of it is the filter.</b> Keep each player’s attempts exactly as they were night by night and give him his season 3P% on every shot (no hot hand): the nights that reach 4 makes average <b>${s.a3.toFixed(1)}</b> attempts, against <b>${h.a3.toFixed(1)}</b> actual. Picking nights by makes picks his high-volume nights. Those nights did come a little more often than his normal 3P% gives (${s.act} vs ${s.n} expected), so some is hot shooting.</p>` : ''}
    <p class="t4-note">The part you can see before tip is mostly minutes and whether he starts; the threes projection already uses both. Pace and the defense add almost nothing.</p>`;
}
function defense(){
  const f = D.defense, el = document.getElementById('t4def');
  if (!f){ el.hidden = true; return; }
  el.hidden = false;
  const sg = v => (v > 0 ? '+' : '') + v.toFixed(1) + '%';
  document.getElementById('t4defb').innerHTML = `
    <p><b>Barely.</b> Defenses do pass attempts on: a player’s threes attempted rose with how many threes his opponent allowed a game so far, to the power <b>${f.b.toFixed(2)}</b> (±${f.se.toFixed(2)}; fit on ${f.fit}, ${f.n_fit.toLocaleString()} player-games, using only numbers known before tip). On this season’s games, which the fit never saw, it improved the forecast in both halves (${f.h1.toFixed(1)} and ${f.h2.toFixed(1)} deviance per 1,000 games; below 0 = better). But defenses differ little: from the 10th to the 90th percentile this season it moves his attempts <b>${sg(f.lo)}</b> to <b>${sg(f.hi)}</b>. The threes projection already counts it.</p>
    <p>On the 4+ nights the opponents allowed <b>${f.h_dfa.toFixed(2)}×</b> the league’s threes a game, against <b>${f.o_dfa.toFixed(2)}×</b> on the same players’ other nights. A defense’s 3P% allowed carried nothing over to the shooter (${f.pb.toFixed(2)} ± ${f.pse.toFixed(2)} on the log-odds scale).</p>
    <p>What changed was the night: <b>${f.h_act}</b> attempts vs <b>${f.o_act}</b>, in <b>${f.h_mn}</b> minutes vs <b>${f.o_mn}</b>. Before tip the numbers expected <b>${f.h_pre}</b> vs <b>${f.o_pre}</b>${f.seen != null ? `, so they saw <b>${f.seen}%</b> of the extra volume` : ''}, mostly from minutes trending up (${f.h_m10} vs ${f.o_m10} over the last 10) and his own rate. The rest happened during the game.</p>
    <p class="t4-note">These counts need 5+ earlier games for the player and the opponent (${f.n_h} of the 4+ nights).</p>`;
}
function pick(){
  const sel = document.getElementById('t4pick');
  sel.innerHTML = `<option value="all">All players (${D.nights} nights)</option>` + D.p.map(p => `<option value="${p.id}">${esc(p.n)} (${esc(p.t)}) · ${p.k} night${p.k === 1 ? '' : 's'}</option>`).join('');
  if (!D.p.some(p => String(p.id) === PICK)) PICK = 'all';
  sel.value = PICK;
  sel.onchange = () => { PICK = sel.value; render(); };
  const dl = document.getElementById('t4dots'); dl.onchange = () => { DOTS = dl.checked; drawMaps(); };
}
function render(){
  document.getElementById('t4dotl').hidden = PICK === 'all';
  lead(); drawMaps(); tables();
}
fetch('../markets/threes4_nba.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => {
  if (!d || !d.all){ document.getElementById('t4lead').textContent = 'No data yet: the next NBA run builds it.'; return; }
  D = d; pick(); key(); volume(); defense(); render();
}).catch(() => { document.getElementById('t4lead').textContent = 'The data didn’t load. Refresh to try again.'; });
})();
