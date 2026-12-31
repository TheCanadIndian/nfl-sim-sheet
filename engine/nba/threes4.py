"""NBA nights with 4+ made threes: shot maps + 'is it the defense?' (owner 2026-12-14: 'all the people that have shot and made at
least 4 threes or more in a night ... what their make vs miss map and the where they shoot vs where it is allowed looks like' ->
'Can we predict why these players are shooting more is it because its allowed?' -> 'Add it to the website'). Display only, nothing
tracked: research/nba_4threes_maps.py + nba_3pa_allowed.py made live.

  maps      this season's regular season (nba.db `shots`, shotmap.py's grid / smoothing / pseudo-counts). A '4+ night' = a player-game
            with 4+ made threes in the box score; compared with the SAME players' other nights (played, under 4):
            mm = FG% per 3-ft cell over the league's there (shotmap._frel), sh = share of attempts over the league's (_rel), al = the
            opponents' defense that night: the share of attempts it allows per cell over the league's, its season LEAVING OUT that game
            (300 pseudo-shots), averaged over the nights. Zones as the shot map + the threes split corner L / R, wing L / R, top.
  defense   box scores: a player's 3PA ~ his 3PA a minute so far x minutes (actual, and his last-10 average = known before tip) x
            (opponent's threes allowed a game so far / the league's)^b x (books' total / 225)^c, Poisson, fit on the two seasons before
            this one, judged on this one (deviance by half); 3P% allowed on makes given attempts; the 4+ nights' pregame numbers.
-> markets/threes4_nba.json (a live-branch file, publish.LIVE_JSON) + nba/projections/threes.html (site.py adds the nav: nba/threes.html).
Rebuilt only when the season's count of final games changes (or VERSION does); the page itself every run.
"""
import datetime as dt
import json
import os
import sqlite3

import numpy as np
import pandas as pd

import shotmap as SM

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 2
MIN_MADE = 4


def _spot3(x, y):
    c = y <= SM.RIM_Y + 8.95
    return np.where(c, np.where(x < 25, "cL", "cR"), np.where(np.abs(x - 25) <= 8, "top", np.where(x < 25, "wL", "wR")))


def _pc(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v) * 100, 1)


def _zstats(s):
    t = s[s.three == 1]
    z = {k: [_pc((s.zone == k).mean()) if len(s) else 0, _pc(s[s.zone == k].made.mean()) if (s.zone == k).any() else None] for k in SM.ZONES}
    s3 = {k: [_pc((t.spot == k).mean()) if len(t) else 0, _pc(t[t.spot == k].made.mean()) if (t.spot == k).any() else None]
          for k in ("cL", "wL", "top", "wR", "cR")}
    return dict(p3=_pc(t.made.mean()) if len(t) else None, sh3=_pc(len(t) / max(len(s), 1)), z=z, s3=s3)


