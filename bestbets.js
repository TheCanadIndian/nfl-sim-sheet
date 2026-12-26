/* Best bets on the home page (owner 2026-11-30: 'Can i get an overall best bets list on the home page').
   Reads markets/bestbets.json (profit.py best_bets, every markets run ~15 min): today's open picks from the rules whose overs / YES
   bets at Hard Rock / Novig / Kalshi are 100+ graded, up 5%+ and up in both halves of their bet days. Display only. */
(function(){
  const root = document.getElementById('bestbets');
  if (!root) return;
  const SP = {nfl: 'NFL', nba: 'NBA', nhl: 'NHL', mlb: 'MLB'};
  const TOP = 10;
  let D = null, ui = {sp: 'all', sort: 'best', all: false};
  try { Object.assign(ui, JSON.parse(localStorage.getItem('home-bb') || '{}'), {all: false}); } catch (e) {}
  const save = () => { try { localStorage.setItem('home-bb', JSON.stringify({sp: ui.sp, sort: ui.sort})); } catch (e) {} };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const am = o => o == null ? '' : (o > 0 ? '+' : '') + o;
  const pct = (v, d) => v == null ? '' : (v * 100).toFixed(d == null ? 0 : d) + '%';
  const sgn = v => v == null ? '' : (v >= 0 ? '+' : '−') + Math.abs(Math.round(v * 100)) + '%';
  const when = t => { const d = new Date(t); if (isNaN(d)) return '';
    const s = d.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
    const today = new Date(); return d.toDateString() === today.toDateString() ? s : d.toLocaleDateString([], {weekday: 'short'}) + ' ' + s; };
  const rh = h => h == null ? '' : `<i class="bbrh" title="Kalshi ladder: ${h === 0 ? 'the rung priced nearest 50¢' : Math.abs(h) + ' rung' + (Math.abs(h) > 1 ? 's' : '') + (h > 0 ? ' above' : ' below') + ' the 50/50 rung'}">${h === 0 ? '50/50' : '50/50 ' + (h > 0 ? '+' : '−') + Math.abs(h)}</i>`;
  const RULE = {};
  function ruleChip(c){
    const r = RULE[c]; if (!r) return '';
    const tip = `${c}\nOvers / YES at your books: won ${r.won} of ${r.n} vs ${r.priced} priced, ${sgn(r.roi)}` +
      `${r.moe != null ? ' (±' + Math.round(r.moe * 100) + '% day-clustered' + (r.z != null ? ', z ' + r.z : '') + ')' : ''}\nEarlier / later half of its bet days: ${sgn(r.h1)} / ${sgn(r.h2)} · since ${r.since}`;
    return `<span class="bbr" title="${esc(tip)}">${esc(r.short)} <b>${sgn(r.roi)}</b> <em>on ${r.n}</em></span>`;
  }
  function leg(x){
    if (x.p == null || x.o == null) return null;
    const px = {}; (x.offers || [[x.bk, x.o]]).forEach(o => { px[o[0]] = o[1]; });
    return {id: `bb|${x.sport}|${x.g}|${x.n}|${x.lab}`, sport: x.sport, g: x.g, glab: x.gl || '', lab: `${x.n} ${x.lab}`, p: x.p, side: 'over',
      stat: x.k, line: x.l, book: x.bk, o: x.o, px};
  }
  function row(x, i){
    const L = window.SLIP ? leg(x) : null;
    const price = `<b class="bbo">${am(x.o)}</b><span class="bbk">${esc(x.bk)}</span>`;
    const ptip = [x.bk === 'Kalshi' && x.ya != null ? `Kalshi ask ${Math.round(x.ya * 100)}¢ (+7% fee in the odds)` : '',
      x.f ? 'Flagged ' + when(x.f) + ', still flagged at this price' : '',
      x.offers ? 'Also: ' + x.offers.filter(o => o[0] !== x.bk).map(o => `${o[0]} ${am(o[1])}`).join(', ') : ''].filter(Boolean).join('\n');
    const ch = x.p != null ? `<span class="bbc">${pct(x.p, x.p < .1 ? 1 : 0)}${x.e != null ? ` · <span class="${x.e >= 0 ? 'up' : 'dn'}">${sgn(x.e)} edge</span>` : ''}</span>` : '';
    return `<li class="bbi">
      <span class="bbn">${i + 1}</span>
      <div class="bbm"><div class="bbt"><b>${esc(x.n)}</b> <span class="bbl">${esc(x.lab)}</span>${rh(x.h)}</div>
        <div class="bbg">${SP[x.sport] || x.sport.toUpperCase()} · ${esc(x.gl || '')}${x.start ? ' · ' + when(x.start) : ''}</div>
        <div class="bbrs">${x.r.map(ruleChip).join('')}</div></div>
      <div class="bbp" title="${esc(ptip)}">${price}${ch}</div>
      <div class="bba">${L ? SLIP.btn(L) : ''}</div></li>`;
  }
  function text(xs){
    return xs.map((x, i) => `${i + 1}. ${x.n} ${x.lab} ${am(x.o)} ${x.bk}${x.e != null ? ' (edge ' + sgn(x.e) + ')' : ''} · ${SP[x.sport]} ${x.gl || ''}${x.start ? ' ' + when(x.start) : ''} · ${x.r.map(c => RULE[c] ? RULE[c].short : c).join(', ')}`).join('\n');
  }
  function draw(){
    if (!D){ root.innerHTML = '<p class="lead">Loading best bets…</p>'; return; }
    const now = Date.now();
    const open = (D.picks || []).filter(x => !x.start || new Date(x.start).getTime() > now);
    const cnt = {}; open.forEach(x => { cnt[x.sport] = (cnt[x.sport] || 0) + 1; });
    if (ui.sp !== 'all' && !cnt[ui.sp]) ui.sp = 'all';
    let xs = open.filter(x => ui.sp === 'all' || x.sport === ui.sp);
    if (ui.sort === 'soon') xs = xs.slice().sort((a, b) => new Date(a.start || 0) - new Date(b.start || 0));
    const shown = ui.all ? xs : xs.slice(0, TOP);
    const age = D.t ? Math.round((now - new Date(D.t).getTime()) / 60000) : null;
    const chip = (k, lab, n) => `<button type="button" data-bbsp="${k}" aria-pressed="${ui.sp === k}">${lab}${n != null ? ` <small>${n}</small>` : ''}</button>`;
    const rules = (D.rules || []);
    const how = `<details class="bbhow"><summary>How this list is picked</summary>
      <p>A rule joins the list while its overs / YES bets at your books (Hard Rock, Novig, Kalshi) have <b>${D.bar.n}+ graded bets, are up ${Math.round(D.bar.roi * 100)}%+, are up in both halves of its bet days and sit ${D.bar.z || 2}+ standard errors above break-even</b> (each day’s bets counted as one cluster, since they win and lose together; with ~100 rules tracked, less than that is luck-level); it drops off by itself when its record turns. Each row is that rule’s own pick right now: Kalshi rules re-run on the latest quotes at the price a $10 order fills at (fee in), tag rules only while they still flag the bet, at the price they see now. Ordered by each rule’s best pick in turn, strongest record first (so one busy rule can’t fill the top), then each rule’s next best. Records are on the Profit page’s Every tracked rule table (theirs count every book; these count your books only). Picked after the fact and small: every rule here is experimental, not proven.</p>
      ${rules.length ? `<table class="bbtab"><thead><tr><th>Rule</th><th>Return</th><th>Won / priced</th><th>Halves</th></tr></thead><tbody>${rules.map(r => `<tr><td><b>${SP[r.sport]}</b> ${esc(r.cat.replace(/^(NBA|NFL|NHL|MLB) /, '').replace(/ \(experimental\)/g, ''))}</td><td class="${r.roi >= 0 ? 'up' : 'dn'}">${sgn(r.roi)}${r.moe != null ? ` <small>±${Math.round(r.moe * 100)}</small>` : ''} <small>on ${r.n}</small></td><td>${r.won} / ${r.priced}</td><td>${sgn(r.h1)} / ${sgn(r.h2)}</td></tr>`).join('')}</tbody></table>` : ''}
      <p><a href="profit.html">Profit page →</a> · <a href="screener.html">Screener →</a></p></details>`;
    if (!open.length){
      root.innerHTML = `<p class="lead">No open picks right now from ${rules.length ? 'the ' + rules.length + ' rules on the list' : 'any rule'} (games started or nothing flagged yet). It refreshes about every 15 minutes.</p>${how}`;
      return;
    }
    root.innerHTML = `<div class="bbbar"><div class="seg">${chip('all', 'All', open.length)}${Object.keys(SP).filter(k => cnt[k]).map(k => chip(k, SP[k], cnt[k])).join('')}</div>
        <div class="seg">${['best', 'soon'].map(k => `<button type="button" data-bbsort="${k}" aria-pressed="${ui.sort === k}">${k === 'best' ? 'Best record' : 'Soonest'}</button>`).join('')}</div></div>
      <ol class="bbs">${shown.map(row).join('')}</ol>
      <div class="bbft">${xs.length > TOP ? `<button type="button" class="bbmore" data-bball>${ui.all ? 'Show top ' + TOP : 'Show all ' + xs.length}</button>` : ''}
        <button type="button" class="bbmore" data-bbcopy>Copy list</button>
        ${window.SLIP && shown.filter(leg).length > 1 ? SLIP.allBtn(shown.map(leg).filter(Boolean), `+ Add these ${shown.filter(leg).length} to my parlay`) : ''}
        <span class="bbage">${age != null ? 'Updated ' + (age < 1 ? 'just now' : age + ' min ago') : ''}</span></div>
      ${how}`;
    root._xs = xs;
  }
  root.addEventListener('click', e => {
    const s = e.target.closest('[data-bbsp]'); if (s){ ui.sp = s.dataset.bbsp; ui.all = false; save(); draw(); return; }
    const o = e.target.closest('[data-bbsort]'); if (o){ ui.sort = o.dataset.bbsort; save(); draw(); return; }
    if (e.target.closest('[data-bball]')){ ui.all = !ui.all; draw(); return; }
    const c = e.target.closest('[data-bbcopy]');
    if (c){ const t = text(root._xs || []); const done = () => { c.textContent = 'Copied ✓'; setTimeout(() => { c.textContent = 'Copy list'; }, 2500); };
      try { navigator.clipboard.writeText(t).then(done, done); } catch (err) { done(); } }
  });
  function load(){
    fetch('markets/bestbets.json?x=' + Math.floor(Date.now() / 60000), {cache: 'no-store'}).then(r => r.ok ? r.json() : null).then(d => {
      if (!d) return; D = d; (d.rules || []).forEach(r => { RULE[r.cat] = r; }); draw();
    }).catch(() => { if (!D) root.innerHTML = '<p class="lead">Best bets didn’t load. Try again in a minute.</p>'; });
  }
  window.render = (function(prev){ return function(){ try { prev && prev(); } catch (e) {} draw(); }; })(window.render);
  draw(); load(); setInterval(load, 5 * 60 * 1000);
})();
