// ★ on NBA rows (owner 2026-11-07: 'add the stars to the screener bets as well'): the player's archetype x this stat x the shown
// price's odds range made money in NBA straights by archetype on the Profit page (markets/arch_odds_nba.json: last 30 days, 20+
// bets, won more than priced, positive return). Same test as the NBA Ladder edges ★. Picked after the fact: a lead, not a rule.
let SC_AODDS = null;
try { fetch('markets/arch_odds_nba.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => { if (d && d.cells){ SC_AODDS = d.cells; if (window.render) window.render(); } }).catch(() => {}); } catch (e) {}
const SC_STN = {pts: 'Points', reb: 'Rebounds', ast: 'Assists', fg3m: 'Threes', dd: 'Double-double', tdbl: 'Triple-double'};
const SC_OB = [[-1e9, 99, 'minus money'], [100, 150, '+100–150'], [151, 350, '+151–350'], [351, 600, '+351–600'], [601, 800, '+601–800'],
               [801, 1200, '+801–1200'], [1201, 1500, '+1201–1500'], [1501, 2500, '+1501–2500'], [2501, 10000, '+2501–10000'], [10001, 1e9, 'over +10000']];
// defense rating (nba/defrate.py -> markets/drate_nba.json, owner 2026-11-14 'show all'): how far tonight's defense moves this over
// away from the market price (pts at a 50/50 line); tough ran 3-5 pts under the price on unseen data, no grade beat it after the vig
let SC_DR = null;
try { fetch('markets/drate_nba.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => { if (d && d.games){ SC_DR = d.games; if (window.render) window.render(); } }).catch(() => {}); } catch (e) {}
// rungs above the 50/50 rung (owner 2026-11-26: 'a label that measures how many rungs above 50/50 something is'; twin of mkt.js
// rungH / profit.py rung_heights): his Kalshi ladder for the stat, rungs with a 10c-or-less spread, the 50/50 rung = mid nearest
// 50c; only numbers Kalshi lists (a book's line at the same number counts). SC_RH[sport]['gid|name|kind'] = {L: [lines], i0, m0}
// Kalshi mixes (owner 2026-12-29: 'Add mixes filter to screener page as well', after the NBA Ladders tab's Show / Hide mixes): the
// Profit page's NBA over criteria mixes for Kalshi with their records since the study (markets/mixes_nba.json, research/fwd_mixes.py,
// refreshed nightly). scKCrit is the twin of nba/page.js kCrit and research/fwd_mixes.py kcrit -- keep the three the same: the price
// half from the Kalshi rung at this line (our raw chance vs the ask + fee, ours vs the mid, rung step vs the 50/50 rung over rungs with a
// 5c-or-less spread and mid 3-97c, quote width), the rest from the NBA projection run (site.py ctx_nba kc / st). NBA pts / reb / ast /
// 3PM rows with a Kalshi rung at that number only. Display + filter, nothing tracked.
let SC_MIXK = null;
try { fetch('markets/mixes_nba.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => { if (d && d.mixes){ SC_MIXK = d; if (window.render) window.render(); } }).catch(() => {}); } catch (e) {}
function scKCrit(q){
  const u = q.u, kc = q.kc, L = q.L, o = u.p, cost = u.ya + .07 * u.ya * (1 - u.ya), e = o / cost - 1, g = o - u.mid, out = [];
  out.push(e >= .40 ? 'our edge 40%+' : e >= .15 ? 'our edge 15-40%' : e >= .05 ? 'our edge 5-15%' : e >= 0 ? 'our edge 0-5%' : 'our edge under 0');
  out.push(g >= .05 ? 'ours 5+ pts over the mid' : g <= -.05 ? 'ours 5+ pts under the mid' : 'ours within 5 pts of the mid');
  let i0 = 0; L.forEach((x, i) => { if (Math.abs(x.mid - .5) < Math.abs(L[i0].mid - .5)) i0 = i; });
  const s = L.indexOf(u) - i0;
  out.push(s === 0 ? 'the 50/50 rung' : s === 1 ? '1 rung above 50/50' : s === 2 ? '2 rungs above 50/50' : s >= 3 ? '3+ rungs above 50/50' : 'below the 50/50 rung');
  const st = (kc.s || {})[q.k] || [];
  if (st[1] != null && st[1] <= 8) out.push('soft matchup (DvP top 8)');
  if (st[0] != null){ if (st[0] >= 1.06) out.push('archetype matchup soft (6%+)'); else if (st[0] <= .94) out.push('archetype matchup tough (6%+)'); }
  out.push(q.st ? 'starter' : 'bench');
  out.push(kc.em >= 32 ? 'proj 32+ min' : kc.em >= 24 ? 'proj 24-32 min' : 'proj under 24 min');
  if (kc.mt != null){ if (kc.mt >= SC_MIXK.q3) out.push('minutes trend: top quarter'); else if (kc.mt <= SC_MIXK.q1) out.push('minutes trend: bottom quarter'); }
  if (kc.rs != null) out.push(kc.rs <= 1 ? 'back-to-back' : kc.rs >= 3 ? 'rested 3+ days' : '1 day rest');
  out.push(kc.tt >= 232 ? 'game total 232+' : kc.tt < 222 ? 'game total under 222' : 'game total 222-232');
  out.push(kc.ln <= -8 ? 'his team favored 8+' : kc.ln >= 8 ? 'his team 8+ underdog' : 'spread within 8');
  out.push(kc.hm === 1 ? 'home' : 'away');
  const v = st[2] || [], r = u.l + .5;
  if (v.length >= 5){ const h = v.filter(x => x >= r).length / v.length; out.push(h >= .6 ? 'hit this rung 6+ of last 10' : h <= .2 ? 'hit this rung 2 or fewer of last 10' : 'hit this rung 3-5 of last 10'); }
  if (v.length) out.push(v[v.length - 1] > r - .5 ? 'went over this rung last game' : 'under this rung last game');
  out.push(u.ya - u.yb <= .02 + 1e-9 ? 'tight quote (1-2c)' : 'quote 3-5c wide');
  return new Set(out);
}
const scMixSt = m => { const f = m.f, ok = f && f.n >= 30;
  return m.src === 'worst' ? (ok && f.roi > 0 ? '' : 'lose') : ok && f.roi < 0 ? 'lose' : ok && f.roi > 0 ? 'win' : ''; };
const scMixKey = m => m.a + '|' + m.b;
function scMixOf(r){                                     // cached on the row per mixes file
  if (!SC_MIXK || !r.kq) return null;
  if (r._mxv === SC_MIXK.built) return r._mx;
  const S_ = scKCrit(r.kq), M = SC_MIXK.mixes.filter(m => S_.has(m.a) && S_.has(m.b)).map(m => ({...m, st: scMixSt(m)}));
  r._mxv = SC_MIXK.built;
  return (r._mx = {all: M, win: M.filter(m => m.st === 'win'), lose: M.filter(m => m.st === 'lose'),
    avoid: M.filter(m => m.st === 'lose' && m.src === 'worst'), fade: M.filter(m => m.st === 'lose' && m.src !== 'worst')});   // red avoid / grey faded (owner 2026-12-29)
}
const SC_MXS = {'our edge 40%+': 'edge 40%+', 'our edge 15-40%': 'edge 15-40%', 'our edge 5-15%': 'edge 5-15%', 'our edge 0-5%': 'edge 0-5%', 'our edge under 0': 'edge under 0',
  'ours 5+ pts over the mid': '5+ pts over mid', 'ours 5+ pts under the mid': '5+ pts under mid', 'ours within 5 pts of the mid': 'within 5 of mid',
  'the 50/50 rung': '50/50 rung', '1 rung above 50/50': '50/50 +1', '2 rungs above 50/50': '50/50 +2', '3+ rungs above 50/50': '50/50 +3 or more', 'below the 50/50 rung': 'below 50/50',
  'soft matchup (DvP top 8)': 'DvP top 8', 'archetype matchup soft (6%+)': 'archetype soft', 'archetype matchup tough (6%+)': 'archetype tough',
  'proj 32+ min': '32+ min', 'proj 24-32 min': '24-32 min', 'proj under 24 min': 'under 24 min', 'minutes trend: top quarter': 'minutes rising', 'minutes trend: bottom quarter': 'minutes falling',
  'back-to-back': 'back-to-back', 'rested 3+ days': 'rested 3+', '1 day rest': '1 day rest', 'game total 232+': 'O/U 232+', 'game total under 222': 'O/U under 222', 'game total 222-232': 'O/U 222-232',
  'his team favored 8+': 'fav by 8+', 'his team 8+ underdog': 'dog by 8+', 'spread within 8': 'spread within 8',
  'hit this rung 6+ of last 10': 'hit 6+ of last 10', 'hit this rung 2 or fewer of last 10': 'hit 2 or fewer of 10', 'hit this rung 3-5 of last 10': 'hit 3-5 of last 10',
  'went over this rung last game': 'over it last game', 'under this rung last game': 'under it last game', 'tight quote (1-2c)': 'tight quote', 'quote 3-5c wide': '3-5c quote'};
const scMixName = m => `${SC_MXS[m.a] || m.a} + ${SC_MXS[m.b] || m.b}`;
const scMxSet = v => new Set(v ? String(v).split('\n').filter(Boolean) : []);   // S.mxs / S.mxh: picked mix keys, one a line (a string so saved filters compare)
const SC_RH = {}, SC_RHK = ['pts', 'reb', 'ast', 'fg3m', 'rec', 'rec_yds', 'rush_yds', 'pass_yds'];
let SC_RHR = null;
try { fetch('markets/rungh.json?t=' + Date.now(), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => { if (d){ SC_RHR = d; if (window.render) window.render(); } }).catch(() => {}); } catch (e) {}
function scRh(r){
  const X = (SC_RH[r.sport] || {})[`${r.gid}|${r.nm}|${r.k}`]; if (!X || r.l == null) return '';
  const i = X.L.findIndex(l => Math.abs(l - r.l) < 1e-9); if (i < 0) return '';
  const h = i - X.i0, a = Math.abs(h), n = l => Math.round(l + .5), R = SC_RHR && SC_RHR[r.sport], b = String(h <= -1 ? -1 : Math.min(h, 5));
  const one = (x, w) => x && x[0] ? `${w}: won ${x[1]} vs ${x[2].toFixed(1)} priced on ${x[0]}, ${x[3] >= 0 ? '+' : '−'}${Math.abs(Math.round(x[3] * 100))}%` : '';
  const rec = R ? [one((R.all || {})[b], 'every Kalshi rung bet the Profit page graded at this height'), one((R.k15 || {})[b], '15%+ K picks'), one((R.cand || {})[b], 'ladder candidates')].filter(Boolean) : [];
  const tip = `${h === 0 ? 'The Kalshi rung priced nearest 50/50 on his ladder' : `${a} rung${a === 1 ? '' : 's'} ${h > 0 ? 'above' : 'below'} the Kalshi rung priced nearest 50/50 on his ladder`} (${n(X.L[X.i0])}+ at ${Math.round(X.m0 * 100)}¢)${X.L.length - 1 - i ? `; ${X.L.length - 1 - i} more above` : '; the top rung listed'}.${rec.length ? ` Since ${SC_RHR.since}, ${rec.join('; ')} (each bet once, Kalshi fee in). Picked after the fact; a measure, not a rule.` : ''}`;
  return `<span class="sc-tag rh rh${Math.max(0, Math.min(h, 4))}" title="${scE(tip)}">${h === 0 ? '<b>50/50</b>' : `50/50 <b>${h > 0 ? '+' : '−'}${a}</b>`}</span>`;
}
const SC_DRG = {T: ['tough', 'scdr-tough'], t: ['slightly tough', 'scdr-stough'], n: ['neutral', 'scdr-neutral'], s: ['slightly soft', 'scdr-ssoft'], S: ['soft', 'scdr-soft']};
function scDr(r){
  if (r.sport !== 'nba' || !SC_DR) return '';
  const G = SC_DR[String(r.gid)], x = G && G.p && G.p[r.nm] ? G.p[r.nm][r.k] : null;
  if (!x) return '';
  const [v, g] = x, L = SC_DRG[g] || SC_DRG.n, pv = `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}`;
  return `<span class="sc-tag scdr ${L[1]}" title="Defense rating for this over: ${L[0]}, ${pv} pts vs the market price (at a 50/50 line), from tonight’s DvP, the defense’s rest / back-to-back / travel and its usual rim protector or 3-and-D starter being out. Tested on unseen data: tough ran 3-5 pts under the price; no grade beat the price after the vig. The NBA page’s chips list the reasons. Experimental.">D ${L[0]} ${pv}</span>`;
}
// Matchup charts (owner 2026-11-21: 'make them easier to see when using ladders tab or screener'; nba/matchups.py via site.py
// ctx_nba): his stat's cell on the NBA sheet (what tonight's defense allows per minute to his position / archetype) when it is his
// team's greenest for that stat, and a warning when the cell is green but the D rating is negative (or the reverse). Display only.
const SC_MUL = {3: 'deep green', 2: 'green', 1: 'light green', 0: 'neutral', '-1': 'light red', '-2': 'red', '-3': 'deep red'};
const SC_MSL = {pts: 'Pts', reb: 'Reb', ast: 'Ast', fg3m: '3PM'};
const scE = t => String(t ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
function scMu(r){
  const x = r.sport === 'nba' && r.mu; if (!x) return '';
  const [v, lv, best, chip, dis] = x, pv = `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}%`, cv = chip == null ? '' : `${chip > 0 ? '+' : chip < 0 ? '−' : ''}${Math.abs(chip).toFixed(1)}`;
  const out = [];
  if (best && lv >= 1) out.push(`<span class="sc-tag mub mul${lv}" title="${scE(`Best ${SC_MSL[r.k] || r.k} matchup on his team tonight: ${SC_MUL[lv]}, ${pv} per minute vs the league to his position${r.k === 'pts' || r.k === 'fg3m' ? ' and archetype' : ''} (the shading on the NBA sheet; Matchups tab). The model already uses it; display only.`)}">Best ${SC_MSL[r.k] || r.k} matchup ${pv}</span>`);
  if (dis) out.push(`<span class="sc-tag mudis" title="${scE(dis > 0 ? `The sheet’s cell is ${SC_MUL[lv]} (${pv}) but the D rating is ${cv}: the rating adds the defense’s rest, travel and missing defenders, and was tested against the market (tough ran 3-5 pts under the price). Read it as a reason to check before betting the over.` : `The sheet’s cell is ${SC_MUL[lv]} (${pv}) but the D rating is ${cv}.`)}">${dis > 0 ? 'Green cell' : 'Red cell'} · D ${cv}</span>`);
  return out.join('');
}
function scMuSl(r){                                                          // shortlist: the cell for every row, not only the team's best
  const x = r.sport === 'nba' && r.mu;
  if (!x) return '<span class="sc-tag mub mul0" title="No matchup cell for this stat tonight (low volume, or not on the sheet).">matchup –</span>';
  const [v, lv, best, chip, dis] = x, pv = `${v >= 0 ? '+' : '−'}${Math.abs(v).toFixed(1)}%`, st = SC_MSL[r.k] || r.k;
  return `<span class="sc-tag mub mul${lv}" title="${scE(`His ${st} cell on tonight’s Matchups sheet: ${SC_MUL[lv]}, ${pv} per minute vs the league to his position${r.k === 'pts' || r.k === 'fg3m' ? ' and archetype' : ''}${best && lv >= 1 ? '; his team’s best for this stat' : ''}. The model already uses it; display only.`)}">${st} ${pv} ${SC_MUL[lv]}${best && lv >= 1 ? ' · best' : ''}</span>`
    + (dis ? `<span class="sc-tag mudis" title="${scE(`The cell is ${SC_MUL[lv]} but the D rating disagrees (rest, travel, missing defenders).`)}">${dis > 0 ? 'Green cell' : 'Red cell'} · D ${chip > 0 ? '+' : chip < 0 ? '−' : ''}${Math.abs(chip).toFixed(1)}</span>` : '');
}
function scStar(r, b){
  if (!SC_AODDS || r.sport !== 'nba' || !r.ar || !b || b.o == null || !SC_STN[r.k]) return '';
  const o = +b.o, band = (SC_OB.find(([lo, hi]) => o >= lo && o <= hi) || [])[2];
  const c = SC_AODDS.find(x => x.a === r.ar && x.s === SC_STN[r.k] && x.b === band);
  if (!c || c.n < 20 || c.r <= 0 || c.w <= c.e) return '';
  const e_ = v => String(v).replace(/[&<>"]/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[ch]);
  return ` <b class="sc-star" title="${e_(`${r.ar} · ${SC_STN[r.k].toLowerCase()} · ${c.b}: ${c.w} won vs ${c.e.toFixed(1)} priced on ${c.n} straights, +${Math.round(c.r * 100)}% (Profit page, last 30 days). Picked after the fact: a lead, not a rule.`)}">★</b>`;
}
// Bucket list (owner 2026-12-10: 'Lets figure out a way to tag any bets that fall under these criteria', a reader's list 'Table 2:
// +601 and up (non-thin)' read off our Winning odds ranges): archetype x stat x odds range. An NBA row is tagged when one of your books'
// price on that line lands in a listed range for his archetype (Kalshi with the fee). Twin of nba/page.js BKT -- keep the two lists the
// same. Picked after the fact; display only. The tooltip gives the cell's record now (markets/arch_odds_nba.json).
const SC_BKT = [
  ['Versatile forward', 'fg3m', '+801–1200', 'VF 3s'], ['Spot-up shooter', 'pts', '+801–1200', 'Spot-up Pts'], ['Versatile forward', 'reb', '+801–1200', 'VF Reb'],
  ['Interior big', 'pts', '+601–800', 'Interior big Pts'], ['Pass-first guard', 'ast', '+801–1200', 'PFG Ast'], ['Versatile forward', 'ast', '+601–800', 'VF Ast'],
  ['Versatile forward', 'pts', '+1501–2500', 'VF Pts'], ['Pass-first guard', 'ast', '+1501–2500', 'PFG Ast'], ['Versatile forward', 'fg3m', '+1201–1500', 'VF 3s'],
  ['3-and-D role player', 'pts', '+1201–1500', '3-and-D Pts']];
const scBand = o => (SC_OB.find(([lo, hi]) => +o >= lo && +o <= hi) || [])[2];
// the row's prices at the given books that land in a listed range: [[price, cell], ...], best payout first
function scBktHits(r, books){
  if (r.sport !== 'nba' || !r.ar || !SC_STN[r.k] || r.gone || r.offOnly) return [];
  const out = [];
  for (const x of r.prices || []){ if (books && !books.has(x.b)) continue; const c = SC_BKT.find(y => y[0] === r.ar && y[1] === r.k && y[2] === scBand(x.o)); if (c) out.push([x, c]); }
  return out.sort((a, b) => b[0].o - a[0].o);
}
function scBkt(r, books){
  const H = scBktHits(r, books); if (!H.length) return '';
  const c = H[0][1], rc = SC_AODDS && SC_AODDS.find(x => x.a === c[0] && x.s === SC_STN[c[1]] && x.b === c[2]);
  const rec = rc ? `Its record now: ${rc.w} won vs ${rc.e.toFixed(1)} priced on ${rc.n} straights, ${rc.r >= 0 ? '+' : '−'}${Math.abs(Math.round(rc.r * 100))}% (Profit page, our NBA straights, last 30 days)${rc.n >= 20 && rc.w > rc.e && rc.r > 0 ? '' : ' -- no longer a winning range at 20+ bets'}.` : 'No bets of ours in it over the last 30 days.';
  return `<span class="sc-tag bkt" title="${scE(`On the bucket list (‘+601 and up’): ${c[0]} · ${SC_STN[c[1]].toLowerCase()} · ${c[2]}, at ${H.map(([x]) => `${x.b} ${x.o > 0 ? '+' : ''}${x.o}`).join(', ')}. ${rec} Picked after the fact; display only, not a tested rule.`)}">Bucket ${scE(c[3])} ${scE(c[2])}</span>`;
}
/* Odds screener (owner 2026-10-22: "a screener for odds that is easy to use"). Every over price on the current slates
   (NFL, NBA, NHL; main and alt lines) at your books or all books, against the fair price, with the same rules as the
   sport pages (mkt.js):
     fair    main lines: sharp consensus without the book being bet (Pinnacle / Novig / ProphetX two-way no-vig, log-odds
             mean); no consensus: the books' two-way no-vig median; NHL anytime goals: the exchanges' median less 3%.
             alt lines: the consensus carried to that line (props file `pin`), else the books' two-way median (2+ books).
     chance  our number at the WPIN weight + the rest the fair (50/50 without a sharp price)
     edge    chance x the payout - 1; Kalshi prices are fee-adjusted; Pinnacle is a reference, never a price.
   Overs only (the owner plays overs). Value / LC / off-market chips come from flags_<sport>.json.
   Ladders (owner 2026-11-01): rungs in a ladder category (markets/ladders_<sport>.json, the sport pages' own rules at each
   freeze) are tagged; the Ladders filter lists them with every book at that number. + on a row adds it to My parlay (slip.js).
   Filters are remembered on this device (localStorage simscreen-v2). Page: screener.html (site.py write_screener). */
(() => {
  const root = (document.currentScript && document.currentScript.dataset.root) || '';
  const GAMES = window.SCREEN_GAMES || {};
  const SPORTS = ['nfl', 'nba', 'nhl'];
  const SP = {nfl: 'NFL', nba: 'NBA', nhl: 'NHL'};
  const OWNER = ['Novig', 'Kalshi', 'Hard Rock'];
  let MY = OWNER.slice();
  try { const sv = localStorage.getItem('simbooks-v1'); if (sv != null) MY = JSON.parse(sv) || []; } catch (e) {}
  if (!MY.length) MY = OWNER.slice();
  const WPIN = {nhl: {goal: .2, fg: .2}, nba: {pts: .05, reb: .05, ast: .05, fg3m: .05, dd: .05, tdbl: .05}, nfl: {rec: .25, rec_yds: .25, rush_yds: .25, pass_yds: .25, td: 0}};
  const LAB = {td: 'anytime TD', rec: 'receptions', rec_yds: 'rec yds', rush_yds: 'rush yds', pass_yds: 'pass yds', pts: 'points', reb: 'rebounds',
               ast: 'assists', fg3m: 'threes', goal: 'to score', fg: 'first goal', dd: 'double-double', tdbl: 'triple-double', sog05: 'shots', sog15: 'shots', sog25: 'shots', sog35: 'shots', sog45: 'shots'};
  const STAT = {td: 'TD', rec: 'Receptions', rec_yds: 'Rec yds', rush_yds: 'Rush yds', pass_yds: 'Pass yds', pts: 'Points', reb: 'Rebounds',
                ast: 'Assists', fg3m: 'Threes', goal: 'Goals', fg: 'First goal', dd: 'Double-double', tdbl: 'Triple-double', sog: 'Shots on goal'};
  const YES = new Set(['dd', 'tdbl', 'fg']);                                        // yes / no props without a line (NBA double / triple-double, sharp.oa_nba_ddtd)
  const FULL = {DK: 'DraftKings', FD: 'FanDuel', MGM: 'BetMGM', 'Poly US': 'Polymarket'};
  const NOBET = new Set(['Pinnacle', 'kalshi']);
  const EXCH = ['Novig', 'Kalshi', 'Polymarket', 'Poly US', 'ProphetX'];
  // NHL anytime goal without Pinnacle (2026-10-31, research/nhl_atg_fourbook.py): sharp.py four_book parts, minus the book being bet
  const f4O = (e, book) => { const P = Object.entries((e && e.f4 && e.f4.parts) || {}).filter(([bb]) => bb !== book);
    if (!P.length) return null; const z = P.reduce((s, [, p]) => s + Math.log(p / (1 - p)), 0) / P.length; return 1 / (1 + Math.exp(-z)); };
  const dec = o => o > 0 ? 1 + o / 100 : 1 + 100 / -o;
  const am = o => (o > 0 ? '+' : '') + Math.round(o);
  const lgt = p => Math.log(p / (1 - p));
  const pc = p => (p * 100).toFixed(0) + '%';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[.'’]/g, '').replace(/\s+(jr|sr|ii|iii|iv)$/, '').trim();
  const jn = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z ]/g, '').replace(/\b(jr|sr|ii|iii|iv)\b/g, '').replace(/\s+/g, ' ').trim();
  const sig = p => 1 / (1 + Math.exp(-p));
  const med = a => { a = a.slice().sort((x, y) => x - y); const n = a.length; return n ? (n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2) : null; };
  const twoWay = (o, u) => med(Object.keys(o || {}).filter(k => !NOBET.has(k) && u && u[k] && o[k][0] != null && u[k][0] != null)
    .map(k => { const a = 1 / dec(o[k][0]), b = 1 / dec(u[k][0]); return a / (a + b); }));
  // Novig-centred NBA consensus (sharp.py CONS_W twin): Novig weighted 5 in the NBA log-mean
  const CONS_W = {nba: {Novig: 5}};
  const sharpO = (pin, book, sp) => { const P = pin.parts; if (!P) return pin.o;
    let xs = Object.entries(P).filter(([k]) => k !== book); if (!xs.length) xs = Object.entries(P);
    const W = CONS_W[sp] || {}, ws = xs.map(([k]) => W[k] || 1);
    return 1 / (1 + Math.exp(-xs.reduce((s, [, v], i) => s + ws[i] * lgt(v), 0) / ws.reduce((s, w) => s + w, 0))); };

  // ---------------------------------------------------------------- state (remembered per device)
  // alt lines on (owner 2026-10-25: "I feel like we are missing prices"): every rung shows; their fair is carried from
  // the main line (shown with ≈ where only our distribution carries it). Devices that had saved 'off' are switched on once.
  const DEF = {sport: 'all', books: 'mine', edge: 5, price: 'all', stat: 'all', q: '', tagged: false, pinmv: false, consmv: false, knee: false, open: false, path: false, lad: false, ladc: 'all', consk: 'all', due: false, offm: false, softm: false, mub: false, soon: false, alts: true, promo: false, promok: 'all', pink: 'all', gap8: false, thr: false, sogr: false, bkt: false, ls: 0, lsk: 'e5', sl: false, ddt: '', ddb: 'all', ddh: false, slg: 'list', mxs: '', mxh: '', sort: 'edge'};
  let S = {...DEF};
  try { Object.assign(S, JSON.parse(localStorage.getItem('simscreen-v2') || '{}')); } catch (e) {}
  if (!S.v3){ S.alts = true; S.v3 = 1; }
  const save = () => { try { localStorage.setItem('simscreen-v2', JSON.stringify(S)); } catch (e) {} };
  let ROWS = [], FETCHED = {}, SHOW = 60;
  // saved filter sets (owner 2026-10-27: "save specific filters for the screener"): named snapshots of every filter, this
  // browser only (localStorage simscreen-presets-v1); one tap applies, × deletes, the one matching the current filters is lit
  const FKEYS = Object.keys(DEF);
  // ready-made filters from what we've tested, on every device (owner 2026-11-02); your own stay under Saved, in this browser
  // ★ Study picks (owner 2026-11-11: 'for the most promising findings make them easily identifiable in screener'): the
  // slices that held up in both halves of the Nov 11 studies (research/nba_criteria.py, nba_criteria_kalshi.py, book_study.py).
  // Each row tag says which one; none is proven. k15 = his best rung only (the study counted one rung per player-stat).
  const PROMO = {
    k15: {t: '15%+ K', tip: 'Our chance is 15–40% over Kalshi’s ask with the fee (his best rung). Kalshi NBA points / rebounds / assists / threes Jan 16 – Nov 2 2026, one rung per player: +11.6% on 1,864, up in all four periods (z +2.0). That used the research model’s walk-forward chance; the live model flags about 3x as many (7 a game vs 2), so prefer the narrowed K 15%+ · 230+ tag. Not proven.'},
    k15n: {t: '15%+ K · 230+', tip: 'The 15%+ K rung in a game totaled 230+, not a points rung, for a player projected 24–32 minutes. Inside the Kalshi study, these cuts chosen on earlier periods only (scored on later ones) returned +24% to +33% vs +9% for every K 15%+ pick, mostly in one test period (2026-27). The live K 15%+ flags ~3x the study’s rate, so this is the version to watch. Not proven; tracked on the Profit page.'},
    k15z: {t: '15%+ K · neutral', tip: 'The 15%+ K rung when his matchup cell for that stat is neutral (Matchups sheet, within 2% of the league). Kalshi archive Jan – Nov 15 +23% on 394 (up in all 4 periods), live Nov 11–24 +35% on 145 (where it was noticed), Nov 25–29 +28% on 49 (after; green −35%, red −30% the same nights). Tracked on the Profit page from Nov 25, pass mark 150+ bets. Not proven.'},
    cs: {t: 'CONS ▲▼ + soft', tip: 'The sharp consensus moved the line up AND the over shorter, with a soft matchup (6%+) on this stat. Hard Rock + Novig NBA overs Oct 20 – Nov 10: +20% on 197, both halves (z +1.4). Best of 557 mixes tested; not proven.'},
    cr: {t: 'CONS ▲▼ + PIN rung', tip: 'The sharp consensus moved the line up AND the over shorter, and Pinnacle flagged a higher-rung outlier on this stat. Hard Rock + Novig NBA overs Oct 20 – Nov 10: +13% on 208, both halves (z +0.8). Not proven.'},
  };
  // NBA longshots (owner 2026-11-18, from a Discord question: 'what combination of tags is the most profitable for nba lines +350
  // and up' -> 'turn those into screener options both the 350+ and the 800+'; research/nba_longshot_tags.py, ledger 103 / 104):
  // overs at Novig / Kalshi priced +350 (or +800) and longer, NBA points / rebounds / assists / threes, the study's own rules:
  // edge = (.1 ours + .9 the sharp fair at that line, Novig not left out) / the price - 1, Kalshi at the ask BEFORE the fee;
  // home / O/U / archetype / starter from tonight's projection; moves = sharp.pin_moves sigs on the prop. Records Oct 20 - Nov 15,
  // last pregame price ('before' = Oct 20 - Nov 8, 'after' = Nov 9-15), [n, won, priced, return, before, after]. The pairs were
  // picked after looking (the proper test at +350 failed: picks did no better than every +350 bet on Nov 9-15); none is proven.
  const LSK = {
    e5: {t: 'Edge 5%+', f: (L, en) => en.e != null && en.e >= .05},
    e5h: {t: 'Edge 5%+ · home', f: (L, en) => en.e != null && en.e >= .05 && L.home},
    e5m: {t: 'Edge 5%+ · line moved', f: (L, en) => en.e != null && en.e >= .05 && L.mv.size > 0},
    e5t: {t: 'Edge 5%+ · O/U 220–230', f: (L, en) => en.e != null && en.e >= .05 && L.tt != null && L.tt >= 220 && L.tt < 230},
    p15: {t: 'PIN odds ▼ · ours 15%+', f: (L, en) => L.mv.has('pin:price') && en.o15},
    d3s: {t: '3-and-D · soft', f: L => L.ar === '3-and-D role player' && L.m6},
    d3st: {t: '3-and-D · starter', f: L => L.ar === '3-and-D role player' && L.st},
    rimc: {t: 'Rim protector · CONS odds ▼', f: L => L.ar === 'Rim protector' && L.mv.has('cons:price')},
  };
  const LSR = {
    350: {e5: [1440, 153, 160.2, -0.014, -0.082, 0.201], e5h: [735, 88, 80.5, 0.174, 0.066, 0.491], e5m: [397, 48, 46.0, 0.125, 0.129, 0.119], e5t: [578, 71, 65.3, 0.16, 0.07, 0.336], p15: [282, 37, 32.1, 0.276, 0.381, 0.14], d3s: [155, 22, 15.5, 0.588, 0.565, 0.625], d3st: [419, 44, 42.4, 0.143, 0.284, 0.049], rimc: [190, 22, 19.4, 0.225, 0.204, 0.272]},
    800: {e5: [862, 73, 69.0, 0.065, -0.04, 0.36], e5h: [457, 47, 36.6, 0.326, 0.188, 0.712], e5m: [217, 24, 17.8, 0.358, 0.339, 0.385], e5t: [334, 33, 26.6, 0.303, 0.165, 0.542], p15: [152, 16, 11.4, 0.53, 0.572, 0.478], d3s: [105, 14, 7.4, 0.863, 0.547, 1.445], d3st: [279, 22, 19.4, 0.23, 0.455, 0.084], rimc: [119, 14, 8.1, 0.494, 0.556, 0.352]},
  };
  const LSALL = {350: [23573, 1935, 2538.9, -0.290], 800: [14233, 675, 1007.8, -0.356]};   // every over at that level, Novig + Kalshi
  // NBA double / triple-doubles (owner 2026-11-30: 'make me a better filter for dd and tds'; research/nba_ddtd_filter.py + .txt): every Yes
  // at the best of your books Oct 27 - Nov 24 (profit_tags ddtd 'all', last pregame price) and the Kalshi archive Jan 16 - Nov 2 (at the
  // ask, no fee) by price range: [your books return, n, Kalshi return, n]. No filter beat the price on both: the longshot ranges lose
  // most, 55%+ is about even; 'last 10 above the price' was +33% at your books but -18% on Kalshi.
  const DDB = {all: {lo: 0, hi: 2, t: 'Every price'}, long: {lo: 0, hi: .10, t: 'Under 10%'}, mid: {lo: .10, hi: .55, t: '10–55%'}, fav: {lo: .55, hi: 2, t: '55%+'}};
  const DDR = {dd: {all: [-.372, 2126, -.187, 2328], long: [-.586, 1078, -.149, 821], mid: [-.170, 962, -.234, 1325], fav: [.054, 86, -.009, 182], form: [.328, 82, -.181, 191]},
               tdbl: {all: [-.496, 704, -.455, 618], long: [-.519, 641, -.531, 486], mid: [-.264, 63, -.179, 117], fav: [null, 0, -.112, 15], form: [null, 0, null, 9]}};
  const ddRec = (k, b) => { const x = (DDR[k] || {})[b]; if (!x) return '';
    return [x[1] ? `your books ${sgn(x[0])} on ${x[1].toLocaleString()}` : 'your books: none yet', x[3] >= 10 ? `Kalshi ${sgn(x[2])} on ${x[3].toLocaleString()}` : 'Kalshi: too few'].join(' · '); };
  const ddBand = q => q < .10 ? 'long' : q < .55 ? 'mid' : 'fav';
  function ddTag(r){                                                         // his own record + how this price range has done
    if (r.k !== 'dd' && r.k !== 'tdbl') return '';
    const L = r.k === 'dd' ? 'DD' : 'TD', h = r.ddh, q = 1 / dec(r.best.o), b = ddBand(q), x = DDR[r.k][b];
    const hist = h ? `<span class="sc-tag ddh" title="${esc(`${r.k === 'dd' ? 'Double' : 'Triple'}-doubles: ${h[2]} in his last ${h[3]} games, ${h[0]} in ${h[1]} ${h[4] ? 'this season' : 'last season (under 3 games this season)'}. The price at ${Math.round(q * 100)}%. Recent form is priced in: last 10 above the price was +33% at your books but −18% on Kalshi.`)}">${L} ${h[2]} of ${h[3]} · ${h[0]}/${h[1]} ${h[4] ? 'szn' : 'last szn'}</span>` : '';
    const bad = x[0] != null ? x[0] < -.1 : x[2] != null && x[2] < -.1;
    return hist + `<span class="sc-tag ${bad ? 'warn' : 'ddok'}" title="${esc(`${L} Yes priced ${DDB[b].t}: ${ddRec(r.k, b)}. ${bad ? 'This price range has lost well beyond the vig.' : 'About even: the closest any double / triple-double range gets.'} research/nba_ddtd_filter.txt`)}">${L} ${DDB[b].t} ${x[0] != null ? sgn(x[0]) : sgn(x[2])}</span>`;
  }
  const sgn = v => (v >= 0 ? '+' : '−') + Math.abs(Math.round(v * 100)) + '%';
  function sogTag(r){                                                        // the NHL shots rule's pick on this line
    const t = r.sogr, oth = Object.entries(t.all || {}).map(([b, v]) => `${FULL[b] || b} ${am(v[0])} → ${sgn(v[2])}`).join(' · ');
    return `<span class="sc-tag thr" title="${esc(`NHL shots rule pick: his best edge over every shots line at Hard Rock / Novig, 5–60%, the line the Profit page’s ‘NHL Shots on goal: one line per player, 5%+ edge’ grades (the pick on the NHL page’s Shots tab too). Chance ${pc(t.q)} = the other books’ no-vig ${pc(t.f)} (recalibrated) moved 29% toward our shots model (${t.p != null ? pc(t.p) : '–'}) · ${oth}. Unseen test Nov 16 – Dec 8: +35% on 55, but the same picks without our model did as well. Experimental, not proven.`)}">SOG rule · ${t.b === 'Novig' ? 'NV' : 'HR'} ${sgn(t.e)}</span>`;
  }
  function thrTag(r){                                                        // the threes rule's pick on this line (build: THR)
    const t = r.thr, ob = r.prices.filter(x => x.b !== 'Kalshi' && MY.includes(x.b)).map(x => ` · ${FULL[x.b] || x.b} ${am(x.o)} → ${sgn(t.q * dec(x.o) - 1)} on the same chance`).join('');
    return `<span class="sc-tag thr" title="${esc(`Threes rule pick: his Kalshi threes rung with the best edge, the one the Profit page’s ‘NBA threes: one rung per player, 5%+ edge’ grades (the pick on the NBA Ladders tab’s Threes board too). Chance ${pc(t.q)} = Kalshi’s mid ${pc(t.m)} moved three-quarters of the way to our threes model (${pc(t.p)}) · Kalshi ${pc(t.c)} with the fee → ${sgn(t.ek)}${ob}. Experimental, not proven; its record is on the Profit page (Breakdowns › NBA threes).`)}">3PM rule · K ${sgn(t.ek)}</span>`;
  }
  const lsRec =(lv, k) => { const r = (LSR[lv] || {})[k]; if (!r) return '';
    return `${r[1]} won of ${r[0]} (${(100 * r[1] / r[0]).toFixed(1)}%) vs ${r[2]} expected at the price, return ${sgn(r[3])} (Oct 20 – Nov 8 ${sgn(r[4])}, Nov 9–15 ${sgn(r[5])})`; };
  const QP = [
    {n: 'NBA shortlist', top: 1, f: {sport: 'nba', sl: true}, t: 'One list for a phone: every NBA longshot (+350 and longer at Novig / Kalshi meeting any of the tested combinations) and every ★ study pick, each checked against tonight’s Matchups sheet and D rating, grouped good / neutral / tough matchup and sorted; Copy list gives it as text. A sorting of lists that are each unproven, not a tested rule.'},
    {n: 'NFL gap 8+', top: 1, f: {sport: 'nfl', gap8: true, edge: -100, alts: false}, t: 'NFL main-line overs on catches, receiving yards and anytime TDs at your books where our chance is 8+ pts above the other books’ no-vig fair (Pinnacle and Kalshi left out). 2026 search +18% on 319, unseen +40% on 164 (one per player-stat, best price); the same overs without the gap about even. Rushing / passing yards and alt lines lost with the same gap. Tracked on the Profit page; not proven.'},
    {n: 'Study picks', top: 1, f: {promo: true, edge: -100, alts: true}, t: 'Every line tagged ★ by the Nov 11 studies: NBA Kalshi rungs with our chance 15–40% over the cost (and the narrowed 230+ version), NBA consensus line-up + odds-drop moves with a soft matchup or a Pinnacle higher-rung outlier. Each held up in both halves; none is proven. (NHL PP1 top-3 was dropped Nov 12: its study had look-ahead.) Hover a ★ tag for its record.'},
    // ★ = most promising (research/screener_walkforward.py, owner 2026-11-04: 'remove chip labels but highlight most promising'): picking
    // settings on earlier days only and betting the next day kept landing on NHL goal edges; top 3-10 settings +4 to +7%, not proven
    {n: 'NHL goals 3%+, plus money', top: 1, f: {sport: 'nhl', stat: 'goal', edge: 3, price: 'plus', alts: false}, t: 'Most promising. Anytime goal, edge 3%+, +150 to +400 at your books. +15% on 307 Oct 12 - Nov 2, but picked after the fact; picking settings on earlier days only and betting the next day made about break-even to +7% (top 3-10 settings) and kept choosing NHL goal edges. Not proven.'},
    {n: 'NHL goals 10%+, longshots', top: 1, f: {sport: 'nhl', stat: 'goal', edge: 10, price: 'long', alts: false}, t: 'Most promising. Anytime goal, edge 10%+, +400 and longer. NHL 10%+ goal edges were what the walk-forward picked from Oct 28 on. Long prices: expect long dry spells. Not proven.'},
    {n: 'Edge 10%+, main lines', top: 1, f: {edge: 10, alts: false}, t: 'Most promising. Every sport, edge 10%+, main lines only; mostly NHL goals. The same floor on alt lines lost 16%. Not proven.'},
    {n: 'NHL due', f: {sport: 'nhl', due: true, stat: 'goal', sort: 'start'}, t: 'Anytime goal for players creating 0.25+ xG a game and 0.10+ a game under it. Up at your best price Oct 12-29, stronger with no goal in 3+ games. Not proven.'},
    {n: 'Best edges', f: {edge: 5, price: 'plus'}, t: 'Edge 5%+ at +150 to +400 at your books. Close to the one slice that held up in both halves of the Oct 12-26 study; the price band was picked after the fact.'},
    {n: 'Top gaps, main lines', f: {edge: 5, alts: false, sort: 'gap'}, t: 'Main lines with a 5%+ edge, biggest gap first. Stop after the top 10 a day: the whole list lost. Mostly NHL; a few wins carry it. Not proven.'},
    {n: 'NHL shots rule', f: {sport: 'nhl', sogr: true, sort: 'edge'}, t: 'The shots rule’s pick for each player: his shots line at Hard Rock or Novig where the other books’ no-vig price, moved 29% toward our shots model, beats the price by 5–60%. The line the Profit page’s ‘NHL Shots on goal: one line per player’ grades (also on the NHL page’s Shots tab). Experimental: +35% on 55 in its unseen test, but the same picks without our model did as well. Not proven.'},
    {n: 'NBA bucket list', f: {sport: 'nba', bkt: true, sort: 'edge'}, t: 'NBA overs whose price at one of your books lands in a range on the bucket list (+601 and up). A reader’s list off our Winning odds ranges: picked after the fact, not a tested rule.'},
    {n: 'NBA threes rule', f: {sport: 'nba', thr: true, sort: 'edge'}, t: 'The threes rule’s pick for each player: his Kalshi threes rung where Kalshi’s price moved three-quarters of the way to our threes model beats the ask with the fee by 5–60%. The rung the Profit page’s ‘NBA threes: one rung per player’ grades (also on the NBA Ladders tab’s Threes board). Experimental, not proven.'},
    {n: 'NFL ladder candidates', f:{sport: 'nfl', lad: true, ladc: 'Ladder candidate'}, t: 'Soft-matchup players’ higher rungs. Up in both halves through week 8. Rungs of one ladder win or lose together.'},
    {n: 'NFL catches 0%+, main', f: {sport: 'nfl', stat: 'rec', edge: 0, alts: false}, t: 'NFL receptions overs with any positive edge, main lines. Small sample, picked after the fact.'},
    {n: 'NFL soft + moved', f: {sport: 'nfl', softm: true, consmv: true, alts: false, edge: -100}, t: 'Main-line overs on a soft matchup where the sharp consensus moved. A lead, not proven.'},
    {n: 'NBA ladders, line up', f: {sport: 'nba', lad: true, consmv: true, consk: 'up'}, t: 'NBA ladder rungs where the consensus moved the main line up. Small sample. Avoid CONS ▼ odds rungs.'},
    {n: 'Starting soon', f: {soon: true, sort: 'start'}, t: 'Edge 5%+ in the next 6 hours, soonest first.'},
    {n: 'NBA double-doubles', f: {sport: 'nba', ddt: 'dd', ddb: 'all', sort: 'start'}, t: 'Every NBA double-double Yes at your books with the player’s own record (last 10, this season) and how that price range has done. No double / triple-double filter beats the price: under 10% −59%, 10–55% −17%, 55%+ about even (Oct 27 – Nov 24 at your books; Kalshi Jan – Nov 2 the same shape).'},
    {n: 'NBA +350 longshots', f: {sport: 'nba', ls: 350, lsk: 'e5'}, t: 'NBA overs +350 and longer at Novig / Kalshi with a 5%+ edge (.1 ours + .9 the sharp fair; Kalshi at the ask before the fee). Every +350 over lost 29%; edge 5%+ about even (−1% on 1,440). Pick a combination under Longshots for the pairs that were up both before and after Nov 9. Not proven.'},
    {n: 'NBA +800 longshots', f: {sport: 'nba', ls: 800, lsk: 'e5'}, t: 'NBA overs +800 and longer at Novig / Kalshi with a 5%+ edge. Every +800 over lost 36%; edge 5%+ +6.5% on 862 (Oct 20 – Nov 8 −4%, Nov 9–15 +36%): a lead, not proven. Long prices: expect long dry spells.'},
  ];
  let PRE = [], NAMING = false, QPM = false;
  try { PRE = JSON.parse(localStorage.getItem('simscreen-presets-v1') || '[]') || []; } catch (e) {}
  const savePre = () => { try { localStorage.setItem('simscreen-presets-v1', JSON.stringify(PRE)); } catch (e) {} };
  const pick = o => Object.fromEntries(FKEYS.map(k => [k, o[k] ?? DEF[k]]));
  const same = f => FKEYS.every(k => (f[k] ?? DEF[k]) === S[k]);
  if (location.hash === '#nba-shortlist') S = {...S, ...pick(QP[0].f)};      // the NBA Matchups tab links here
  function suggest(){                                                         // a default name from what's switched on
    const on = {ddt: S.ddt ? (S.ddt === 'dd' ? 'Double-doubles' : 'Triple-doubles') + (S.ddb !== 'all' ? ' ' + DDB[S.ddb].t : '') : '', ls: S.ls ? `NBA +${S.ls} ${LSK[S.lsk] ? LSK[S.lsk].t : ''}` : '', gap8: 'NFL gap 8+', thr: 'Threes rule', sogr: 'Shots rule', bkt: 'Bucket list', promo: 'Study picks', tagged: 'Tagged', pinmv: 'PIN moved', consmv: 'CONS moved', due: 'Due', knee: 'Knees', path: 'Path legs', lad: 'Ladders', offm: 'Off market', open: 'Openers', softm: 'Soft', mub: 'Best matchups', soon: 'Next 6h', sl: 'NBA shortlist', mxs: 'Kalshi mixes', mxh: 'mixes hidden'};
    const sub = {promo: S.promok !== 'all' && PROMO[S.promok] ? PROMO[S.promok].t : '', consmv: S.consk !== 'all' ? S.consk : '', pinmv: S.pink !== 'all' ? S.pink : ''};
    const bits = [S.sport === 'all' ? '' : SP[S.sport], ...Object.keys(on).filter(k => S[k]).map(k => sub[k] ? `${on[k]} (${sub[k]})` : on[k]), S.edge > -99 ? S.edge + '%+' : '', S.stat !== 'all' ? (STAT[S.stat] || S.stat) : '', S.price !== 'all' ? PRICE[S.price][2] : ''].filter(Boolean);
    return bits.join(' · ').slice(0, 40) || 'My filters'; }

  // ---------------------------------------------------------------- data
  const link = (v, partner) => { const u = v && v[1]; if (!u) return null; if (String(u).startsWith('http')) return u;
    return partner === 'thecanadindian' ? `https://www.gambly.com/deeplink/odds/${u}?utm_campaign=${partner}` : null; };
  const LADT = {'Ladder candidate': 'Ladder cand', 'Ladder edge': 'Ladder edge', 'Ladder longshot': 'Ladder long', 'Primetime ladder': 'Primetime'};
  // Lines no sharp or two-way price reaches (owner 2026-11-01: 'I want a real fair'; research/no_fair_study.py): far alt rungs
  // = the book's ladder moved by the hold it shows at the main line, with the main fair carried by our distribution (NBA fit on
  // 79 games, both halves; NFL 10 games, too few to fit, plain average). NFL anytime TD with no Pinnacle = the books' median, hold
  // removed. Shown with ≈; display only: no edge filter, card or bet rule uses them.
  const consK = r => r.cons.line && r.cons.price ? 'both' : r.cons.line ? 'up' : 'odds';
  const pinK = r => !r.pin ? null : r.pin.line && r.pin.price ? 'both' : r.pin.line ? 'up' : 'odds';
  function estFair(sport, k, e, x, mainFair, books){
    if (k === 'td'){ const m = sport === 'nfl' && x.main ? med(books.map(([, v]) => 1 / dec(v[0]))) : null;
      return m != null && books.length >= 3 ? sig(-.0647 + 1.1037 * lgt(m)) : null; }
    if (x.main || mainFair == null || !(sport === 'nfl' || sport === 'nba')) return null;
    if (!(x.p > 0 && x.p < 1 && e.p > 0 && e.p < 1)) return null;
    const zs = books.filter(([b]) => e.o && e.o[b] && e.o[b][0] != null).map(([b, v]) => lgt(1 / dec(v[0])) + lgt(mainFair) - lgt(1 / dec(e.o[b][0])));
    const zc = lgt(mainFair) + lgt(x.p) - lgt(e.p);
    if (!zs.length) return sig(sport === 'nba' ? -.065 + 1.1518 * zc : zc);   // the book skips the main line: the carry alone
    const za = zs.reduce((s, z) => s + z, 0) / zs.length;
    return sig(sport === 'nba' ? -.0984 + .5245 * za + .6252 * zc : (za + zc) / 2);
  }
  function build(sport, P, F, LV, PA, LA, DU){
    const out = [], G = GAMES[sport] || {}, now = Date.now();
    // Kalshi's prop ladders are only in live_<sport>.json (asks / bids), not the props file: every rung with a 4c-or-less
    // spread joins its prop's ladder at the ask plus Kalshi's 7% fee (research/kalshi_liquidity_rule.py: 4c+ spreads lost 38%)
    const KAL = {}, RH = SC_RH[sport] = {}, rhm = r => (r.ya + r.yb) / 2;
    for (const r of (LV && LV.rows) || []) if (r.s === 'kalshi' && SC_RHK.includes(r.k) && r.l != null && r.n && r.ya > 0 && r.yb != null && r.ya - r.yb <= .10)
      ((RH[`${r.g}|${jn(r.n)}|${r.k}`] = RH[`${r.g}|${jn(r.n)}|${r.k}`] || {R: []}).R.push(r));
    for (const X of Object.values(RH)){ X.R.sort((a, b) => a.l - b.l); X.L = X.R.map(r => +r.l); X.i0 = 0;
      X.R.forEach((r, j) => { if (Math.abs(rhm(r) - .5) < Math.abs(rhm(X.R[X.i0]) - .5)) X.i0 = j; }); X.m0 = rhm(X.R[X.i0]); delete X.R; }
    // NBA threes rule (owner 2026-12-06, a Discord ask: 'make the threes rule tag show up on the screener for the 3's lines'): the
    // twin of profit.py nba_ladder_rows 'NBA threes: one rung per player, 5%+ edge' and nba/page.js threesBoard -- every Kalshi 3PM
    // rung, spread 5c or less, mid 3-97c, ask under 97c; chance = Kalshi's mid recalibrated (logit -.0794 + 1.0023 logit mid) moved
    // .75 of the way to our threes in log-odds; the pick = his rung with the best edge at the ask + fee, 5-60%
    const THR = {}, cl = (v, a, b) => Math.min(Math.max(v, a), b);
    if (sport === 'nba') for (const r of (LV && LV.rows) || []){
      if (r.s !== 'kalshi' || r.k !== 'fg3m' || r.l == null || !r.n || !(r.ya > 0) || r.yb == null || !r.p || r.p.vegas == null) continue;
      const m = (r.ya + r.yb) / 2; if (!(r.ya - r.yb <= .05) || m < .03 || m > .97 || r.ya >= .97) continue;
      const mk = -.0794 + 1.0023 * lgt(cl(m, .005, .995)), q = sig(mk + .75 * (lgt(cl(r.p.vegas, .002, .998)) - mk));
      const c = r.ya + .07 * r.ya * (1 - r.ya), ek = q / c - 1, key = `${r.g}|${jn(r.n)}`;
      if (ek >= .05 && ek <= .6 && (!THR[key] || ek > THR[key].ek)) THR[key] = {l: +r.l, q, ek, c, m, p: r.p.vegas};
    }
    const thrAt = r => { const t = r.k === 'fg3m' && THR[`${r.g}|${jn(r.n)}`]; return !!t && Math.abs(t.l - +r.l) < 1e-9; };
    const MXL = {};                                                            // Kalshi mixes: each NBA ladder's rungs the study counted
    if (sport === 'nba') for (const r of (LV && LV.rows) || []){
      if (r.s !== 'kalshi' || !['pts', 'reb', 'ast', 'fg3m'].includes(r.k) || r.l == null || !r.n || !(r.ya > 0) || r.yb == null || !r.p || r.p.vegas == null) continue;
      const m = (r.ya + r.yb) / 2; if (r.ya - r.yb > .05 + 1e-9 || m < .03 || m > .97) continue;
      (MXL[`${r.g}|${jn(r.n)}|${r.k}`] = MXL[`${r.g}|${jn(r.n)}|${r.k}`] || []).push({l: +r.l, ya: r.ya, yb: r.yb, mid: m, p: r.p.vegas});
    }
    for (const L of Object.values(MXL)) L.sort((a, b) => a.l - b.l);
    for (const r of (LV && LV.rows) || []) if (r.s === 'kalshi' && LAB[r.k] && r.k !== 'td' && r.l != null && r.n && r.ya && r.yb != null && (r.ya - r.yb <= .04 || thrAt(r)) && r.ya > .01 && r.ya < .99){
      const q = r.ya + .07 * r.ya * (1 - r.ya), o = q >= .5 ? -100 * q / (1 - q) : 100 * (1 - q) / q;
      ((KAL[`${r.g}|${jn(r.n)}|${r.k}`] = KAL[`${r.g}|${jn(r.n)}|${r.k}`] || {})[+r.l] = {o: Math.round(o), p: r.p && r.p.vegas != null ? r.p.vegas : null, ya: r.ya}); }
    const props = JSON.parse(JSON.stringify(P.props || {}));
    const lad = {}, ladBy = {};                                               // ladder rungs (spreads up to 10c: they may not be in KAL)
    for (const x of (LA && LA.legs) || []){ const c = lad[`${x.gid}|${x.name}|${x.kind}|${x.line}`] = lad[`${x.gid}|${x.name}|${x.kind}|${x.line}`] || {...x, cats: []};
      if (!c.cats.includes(x.cat)){ c.cats.push(x.cat); if (c.cats.length === 1) (ladBy[`${x.gid}|${x.name}|${x.kind}`] = ladBy[`${x.gid}|${x.name}|${x.kind}`] || []).push(c); }
      ((props[x.gid] = props[x.gid] || {})[x.name] = props[x.gid][x.name] || {})[x.kind] = props[x.gid][x.name][x.kind] || {o: null, a: {}}; }
    for (const key of Object.keys(KAL)){ const [g, nm, k] = key.split('|');            // Kalshi-only players / stats join too
      ((props[g] = props[g] || {})[nm] = props[g][nm] || {})[k] = props[g][nm][k] || {o: null, a: {}}; }
    const tagsOf = (gid, nm) => { const t = []; const v = ((F.tags || {})[gid] || {})[nm], l = ((F.lc || {})[gid] || {})[nm];
      return {v: v && v.b, lc: l && l.b}; };
    const off = new Set((F.off || []).map(x => `${x.g}|${x.n}|${x.k}|${x.l}`));
    const knee = {};                                                          // ladder knees (sharp.ladder_knees) per rung
    for (const x of F.knees || []) knee[`${x.g}|${x.n}|${x.k}|${x.l}`] = x;
    const opn = {};                                                           // early-value openers (oddshist.py), kept until the start
    for (const x of F.openers || []) opn[`${x.g}|${x.n}|${x.k}|${x.l}`] = x;
    const pth = {};                                                           // potential Path legs (the sport page's path rules, frozen ~15 min)
    for (const x of (PA && PA.legs) || []) pth[`${x.gid}|${x.name}|${x.kind}|${x.line}`] = x;
    const pinR = new Set((F.moves || []).filter(m => m.src === 'pin' && m.sig === 'rung').map(m => `${m.g}|${m.n}|${m.k}`));   // Pinnacle higher-rung outliers
    const pinm = {}, consm = {};                                               // Pinnacle / consensus moves (sharp.pin_moves) per prop
    for (const m of F.moves || []) if ((m.src === 'pin' || m.src === 'cons') && m.sig !== 'rung') { const M_ = m.src === 'pin' ? pinm : consm;
      const c = M_[`${m.g}|${m.n}|${m.k}`] = M_[`${m.g}|${m.n}|${m.k}`] || {line: null, price: false};
      if (m.sig === 'line' || m.sig === 'both') c.line = `${m.from_l}→${m.to_l}`; if (m.sig === 'price' || m.sig === 'both') c.price = true; }
    const msig = {};                                                           // every move signal per prop, as the longshot study counted them
    for (const m of F.moves || []) if (m.src === 'pin' || m.src === 'cons') (msig[`${m.g}|${m.n}|${m.k}`] = msig[`${m.g}|${m.n}|${m.k}`] || new Set()).add(`${m.src}:${m.sig}`);
    for (const [gid, ps] of Object.entries(props)){
      const g = G[gid] || {}; const start = g.start ? new Date(g.start).getTime() : null;
      if (start && start <= now) continue;                                   // started: no pregame price
      for (const [nm, kinds] of Object.entries(ps)){
        const tg = tagsOf(gid, nm), who = (g.pl || {})[nm] || [], team = who[0] || '', disp = who[1] || nm.replace(/\b\w/g, c => c.toUpperCase()), cx = who[2] || null;
        for (const [k, e] of Object.entries(kinds)){
          if (!LAB[k] || !e) continue;
          const statKey = k.startsWith('sog') ? 'sog' : k;
          const lines = e.o ? [{l: e.l ?? null, o: e.o, u: e.u, p: e.p, main: true, f4: e.f4, fgn: e.fgn, pin: e.pin && Math.abs((e.pin.l ?? .5) - (e.l ?? .5)) < 1e-9 ? e.pin : null}] : [];
          for (const [L, a] of Object.entries(e.a || {})) if (+L !== +(e.l ?? -1)) lines.push({l: +L, o: a.o, u: a.u, p: a.p, main: false, apin: a.pin});
          // Kalshi rungs: on the matching line beside the books, else a rung of its own; its fair = the line's carried
          // consensus, else the main line's fair carried by our distribution (log-odds gap, shown with ≈)
          const mainFair = e.pin && e.pin.o != null && e.l != null && Math.abs((e.pin.l ?? .5) - e.l) < 1e-9 ? e.pin.o : null;
          for (const [L, kx] of Object.entries(KAL[`${gid}|${nm}|${k}`] || {})){
            const x = lines.find(y => Math.abs(+(y.l ?? .5) - +L) < 1e-9);
            if (x){ if (!(x.o || {}).Kalshi){ x.o = {...(x.o || {}), Kalshi: [kx.o, null]}; x.kal = true; } if (x.p == null) x.p = kx.p; x.kya = kx.ya; continue; }
            const carry = mainFair != null && e.p != null && kx.p != null && e.p > 0 && e.p < 1 && kx.p > 0 && kx.p < 1 ? sig(lgt(mainFair) + lgt(kx.p) - lgt(e.p)) : null;
            lines.push({l: +L, o: {Kalshi: [kx.o, null]}, u: {}, p: kx.p, main: false, apin: null, carry, kal: true, kya: kx.ya});
          }
          for (const c of ladBy[`${gid}|${nm}|${k}`] || []){                  // a ladder rung with a wider spread than the 4c rule above
            const q = c.ya + .07 * c.ya * (1 - c.ya), o = Math.round(q >= .5 ? -100 * q / (1 - q) : 100 * (1 - q) / q);
            const y = lines.find(z => Math.abs(+(z.l ?? .5) - +(c.line ?? .5)) < 1e-9);
            if (y){ if (!(y.o || {}).Kalshi) y.o = {...(y.o || {}), Kalshi: [o, null]}; continue; }
            const carry = mainFair != null && e.p != null && c.p != null && e.p > 0 && e.p < 1 && c.p > 0 && c.p < 1 ? sig(lgt(mainFair) + lgt(c.p) - lgt(e.p)) : null;
            lines.push({l: c.line, o: {Kalshi: [o, null]}, u: {}, p: c.p, main: false, apin: null, carry, kal: true});
          }
          // a Kalshi-only knee rung (Kalshi's ladders aren't in the props file): add it so the knee shows
          for (const x of F.knees || []) if (x.g === gid && x.n === nm && x.k === k && x.bk === 'Kalshi' && !lines.some(y => +(y.l ?? .5) === +(x.l ?? .5)))
            lines.push({l: x.l, o: {Kalshi: [x.o, null]}, u: {}, p: x.p, main: false, apin: x.fair});
          // an opener whose line the book has since pulled: still listed (owner: "flag the early openers even if I miss them")
          for (const x of F.openers || []) if (x.g === gid && x.n === nm && x.k === k && !lines.some(y => y.l != null && +y.l === +x.l))
            lines.push({l: x.l, o: {[x.bk]: [x.o, null]}, u: {}, p: null, main: false, apin: x.fnow ?? x.fair, gone: true});
          for (const x of lines){
            if (!x.o) continue;
            const books = Object.entries(x.o).filter(([b, v]) => !NOBET.has(b) && v && v[0] != null);
            if (!books.length) continue;
            const bet = k === 'td' ? 'anytime TD' : k === 'goal' ? 'to score' : k === 'fg' ? 'first goal' : YES.has(k) ? LAB[k] : `over ${x.l} ${LAB[k]}`;
            const tagBet = k === 'td' ? 'TD' : k === 'goal' ? 'goal' : YES.has(k) ? LAB[k] : `over ${x.l} ${LAB[k]}`;
            const prices = books.map(([b, v]) => {
              let fair = null, w = .5, src = '';
              if (k === 'fg'){ const o = Object.entries(x.fgn || {}).filter(([bb]) => bb !== b).map(([, q]) => q); fair = o.length >= 2 ? med(o) : null; w = (WPIN[sport] || {}).fg ?? .2; src = 'every other book’s first-goal price, hold removed across the game’s field'; }
              else if (x.main && x.pin){ fair = sharpO(x.pin, b, sport); w = (WPIN[sport] || {})[k] ?? .5; src = 'sharp consensus'; }
              // NBA / NFL alt lines: our number at the stat's WPIN weight (NBA .05, NFL .25), as on the main line (owner 2026-12-12;
              // research/screener_altw.py: NBA Nov 16 - Dec 10, the 3,382 lines only the old .5 flagged won 670 vs 697.5 priced, -6.2%,
              // both halves; screener_altw2.py: NFL Oct 25 - Dec 10, .5 the worst forecast in both halves, its extra picks -1.5% on 519).
              // NHL has no alt lines (each shots line is its own main line, .5 there: the best forecast in its test). Twin: mkt.js scrChance
              else if (!x.main && x.apin != null){ fair = x.apin; if (sport === 'nba' || sport === 'nfl') w = (WPIN[sport] || {})[k] ?? .5; src = 'sharp consensus, carried to this line'; }
              else if (!x.main && x.carry != null){ fair = x.carry; w = 0; src = '≈ main line’s fair carried by our distribution'; }   // our model is already in the carry: don't count it twice
              else { const tw = twoWay(x.o, x.u); if (tw != null && (x.main || Object.keys(x.u || {}).length >= 2)){ fair = tw; src = 'books’ no-vig median'; }
                else if (k === 'goal' && f4O(x, b) != null){ fair = f4O(x, b); src = 'four books (Kalshi, FD, Fanatics, DK), hold removed'; }
                else if (k === 'goal'){ const ex = books.filter(([bb]) => EXCH.includes(bb)).map(([, vv]) => 1 / dec(vv[0])); const m = med(ex); if (m != null){ fair = m / 1.03; src = 'exchanges, less 3%'; } } }
              let est = false;
              if (fair == null){ const nf = estFair(sport, k, e, x, mainFair, books);
                if (nf != null){ fair = nf; w = 0; est = true; src = k === 'td' ? '≈ estimated: median of the books, hold removed' : '≈ estimated: the book’s ladder from the main-line fair, with our distribution'; } }
              const q = fair != null ? (x.p != null ? w * x.p + (1 - w) * fair : fair) : null;
              return {b, o: v[0], u: link(v, P.partner), fair, q, w, src, est, edge: q != null ? q * dec(v[0]) - 1 : null};
            });
            out.push({sport, gid, nm, name: disp, team, pos: who[3] || '', ln: who[4] || '', game: g.lab || gid, start, k, statKey, l: x.l, main: x.main, ml: e.l ?? null, bet, p: x.p,
                      prices, due: k === 'goal' && !!(DU && DU.has(`${gid}|${nm}`)), value: tg.v === tagBet, lc: tg.lc === tagBet, pin: pinm[`${gid}|${nm}|${k}`] || null, cons: consm[`${gid}|${nm}|${k}`] || null,
                      cx: cx ? [...(cx.c || []), ...((cx.s || {})[k] || [])] : [], ar: cx && cx.ar || null, soft: !!(cx && (((cx.s || {})[k] || []).some(x => x[1] === 'g') || (sport === 'nba' && (cx.m6 || []).includes(k)))), off: off.has(`${gid}|${nm}|${k}|${x.l}`) || off.has(`${gid}|${nm}|${k}|${x.l ?? .5}`), knee: knee[`${gid}|${nm}|${k}|${x.l}`] || null,
                      open: opn[`${gid}|${nm}|${k}|${x.l}`] || null, gone: !!x.gone, path: pth[`${gid}|${nm}|${k}|${x.l}`] || null, lad: lad[`${gid}|${nm}|${k}|${x.l}`] || null});
            const R_ = out[out.length - 1], pm = [], cb = R_.cons && consK(R_) === 'both';
            R_.pinr = pinR.has(`${gid}|${nm}|${k}`);
            R_.mn = cx ? cx.mn ?? null : null;
            R_.mu = sport === 'nba' && cx && cx.mu ? cx.mu[k] || null : null;   // matchup charts (nba/matchups.py): [pct, level, best on team, D chip, disagree]
            R_.tt = cx ? cx.tt ?? null : null;                                   // the books' game total (site.py ctx_nba): narrowed K 15%+, longshot O/U 220-230
            if (sport === 'nba' && cx && cx.kc && x.l != null && MXL[`${gid}|${nm}|${k}`]){ const L = MXL[`${gid}|${nm}|${k}`], u = L.find(z => Math.abs(z.l - +x.l) < 1e-9);
              if (u) R_.kq = {u, L, k, kc: cx.kc, st: !!cx.st}; }                  // the Kalshi rung at this number, for the mixes
            R_.ddh = sport === 'nba' && cx ? (k === 'dd' ? cx.dd : k === 'tdbl' ? cx.td : null) || null : null;   // [season count, games, last-10 count, games, this season?]
            if (sport === 'nba' && cb && cx && (cx.m6 || []).includes(k)) pm.push('cs');
            if (sport === 'nba' && cb && pinR.has(`${gid}|${nm}|${k}`)) pm.push('cr');
            const kp = prices.find(y => y.b === 'Kalshi');
            if (sport === 'nba' && ['pts', 'reb', 'ast', 'fg3m'].includes(k) && kp && x.p != null){ const ek = x.p * dec(kp.o) - 1; if (ek >= .15 && ek <= .4) R_.k15 = ek; }
            R_.promo = pm;
            if (sport === 'nba' && k === 'fg3m' && x.l != null){ const t = THR[`${gid}|${nm}`]; if (t && Math.abs(+x.l - t.l) < 1e-9) R_.thr = t; }
            // NHL shots rule (owner 2026-12-09: 'a system like we have for threes'): the pick profit.py logs as 'NHL Shots on goal: one line
            // per player, 5%+ edge' -- other books' no-vig at the line, recalibrated, moved .288 to ours; best edge 5-60% at Hard Rock / Novig
            if (sport === 'nhl' && statKey === 'sog' && x.l != null){ const z = (SOGR[gid] || {})[nm];
              if (z && z.pk && Math.abs(+z.pk[0] - +x.l) < 1e-9){ const L = (z.L || {})[z.pk[0]] || {}, v = (L.b || {})[z.pk[1]];
                if (v) R_.sogr = {b: z.pk[1], o: v[0], q: v[1], e: v[2], f: v[3], p: L.p, all: L.b}; } }
            // NBA longshots (research/nba_longshot_tags.py): Novig / Kalshi prices +350 and longer, the study's edge and context
            if (sport === 'nba' && ['pts', 'reb', 'ast', 'fg3m'].includes(k) && !x.gone){
              const fl = x.main ? (x.pin && x.pin.o != null ? x.pin.o : null) : (typeof x.apin === 'number' ? x.apin : null);
              const ents = [];
              for (const b of ['Novig', 'Kalshi']){
                const v = (x.o || {})[b]; if (!v || v[0] == null) continue;
                const qq = b === 'Kalshi' ? x.kya : 1 / dec(v[0]);
                if (!(qq > 0 && qq <= 100 / 450 + 1e-9)) continue;
                const ch = fl != null ? (x.p != null ? .1 * x.p + .9 * fl : fl) : null;
                ents.push({b, q: qq, ch, e: ch != null ? ch / qq - 1 : null, o15: x.p != null && x.p / qq - 1 >= .15});
              }
              if (ents.length) R_.ls = {ents, home: !!team && team === String(g.lab || '').split(' @ ')[1], tt: R_.tt, ar: R_.ar, m6: !!(cx && (cx.m6 || []).includes(k)),
                                        st: !!(cx && cx.st), mv: msig[`${gid}|${nm}|${k}`] || new Set()};
            }
            // NFL gap 8+ (profit.py src 'gap8'): our chance 8+ pts over the OTHER books' two-way no-vig median (2+, no Pinnacle / Kalshi);
            // anytime TD one-way: the books' fair from the median Yes of 3+ others. Best price at your books with that gap.
            if (sport === 'nfl' && x.main && x.p != null && (k === 'rec' || k === 'rec_yds' || k === 'td')){
              let g8 = null;
              for (const y of prices){
                if (y.b !== 'Hard Rock' && y.b !== 'Novig' && y.b !== 'Kalshi') continue;
                const oth = Object.keys(x.o || {}).filter(bb => bb !== y.b && !NOBET.has(bb) && bb !== 'Kalshi' && x.o[bb] && x.o[bb][0] != null);
                const nv = oth.filter(bb => x.u && x.u[bb] && x.u[bb][0] != null).map(bb => { const a = 1 / dec(x.o[bb][0]), c = 1 / dec(x.u[bb][0]); return a / (a + c); });
                let f = nv.length >= 2 ? med(nv) : null;
                if (f == null && k === 'td' && oth.length >= 3){ const m = Math.min(Math.max(med(oth.map(bb => 1 / dec(x.o[bb][0]))), .002), .998); f = sig(-.0647 + 1.1037 * Math.log(m / (1 - m))); }
                if (f != null && x.p - f >= .08 && (!g8 || dec(y.o) > dec(g8.o))) g8 = {b: y.b, o: y.o, gap: x.p - f, fair: f};
              }
              R_.gap8 = g8;
            }
          }
        }
      }
    }
    // K 15%+: one rung per player-stat, his biggest edge (the study's count)
    const kb = {};
    for (const r of out) if (r.k15 != null){ const key = `${r.gid}|${r.nm}|${r.k}`; if (!kb[key] || r.k15 > kb[key].k15) kb[key] = r; }
    for (const r of Object.values(kb)){ r.promo.push('k15');
      // narrowed (owner 2026-11-12): game total 230+, no points rung, projected 24-32 min (profit.py 'NBA study pick (narrowed)')
      if (r.k !== 'pts' && r.tt != null && r.tt >= 230 && r.mn != null && r.mn >= 24 && r.mn < 32) r.promo.push('k15n');
      // neutral matchup cell (owner 2026-11-30; profit.py 'NBA study pick + neutral matchup')
      if (r.mu && r.mu[1] === 0) r.promo.push('k15z'); }
    // Off-market prices (sharp.off_market -> flags "off"; owner 2026-10-28: 'move the off-market prices to the screener'):
    // one row per flagged price at its own book and fair (incl. Polymarket and Kalshi rungs the props file lacks); only under the Off market chip
    for (const x of F.off || []){
      const g = G[x.g] || {}, start = g.start ? new Date(g.start).getTime() : null;
      if (start && start <= now) continue;
      const who = (g.pl || {})[x.n] || [], k = x.k, cx = who[2] || null;
      const bet = k === 'td' ? 'anytime TD' : k === 'goal' ? 'to score' : YES.has(k) ? LAB[k] || k : x.b;
      out.push({sport, gid: x.g, nm: x.n, name: who[1] || x.n.replace(/\b\w/g, c => c.toUpperCase()), team: who[0] || '', pos: who[3] || '', ln: who[4] || '', game: g.lab || x.g, start, k, statKey: k.startsWith('sog') ? 'sog' : k,
                l: x.l, main: !!x.main, ml: null, bet, p: null, offOnly: x, pin: pinm[`${x.g}|${x.n}|${k}`] || null, cons: consm[`${x.g}|${x.n}|${k}`] || null, cx: cx ? [...(cx.c || []), ...((cx.s || {})[k] || [])] : [], ar: cx && cx.ar || null, soft: !!(cx && ((cx.s || {})[k] || []).some(y => y[1] === 'g')),
                prices: [{b: x.bk, o: x.o, u: link([x.o, x.u], P.partner), fair: x.fair, q: x.fair, w: 0, src: x.carried ? '≈ main line’s fair carried by our projection' : x.main ? 'sharp consensus' : 'books’ two-way fair at this line',
                          edge: x.fair * dec(x.o) - 1}]});
    }
    return out;
  }
  let SOGR = {};                                                           // NHL shots rule (profit.py tags src 'sogr' -> sogrule_nhl.json)
  async function load(){
    const res = await Promise.all(SPORTS.map(async sp => {
      try {
        const [P, F, LV, PA, LA] = await Promise.all(['props', 'flags', 'live', 'paths', 'ladders'].map(f => sp === 'nhl' && (f === 'paths' || f === 'ladders') ? {} : fetch(`${root}markets/${f}_${sp}.json?t=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}).catch(() => ({}))));
        FETCHED[sp] = P.fetched || null;
        if (sp === 'nba'){                                                    // double / triple-doubles live in their own file (owner 2026-10-27)
          const X = await fetch(`${root}markets/ddtd_nba.json?t=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}).catch(() => ({}));
          for (const [g, ps] of Object.entries(X.props || {})) for (const [nm, ks] of Object.entries(ps)) Object.assign(((P.props = P.props || {})[g] = P.props[g] || {})[nm] = P.props[g][nm] || {}, ks);
        }
        const DU = new Set();                                                  // 'due' goal luck (hockey/project.py -> dry_nhl.json)
        if (sp === 'nhl'){ const X = await fetch(`${root}markets/dry_nhl.json?t=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}).catch(() => ({}));
          SOGR = (await fetch(`${root}markets/sogrule_nhl.json?t=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}).catch(() => ({}))).games || {};
          for (const [g, v] of Object.entries(X.games || {})){ for (const n of v.due || []) DU.add(`${g}|${n}`); }
          // first goal scorer (sharp.fg_nhl -> fg_nhl.json, owner 2026-11-06): kind 'fg', Yes only. Fair: each book's prices divided by
          // its own total over the game's field (books listing 80%+ of the field), x .985 (no goal through OT ~1.5%), then the median
          // of the other books. Our chance = the projection's p_first (untested: weight .2 like the anytime goal).
          const FX = await fetch(`${root}markets/fg_nhl.json?t=${Date.now()}`, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}).catch(() => ({}));
          for (const [g, G_] of Object.entries(FX.games || {})){
            const pl = G_.players || {}, cnt = {}, tot = {};
            for (const x of Object.values(pl)) for (const [b, v] of Object.entries(x.o || {})){ cnt[b] = (cnt[b] || 0) + 1; tot[b] = (tot[b] || 0) + 1 / dec(v); }
            const mx = Math.max(0, ...Object.values(cnt)), ok = new Set(Object.keys(cnt).filter(b => cnt[b] >= .8 * mx));
            for (const [nm, x] of Object.entries(pl)){
              const o = {}, fgn = {};
              for (const [b, v] of Object.entries(x.o || {})){ o[b] = [v, null]; if (ok.has(b)) fgn[b] = .985 * (1 / dec(v)) / tot[b]; }
              ((P.props = P.props || {})[g] = P.props[g] || {})[nm] = P.props[g][nm] || {};
              P.props[g][nm].fg = {o, p: x.p ?? null, fgn};
            }
          } }
        return P && (P.props || (LV && LV.rows)) ? build(sp, {...P, props: P.props || {}}, F || {}, LV || {}, PA || {}, LA || {}, DU) : [];
      } catch (e) { return []; }
    }));
    ROWS = res.flat();
    render();
  }

  // ---------------------------------------------------------------- filter + render
  const PRICE = {all: [-1e9, 1e9, 'All prices'], fav: [-1e9, -150, 'Favorites'], flip: [-150, 150, 'Coin flips'], plus: [150, 400, 'Plus money'], long: [400, 1e9, 'Longshots']};
  // NBA shortlist (owner 2026-11-23, a reader's phone workflow: 'I take picture of all the matchups ... screenshot everything in the
  // screener for the nba longshots and study picks ... went through heat map manually and found the best ones ... had it sort all the
  // information' -> 'Can you do this workflow'): every NBA longshot (+350 and longer at Novig / Kalshi meeting any LSK combination,
  // its best entry) and every study pick (PROMO), each with its Matchups-sheet cell (r.mu: [pct, level, team best, D chip, disagrees])
  // and D rating; tiers: good = light green or better and D above -1, tough = a red cell or D -1 or lower, else neutral; then the cell,
  // how many signals agree, edge. Display only.
  const SL_T = ['Good matchup', 'Neutral matchup', 'Tough matchup or D rating'];
  // shortlist by list (owner 2026-11-30: 'make the different criteria under it collapsable'): each row once, in the first list it
  // belongs to; every section folds (closed ones remembered: localStorage simscreen-slsec). By matchup = the old tiers.
  const SL_G = {z: {t: '★ 15%+ K on a neutral matchup', d: 'tracked from Nov 25: +28% on 49 (15 won vs 11.5 priced) · the version of the pick that has held up best · not proven', c: 0},
                k: {t: '★ 15%+ K, other matchups', d: 'every 15%+ K pick +7% since Nov 11, later half −5% · green −11%, red −6% since Nov 21', c: 1},
                l: {t: 'NBA longshots +350', d: 'Novig / Kalshi, meets a tested combination · edge 5%+ about even overall · long dry spells', c: 1},
                c: {t: '★ Consensus study picks', d: 'CONS line up + odds drop with a soft matchup or a Pinnacle higher-rung outlier · tracked, not proven', c: 1}};
  const SL_GO = ['z', 'k', 'l', 'c'];
  let SLC = new Set();
  try { SLC = new Set(JSON.parse(localStorage.getItem('simscreen-slsec') || '["list-l"]')); } catch (e) {}   // the big longshots list starts folded
  document.addEventListener('toggle', e => { const d = e.target; if (!d.matches || !d.matches('details[data-slsec]')) return;
    if (d.open) SLC.delete(d.dataset.slsec); else SLC.add(d.dataset.slsec);
    try { localStorage.setItem('simscreen-slsec', JSON.stringify([...SLC])); } catch (x) {} }, true);
  const slKey = r => S.slg === 'tier' ? 't' + r.tier : r.grp;
  const slHead = (k, n) => k[0] === 't' && k.length === 2 ? {t: SL_T[+k[1]], d: '', c: +k[1]} : SL_G[k];
  // the combinations a longshot meets, short: 'edge 5%+ · home · moved', '3-and-D soft · starter'
  const LS_SH = {e5h: 'home', e5m: 'moved', e5t: 'O/U 220–230', p15: 'PIN odds ▼ · ours 15%+', d3s: '3-and-D soft', d3st: '3-and-D starter', rimc: 'rim protector · CONS odds ▼'};
  const lsShort = met => { const e = met.filter(t => t === 'e5' || t === 'e5h' || t === 'e5m' || t === 'e5t'), o = met.filter(t => !e.includes(t));
    return [e.length ? ['edge 5%+', ...e.filter(t => t !== 'e5').map(t => LS_SH[t])].join(' · ') : '', ...o.map(t => LS_SH[t])].filter(Boolean).join(' · '); };
  function slView(){
    const mine = new Set(MY), out = [], q = norm(S.q);
    for (const r of ROWS){
      if (r.sport !== 'nba' || r.gone || r.offOnly || !SC_MSL[r.k]) continue;
      if (q && !(norm(r.name).includes(q) || norm(r.team).includes(q) || norm(r.game).includes(q))) continue;
      let lsp = null, lsMet = [];
      if (r.ls) for (const en of r.ls.ents){ if (en.e != null && en.e > .6) continue; const met = Object.keys(LSK).filter(t => LSK[t].f(r.ls, en));
        if (met.length && (!lsp || (en.e ?? -9) > (lsp.e ?? -9))){ lsp = en; lsMet = met; } }
      const pm = r.promo || [];
      if (!lsp && !pm.length) continue;
      const ps = r.prices.filter(x => mine.has(x.b)).sort((a, b) => dec(b.o) - dec(a.o));
      const best = lsp ? r.prices.find(x => x.b === lsp.b) : pm.some(t => t === 'k15' || t === 'k15n' || t === 'k15z') ? r.prices.find(x => x.b === 'Kalshi') : (ps.find(x => x.b === 'Hard Rock' || x.b === 'Novig') || ps[0]);
      if (!best) continue;
      const mu = r.mu, lv = mu ? mu[1] : 0, dch = mu && mu[3] != null ? +mu[3] : null, tough = lv < 0 || (dch != null && dch <= -1);
      const ev = lsp && lsp.ch != null ? lsp.ch * dec(best.o) - 1 : best.edge;
      // signals that agree: each list once (the longshot combinations overlap; K 15%+ and its narrowed version are one list)
      const nsig = (lsp ? 1 : 0) + (pm.some(t => t === 'k15' || t === 'k15n' || t === 'k15z') ? 1 : 0) + (pm.includes('cs') ? 1 : 0) + (pm.includes('cr') ? 1 : 0);
      const grp = pm.includes('k15z') ? 'z' : pm.some(t => t === 'k15' || t === 'k15n') ? 'k' : lsp ? 'l' : 'c';
      out.push({...r, best, n: ps.length, lsp, lsMet, tier: tough ? 2 : lv >= 1 ? 0 : 1, lv, nsig, ev, grp});
    }
    const byT = (a, b) => a.tier - b.tier || b.lv - a.lv || b.nsig - a.nsig || (b.ev ?? -9) - (a.ev ?? -9);
    return out.sort((a, b) => S.slg === 'tier' ? byT(a, b) : (SL_GO.indexOf(a.grp) - SL_GO.indexOf(b.grp)) || byT(a, b));
  }
  function slText(V){                                                         // Copy list: plain text, one line a bet, by tier
    const tm = t => t ? new Date(t).toLocaleString([], {weekday: 'short', hour: 'numeric', minute: '2-digit'}) : '';
    const L = [`NBA shortlist · ${new Date().toLocaleString([], {weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'})}`,
      'Longshots (+350 and longer, Novig / Kalshi) and study picks, sorted by tonight’s matchup sheet. None proven: check each price before betting.'];
    let t = -1, i = 0;
    for (const r of V){
      if (slKey(r) !== t){ t = slKey(r); L.push('', slHead(t).t.replace('★ ', '').toUpperCase()); }
      const b = r.best, mu = r.mu, sig = [...(r.lsp ? [`LS +350 (${lsShort(r.lsMet)})`] : []), ...(r.promo || []).map(k => PROMO[k].t)];
      const mut = mu ? `${SC_MSL[r.k]} matchup ${mu[0] >= 0 ? '+' : '-'}${Math.abs(mu[0]).toFixed(1)}% ${SC_MUL[mu[1]]}${mu[2] && mu[1] >= 1 ? ', best on team' : ''}${mu[3] != null ? ` · D ${mu[3] > 0 ? '+' : ''}${(+mu[3]).toFixed(1)}` : ''}` : 'no matchup cell';
      L.push(`${++i}. ${r.name} ${r.bet} · ${am(b.o)} ${b.b}${r.ev != null ? ` · edge ${r.ev >= 0 ? '+' : '-'}${Math.abs(Math.round(r.ev * 100))}%` : ''} · ${sig.join(' + ')} · ${mut} · ${r.game} ${tm(r.start)}`);
    }
    return L.join('\n');
  }
  // Kalshi mixes on the screener: the row tag and the two dropdown checklists (the NBA Ladders tab's twins)
  const pcR = v => v == null ? '–' : `${v >= 0 ? '+' : '−'}${Math.abs(Math.round(v * 100))}%`;
  const fmtD = d => { const x = new Date(d + 'T12:00:00'); return isNaN(x) ? d : x.toLocaleDateString('en-US', {month: 'short', day: 'numeric'}); };
  const mixLine = m => `${m.a} + ${m.b}: ${m.src === 'worst' ? 'a mix to avoid' : m.src === 'nomodel' ? 'winning without our number' : 'winning mix'} in the study (${pcR(m.roi)} on ${m.n.toLocaleString()}); since ${pcR(m.f && m.f.roi)} on ${m.f ? m.f.n.toLocaleString() : 0}${m.f ? ` (won ${m.f.won} vs ${m.f.pri} priced)` : ''}`;
  function scMixTag(r){
    const mx = scMixOf(r); if (!mx) return '';
    const P = scMxSet(S.mxs), ws = [...mx.all.filter(m => P.has(scMixKey(m))), ...mx.win.filter(m => !P.has(scMixKey(m))).sort((a, b) => b.f.roi - a.f.roi)], A = mx.avoid.length, F = mx.fade.length;
    if (!A && !F && !ws.length) return '';
    const sp = SC_MIXK.since ? `${fmtD(SC_MIXK.since[0])} - ${fmtD(SC_MIXK.since[1])}` : 'since the study';
    const tip = `Kalshi mixes the Kalshi rung at this number fits (Profit page, Breakdowns, NBA over criteria; since = games ${sp}, YES at the ask + fee, refreshed nightly). ` + [...mx.avoid, ...mx.fade, ...ws].map(mixLine).join(' · ') + '. Mixes were picked from 667 tested pairs; display and filter only, not a bet rule.';
    return (A ? `<span class="sc-tag mxl" title="${esc(tip)}">avoid mix${A > 1 ? ' ×' + A : ''}</span>` : '')
      + (F ? `<span class="sc-tag mxf" title="${esc(tip)}">faded mix${F > 1 ? ' ×' + F : ''}</span>` : '') + (ws.length ? `<span class="sc-tag mxw" title="${esc(tip)}">✓ ${esc(scMixName(ws[0]))}${ws.length > 1 ? ` +${ws.length - 1}` : ''}</span>` : '');
  }
  let MXO = '';                                                                // which mixes dropdown is open ('s' / 'h')
  function scMixDrop(md){
    const P = scMxSet(md === 's' ? S.mxs : S.mxh), n = {}; let nHit = 0;
    for (const r of ROWS){ const mx = scMixOf(r); if (!mx) continue; mx.all.forEach(m => { n[scMixKey(m)] = (n[scMixKey(m)] || 0) + 1; }); if (P.size && mx.all.some(m => P.has(scMixKey(m)))) nHit++; }
    const sp = SC_MIXK.since ? `${fmtD(SC_MIXK.since[0])} - ${fmtD(SC_MIXK.since[1])}` : 'since the study';
    const G = md === 's' ? [['Winning mixes still up since the study', m => m.src !== 'worst' && scMixSt(m) !== 'lose'], ['Faded: won in the study, lost since', m => m.src !== 'worst' && scMixSt(m) === 'lose']]
      : [['Mixes to avoid (lost in the study and since)', m => m.src === 'worst'], ['Faded: won in the study, lost since', m => m.src !== 'worst' && scMixSt(m) === 'lose'], ['Winning mixes still up since the study', m => m.src !== 'worst' && scMixSt(m) !== 'lose']];
    const row = m => { const k = scMixKey(m), f = m.f;
      return `<label class="scmxr"><input type="checkbox" data-smxm="${md}" data-smxk="${esc(k)}"${P.has(k) ? ' checked' : ''}><span class="scmxt"><b>${esc(m.a)} + ${esc(m.b)}</b>${m.src === 'nomodel' ? ' <i class="scmxn">no model</i>' : ''}<small>study ${pcR(m.roi)} on ${m.n.toLocaleString()} · since <span class="${f && f.n >= 30 ? (f.roi >= 0 ? 'g' : 'b') : ''}">${pcR(f && f.roi)}</span> on ${f ? f.n.toLocaleString() : 0}${n[k] ? ` · <b>${n[k]}</b> line${n[k] === 1 ? '' : 's'} on the board` : ''}</small></span></label>`; };
    const nF = SC_MIXK.mixes.filter(m => m.src !== 'worst' && scMixSt(m) === 'lose').length, nA = SC_MIXK.mixes.filter(m => m.src === 'worst').length, nU = SC_MIXK.mixes.filter(m => m.src !== 'worst' && scMixSt(m) === 'win').length;
    const lab = md === 's' ? (P.size ? `Show mixes · <b>${P.size}</b> · ${nHit} line${nHit === 1 ? '' : 's'}` : 'Show mixes') : (P.size ? `Hide mixes · <b>${P.size}</b> · ${nHit} hidden` : 'Hide mixes');
    const quick = md === 's' ? `<button type="button" data-smxq="up">Every winning mix still up <i>${nU}</i></button><button type="button" data-smxq="snone">Clear</button>`
      : `<button type="button" data-smxq="avoid">Mixes to avoid <i>${nA}</i></button><button type="button" data-smxq="fade">Faded mixes <i>${nF}</i></button><button type="button" data-smxq="none">Clear</button>`;
    return `<details class="scmxd${P.size ? ' on' : ''}" data-smxm="${md}"${MXO === md ? ' open' : ''}><summary>${lab} <span aria-hidden="true">▾</span></summary><div class="scmxp">
      <div class="scmxq">${quick}</div>
      <p class="scmxh">${md === 's' ? 'Tick winning mixes to see only the NBA lines whose Kalshi rung fits one of them (shown at Kalshi, no edge floor, alt lines in); each row’s green tag names its mix.' : 'Tick a mix to hide every NBA line whose Kalshi rung fits it.'} Records: the study (Kalshi, ${esc((SC_MIXK.dates || []).map(fmtD).join(' - '))}) and since (games ${sp}), YES at the ask + fee, refreshed nightly.</p>
      <div class="scmxl">${G.map(([t, f]) => { const L = SC_MIXK.mixes.filter(f); return L.length ? `<div class="scmxg">${t} <i>${L.length}</i></div>${L.map(row).join('')}` : ''; }).join('')}</div></div></details>`;
  }
  function view(){
    if (S.sl) return slView();
    const q = norm(S.q), soon = Date.now() + 6 * 3600e3, mine = new Set(MY), MXP = scMxSet(S.mxs), MXH = scMxSet(S.mxh);
    const out = [];
    for (const r of ROWS){
      if (S.sport !== 'all' && r.sport !== S.sport) continue;
      if (S.ddt && r.k !== S.ddt) continue;                                  // NBA double / triple-doubles (owner 2026-11-30)
      if (S.stat !== 'all' && r.statKey !== S.stat) continue;
      if (!S.alts && !r.main && !(S.knee && r.knee) && !(S.path && r.path) && !(S.lad && r.lad) && !(S.ls && r.ls) && !(S.thr && r.thr) && !(S.sogr && r.sogr) && !(S.bkt && r.sport === 'nba') && !(MXP.size && r.kq) && !S.offm) continue;
      // NBA longshots: the Novig / Kalshi price at that level that meets the picked combination (the bigger study edge wins)
      let lsp = null;
      if (S.ls){ if (!r.ls || !LSK[S.lsk]) continue; const qmax = 100 / (100 + S.ls) + 1e-9;
        for (const en of r.ls.ents) if (en.q <= qmax && LSK[S.lsk].f(r.ls, en) && !(en.e != null && en.e > .6) && (!lsp || (en.e ?? -9) > (lsp.e ?? -9) || ((en.e ?? -9) === (lsp.e ?? -9) && en.q < lsp.q))) lsp = en;
        if (!lsp) continue; }
      if (!!S.offm !== !!r.offOnly) continue;                                 // off-market rows only under their chip, and only them
      if (S.knee && !r.knee) continue;
      if (S.open && !r.open) continue;
      if (S.path && !r.path) continue;
      if (S.lad && (!r.lad || (S.ladc !== 'all' && !r.lad.cats.includes(S.ladc)))) continue;
      if (r.gone && !S.open) continue;                                       // a pulled line: only in the Early openers list
      if (S.soon && !(r.start && r.start <= soon)) continue;
      if (S.tagged && !(r.value || r.lc || r.off)) continue;
      if (S.pinmv && !(S.pink === 'rung' ? r.pinr : S.pink === 'all' ? (r.pin || r.pinr) : r.pin && pinK(r) === S.pink)) continue;
      if (S.consmv && !r.cons) continue;
      if (S.consmv && S.consk !== 'all' && consK(r) !== S.consk) continue;
      if (S.due && !r.due) continue;
      if (S.softm && !r.soft) continue;
      if (S.mub && !(r.mu && r.mu[2] && r.mu[1] >= 1)) continue;
      if (S.promo && !(r.promo && r.promo.length && (S.promok === 'all' || r.promo.includes(S.promok)))) continue;
      if (S.gap8 && !r.gap8) continue;
      if (S.thr && !r.thr) continue;
      if (S.sogr && !r.sogr) continue;
      if (MXP.size || MXH.size){ const mx = scMixOf(r);                   // Kalshi mixes: show only rungs in a picked mix / hide rungs in one
        if (MXP.size && !(mx && mx.all.some(m => MXP.has(scMixKey(m))))) continue;
        if (MXH.size && mx && mx.all.some(m => MXH.has(scMixKey(m)))) continue; }
      const bh = S.bkt ? scBktHits(r, mine) : null;
      if (S.bkt && !bh.length) continue;
      if (q &&!(norm(r.name).includes(q) || norm(r.team).includes(q) || norm(r.game).includes(q))) continue;
      const ps = r.prices.filter(x => S.books === 'all' || mine.has(x.b)).sort((a, b) => dec(b.o) - dec(a.o));
      if (!ps.length) continue;
      // Ladder knees filter: the knee's own book (that book's ladder has the kink), and no edge floor (shape, not edge)
      const kb = lsp ? r.prices.find(x => x.b === lsp.b) : S.knee && r.knee ? ps.find(x => x.b === r.knee.bk) : S.open && r.open ? r.prices.find(x => x.b === r.open.bk)
        : S.path && r.path ? (r.prices.find(x => x.b === r.path.book) || ps[0])
        : S.promo && r.promo && (S.promok === 'k15' || S.promok === 'k15n' || S.promok === 'k15z' || (S.promok === 'all' && r.promo.length && r.promo.every(t => t === 'k15' || t === 'k15n' || t === 'k15z'))) ? r.prices.find(x => x.b === 'Kalshi')
        : S.promo && r.promo && (S.promok === 'cs' || S.promok === 'cr' || (S.promok === 'all' && r.promo.some(t => t === 'cs' || t === 'cr'))) ? (ps.find(x => x.b === 'Hard Rock' || x.b === 'Novig') || ps[0])
        : S.gap8 && r.gap8 ? (r.prices.find(x => x.b === r.gap8.b) || ps[0])
        : S.thr && r.thr ? (r.prices.find(x => x.b === 'Kalshi') || ps[0]) : S.sogr && r.sogr ? (r.prices.find(x => x.b === r.sogr.b) || ps[0]) : MXP.size && r.kq ? (r.prices.find(x => x.b === 'Kalshi') || ps[0]) : bh ? bh[0][0] : null;
      if ((S.knee || S.open || S.path || S.ls) && !kb) continue;
      const best = kb || ps[0], [lo, hi] = PRICE[S.price] || PRICE.all;
      if (S.ddt){ const q_ = 1 / dec(best.o), B_ = DDB[S.ddb];
        if (B_ && !(q_ >= B_.lo && q_ < B_.hi)) continue;
        if (S.ddh && !(r.ddh && r.ddh[3] >= 5 && r.ddh[2] / r.ddh[3] - q_ >= .15)) continue;
        out.push({...r, best, n: ps.length, lsp}); continue; }                // its own price bands; no edge floor (none of these has an edge)
      if (!S.ls && !S.bkt && (best.o < lo || best.o >= hi)) continue;                   // longshots: the level is the price filter
      if (!S.ls && !S.knee && !S.open && !S.path && !S.lad && !S.offm && !S.due && !S.promo && !S.gap8 && !S.thr && !S.sogr && !S.bkt && !MXP.size && !(S.consmv && S.consk !== 'all') && !(S.pinmv && S.pink !== 'all') && S.edge > -99 && !(best.edge != null && !best.est && best.edge * 100 >= S.edge)) continue;
      if (!S.ls && !S.thr && !S.sogr && !S.bkt && !MXP.size && !r.gone && !r.offOnly && !S.lad && best.edge != null && best.edge > .6) continue;            // 60%+ claimed edges are stale or broken quotes (longshots: checked on the study edge above)
      out.push({...r, best, n: ps.length, lsp});
    }
    const key = {edge: r => r.lsp ? -(r.lsp.e ?? -9) : S.thr && r.thr ? -r.thr.ek : S.sogr && r.sogr ? -r.sogr.e : -(r.best.est ? -9 : r.best.edge ?? -9), gap: r => -(r.best.est ? 0 : (r.best.q ?? 0) - 1 / dec(r.best.o)), start: r => r.start || 9e15, price: r => -r.best.o}[S.sort] || (r => 0);
    return out.sort((a, b) => key(a) - key(b));
  }
  const chip = (k, v, lab, on) => `<button class="sc-chip${on ? ' on' : ''}" data-k="${k}" data-v="${esc(v)}" aria-pressed="${on}">${lab}</button>`;
  function render(){
    const el = document.getElementById('screener'); if (!el) return;
    const V = view(), stats = [...new Set(ROWS.filter(r => S.sport === 'all' || r.sport === S.sport).map(r => r.statKey))];
    const when = Object.entries(FETCHED).filter(([, t]) => t).map(([s, t]) => `${SP[s]} ${new Date(t).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'})}`).join(' · ');
    const tm = t => t ? new Date(t).toLocaleString([], {weekday: 'short', hour: 'numeric', minute: '2-digit'}) : '';
    const row = r => { const b = r.best, tq = !r.lsp && S.thr && r.thr ? r.thr.q : !r.lsp && S.sogr && r.sogr ? r.sogr.q : null, lch = r.lsp && r.lsp.ch != null ? r.lsp.ch : tq;
      // book tint (owner 2026-12-08): a line Novig posts = light sky blue; Novig and Kalshi both = Kalshi's mint blending into it
      const hN = r.prices.some(x => x.b === 'Novig'), hK = r.prices.some(x => x.b === 'Kalshi'), bkc = hN ? (hK ? ' bk-kn' : ' bk-n') : '';
      const ev = lch != null ? lch * dec(b.o) - 1 : r.lsp ? null : b.edge;     // longshots: the study's chance against the price shown (Kalshi with the fee)
      const lsMet = r.lsp ? Object.keys(LSK).filter(t => LSK[t].f(r.ls, r.lsp)) : [];
      const lvl = S.sl ? 350 : S.ls;
      const tags = [r.lsp ? `<span class="sc-tag promo" title="${esc(`NBA longshot +${lvl}: ${lsMet.map(t => LSK[t].t).join(', ')}. ${r.lsp.e != null ? `Chance = .1 ours + .9 the sharp fair at this line (the study’s); edge ${sgn(r.lsp.e)} at ${r.lsp.b === 'Kalshi' ? 'Kalshi’s ask before the fee (the big number has the fee in)' : 'the Novig price'}. ` : ''}${S.sl ? lsMet.map(t => `${LSK[t].t}: ${lsRec(350, t)}`).join('; ') : `${LSK[S.lsk].t}: ${lsRec(S.ls, S.lsk)}`}. Picked after looking; not proven.`)}">LS +${lvl}${S.sl ? ' · ' + esc(lsShort(lsMet)) : ''}</span>` : '', ...(r.promo || []).map(t => `<span class="sc-tag promo" title="${esc(PROMO[t].tip)}">★ ${esc(PROMO[t].t)}</span>`), r.gap8 ? `<span class="sc-tag promo" title="Our chance ${Math.round(r.p * 100)}% vs the other books’ no-vig fair ${Math.round(r.gap8.fair * 100)}% at ${esc(r.gap8.b)}. NFL gap 8+: 2026 search +18% on 319, unseen +40% on 164; tracked on the Profit page, not proven.">GAP · ours ${Math.round(r.p * 100)}% vs ${Math.round(r.gap8.fair * 100)}%</span>` : '', r.thr ? thrTag(r) : '', r.sogr ? sogTag(r) : '',r.value ? (b.fair != null && b.fair - 1 / dec(b.o) >= .15 ? '<span class="sc-tag off" title="The Value tag on this line sits 15+ pts under the sharp fair: usually a stale or broken quote. Check the price is real before betting (edge audit, Nov 11).">Off · check price</span>' : '<span class="sc-tag v" title="Value tag on the sport page">Value</span>') : '', r.lc ? '<span class="sc-tag lc" title="LC tag: beats the liquidity-weighted consensus">LC</span>' : '',
                    r.off || r.offOnly ? '<span class="sc-tag off" title="Off-market price: 8+ pts from the fair (often stale; check before betting)">Off</span>' : '',
                    r.pin ? `<span class="sc-tag pin" title="Pinnacle moved this prop${r.pin.line ? ': line up ' + r.pin.line : ''}${r.pin.price ? (r.pin.line ? ' and' : ':') + ' the over got shorter' : ''} (tracked, experimental)">PIN${r.pin.line ? ' ▲' : ''}${r.pin.price ? ' ▼odds' : ''}</span>` : '',
                    r.pinr ? '<span class="sc-tag pin" title="Pinnacle moved this stat and flagged a higher rung at your books priced 10-60% over its carried fair (tracked, experimental)">PIN rung</span>' : '',
                    r.cons ? `<span class="sc-tag cons ${consK(r)}" title="Our sharp consensus (Pinnacle, Novig, ProphetX) moved this prop${r.cons.line ? ': line up ' + r.cons.line : ''}${r.cons.price ? (r.cons.line ? ' and' : ':') + ' the over got shorter' : ''} (tracked, experimental)">${{up: 'CONS ▲ line', odds: 'CONS ▼ odds', both: 'CONS ▲▼ both'}[consK(r)]}</span>` : '',
                    r.due ? '<span class="sc-tag due" title="Due: 0.25+ expected goals a game this season and 0.10+ a game under it (tracked, experimental; +19% on 256 legs at your best price, Oct 12-29, not proven)">Due</span>' : '', r.knee ? `<span class="sc-tag knee" title="Ladder knee at ${esc(FULL[r.knee.bk] || r.knee.bk)}: stepping up to this rung costs little, the next one costs a lot (tracked, experimental)">KNEE</span>` : '', ...(r.lad ? r.lad.cats.map(c => `<span class="sc-tag lad" title="${esc(c)}: this rung is on the sport page’s ${esc(c.toLowerCase())} list (experimental)">${esc(LADT[c] || c)}</span>`) : []), r.path ? `<span class="sc-tag path" title="Path leg: ${r.path.f.length} of 5 path reasons (usage, matchup, rotation, ${r.sport === 'nfl' ? 'script' : 'game'}, price) on this rung (experimental)">PATH ${r.path.f.length}/5</span>` : '', ddTag(r), scRh(r), scDr(r), scMixTag(r), S.sl ? scMuSl(r) : scMu(r), r.open ? `<span class="sc-tag open" title="Early opener: ${esc(FULL[r.open.bk] || r.open.bk)} posted this line already 3%+ under the sharp fair (tracked, experimental)">OPEN</span>` : '', !r.main ? '<span class="sc-tag alt">alt</span>' : ''].join('');
      const pl = r.path ? `<div class="sc-path">${r.path.sc ? `<span class="s">${esc(r.path.sc)}: us ${pc(r.path.us)} · market ${pc(r.path.mk)}</span>` : ''}${r.path.why.map(t => `<span>${esc(t)}</span>`).join('')}</div>` : '';
      const ol = r.open ? `<div class="sc-open">Opened <b>${am(r.open.o)}</b> at ${esc(FULL[r.open.bk] || r.open.bk)}${r.open.t0 ? ' ' + esc(tm(r.open.t0 * 60e3)) : ''} · fair then ${pc(r.open.fair)} → ${r.open.gone ? '<span class="bad">line gone</span>' : `now <b>${am(r.open.now)}</b>`}${r.open.fnow != null ? ', fair now ' + pc(r.open.fnow) : ''}</div>` : '';
      const xo = r.offOnly ? `<div class="sc-open">${esc(FULL[r.offOnly.bk] || r.offOnly.bk)} implies ${pc(1 / dec(r.offOnly.o))} vs fair ${r.offOnly.carried ? '≈' : ''}${pc(r.offOnly.fair)} · <b>+${Math.round((r.offOnly.fair - 1 / dec(r.offOnly.o)) * 100)} pts</b>${r.offOnly.dep ? ` · $${Math.round(r.offOnly.dep).toLocaleString()} within 3¢` : ''} · often a stale or wrong line: check it first</div>` : '';
      const kl = r.knee ? `<div class="sc-knee">${esc(FULL[r.knee.bk] || r.knee.bk)} ladder: ${[[...r.knee.prev, 0], [r.knee.l, r.knee.o, 1], [...r.knee.next, 0]].map(([l, o, me]) => `<span${me ? ' class="me"' : ''}>${Math.ceil(l)}+ ${am(o)}</span>`).join('<i>→</i>')}</div>` : '';
      // Ladders filter: every book at this number, side by side
      const cmp = S.lad ? `<div class="sc-cmp">${r.prices.slice().sort((a, c) => dec(c.o) - dec(a.o)).map(x => `<span class="${x === b ? 'me' : ''}${MY.includes(x.b) ? ' my' : ''}${x.b === 'Novig' ? ' nv' : x.b === 'Kalshi' ? ' kx' : ''}">${esc(x.b === 'Hard Rock' ? 'HR' : x.b)} ${am(x.o)}${x.edge != null ? ` <i class="${x.edge >= .05 ? 'g' : x.edge < 0 ? 'b' : ''}">${x.edge >= 0 ? '+' : '−'}${Math.abs(Math.round(x.edge * 100))}%</i>` : ''}</span>`).join('')}</div>` : '';
      const tip = `Fair ${b.fair != null ? pc(b.fair) + ' (' + b.src + ')' : 'none'} · ours ${pc(r.p)} · chance ${lch != null ? pc(lch) + (tq != null ? ' (the threes rule’s: Kalshi’s mid moved 75% to ours)' : ' (10% ours: the longshot study’s)') : b.q != null ? pc(b.q) + ' (' + Math.round(b.w * 100) + '% ours)' : '—'} · price implies ${pc(1 / dec(b.o))}`;
      const priceHtml = r.gone ? `<s>${am(b.o)}</s> ${esc(FULL[b.b] || b.b)} · gone` : `<b>${am(b.o)}</b> ${esc(FULL[b.b] || b.b)}${b.u ? ' ↗' : ''}`;
      // watchlist + odds chart (watch.js; owner 2026-10-26): this row's line at the shown book
      const wi = {sport: r.sport, gid: r.gid, name: r.nm, kind: r.k, line: r.l, book: b.b, o: b.o, fair: b.fair, main: r.ml, glab: r.game,
                  start: r.start ? new Date(r.start).toISOString() : null, lab: `${r.name} ${r.bet}`};
      const wb = window.WATCH ? `<span class="sc-w">${WATCH.both(wi)}</span>` : '';
      // My parlay (slip.js; owner 2026-11-01): the chance is this row's; legs of one game judged in the saved sims (NFL / NBA)
      const hasSim = (r.sport === 'nfl' || r.sport === 'nba') && r.team;
      const leg = {id: `scr|${r.sport}|${r.gid}|${r.nm}|${r.k}|${r.l}`, sport: r.sport, g: r.gid, glab: r.game, lab: `${r.name} ${r.bet}`, p: b.q, side: 'over', stat: r.k === 'td' ? 'tds' : r.k, line: r.l ?? .5,
                   pk: hasSim ? `${r.gid}|${r.team}|${r.name}` : null, model: 'vegas', draws: hasSim ? `${r.sport}/draws/${r.gid}.json` : null, book: b.b, o: b.o, px: Object.fromEntries(r.prices.map(x => [x.b, x.o]))};
      const sl = window.SLIP && b.q != null && !r.gone ? SLIP.btn(leg) : '';
      return `<div class="sc-row${bkc}"><div class="sc-who"><b>${esc(r.name)}</b>${scStar(r, b)}${scBkt(r, new Set(MY))}${wb} <span class="sc-m">${esc(SP[r.sport])} · ${esc(r.team ? r.team + ' · ' : '')}${r.pos ? `<span class="sc-pos" title="Position">${esc(r.pos)}</span> · ` : ''}${r.ln ? `<span class="sc-pos" title="${esc(r.ln[1])}">${esc(r.ln[0])}</span> · ` : ''}${esc(r.game)} · ${esc(tm(r.start))}</span>
          <div class="sc-bet">${esc(r.bet[0].toUpperCase() + r.bet.slice(1))} ${tags}</div>${cmp}${kl}${xo}${pl}${ol}${r.cx.length ? `<div class="sc-cx">${r.cx.map(x => `<span class="${x[1] === 'g' ? 'g' : x[1] === 'b' ? 'b' : ''}">${esc(x[0])}</span>`).join('')}</div>` : ''}</div>
        <div class="sc-num" title="${esc(tip)}"><span class="sc-e ${ev == null || (lch == null && b.est) ? '' : ev >= .05 ? 'good' : ev < 0 ? 'bad' : ''}">${ev == null ? 'no fair' : (lch == null && b.est ? '≈' : '') + (ev >= 0 ? '+' : '−') + Math.abs(Math.round(ev * 100)) + '%'}</span>
          <span class="sc-s">chance ${lch != null ? pc(lch) : b.q != null ? pc(b.q) : '—'} · fair ${b.est ? '≈' : ''}${b.fair != null ? pc(b.fair) : '—'}</span></div>
        <div class="sc-act">${b.u ? `<a class="sc-px" href="${esc(b.u)}" target="_blank" rel="noopener">${priceHtml}</a>` : `<span class="sc-px nl">${priceHtml}</span>`}${sl}</div></div>`; };
    const qOn = QP.find(x => same(pick(x.f)));
    // the ★ presets (and the one switched on) show; the rest fold under 'More presets' (2026-12-30 site check: 22 chips in one row)
    const qpMore = QP.filter(x => !x.top && x !== qOn).length;
    const qpHtml = `<div class="sc-pre"><span class="sc-l">Quick</span>${QP.map((x, i) => !(x.top || x === qOn || QPM) ? '' : `<button class="sc-chip${x.top ? ' top' : ''}${x === qOn ? ' on' : ''}" data-qp="${i}" aria-pressed="${x === qOn}" title="${esc(x.t)}">${x.top ? '<span aria-hidden="true">★ </span>' : ''}${esc(x.n)}</button>`).join('')}${qpMore ? `<button class="sc-chip sc-add" data-qpm="1" aria-expanded="${QPM}">${QPM ? 'Fewer presets' : `More presets (${qpMore})`}</button>` : ''}</div>${qOn ? `<p class="sc-qn">${esc(qOn.t)}</p>` : ''}`;
    const preHtml = qpHtml + `<div class="sc-pre"><span class="sc-l">Saved</span>${PRE.map((f, i) => `<span class="sc-pc${same(f.f) ? ' on' : ''}"><button class="sc-pa" data-i="${i}" aria-pressed="${same(f.f)}">${esc(f.n)}</button><button class="sc-px2" data-i="${i}" aria-label="Delete ${esc(f.n)}" title="Delete">×</button></span>`).join('')}
        ${NAMING ? `<span class="sc-name"><input id="sc-pn" maxlength="40" value="${esc(suggest())}" aria-label="Name for these filters"><button id="sc-ps" class="sc-chip on">Save</button><button id="sc-pc" class="sc-reset">Cancel</button></span>`
                 : PRE.some(f => same(f.f)) ? '' : `<button id="sc-pnew" class="sc-chip sc-add">+ Save these filters</button>`}</div>`;
    el.innerHTML = preHtml + `<div class="sc-bar">
        <div class="sc-grp">${chip('sport', 'all', 'All', S.sport === 'all')}${SPORTS.map(s => chip('sport', s, SP[s], S.sport === s)).join('')}</div>
        <div class="sc-grp">${chip('books', 'mine', 'My books', S.books === 'mine')}${chip('books', 'all', 'All books', S.books === 'all')}</div>
        <div class="sc-grp"><span class="sc-l">Edge</span>${[[-100, 'Any'], [0, '0%+'], [3, '3%+'], [5, '5%+'], [10, '10%+']].map(([v, l]) => chip('edge', v, l, +S.edge === v)).join('')}</div>
        <div class="sc-grp">${Object.entries(PRICE).map(([k, v]) => chip('price', k, v[2], S.price === k)).join('')}</div>
        <div class="sc-grp">${chip('ddt', 'x', 'NBA double / triple-doubles', !!S.ddt)}${chip('ls', 'x', 'NBA longshots', !!S.ls)}${chip('promo', 'x', `★ Study picks · ${ROWS.filter(r => r.promo && r.promo.length && (S.sport === 'all' || r.sport === S.sport)).length}`, S.promo).replace('class="sc-chip', 'class="sc-chip promo')}${chip('gap8', 'x', `NFL gap 8+ · ${ROWS.filter(r => r.gap8).length}`, S.gap8)}${chip('bkt', 'x', `NBA bucket list · ${ROWS.filter(r => scBktHits(r, new Set(MY)).length).length}`, S.bkt)}${chip('thr', 'x', `NBA threes rule · ${ROWS.filter(r => r.thr).length}`, S.thr)}${chip('sogr', 'x', `NHL shots rule · ${ROWS.filter(r => r.sogr).length}`, S.sogr)}${chip('tagged', 'x', 'Tagged only', S.tagged)}${chip('pinmv', 'x', 'Pinnacle moved', S.pinmv)}${chip('consmv', 'x', 'Consensus moved', S.consmv)}${chip('due', 'x', 'NHL due', S.due)}${chip('offm', 'x', 'Off market', S.offm)}${chip('knee', 'x', 'Ladder knees', S.knee)}${chip('lad', 'x', 'Ladders', S.lad)}${chip('path', 'x', 'Path legs', S.path)}${chip('open', 'x', 'Early openers', S.open)}${chip('softm', 'x', 'Soft matchup', S.softm)}${chip('mub', 'x', 'Best matchups', S.mub).replace('class="sc-chip', 'title="NBA: his team’s greenest matchup for this stat tonight (the NBA page’s Matchups tab), light green or better. Display only, not a tested rule." class="sc-chip')}${chip('soon', 'x', 'Next 6 hours', S.soon)}${chip('alts', 'x', 'Alt lines', S.alts)}</div>
        ${SC_MIXK && (S.sport === 'all' || S.sport === 'nba') ? `<div class="sc-grp scmx"><span class="sc-l">Kalshi mixes (NBA)</span>${scMixDrop('s')}${scMixDrop('h')}</div>` : ''}
        ${S.ddt ? (() => { const n = {all: 0, long: 0, mid: 0, fav: 0}, my = new Set(MY);
          ROWS.forEach(r => { if (r.k !== S.ddt) return; const ps = r.prices.filter(x => S.books === 'all' || my.has(x.b)); if (!ps.length) return;
            const q = Math.min(...ps.map(x => 1 / dec(x.o))); n.all++; n[ddBand(q)]++; });
          const L = S.ddt === 'dd' ? 'DD' : 'TD';
          return `<div class="sc-grp"><span class="sc-l">Type</span>${chip('ddt', 'dd', 'Double-double', S.ddt === 'dd')}${chip('ddt', 'tdbl', 'Triple-double', S.ddt === 'tdbl')}</div>
            <div class="sc-grp"><span class="sc-l">Price</span>${Object.keys(DDB).map(b => { const x = DDR[S.ddt][b], v = x[0] != null ? x[0] : x[2];
              return chip('ddb', b, `${DDB[b].t} · ${n[b]}`, S.ddb === b).replace('class="sc-chip', `class="sc-chip${b !== 'all' && v != null && v < -.1 ? ' ddbad' : ''}`).replace('">', `" title="${esc(`${L} Yes ${DDB[b].t}: ${ddRec(S.ddt, b)}`)}">`); }).join('')}</div>
            <div class="sc-grp">${chip('ddh', 'x', 'His last 10 above the price', S.ddh).replace('">', `" title="${esc(`His ${L} rate in his last 10 games 15+ pts over the price (5+ games). ${ddRec(S.ddt, 'form')}: did not hold up, shown as context.`)}">`)}</div>`; })() : ''}
        ${S.lad ? (() => { const n = {}; ROWS.forEach(r => { if (r.lad && (S.sport === 'all' || r.sport === S.sport)) r.lad.cats.forEach(c => { n[c] = (n[c] || 0) + 1; }); });
          return `<div class="sc-grp"><span class="sc-l">Ladder</span>${chip('ladc', 'all', 'All', S.ladc === 'all')}${Object.keys(n).sort().map(c => chip('ladc', c, `${esc(c)}s · ${n[c]}`, S.ladc === c)).join('')}</div>`; })() : ''}
        ${S.ls ? (() => { const n = {}, qmax = 100 / (100 + S.ls) + 1e-9;
          ROWS.forEach(r => { if (r.ls) Object.keys(LSK).forEach(t => { if (r.ls.ents.some(en => en.q <= qmax && LSK[t].f(r.ls, en) && !(en.e != null && en.e > .6))) n[t] = (n[t] || 0) + 1; }); });
          return `<div class="sc-grp"><span class="sc-l">Odds</span>${chip('ls', '350', '+350 and up', S.ls === 350)}${chip('ls', '800', '+800 and up', S.ls === 800)}</div>
            <div class="sc-grp"><span class="sc-l">Longshots</span>${Object.keys(LSK).map(t => { const rr = LSR[S.ls][t], up = rr[4] > 0 && rr[5] > 0;
              return chip('lsk', t, `${esc(LSK[t].t)} · ${n[t] || 0}`, S.lsk === t).replace('class="sc-chip', `class="sc-chip${up ? ' top' : ''}`).replace('">', `" title="${esc(lsRec(S.ls, t))}">`); }).join('')}</div>`; })() : ''}
        ${S.promo ? (() => { const n = {}; ROWS.forEach(r => { if (r.promo && (S.sport === 'all' || r.sport === S.sport)) r.promo.forEach(t => { n[t] = (n[t] || 0) + 1; }); });
          return `<div class="sc-grp"><span class="sc-l">Study</span>${chip('promok', 'all', 'All', S.promok === 'all')}${Object.keys(PROMO).map(t => chip('promok', t, `${esc(PROMO[t].t)} · ${n[t] || 0}`, S.promok === t)).join('')}</div>`; })() : ''}
        ${S.pinmv ? (() => { const n = {up: 0, odds: 0, both: 0, rung: 0}; ROWS.forEach(r => { if ((S.sport === 'all' || r.sport === S.sport) && (S.alts || r.main)){ if (r.pin) n[pinK(r)]++; if (r.pinr) n.rung++; } });
          return `<div class="sc-grp"><span class="sc-l">Pinnacle</span>${chip('pink', 'all', 'All', S.pink === 'all')}${[['up', 'Line up'], ['odds', 'Odds down'], ['both', 'Both'], ['rung', 'Higher rung']].map(([k, l]) => chip('pink', k, `${l} · ${n[k]}`, S.pink === k)).join('')}</div>`; })() : ''}
        ${S.consmv ? (() => { const n = {up: 0, odds: 0, both: 0}; ROWS.forEach(r => { if (r.cons && (S.sport === 'all' || r.sport === S.sport) && (S.alts || r.main)) n[consK(r)]++; });
          return `<div class="sc-grp"><span class="sc-l">Move</span>${chip('consk', 'all', 'All', S.consk === 'all')}${[['up', 'Line up'], ['odds', 'Odds down'], ['both', 'Both']].map(([k, l]) => chip('consk', k, `${l} · ${n[k]}`, S.consk === k)).join('')}</div>`; })() : ''}
        <div class="sc-grp sc-in"><select id="sc-stat" aria-label="Stat"><option value="all">Every stat</option>${stats.map(s => `<option value="${s}"${S.stat === s ? ' selected' : ''}>${esc(STAT[s] || s)}</option>`).join('')}</select>
          <input id="sc-q" type="search" placeholder="Player, team or game" value="${esc(S.q)}" aria-label="Search">
          <select id="sc-sort" aria-label="Sort"><option value="edge"${S.sort === 'edge' ? ' selected' : ''}>Best edge</option><option value="gap"${S.sort === 'gap' ? ' selected' : ''}>Biggest gap</option><option value="start"${S.sort === 'start' ? ' selected' : ''}>Starting soonest</option><option value="price"${S.sort === 'price' ? ' selected' : ''}>Biggest payout</option></select>
          <button class="sc-reset" id="sc-reset">Reset</button></div></div>
      ${S.promo ? `<p class="sc-promo"><b>★ Study picks</b>${S.promok !== 'all' && PROMO[S.promok] ? ` · <b>${esc(PROMO[S.promok].t)}</b>: ${esc(PROMO[S.promok].tip)}` : ': slices that held up in both halves of the Nov 11 studies, none proven. Pick one above; hover a ★ tag for its record.'} No edge floor. Your own mix: combine the chips, e.g. Consensus moved → Odds down + Soft matchup.</p>` : ''}
      ${S.sogr ? `<p class="sc-promo"><b>NHL shots rule</b>: one shots line per player at Hard Rock / Novig, the one the Profit page grades. Chance = the other books’ no-vig price at that line (2+ books), recalibrated, moved 29% of the way to our shots model; edge at the book’s price, 5–60%. No edge floor or price filter here. Experimental, not proven: unseen test Nov 16 – Dec 8 +35% on 55 (both halves up), but the same picks without our model did as well, so the gain so far is the book’s price vs the other books.</p>` : ''}
      ${S.bkt ? `<p class="sc-promo"><b>NBA bucket list</b> (+601 and up): ${SC_BKT.map(x => `${x[3]} ${x[2]}`).join(' · ')}. A row shows when one of your books’ price on that line lands in the listed range for his archetype (Kalshi with the fee); the row shows that price. No edge floor or price filter here. A reader’s list read off our Winning odds ranges (Profit page › Breakdowns): picked after the fact, not a tested rule; each tag’s tooltip has the range’s record now.</p>` : ''}
      ${SC_MIXK && S.mxs ? `<p class="sc-promo"><b>Kalshi mixes</b>: only NBA points / rebounds / assists / threes lines whose Kalshi rung (spread 5¢ or less) fits a mix you picked, shown at Kalshi with no edge floor or 60% cap. A mix = two criteria from the Profit page’s NBA over criteria study (Kalshi, ${esc((SC_MIXK.dates || []).map(fmtD).join(' - '))}); its record since the study is in each row’s tag. Most winning mixes have not held up since, so treat them as leads, not rules.</p>` : ''}
      ${S.thr ? `<p class="sc-promo"><b>NBA threes rule</b>: one Kalshi threes rung per player, the one the Profit page grades. Chance = Kalshi’s mid moved three-quarters of the way to our threes model; edge at Kalshi’s ask with the fee, 5–60%. Hard Rock / Novig at the same number show their edge on the same chance in the tag’s tooltip. No edge floor or price filter here. Experimental, not proven: its record is on the Profit page (Breakdowns › NBA threes).</p>` : ''}
      ${S.ddt ? `<p class="sc-promo"><b>NBA ${S.ddt === 'dd' ? 'double' : 'triple'}-doubles</b>: every Yes at ${S.books === 'mine' ? 'your books' : 'every book'}, any edge. Each row shows his own record (last 10 · this season) and how that price range has done: ${Object.keys(DDB).filter(b => b !== 'all').map(b => `${DDB[b].t} ${ddRec(S.ddt, b)}`).join('; ')}. No range or form filter has beaten the price on both your books and Kalshi; the longshot ranges lose the most, so treat these as fun bets, not edges.</p>` : ''}
      ${S.ls && LSK[S.lsk] ? (() => { const a = LSALL[S.ls];
        return `<p class="sc-promo"><b>NBA longshots +${S.ls} · ${esc(LSK[S.lsk].t)}</b>: ${esc(lsRec(S.ls, S.lsk))}. Every +${S.ls} over at Novig / Kalshi: ${sgn(a[3])} (${a[1].toLocaleString()} won of ${a[0].toLocaleString()}). Green = up both before and after Nov 9, but picked after looking at the results${S.ls === 350 ? '; at +350 such picks did no better than every +350 bet on later games' : '; at +800 such picks made −1% on Nov 9–15 vs −26% for every +800 bet, but the five best-looking lost 43%'}. Not proven.</p>`; })() : ''}
      ${S.sl ? `<p class="sc-promo"><b>NBA shortlist</b>: every NBA longshot (+350 and longer at Novig / Kalshi meeting any of the tested combinations) and every ★ study pick, each checked against tonight’s Matchups sheet (the NBA page): <b>good</b> = his stat’s cell is light green or better and the D rating is above −1; <b>tough</b> = a red cell or a D rating of −1 or lower. Grouped by list (or by matchup); tap a section to fold it. Inside, sorted by the cell, then how many signals agree, then edge. A sorting of lists that are each unproven (the model already uses the matchups), not a tested rule. <span class="sc-slb"><span class="sc-l">Group</span>${chip('slg', 'list', 'Lists', S.slg !== 'tier')}${chip('slg', 'tier', 'Matchup', S.slg === 'tier')}<button class="sc-chip on" id="sc-copy">Copy list</button>${navigator.share ? '<button class="sc-chip" id="sc-share">Share</button>' : ''}<span id="sc-cmsg" class="sc-cmsg" aria-live="polite"></span></span></p>` : ''}
      <p class="sc-count"><b>${V.length}</b> over price${V.length === 1 ? '' : 's'}${S.books === 'mine' ? ' at ' + esc(MY.join(', ')) : ' at every book'}${when ? ` · prices as of ${esc(when)}` : ''}</p><p class="sc-bkkey" aria-hidden="true"><span class="bk-n">Novig line</span><span class="bk-kn">Kalshi + Novig</span></p>
      <div class="sc-list">${(S.sl ? [...new Set(V.map(slKey))].map(k => { const R = V.filter(r => slKey(r) === k), h = slHead(k);
          return `<details class="sc-sec" data-slsec="${S.slg}-${k}"${SLC.has(`${S.slg}-${k}`) ? '' : ' open'}><summary class="sc-tier t${h.c}">${esc(h.t)} · ${R.length}${h.d ? ` <i class="sc-secd">${esc(h.d)}</i>` : ''}</summary>${R.map(row).join('')}</details>`; }).join('')
        : V.slice(0, SHOW).map(row).join('')) || `<p class="sc-empty">${S.sl ? 'No NBA longshots or study picks on the board right now.' : 'Nothing matches. Try a lower edge or All books.'}</p>`}</div>
      ${!S.sl && V.length > SHOW ? `<button class="sc-more" id="sc-more">Show ${Math.min(60, V.length - SHOW)} more</button>` : ''}`;
  }
  document.addEventListener('click', e => {
    const c = e.target.closest('.sc-chip[data-k]');
    if (c){ const k = c.dataset.k, v = c.dataset.v;
      if (k === 'ddt') S.ddt = v === 'x' ? (S.ddt ? '' : 'dd') : v; else if (k === 'ddh') S.ddh = !S.ddh; else if (k === 'ls') S.ls = v === 'x' ? (S.ls ? 0 : 350) : +v; else if (k === 'promo' || k === 'gap8' || k === 'thr' || k === 'sogr' || k === 'bkt' || k === 'tagged' || k === 'pinmv' || k === 'consmv' || k === 'due' || k === 'knee' || k === 'offm' || k === 'open' || k === 'path' || k === 'lad' || k === 'softm' || k === 'mub' || k === 'soon' || k === 'alts') S[k] = !S[k]; else if (k === 'edge') S.edge = +v; else S[k] = v;
      if (k === 'sport') S.stat = 'all';
      SHOW = 60; save(); render(); return; }
    if (e.target.id === 'sc-more'){ SHOW += 60; render(); return; }
    if (e.target.id === 'sc-copy' || e.target.id === 'sc-share'){ const txt = slText(view()), msg = m => { const el = document.getElementById('sc-cmsg'); if (el) el.textContent = m; };
      if (e.target.id === 'sc-share'){ navigator.share({title: 'NBA shortlist', text: txt}).catch(() => {}); return; }
      const fall = () => { const ta = document.createElement('textarea'); ta.value = txt; ta.setAttribute('readonly', ''); ta.style.position = 'fixed'; ta.style.top = '-1000px'; document.body.appendChild(ta); ta.select();
        let ok = false; try { ok = document.execCommand('copy'); } catch (x) {} ta.remove(); msg(ok ? 'Copied' : 'Copy failed: use Share'); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(txt).then(() => msg('Copied'), fall); else fall();
      return; }
    if (e.target.closest('[data-qpm]')){ QPM = !QPM; render(); return; }
    const qp = e.target.closest('[data-qp]'); if (qp){ const f = pick(QP[+qp.dataset.qp].f); S = same(f) ? {...DEF} : {...S, ...f}; SHOW = 60; save(); render(); return; }
    const pa = e.target.closest('.sc-pa'); if (pa){ S = {...S, ...pick(PRE[+pa.dataset.i].f)}; SHOW = 60; save(); render(); return; }
    const px = e.target.closest('.sc-px2'); if (px){ PRE.splice(+px.dataset.i, 1); savePre(); render(); return; }
    if (e.target.id === 'sc-pnew'){ NAMING = true; render(); const i = document.getElementById('sc-pn'); if (i){ i.focus(); i.select(); } return; }
    if (e.target.id === 'sc-pc'){ NAMING = false; render(); return; }
    if (e.target.id === 'sc-ps'){ savePreset(); return; }
    if (e.target.id === 'sc-reset'){ S = {...DEF}; SHOW = 60; save(); render(); }
  });
  function savePreset(){
    const i = document.getElementById('sc-pn'), n = ((i && i.value) || '').trim() || suggest();
    const j = PRE.findIndex(f => f.n === n);                                  // same name: replaces it
    if (j >= 0) PRE[j] = {n, f: pick(S)}; else PRE.push({n, f: pick(S)});
    if (PRE.length > 12) PRE = PRE.slice(-12);
    NAMING = false; savePre(); render(); }
  document.addEventListener('keydown', e => { if (e.target.id !== 'sc-pn') return;
    if (e.key === 'Enter'){ e.preventDefault(); savePreset(); } else if (e.key === 'Escape'){ NAMING = false; render(); } });
  const mxRender = () => { const l = document.querySelector('.scmxd[open] .scmxl'), t = l ? l.scrollTop : 0; render(); const l2 = document.querySelector('.scmxd[open] .scmxl'); if (l2) l2.scrollTop = t; };
  document.addEventListener('change', e => { const c = e.target.closest('[data-smxk]'); if (!c) return;
    const f = c.dataset.smxm === 's' ? 'mxs' : 'mxh', P = scMxSet(S[f]); if (c.checked) P.add(c.dataset.smxk); else P.delete(c.dataset.smxk);
    S[f] = [...P].join('\n'); SHOW = 60; save(); mxRender(); });
  document.addEventListener('click', e => { const q = e.target.closest('[data-smxq]'); if (!q || !SC_MIXK) return; const k = q.dataset.smxq;
    const L = k === 'none' || k === 'snone' ? [] : SC_MIXK.mixes.filter(m => k === 'lose' ? scMixSt(m) === 'lose' : k === 'avoid' ? m.src === 'worst' : k === 'fade' ? m.src !== 'worst' && scMixSt(m) === 'lose' : k === 'up' ? m.src !== 'worst' && scMixSt(m) === 'win' : false).map(scMixKey);
    S[k === 'up' || k === 'snone' ? 'mxs' : 'mxh'] = L.join('\n'); SHOW = 60; save(); mxRender(); });
  document.addEventListener('toggle', e => { const d = e.target; if (!(d.classList && d.classList.contains('scmxd'))) return;
    if (d.open){ MXO = d.dataset.smxm; document.querySelectorAll('.scmxd[open]').forEach(x => { if (x !== d) x.open = false; }); } else if (MXO === d.dataset.smxm) MXO = ''; }, true);
  document.addEventListener('click', e => { if (!MXO || e.target.closest('.scmxd')) return; document.querySelectorAll('.scmxd[open]').forEach(x => { x.open = false; }); MXO = ''; });
  document.addEventListener('change', e => {
    if (e.target.id === 'sc-stat'){ S.stat = e.target.value; save(); render(); }
    if (e.target.id === 'sc-sort'){ S.sort = e.target.value; save(); render(); }
  });
  let qt = null;
  document.addEventListener('input', e => { if (e.target.id !== 'sc-q') return; clearTimeout(qt);
    qt = setTimeout(() => { S.q = e.target.value; save(); const pos = e.target.selectionStart; render();
      const i = document.getElementById('sc-q'); if (i){ i.focus(); i.setSelectionRange(pos, pos); } }, 250); });
  window.render = render;                                                     // slip.js redraws the + buttons through this
  load();
  setInterval(load, 5 * 60e3);                                                // prices refresh every ~15 min in the cloud
})();