def maps(con, season):
    s = pd.read_sql(f"""SELECT s.game_id, s.team, s.player_id, s.x, s.y, s.made, s.three, g.date, g.home, g.away FROM shots s
                        JOIN games g USING(game_id) WHERE g.season = {int(season)} AND g.game_type = 2 AND s.y <= 40""", con)
    bx = pd.read_sql(f"""SELECT p.game_id, p.team, p.player_id, p.name, p.min, p.fg3m, p.fg3a, g.date, g.home, g.away FROM players p
                         JOIN games g USING(game_id) WHERE g.season = {int(season)} AND g.game_type = 2 AND COALESCE(p.dnp, 0) = 0 AND p.min > 0""", con)
    if s.empty or bx.empty:
        return None
    s["opp"] = np.where(s.team == s.home, s.away, s.home)
    bx["opp"] = np.where(bx.team == bx.home, bx.away, bx.home)
    s["zone"] = SM.zone_of(s.x.values, s.y.values, s.three.values)
    s["spot"] = _spot3(s.x.values, s.y.values)
    lg, lgfg, mask = SM._base(s)
    # each defense's allowed attempts per game: grid, attempts, threes, corner threes, made threes -> season minus that game
    per = {}
    for (t, g), a in s.groupby(["opp", "game_id"]):
        per[(t, g)] = (SM._grid(a), len(a), int((a.three == 1).sum()), int((a.zone == "c3").sum()), int(a[a.three == 1].made.sum()))
    tot = {}
    for (t, g), v in per.items():
        T = tot.setdefault(t, [np.zeros_like(lg), 0, 0, 0, 0])
        T[0] = T[0] + v[0]
        for i in range(1, 5):
            T[i] += v[i]
    empty = (0, 0, 0, 0, 0)

    def allowed(b):
        acc, n, a3, c3, p3 = np.zeros_like(lg), 0, 0.0, 0.0, 0.0
        for g, t in zip(b.game_id, b.opp):
            if t not in tot:
                continue
            T, v = tot[t], per.get((t, g), empty)
            N, A3 = T[1] - v[1], T[2] - v[2]
            if N <= 0 or A3 <= 0:
                continue
            acc += (T[0] - (v[0] if isinstance(v[0], np.ndarray) else 0) + SM.A * lg) / (N + SM.A)
            a3 += A3 / N; c3 += (T[3] - v[3]) / N; p3 += (T[4] - v[4]) / A3; n += 1
        if not n:
            return None, None
        d = acc / n / np.where(lg > 0, lg, 1)
        grid = [[None if mask[i, j] else int(round(d[i, j] * 100)) for j in range(SM.COLS)] for i in range(SM.ROWS)]
        return SM._enc(grid), dict(a3=_pc(a3 / n), c3=_pc(c3 / n), p3=_pc(p3 / n))

    hot = bx[bx.fg3m >= MIN_MADE]
    oth = bx[bx.player_id.isin(set(hot.player_id)) & (bx.fg3m < MIN_MADE)]
    s["k"] = list(zip(s.game_id, s.player_id))
    kh, ko = set(zip(hot.game_id, hot.player_id)), set(zip(oth.game_id, oth.player_id))
    sH, sO = s[s.k.isin(kh)], s[s.k.isin(ko)]

    def grp(b, x):
        al, ad = allowed(b)
        return dict(g=int(len(b)), a3=round(float(b.fg3a.mean()), 1), m3=round(float(b.fg3m.mean()), 1), mn=round(float(b["min"].mean()), 1),
                    st=_zstats(x), mm=SM._enc(SM._frel(x, lgfg, mask)), sh=SM._enc(SM._rel(x, lg, mask)), al=al, ad=ad)

    out = dict(first=str(bx.date.min()), last=str(bx.date.max()), games=int(bx.game_id.nunique()), nights=int(len(hot)),
               players=int(hot.player_id.nunique()), lg=dict(st=_zstats(s), d=SM._enc([[None if mask[i, j] else int(round(lg[i, j] * 1e4))
                                                                                     for j in range(SM.COLS)] for i in range(SM.ROWS)])),
               all=dict(H=grp(hot, sH), O=grp(oth, sO)), p=[])
    nm = bx.sort_values("date").groupby("player_id").agg(n=("name", "last"), t=("team", "last"))
    sHg, sOg, oG = dict(list(sH.groupby("player_id"))), dict(list(sO.groupby("player_id"))), dict(list(oth.groupby("player_id")))
    for pid, h in hot.groupby("player_id"):
        o = oG.get(pid, oth.iloc[:0])
        xh, xo = sHg.get(pid, sH.iloc[:0]), sOg.get(pid, sO.iloc[:0])
        out["p"].append(dict(id=int(pid), n=nm.at[pid, "n"], t=nm.at[pid, "t"], k=int(len(h)), H=grp(h, xh), O=grp(o, xo) if len(o) else None,
                             dots=SM._pack(xh.sort_values(["date", "game_id"])),
                             nights=[[str(r.date), r.opp, int(r.fg3m), int(r.fg3a)] for r in h.sort_values("date").itertuples()]))
    out["p"].sort(key=lambda p: (-p["k"], p["n"]))
    return out


# ------------------------------------------------------------------ is it the defense? (box scores)

def volume(con, season):
    """What adds the volume on 4+ nights (owner 2026-12-14; research/nba_4threes_volume.py): his threes a game =
    minutes x team pace x team threes per possession x his share of the team's threes while on the floor (log parts),
    game context, and the selection check (each player's own attempts night by night at his season 3P%)."""
    from scipy.stats import binom
    p = pd.read_sql(f"""SELECT p.game_id, p.team, p.player_id, p.starter, p.min, p.fga, p.fg3m, p.fg3a, p.fta, p.oreb, p.tov,
                               g.date, g.home, g.home_score, g.away_score FROM players p JOIN games g USING(game_id)
                        WHERE g.season = {int(season)} AND g.game_type = 2 AND g.state = 'FINAL'""", con)
    if p.empty:
        return None
    for c in ["starter", "min", "fga", "fg3m", "fg3a", "fta", "oreb", "tov"]:
        p[c] = pd.to_numeric(p[c], errors="coerce").fillna(0)
    t = p.groupby(["game_id", "team"])[["min", "fga", "fg3a", "fta", "oreb", "tov"]].sum().add_prefix("t_").reset_index()
    t["t_poss"] = t.t_fga - t.t_oreb + t.t_tov + .44 * t.t_fta
    p = p.merge(t, on=["game_id", "team"])
    p["margin"] = np.where(p.team == p.home, p.home_score - p.away_score, p.away_score - p.home_score)
    p["ot"] = (p.t_min > 245).astype(int)
    # a regular out: 24+ min a game over the team's previous 10 games (on the floor in 3+), not on the floor tonight
    on = p[p["min"] > 0]
    out = {}
    for team, d in p[["team", "game_id", "date"]].drop_duplicates().sort_values("date").groupby("team"):
        ids = list(d.game_id); pt = on[on.team == team]
        for i, gid in enumerate(ids):
            prev = ids[max(0, i - 10):i]
            if len(prev) < 3:
                continue
            m = pt[pt.game_id.isin(prev)].groupby("player_id")["min"].agg(["sum", "count"])
            regs = set(m.index[(m["sum"] / len(prev) >= 24) & (m["count"] >= 3)])
            out[(gid, team)] = len(regs - set(pt[pt.game_id == gid].player_id))
    pl = on.copy()
    pl["ro"] = [out.get(k) for k in zip(pl.game_id, pl.team)]
    pl = pl[pl.player_id.isin(set(pl[pl.fg3m >= MIN_MADE].player_id))]
    H, O = pl[pl.fg3m >= MIN_MADE], pl[pl.fg3m < MIN_MADE]
    if len(H) < 30 or len(O) < 30:
        return None

    def comp(d):
        m, a, tm = d["min"].sum(), d.fg3a.sum(), d.t_min.sum()
        ro = d.ro.dropna()
        return dict(a3=a / len(d), mn=m / len(d), pace=d.t_poss.sum() / tm * 240, tr=d.t_fg3a.sum() / d.t_poss.sum(),
                    sh=(a / m) / (d.t_fg3a.sum() / tm), us=(d.fga.sum() / m) / (d.t_fga.sum() / tm),
                    ts=(a / d.fga.sum()) / (d.t_fg3a.sum() / d.t_fga.sum()), fs=a / d.fga.sum(),
                    st=(d.starter > 0).mean(), smn=d[d.starter > 0]["min"].mean(), bmn=d[d.starter == 0]["min"].mean(),
                    ot=d.ot.mean(), won=(d.margin > 0).mean(), ro=(ro > 0).mean() if len(ro) else None)
    h, o = comp(H), comp(O)
    lt = np.log(h["a3"] / o["a3"])
    parts = {k: float(np.log(h[k] / o[k])) for k in ("mn", "pace", "tr", "sh")}
    parts.update(us=float(np.log(h["us"] / o["us"])), ts=float(np.log(h["ts"] / o["ts"])))
    en = ea = 0.
    for _, d in pl.groupby("player_id"):
        att = d.fg3a.values.astype(int)
        w4 = binom.sf(MIN_MADE - 1, att, d.fg3m.sum() / max(1, d.fg3a.sum()))
        en += w4.sum(); ea += (w4 * att).sum()
    r = lambda v, k=3: None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), k)
    return dict(h={k: r(v) for k, v in h.items()}, o={k: r(v) for k, v in o.items()}, lt=r(lt), parts={k: r(v) for k, v in parts.items()},
                sel=dict(n=round(en), a3=r(ea / en, 2) if en else None, act=len(H)))


def _glm(y, A, off, fam="poisson", n=None):
    """IRLS for a Poisson (log link) or binomial (logit, n trials) GLM with an offset -> (coefficients, standard errors)."""
    y, off = np.asarray(y, float), np.asarray(off, float)
    b = np.zeros(A.shape[1])
    for _ in range(50):
        eta = off + A @ b
        if fam == "poisson":
            mu = np.exp(eta); W = mu; z = eta - off + (y - mu) / mu
        else:
            pr = 1 / (1 + np.exp(-eta)); W = n * pr * (1 - pr); z = eta - off + (y - n * pr) / np.where(W > 0, W, 1)
        H = A.T @ (A * W[:, None]); nb = np.linalg.solve(H, A.T @ (W * z))
        done = np.max(np.abs(nb - b)) < 1e-9
        b = nb
        if done:
            break
    return b, np.sqrt(np.diag(np.linalg.inv(H)))


def _dev(y, mu):
    y, mu = np.asarray(y, float), np.asarray(mu, float)
    return 2 * np.sum(np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0) - (y - mu))


def defense(con, season):
    fit_s = (season - 2, season - 1)
    p = pd.read_sql(f"""SELECT p.game_id, p.team, p.player_id, p.min, p.fg3a, p.fg3m, g.season, g.date, g.home, g.away, g.total
                        FROM players p JOIN games g USING(game_id) WHERE g.game_type = 2 AND g.season IN ({fit_s[0]}, {fit_s[1]}, {int(season)})
                        AND COALESCE(p.dnp, 0) = 0 AND p.min > 0""", con)
    if p.empty:
        return None
    p["opp"] = np.where(p.team == p.home, p.away, p.home)
    p = p.sort_values(["date", "game_id"]).reset_index(drop=True)
    lg = p.groupby(["season", "date"]).agg(a=("fg3a", "sum"), m=("fg3m", "sum"), mn=("min", "sum")).groupby(level=0).cumsum()
    lg = lg.groupby(level=0).shift(1)
    tg = p.groupby(["season", "date"]).game_id.nunique().groupby(level=0).cumsum().groupby(level=0).shift(1) * 2
    lg["apg"] = lg.a / tg; lg["pct"] = lg.m / lg.a; lg["apm"] = lg.a / lg.mn
    p = p.join(lg[["apg", "pct", "apm"]], on=["season", "date"])
    g = p.groupby(["season", "player_id"])
    p["c_a"] = g.fg3a.cumsum() - p.fg3a; p["c_m"] = g.fg3m.cumsum() - p.fg3m; p["c_mn"] = g["min"].cumsum() - p["min"]; p["n_g"] = g.cumcount()
    p["min10"] = g["min"].transform(lambda x: x.shift(1).rolling(10, min_periods=1).mean())
    p["rate"] = (p.c_a + 150 * p.apm) / (p.c_mn + 150)
    tm = p.groupby(["season", "date", "game_id", "opp"]).agg(a=("fg3a", "sum"), m=("fg3m", "sum")).reset_index().sort_values(["date", "game_id"])
    d = tm.groupby(["season", "opp"])
    tm["d_a"] = d.a.cumsum() - tm.a; tm["d_m"] = d.m.cumsum() - tm.m; tm["d_n"] = d.cumcount()
    p = p.merge(tm[["game_id", "opp", "d_a", "d_m", "d_n"]], on=["game_id", "opp"], how="left")
    p["dfa"] = ((p.d_a + 5 * p.apg) / (p.d_n + 5)) / p.apg
    p["dfp"] = ((p.d_m + 300 * p.pct) / (p.d_a + 300)) / p.pct
    p["tot"] = p.total / 225
    p["own"] = (p.c_m + 300 * p.pct) / (p.c_a + 300)
    p = p[(p.n_g >= 5) & (p.d_n >= 5) & p.total.notna() & p.apg.notna() & (p.min10 > 0)].copy()
    fit, te = p[p.season.isin(fit_s)], p[p.season == season]
    if len(fit) < 10000 or len(te) < 500:
        return None
    X = lambda df: np.c_[np.ones(len(df)), np.log(df.dfa), np.log(df.tot)]
    off = lambda df: np.log(df.rate * df.min10)
    b, se = _glm(fit.fg3a, X(fit), off(fit))
    b0, _ = _glm(fit.fg3a, np.c_[np.ones(len(fit)), np.log(fit.tot)], off(fit))
    mu1 = np.exp(b0[0] + b0[1] * np.log(te.tot) + off(te))
    mu2 = np.exp(X(te) @ b + off(te))
    mid = te.date.sort_values().iloc[len(te) // 2]
    gain = [round(float((_dev(te.fg3a[m_], mu2[m_]) - _dev(te.fg3a[m_], mu1[m_])) / m_.sum() * 1000), 1) for m_ in (te.date < mid, te.date >= mid)]
    q = np.quantile(te.dfa, [.1, .9])
    w = p[p.fg3a > 0]; wf = w[w.season.isin(fit_s)]
    lo = lambda x: np.log(x / (1 - x))
    bp, sp = _glm(wf.fg3m, np.c_[np.ones(len(wf)), np.log(wf.dfp)], lo(wf.own), "binomial", wf.fg3a.to_numpy(float))
    te = te.assign(pre=mu2)
    hot = te.fg3m >= MIN_MADE
    h, o = te[hot], te[te.player_id.isin(set(te[hot].player_id)) & ~hot]
    gap = h.fg3a.mean() - o.fg3a.mean()
    return dict(fit=f"{fit_s[0] - 1}-{str(fit_s[1])[2:]}", n_fit=int(len(fit)), n_test=int(len(te)), b=round(float(b[1]), 2), se=round(float(se[1]), 2),
                h1=gain[0], h2=gain[1], lo=round(float((q[0] ** b[1] - 1) * 100), 1), hi=round(float((q[1] ** b[1] - 1) * 100), 1),
                pb=round(float(bp[1]), 2), pse=round(float(sp[1]), 2), n_h=int(len(h)), n_o=int(len(o)),
                h_act=round(float(h.fg3a.mean()), 1), o_act=round(float(o.fg3a.mean()), 1), h_pre=round(float(h.pre.mean()), 1), o_pre=round(float(o.pre.mean()), 1),
                h_mn=round(float(h["min"].mean()), 1), o_mn=round(float(o["min"].mean()), 1), h_m10=round(float(h.min10.mean()), 1), o_m10=round(float(o.min10.mean()), 1),
                h_dfa=round(float(h.dfa.mean()), 2), o_dfa=round(float(o.dfa.mean()), 2),
                seen=round(float((h.pre.mean() - o.pre.mean()) / gap * 100)) if gap > 0 else None)


# ------------------------------------------------------------------ page

TEMPLATE = r"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>NBA 4+ three nights · shot maps</title>
__FONTS__<style>
__CSS__
.t4-lead{max-width:76ch;margin:0}.t4-lead b{color:var(--ink)}
.t4-ctl{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center}
.t4-ctl select{background:var(--sunk);border:1px solid var(--faint);border-radius:8px;padding:7px 10px;min-width:260px;max-width:100%}
.t4-ctl label{display:inline-flex;gap:7px;align-items:center;font-size:13px;color:var(--muted)}.t4-ctl label[hidden]{display:none}
.t4-maps{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}
.t4-map h3{font-size:15px;margin:0 0 2px}.t4-map p{font-size:12.5px;color:var(--muted);margin:0 0 6px;min-height:2.6em}
.t4-box{position:relative}.t4-box svg{display:block;width:100%;height:auto;border-radius:6px}
.t4-court{stroke:rgba(255,255,255,.5);stroke-width:1;fill:none}.t4-court .hoop{stroke:#ffb347;stroke-width:1.5}
.t4-tip{position:absolute;pointer-events:none;background:var(--tip-bg);color:var(--tip-ink);border-radius:6px;padding:4px 8px;font-size:12.5px;white-space:nowrap;z-index:2}
.t4-key{display:flex;flex-wrap:wrap;gap:4px 16px;align-items:center;font-size:12.5px;color:var(--muted)}
.t4-key b{display:inline-block;width:110px;height:9px;border-radius:5px;vertical-align:-1px;box-shadow:inset 0 0 0 1px rgba(255,255,255,.12)}
.t4-tw{overflow-x:auto}.t4 table{border-collapse:collapse;width:100%;font-size:13px}
.t4 th,.t4 td{padding:6px 8px;border-bottom:1px solid var(--faint);text-align:right;white-space:nowrap}
.t4 th:first-child,.t4 td:first-child{text-align:left;white-space:normal;min-width:120px}.t4 thead th{color:var(--muted);font-weight:600}.t4 .grp th{border-bottom:0;padding-bottom:0}
.t4 td.up{color:var(--good)}.t4 td.dn{color:var(--bad)}.t4 tr.sub td{color:var(--muted);font-size:12.5px}.t4 tr.sub td:first-child{padding-left:20px}
.t4-note{font-size:12.5px;color:var(--muted);margin:8px 0 0;line-height:1.5}.t4-def p{max-width:78ch;margin:0 0 10px;line-height:1.55}
.t4-nights{font-size:12.5px;color:var(--muted);line-height:1.7}.t4-ul{margin:0 0 10px;padding-left:20px;max-width:78ch;line-height:1.55}.t4-ul li{margin:3px 0}
section.t4-card{background:var(--surface);border:1px solid var(--faint);border-radius:12px;padding:16px;display:grid;gap:12px}
section.t4-card>*{min-width:0}@media(max-width:560px){.t4 th,.t4 td{padding:6px 5px;font-size:12.5px}section.t4-card{padding:12px}}
section.t4-card h2{font-family:var(--display);font-size:24px;margin:0;line-height:1.1}
</style>
<div class="wrap"><div class="t4">
  <header><div><div class="eyebrow" id="t4sub">NBA · threes</div><h1>Nights with 4+ made threes <span class="exp3">display only</span></h1></div></header>
  <p class="t4-lead" id="t4lead">Loading…</p>
  <div class="t4-ctl"><label>Player <select id="t4pick" aria-label="Player"></select></label>
    <label id="t4dotl" hidden><input type="checkbox" id="t4dots" checked> His shots on the 4+ nights map (gold = made, ring = missed)</label></div>
  <section class="t4-card"><h2>On the 4+ nights</h2>
    <div class="t4-maps">
      <div class="t4-map"><h3>Makes vs misses</h3><p>FG% at each spot vs the league’s there. Green = made more, red = missed more.</p><div class="t4-box" data-g="H" data-k="mm"></div></div>
      <div class="t4-map"><h3>Where they shoot</h3><p>Share of their attempts at each spot vs the league’s share. Warm = more, cool = less.</p><div class="t4-box" data-g="H" data-k="sh"></div></div>
      <div class="t4-map"><h3>Where it’s allowed</h3><p>The defenses they faced: the share of attempts each allows at each spot vs the league (its season, that game left out). Blank = about the league’s mix.</p><div class="t4-box" data-g="H" data-k="al"></div></div>
    </div>
    <div class="t4-key" id="t4key"></div>
    <p class="t4-note">These nights were picked by their makes, so the makes map is hot by design; the row below is the comparison. Attempt maps share one scale, so the defense map reads against the one beside it.</p>
    <div class="t4-nights" id="t4nights"></div>
  </section>
  <section class="t4-card"><h2>The same players’ other nights</h2>
    <div class="t4-maps">
      <div class="t4-map"><h3>Makes vs misses</h3><p>FG% at each spot vs the league’s there.</p><div class="t4-box" data-g="O" data-k="mm"></div></div>
      <div class="t4-map"><h3>Where they shoot</h3><p>Share of their attempts at each spot vs the league’s share.</p><div class="t4-box" data-g="O" data-k="sh"></div></div>
      <div class="t4-map"><h3>Where it’s allowed</h3><p>The defenses they faced on these nights, the same way. Blank = about the league’s mix.</p><div class="t4-box" data-g="O" data-k="al"></div></div>
    </div>
    <p class="t4-note">Other nights look cold partly because the hot nights were taken out of them.</p>
  </section>
  <section class="t4-card"><h2>By zone</h2><div id="t4tabs"></div></section>
  <section class="t4-card t4-def" id="t4vol" hidden><h2>What adds the volume?</h2><div id="t4volb"></div></section>
  <section class="t4-card t4-def" id="t4def" hidden><h2>Is it the defense?</h2><div id="t4defb"></div></section>
  <section class="t4-card t4-def"><h2>Can you see it coming?</h2>
    <p><b>Partly.</b> Fit on 2024-25 and 2025-26 (47,078 player-games) and checked on this season’s games, these move a player’s threes attempted before tip, beyond his season rate times his minutes:</p>
    <ul class="t4-ul">
      <li><b>His recent volume</b>, his last 5 games’ threes a minute against his season rate: by far the strongest. Attempts carry over from game to game; makes don’t.</li>
      <li><b>Minutes</b>: his last 3 games against his last 10, and the lineup: moving into the starting five ×1.24, moving to the bench ×0.82.</li>
      <li><b>A regular teammate out</b> (24+ minutes a game): ×1.12 each, up to two.</li>
      <li><b>The defense</b>: real but small (±5%, above).</li>
      <li>Nothing from the game total, the spread, pace, home or away, back-to-backs or his team’s threes rate.</li>
      <li>Nothing from hot zones either: his last 5 games’ 3P% overall or by zone (corner vs above the break), a shift in where he shoots, or tonight’s defense giving up the spots where he makes them. A hot shooter takes slightly more threes next game (about +0.8% for a 3P% 10% above his norm); his makes don’t carry over.</li>
    </ul>
    <p>Even then most of a player’s night-to-night swing is chance. Of this season’s player-games 9.7% had 4+ made threes; the best pregame ranking (the site’s threes projection, or these factors together) hits about 32% in its top tenth, and that tenth catches only a third of all 4+ nights. The site’s projection already uses minutes, the lineup, teammates out and the matchup: on its own frozen numbers (Nov 4 – Dec 14, 5,325 player-games) none of these added anything reliable.</p>
    <p class="t4-note">Study of Dec 14, 2026 (fixed numbers; the run doesn’t update this part). Where the projection disagrees with Kalshi’s price, the Threes board on the Ladders tab has it.</p>
  </section>
  <footer>Shot locations from ESPN play-by-play (nba.db, the same data as the game view’s Shot map), regular season. The defense map is each opponent’s whole season with that game left out, so the shooter’s own night doesn’t colour it. Picked after the fact; a description, not a bet rule. Built __BUILT__.</footer>
</div></div>
<script>
__JS__
</script>
"""


def page():
    import report
    js = open(os.path.join(HERE, "threes4.js"), encoding="utf-8").read()
    built = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).strftime("%b %d, %Y %I:%M %p ET").replace(" 0", " ")
    html = TEMPLATE.replace("__FONTS__", report.FONTS).replace("__CSS__", report.BASE_CSS).replace("__JS__", js).replace("__BUILT__", built)
    out = os.path.join(HERE, "projections", "threes.html")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write(html)


def write(db, season):
    """markets/threes4_nba.json when the season's final games changed (or VERSION did), and the page every run."""
    try:
        import parlays as PL
        path = os.path.join(PL.SITE, "markets", "threes4_nba.json")
        con = sqlite3.connect(db)
        n = con.execute(f"SELECT COUNT(DISTINCT p.game_id) FROM players p JOIN games g USING(game_id) WHERE g.season = {int(season)} AND g.game_type = 2").fetchone()[0]
        try:
            old = json.load(open(path))
        except (OSError, ValueError):
            old = {}
        if old.get("v") != VERSION or old.get("n") != n:
            m = maps(con, season)
            if m:
                try:
                    df = defense(con, int(season))
                except Exception as e:                       # noqa: BLE001 -- the maps still publish
                    print(f"4+ threes: defense test skipped ({type(e).__name__}: {e})"); df = None
                try:
                    vol = volume(con, int(season))
                except Exception as e:                       # noqa: BLE001
                    print(f"4+ threes: volume split skipped ({type(e).__name__}: {e})"); vol = None
                m.update(v=VERSION, n=n, defense=df, volume=vol, built=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"))
                json.dump(m, open(path, "w"), separators=(",", ":"))
                print(f"4+ threes: {m['nights']} nights by {m['players']} players over {m['games']} games"
                      + (f"; defense b {df['b']} (se {df['se']}), 4+ nights {df['h_dfa']}x vs {df['o_dfa']}x" if df else "; no defense test"))
            else:
                print("4+ threes: no shots yet")
        else:
            print("4+ threes: no new games, kept")
        page()
    except Exception as e:                                    # noqa: BLE001 -- display only
        print(f"4+ threes: skipped ({type(e).__name__}: {e})")
