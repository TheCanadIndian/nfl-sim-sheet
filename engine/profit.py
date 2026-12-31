#!/usr/bin/env python3
"""
Profit page: is every model making money? One record of what the site recommends, graded at the prices shown.

    python profit.py rows <sport>   # in each sport's run: grade that sport's prediction-market picks under the site's
                                    # own rules -> markets/profit_<sport>.json
    python profit.py tags           # every 15 min (markets job): log each Value tag's first price and its last price
                                    # before the game, then settle tags from box scores -> markets/profit_tags.json
    python profit.py page           # build /profit.html from the above + the parlay records (parlays.py)

Sources and rules (what the site actually tells you to bet):
  - Prediction markets (Kalshi with its fee, Polymarket), last pregame quote: chance = half ours, half the market mid.
      NFL / NBA props: the side with a 5%+ edge.  NFL / NHL / NBA game lines (win, total, spread): 3%+.
      NHL anytime goals: our top 3 per game, any edge (YES).  MLB home runs: the VALUE rule, ours 6%+ over the ask.
  - Value tags (NFL / NHL, at the tagged book): also closing-line value (CLV) = the book's last price before the game
    vs the price when the tag first appeared; beating the close is the fastest sign of a real edge.
  - Parlays: every card's record from parlays.py.
Flat 1-unit stakes. Verdict per row: Proven (95% range of the return above 0, 30+ bets), Losing (95% range below 0),
Promising (beats the closing line, z >= 2), Too early (< 30 bets), otherwise Unproven.
"""
import collections
import datetime as dt
import glob
import json
import math
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "markets")
ET = ZoneInfo("America/New_York")
FEE = {"kalshi": .07, "polymarket": 0.0}


def kfill(r, stake=10.0):
    """Kalshi YES price a $10 order pays, walking the ask levels (2026-12-14, owner 'Yes' to pricing every Kalshi rule at the $10 fill
    after ledger 114 / 130: the best ask can be a dust order, and thin books cost the NFL rec-yds rule +8.4% -> +0.2%). The daily
    file's stored fill10 (markets.summarize_book, from Dec 13), else its top-5 ask levels (sizes rounded, so a dust order shows 0
    contracts and is skipped). None = the book can't take $10 (the rule skips it); no stored book = the ask."""
    b = r.get("book") or {}
    if b.get("fill10") is not None:
        return float(b["fill10"]) if (b.get("fill10_usd") or 0) >= stake - .01 else None
    lv = b.get("asks")
    if not lv:
        return r.get("yes_ask")
    left, c, cost = stake, 0.0, 0.0
    for pr, q in sorted(lv):
        if pr <= 0 or q <= 0:
            continue
        take = min(q, left / pr); c += take; cost += take * pr; left -= take * pr
        if left < 1e-6:
            break
    return round(cost / c, 4) if c > 0 and left < 1e-6 else None


def kcost(r):
    """kfill plus Kalshi's 7% fee (None when the book can't take $10)."""
    a = kfill(r)
    return None if a is None or not 0 < a < 1 else a + FEE["kalshi"] * a * (1 - a)
PROP_KINDS = {"anytime_td", "rec", "rec_yds", "rush_yds", "pass_yds", "pts", "reb", "ast", "fg3m"}
LINE_KINDS = {"win", "total", "spread"}
LAB = {"rec yds": "rec_yds", "rush yds": "rush_yds", "pass yds": "pass_yds", "receptions": "rec", "points": "pts", "rebounds": "reb",
       "assists": "ast", "threes": "fg3m"}


def dec(o):
    o = float(o)
    return 1 + (o / 100 if o > 0 else 100 / -o)


# ---------------------------------------------------------------- prediction-market picks (each sport's run)
def _soft(week):
    """{(game, pid)} for players whose opponent was top 8 most generous to their position BEFORE that week: the ranks come from
    week N-1's matchups.json, the players from week N's. A week's file is rewritten through that week (archive.py lays each later
    run's dvp over it), so week N's own ranks count week N's games: the look-ahead found 2026-12-29 (ledger 146), fixed 2026-12-31
    (owner: 'Do all your proposed fixes'; checked: the files for weeks 4-16 match the standings through their own week for 30 of
    32 teams, the current week's file is still pre-game). Week 1 has no earlier ranks: no picks."""
    import pandas as pd
    def stem(wk):
        for s in (f"projections/weeks/2026_wk{wk:02d}", f"projections/2026_wk{wk:02d}"):
            if os.path.exists(s + "_players.csv") and os.path.exists(s + "_matchups.json"):
                return s
    s, s0 = stem(week), stem(week - 1)
    if not s or not s0:
        return set()
    M = json.load(open(s0 + "_matchups.json"))
    soft = {pos: {r["team"] for r in t.get("rows", []) if r.get("rank", 99) <= 8} for pos, t in M.get("dvp", {}).items()}
    P = pd.read_csv(s + "_players.csv", usecols=["game_id", "player_id", "pos", "opp"]).drop_duplicates()
    return {(g, str(p)) for g, p, pos, o in zip(P.game_id, P.player_id, P.pos, P.opp) if o in soft.get(pos, set())}


LADDER_KINDS = ("pts", "reb", "ast", "fg3m", "rec", "rec_yds", "rush_yds", "pass_yds")


def rung_heights(mk):
    """How many rungs above the 50/50 rung each Kalshi ladder rung sits (owner 2026-11-26: 'a label that measures how many rungs
    above 50/50 something is'): per player-stat, the rungs with a 10c-or-less spread in line order (as mkt.js MKT.ladder / rungH),
    the 50/50 rung = mid nearest 50c, h = rung index - its index (0 = the 50/50 rung, -1 = one below). {(game, pid, kind, line): h}"""
    by = {}
    for r in mk:
        if r.get("source") == "kalshi" and r.get("kind") in LADDER_KINDS and r.get("line") is not None \
                and r.get("yes_ask") and r.get("yes_bid") is not None and r["yes_ask"] - r["yes_bid"] <= .10:
            by.setdefault((str(r["game"]), str(r.get("pid")), r["kind"]), {})[float(r["line"])] = (r["yes_ask"] + r["yes_bid"]) / 2
    H = {}
    for key, L in by.items():
        ls = sorted(L)
        i0 = min(range(len(ls)), key=lambda i: abs(L[ls[i]] - .5))
        for i, l in enumerate(ls):
            H[key + (l,)] = i - i0
    return H


def _rh(H, r):
    return H.get((str(r.get("game")), str(r.get("pid")), r.get("kind"), float(r["line"]) if r.get("line") is not None else None))


def _file_rows(sport, date, mk, R, GM, PP, PL, CL):
    """One daily Kalshi / Polymarket file's rule picks (market_rows' loop body, 2026-11-30: best_bets runs the same code on the
    quotes of games not started yet, so the home page's picks are exactly the Profit rows' rules)."""
    rows = []
    H = rung_heights(mk)
    # NHL: our top 3 per game among the listed scorers
    rank = {}
    if sport == "nhl":
        gl = [r for r in mk if r.get("kind") == "goal" and (r.get("line") or .5) < 1 and r.get("source") == "kalshi"]
        by = {}
        for r in gl:
            o = r["ours"].get("model")
            if o is not None:
                by.setdefault(r["game"], []).append((o, r.get("pid")))
        for g, xs in by.items():
            for i, (_, pid) in enumerate(sorted(xs, key=lambda t: -t[0])):
                rank[(g, pid)] = i + 1
    for r in mk:
        k, src = r.get("kind"), r.get("source")
        p = r["ours"].get("vegas", r["ours"].get("model"))
        ya, yb, na = r.get("yes_ask"), r.get("yes_bid"), r.get("no_ask")
        if p is None or not ya or src not in FEE:
            continue
        m = (ya + yb) / 2 if yb is not None and yb > 0 else ya
        fee = FEE[src]
        cy = kcost(r) if src == "kalshi" else ya + fee * ya * (1 - ya)     # Kalshi YES at the $10 fill (kfill; None = too thin)
        cn = na + fee * na * (1 - na) if na else None
        if sport == "mlb":
            if k != "hr" or (r.get("line") or .5) >= 1:
                continue
            cat, q, need, sides = "MLB home runs (VALUE)", p, .06, ("YES",)
            # twin (2026-10-21, research/mlb_hr_anchor.py: Aug-Oct 2026 the blend's log-loss .3455 ~ Kalshi .3452 and the
            # 50/50 mix .3447 beat both; VALUE +21% on 98 bets, 25/75-anchored 5%+ edge +16% on 45, neither proven):
            # the market-anchored version, graded on the same quotes so next season decides
            qa = .25 * p + .75 * m
            if cy and qa / cy - 1 >= .05:
                ya_ = GM.outcome(sport, r, R)
                if ya_ is not None:
                    rows.append(dict(date=date, sport=sport, cat="MLB home runs (VALUE) · market-anchored", src=src, kind=k, title=r.get("title"), t0=r.get("start"),
                                     bet="YES", cost=round(cy, 4), q=round(qa, 4), won=int(ya_), pnl=round(ya_ / cy - 1, 4), clv=None))
        elif sport == "nhl" and k == "goal":
            if (r.get("line") or .5) >= 1 or rank.get((r["game"], r.get("pid")), 99) > 3:
                continue
            cat, q, need, sides = "NHL anytime goals (top 3)", .5 * p + .5 * m, 0.0, ("YES",)
        elif k in LINE_KINDS:
            cat, q, need, sides = f"{sport.upper()} game lines", .5 * p + .5 * m, .03, ("YES", "NO")
        elif k in PROP_KINDS:
            # props judged like mkt.js pq since 2026-10-21: our weight by Kalshi depth (10% at $1,000+ within 3c, 25% at
            # $100+, else 50%), no edge at a 4c+ spread; the old 50/50 rule is graded beside it
            dep = float((r.get("book") or {}).get("ask_3c") or 0) if r.get("book") else 1000.0
            wk = .10 if dep >= 1000 else .25 if dep >= 100 else .5
            if (ya - (yb or 0)) <= .035 and yb:
                q50 = .5 * p + .5 * m
                if cy and q50 / cy - 1 > .05 and (sport != "nfl" or k not in ("rec", "rec_yds", "rush_yds", "pass_yds") or (p >= .5 and abs(p - m) >= .10 and cy >= .15)):
                    yo = GM.outcome(sport, r, R)
                    if yo is not None:
                        rows.append(dict(date=date, sport=sport, cat=f"{sport.upper()} player props · old 50/50", src=src, kind=k, title=r.get("title"), t0=r.get("start"),
                                         bet="YES", cost=round(cy, 4), q=round(q50, 4), won=int(yo), pnl=round(yo / cy - 1, 4), clv=None))
                cat, q, need, sides = f"{sport.upper()} player props", wk * p + (1 - wk) * m, .05, ("YES", "NO")
            else:
                continue
        else:
            continue                                   # first scorer etc.: not something the site recommends
        fy = close_fair(sport, r, PP, PL)                      # Pinnacle's fair closing chance (YES side)
        if fy is not None and k in WPIN.get(sport, {}):          # the Pinnacle-anchored rule judges every quote on its own
            rows += pin_rule(date, sport, cat, src, k, r, p, fy, cy, cn, ya, na, need, sides, R, GM)
        rows += experimental(date, sport, src, k, r, fy, cy, cn, R, GM)
        fc = close_cons(sport, r, CL) if k in WPIN.get(sport, {}) else None
        if fc is not None:                                         # and its consensus twin (Pinnacle + Novig + ProphetX)
            rows += pin_rule(date, sport, cat, src, k, r, p, fc, cy, cn, ya, na, need, sides, R, GM, tag="consensus-anchored")
            # liquidity consensus (owner 2026-10-21; research/pm_liquidity_consensus.py, Oct 18-21, 1,050 quotes: Kalshi's
            # deep mid -0.0026 log-loss vs the consensus, z -1.5; NBA / NFL for Kalshi, NHL against): the consensus and
            # Kalshi's mid in log-odds, Kalshi weighted 2 x depth / (depth + $200) (depth = dollars to buy within 3c)
            dep = float((r.get("book") or {}).get("ask_3c") or 0)
            if dep > 0 and yb and ya - yb <= .035:
                wl = 2 * dep / (dep + 200)
                lo = lambda v: math.log(min(max(v, 1e-4), 1 - 1e-4) / (1 - min(max(v, 1e-4), 1 - 1e-4)))
                flc = 1 / (1 + math.exp(-(lo(fc) + wl * lo(m)) / (1 + wl)))
                rows += pin_rule(date, sport, cat, src, k, r, p, flc, cy, cn, ya, na, need, sides, R, GM, tag="liquidity consensus")
        bet = None
        # NFL yardage / catch props: the side our median is on, our number 10+ pts from the mid, a tight 15c+ market
        nflp = sport == "nfl" and k in ("rec", "rec_yds", "rush_yds", "pass_yds")
        ok = lambda ps, c_: not nflp or (ps >= .5 and abs(p - m) >= .10 and (ya - (yb or ya)) <= .035 and c_ >= .15)
        if "YES" in sides and cy and q / cy - 1 > need and ok(p, ya):
            bet, cost, win = "YES", cy, q
        elif "NO" in sides and cn and (1 - q) / cn - 1 > need and ok(1 - p, na):
            bet, cost, win = "NO", cn, 1 - q
        if not bet:
            continue
        y = GM.outcome(sport, r, R)
        if y is None:
            continue
        hit = y if bet == "YES" else 1 - y
        fair = None if fy is None else (fy if bet == "YES" else 1 - fy)
        rows.append(dict(date=date, sport=sport, cat=cat, src=src, kind=k, title=r.get("title"), t0=r.get("start"), bet=bet, cost=round(cost, 4),
                         q=round(win, 4), won=int(hit), pnl=round(hit / cost - 1, 4),
                         clv=None if fair is None else round(fair - cost, 4), h=_rh(H, r) if src == "kalshi" and k in LADDER_KINDS else None))
    if sport == "nfl":
        rows += ladder_rows(date, mk, R, GM)
    if sport == "nba":
        rows += nba_ladder_rows(date, mk, R, GM)
    return rows


def ladder_rows(date, mk, R, GM):
    """Ladder candidates (experimental): YES on Kalshi rungs 2+ above the ~50/50 rung for players facing a soft defense."""
    H = rung_heights(mk)
    by = {}
    for r in mk:
        if r.get("source") == "kalshi" and r.get("kind") in ("rec", "rec_yds", "rush_yds", "pass_yds") and r.get("line") is not None                 and r.get("yes_ask") and r.get("yes_bid") is not None:
            by.setdefault((r["game"], str(r.get("pid")), r["kind"]), {})[float(r["line"])] = r      # last quote wins
    soft, out = {}, []
    for (g, pid, k), L in by.items():
        wk = int(str(g)[5:7]) if str(g)[5:7].isdigit() else None
        if wk is None:
            continue
        if wk not in soft:
            soft[wk] = _soft(wk)
        if (g, pid) not in soft[wk]:
            continue
        rs = [L[x] for x in sorted(L)]
        mid = lambda r: (r["yes_ask"] + r["yes_bid"]) / 2
        i0 = min(range(len(rs)), key=lambda i: abs(mid(rs[i]) - .5))
        for r in rs[i0 + 2:]:
            y = GM.outcome("nfl", r, R)
            if y is None:
                continue
            cy = kcost(r)                                                # $10 fill + fee (2026-12-14)
            if cy is None:
                continue
            po = (r.get("ours") or {}).get("vegas")                      # our chance: the claimed edge is po / cost - 1
            if po is not None and date >= "2026-11-11":                  # edge audit fix D: market-anchored (nfl_page.js ladAnchor)
                cl = lambda v: min(max(v, .002), .998)
                po = 1 / (1 + math.exp(-(.21 + .70 * math.log(cl(mid(r)) / (1 - cl(mid(r)))) + .25 * math.log(cl(po) / (1 - cl(po))))))
            out.append(dict(date=date, sport="nfl", cat="NFL ladder candidates (experimental)", src="kalshi", kind=k, title=r.get("title"), t0=r.get("start"),
                            bet="YES", cost=round(cy, 4), q=round(mid(r), 4), p=None if po is None else round(po, 4), won=int(y), pnl=round(y / cy - 1, 4), h=_rh(H, r)))
        # one rung per ladder (owner 2026-11-17 'Yes' after research/nfl_ladder_candidates.py, ledger 96): the LOWEST rung 2+ above the
        # 50/50 rung with spread 6c or less and mid 3-97c; unseen wk 6-10 +18.2% at the ask on 588 ladders (fee-in +12.1%, halves
        # +18 / +18), hit 3.8 pts over the mid vs non-candidate ladders -2.0. Forward record from 2026-11-17; recheck 2026-12-08.
        if date >= "2026-11-17":
            one = next((r for r in rs[i0 + 2:] if r["yes_ask"] - r["yes_bid"] <= .06 and .03 <= mid(r) <= .97), None)
            y = None if one is None else GM.outcome("nfl", one, R)
            cy = None if one is None else kcost(one)
            if y is not None and cy is not None:
                po = (one.get("ours") or {}).get("vegas")                # same market-anchored chance as the rows above (ladAnchor)
                if po is not None:
                    cl = lambda v: min(max(v, .002), .998)
                    po = round(1 / (1 + math.exp(-(.21 + .70 * math.log(cl(mid(one)) / (1 - cl(mid(one)))) + .25 * math.log(cl(po) / (1 - cl(po)))))), 4)
                out.append(dict(date=date, sport="nfl", cat="NFL ladder candidates · one rung per ladder, lowest 2+ above 50/50 (experimental)",
                                src="kalshi", kind=k, title=one.get("title"), t0=one.get("start"), bet="YES", cost=round(cy, 4), q=round(mid(one), 4),
                                p=po, won=int(y), pnl=round(y / cy - 1, 4), h=_rh(H, one)))
    # receiving yards, one rung per player (owner 2026-11-03 after research/nfl_ladders.py market: Kalshi KXNFLRECYDS Oct 2025 - wk 9,
    # one rung per player +38% on 778 at 5%+ walk-forward, -5 / +13 / +77% by period; catches / rushing / passing lost): every Kalshi
    # receiving-yards rung, spread 5c or less, mid 3-97c; chance = Kalshi's mid recalibrated (logit .0711 + .9303 logit mid) moved .35
    # of the way to ours in log-odds (full-sample fixed weights: +30% on 621); best edge per player, 5-60%
    if date >= "2026-11-03":
        lg = lambda v: math.log(v / (1 - v))
        for (g, pid, k), L in by.items():
            if k != "rec_yds":
                continue
            best = None
            for x in L.values():
                b_, a_ = x["yes_bid"], x["yes_ask"]; m_ = (a_ + b_) / 2; po = (x.get("ours") or {}).get("vegas")
                if po is None or a_ - b_ > .05 or not .03 <= m_ <= .97 or a_ >= .97:
                    continue
                mk_ = .0711 + .9303 * lg(min(max(m_, .005), .995))
                q_ = 1 / (1 + math.exp(-(mk_ + .35 * (lg(min(max(po, .002), .998)) - mk_))))
                cy = kcost(x)
                if cy and .05 <= q_ / cy - 1 <= .6 and (best is None or q_ / cy > best[0]):
                    best = (q_ / cy, x, cy, q_, m_)
            if best:
                y = GM.outcome("nfl", best[1], R)
                if y is not None:
                    out.append(dict(date=date, sport="nfl", cat="NFL receiving yards: one rung per player, 5%+ edge (experimental)", src="kalshi", kind="rec_yds",
                                    title=best[1].get("title"), t0=best[1].get("start"), bet="YES", cost=round(best[2], 4), q=round(best[4], 4), p=round(best[3], 4), won=int(y), pnl=round(y / best[2] - 1, 4), h=_rh(H, best[1])))
    return out


def nba_ladder_rows(date, mk, R, GM):
    """NBA ladders (experimental), YES on Kalshi pts/reb/ast/3pm rungs 2+ above the ~50/50 rung, two versions:
    'candidates' = his stat faced a soft matchup (dvp >= 1.07 for his position) in that night's frozen page data;
    'edge' (what the page shows) = a 20+ minute player and our chance beats the price with the fee by 5%+."""
    H = rung_heights(mk)
    f = os.path.join(HERE, "nba", "projections", f"{date}.json")
    if not os.path.exists(f):
        return []
    P = json.load(open(f, encoding="utf-8"))
    dv = {(r["team"], r["pg"]): r for r in P.get("dvp", [])}
    soft = {}
    for p in P.get("players", []):
        mins = ((p.get("s") or {}).get("vegas") or {}).get("min")
        if not mins or mins[3] < 20:
            continue
        r = dv.get((p["o"], p.get("pg")))
        for st in ("pts", "reb", "ast", "fg3m"):
            if r and (r.get(st) or 0) >= 1.07:
                soft[(str(p["g"]), str(p["id"]), st)] = True
    by = {}
    for r in mk:
        if r.get("source") == "kalshi" and r.get("kind") in ("pts", "reb", "ast", "fg3m") and r.get("line") is not None \
                and r.get("yes_ask") and r.get("yes_bid") is not None:
            by.setdefault((str(r["game"]), str(r.get("pid")), r["kind"]), {})[float(r["line"])] = r
    play = {(str(p["g"]), str(p["id"])) for p in P.get("players", [])
            if (((p.get("s") or {}).get("vegas") or {}).get("min") or [0] * 4)[3] >= 20}
    NMIN = {(str(p["g"]), str(p["id"])): (((p.get("s") or {}).get("vegas") or {}).get("min") or [None] * 4)[3] for p in P.get("players", [])}
    NTOT = {str(g.get("id")): g.get("total") for g in P.get("games", [])}          # the narrowed study pick's game total
    MUK = {}                                       # matchup charts (nba/matchups.py, payload 'mu' from 2026-11-21): (gid, pid, stat) -> [pct, level, best, chip, dis]
    for p in P.get("players", []):
        x = ((P.get("mu") or {}).get("p") or {}).get(p.get("k"))
        for st, c in ((x or {}).get("s") or {}).items():
            MUK[(str(p["g"]), str(p["id"]), st)] = c
    out = []
    for key, L in by.items():
        rs = [L[x] for x in sorted(L) if L[x]["yes_ask"] - L[x]["yes_bid"] <= .10]       # wide quotes left out, as on the page
        if not rs:
            continue
        mid = lambda r: (r["yes_ask"] + r["yes_bid"]) / 2
        i0 = min(range(len(rs)), key=lambda i: abs(mid(rs[i]) - .5))
        for r in rs[i0 + 2:]:
            if mid(r) >= mid(rs[i0]):
                continue
            cy = kcost(r)                                                # $10 fill + fee (2026-12-14)
            if cy is None:
                continue
            p = (r.get("ours") or {}).get("vegas")
            # fix J (owner 2026-11-11): the card's anchored chance (nba/page.js ladAnchor), tracked beside the raw-model row
            pa = None
            if p is not None and date >= "2026-11-11":
                cl = lambda v: min(max(v, .002), .998)
                pa = 1 / (1 + math.exp(-(.049 + .749 * math.log(cl(mid(r)) / (1 - cl(mid(r)))) + .233 * math.log(cl(p) / (1 - cl(p))))))
            cats = (["NBA ladder candidates (experimental)"] if key in soft else []) + \
                   (["NBA ladder edge (experimental)"] if key[:2] in play and p is not None and p / cy - 1 >= .05 else []) + \
                   (["NBA ladder edge · anchored (experimental)"] if key[:2] in play and pa is not None and pa / cy - 1 >= .05 else [])
            if not cats:
                continue
            y = GM.outcome("nba", r, R)
            if y is None:
                continue
            for cat in cats:
                pc = pa if cat.endswith("anchored (experimental)") else p
                out.append(dict(date=date, sport="nba", cat=cat, src="kalshi", kind=r["kind"], title=r.get("title"), t0=r.get("start"),
                                bet="YES", cost=round(cy, 4), q=round(mid(r), 4), p=None if pc is None else round(pc, 4), won=int(y), pnl=round(y / cy - 1, 4), h=_rh(H, r)))
    # threes, one rung per player (owner 2026-11-03 after research/threes_market.py, KSplit's idea tested: his whole-ladder sizing lost
    # to one rung per player; our threes = threes.py blend from today): every Kalshi 3PM rung, spread 5c or less, mid 3-97c; chance =
    # Kalshi's mid recalibrated (logit -.079 + 1.002 logit mid) moved .75 of the way to ours in log-odds; best edge per player, 5-60%
    if date >= "2026-11-03":
        lg = lambda v: math.log(v / (1 - v))
        for key, L in by.items():
            if key[2] != "fg3m":
                continue
            best = None
            for x in L.values():
                b_, a_ = x["yes_bid"], x["yes_ask"]; m_ = (a_ + b_) / 2; po = (x.get("ours") or {}).get("vegas")
                if po is None or a_ - b_ > .05 or not .03 <= m_ <= .97 or a_ >= .97:
                    continue
                mk_ = -.0794 + 1.0023 * lg(min(max(m_, .005), .995))
                q_ = 1 / (1 + math.exp(-(mk_ + .75 * (lg(min(max(po, .002), .998)) - mk_))))
                cy = kcost(x)
                if cy and .05 <= q_ / cy - 1 <= .6 and (best is None or q_ / cy > best[0]):
                    best = (q_ / cy, x, cy, q_, m_)
            if best:
                y = GM.outcome("nba", best[1], R)
                if y is not None:
                    out.append(dict(date=date, sport="nba", cat="NBA threes: one rung per player, 5%+ edge (experimental)", src="kalshi", kind="fg3m",
                                    title=best[1].get("title"), t0=best[1].get("start"), bet="YES", cost=round(best[2], 4), q=round(best[4], 4), p=round(best[3], 4), won=int(y), pnl=round(y / best[2] - 1, 4), h=_rh(H, best[1])))
    # rebounds, one rung per player: the threes recipe for the other stats (owner 2026-11-30: 'Can we try to create a similar model for
    # the other stats' -> 'Both'; research/nba_stat_rules.py + .txt, ledger 118): constants fit on the Kalshi archive Jan 16 - Nov 2
    # (logit +.0215 + .9740 logit mid, moved .25 to ours); judged once on the live quotes Nov 4-24: +30% at the ask on 114 (halves
    # +31 / +30, won 23 vs 20.1 priced) vs every rebounds rung -8%; random one-rung picks at those prices beat it 1.8% of the time,
    # outcomes drawn from the mid 7.2%; archive walk-forward +7% on 491 but its Oct - Nov 2 period -40% on 81. Points (w .20) and
    # assists (w .15) fired too rarely to judge. Forward record only, from 2026-11-30.
    if date >= "2026-11-30":
        lg = lambda v: math.log(v / (1 - v))
        for key, L in by.items():
            if key[2] != "reb":
                continue
            best = None
            for x in L.values():
                b_, a_ = x["yes_bid"], x["yes_ask"]; m_ = (a_ + b_) / 2; po = (x.get("ours") or {}).get("vegas")
                if po is None or a_ - b_ > .05 or not .03 <= m_ <= .97 or a_ >= .97:
                    continue
                mk_ = .0215 + .9740 * lg(min(max(m_, .005), .995))
                q_ = 1 / (1 + math.exp(-(mk_ + .25 * (lg(min(max(po, .002), .998)) - mk_))))
                cy = kcost(x)
                if cy and .05 <= q_ / cy - 1 <= .6 and (best is None or q_ / cy > best[0]):
                    best = (q_ / cy, x, cy, q_, m_)
            if best:
                y = GM.outcome("nba", best[1], R)
                if y is not None:
                    out.append(dict(date=date, sport="nba", cat="NBA rebounds: one rung per player, 5%+ edge (experimental)", src="kalshi", kind="reb",
                                    title=best[1].get("title"), t0=best[1].get("start"), bet="YES", cost=round(best[2], 4), q=round(best[4], 4), p=round(best[3], 4), won=int(y), pnl=round(y / best[2] - 1, 4), h=_rh(H, best[1])))
    # study pick 'K 15%+' (owner 2026-11-11: 'yes add it'; research/nba_criteria_kalshi.py: one rung per player-stat at 15-40%,
    # +11.6% on 1,864 Jan - Nov 2026, up in all four periods): every Kalshi pts / reb / ast / 3PM rung, spread 5c or less, mid
    # 3-97c, our chance (the market file's 'ours', the live model) 15-40% over the ask + fee; the player-stat's biggest edge
    if date >= "2026-11-11":
        for key, L in by.items():
            best = None
            for x in L.values():
                b_, a_ = x["yes_bid"], x["yes_ask"]; m_ = (a_ + b_) / 2; po = (x.get("ours") or {}).get("vegas")
                if po is None or a_ - b_ > .05 or not .03 <= m_ <= .97 or a_ >= .97:
                    continue
                cy = kcost(x)
                if cy and .15 <= po / cy - 1 <= .40 and (best is None or po / cy > best[0]):
                    best = (po / cy, x, cy, po, m_)
            if best:
                y = GM.outcome("nba", best[1], R)
                if y is not None:
                    row = dict(date=date, sport="nba", cat="NBA study pick: Kalshi rung, our chance 15-40% over the cost, one per player (experimental)", src="kalshi",
                               kind=best[1]["kind"], title=best[1].get("title"), t0=best[1].get("start"), bet="YES", cost=round(best[2], 4), q=round(best[4], 4), p=round(best[3], 4),
                               won=int(y), pnl=round(y / best[2] - 1, 4), h=_rh(H, best[1]))
                    out.append(row)
                    # narrowed (owner 2026-11-12 'okay'): the live model flags ~7 K 15%+ picks a game vs ~2 in the study (Nov 11: 72 won 18
                    # vs 18.3 priced). Inside the study's 1,864 picks, cuts chosen on earlier periods only and scored on the next returned
                    # +24..+33% vs +9% for all (mostly the 2026-27 period): game total 230+ (the books' total in that night's projection),
                    # no points rung, projected 24-32 minutes (median). Forward from Nov 12; the plain row keeps grading beside it.
                    mn = NMIN.get(key[:2]); tt = NTOT.get(key[0])
                    if date >= "2026-11-12" and best[1]["kind"] != "pts" and tt is not None and tt >= 230 and mn is not None and 24 <= mn < 32:
                        out.append(dict(row, cat="NBA study pick (narrowed): Kalshi rung 15-40% over the cost, game total 230+, no points, 24-32 min (experimental)"))
                    # + best matchup (owner 2026-11-21: the Matchups tab's Best bets list -> 'Sure' to grading it): the same pick when its stat is
                    # his team's greenest matchup on the sheet (light green or better) and the D rating is above -1.0 -- does the matchup
                    # filter help the K pick? The plain row grades beside it.
                    c_ = MUK.get(key)
                    if date >= "2026-11-21" and c_ and c_[2] and c_[1] >= 1 and (c_[3] is None or c_[3] > -1):
                        out.append(dict(row, cat="NBA study pick + best matchup: Kalshi rung 15-40% over the cost, his team’s best matchup in that stat, D rating above −1.0 (experimental)"))
                    # + neutral matchup (owner 2026-11-30 'Sure'; ledger 115 + 121): the same pick when his cell for that stat on the Matchups sheet
                    # is neutral (within 2% of the league). 15-40% edges on neutral cells: Kalshi archive Jan - Nov 15 +23% on 394 (up in all 4
                    # periods), live Nov 11-24 +35% on 145 (where it was noticed), Nov 25-29 +28% on 49 (after); green / red lost in that last
                    # stretch (-35% / -30%). From Nov 25 (the first nights after it was flagged). Pass mark set in advance: 150+ bets, both
                    # date halves up, won more than priced at the ask + fee. The plain row grades beside it.
                    if date >= "2026-11-25" and c_ and c_[1] == 0:
                        out.append(dict(row, cat="NBA study pick + neutral matchup: Kalshi rung 15-40% over the cost, his matchup cell for that stat neutral (experimental)"))
    return out


def _nba_m6():
    """{(gid, norm name, stat)} with the NBA page's 'matchup' reason: blended defense vs position x archetype 6%+ soft, with
    the screener's volume floors (site.ctx_nba m6). From the last two NBA projection files."""
    import glob as _g
    out = set()
    for f in sorted(_g.glob(os.path.join(HERE, "nba", "projections", "????-??-??.json")))[-2:]:
        try:
            P = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        dv = {(r["team"], r["pg"]): r for r in P.get("dvp") or []}
        for q in P.get("players", []):
            vg = (q.get("s") or {}).get("vegas") or {}
            for k, fl in (("pts", 8), ("reb", 3), ("ast", 2), ("fg3m", 1)):
                if not vg.get(k) or vg[k][3] < fl:
                    continue
                dp = (dv.get((q.get("o"), q.get("pg"))) or {}).get(k)
                if dp is None:
                    continue
                da = (q.get("va") or {}).get(k)
                if ((dp * da) ** .5 if da else dp) >= 1.06:
                    out.add((str(q["g"]), _norm(q["n"]), k))
    return out


import re as _re
import unicodedata as _ud


def _norm(s):
    """Same as sharp.jsnorm / mkt.js norm()."""
    s = _ud.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().lower()
    s = _re.sub(r"[^a-z ]", "", s)
    s = _re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return _re.sub(r"\s+", " ", s).strip()


def pin_close(sport):
    """Pinnacle's last logged price before each game: (props {gid: props}, lines {gid: entry}), from
    markets/pin_<sport>_history.json (player props) and markets/pin_lines_<sport>.json (game lines)."""
    def last(f):
        try:
            log = json.load(open(os.path.join(OUT, f)))
        except (OSError, ValueError):
            return {}
        out = {}
        ts = lambda x: pd.Timestamp(x).tz_convert("UTC") if pd.Timestamp(x).tzinfo else pd.Timestamp(x).tz_localize("UTC")
        for e in log:
            f_ = ts(e["fetched"])
            if e.get("start") and f_ > ts(e["start"]):
                continue
            g = str(e["gid"])
            if g not in out or f_ > out[g]["_t"]:
                out[g] = dict(e, _t=f_)
        return out
    return last(f"pin_{sport}_history.json"), last(f"pin_lines_{sport}.json")


def _nv2(a, b):
    """Two-way multiplicative de-vig of American odds a / b: the a side's fair chance."""
    if a is None or b is None:
        return None
    x, y = 1 / dec(a), 1 / dec(b)
    return x / (x + y)


PIN_PROP = {"rec": "rec", "rec_yds": "rec_yds", "rush_yds": "rush_yds", "pass_yds": "pass_yds", "anytime_td": "td"}


def close_fair(sport, r, PP, PL):
    """Pinnacle's fair (no-vig) closing chance that the YES side of market row r wins, or None if it can't be matched
    exactly (same player and line). Anytime TD is one-way: power de-vig with k = 1.04."""
    gid, k, line = str(r["game"]), r.get("kind"), r.get("line")
    name = _norm(str(r.get("title") or "").split(":")[0])
    if sport == "nhl" and k == "goal" and (line or .5) < 1:
        x = ((PP.get(gid) or {}).get("props") or {}).get(name)
        return _nv2(x[0], x[1]) if x else None
    if sport == "nfl" and k in PIN_PROP:
        x = (((PP.get(gid) or {}).get("props") or {}).get(name) or {}).get(PIN_PROP[k])
        if not x:
            return None
        if k == "anytime_td":
            return min(.99, (1 / dec(x[1])) ** 1.04) if x[1] is not None else None
        return _nv2(x[1], x[2]) if line is not None and abs(float(x[0]) - float(line)) < 1e-9 else None
    L = PL.get(gid)
    if not L:
        return None
    if k == "win":
        team = str(r.get("ticker") or "").rsplit("-", 1)[-1]
        side = "home" if team == r.get("home") else "away" if team == r.get("away") else None
        m = L.get("ml") or {}
        return _nv2(m.get(side), m.get("away" if side == "home" else "home")) if side else None
    if k == "total" and line is not None and "over" in str(r.get("title") or "").lower():
        t = (L.get("total") or {}).get(f"{float(line):g}") or {}
        return _nv2(t.get("over"), t.get("under"))
    return None


# Weight on ours when the market is Pinnacle's no-vig (research/blend_weights.py; same table as mkt.js / sharp.py)
WPIN = {"nhl": {"goal": .2}, "nba": {"pts": .05, "reb": .05, "ast": .05, "fg3m": .05},
        "nfl": {"rec": .25, "rec_yds": .25, "rush_yds": .25, "pass_yds": .25, "anytime_td": 0.0}}


CLOSE_MKT = {"nfl": {"rec_yds": "player_reception_yds", "rec": "player_receptions", "rush_yds": "player_rush_yds",
                     "pass_yds": "player_pass_yds"},
             "nhl": {"goal": "player_goal_scorer_anytime"},
             "nba": {"pts": "player_points", "reb": "player_rebounds", "ast": "player_assists", "fg3m": "player_threes"}}


def close_cons(sport, r, CL):
    """Consensus fair chance (YES side) at the close from markets/close_<sport>.json: log-odds mean of the two-way no-vig of
    Pinnacle, Novig and ProphetX at the same player and line. None unless 2+ of them price it."""
    e = CL.get(str(r["game"]))
    mk = CLOSE_MKT.get(sport, {}).get(r.get("kind"))
    if not e or not mk or not e.get("props"):
        return None
    name, line = _norm(str(r.get("title") or "").split(":")[0]), float(r.get("line") if r.get("line") is not None else .5)
    lg = []
    for bk in ("pinnacle", "novig", "prophetx"):
        s_ = {}
        for nm, side, pt, price in (e["props"].get(mk) or {}).get(bk, []):
            if _norm(nm) == name and price is not None and abs(float(pt if pt is not None else .5) - line) < 1e-9:
                s_[(side or "").lower()] = 1 / dec(price)
        a_, b_ = s_.get("over", s_.get("yes")), s_.get("under", s_.get("no"))
        if a_ and b_:
            q = a_ / (a_ + b_); lg.append(math.log(q / (1 - q)))
    return 1 / (1 + math.exp(-sum(lg) / len(lg))) if len(lg) >= 2 else None


def experimental(date, sport, src, k, r, fy, cy, cn, R, GM):
    """Tracked ideas from the 2026-10-18 research, graded on the same Kalshi quotes against the sharp closing line:
    - NFL anytime TD: Kalshi YES when its price (fee in) is 5%+ under the sharp fair chance (historical: 18 of 85 props, +40%).
    - NFL yardage / catches: NO when both models sit 5+ pts under the sharp line (2025: unders beat the market by 6.4 pts,
      z 2.4, n 348; the NBA showed the opposite)."""
    if sport != "nfl" or fy is None:
        return []
    o = r.get("ours") or {}
    bet = cat = None
    if k == "anytime_td" and cy and fy / cy - 1 >= .05:
        bet, cost, fair, cat = "YES", cy, fy, "NFL anytime TD: Kalshi under the sharp line (experimental)"
    elif k in ("rec", "rec_yds", "rush_yds", "pass_yds") and cn and o.get("vegas") is not None and o.get("blind") is not None \
            and o["vegas"] <= fy - .05 and o["blind"] <= fy - .05:
        bet, cost, fair, cat = "NO", cn, 1 - fy, "NFL props: both models 5+ pts under the sharp line (experimental)"
    if not bet:
        return []
    y = GM.outcome(sport, r, R)
    if y is None:
        return []
    hit = y if bet == "YES" else 1 - y
    return [dict(date=date, sport=sport, cat=cat, src=src, kind=k, title=r.get("title"), t0=r.get("start"), bet=bet, cost=round(cost, 4),
                 q=round(fair, 4), won=int(hit), pnl=round(hit / cost - 1, 4), clv=round(fair - cost, 4))]


def pin_rule(date, sport, cat, src, k, r, p, fy, cy, cn, ya, na, need, sides, R, GM, tag="Pinnacle-anchored"):
    """The Pinnacle-anchored version of a rule, on the same quote: chance = w * ours + (1 - w) * Pinnacle's no-vig (its
    last pregame price), same edge bar. Tracked as '<category> · Pinnacle-anchored' next to the current rule."""
    w = WPIN[sport][k]
    q = w * p + (1 - w) * fy
    bet = "YES" if "YES" in sides and cy and q / cy - 1 > need else "NO" if "NO" in sides and cn and (1 - q) / cn - 1 > need else None
    if not bet:
        return []
    y = GM.outcome(sport, r, R)
    if y is None:
        return []
    hit, cost = (y, cy) if bet == "YES" else (1 - y, cn)
    fair = fy if bet == "YES" else 1 - fy
    return [dict(date=date, sport=sport, cat=f"{cat} · {tag}", src=src, kind=k, title=r.get("title"), t0=r.get("start"), bet=bet, cost=round(cost, 4),
                 q=round(q if bet == "YES" else 1 - q, 4), won=int(hit), pnl=round(hit / cost - 1, 4), clv=round(fair - cost, 4))]


def market_rows(sport):
    import grade_markets as GM
    R = {"nfl": GM.nfl_results, "nhl": GM.nhl_results, "nba": GM.nba_results, "mlb": GM.mlb_results}[sport]()
    rows = []
    PP, PL = pin_close(sport)
    try:
        CL = {str(e["gid"]): e for e in json.load(open(os.path.join(OUT, f"close_{sport}.json")))}
    except (OSError, ValueError):
        CL = {}
    files = sorted(glob.glob(os.path.join(OUT, f"{sport}_20??-??-??.json")))
    # one quote per market: a market can sit in several daily files (Thursday's file carries Sunday's games at Thursday's
    # price); only its last file counts (fix 2026-10-21: NFL had 6,156 markets graded 2+ times, partly at stale prices)
    last = {}
    for f in files:
        for r in json.load(open(f)).get("markets", []):
            if r.get("ticker"):
                last[r["ticker"]] = f
    for f in files:
        date = os.path.basename(f)[len(sport) + 1:len(sport) + 11]
        mk = [r for r in json.load(open(f)).get("markets", []) if not r.get("ticker") or last.get(r["ticker"]) == f]
        rows += _file_rows(sport, date, mk, R, GM, PP, PL, CL)
    if sport == "nba":
        rows += nba_ladder_move_rows(rows)
    for x in rows:                                     # rung height only where there is one (keeps the file small)
        if x.get("h") is None:
            x.pop("h", None)
    json.dump(dict(sport=sport, rows=rows), open(os.path.join(OUT, f"profit_{sport}.json"), "w"), separators=(",", ":"))
    print(f"profit {sport}: {len(rows)} graded market picks")


def nba_ladder_move_rows(rows):
    """NBA ladder rungs whose prop the sharp consensus moved that day (2026-11-02, research/ladder_consensus.py): the same rungs as
    the two ladder rows, split by the move: line up / over odds down / both. Later rows, so the bets feed keeps the plain category."""
    import re
    sq = lambda s: re.sub(r"[^a-z]", "", (s or "").lower())
    st = {"points": "pts", "rebounds": "reb", "assists": "ast", "threes": "fg3m"}
    mv = {}
    try:
        tg = json.load(open(os.path.join(OUT, "profit_tags.json")))
    except (OSError, ValueError):
        return []
    for e in tg.values():
        if e.get("src") != "move" or e.get("msrc") != "cons" or e.get("sport") != "nba" or e.get("sig") == "rung" or not e.get("start"):
            continue
        k = next((st[w] for w in (e.get("bet") or "").split() if w in st), None)
        if k:
            c = mv.setdefault((_et_day(e["start"]), sq(e["name"]), k), set())
            c.update({"line": ["up"], "price": ["odds"], "both": ["up", "odds"]}.get(e["sig"], []))
    out = []
    for r in rows:
        base = {"NBA ladder candidates (experimental)": "NBA ladder candidates", "NBA ladder edge (experimental)": "NBA ladder edge"}.get(r["cat"])
        m = mv.get((r["date"], sq((r.get("title") or "").split(":")[0]), r.get("kind"))) if base else None
        if m:
            out.append(dict(r, cat=f"{base} + {'consensus up + odds down' if len(m) == 2 else 'consensus up' if 'up' in m else 'consensus odds down'} (experimental)"))
    return out


# ---------------------------------------------------------------- Value tags: price when tagged, closing price, result
def _starts():
    try:
        s = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "schedule.json")))
        return {str(g["game"]): g["start"] for g in s.get("games", [])}
    except (OSError, ValueError):
        return {}


def _tag_leg(sport, b):
    if sport == "nhl":
        m = _re.match(r"^over ([\d.]+) shots$", str(b or ""))
        if m:                                           # the shots rule (src 'sogr'), graded at its own line
            return dict(kind="sog", side="o", line=float(m.group(1)))
        return dict(kind="goal", side="o", line=.5) if b == "goal" else dict(kind="fg", side="o", line=.5) if b == "first goal" else dict(kind="goal", side="o", line=1.5) if b == "2+ goals" else None
    if b == "first basket":                            # NBA first field goal of the game (parlays.nba_game marks it as fg)
        return dict(kind="fg", side="o", line=.5)
    if b == "TD":
        return dict(kind="td", side="o", line=.5)
    if b in ("double-double", "triple-double"):
        return dict(kind="dd" if b == "double-double" else "tdbl", side="o", line=.5)
    parts = b.split(" ", 2)
    if len(parts) == 3 and parts[0] in ("over", "under") and parts[2] in LAB:
        return dict(kind=LAB[parts[2]], side="o" if parts[0] == "over" else "u", line=float(parts[1]))
    return None


# ---------------------------------------------------------------- book-weighted fair (the old Experimental tab)
# Tracked in the background since 2026-10-18 (the tab was removed): fair = the owner's book weights over each book's no-vig
# chance, the book being bet left out (two-way multiplicative; one-way power, each book's exponent from its own two-way
# pairs on the slate). A bet = a main-line prop side at Novig / Kalshi / Hard Rock with a 2%+ edge vs that fair, fair 8%+,
# 2+ weighted books. First sighting's price is the bet; the book's last pregame price is the close. Surfaced on the
# Profit page only once it reads Proven or Promising.
W_PROPS = {"Novig": 7, "Kalshi": 7, "DK": 1.4, "ProphetX": 1.4, "Pinnacle": 1.4, "FD": 1, "Caesars": .5, "Fliff": .5, "bet365": .3, "Hard Rock": .1}
WF_KINDS = {"goal", "td", "rec", "rec_yds", "rush_yds", "pass_yds"}
WF_BOOKS = ("Novig", "Kalshi", "Hard Rock")
WF_CAT = "Book-weighted fair (old Experimental tab)"


def _wfair_bets(PR, every=False):
    """[(gid, name, kind, side, line, book, odds, fair)] for the current props file (every: all sides, edge or not)."""
    P0 = lambda v: v[0] if isinstance(v, list) else v
    mk = []
    for gid, pl in (PR.get("props") or {}).items():
        for nm, kinds in pl.items():
            for k, e in kinds.items():
                if k not in WF_KINDS or not e.get("o"):
                    continue
                mk.append((gid, nm, k, "o", e.get("l"), e.get("o") or {}, e.get("u") or {}))
                if e.get("u"):
                    mk.append((gid, nm, k, "u", e.get("l"), e.get("u") or {}, e.get("o") or {}))
    ks = {}
    for *_, A, B in mk:
        for b, v in A.items():
            if b in B and P0(v) is not None and P0(B[b]) is not None:
                a, c = 1 / dec(P0(v)), 1 / dec(P0(B[b]))
                if a + c > 1:
                    lo, hi = 1.0, 3.0
                    for _ in range(40):
                        kk = (lo + hi) / 2
                        lo, hi = (kk, hi) if a ** kk + c ** kk > 1 else (lo, kk)
                    ks.setdefault(b, []).append((lo + hi) / 2)
    K = {b: float(np.median(v)) for b, v in ks.items()}
    out = []
    for gid, nm, k, sd, line, A, B in mk:
        ch = {}
        for b, v in A.items():
            if P0(v) is None:
                continue
            a = 1 / dec(P0(v))
            ch[b] = a / (a + 1 / dec(P0(B[b]))) if b in B and P0(B[b]) is not None else min(a ** K.get(b, 1.05), .999)
        for b in WF_BOOKS:
            if b not in A or P0(A[b]) is None:
                continue
            ws = [(W_PROPS[x], q) for x, q in ch.items() if x != b and x in W_PROPS]
            if len(ws) < 2:
                continue
            f = sum(w * q for w, q in ws) / sum(w for w, _ in ws)
            if every or (f >= .08 and f * dec(P0(A[b])) - 1 >= .02):
                out.append((gid, nm, k, sd, line, b, P0(A[b]), round(f, 4)))
    return out


def wfair(sport, PR, starts, now, PL):
    fp = os.path.join(OUT, "profit_wfair.json")
    try:
        log = json.load(open(fp))
    except (OSError, ValueError):
        log = {}
    for gid, nm, k, sd, line, b, o, f in _wfair_bets(PR):
        st = starts.get(str(gid))
        if st and PL.when(st) <= now:
            continue
        key = f"{sport}|{gid}|{nm}|{k}|{sd}|{line}|{b}"
        e = log.setdefault(key, dict(sport=sport, gid=gid, name=nm, kind=k, side=sd, line=line, book=b, o=o, f=f, first=now.isoformat(), start=st))
    # every run until the start: the book's latest price and the weighted fair now (the close)
    cur = {f"{sport}|{gid}|{nm}|{k}|{sd}|{line}|{b}": (o, f) for gid, nm, k, sd, line, b, o, f in _wfair_bets(PR, every=True)}
    for key, e in log.items():
        if key in cur and e.get("res") is None and not (e.get("start") and PL.when(e["start"]) <= now):
            e["close"], e["close_f"] = cur[key]
    for key, e in log.items():
        if e["sport"] != sport or e.get("res") is not None or not e.get("start") or PL.when(e["start"]) > now - dt.timedelta(hours=3):
            continue
        try:
            g = PL.nhl_game(e["gid"]) if sport == "nhl" else PL.nfl_game(e["gid"], PL.et_date(e["start"]))
        except Exception:                                                       # noqa: BLE001
            g = None
        if g:
            e["res"] = PL.settle(dict(kind=e["kind"], side=e["side"], line=e["line"] if e["line"] is not None else .5, name=e["name"]), g)
    json.dump(log, open(fp, "w"), separators=(",", ":"))
    done = [e for e in log.values() if e["sport"] == sport and e.get("res") in ("W", "L")]
    print(f"book-weighted fair ({sport}): {sum(1 for e in log.values() if e['sport'] == sport)} logged, {len(done)} settled, "
          f"{sum((dec(e['o']) - 1) if e['res'] == 'W' else -1 for e in done):+.1f}u")


DRY_MIN = 3                          # games without a goal (research/player_trends_nhl.py)
MB_KINDS = {"pts": "points", "reb": "rebounds", "ast": "assists", "fg3m": "threes"}


def multi_fair(e, line, skip, kmid=None):
    """Multi-book fair at one rung (mkt.js MKT.multiFair; research/ladder_multibook.py): every other source at that number with
    its hold taken out (two-way no-vig, else the book's over moved by the hold it shows at the main line), Kalshi's mid, the sharp
    main fair carried up the ladder; mean in log-odds; `skip` = the book being bet. -> (fair, other sources besides the carried fair)."""
    L = lambda p: math.log(min(max(p, 1e-4), 1 - 1e-4) / (1 - min(max(p, 1e-4), 1 - 1e-4)))
    ip = lambda o: 100 / (o + 100) if o > 0 else -o / (-o + 100)
    pin = e.get("pin") or {}
    pin_m = pin.get("o") if pin.get("l") == e.get("l") else None
    hold = {}
    for b, v in (e.get("o") or {}).items():
        if not v or v[0] is None:
            continue
        po, u = ip(v[0]), (e.get("u") or {}).get(b)
        nv = po / (po + ip(u[0])) if u and u[0] is not None else pin_m
        if nv is not None:
            hold[b] = L(po) - L(nv)
    a = (e.get("a") or {}).get(str(line)) or (e.get("a") or {}).get(f"{float(line):.1f}")
    if not a:
        return None, 0
    parts = []
    for b, v in (a.get("o") or {}).items():
        if b in (skip, "Pinnacle") or not v or v[0] is None:
            continue
        po, u = ip(v[0]), (a.get("u") or {}).get(b)
        if u and u[0] is not None:
            parts.append(po / (po + ip(u[0])))
        elif b in hold:
            parts.append(1 / (1 + math.exp(-(L(po) - hold[b]))))
    if skip != "Kalshi" and kmid is not None:
        parts.append(kmid)
    n = len(parts)
    car = a.get("pin")
    car = car.get("o") if isinstance(car, dict) else car
    if car is not None:
        parts.append(car)
    if not parts:
        return None, 0
    return 1 / (1 + math.exp(-sum(L(x) for x in parts) / len(parts))), n
MOVE_SIG = {"line": "line up", "price": "odds drop", "both": "line up + odds drop", "rung": "higher rung outlier"}


# NHL first goal odds ranges (owner 2026-11-06: 'give me the odd ranges that are proposed so I can track that as well'), from the
# Discord write-up: primary +2000..+3500, secondary +3500..+5000, longshot watchlist +5000..+9000 (priority 2 +5000..+6000),
# shorter-price +1000..+1600, outliers +10000 and up; the gaps between them are their own bands so every price lands in one.
FG_BANDS = [(-10**9, 999, "under +1000"), (1000, 1600, "+1000 to +1600 (shorter-price)"), (1601, 1999, "+1601 to +1999"),
            (2000, 3500, "+2000 to +3500 (primary)"), (3501, 4999, "+3501 to +4999 (secondary)"),
            (5000, 6000, "+5000 to +6000 (longshot)"), (6001, 9999, "+6001 to +9999 (longshot)"), (10000, 10**9, "+10000 and up (outlier)")]


FG_RETIRED = True   # FD + Bovada first-goal versions retired 2026-11-21 (research/fg_out_audit.txt)
FB_RETIRED = True   # NBA first basket 'low' / 'open' retired 2026-11-21
DOUT_RETIRED = True   # NHL PP1 vs a team missing a regular D retired 2026-11-21


def fg_band(o):
    return next(lab for lo, hi, lab in FG_BANDS if lo <= o <= hi)


def tag_label(e):
    """Profit-page category for a logged tag."""
    if e.get("src") == "move":
        return f"{'Pinnacle' if e.get('msrc') == 'pin' else 'Consensus'} move: {MOVE_SIG.get(e.get('sig'), e.get('sig'))} (experimental)"
    if e.get("src") == "knee":
        return "Ladder knee (experimental)"
    if e.get("src") == "gap8":
        return "Gap 8+: catches / receiving yards / anytime TD overs, main lines, your books (experimental)"
    if e.get("src") == "study":
        return {"cs": "Study pick: consensus line up + odds drop, soft matchup on that stat (experimental)",
                "cr": "Study pick: consensus line up + odds drop, Pinnacle higher-rung outlier (experimental)"}.get(e.get("grp"), "Study pick (experimental)")
    if e.get("src") == "open":
        return "Early opener value (experimental)"
    if e.get("src") == "dry":
        return "Goal drought 3+ games (experimental)"
    if e.get("src") == "due":
        # split 2026-11-21 (research/fg_out_audit.txt, ledger 112): due + a goal drought 3+ -23% on 198 (both halves), due without
        # one +35% on 74 (the Oct study had it the other way round); every row already stores `dry`, so the split covers the whole record
        return ("Goal luck: due, on a goal drought 3+ (experimental)" if (e.get("dry") or 0) >= 3
                else "Goal luck: due, no goal drought (experimental)")
    if e.get("src") == "mbook":
        return "Ladder: Novig rung 10%+ under the other books’ fair (experimental)"
    if e.get("src") == "dout":
        return "Goal: PP1, not top 3, vs a team missing a regular D (retired 2026-11-21)"
    if e.get("src") == "sit":
        return ("Injury watch: teammates who gain from a ruled-out regular, TD + main-line overs at your books (experimental)" if e.get("grp") == "out"
                else "Injury watch: backups of a questionable regular, TD + main-line overs at your books, priced if he sits (experimental)")
    if e.get("src") == "pp1t3":
        return "Goal: PP1 top-3-usage forwards, every price at your books (experimental; its study had look-ahead, expected to lose)"
    if e.get("src") == "arch3":
        return ("Threes: spot-up shooters, your book 3%+ over the other books’ fair (experimental)" if e.get("grp") == "value"
                else "Threes: spot-up shooters, every main-line over at your books (experimental)")
    if e.get("src") == "g2":
        return "2+ goals: every price at your books (baseline)" if e.get("grp") == "all" else "2+ goals: edge 5%+ at your books (experimental)"
    if e.get("src") == "sogr":
        return ("Shots on goal: price only, your book over the other books’ fair, one line per player, 5%+ edge (twin without our model; experimental)" if e.get("grp") == "price"
                else "Shots on goal: one line per player, 5%+ edge (experimental)")
    if e.get("src") == "tl":
        return ("Teammate link: key teammate out, assists over, under 15% of his assists went to him (experimental)" if e.get("grp") == "afree"
                else "Teammate link: key teammate out who fed 25%+ of his baskets, points / threes over (expected to lose; experimental)")
    if e.get("src") == "fb":
        return {"all": "First basket: every player, best price (baseline)", "low": "First basket: centers and the 4th / 5th scoring starter, best price (retired 2026-11-21)",
                "edge": "First basket: our flat model 10%+ over the best price (retired 2026-11-07)",
                "medge": "First basket: model 10%+ over the best price (experimental)",
                "mown": "First basket: model 10%+ over Hard Rock / Novig / Kalshi, at that book (experimental)",
                "open": "First basket: projected jumper or opening-shot taker (30%+), best price (retired 2026-11-21)"}.get(e.get("grp"), "First basket")
    if e.get("src") == "fg":
        if e.get("book") == "Kalshi":                         # owner 2026-11-21 (research/nhl_fg_kalshi_live.txt)
            return {"all": "First goal: every Kalshi ask (baseline)",
                    "kfill": "First goal: Kalshi, our chance 30%+ over the price a $10 order fills at (experimental)"}.get(
                e.get("grp"), "First goal: Kalshi, our chance 30%+ over the ask (retired 2026-12-13: the best ask was often a dust order)")
        return {"all": "First goal: every FanDuel price (baseline)",
                "fdtop_m": "First goal: FanDuel + Bovada longer than every other book, and our chance 15%+ over the fair (narrowed; retired 2026-11-21)"}.get(
            e.get("grp"), "First goal: FanDuel + Bovada same odds, longer than every other book (+5000 and up: 3 books) (retired 2026-11-21)")
    if e.get("src") in ("f4", "fx"):
        return f"Goal edge 5%+ without Pinnacle: {'four-book fair (new)' if e['src'] == 'f4' else 'exchanges fair (old)'} (experimental)"
    if e.get("src") == "ddtd":
        w = "Double-double" if e.get("bet") == "double-double" else "Triple-double"
        if e.get("grp") in ("raw_k", "raw_b"):
            return f"{w}: our sims 5%+ over the price at {'Kalshi' if e['grp'] == 'raw_k' else 'Hard Rock / Novig'} (experimental)"
        return f"{w}: every Yes at your books (baseline)" if e.get("grp") == "all" else f"{w} edge 5%+ (experimental)"
    return "LC tags (experimental)" if e.get("src") == "lc" else "Off-market prices (experimental)" if e.get("src") == "off" else "Value tags"


# Short chips for every tag a bet had (owner 2026-11-25: 'show all the tags for the people on the profit page'); first match wins,
# a ladder rule's '+ consensus ...' twin adds the move chip too
TAG_SHORT = [
    ("shots on goal: price only", "SOG price twin"), ("shots on goal: one line per player", "SOG rule"),
    ("study pick + neutral matchup", "15%+ K + neutral"), ("study pick + best matchup", "15%+ K + best matchup"), ("study pick (narrowed)", "15%+ K · 230+"), ("study pick: kalshi rung", "15%+ K pick"),
    ("study pick: consensus line up + odds drop, soft", "Study: CONS + soft"), ("study pick: consensus line up + odds drop, pinnacle", "Study: CONS + PIN rung"),
    ("ladder candidates", "Ladder candidate"), ("ladder edge", "Ladder edge"), ("threes: one rung per player", "Threes rule"), ("rebounds: one rung per player", "Reb rule"),
    ("receiving yards: one rung per player", "Rec yds rule"), ("anytime td: kalshi under the sharp line", "TD under sharp"),
    ("anytime goals (top 3)", "Goal top 3"), ("home runs (value)", "HR Value"), ("player props", "Kalshi props rule"), ("game lines", "Game line"),
    ("value tags", "Value"), ("lc tags", "LC"), ("off-market", "Off market"), ("early opener", "Opener"), ("ladder knee", "Knee"),
    ("novig rung 10%+", "NV +10% vs books"), ("gap 8+", "Gap 8+"), ("double-double edge", "DD edge"), ("triple-double edge", "Triple-dbl edge"),
    ("double-double: our sims 5%+ over the price at kalshi", "DD sims · K"), ("double-double: our sims", "DD sims · HR/NV"),
    ("teammate link: key teammate out, assists", "▲ ast free"), ("teammate link: key teammate out who fed", "▼ feeder out"),
    ("2+ goals: edge", "2+ goals edge"), ("goal drought 3+", "No goal 3+"), ("without pinnacle: four-book", "No-Pin edge"),
    ("without pinnacle: exchanges", "No-Pin edge (old)"), ("goal luck: due, on a goal drought", "Due + drought"), ("goal luck: due", "Due"),
    ("vs a team missing a regular d", "vs D out"), ("pp1 top-3-usage", "PP1 top 3"), ("spot-up shooters, your book 3%+", "Spot-up 3%+"),
    ("spot-up shooters", "Spot-up threes"), ("injury watch: teammates who gain", "Gains: regular out"), ("injury watch: backups", "Injury watch"),
    ("first basket: model 10%+ over hard rock", "1st basket edge · yours"), ("first basket: model", "1st basket edge"),
    ("first goal: kalshi, our chance", "1st goal K edge"), ("first goal: fanduel + bovada longer than every other book, and our", "FD+BV+edge"),
    ("first goal: fanduel + bovada", "FD+BV")]
MOVE_SHORT = {"line up + odds drop": "▲▼ both", "line up": "▲ line", "odds drop": "▼ odds", "higher rung outlier": "rung",
              "up + odds down": "▲▼ both", "odds down": "▼ odds", "up": "▲ line"}


def tag_short(full):
    s = str(full or "").lower()
    m = _re.search(r"(pinnacle|consensus) move: (.+?) \(", s)
    if m:
        return [f"{'PIN' if m.group(1) == 'pinnacle' else 'CONS'} {MOVE_SHORT.get(m.group(2), m.group(2))}"]
    out = [next((v for k, v in TAG_SHORT if k in s), None)]
    m = _re.search(r"\+ consensus (up \+ odds down|odds down|up) \(", s)
    if m:
        out.append("CONS " + MOVE_SHORT[m.group(1)])
    if not out[0]:
        t = _re.sub(r"\s*\((experimental|baseline|retired[^)]*)\)", "", str(full or "")).strip()
        t = _re.sub(r"^(NBA|NFL|NHL|MLB) ", "", t)
        out[0] = t.split(":")[0][:28]
    return [x for x in out if x]


def tag_full(full):
    """A tag's tooltip: the Profit row's name without the sport and '(experimental)'."""
    return _re.sub(r"^(NBA|NFL|NHL|MLB) ", "", _re.sub(r"\s*\(experimental\)", "", str(full or ""))).strip()


_PK_ST = dict(goal="Goals", goals="Goals", touchdowns="Anytime TD", hr="Home runs", sog="Shots")   # + ST_LAB (defined below)
_PL_ST = {"Points": "pts", "Rebounds": "reb", "Assists": "ast", "Threes": "threes", "Receiving yds": "rec yds", "Catches": "catches",
          "Rushing yds": "rush yds", "Passing yds": "pass yds", "Anytime TD": "TD", "Goals": "goals", "Shots": "shots", "Home runs": "HR",
          "Double-double": "double-double", "Triple-double": "triple-double", "First basket": "first basket"}


def _prop_lab(stat, line):
    """One label per prop, the same from a tag, a Kalshi rule row and a parlay leg: '4+ threes', 'TD', 'double-double'."""
    st = str(stat or "").strip()
    st = "Shots" if st.startswith("sog") else _PK_ST.get(st) or ST_LAB.get(st, st)
    s = _PL_ST.get(st, st)
    try:
        n = float(line) + .5
    except (TypeError, ValueError):
        return s
    if st in ("Anytime TD", "Goals", "Home runs") and n == 1:
        return {"Anytime TD": "TD", "Goals": "goal", "Home runs": "HR"}[st]
    return f"{n:g}+ {s}"


def _tag_prop(bet):
    b = str(bet or "").strip()
    m = _re.match(r"^over ([\d.]+) (.+)$", b)
    if m:
        return m.group(2), float(m.group(1))
    m = _re.match(r"^(\d+)\+ (.+)$", b)
    if m:
        return m.group(2), int(m.group(1)) - .5
    return (b, .5) if b in ("goal", "TD") else (b, None)


def _et_day(ts):
    """The Eastern date of a start time (2026-10-24 fix: UTC starts were cut to their UTC date, so every game from 8 PM
    ET on -- and Sunday / Monday night NFL -- was filed under the next day on the Profit page)."""
    try:
        t = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return str(ts)[:10]
    from zoneinfo import ZoneInfo
    et = ZoneInfo("America/New_York")
    return (t if t.tzinfo else t.replace(tzinfo=et)).astimezone(et).date().isoformat()


def tags():
    import parlays as PL
    site = os.environ.get("SIM_SITE") or os.path.join(HERE, "site")
    fp = os.path.join(OUT, "profit_tags.json")
    log = json.load(open(fp)) if os.path.exists(fp) else {}
    # entries lost to the pre-split commit race (2026-11-12, owner 'ok'): before the 2026-11-11 branch split a queued markets run
    # checked out the files as they stood when it was triggered and its commit (pull --rebase -X theirs) replaced the newer log,
    # dropping what the run ahead of it had logged (423 permanently, Oct 12 - Nov 11, rebuilt from the PC's old snapshots with
    # their first-seen prices). Merged back here, never over an existing entry; graded below like any other tag.
    try:
        for k_, e_ in json.load(open(os.path.join(HERE, "profit_restore.json"), encoding="utf-8")).items():
            log.setdefault(k_, e_)
    except (OSError, ValueError):
        pass
    log = _Seen(log)                       # remembers what this run flags again, for the home page's best bets (best_bets)
    log.now = {}
    now = dt.datetime.now(dt.timezone.utc)
    starts = _starts()
    for sport in ("nfl", "nhl", "nba"):
        try:
            FL = json.load(open(os.path.join(site, "markets", f"flags_{sport}.json")))
            PR = json.load(open(os.path.join(site, "markets", f"props_{sport}.json")))
        except (OSError, ValueError):
            continue
        try:
            wfair(sport, PR, starts, now, PL)
        except Exception as e:                                                  # noqa: BLE001
            print(f"book-weighted fair ({sport}): failed ({type(e).__name__}: {e})")
        # every live tag: first sighting keeps its price; later runs refresh the book's latest price (the close)
        for gid, tg in FL.get("tags", {}).items():
            st = starts.get(str(gid))
            if st and PL.when(st) <= now:
                continue
            for nm, v in tg.items():
                if not isinstance(v, dict) or v.get("o") is None:
                    continue
                key = f"{sport}|{gid}|{nm}|{v['b']}"
                e = log.setdefault(key, dict(sport=sport, gid=gid, name=nm, bet=v["b"], book=v["k"], o=v["o"], first=now.isoformat(),
                                             p=v.get("p"), m=v.get("m"), start=st, **({"qerr": 1} if v.get("qerr") else {})))
                e.setdefault("start", st)
        # off-market prices (sharp.off_market): each first sighting, graded like tags
        for x in FL.get("off") or []:
            st = starts.get(str(x["g"]))
            if (st and PL.when(st) <= now) or x.get("o") is None:
                continue
            e = log.setdefault(f"off|{sport}|{x['g']}|{x['n']}|{x['b']}|{x['bk']}", dict(sport=sport, src="off", gid=x["g"], name=x["n"], bet=x["b"], book=x["bk"],
                                                                                    o=x["o"], first=now.isoformat(), p=x.get("fair"), m=x.get("fair"), start=st))
            e.setdefault("start", st)
        # Pinnacle / consensus line moves (sharp.pin_moves; owner 2026-10-23): each first firing, graded like tags
        for x in FL.get("moves") or []:
            st = starts.get(str(x["g"])) or x.get("start")
            if (st and PL.when(st) <= now) or x.get("o") is None:
                continue
            e = log.setdefault(f"move|{sport}|{x['g']}|{x['n']}|{x['b']}|{x['src']}|{x['sig']}", dict(sport=sport, src="move", msrc=x["src"], sig=x["sig"],
                               gid=x["g"], name=x["n"], bet=x["b"], book=x["bk"], o=x["o"], first=now.isoformat(), p=x.get("fair") or x.get("cons"),
                               m=x.get("fair") or x.get("cons"), start=st, from_l=x.get("from_l"), to_l=x.get("to_l")))
            e.setdefault("start", st)
        # study picks (owner 2026-11-11: 'yes add it'; research/nba_criteria.py, Hard Rock + Novig NBA overs Oct 20 - Nov 10):
        # a consensus line-up + odds-drop move with the page's matchup reason on that stat (+20% on 197) or with a Pinnacle
        # higher-rung outlier on the same prop (+13% on 208); the move's own bet and price, first sighting, graded like tags
        if sport == "nba" and FL.get("moves"):
            M6 = _nba_m6()
            sigs = {}
            for x in FL["moves"]:
                sigs.setdefault((str(x["g"]), x["n"], x.get("k")), set()).add((x["src"], x["sig"]))
            for x in FL["moves"]:
                st = starts.get(str(x["g"])) or x.get("start")
                if x["src"] != "cons" or x["sig"] != "both" or (st and PL.when(st) <= now) or x.get("o") is None:
                    continue
                kp = (str(x["g"]), x["n"], x.get("k"))
                for grp, ok in (("cs", kp in M6), ("cr", ("pin", "rung") in sigs.get(kp, set()))):
                    if ok:
                        e = log.setdefault(f"study|{grp}|{sport}|{x['g']}|{x['n']}|{x['b']}", dict(sport=sport, src="study", grp=grp, gid=x["g"], name=x["n"],
                                           bet=x["b"], book=x["bk"], o=x["o"], first=now.isoformat(), p=x.get("fair") or x.get("cons"), m=x.get("fair") or x.get("cons"), start=st))
                        e.setdefault("start", st)
        # NFL gap 8+ (owner 2026-11-12 'do 1', research/nfl_props10.py / _gap.py, 2026 only): main-line overs on catches / receiving
        # yards / anytime TD at Hard Rock / Novig / Kalshi where OUR chance is 8+ pts above the OTHER books' two-way no-vig median (2+;
        # Pinnacle and Kalshi left out, as in the study; anytime TD one-way: the books' fair from the median Yes of 3+ others). Search
        # (Sep 9 - Oct 26) +17.7% on 319, unseen (Oct 29 - Nov 9) +39.6% on 164, one per player-stat at the best price, t +2.1 each;
        # the same overs without the gap ~even. First sighting at the best of your books; Kalshi = live ask + fee. Pass mark: Dec 10.
        if sport == "nfl":
            try:
                LVn = json.load(open(os.path.join(site, "markets", "live_nfl.json"))).get("rows") or []
            except (OSError, ValueError):
                LVn = []
            kq = {}
            for r in LVn:
                if r.get("s") == "kalshi" and r.get("k") in ("rec", "rec_yds", "anytime_td") and r.get("n") and r.get("ya") and r.get("yt") is None:
                    kk_ = "td" if r["k"] == "anytime_td" else r["k"]
                    kq[(str(r["g"]), PL.jsnorm(r["n"]), kk_, None if kk_ == "td" or r.get("l") is None else round(float(r["l"]), 1))] = float(r.get("y10", r["ya"]))      # $10 fill (2026-12-14)
            for gid, pl in (PR.get("props") or {}).items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, kinds in pl.items():
                    for k in ("rec", "rec_yds", "td"):
                        e_ = kinds.get(k) or {}
                        ours, O, U = e_.get("p"), e_.get("o") or {}, e_.get("u") or {}
                        if ours is None or not O or (k != "td" and e_.get("l") is None):
                            continue
                        line = None if k == "td" else float(e_["l"])
                        pr = {b: O[b][0] for b in ("Hard Rock", "Novig") if isinstance(O.get(b), list) and O[b][0] is not None}
                        ya = kq.get((str(gid), nm, k, None if line is None else round(line, 1)))
                        if ya and ya < .97:
                            cy = ya + FEE["kalshi"] * ya * (1 - ya)
                            pr["Kalshi"] = round(-100 * cy / (1 - cy)) if cy >= .5 else round(100 * (1 - cy) / cy)
                        best = None
                        for b, o in pr.items():
                            oth = [x for x in O if x not in (b, "Pinnacle", "Kalshi") and isinstance(O.get(x), list) and O[x][0] is not None]
                            nv = [(1 / dec(O[x][0])) / (1 / dec(O[x][0]) + 1 / dec(U[x][0])) for x in oth if isinstance(U.get(x), list) and U[x][0] is not None]
                            if len(nv) >= 2:
                                f = float(np.median(nv))
                            elif k == "td" and len(oth) >= 3:
                                m_ = min(max(float(np.median([1 / dec(O[x][0]) for x in oth])), .002), .998)
                                f = 1 / (1 + math.exp(-(-.0647 + 1.1037 * math.log(m_ / (1 - m_)))))
                            else:
                                continue
                            if ours - f >= .08 and (best is None or dec(o) > dec(best[1])):
                                best = (b, o, f)
                        if best:
                            bet = "TD" if k == "td" else f"over {line:g} {'receptions' if k == 'rec' else 'rec yds'}"
                            e = log.setdefault(f"gap8|{sport}|{gid}|{nm}|{k}", dict(sport=sport, src="gap8", gid=gid, name=nm, bet=bet, book=best[0], o=best[1],
                                               first=now.isoformat(), p=round(ours, 4), m=round(best[2], 4), start=st))
                            e.setdefault("start", st)
        # ladder knees (sharp.ladder_knees; owner 2026-10-24): each first sighting at its book's price, graded like tags
        for x in FL.get("knees") or []:
            st = starts.get(str(x["g"])) or x.get("start")
            if (st and PL.when(st) <= now) or x.get("o") is None:
                continue
            e = log.setdefault(f"knee|{sport}|{x['g']}|{x['n']}|{x['b']}|{x['bk']}", dict(sport=sport, src="knee", gid=x["g"], name=x["n"], bet=x["b"],
                               book=x["bk"], o=x["o"], first=now.isoformat(), p=x.get("fair") or x.get("p"), m=x.get("fair"), start=st,
                               prev=x.get("prev"), next=x.get("next"), ratio=x.get("ratio")))
            e.setdefault("start", st)
        # early-value openers (oddshist.py; owner 2026-10-26): a book's first price at a line already 3-40% under the sharp fair
        for x in FL.get("openers") or []:
            st = starts.get(str(x["g"])) or x.get("start")
            if (st and PL.when(st) <= now) or x.get("o") is None:
                continue
            e = log.setdefault(f"open|{sport}|{x['g']}|{x['n']}|{x['b']}|{x['bk']}", dict(sport=sport, src="open", gid=x["g"], name=x["n"], bet=x["b"],
                               book=x["bk"], o=x["o"], first=now.isoformat(), p=x.get("fair"), m=x.get("fair"), start=st))
            e.setdefault("start", st)
        # NHL goal droughts (owner 2026-10-27, research/player_trends_nhl.py): every anytime-goal over at the owner's books for a
        # player 3+ games without a goal, at its first price (best of Hard Rock / Novig / Kalshi), graded like tags
        if sport == "nhl":
            try:
                DRY = json.load(open(os.path.join(site, "markets", "dry_nhl.json"))).get("games", {})
            except (OSError, ValueError):
                DRY = {}
            for gid, x in DRY.items():
                st = starts.get(str(gid)) or x.get("start")
                if st and PL.when(st) <= now:
                    continue
                for nm, n in (x.get("dry") or {}).items():
                    if n < DRY_MIN:
                        continue
                    e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(nm) or {}).get("goal") or {}
                    bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    if not bo:
                        continue
                    _, bk, o = max(bo)
                    fair = (e_.get("pin") or {}).get("o")
                    if fair is None:                                  # as in the study: only props the sharp books price
                        continue
                    e = log.setdefault(f"dry|{sport}|{gid}|{nm}", dict(sport=sport, src="dry", gid=gid, name=nm, bet="goal", book=bk, o=o,
                                                                     first=now.isoformat(), p=fair, m=fair, start=st, dry=n))
                    e.setdefault("start", st)
        # NBA teammate links (owner 2026-11-06, research/pbp_factors.py; nba/teamlink.py -> markets/teamlink_nba.json): with a 24+
        # min teammate out tonight, (afree) his assists over when under 15% of his assists went to that teammate; (fed) his points /
        # threes over when 25%+ of his assisted baskets came from him (the study's losing side, tracked to confirm). Main line,
        # first price, best of Hard Rock / Novig / Kalshi; fair = the sharp consensus at that line (none -> not logged)
        if sport == "nba":
            try:
                TLJ = json.load(open(os.path.join(site, "markets", "teamlink_nba.json"))).get("games") or {}
            except (OSError, ValueError):
                TLJ = {}
            inv = {v: k for k, v in LAB.items()}
            for gid, x in TLJ.items():
                st = starts.get(str(gid)) or x.get("start")
                if not st or PL.when(st) <= now:
                    continue
                for nm, t in (x.get("players") or {}).items():
                    want = ([("afree", "ast")] if t.get("a") is not None and t["a"] < .15 else []) + \
                           ([("fed", "pts"), ("fed", "fg3m")] if t.get("f") is not None and t["f"] >= .25 else [])
                    for grp, k in want:
                        e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(nm) or {}).get(k) or {}
                        fair = (e_.get("pin") or {}).get("o")
                        bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                        if e_.get("l") is None or fair is None or not bo:
                            continue
                        _, bk, o = max(bo)
                        e = log.setdefault(f"tl|{grp}|{gid}|{nm}|{k}", dict(sport=sport, src="tl", grp=grp, gid=gid, name=nm, bet=f"over {e_['l']} {inv[k]}",
                                                                           book=bk, o=o, first=now.isoformat(), p=fair, m=fair, start=st,
                                                                           tl=dict(f=t.get("f"), a=t.get("a"))))
                        e.setdefault("start", st)
        # NHL goal luck (owner 2026-11-02, research/nhl_goal_luck.py): every anytime-goal over at the owner's books for a 'due'
        # player (0.25+ xG a game, 0.10+ a game under it), first price, best of Hard Rock / Novig / Kalshi; fair = sharp, else four books
        if sport == "nhl":
            for gid, x in DRY.items():
                st = starts.get(str(gid)) or x.get("start")
                if st and PL.when(st) <= now:
                    continue
                for nm in x.get("due") or []:
                    e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(nm) or {}).get("goal") or {}
                    bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    fair = (e_.get("pin") or {}).get("o") or (e_.get("f4") or {}).get("o")
                    if not bo or fair is None:
                        continue
                    _, bk, o = max(bo)
                    e = log.setdefault(f"due|{sport}|{gid}|{nm}", dict(sport=sport, src="due", gid=gid, name=nm, bet="goal", book=bk, o=o,
                                                                     first=now.isoformat(), p=fair, m=fair, start=st, dry=(x.get("dry") or {}).get(nm)))
                    e.setdefault("start", st)
        # NHL PP1 top-3-usage forwards (owner 2026-11-11 'do all 3', research/book_study.py: every over on them at your books
        # +5.5% on 1,917, goals +6.7% on 1,049, both halves +5.2 / +8.5, won / fair 1.15): every anytime-goal over at the owner's
        # books for a forward on PP1 in his team's top 3 by usage (hockey/project.py -> dry_nhl.json 'pp1t3'), first price,
        # best of Hard Rock / Novig / Kalshi; fair = sharp, else four books. Tracked, off the bets feed.
        if sport == "nhl":
            for gid, x in DRY.items():
                st = starts.get(str(gid)) or x.get("start")
                if st and PL.when(st) <= now:
                    continue
                for nm in x.get("pp1t3") or []:
                    e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(nm) or {}).get("goal") or {}
                    bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    fair = (e_.get("pin") or {}).get("o") or (e_.get("f4") or {}).get("o")
                    if not bo or fair is None:
                        continue
                    _, bk, o = max(bo)
                    e = log.setdefault(f"pp1t3|{sport}|{gid}|{nm}", dict(sport=sport, src="pp1t3", gid=gid, name=nm, bet="goal", book=bk, o=o,
                                                                       first=now.isoformat(), p=fair, m=fair, start=st))
                    e.setdefault("start", st)
        # NBA spot-up shooters' threes (owner 2026-11-11 'do all 3', research/book_study.py: spot-up threes where your book beat
        # the other books' de-vigged median by 3%+ +41% on 42, every spot-up threes over +3.8% on 552): every main-line threes over
        # at the owner's best book for a 'Spot-up shooter' (markets/arch_nba.json), first price; grp 'all' = every one, grp
        # 'value' = that price 3%+ over the median two-way no-vig of the other books (2+). Tracked, off the bets feed.
        if sport == "nba":
            try:
                ARCH = json.load(open(os.path.join(site, "markets", "arch_nba.json")))
            except (OSError, ValueError):
                ARCH = {}
            for gid, G in (PR.get("props") or {}).items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, ks in G.items():
                    e_ = ks.get("fg3m") or {}
                    if ARCH.get(nm) != "Spot-up shooter" or e_.get("l") is None:
                        continue
                    bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    if not bo:
                        continue
                    d_, bk, o = max(bo)
                    nv = sorted((1 / dec(e_["o"][b][0])) / ((1 / dec(e_["o"][b][0])) + (1 / dec(e_["u"][b][0])))
                                for b in set(e_.get("o") or {}) & set(e_.get("u") or {}) if b != bk and b != "Kalshi"
                                and isinstance(e_["o"][b], list) and isinstance(e_["u"][b], list) and e_["o"][b][0] is not None and e_["u"][b][0] is not None)
                    med = (nv[len(nv) // 2] if len(nv) % 2 else (nv[len(nv) // 2 - 1] + nv[len(nv) // 2]) / 2) if len(nv) >= 2 else None
                    fair = med if med is not None else (e_.get("pin") or {}).get("o")
                    if fair is None:
                        continue
                    for grp in ["all"] + (["value"] if med is not None and med * d_ - 1 >= .03 else []):
                        e = log.setdefault(f"arch3|{grp}|{gid}|{nm}", dict(sport=sport, src="arch3", grp=grp, gid=gid, name=nm, bet=f"over {e_['l']} threes",
                                                                          book=bk, o=o, first=now.isoformat(), p=fair, m=fair, start=st))
                        e.setdefault("start", st)
        # NHL opponent missing a regular defenseman (owner 2026-10-30, research/nhl_goal_methods_absd.py): every anytime-goal
        # over at the owner's books for a PP1 player outside his team's top 3 whose opponent is missing one (hockey/project.py
        # -> markets/dout_nhl.json 'vs'; research/nhl_dout_narrow.py),
        # first price, best of Hard Rock / Novig / Kalshi, sharp-priced props only (as in the study).
        # RETIRED 2026-11-21 (owner: 'lets do the projected fixes from the audit'; research/fg_out_audit.txt, ledger 112): live Oct 30 -
        # Nov 19 won 47 vs 50.2 at the fair, -7.7% on 197 -- the study's lead didn't hold. Record kept; no new rows.
        if sport == "nhl" and not DOUT_RETIRED:
            try:
                DO = json.load(open(os.path.join(site, "markets", "dout_nhl.json"))).get("games", {})
            except (OSError, ValueError):
                DO = {}
            for gid, x in DO.items():
                st = starts.get(str(gid)) or x.get("start")
                if st and PL.when(st) <= now:
                    continue
                for nm in x.get("vs") or []:
                    e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(nm) or {}).get("goal") or {}
                    bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    fair = (e_.get("pin") or {}).get("o")
                    if not bo or fair is None:
                        continue
                    _, bk, o = max(bo)
                    e = log.setdefault(f"dout|{sport}|{gid}|{nm}", dict(sport=sport, src="dout", gid=gid, name=nm, bet="goal", book=bk, o=o,
                                                                      first=now.isoformat(), p=fair, m=fair, start=st,
                                                                      dout=", ".join(v for vs in (x.get("out") or {}).values() for v in vs)))
                    e.setdefault("start", st)
        # NFL injury watch (owner 2026-11-16, Emmett Johnson / Kenneth Walker wk 10): project.py -> markets/sit_nfl.json. grp 'q' =
        # the top 3 teammates who gain if a questionable regular sits: anytime TD and the main-line over of each stat he gains
        # (carries -> rush yds, targets -> catches + rec yds), first sighting, best of Hard Rock / Novig / Kalshi, p = our chance
        # if he sits (the scenario), pp = with him in; grp 'out' = the teammates who gain from a regular already ruled out (next
        # man up), p = our chance from the props file. Tracked, off the bets feed; not a tested rule.
        if sport == "nfl":
            try:
                SI = json.load(open(os.path.join(site, "markets", "sit_nfl.json"))).get("games", {})
            except (OSError, ValueError):
                SI = {}
            pov = lambda d, l: (None if not d else float(np.asarray(d["p"])[(d["o"] + np.arange(len(d["p"]))) > l].sum()) if "p" in d
                                else float((np.asarray(d["q"]) > l).mean()))
            TXT = {"td": "TD", "rush_yds": "rush yds", "rec_yds": "rec yds", "rec": "receptions"}

            def sit_log(grp, gid, st, nm, kind, p, pp, who, gain):
                e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(_norm(nm)) or {}).get(kind) or {}
                bo = [(dec(v[0]), b, v[0]) for b, v in (e_.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                if not bo or (kind != "td" and e_.get("l") is None):
                    return
                l = None if kind == "td" else float(e_["l"])
                pr = p(l) if callable(p) else p
                if pr is None:
                    return
                _, bk, o = max(bo)
                pin = e_.get("pin") or {}
                bet = "TD" if kind == "td" else f"over {l:g} {TXT[kind]}"
                e = log.setdefault(f"sit|{grp}|{gid}|{_norm(nm)}|{bet}", dict(sport="nfl", src="sit", grp=grp, gid=gid, name=_norm(nm), bet=bet, book=bk, o=o,
                                                                         first=now.isoformat(), p=round(pr, 4), m=pin.get("o") if pin.get("l", l) == l else None,
                                                                         pp=(round(pp(l) if callable(pp) else pp, 4) if pp is not None else e_.get("p")), who=who, gain=gain, start=st))
                e.setdefault("start", st)
            for gid, x in SI.items():
                st = starts.get(str(gid)) or x.get("start")
                if not st or PL.when(st) <= now:
                    continue
                for s_ in x.get("sit") or []:
                    for b in (s_.get("ben") or [])[:3]:
                        d_, sit_, base_ = b.get("d") or {}, b.get("sit") or {}, b.get("base") or {}
                        kinds = ["td"] + (["rush_yds"] if sit_.get("car", 0) - base_.get("car", 0) >= 1.5 else []) \
                            + (["rec", "rec_yds"] if sit_.get("tgt", 0) - base_.get("tgt", 0) >= .8 else [])
                        for k_ in kinds:
                            p_ = sit_.get("td") if k_ == "td" else (lambda l, k_=k_: pov(d_.get(k_), l))
                            sit_log("q", gid, st, b["n"], k_, p_, base_.get("td") if k_ == "td" else None, s_.get("n"),
                                    dict(car=round(sit_.get("car", 0) - base_.get("car", 0), 1), tgt=round(sit_.get("tgt", 0) - base_.get("tgt", 0), 1)))
                for who, bens in (x.get("out") or {}).items():
                    for b in sorted(bens, key=lambda b: -((b.get("c") or 0) / 2 + (b.get("t") or 0)))[:3]:
                        kinds = ["td"] + (["rush_yds"] if (b.get("c") or 0) >= 2 else []) + (["rec", "rec_yds"] if (b.get("t") or 0) >= 1 else [])
                        for k_ in kinds:
                            e_ = (((PR.get("props") or {}).get(str(gid)) or {}).get(_norm(b["n"])) or {}).get(k_) or {}
                            sit_log("out", gid, st, b["n"], k_, e_.get("p"), None, who.split("|", 1)[-1], dict(car=b.get("c"), tgt=b.get("t")))
        # NHL anytime-goal fair without Pinnacle (owner 2026-10-31, research/nhl_atg_fourbook.py): the four-book fair
        # (sharp.four_book, leaving out the book bet) beside the old exchanges' median / 1.03, on the same props; chance =
        # 50/50 with ours as the page does without Pinnacle; each first sighting with edge 5-40% at the owner's best book
        if sport == "nhl":
            for gid, G_ in (PR.get("props") or {}).items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, kinds in G_.items():
                    e_ = kinds.get("goal") or {}
                    if (e_.get("pin") or {}).get("o") is not None or e_.get("p") is None:
                        continue
                    o_ = e_.get("o") or {}
                    bo = [(dec(v[0]), b, v[0]) for b, v in o_.items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                    if not bo:
                        continue
                    _, bk, o = max(bo)
                    parts = {b: p_ for b, p_ in ((e_.get("f4") or {}).get("parts") or {}).items() if b != bk}
                    ex = sorted(1 / dec(v[0]) for b, v in o_.items() if b in ("Novig", "Kalshi", "Polymarket", "Poly US", "ProphetX") and isinstance(v, list) and v and v[0] is not None)
                    fairs = {"f4": 1 / (1 + math.exp(-sum(math.log(p_ / (1 - p_)) for p_ in parts.values()) / len(parts))) if parts else None,
                             "fx": float(np.median(ex)) / 1.03 if ex else None}
                    for src_, fair in fairs.items():
                        if fair is None:
                            continue
                        q = .5 * e_["p"] + .5 * fair
                        if not .05 <= q * dec(o) - 1 <= .40:
                            continue
                        e = log.setdefault(f"{src_}|{sport}|{gid}|{nm}", dict(sport=sport, src=src_, gid=gid, name=nm, bet="goal", book=bk, o=o,
                                                                            first=now.isoformat(), p=round(q, 4), m=round(fair, 4), start=st))
                        e.setdefault("start", st)
        # NHL first goal scorer (owner 2026-11-06, a Discord idea: 'when Bovada and FD sit above the market at similar odds';
        # sharp.fg_nhl -> markets/fg_nhl.json): every FanDuel price, its last pregame price (baseline); and each first sighting
        # of FD and Bovada at the same odds, both longer than the median of the other books (3+) by any amount (owner 2026-11-06:
        # 'doesnt have to be 10% just more and the same value'). Neither is the owner's book, so both stay off the bets feed.
        if sport == "nhl":
            try:
                FG = json.load(open(os.path.join(site, "markets", "fg_nhl.json"))).get("games") or {}
            except (OSError, ValueError):
                FG = {}
            for k_ in [k_ for k_ in log if k_.startswith("fg|fdbv|")]:   # the retired median version (a few hours on Nov 6)
                del log[k_]
            for gid, G_ in FG.items():
                st = G_.get("start")
                if not st or PL.when(st) <= now:
                    continue
                # each book's prices over its own field (books listing 80%+ of it), x .985 (no goal through OT) -- the screener's
                # first-goal fair; used for the narrowed rule below (owner 2026-11-07: 'narrow down the nhl fgs')
                PLY = G_.get("players") or {}
                cnt_, tot_ = {}, {}
                for x_ in PLY.values():
                    for b_, v_ in (x_.get("o") or {}).items():
                        cnt_[b_] = cnt_.get(b_, 0) + 1; tot_[b_] = tot_.get(b_, 0) + 1 / dec(v_)
                mx_ = max(cnt_.values()) if cnt_ else 0
                okb = {b_ for b_, n_ in cnt_.items() if n_ >= .8 * mx_}
                for nm, x in PLY.items():
                    o_ = x.get("o") or {}
                    if "FD" in o_:
                        e = log.setdefault(f"fg|all|{gid}|{nm}", dict(sport=sport, src="fg", grp="all", gid=gid, name=nm, bet="first goal", first=now.isoformat(), start=st))
                        e.update(book="FD", o=o_["FD"], p=x.get("p"))
                    # FD + Bovada versions RETIRED 2026-11-21 (research/fg_out_audit.txt, ledger 109): 'longer than every other book'
                    # matched 2,214 of 3,319 FanDuel prices (two in three) and returned -22.8% vs the baseline's -23.8% -- it picks
                    # nothing out; the narrowed version -9.5% on 430. Our first-goal chance matched results (93 won vs 93.7) and the
                    # field hold (~29%) is the problem. Records kept; only the baseline keeps logging.
                    if FG_RETIRED or "FD" not in o_ or "Bovada" not in o_ or o_["FD"] != o_["Bovada"]:
                        continue
                    # owner 2026-11-06 'change it': FD = Bovada and longer than EVERY other book (the median version matched 87 of 113);
                    # 'for 5000 and above we are looking for three books at a higher price that agree': +5000 and up needs a third
                    # book at that same price. Books at FD's price join the group; every book outside it must be shorter.
                    fd_ = 1 / dec(o_["FD"])
                    same = [b for b, v in o_.items() if v == o_["FD"]]
                    rest = [1 / dec(v) for b, v in o_.items() if v != o_["FD"]]
                    if len(rest) < 3 or len(same) < (3 if o_["FD"] >= 5000 else 2):
                        continue
                    med = float(np.median(rest))
                    if fd_ < min(rest):
                        bk, o = "FD", o_["FD"]
                        log.setdefault(f"fg|fdtop|{gid}|{nm}", dict(sport=sport, src="fg", grp="fdtop", gid=gid, name=nm, bet="first goal", book=bk, o=o,
                                                                  first=now.isoformat(), m=round(med, 4), p=x.get("p"), hr=o_.get("Hard Rock"), start=st))
                        # narrowed (research/nhl_fg_narrow.py, anytime-goal proxy Oct 12 - Nov 5): inside the FD + stand-in shape,
                        # our chance 3+ pts over the fair returned +139% on 13 (base) / +30% on 77 (loose), both halves -- small.
                        # Here: our first-goal chance (p) at least 1.15x the other books' normalized fair (the same relative gap)
                        fo = [.985 * (1 / dec(v_)) / tot_[b_] for b_, v_ in o_.items() if b_ in okb and b_ not in same]
                        if x.get("p") is not None and len(fo) >= 3 and x["p"] >= 1.15 * float(np.median(fo)):
                            log.setdefault(f"fg|fdtop_m|{gid}|{nm}", dict(sport=sport, src="fg", grp="fdtop_m", gid=gid, name=nm, bet="first goal", book=bk, o=o,
                                                                        first=now.isoformat(), m=round(float(np.median(fo)), 4), p=x.get("p"), hr=o_.get("Hard Rock"), start=st))
            # Kalshi first goal (owner 2026-11-21 'Yes'; research/nhl_fg_kalshi_live.py + .txt, ledger 114): every listed skater's
            # Kalshi first-goal quote (live_nhl.json k 'first_goal'), priced at the ask + fee (o, American; the raw ask / bid kept
            # as ya / yb for a no-fee read). Baseline = every ask, its latest pregame price (grp 'all', book Kalshi: off the bets feed
            # like the FanDuel baseline). 'kedge' = our first-goal chance 30%+ over the ask (no fee: the study's rule; at the last
            # pregame quote it won 7 of 312 vs 6.3 priced, +55%, halves +160 / +21, 2026-27 only -- a lead). Judged at the LAST
            # pregame quote like the study: the row follows the latest price while it qualifies and is dropped if it stops qualifying
            # before the start.
            # 2026-12-13 (owner 'yes do both' after the skeptic's fail, research/team/reviews/nhl_kalshi_first_goal.md): the stored
            # ask was often a dust order (70% of the 30%+ picks had under 1 contract at it; a $10 order filled at 1.34x), so 'kedge'
            # is retired and 'kfill' judges the same rule at the price a $10 order fills at (markets.py live rows y10; skipped when
            # the book can't fill $10, yt; only files written with the fill, top-level 'fill').
            try:
                LVJ = json.load(open(os.path.join(site, "markets", "live_nhl.json")))
            except (OSError, ValueError):
                LVJ = {}
            LVF, FILL = LVJ.get("rows") or [], bool(LVJ.get("fill"))
            for r in LVF:
                if r.get("s") != "kalshi" or r.get("k") != "first_goal" or not r.get("n") or r.get("ya") is None or r.get("yb") is None:
                    continue
                ya, st = float(r["ya"]), r.get("start")
                if not 0 < ya < 1 or not st or PL.when(st) <= now:
                    continue
                gid, nm = str(r["g"]), _norm(r["n"])
                q = ya + .07 * ya * (1 - ya)
                o = round(-100 * q / (1 - q) if q >= .5 else 100 * (1 - q) / q)
                pm = (r.get("p") or {}).get("model")
                base = dict(sport=sport, src="fg", gid=gid, name=nm, bet="first goal", book="Kalshi", start=st)
                e = log.setdefault(f"fg|kall|{gid}|{nm}", dict(base, grp="all", first=now.isoformat()))
                e.update(o=o, ya=ya, yb=float(r["yb"]), p=pm)
                kk = f"fg|kedge|{gid}|{nm}"
                if kk in log and log[kk].get("res") is None:              # retired 2026-12-13: games not started yet drop out
                    del log[kk]
                kf, f10 = f"fg|kfill|{gid}|{nm}", float(r.get("y10", ya))
                if FILL and r.get("yt") is None and pm is not None and 0 < f10 < 1 and pm / f10 - 1 >= .30:
                    qf = f10 + .07 * f10 * (1 - f10)
                    e = log.setdefault(kf, dict(base, grp="kfill", first=now.isoformat()))
                    e.update(o=round(-100 * qf / (1 - qf) if qf >= .5 else 100 * (1 - qf) / qf), ya=ya, yb=float(r["yb"]), f10=f10, p=pm)
                elif kf in log and log[kf].get("res") is None:
                    del log[kf]
        # NBA first basket (owner 2026-11-06, research/pbp_factors.py: who scores first is far flatter than scoring share --
        # centers and the 4th / 5th scoring starter score first more than their share; sharp.fb_nba -> markets/fb_nba.json). The best
        # price across every book for each player (its latest pregame price): every player (baseline), centers + the 4th / 5th
        # projected scorer among the starters (the study's cheap side), and our flat model 10%+ over that price (first sighting).
        # Not the owner's books (Hard Rock aside), so all stay off the bets feed.
        if sport == "nba":
            try:
                FB = json.load(open(os.path.join(site, "markets", "fb_nba.json"))).get("games") or {}
            except (OSError, ValueError):
                FB = {}
            try:                                             # the model (nba/firstbasket.py, owner 2026-11-07), freshest chance
                FBM = json.load(open(os.path.join(site, "markets", "fb_model_nba.json"))).get("games") or {}
            except (OSError, ValueError):
                FBM = {}
            for gid, G_ in FB.items():
                st = G_.get("start")
                if not st or PL.when(st) <= now:
                    continue
                for nm, x in (G_.get("players") or {}).items():
                    o_ = {b: v for b, v in (x.get("o") or {}).items() if v is not None}
                    if not o_:
                        continue
                    bk = max(o_, key=lambda b: dec(o_[b])); o = o_[bk]
                    mx_ = (FBM.get(str(gid)) or {}).get(nm)
                    if mx_:
                        x = dict(x, p=mx_["p"], r=mx_.get("r"), c=mx_.get("c"), j=mx_.get("j"), s1=mx_.get("s1"))
                    # which model priced the row (owner 2026-11-08: old flat rows and the model's were mixed): 'model' = nba/firstbasket.py,
                    # 'flat' = sharp._fb_ours fallback; j / s1 stored on every row so the 30-day read can split them
                    mdl = "model" if mx_ else "flat"
                    base = dict(sport=sport, src="fb", gid=gid, name=nm, bet="first basket", start=st, mdl=mdl)
                    e = log.setdefault(f"fb|all|{gid}|{nm}", dict(base, grp="all", first=now.isoformat()))
                    e.update(book=bk, o=o, p=x.get("p"), m=x.get("p"), hr=o_.get("Hard Rock"), r=x.get("r"), c=x.get("c"), j=x.get("j"), s1=x.get("s1"), mdl=mdl)
                    # 'low' and 'open' RETIRED 2026-11-21 (research/fg_out_audit.txt, ledger 110): centers won 4 of 121 (13.7
                    # expected), projected jumpers 6 of 145 (17.1); -29% / -38%. Records kept.
                    if not FB_RETIRED and (x.get("r") in (4, 5) or x.get("c")):
                        e = log.setdefault(f"fb|low|{gid}|{nm}", dict(base, grp="low", first=now.isoformat()))
                        e.update(book=bk, o=o, p=x.get("p"), m=x.get("p"), hr=o_.get("Hard Rock"), r=x.get("r"), c=x.get("c"), j=x.get("j"), s1=x.get("s1"), mdl=mdl)
                    # from 2026-11-07 the model replaces the flat one: 'edge' (flat) stops; its record stays on the Profit page
                    if mx_ and x["p"] * dec(o) - 1 >= .10:
                        log.setdefault(f"fb|medge|{gid}|{nm}", dict(base, grp="medge", first=now.isoformat(), book=bk, o=o, p=x["p"], m=x["p"],
                                                                    hr=o_.get("Hard Rock"), r=x.get("r"), c=x.get("c"), j=x.get("j")))
                    own = [b for b in ("Hard Rock", "Novig", "Kalshi") if b in o_]
                    if mx_ and own:
                        bo = max(own, key=lambda b: dec(o_[b]))
                        if x["p"] * dec(o_[bo]) - 1 >= .10:
                            log.setdefault(f"fb|mown|{gid}|{nm}", dict(base, grp="mown", first=now.isoformat(), book=bo, o=o_[bo], p=x["p"], m=x["p"],
                                                                       r=x.get("r"), c=x.get("c"), j=x.get("j")))
                    if not FB_RETIRED and mx_ and (x.get("j") or (x.get("s1") or 0) >= .3):
                        e = log.setdefault(f"fb|open|{gid}|{nm}", dict(base, grp="open", first=now.isoformat()))
                        e.update(book=bk, o=o, p=x["p"], m=x["p"], hr=o_.get("Hard Rock"), r=x.get("r"), c=x.get("c"), j=x.get("j"), s1=x.get("s1"), mdl=mdl)
        # NHL 2+ goals (owner 2026-11-06: 'start tracking 2+ goals to see if we can find an edge'; sharp.fg_nhl -> g2_nhl.json, Kalshi
        # 2+ rungs from live_nhl.json at the ask + 7% fee, 4c-or-less spread). No sharp book prices it, so the fair = each other
        # source's price with that book's own hold taken out (its anytime-goal price vs the anytime fair -- Pinnacle else four books
        # -- the median logit gap over the slate, 5+ players; Kalshi = its mid), median of 2+ sources, leaving out the book bet.
        # chance = 50/50 ours (Poisson from our anytime chance) + that fair. Baseline: the best of Hard Rock / Novig / Kalshi, its
        # latest pregame price (off the bets feed); edge: first sighting at 5-40%.
        if sport == "nhl":
            try:
                G2 = json.load(open(os.path.join(site, "markets", "g2_nhl.json"))).get("games") or {}
            except (OSError, ValueError):
                G2 = {}
            try:
                LV2 = json.load(open(os.path.join(site, "markets", "live_nhl.json"))).get("rows") or []
            except (OSError, ValueError):
                LV2 = []
            lg_ = lambda q: math.log(q / (1 - q))
            sg_ = lambda z: 1 / (1 + math.exp(-z))
            kal = {}
            for r in LV2:
                if r.get("s") == "kalshi" and r.get("k") == "goal" and r.get("l") is not None and abs(float(r["l"]) - 1.5) < 1e-9 \
                        and r.get("n") and r.get("ya") and r.get("yb") is not None and r["ya"] - r["yb"] <= .04 and .01 < r["ya"] < .99 \
                        and r.get("yt") is None:
                    f10 = float(r.get("y10", r["ya"]))         # the price a $10 order fills at (2026-12-13: the best ask can be dust)
                    q = f10 + .07 * f10 * (1 - f10)
                    kal[(str(r["g"]), _norm(r["n"]))] = (round(-100 * q / (1 - q) if q >= .5 else 100 * (1 - q) / q), (r["ya"] + r["yb"]) / 2,
                                                        (r.get("p") or {}).get("model"))
            k1 = {(str(r["g"]), _norm(r["n"])): ((r["ya"] + r["yb"]) / 2, (r.get("p") or {}).get("model")) for r in LV2
                  if r.get("s") == "kalshi" and r.get("k") == "goal" and (r.get("l") or .5) < 1 and r.get("n") and r.get("ya")
                  and r.get("yb") is not None and r["ya"] - r["yb"] <= .04}       # Kalshi 1+ mid: the anytime fair when no book has one
            kal = {key: v + k1.get(key, (None, None)) for key, v in kal.items()}
            gaps = {}                                   # each book's hold: logit(its anytime Yes) - logit(the anytime fair)
            for gid, ps in (PR.get("props") or {}).items():
                for nm, ks in ps.items():
                    e_ = ks.get("goal") or {}
                    fa = (e_.get("pin") or {}).get("o") or (e_.get("f4") or {}).get("o")
                    if not fa or not 0 < fa < 1:
                        continue
                    for b, v in (e_.get("o") or {}).items():
                        if isinstance(v, list) and v and v[0] is not None:
                            gaps.setdefault(b, []).append(lg_(1 / dec(v[0])) - lg_(fa))
            hold = {b: float(np.median(v)) for b, v in gaps.items() if len(v) >= 5}
            G2NOW = {}                                  # every player's current 2+ goals status -> markets/g2now_nhl.json (NHL page chips)
            for gid, G_ in G2.items():
                st = G_.get("start")
                if not st or PL.when(st) <= now:
                    continue
                pls = dict(G_.get("players") or {})
                for (g_, nm) in kal:
                    if g_ == str(gid):
                        pls.setdefault(nm, {"o": {}, "p": {}})
                for nm, x in pls.items():
                    o2 = dict((x.get("o") or {}).get("1.5") or {})
                    k_ = kal.get((str(gid), nm))
                    if k_:
                        o2["Kalshi"] = k_[0]
                    p2 = (x.get("p") or {}).get("1.5")
                    if p2 is None and k_:
                        p2 = k_[2]
                    src = {b: sg_(lg_(1 / dec(v)) - hold[b]) for b, v in o2.items() if b in hold and b != "Kalshi"}
                    if k_:
                        src["Kalshi"] = k_[1]
                    mine = [(dec(o2[b]), b) for b in ("Hard Rock", "Novig", "Kalshi") if b in o2]
                    if not mine:
                        continue
                    d_, bk = max(mine)
                    e = log.setdefault(f"g2|all|{gid}|{nm}", dict(sport=sport, src="g2", grp="all", gid=gid, name=nm, bet="2+ goals", first=now.isoformat(), start=st))
                    e.update(book=bk, o=o2[bk], p=p2)
                    # chance (owner 2026-11-06 'fix the goals issue'; research/nhl_two_goals.py): the Poisson link from the anytime
                    # chance is right -- 101,185 walk-forward skater-games scored 2+ at 1.69% vs 1.73% Poisson, every season and band,
                    # NB / logistic no better; Kalshi's own 2+ mids = Poisson of its 1+ mids (48 players, ratio 0.99). The gap vs the
                    # books was our anytime chance, so: anytime anchored like every NHL goal edge (WPIN .2 ours + .8 Pinnacle, else
                    # four books, else Kalshi's 1+ mid), then Poisson. 'm' = Poisson of the anytime fair; 'mb' = the books' own 2+ fair.
                    e1 = ((PR.get("props") or {}).get(str(gid)) or {}).get(nm, {}).get("goal") or {}
                    fa = (e1.get("pin") or {}).get("o") or (e1.get("f4") or {}).get("o") or (k_[3] if k_ else None)
                    p1 = e1.get("p") if e1.get("p") is not None else (k_[4] if k_ else None)
                    if fa is None or p1 is None or not (0 < fa < 1 and 0 < p1 < 1):
                        continue
                    two = lambda q: 1 - (1 - q) * (1 - math.log(1 - q))
                    ch, fair = two(.2 * p1 + .8 * fa), two(fa); edge = ch * d_ - 1
                    G2NOW.setdefault(str(gid), {})[nm] = dict(b=bk, o=o2[bk], c=round(ch, 4), e=round(edge, 4), ok=int(.05 <= edge <= .40))
                    oth = [q for b, q in src.items() if b != bk]
                    if .05 <= edge <= .40:
                        log.setdefault(f"g2|edge|{gid}|{nm}", dict(sport=sport, src="g2", grp="edge", gid=gid, name=nm, bet="2+ goals", book=bk, o=o2[bk],
                                                                  first=now.isoformat(), p=round(ch, 4), m=round(fair, 4), ours=p2, a1=round(.2 * p1 + .8 * fa, 4),
                                                                  mb=round(float(np.median(oth)), 4) if len(oth) >= 2 else None, start=st))
            try:
                json.dump(dict(t=now.isoformat(timespec="seconds"), games=G2NOW), open(os.path.join(site, "markets", "g2now_nhl.json"), "w"), separators=(",", ":"))
            except OSError:
                pass
        # NHL shots on goal: the NBA threes rule's recipe on the sportsbooks' shot lines (owner 2026-12-09: 'I want to build a sog
        # model in addition to the goals model' -> 'Lets try to form a system like we have for threes'; research/nhl_sog_rule.py +
        # .txt, ledger 126). Every shots line a player has at Hard Rock / Novig: fair = the median two-way no-vig of the OTHER books
        # at that line (2+), recalibrated (logit -.0180 + 1.0386 logit fair), moved .288 toward ours (the props 'p' at that line,
        # hockey/sog.py) in log-odds; edge = chance x price - 1; per player-game his best edge over lines and the two books, 5-60%.
        # Fit on Oct 13 - Nov 15, judged once on Nov 16 - Dec 8: +35% on 55 (halves +34 / +37, won 30 vs 22.7 priced; outcomes drawn
        # from the fair beat it 3.8% of the time) -- but the search stretch was flat (+0.7% on 75) and the twin without ours (grp
        # 'price': w 0, logit -.0348 + 1.0532 logit fair) did as well (+37% on 64): a lead. Judged at the LAST pregame price like the
        # study: each row follows his current best pick while one qualifies and is dropped if none does before the start. Every
        # line's numbers -> markets/sogrule_nhl.json (a live-branch file: NHL Shots tab board, screener tag).
        if sport == "nhl":
            lgc = lambda q: math.log(min(max(q, .01), .99) / (1 - min(max(q, .01), .99)))
            sgz = lambda z: 1 / (1 + math.exp(-z))
            P0 = lambda v: v[0] if isinstance(v, list) and v else (v if isinstance(v, (int, float)) else None)
            SOGNOW = {}
            for gid, G_ in (PR.get("props") or {}).items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, ks in G_.items():
                    lines = {}                                   # line -> {'o': {book: odds}, 'u': {...}, 'p': ours}
                    for k, e_ in ks.items():
                        if not str(k).startswith("sog") or not isinstance(e_, dict) or e_.get("l") is None:
                            continue
                        sp = [(float(e_["l"]), e_)]
                        for la, a in (e_.get("a") or {}).items():
                            try:
                                sp.append((float(la), a))
                            except ValueError:
                                pass
                        for l_, a in sp:
                            x = lines.setdefault(l_, {"o": {}, "u": {}, "p": None})
                            for sd in ("o", "u"):
                                for b, v in (a.get(sd) or {}).items():
                                    if P0(v) is not None:
                                        x[sd].setdefault(b, P0(v))
                            if x["p"] is None and a.get("p") is not None:
                                x["p"] = a["p"]
                    out_, best, best0 = {}, None, None
                    for l_, x in sorted(lines.items()):
                        nv = {b: (1 / dec(x["o"][b])) / ((1 / dec(x["o"][b])) + (1 / dec(x["u"][b]))) for b in set(x["o"]) & set(x["u"]) if b != "Kalshi"}
                        med = lambda v: (v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2)
                        rec = {"p": x["p"], "f": round(med(sorted(nv.values())), 4) if len(nv) >= 2 else None, "b": {}}
                        for bk in ("Hard Rock", "Novig"):
                            if bk not in x["o"] or x["p"] is None:
                                continue
                            oth = sorted(v for b, v in nv.items() if b != bk)
                            if len(oth) < 2:
                                continue
                            fo = med(oth); d_ = dec(x["o"][bk])
                            mk = -.0180 + 1.0386 * lgc(fo)
                            q = sgz(mk + .288 * (lgc(x["p"]) - mk)); q0 = sgz(-.0348 + 1.0532 * lgc(fo))
                            rec["b"][bk] = [x["o"][bk], round(q, 4), round(q * d_ - 1, 4), round(fo, 4)]
                            if .05 <= q * d_ - 1 <= .60 and (best is None or q * d_ > best[0]):
                                best = (q * d_, l_, bk, x["o"][bk], q, fo)
                            if .05 <= q0 * d_ - 1 <= .60 and (best0 is None or q0 * d_ > best0[0]):
                                best0 = (q0 * d_, l_, bk, x["o"][bk], q0, fo)
                        if rec["b"] or rec["f"] is not None:
                            out_[f"{l_:g}"] = rec
                    if out_:
                        SOGNOW.setdefault(str(gid), {})[nm] = dict(L=out_, pk=[f"{best[1]:g}", best[2]] if best else None)
                    for grp, bb in (("rule", best), ("price", best0)):
                        kk = f"sogr|{grp}|{gid}|{nm}"
                        if bb:
                            e = log.setdefault(kk, dict(sport=sport, src="sogr", grp=grp, gid=gid, name=nm, first=now.isoformat(), start=st))
                            e.update(bet=f"over {bb[1]:g} shots", book=bb[2], o=bb[3], p=round(bb[4], 4),
                                     m=round(sgz(-.0348 + 1.0532 * lgc(bb[5])), 4), ours=lines[bb[1]]["p"])
                        elif kk in log and log[kk].get("res") is None:
                            del log[kk]
            try:
                json.dump(dict(t=now.isoformat(timespec="seconds"), games=SOGNOW), open(os.path.join(site, "markets", "sogrule_nhl.json"), "w"), separators=(",", ":"))
            except OSError:
                pass
        # NBA double / triple-doubles (owner 2026-10-27: 'yes' to grading them; sharp.oa_nba_ddtd -> markets/ddtd_nba.json):
        # every Yes at the owner's best book, its last pregame price (baseline, kept off the bets feed), and each first
        # sighting with an edge 5-40% (chance = 5% ours + 95% the books' fair, the screener's NBA weight)
        if sport == "nba":
            try:
                DT = json.load(open(os.path.join(site, "markets", "ddtd_nba.json"))).get("props", {})
            except (OSError, ValueError):
                DT = {}
            for gid, ps in DT.items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, ks in ps.items():
                    for kind, x in ks.items():
                        fair = (x.get("pin") or {}).get("o")
                        bo = [(dec(v[0]), b, v[0]) for b, v in (x.get("o") or {}).items() if b in ("Hard Rock", "Novig", "Kalshi") and isinstance(v, list) and v and v[0] is not None]
                        if fair is None or not bo:
                            continue
                        _, bk, o = max(bo)
                        bet = "double-double" if kind == "dd" else "triple-double"
                        q = .05 * x["p"] + .95 * fair if x.get("p") is not None else fair
                        e = log.setdefault(f"ddtd|all|{gid}|{nm}|{kind}", dict(sport=sport, src="ddtd", grp="all", gid=gid, name=nm, bet=bet, first=now.isoformat(), start=st))
                        e.update(book=bk, o=o, p=round(q, 4), m=fair)                    # latest pregame price
                        if .05 <= q * dec(o) - 1 <= .40:
                            log.setdefault(f"ddtd|edge|{gid}|{nm}|{kind}", dict(sport=sport, src="ddtd", grp="edge", gid=gid, name=nm, bet=bet, book=bk, o=o,
                                                                                first=now.isoformat(), p=round(q, 4), m=fair, ours=x.get("p"), start=st))
                        # our sims alone vs the price, double-doubles only (owner 2026-11-04 after research/nba_ddtd_market.py: Kalshi
                        # KXNBA2D Jan 2026 - now, our raw chance 5%+ over the ask with fee +26% on 286, -9 / +16 / +107 / +90% by half,
                        # z ~+1.9; the market-anchored blend almost never fires; triple-doubles lost every way): first sighting, Kalshi
                        # and Hard Rock / Novig apart, edge 5-60%. Breaks the no-raw-model-edges rule, so tracked only.
                        pr = x.get("pr", x.get("p"))
                        if kind == "dd" and pr is not None:
                            for grp, bks in (("raw_k", ("Kalshi",)), ("raw_b", ("Hard Rock", "Novig"))):
                                bb = [t for t in bo if t[1] in bks]
                                if not bb:
                                    continue
                                d_, bk2, o2 = max(bb)
                                if .05 <= pr * d_ - 1 <= .60:
                                    log.setdefault(f"ddtd|{grp}|{gid}|{nm}|{kind}", dict(sport=sport, src="ddtd", grp=grp, gid=gid, name=nm, bet=bet, book=bk2, o=o2,
                                                                                        first=now.isoformat(), p=pr, m=fair, ours=pr, start=st))
        # NBA Novig rungs under the multi-book fair (owner 2026-11-03, research/ladder_multibook.py: Novig +73% on 120 at 10%+,
        # both halves, a lead): every rung above the main line with a Novig price, fair from 2+ other sources (multi_fair, Novig
        # left out), chance = 30% ours + 70% that fair, edge 10-40%; the best rung per player-stat at its first sighting
        if sport == "nba":
            try:
                LV = json.load(open(os.path.join(site, "markets", "live_nba.json"))).get("rows") or []
            except (OSError, ValueError):
                LV = []
            KM = {(str(r.get("g")), PL.jsnorm(r.get("n") or ""), r.get("k"), float(r["l"])): (r["ya"] + r["yb"]) / 2 for r in LV
                  if r.get("s") == "kalshi" and r.get("l") is not None and r.get("ya") and r.get("yb") is not None and r["ya"] - r["yb"] <= .05}
            for gid, G_ in (PR.get("props") or {}).items():
                st = starts.get(str(gid))
                if not st or PL.when(st) <= now:
                    continue
                for nm, kinds in G_.items():
                    for k, lab in MB_KINDS.items():
                        e_ = kinds.get(k) or {}
                        if e_.get("l") is None:
                            continue
                        best = None
                        for ls, a in (e_.get("a") or {}).items():
                            try:
                                lf = float(ls)
                            except ValueError:
                                continue
                            nv = (a.get("o") or {}).get("Novig")
                            if lf <= e_["l"] or not nv or nv[0] is None:
                                continue
                            f, n = multi_fair(e_, ls, "Novig", KM.get((str(gid), nm, k, lf)))
                            if f is None or n < 2:
                                continue
                            q = .3 * a["p"] + .7 * f if a.get("p") is not None else f
                            ed = q * dec(nv[0]) - 1
                            if .10 <= ed <= .40 and (best is None or ed > best[0]):
                                best = (ed, lf, nv[0], q, f, n)
                        if best:
                            e = log.setdefault(f"mbook|{sport}|{gid}|{nm}|{k}", dict(sport=sport, src="mbook", gid=gid, name=nm, bet=f"over {best[1]:g} {lab}",
                                                                                     book="Novig", o=best[2], first=now.isoformat(), p=round(best[3], 4),
                                                                                     m=round(best[4], 4), nsrc=best[5], start=st))
                            e.setdefault("start", st)
        # liquidity-consensus tags (sharp.lc_tags): logged and graded the same way, as their own category
        for gid, tg in (FL.get("lc") or {}).items():
            st = starts.get(str(gid))
            if st and PL.when(st) <= now:
                continue
            for nm, v in tg.items():
                if not isinstance(v, dict) or v.get("o") is None:
                    continue
                e = log.setdefault(f"lc|{sport}|{gid}|{nm}|{v['b']}", dict(sport=sport, src="lc", gid=gid, name=nm, bet=v["b"], book=v["k"], o=v["o"],
                                                                         first=now.isoformat(), p=v.get("q"), m=v.get("m"), start=st))
                e.setdefault("start", st)
        # closing price: the tagged book's current price for that bet, until the game starts
        for key, e in log.items():
            if e["sport"] != sport or e.get("res") is not None:
                continue
            if e.get("start") and PL.when(e["start"]) <= now or e.get("src") == "mbook":         # alt rungs: the main-line price is no close
                continue
            L = _tag_leg(sport, e["bet"])
            kind = {"td": "td", "goal": "goal"}.get(L["kind"], L["kind"]) if L else None
            x = (((PR.get("props") or {}).get(str(e["gid"])) or {}).get(e["name"]) or {}).get(kind) if kind else None
            # the close at the SAME line (quant audit 2026-11-11: alt-line bets were compared with the main line's close --
            # off-market 77%, openers 53%, 2+ goals 30%, moves 14% of closes were another line); no price there = no close
            if x and L.get("line") is not None:
                ln = float(L["line"])
                at = x if abs(float(x.get("l") if x.get("l") is not None else .5) - ln) < 1e-9 else \
                    next((a for la, a in (x.get("a") or {}).items() if abs(float(la) - ln) < 1e-9), None)
                book = ((at or {}).get("o" if L["side"] == "o" else "u") or {}).get(e["book"])
                if book and book[0] is not None:
                    e["close"] = book[0]
                    e["close_t"] = now.isoformat()
                    e["close_l"] = ln
                elif e.get("close") is not None and e.get("close_l") is None:
                    e.pop("close", None); e.pop("close_t", None)          # an old main-line close on an alt bet
        # settle started tags from box scores
        for key, e in log.items():
            if e["sport"] != sport or e.get("res") is not None or not e.get("start") or PL.when(e["start"]) > now - dt.timedelta(hours=3):
                continue
            L = _tag_leg(sport, e["bet"])
            if not L:
                e["res"] = "V"
                continue
            try:
                g = PL.game_for(sport, e["gid"], e["start"])
            except Exception:                                                   # noqa: BLE001
                g = None
            if g:
                e["res"] = PL.settle(dict(L, name=e["name"]), g)
    json.dump(log, open(fp, "w"), separators=(",", ":"))
    print(f"profit tags: {len(log)} logged, {sum(1 for e in log.values() if e.get('res') in ('W', 'L'))} settled")
    try:                                   # the home page's best bets (owner 2026-11-30)
        best_bets(log, now)
    except Exception as e:                 # noqa: BLE001  (display only: never fail the tags step)
        print(f"best bets: skipped ({type(e).__name__}: {e})")


# ---------------------------------------------------------------- page
def _kmid(cost, src):
    """Kalshi's own chance behind a fee-in cost (cost = P + .07 P (1 - P)); Polymarket has no fee."""
    if cost is None or src != "kalshi":
        return cost
    a = .07; b = -(1 + a)
    return (-(b) - math.sqrt(b * b - 4 * a * cost)) / (2 * a)


def _skill(q, mk, y):
    """Skill vs market (owner 2026-11-06: 'do it' after 'would r squared help'): 1 - Brier(our chance) / Brier(the market's
    chance at the same bet). Above 0 = our chance forecast these bets better than the price did; 0 = same as the market
    (rules whose chance is the market fair); below 0 = the market knew more. R-squared for yes / no bets, scored against
    the price instead of the average."""
    ok = [(a, b, c) for a, b, c in zip(q, mk, y) if a is not None and b is not None and c is not None and a == a and b == b and c == c]
    if len(ok) < 30:
        return None
    A = np.asarray(ok, float)
    bm = float(((A[:, 1] - A[:, 2]) ** 2).mean())
    if bm <= 0:
        return None
    d = (A[:, 0] - A[:, 2]) ** 2 - (A[:, 1] - A[:, 2]) ** 2          # per-bet Brier difference (negative = ours better)
    same = bool(np.allclose(A[:, 0], A[:, 1], atol=5e-4))
    se = float(d.std(ddof=1) / math.sqrt(len(d))) / bm if len(d) > 1 else None
    return dict(skill=round(-float(d.mean()) / bm, 4), skill_se=None if se is None else round(se, 4), skill_n=len(ok), skill_same=same)


def _cl_se(a, days):
    """SE of the mean return clustered by day (quant audit 2026-11-11: bets on one day win and lose together -- design effect
    ~3-3.6, so the plain SE was ~1.9x too narrow). Falls back to the plain SE with fewer than 5 days."""
    n = len(a)
    if days is None or len(set(days)) < 5:
        return float(a.std(ddof=1)) / math.sqrt(n) if n > 1 else None
    m = a.mean()
    g = pd.Series(a - m).groupby(np.asarray(days)).sum()
    G = len(g)
    return math.sqrt(G / (G - 1) * float((g ** 2).sum())) / n


def _stats(pnl, clv=None, q=None, mk=None, y=None, days=None):
    n = len(pnl)
    if not n:
        return None
    a = np.asarray(pnl, float)
    roi = float(a.mean())
    se = _cl_se(a, days) if n > 1 else None
    moe = 1.96 * se if se else None
    out = dict(n=n, won=int((a > 0).sum()), units=round(float(a.sum()), 2), roi=round(roi, 4), moe=None if moe is None else round(moe, 4))
    if se:
        out["z"] = round(roi / se, 2)
        out["p1"] = round(float(1 - 0.5 * (1 + math.erf(roi / se / math.sqrt(2)))), 5)   # one-sided: is it really positive?
    c = None if clv is None else np.asarray([x for x in clv if x is not None and x == x], float)    # x == x drops NaN
    if c is not None and len(c):
        out.update(clv=round(float(c.mean()), 4), clv_beat=round(float((c > 0).mean()), 3), clv_n=int(len(c)),
                   clv_z=round(float(c.mean() / (c.std(ddof=1) / math.sqrt(len(c)))), 2) if len(c) > 1 and c.std(ddof=1) > 0 else None)
    if n < 30:
        v = "too early"
    elif moe is not None and roi - moe > 0:
        v = "proven"
    elif moe is not None and roi + moe < 0:
        v = "losing"
    elif out.get("clv_z") is not None and out["clv"] > 0 and out["clv_z"] >= 2:
        v = "promising"
    else:
        v = "unproven"
    out["verdict"] = v
    if q is not None:
        sk = _skill(q, mk, y)
        if sk:
            out.update(sk)
    return out


BH_FDR = .10                                          # Benjamini-Hochberg false-discovery rate for 'proven'
CLOSE_MAIN_SRC = {"value", "lc", "f4", "fx", "dry", "due", "dout", "tl", "pp1t3", "arch3"}   # tags that are main-line bets (old closes valid)
TRACKED = ["NHL anytime goals (top 3)", "NFL player props", "NBA player props", "MLB home runs (VALUE)"]
TRACK_SINCE = "Oct 18"


# ---------------------------------------------------------------- does a rule hold up (owner 2026-11-14: 'can we also split by time of day' -> 'do both')
# Every rule's record split two ways: by date (h1 = the earlier half of its bet days, the cut builder.py / traits.py use) and by the
# game's Eastern start (research/time_of_day.py: day before 6 PM, evening 6-8:59 PM, late 9 PM+). A slot needs 20+ bets to count.
# First read (2026-11-14): 14 of 101 rules up in both date halves, 1 of them up in every slot; NFL day games +6.9% vs night -10.4%,
# NBA evening -10.0% vs late -24.1% (each bet once).
TOD_SLOTS, TOD_MIN = ("day", "eve", "late"), 20
_T_MAX = dt.datetime.max.replace(tzinfo=dt.timezone.utc)


def _tparse(ts):
    try:
        t = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def tod_slot(ts):
    """'day' / 'eve' / 'late' from a start time, by its Eastern clock time; None if unknown."""
    t = _tparse(ts) if ts else None
    if t is None:
        return None
    t = t.astimezone(ET)
    h = t.hour + t.minute / 60
    return "day" if h < 18 else "eve" if h < 21 else "late"


def _holds(y):
    """{hv: [h1, h2, cut], tod: {slot: [n, return]}} for one rule's rows (a DataFrame with date, pnl and t0)."""
    out = {}
    days = sorted(set(y.date))
    if len(days) > 1:
        cut = days[len(days) // 2 - 1]
        a, b = y[y.date <= cut].pnl, y[y.date > cut].pnl
        out["hv"] = [round(float(a.mean()), 4) if len(a) else None, round(float(b.mean()), 4) if len(b) else None, cut]
    if "t0" in y:
        sl = y.t0.map(tod_slot)
        out["tod"] = {s: [int((sl == s).sum()), round(float(y.pnl[sl == s].mean()), 4)] for s in TOD_SLOTS if (sl == s).any()}
    return out


# ---------------------------------------------------------------- NBA threes at a glance (owner 2026-11-14: 'can i get a section for threes profit as well',
# after the NHL first goal & 2+ grid): every threes over / YES the site tracks, by rule (the threes-only rules first), each bet once overall, by odds
# range, and the threes legs inside frozen parlays. Profit page Breakdowns tab, #b-3pt.
THREE_OWN = ["NBA threes: one rung per player, 5%+ edge (experimental) (Kalshi)",
             "NBA Threes: spot-up shooters, every main-line over at your books (experimental)",
             "NBA Threes: spot-up shooters, your book 3%+ over the other books’ fair (experimental)"]


def _oband(d):
    am = round((d - 1) * 100 if d >= 2 else -100 / (d - 1))
    return next((i for i, (lo, hi, _) in enumerate(ODDS_BANDS) if lo <= am <= hi), len(ODDS_BANDS) - 1)


def threes_data():
    rows = []
    try:
        ks = json.load(open(os.path.join(OUT, "profit_nba.json"))).get("rows", [])
    except (OSError, ValueError):
        ks = []
    for r in ks:
        if r.get("kind") != "fg3m" or r.get("bet") != "YES" or not r.get("cost"):
            continue
        rows.append(dict(cat=f"{r['cat']} (Kalshi)", date=r["date"], pnl=r["pnl"], won=int(r.get("won") or 0), d=1 / r["cost"], t0=r.get("t0"),
                         key=f"k|{r['date']}|{r.get('title')}"))
    try:
        tg = json.load(open(os.path.join(OUT, "profit_tags.json")))
    except (OSError, ValueError):
        tg = {}
    for e in tg.values():
        if e.get("sport") != "nba" or e.get("res") not in ("W", "L"):
            continue
        lg = _tag_leg("nba", e.get("bet") or "")
        if not lg or lg["kind"] != "fg3m" or lg["side"] != "o":
            continue
        d_, w = dec(e["o"]), e["res"] == "W"
        rows.append(dict(cat=f"NBA {tag_label(e)}", date=_et_day(e.get("start") or e["first"]), pnl=(d_ - 1) if w else -1.0, won=int(w), d=d_, t0=e.get("start"),
                         key=f"t|{e.get('gid')}|{e.get('name')}|{e.get('bet')}|{e.get('book')}"))
    if not rows:
        return None
    df = pd.DataFrame(rows)
    last30 = (dt.datetime.now(ET).date() - dt.timedelta(days=30)).isoformat()

    def st(y):
        o = dict(n=int(len(y)), won=int(y.won.sum()), priced=round(float((1 / y.d).sum()), 1), units=round(float(y.pnl.sum()), 1), roi=round(float(y.pnl.mean()), 4))
        y30 = y[y.date >= last30]
        o.update(n30=int(len(y30)), roi30=round(float(y30.pnl.mean()), 4) if len(y30) else None, **_holds(y))
        o["bands"] = {str(i): [int(len(z)), int(z.won.sum()), round(float(z.pnl.mean()), 4)] for i, z in y.groupby(y.d.map(_oband))}
        return o
    rules = [dict(cat=c, own=c in THREE_OWN, **st(y)) for c, y in df.groupby("cat")]
    rules.sort(key=lambda r: (not r["own"], THREE_OWN.index(r["cat"]) if r["own"] else 0, -r["n"]))
    legs, seen = [0, 0, 0.0], set()                                   # threes legs in frozen cross-game parlays: n, won, priced
    for f in glob.glob(os.path.join(HERE, "parlays", "nba", "????-??-??.json")):
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        for p in d.get("parlays", []):
            if str(p.get("card", "")).startswith("Same-game"):
                continue
            for L in p.get("legs", []):
                o = L.get("price")
                if L.get("kind") not in ("fg3m", "3pm") or L.get("side") == "u" or L.get("res") not in ("W", "L") or not isinstance(o, (int, float)) or abs(o) < 100:
                    continue
                k = (L.get("gid"), L.get("name"), L.get("line"), L.get("book"))
                if k in seen:
                    continue
                seen.add(k); legs[0] += 1; legs[1] += L["res"] == "W"; legs[2] += 1 / dec(o)
    return dict(rules=rules, all=st(df.drop_duplicates("key")), legs=dict(n=legs[0], won=int(legs[1]), priced=round(legs[2], 1)),
                bands=[b[2] for b in ODDS_BANDS], since=str(df.date.min()), own=THREE_OWN)


# ---------------------------------------------------------------- NBA defense rating, tracked (owner 2026-11-14: 'lets build a rating system for the defense'
# -> 'show all'): every over at your books (allprops.py, last pregame price) counted by tonight's grade (nba/defrate.py), main and alt lines apart
DR_ORDER = ["T", "t", "n", "s", "S"]


def _safe(f):
    try:
        return f()
    except Exception as e:                                   # noqa: BLE001  (display sections never take the page down)
        print(f"{f.__name__}: skipped ({type(e).__name__}: {e})"); return None


def drate_data(days=30):
    try:
        A = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "allprops_nba.json")))
    except (OSError, ValueError):
        return None
    D_ = A.get("drate") or {}
    if not D_:
        return dict(rows={}, stat={}, since=None, days=0)
    lo = (dt.datetime.now(ET).date() - dt.timedelta(days=days)).isoformat()
    rows, stat, ds = {}, {}, []
    for day, cells in D_.items():
        if day < lo:
            continue
        ds.append(day)
        for key, c in cells.items():
            g, st, ma, _b = key.split("|")
            c = (list(c) + [0.0] * 5)[:5]
            for tgt in (rows.setdefault(g, {}).setdefault(ma, [0, 0, 0.0, 0.0, 0.0]),) + ((stat.setdefault(g, {}).setdefault(st, [0, 0, 0.0, 0.0, 0.0]),) if ma == "main" else ()):
                for i in range(5):
                    tgt[i] += c[i]
    rnd = lambda v: [int(v[0]), int(v[1]), round(v[2], 1), round(v[3], 1), round(v[4], 2)]
    return dict(rows={g: {m: rnd(v) for m, v in x.items()} for g, x in rows.items()}, stat={g: {k: rnd(v) for k, v in x.items()} for g, x in stat.items()},
                since=min(ds) if ds else None, days=len(ds))


# ---------------------------------------------------------------- is our chance honest? (owner 2026-12-19: 'Yes do all three', after a stats guide:
# 'log every forecast ... draw this diagram. It shows overconfidence long before your profit does'): every graded bet with our chance,
# binned by what we said, against how often it hit and what the market's chance was on the same bets. Profit page Breakdowns #b-cal.
CAL_BINS = (0, .05, .1, .15, .2, .3, .4, .5, .6, .7, .8, 1.0001)
CAL_MIN, CAL_BIN_MIN = 100, 10                       # bets with our chance before a rule gets a chart; bets before a bin is shown
CAL_TWIN = (" · pinnacle-anchored", " · consensus-anchored", " · liquidity consensus", " · old 50/50", " · market-anchored")


def _cal_one(y):
    """Calibration of one set of bets (a DataFrame with q = our chance, mk = the market's, y = won, date). With the market's chance on
    80%+ of the bets, bets without it are dropped so both are read on the same bets."""
    y = y[y.q.notna() & y.y.notna()]
    q = pd.to_numeric(y.q, errors="coerce")
    y = y[(q > 0) & (q < 1)]
    mk = pd.to_numeric(y.mk, errors="coerce") if "mk" in y else pd.Series(np.nan, index=y.index)
    hasm = mk.notna() & (mk > 0) & (mk < 1)
    if len(y) and hasm.mean() >= .8:
        y, mk = y[hasm], mk[hasm]
    else:
        mk = None
    if len(y) < CAL_MIN:
        return None
    q = y.q.astype(float).values
    o = y.y.astype(float).values
    days = y.date.values
    m = None if mk is None else mk.astype(float).values
    b = np.digitize(q, CAL_BINS) - 1
    bins = []
    for i in range(len(CAL_BINS) - 1):
        k = b == i
        n = int(k.sum())
        if n < CAL_BIN_MIN:
            continue
        se = _cl_se(o[k], days[k]) if n > 1 else None
        bins.append([CAL_BINS[i], min(CAL_BINS[i + 1], 1.0), n, round(float(q[k].mean()), 4), round(float(o[k].mean()), 4),
                     round(1.96 * se, 4) if se else None, None if m is None else round(float(m[k].mean()), 4)])
    g = o - q
    se = _cl_se(g, days)
    out = dict(n=int(len(y)), q=round(float(q.sum()), 1), w=int(o.sum()), g=round(float(g.mean()), 4), gm=round(1.96 * se, 4) if se else None, b=bins)
    if m is not None:
        h = o - m
        se2 = _cl_se(h, days)
        out.update(m=round(float(m.sum()), 1), h=round(float(h.mean()), 4), hm=round(1.96 * se2, 4) if se2 else None,
                   same=bool((np.abs(q - m) < 5e-4).mean() > .9))
    return out


def calib_data(df):
    """{sport: {all: every bet with our own chance once (test twins and rules that use the market's chance left out), rules: [...]}}"""
    if "q" not in df or "y" not in df:
        return None
    out = {}
    d = df[df.q.notna() & ~df.nb]
    for sp, x in d.groupby("sport"):
        rules = [dict(c=c, **r) for c, y in x.groupby("cat") for r in [_cal_one(y)] if r]
        if not rules:
            continue
        rules.sort(key=lambda r: -r["n"])
        low = x.cat.str.lower()
        e = x[~np.logical_or.reduce([low.str.contains(t, regex=False).values for t in CAL_TWIN])]
        mkv = pd.to_numeric(e.mk, errors="coerce")
        e = e[~((mkv - pd.to_numeric(e.q, errors="coerce")).abs() < 5e-4)].sort_values("cat").drop_duplicates("key")
        out[sp] = dict(all=_cal_one(e), rules=rules)
    return out


# ---------------------------------------------------------------- droughts to expect (owner 2026-12-19, same request: the stats guide's 'resample your
# past trades 10,000 times and read the spread of results and drawdowns ... what not to panic about'): each rule's own graded bets replayed as
# random 30-bet-day months, whole days drawn with replacement (bets on one day win and lose together, so a bad day stays one bad day).
# $10 a straight, $5 a parlay. It assumes the next month looks like the record so far. Profit page Breakdowns #b-dry.
DRY_SIMS, DRY_H, DRY_MIN_N, DRY_MIN_D = 2000, 30, 30, 8


def _dry_days(y):
    """One row per bet day (bets in start order): n, day total, lowest and highest point inside the day, worst drop inside the day,
    leading / trailing / longest losing runs, all lost -- enough to replay any order of whole days exactly."""
    y = y.assign(_t=y.t0.map(lambda v: _tparse(v) or _T_MAX) if "t0" in y else _T_MAX).sort_values(["date", "_t"], kind="stable")
    st = np.where(y.cat.str.contains("parlays:|Today's card", regex=True), PARLAY, STRAIGHT)
    y = y.assign(_u=y.pnl.astype(float).values * st)
    D = []
    for _, g in y.groupby("date", sort=True):
        a = g._u.values
        c = np.cumsum(a)
        pk = np.maximum.accumulate(np.concatenate(([0.0], c)))[1:]
        L = a < 0
        w = np.flatnonzero(~L)
        run = best = 0
        for v in L:
            run = run + 1 if v else 0
            best = max(best, run)
        D.append((len(a), c[-1], c.min(), c.max(), (pk - c).max(), w[0] if len(w) else len(a), len(a) - 1 - w[-1] if len(w) else len(a), best, float(L.all())))
    return np.array(D, dtype=float)


def _dry_scan(A, idx):
    """Replay day orders idx (sims x days) of the day rows A: longest losing run (bets), longest run of losing days, worst drawdown ($),
    final result ($)."""
    n, tot, lo, hi, idd, lead, trail, mx, al = A.T
    S = idx.shape[0]
    P, C, DD, cur, best, dcur, dbest = (np.zeros(S) for _ in range(7))
    for h in range(idx.shape[1]):
        j = idx[:, h]
        DD = np.maximum(DD, np.maximum(P - C - lo[j], idd[j]))     # drop from the peak before the day, or inside the day
        P = np.maximum(P, C + hi[j])
        C = C + tot[j]
        a = al[j] > 0
        best = np.where(a, np.maximum(best, cur + n[j]), np.maximum(best, np.maximum(cur + lead[j], mx[j])))
        cur = np.where(a, cur + n[j], trail[j])
        dcur = np.where(tot[j] < 0, dcur + 1, 0)
        dbest = np.maximum(dbest, dcur)
    return best, dbest, DD, C


def drought_data(df):
    import zlib
    x = df[~df.nb]
    G = [(sp, c, y) for (sp, c), y in x.groupby(["sport", "cat"])]
    out = []
    for sp, c, y in G:
        if len(y) < DRY_MIN_N or y.date.nunique() < DRY_MIN_D:
            continue
        A = _dry_days(y)
        rng = np.random.default_rng(zlib.crc32(c.encode("utf-8")))             # fixed per rule: numbers move only with new results
        best, dbest, DD, C = _dry_scan(A, rng.integers(0, len(A), size=(DRY_SIMS, DRY_H)))
        b0, e0, d0, _ = _dry_scan(A, np.arange(len(A))[None, :])
        out.append(dict(s=sp, c=c, n=int(len(y)), d=int(len(A)), roi=round(float(y.pnl.astype(float).mean()), 4),
                        so=[int(b0[0]), int(round(float(d0[0]))), int(e0[0])], r=[int(np.median(best)), int(np.percentile(best, 95))],
                        rd=[int(np.median(dbest)), int(np.percentile(dbest, 95))],
                        dd=[int(round(float(np.median(DD)))), int(round(float(np.percentile(DD, 95))))],
                        dn=round(float((C < 0).mean()), 3), mo=int(round(float(np.median(C)))), bm=int(round(len(y) / len(A) * DRY_H))))
    return out


def page_data():
    rows = []                                          # (sport, category, date, pnl, clv)
    for f in glob.glob(os.path.join(OUT, "profit_*.json")):
        if f.endswith(("profit_tags.json", "profit_wfair.json")):
            continue
        try:
            rs = json.load(open(f)).get("rows", [])
        except (OSError, ValueError):
            print(f"profit page: skipped {os.path.basename(f)}"); continue
        for r in rs:
            # chance + the market's chance: ladder rows store the mid in q and ours in p; the rest store our chance in q
            if "p" in r:
                q_, mk_ = r["p"], r.get("q")
            else:
                q_, mk_ = r.get("q"), _kmid(r.get("cost"), r["src"])
            rows.append(dict(sport=r["sport"], cat=f"{r['cat']} ({'Kalshi' if r['src'] == 'kalshi' else 'Polymarket'})", date=r["date"], pnl=r["pnl"], clv=r.get("clv"),
                             q=q_, mk=mk_, y=r.get("won"), key=f"k|{r['date']}|{r.get('title')}|{r.get('bet')}", t0=r.get("t0")))
    tp = os.path.join(OUT, "profit_tags.json")
    for e in (json.load(open(tp)) if os.path.exists(tp) else {}).values():
        if e.get("res") not in ("W", "L"):
            continue
        d_ = dec(e["o"])
        # a close counts only at the bet's own line (close_l, from 2026-11-11); older closes only for tags that are main-line
        # bets (alt-line tags were compared with the main line's close: quant audit)
        close_ok = e.get("close") is not None and (e.get("close_l") is not None or e.get("src", "value") in CLOSE_MAIN_SRC)
        clv = (1 / dec(e["close"]) - 1 / d_) if close_ok else None
        sk = dict(q=e.get("p"), mk=e.get("m"), y=int(e["res"] == "W"))
        tkey = f"t|{e['sport']}|{e.get('gid')}|{e.get('name')}|{e.get('bet')}|{e.get('book')}"
        rows.append(dict(sport=e["sport"], cat=f"{e['sport'].upper()} {tag_label(e)}", date=_et_day(e.get("start") or e["first"]),
                         pnl=(d_ - 1) if e["res"] == "W" else -1.0, clv=clv, key=tkey, t0=e.get("start"), **sk))
        if e.get("src") == "fg":                             # first goal: also one row per proposed odds range (owner 2026-11-06)
            rows.append(dict(sport=e["sport"], cat=f"{e['sport'].upper()} {tag_label(e)} · {fg_band(e['o'])}", date=_et_day(e.get("start") or e["first"]),
                             pnl=(d_ - 1) if e["res"] == "W" else -1.0, clv=clv, key=tkey, t0=e.get("start"), **sk))
    # book-weighted fair: graded in the background, shown only once it reads Proven or Promising
    try:
        wl = [e for e in json.load(open(os.path.join(OUT, "profit_wfair.json"))).values() if e.get("res") in ("W", "L")]
    except (OSError, ValueError):
        wl = []
    for sp_ in {e["sport"] for e in wl}:
        y = [e for e in wl if e["sport"] == sp_]
        pnl = [(dec(e["o"]) - 1) if e["res"] == "W" else -1.0 for e in y]
        clv = [(e["close_f"] - 1 / dec(e["o"])) if e.get("close_f") is not None else None for e in y]
        st = _stats(pnl, clv)
        print(f"book-weighted fair ({sp_}): {st['n']} bets, {st['roi']:+.1%}, verdict {st['verdict']}")
        if st["verdict"] in ("proven", "promising"):
            for e, p_, c_ in zip(y, pnl, clv):
                rows.append(dict(sport=sp_, cat=WF_CAT, date=_et_day(e.get("start") or e["first"]), pnl=p_, clv=c_, key=f"w|{sp_}|{e.get('gid')}|{e.get('name')}|{e.get('bet')}|{e.get('book')}", t0=e.get("start")))
    for f in glob.glob(os.path.join(HERE, "parlays", "*", "????-??-??.json")):
        if os.path.basename(os.path.dirname(f)) == "learn":           # the learning builder's own files (builder.py)
            continue
        try:
            d = json.load(open(f))
        except (OSError, ValueError) as e:              # one bad file must not take the whole page down
            print(f"profit page: skipped {os.path.basename(f)} ({type(e).__name__})"); continue
        for p in d.get("parlays", []):
            if p.get("res") not in ("W", "L"):
                continue
            pay = p.get("paid") or p.get("d")
            if not pay:
                continue
            pkey = f"p|{d['sport']}|{d['date']}|{p['card']}|" + "|".join(str(L.get("lab") or L.get("name")) for L in p["legs"])
            # same-game cards are paid at our own fair (NHL combos) or at the legs multiplied (NFL): no book pays either
            nb = str(p["card"]).startswith("Same-game")
            t0 = min((str(L["start"]) for L in p["legs"] if L.get("start")), key=lambda v: _tparse(v) or _T_MAX, default=None)   # first leg's start
            rows.append(dict(sport=d["sport"], cat=f"{d['sport'].upper()} parlays: {p['card']}", date=d["date"],
                             pnl=(pay - 1) if p["res"] == "W" else -1.0, clv=None, key=pkey, nb=nb, t0=t0))
            if p.get("pick"):                               # the daily card (parlays.pick_card): 4 a day, $5 each
                rows.append(dict(sport=d["sport"], cat=f"{d['sport'].upper()} Today's card ($5 a parlay)", date=d["date"],
                                 pnl=(pay - 1) if p["res"] == "W" else -1.0, clv=None, key=pkey, nb=nb, t0=t0))
    if not rows:
        return dict(rows=[], overall=None, sports=[])
    df = pd.DataFrame(rows)
    today = dt.datetime.now(ET).date().isoformat()
    last30 = (dt.date.fromisoformat(today) - dt.timedelta(days=30)).isoformat()
    sports = []
    if "nb" not in df:
        df["nb"] = False
    df["nb"] = df.nb.fillna(False).astype(bool)
    allcats = []
    for sp, x in df.groupby("sport"):
        cats = []
        for c, y in x.groupby("cat"):
            s = _stats(y.pnl.values, y.clv.values if y.clv.notna().any() else None, *((y.q.values, y.mk.values, y.y.values) if "q" in y else ()), days=y.date.values)
            s30 = _stats(y[y.date >= last30].pnl.values)
            if y.nb.any():
                s["verdict"] = "not bettable"
            cats.append(dict(cat=c, **s, roi30=s30["roi"] if s30 else None, n30=s30["n"] if s30 else 0, **_holds(y)))
        allcats += cats
        u = x.drop_duplicates("key")                                       # totals: each bet once (twin rules repeat it)
        u = u[~u.nb]
        curve = u.sort_values("date").groupby("date").pnl.sum().cumsum().round(2)
        sports.append(dict(sport=sp, **_stats(u.pnl.values, days=u.date.values), cats=cats, curve=[[d, float(v)] for d, v in curve.items()]))
    # 'proven' must also survive the number of rules being tested (quant audit 2026-11-11: 96 rules, 3 at p < .05 vs ~5 by luck):
    # Benjamini-Hochberg over every rule with 30+ bets, false-discovery rate 10%
    T_ = sorted([c for c in allcats if c["n"] >= 30 and c.get("p1") is not None and c["verdict"] != "not bettable"], key=lambda c: c["p1"])
    K_, qmin = len(T_), 1.0
    for i in range(K_ - 1, -1, -1):
        qmin = min(qmin, T_[i]["p1"] * K_ / (i + 1))
        T_[i]["bh"] = round(qmin, 4)
        if T_[i]["verdict"] == "proven" and qmin >= BH_FDR:
            T_[i]["verdict"] = "unproven"
            T_[i]["bh_fail"] = True
    for s_ in sports:
        s_["cats"].sort(key=lambda c: ({"proven": 0, "promising": 1, "unproven": 2, "too early": 3, "losing": 4, "not bettable": 5}[c["verdict"]], -c["n"]))
    order = {"nfl": 0, "nhl": 1, "nba": 2, "mlb": 3}
    sports.sort(key=lambda s: order.get(s["sport"], 9))
    du = df.drop_duplicates("key")
    du = du[~du.nb]
    o = _stats(du.pnl.values, days=du.date.values)
    o30 = _stats(du[du.date >= last30].pnl.values, days=du[du.date >= last30].date.values)
    # rules under test (2026-10-18): each current rule next to its Pinnacle- and consensus-anchored twins, always listed
    track = []
    for base in TRACKED:
        for tag in (("", " · market-anchored") if base.startswith("MLB") else ("", " · Pinnacle-anchored", " · consensus-anchored", " · liquidity consensus")):
            y = df[df.cat == f"{base}{tag} (Kalshi)"]
            st = _stats(y.pnl.values, y.clv.values if len(y) and y.clv.notna().any() else None, days=y.date.values) if len(y) else None
            track.append(dict(base=base, rule=tag.strip(" ·") or "current rule", n=int(len(y)),
                              roi=st["roi"] if st else None, moe=st["moe"] if st else None,
                              clv=st.get("clv") if st else None, clv_n=st.get("clv_n") if st else 0))
    try:
        thr = threes_data()
    except Exception as e:                                   # noqa: BLE001  (a display section: never take the page down)
        print(f"threes section: skipped ({type(e).__name__}: {e})"); thr = None
    return dict(overall=dict(**o, roi30=o30["roi"] if o30 else None, n30=o30["n"] if o30 else 0), sports=sports, track=track, since=TRACK_SINCE, feed=feed_data(), edges=edge_bands(), thr=thr, drt=_safe(drate_data),
                cal=_safe(lambda: calib_data(df)), dry=_safe(lambda: drought_data(df)))


# ---------------------------------------------------------------- what actually worked (owner 2026-10-21)
# The bets themselves, not just rates: every graded straight bet the site recommends (Kalshi rule picks on the current
# rule, Value tags) and every parlay worth tracking (Today's card, multisport, path / ladder / primetime, Value-tag
# parlays), last 14 days, with each leg's result and the owner's stakes ($10 straight, $5 parlay).
FEED_DAYS, STRAIGHT, PARLAY = 14, 10.0, 5.0
# owner 2026-10-21: "I don't want to see under legs since I don't play them. I want to see the experimental ladder
# candidates and parlays along with the value legs" -> YES / over bets only (rule picks incl. the experimental ladders,
# Value tags), every priced parlay with no under leg (same-game cards excluded: no book pays their product)


def _plays(cat, bet):
    return "·" not in cat and str(bet).upper() == "YES"


def _over_leg(L):
    return str(L.get("side", "o")).lower() not in ("u", "under") and not str(L.get("lab", "")).lower().startswith(("under ", "no "))


EDGE_BANDS = [(-9, 0, "under 0%"), (0, .05, "0-5%"), (.05, .10, "5-10%"), (.10, .20, "10-20%"), (.20, .40, "20-40%"), (.40, .80, "40-80%"), (.80, 99, "80%+")]
EDGE_CATS = ("ladder candidates", "ladder edge")
ST_LAB = {"pts": "Points", "points": "Points", "reb": "Rebounds", "rebounds": "Rebounds", "ast": "Assists", "assists": "Assists",
          "fg3m": "Threes", "threes": "Threes", "double-double": "Double-double", "triple-double": "Triple-double",
          "first basket": "First basket", "spread": "Game lines", "total": "Game lines", "win": "Game lines",
          "rec_yds": "Receiving yds", "rec yds": "Receiving yds", "rec": "Catches", "receptions": "Catches", "rush_yds": "Rushing yds",
          "rush yds": "Rushing yds", "pass_yds": "Passing yds", "pass yds": "Passing yds", "TD": "Anytime TD", "td": "Anytime TD",
          "anytime_td": "Anytime TD"}
ROLE_POS = {"Backup RB": "RB", "Receiving back": "RB", "Early-down back": "RB", "Three-down back": "RB", "Pass-catching TE": "TE",
            "Blocking / low-target TE": "TE", "Dual-threat QB": "QB", "Pocket passer": "QB", "Slot WR": "WR", "Outside WR": "WR", "WR": "WR"}
ODDS_BANDS = [(-99999, 99, "minus money"), (100, 150, "+100–150"), (151, 350, "+151–350"), (351, 600, "+351–600"), (601, 800, "+601–800"),
              (801, 1200, "+801–1200"), (1201, 1500, "+1201–1500"), (1501, 2500, "+1501–2500"), (2501, 10000, "+2501–10000"), (10001, 10 ** 9, "over +10000")]


def edge_bands():
    """Results by claimed edge (owner 2026-10-23: "out of all the ladder candidates and pinnacle movement show the edge
    percentage that they have hit in"): ladder rules (claimed edge = our chance / Kalshi cost with fee - 1; rows carry
    `p` since 2026-10-23, rebuilt for every graded quote) and the Pinnacle / consensus move signals (profit_tags src
    'move': the fair at logging x the payout - 1). Per band: bets, hit rate, our average chance, return per $1."""
    out = []
    def table(cat, xs):
        bands = []
        for lo, hi, lab in EDGE_BANDS:
            x = [r for r in xs if lo <= r[0] < hi]
            if x:
                n = len(x)
                bands.append(dict(lab=lab, n=n, hit=round(sum(r[1] for r in x) / n, 4), ours=round(sum(r[2] for r in x) / n, 4), roi=round(sum(r[3] for r in x) / n, 4)))
        if bands:
            n = len(xs)
            out.append(dict(cat=cat, n=n, hit=round(sum(r[1] for r in xs) / n, 4), roi=round(sum(r[3] for r in xs) / n, 4), bands=bands))
    for f in sorted(glob.glob(os.path.join(OUT, "profit_*.json"))):
        if f.endswith(("profit_tags.json", "profit_wfair.json")):
            continue
        try:
            rs = json.load(open(f)).get("rows", [])
        except (OSError, ValueError):
            continue
        by = {}
        for r in rs:
            if any(k in r["cat"] for k in EDGE_CATS) and r.get("won") is not None and r.get("p") is not None and r.get("cost"):
                by.setdefault(r["cat"], []).append((r["p"] / r["cost"] - 1, r["won"], r["p"], r["pnl"]))
        for cat, xs in by.items():
            table(cat, xs)
    tp = os.path.join(OUT, "profit_tags.json")
    by = {}
    for e in (json.load(open(tp)) if os.path.exists(tp) else {}).values():
        if e.get("src") != "move" or e.get("res") not in ("W", "L") or e.get("p") is None or e.get("o") is None:
            continue
        d = 1 + (e["o"] / 100 if e["o"] > 0 else 100 / -e["o"])
        by.setdefault(f"{e['sport'].upper()} {tag_label(e)}", []).append((e["p"] * d - 1, int(e["res"] == "W"), e["p"], (d - 1) if e["res"] == "W" else -1.0))
    for cat, xs in sorted(by.items()):
        table(cat, xs)
    return out


def allprops_cells(sport, since):
    """Every prop at Hard Rock / Novig / Kalshi (allprops.py), last 30 days -> {(group, stat, band label | 'all'): row}; group
    'All archetypes' / 'All roles' too. ax = what the cell would win at the rate every group's props at the same stat x odds
    range won per unit priced (the longshot / vig effect taken out)."""
    try:
        A = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", f"allprops_{sport}.json")))
    except (OSError, ValueError):
        return {}
    cell = {}
    for d, C in (A.get("days") or {}).items():
        if d < since:
            continue
        for k, (n, w, q, f) in C.items():
            g, st, b = k.rsplit("|", 2)
            c = cell.setdefault((g, st, int(b)), [0, 0, 0.0, 0.0]); c[0] += n; c[1] += w; c[2] += q; c[3] += f
    rate = {}
    for (g, st, b), c in cell.items():
        r = rate.setdefault((st, b), [0, 0.0]); r[0] += c[1]; r[1] += c[2]
    ALL = "All archetypes" if sport == "nba" else "All roles"
    out = {}
    for (g, st, b), (n, w, q, f) in cell.items():
        R = rate[(st, b)]; ax = q * R[0] / R[1] if R[1] else q
        for key in [(g_, s_, l_) for g_ in (g, ALL) for s_ in (st, "all") for l_ in (ODDS_BANDS[b][2], "all")]:
            o = out.setdefault(key, dict(an=0, aw=0, ae=0.0, ax=0.0)); o["an"] += n; o["aw"] += w; o["ae"] += q; o["ax"] += ax
    return {k: dict(an=v["an"], aw=v["aw"], ae=round(v["ae"], 1), ax=round(v["ax"], 1)) for k, v in out.items()}


def _merge_all(rows, cells):
    """Every-prop counts onto the straights-by-archetype rows (rows with no bets of ours get n 0)."""
    ix = {(r["arch"], r["st"], r["lab"]): r for r in rows}
    for k, v in cells.items():
        r = ix.get(k)
        if r is None:
            r = ix[k] = dict(arch=k[0], st=k[1], lab=k[2], n=0, w=0, exp=0.0, net=0.0, roi=0.0)
            rows.append(r)
        r.update(v)
    return rows


def feed_data():
    import glob as _g
    since = (dt.datetime.now(ET).date() - dt.timedelta(days=FEED_DAYS)).isoformat()
    since30 = (dt.datetime.now(ET).date() - dt.timedelta(days=30)).isoformat()
    items, seen = [], set()
    PT, TL = {}, {}                                          # every tag a player-prop had each day (owner 2026-11-25: 'show all the tags')
    def ptag(date, sport, name, stat, line, full):
        nm = _norm(name)
        if not nm or nm == "full game" or date < since:
            return None
        pk, pl = f"{date}|{sport}|{nm}", _prop_lab(stat, line)
        tg = PT.setdefault(pk, {}).setdefault(pl, [])
        for sh in tag_short(full) if full else ():
            TL.setdefault(sh, tag_full(full))
            if sh not in tg:
                tg.append(sh)
        return pk, pl
    def kprop(r):                                            # Kalshi rule rows: 'Caleb Martin: 4+ threes'
        m = _re.match(r"^(.+?): (\d+)\+ ", str(r.get("title") or ""))
        return (m.group(1), r.get("kind"), int(m.group(2)) - .5) if m else None
    for f in _g.glob(os.path.join(OUT, "profit_*.json")):
        if f.endswith(("profit_tags.json", "profit_wfair.json")):
            continue
        try:
            rs = json.load(open(f)).get("rows", [])
        except (OSError, ValueError):
            continue
        for r in rs:
            if r["date"] < since30 or not _plays(r["cat"], r.get("bet")):
                continue
            kp = kprop(r)
            ref = ptag(r["date"], r["sport"], *kp, r["cat"]) if kp else None
            k = (r["date"], r.get("title"), r.get("bet"))
            if k in seen:
                continue
            seen.add(k)
            items.append(dict(_pt=ref, date=r["date"], sport=r["sport"], t="bet", cat=r["cat"], title=f"{r.get('title') or ''} {r.get('bet') or ''}".strip(), pn=str(r.get("title") or "").split(":")[0], st=r.get("kind"),
                              book="Kalshi" if r.get("src") == "kalshi" else "Polymarket", pay=round(1 / r["cost"], 2) if r.get("cost") else None,
                              q=r.get("q"), res="W" if r.get("won") else "L", net=round(STRAIGHT * r["pnl"], 2), **({"h": r["h"]} if r.get("h") is not None else {})))
    tp = os.path.join(OUT, "profit_tags.json")
    tseen = set()                                            # the same prop at the same book under several tags: counted once
    TG = sorted((json.load(open(tp)) if os.path.exists(tp) else {}).values(), key=lambda e: str(e.get("first")))
    for e in TG:                                             # chips: every tag but the baselines (incl. ones kept off the bets feed)
        if e.get("grp") == "all" or str(e.get("bet", "")).lower().startswith("under") or not e.get("name"):
            continue
        ptag(_et_day(e.get("start") or e["first"]), e["sport"], e.get("name"), *_tag_prop(e.get("bet")), f"{e['sport'].upper()} {tag_label(e)}")
    for e in TG:
        d0 = _et_day(e.get("start") or e["first"])
        if e.get("res") not in ("W", "L") or d0 < since30 or str(e.get("bet", "")).lower().startswith("under") or e.get("grp") == "all" or e.get("src") in ("fg", "fb", "pp1t3", "arch3", "sit") or (e.get("src") == "tl" and e.get("grp") == "fed") or (e.get("src") == "sogr" and e.get("grp") == "price"):
            continue
        dd = dec(e["o"])
        tk = (e["sport"], str(e.get("gid")), e.get("name"), e.get("bet"), e.get("book"))
        dup = tk in tseen
        tseen.add(tk)
        items.append(dict(_pt=ptag(d0, e["sport"], e.get("name"), *_tag_prop(e.get("bet")), None), dup=dup, date=d0, sport=e["sport"], t="bet", cat=f"{e['sport'].upper()} {tag_label(e)}", title=f"{e['name'].title()} {e['bet']}", pn=e.get("name"), st=_re.sub(r"^(over|under) [\d.]+ ", "", str(e.get("bet") or "")),
                          book=e.get("book"), pay=round(dd, 2), q=e.get("p"), res=e["res"], net=round(STRAIGHT * ((dd - 1) if e["res"] == "W" else -1), 2)))
    legs = []
    for f in _g.glob(os.path.join(HERE, "parlays", "*", "????-??-??.json")):
        if os.path.basename(os.path.dirname(f)) == "learn":           # the learning builder's own files (builder.py)
            continue
        try:
            d = json.load(open(f))
        except (OSError, ValueError):
            continue
        for q in d.get("parlays", []):
            if q.get("res") not in ("W", "L") or str(q.get("card", "")).startswith("Same-game") or not all(_over_leg(L) for L in q["legs"]):
                continue
            pay = q.get("paid") or q.get("d")
            if not pay:
                continue
            for L in q["legs"]:                                  # leg-level hit rates (each leg counted once per day)
                if L.get("res") in ("W", "L"):
                    legs.append(dict(sport=L.get("sport") or d["sport"], kind=L.get("kind"), p=L.get("p"), y=L["res"] == "W", date=d["date"],
                                     key=f"{d['date']}|{L.get('gid')}|{L.get('name') or L.get('lab')}|{L.get('kind')}|{L.get('line')}", f=L.get("f")))
            if d["date"] < since30:
                continue
            items.append(dict(date=d["date"], sport=d["sport"], t="parlay", cat="Today’s card" if q.get("pick") else q["card"], tier=q.get("tier"),
                              legs=[dict(_pt=ptag(d["date"], L.get("sport") or d["sport"], L.get("name"), L.get("kind"), L.get("line"), None) if L.get("name") else None,
                                         lab=L.get("lab"), res=L.get("res"), sport=L.get("sport")) for L in q["legs"]], pay=round(pay, 2), q=q.get("p"),
                              res=q["res"], net=round((STRAIGHT if q.get("tier") == "straight" else PARLAY) * ((pay - 1) if q["res"] == "W" else -1), 2)))
    items.sort(key=lambda x: (x["date"], x["res"] == "W", x["net"]), reverse=True)
    # your bets, last 30 days (the record at the top of the page)
    one = [x for x in items if not x.get("dup")]               # totals and the odds tables: each bet once (quant audit)
    staked = sum(STRAIGHT if x["t"] == "bet" or x.get("tier") == "straight" else PARLAY for x in one)
    you = dict(n=len(one), w=sum(x["res"] == "W" for x in one), net=round(sum(x["net"] for x in one), 2), staked=staked)
    # what's working: each bet type over the last 30 days, in dollars at the owner's stakes
    by = {}
    for x in items:
        if x["date"] >= since30:
            b = by.setdefault((x["sport"], x["cat"]), dict(sport=x["sport"], cat=x["cat"], n=0, w=0, net=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["net"] += x["net"]
    types = sorted((dict(b, net=round(b["net"], 2)) for b in by.values() if b["n"] >= 5), key=lambda b: -b["net"])
    # parlay legs: hit rate vs our chance, by sport and stat (and by path reason)
    uniq = {L["key"]: L for L in legs}.values()
    lt = {}
    for L in uniq:
        k = (L["sport"], {"anytime_td": "td"}.get(L["kind"], L["kind"]))
        t = lt.setdefault(k, dict(sport=k[0], kind=k[1], n=0, hit=0, exp=0.0)); t["n"] += 1; t["hit"] += L["y"]; t["exp"] += L["p"] or 0
        for r in L.get("f") or []:
            t = lt.setdefault(("reason", r), dict(sport="path", kind=r, n=0, hit=0, exp=0.0)); t["n"] += 1; t["hit"] += L["y"]; t["exp"] += L["p"] or 0
    legt = sorted((dict(t, exp=round(t["exp"], 1)) for t in lt.values() if t["n"] >= 5), key=lambda t: (t["sport"] == "path", t["sport"], -t["n"]))
    # results by odds range (owner 2026-11-05, a Discord suggestion: 'categorize wins by odds range'): last 30 days,
    # straights and parlays apart, per sport and all sports; priced = wins the payouts imply (sum of 1 / payout)
    def oband(pay):
        if pay < 2:
            return 0
        am = round((pay - 1) * 100)
        return next(i for i, (lo, hi, _) in enumerate(ODDS_BANDS) if lo <= am <= hi)
    ob = {}
    for x in items:
        if x["date"] < since30 or not x.get("pay") or x.get("dup"):
            continue
        st = x["t"] == "bet" or x.get("tier") == "straight"
        for sp in (x["sport"], "all"):
            b = ob.setdefault((sp, "straight" if st else "parlay", oband(x["pay"])), dict(n=0, w=0, exp=0.0, net=0.0, stake=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["exp"] += 1 / x["pay"]; b["net"] += x["net"]; b["stake"] += STRAIGHT if st else PARLAY
    odds = [dict(sport=sp, t=t, lab=ODDS_BANDS[i][2], n=b["n"], w=b["w"], exp=round(b["exp"], 1), net=round(b["net"], 2), roi=round(b["net"] / b["stake"], 4))
            for (sp, t, i), b in sorted(ob.items())]
    # NBA straights by the player's playstyle archetype, then odds (owner 2026-11-06: 'sort nba straight bets by player
    # archetype then odds'); archetype = his latest (nba/project.py -> markets/arch_nba.json), 'no player' for game lines
    try:
        AR = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "arch_nba.json")))
    except (OSError, ValueError):
        AR = {}
    try:                                                     # NFL: role (owner 2026-11-08: 'odds studies done on NFL like we did for NBA')
        RL = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "role_nfl.json")))
    except (OSError, ValueError):
        RL = {}
    oa, orl, opn = {}, {}, {}
    for x in items:
        if x["date"] < since30 or not x.get("pay") or x["t"] != "bet" or x["sport"] != "nfl" or x.get("dup"):
            continue
        nm = _norm(x.get("pn") or "")
        st = ST_LAB.get(x.get("st") or "", "Other")
        ar = "Game lines" if st == "Game lines" or nm in ("full game", "") else RL.get(nm) or "unknown"
        for (a_, i, k) in [(a_, i, k) for a_ in (ar, "All roles") for i, k in ((oband(x["pay"]), "all"), (-1, "all"), (oband(x["pay"]), st), (-1, st))]:
            b = orl.setdefault((a_, k, i), dict(n=0, w=0, exp=0.0, net=0.0, stake=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["exp"] += 1 / x["pay"]; b["net"] += x["net"]; b["stake"] += STRAIGHT
        if ROLE_POS.get(ar):                                 # NFL Odds buckets: position (from the role) -> stat -> odds range
            b = opn.setdefault((ROLE_POS[ar], st, oband(x["pay"])), dict(n=0, w=0, exp=0.0, net=0.0, stake=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["exp"] += 1 / x["pay"]; b["net"] += x["net"]; b["stake"] += STRAIGHT
    odds_role = [dict(arch=ar, st=k, lab="all" if i < 0 else ODDS_BANDS[i][2], n=b["n"], w=b["w"], exp=round(b["exp"], 1), net=round(b["net"], 2),
                      roi=round(b["net"] / b["stake"], 4)) for (ar, k, i), b in sorted(orl.items())]
    odds_role = _merge_all(odds_role, allprops_cells("nfl", since30))
    try:                                                     # NFL ladder candidates star these (owner 2026-11-08)
        json.dump(dict(fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
                       cells=[dict(a=r["arch"], s=r["st"], b=r["lab"], n=r["n"], w=r["w"], e=r["exp"], r=r["roi"]) for r in odds_role
                              if r["arch"] not in ("All roles", "unknown", "Game lines") and r["st"] != "all" and r["lab"] != "all" and r["n"]]),
                  open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "role_odds_nfl.json"), "w"), separators=(",", ":"))
    except OSError:
        pass
    try:                                                     # NFL Odds buckets tab (owner 2026-12-13: 'an odds bucket like page for nfl'):
        # position -> stat -> odds range (pos_odds_nba.json's twin) + the general bucket = Results by odds, NFL straights, every stat
        json.dump(dict(fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), since=since30,
                       cells=[dict(a=ps, s=st, b=ODDS_BANDS[i][2], n=b["n"], w=b["w"], e=round(b["exp"], 1), r=round(b["net"] / b["stake"], 4))
                              for (ps, st, i), b in sorted(opn.items())],
                       gen=[dict(b=r["lab"], n=r["n"], w=r["w"], e=r["exp"], r=r["roi"]) for r in odds if r["sport"] == "nfl" and r["t"] == "straight"]),
                  open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "pos_odds_nfl.json"), "w"), separators=(",", ":"))
    except OSError:
        pass
    try:                                                     # NBA position (owner 2026-12-10, Odds buckets: archetype AND position)
        PS = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "pos_nba.json")))
    except (OSError, ValueError):
        PS = {}
    opz = {}
    for x in items:
        if x["date"] < since30 or not x.get("pay") or x["sport"] != "nba" or x["t"] != "bet" or x.get("dup"):
            continue
        nm = _norm(x.get("pn") or "")
        ar = AR.get(nm) or ("no player" if not nm else "unknown")
        st = ST_LAB.get(x.get("st") or "", "Other")
        for (a_, i, k) in [(a_, i, k) for a_ in (ar, "All archetypes") for i, k in ((oband(x["pay"]), "all"), (-1, "all"), (oband(x["pay"]), st), (-1, st))]:
            b = oa.setdefault((a_, k, i), dict(n=0, w=0, exp=0.0, net=0.0, stake=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["exp"] += 1 / x["pay"]; b["net"] += x["net"]; b["stake"] += STRAIGHT
        if PS.get(nm) and st != "Game lines":
            b = opz.setdefault((PS[nm], st, oband(x["pay"])), dict(n=0, w=0, exp=0.0, net=0.0, stake=0.0))
            b["n"] += 1; b["w"] += x["res"] == "W"; b["exp"] += 1 / x["pay"]; b["net"] += x["net"]; b["stake"] += STRAIGHT
    try:                                                     # Odds buckets tab: position -> stat -> odds range, the archetype file's twin
        json.dump(dict(fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), since=since30,
                       cells=[dict(a=ps, s=st, b=ODDS_BANDS[i][2], n=b["n"], w=b["w"], e=round(b["exp"], 1), r=round(b["net"] / b["stake"], 4))
                              for (ps, st, i), b in sorted(opz.items())],
                       # the general odds buckets (owner 2026-12-10: 'green in their archetype bucket and in the general odds
                       # bucket'): Results by odds, NBA straights, every stat
                       gen=[dict(b=r["lab"], n=r["n"], w=r["w"], e=r["exp"], r=r["roi"]) for r in odds if r["sport"] == "nba" and r["t"] == "straight"]),
                  open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "pos_odds_nba.json"), "w"), separators=(",", ":"))
    except OSError:
        pass
    odds_arch = [dict(arch=ar, st=k, lab="all" if i < 0 else ODDS_BANDS[i][2], n=b["n"], w=b["w"], exp=round(b["exp"], 1), net=round(b["net"], 2),
                      roi=round(b["net"] / b["stake"], 4)) for (ar, k, i), b in sorted(oa.items())]
    odds_arch = _merge_all(odds_arch, allprops_cells("nba", since30))
    try:                                                     # NBA ladder edges star these (owner 2026-11-07)
        json.dump(dict(fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
                       cells=[dict(a=r["arch"], s=r["st"], b=r["lab"], n=r["n"], w=r["w"], e=r["exp"], r=r["roi"]) for r in odds_arch
                              if r["arch"] not in ("All archetypes", "unknown", "no player") and r["st"] != "all" and r["lab"] != "all" and r["n"]]),
                  open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "arch_odds_nba.json"), "w"), separators=(",", ":"))
    except OSError:
        pass
    # every graded bet of the window (a cap cut older days' losers: they sort after winners), compact keys
    for x in items:
        x.pop("pn", None); x.pop("st", None)
        if not x.get("dup"):
            x.pop("dup", None)
    items = [x for x in items if x["date"] >= since]          # the day-by-day list: last 14 days
    # tags: one entry per player-day [archetype / role, [[prop, [tag...]], ...]], each bet / leg points at [player, its prop]
    tagl, li, pt, pi = [], {}, [], {}
    def tix(sh):
        if sh not in li:
            li[sh] = len(tagl); tagl.append([sh, TL.get(sh, sh)])
        return li[sh]
    def pref(ref):
        if not ref:
            return None
        pk, pl = ref
        P = {p: ts for p, ts in PT.get(pk, {}).items() if ts}
        if not P:
            return None                                      # nothing to show: no tagged prop for him that day
        if pk not in pi:
            sp, nm = pk.split("|")[1:3]
            ar = AR.get(nm) if sp == "nba" else RL.get(nm) if sp == "nfl" else None
            pi[pk] = len(pt)
            def pk_(p):                                      # '4+ threes' before '10+ threes', by stat then number
                m = _re.match(r"^([\d.]+)\+ (.+)$", p)
                return (m.group(2), float(m.group(1))) if m else (p, 0.0)
            pt.append([ar or "", [[p, [tix(t) for t in ts]] for p, ts in sorted(P.items(), key=lambda kv: pk_(kv[0]))]])
        return [pi[pk], next((j for j, (p, _) in enumerate(pt[pi[pk]][1]) if p == pl), -1)]
    for x in items:
        r = pref(x.pop("_pt", None))
        if r:
            x["pt"] = r
        for L in x.get("legs") or []:
            r = pref(L.pop("_pt", None))
            if r:
                L["pt"] = r
    cs = {c: [tix(t) for t in tag_short(c)] for c in {x["cat"] for x in items if x["t"] == "bet"}}
    return dict(items=items, tagl=tagl, pt=pt, cs=cs, you=you, types=types, legs=legt, odds=odds, odds_arch=odds_arch, odds_role=odds_role, days=FEED_DAYS, stake=dict(straight=STRAIGHT, parlay=PARLAY),
                since30=since30, built=dt.datetime.now(ET).strftime("%Y-%m-%d %I:%M %p ET"), bands=[b[2] for b in ODDS_BANDS])


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Profit</title>__FONTS__<style>__CSS__
.rec{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:6px 0 14px}
.trk{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}.trk .tb{border:1px solid var(--faint);border-radius:10px;padding:10px 12px}
.trk h3{margin:0 0 6px;font-size:15px}.trk table{width:100%;border-collapse:collapse;font-size:13px}.trk td{padding:4px 0;border-top:1px solid var(--faint)}
.trk td.r{text-align:right;white-space:nowrap}.trk .wait{color:var(--muted)}.trk .tag3{display:inline-block;font-size:10.5px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;color:#F2C14E;border:1px solid currentColor;border-radius:4px;padding:0 5px;margin-left:6px}
.rec div{background:var(--sunk);border-radius:8px;padding:10px 12px}.rec b{display:block;font-family:var(--display);font-size:26px;line-height:1.1}.rec span{font-size:12px;color:var(--muted)}.rec b span{font-size:inherit}.rec b span.rp{color:var(--good)}.rec b span.rn{color:var(--bad)}
.wk{display:grid;gap:10px;grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}.wk .tb{border:1px solid var(--faint);border-radius:10px;padding:10px 12px}
.wk h3{margin:0 0 6px;font-size:14px}.wk li{display:flex;gap:8px;align-items:baseline;padding:3px 0;border-top:1px solid var(--faint);font-size:13.5px}.wk ul{list-style:none;margin:0;padding:0}
.wk li .n{margin-left:auto;white-space:nowrap;font-weight:700}.wk li small{color:var(--muted)}
.fsw{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}.fsw button{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:4px 12px;font:600 13px var(--body);cursor:pointer}
.fsw button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.fd h3{display:inline;font-size:13px;color:var(--muted);margin:0;font-family:var(--body);letter-spacing:.04em;text-transform:uppercase}.fday{border-top:1px solid var(--faint);padding:8px 0}.fgrp{border-top:1px solid var(--faint);padding:6px 0 6px 14px}.fgrp>summary{display:flex;align-items:baseline;gap:8px;cursor:pointer;font-size:13.5px}.fgrp>summary .gl{flex:1}.fgrp>summary .net{font-weight:800;white-space:nowrap}.fgrp .fi{padding-left:4px}.fgrp .c{font-size:11.5px;color:var(--muted)}.fday>summary{cursor:pointer;list-style-position:outside}.fday .fi:first-of-type{border-top:0}
.fi{display:grid;grid-template-columns:22px 1fr auto;gap:2px 8px;align-items:baseline;padding:6px 0;border-top:1px solid var(--faint);font-size:13.5px}
.fi .m{font-weight:800}.fi.W .m{color:var(--good)}.fi.L .m{color:var(--bad)}.fi.L{opacity:.8}.fi .c{font-size:11.5px;color:var(--muted)}
.fi .net{font-weight:800;white-space:nowrap;text-align:right}.fi.W .net{color:var(--good)}.fi.L .net{color:var(--muted)}
.rhc{font-style:normal;font-size:10.5px;font-weight:600;color:var(--muted);border:1px solid var(--faint);border-radius:4px;padding:0 5px;margin-left:4px;white-space:nowrap;cursor:help}.rhc b{color:var(--ink);font-weight:800}
.fi .tgs{grid-column:2/4;display:flex;flex-wrap:wrap;gap:3px 4px;align-items:center;margin-top:1px}.tgc{display:inline-block;font:600 10.5px/1.6 var(--body);padding:0 6px;border-radius:999px;border:1px solid var(--faint);background:var(--sunk);color:var(--ink);white-space:nowrap}.tgc.ar{background:none;color:var(--muted);font-weight:500;font-style:italic}
.fi .also{flex-basis:100%;font-size:11.5px;color:var(--muted)}.fi .also>summary{cursor:pointer;width:max-content;max-width:100%}.fi .also .ap{display:inline-flex;flex-wrap:wrap;gap:3px;align-items:center;margin:4px 12px 0 0}.fi .also .ap b{font-weight:600;color:var(--ink);margin-right:1px}.fi .lg .tgc{font-size:10px;margin-left:4px;vertical-align:1px}
.fi .lg{grid-column:2/4;display:flex;flex-wrap:wrap;gap:2px 10px;font-size:12.5px}.fi .lg span.W{color:var(--good)}.fi .lg span.L{color:var(--bad)}.fi .lg span.V{color:var(--muted)}
.lt table{width:100%;border-collapse:collapse;font-size:13px}.lt td,.lt th{padding:4px 6px;border-top:1px solid var(--faint);text-align:right}.lt td:first-child,.lt th:first-child{text-align:left}
.rp{color:var(--good)}.rn{color:var(--bad)}
.arq .fgrp{padding-left:0}.arq .aqin{padding-left:12px}.arq .ast>summary{font-size:13px}.arq table{width:100%;border-collapse:collapse;margin:4px 0 8px;font-size:12.5px}.arq td,.arq th{text-align:right;padding:3px 6px 3px 0;border-top:1px solid var(--faint);white-space:nowrap}.arq td:first-child,.arq th:first-child{text-align:left}.aqs{margin:6px 0 4px}.aqs button{padding:2px 9px;font-size:12px}.aqs small{opacity:.7;font-weight:400}.arq .tb{min-width:0}.aqw{overflow-x:auto;max-width:100%}.arq td{white-space:nowrap}.arq table{font-size:12.5px}.arq th,.arq td{padding-right:6px}.arq .apx{display:block;font-size:11.5px;color:var(--muted);white-space:normal}.arq th.apc{border-left:1px solid var(--faint);padding-left:6px}.arq td.apc{background:color-mix(in srgb,var(--faint) 35%,transparent)}
.win h3{margin:14px 0 4px;font-size:15px}.win h3 small{font-weight:400;font-size:12px}.win .wt td,.win .wt th{white-space:nowrap}.win .wt td.l{white-space:normal}.win .wt td.l small{display:block;color:var(--muted);font-size:11px}
.win tr.wg td{padding-top:10px;font-size:13.5px;border-top:1px solid color-mix(in srgb,var(--ink) 45%,transparent)}.win th.apc,.win td.apc{border-left:1px solid var(--faint)}.wctl{align-items:center}.wctl .small{margin:0 2px 0 6px}
.wpdf{margin-left:auto;border:1px solid var(--ink)!important;background:var(--ink)!important;color:var(--bg)!important;font-weight:700!important}.wpdf:disabled{opacity:.6}.wpdf-open{align-self:center;font-weight:700;font-size:13px;margin-left:8px}
@media (max-width:560px){.win .wn,.win .apc{display:none}.wpdf{margin-left:0}}@media (max-width:480px){.win .wp{display:none}}
.vd{display:inline-block;border-radius:999px;padding:1px 9px;font-size:11.5px;font-weight:700;white-space:nowrap}
.vd.proven{background:color-mix(in srgb,var(--good) 20%,transparent);color:var(--good)}.vd.promising{background:color-mix(in srgb,#6CB4FF 22%,transparent);color:#6CB4FF}
.vd.unproven,.vd.too{background:var(--sunk);color:var(--muted)}.vd.nb{background:transparent;color:var(--muted);border:1px dashed var(--faint)}.vd.losing{background:color-mix(in srgb,var(--bad) 18%,transparent);color:var(--bad)}
.pf td.l{white-space:normal}td.hold{white-space:nowrap;text-align:left}td.hold small{white-space:normal;min-width:120px}.tods{display:inline-block;margin-right:7px;font-size:11.5px}.hok{color:var(--good);margin-right:4px}.pf small{display:block;color:var(--muted);font-size:11.5px}
.spark{width:100%;height:56px;display:block;margin:4px 0 10px}
.sph{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 16px}.sph h2{margin-right:auto}
.pf small.holdm{display:none}
@media (max-width:640px){.pf th:nth-child(3),.pf td:nth-child(3),.pf th:nth-child(5),.pf td:nth-child(5),.pf th:nth-child(8),.pf td:nth-child(8){display:none}.pf small.holdm{display:block;margin-top:3px;line-height:1.5}.holdm .hl{display:block}}
.calw{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:flex-start}.calc{flex:0 1 330px;width:100%;max-width:360px}.calsvg{width:100%;height:auto;display:block}.calsvg text{fill:var(--muted);font:11px var(--body)}.calsvg .calax{fill:var(--ink);font-size:12px}.calkey{display:flex;flex-wrap:wrap;gap:4px 12px;margin:0 0 6px}.calk{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;color:var(--muted)}.calk i{display:inline-block;width:10px;height:10px;border-radius:50%;box-sizing:border-box}.calk i.o{background:#60A5FA}.calk i.m{border:2px solid #95A6B0}.calk i.d{width:16px;height:0;border-radius:0;border-top:2px dashed var(--muted)}.cals{flex:1 1 260px;min-width:0}.calh3{font-size:15px;margin:0 0 6px}.calnum summary{cursor:pointer;color:var(--muted);font-size:13px}.calr{background:none;border:0;color:var(--ink);font:inherit;text-align:left;cursor:pointer;padding:0}.calr:hover{text-decoration:underline}tr.calon td{background:color-mix(in srgb,#60A5FA 13%,transparent)}.calt td:not(.l),.dryt td:not(.l){white-space:nowrap}.calt td small,.dryt td small{display:block;color:var(--muted);font-size:11.5px}.calmore{margin-top:8px;border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:4px 12px;font:600 13px var(--body);cursor:pointer}.dryt th.dryg{text-align:center;border-bottom:1px solid var(--faint)}.dryt td small.drym,.calt td small.calbm{display:none}@media (max-width:640px){.dryt td small.drym,.calt td small.calbm{display:block}.calb{display:none}.dryx,.calx{display:none}}
.bnav{position:sticky;top:var(--tbh,0px);z-index:5;display:flex;gap:6px;overflow-x:auto;padding:8px 0;margin:0 0 12px;background:var(--bg);scrollbar-width:none;align-items:center}.bnav::-webkit-scrollbar{display:none}.bnav .small{flex:none;margin-right:2px}.bnav a{flex:none;border:1px solid var(--faint);border-radius:999px;padding:5px 12px;font:600 13px var(--body);color:var(--ink);text-decoration:none;white-space:nowrap}.bnav a:hover,.bnav a:focus-visible{border-color:var(--ink)}.bnav a.ext{color:var(--muted)}
.bsec{scroll-margin-top:calc(var(--tbh,0px) + 60px)}.drs .dr1 td{text-align:right}.drs .dr1 td.l{text-align:left}.drs .dr1 td.l small{display:block;color:var(--muted);font-size:11px}.drs .dr1 td.wp{white-space:nowrap}.drt{display:inline-block;font-size:11.5px;font-weight:700;border-radius:999px;padding:0 8px;border:1px solid}.drt-tough{color:#fff;background:var(--bad);border-color:var(--bad)}.drt-stough{color:var(--bad)}.drt-neutral{color:var(--muted);border-color:var(--faint)}.drt-ssoft{color:var(--good)}.drt-soft{color:#0b2e17;background:var(--good);border-color:var(--good)}@media (max-width:560px){.drs .wp{display:none}}.thr .thr1 td.l small{display:block;font-weight:400;color:var(--muted);font-size:11px}.thr .thr1 tr.own td.l{box-shadow:inset 3px 0 0 #F2C14E;padding-left:9px}.thr .thr1 td{text-align:right}.thr .thr1 td.l,.thr .thr1 td.hold{text-align:left}.thr .thr1 td small{display:block}.t3r{display:inline-block;font-size:10.5px;font-weight:600;color:#F2C14E;border:1px solid #F2C14E;border-radius:999px;padding:0 6px;margin-left:4px;vertical-align:1px}.thr .thr1 td.wp{white-space:nowrap}.thrmore{margin:6px 0 4px;background:none;border:1px solid var(--line,#2a2f36);color:var(--muted);border-radius:999px;padding:5px 12px;font:inherit;font-size:12.5px;cursor:pointer}.thr h3 small{font-weight:400;font-size:12px}@media (max-width:560px){.thr .wp{display:none}}.fgm table{width:100%;border-collapse:separate;border-spacing:3px;font-size:13px}.fgm th{font-size:12px;color:var(--muted);font-weight:600;text-align:center;padding:2px 4px;vertical-align:bottom}.fgm th small{display:block;font-weight:400;font-size:11px}.fgm td.l,.fgm th.l{text-align:left;padding:4px 6px 4px 0}.fgm td.fgc{text-align:center;border-radius:6px;padding:5px 4px;background:var(--sunk);min-width:64px}.fgm td.fgc b{display:block;font-weight:800;font-size:14px}.fgm td.fgc small{display:block;font-size:11px;color:var(--muted)}.fgm td.up{background:color-mix(in srgb,var(--good) 24%,transparent)}.fgm td.up b{color:var(--good)}.fgm td.dn b{color:var(--bad)}.fgm td.few{opacity:.5}.fgm td.na{background:transparent;color:var(--muted)}.fgm tr.all td{border-bottom:1px solid var(--faint)}.fgm tr.all td.l{font-weight:700}.fgm .upnow{border-left:3px solid var(--good);background:var(--sunk);border-radius:6px;padding:8px 12px;font-size:13.5px;margin:4px 0 10px;display:flex;flex-wrap:wrap;gap:6px;align-items:center}.fgm .upnow .h{font-weight:700;margin-right:4px}.fgm .upnow .h small{font-weight:400;color:var(--muted)}.fgm .upc{border:1px solid color-mix(in srgb,var(--good) 45%,transparent);border-radius:999px;padding:3px 10px;white-space:nowrap}.fgm .upc b{color:var(--good)}.fgm .upc small{color:var(--muted)}.fgm .upnow .more{color:var(--muted);font-size:12.5px}@media (max-width:560px){.fgm .upc{white-space:normal}}.fgm h3{margin:14px 0 4px}@media (max-width:560px){.fgm td.fgc{min-width:0;padding:4px 2px}.fgm td.fgc b{font-size:13px}.fgm td.l{font-size:12px}}.bq{display:block;font-size:12.5px;color:var(--muted);margin:2px 0 8px}
.crit .crcall{border-left:3px solid var(--good);background:var(--sunk);border-radius:6px;padding:9px 12px;font-size:13.5px;margin:6px 0 10px}.crit .crcall small{display:block;color:var(--muted);margin-top:4px;font-size:12px}
.crit .bh{display:inline-block;font-size:10.5px;font-weight:700;color:var(--good);border:1px solid color-mix(in srgb,var(--good) 45%,transparent);border-radius:999px;padding:0 6px;margin-left:6px;white-space:nowrap}
.crit td.l{white-space:normal;min-width:150px}.crit .crf{align-items:center;margin-top:-4px}.crit .crfl{font-size:12.5px;color:var(--muted);margin-right:2px}.crit .crsn{margin:0 0 8px}.crit .crhid{margin:0 0 4px;font-size:12px}.crit th.fw,.crit td.fw{border-left:1px solid var(--faint);padding-left:6px}.crit td.fw small{font-size:11px}.crit .tz{font-weight:400;font-size:12px;color:var(--muted);margin-left:6px}
@media (max-width:560px){.crit th:nth-child(3),.crit td:nth-child(3),.crit th:nth-child(4),.crit td:nth-child(4){display:none}.crit td.l{min-width:130px}.crit td.fw small{display:none}.crit .crfl{flex-basis:100%}}.crit .crb>summary{font-size:14px}.crit .crb{padding-left:0}.crit .best{display:block;font-size:11.5px;color:var(--good);white-space:normal}
.ptabs{display:flex;gap:6px;margin:10px 0 14px;flex-wrap:wrap}.ptabs button{border:1px solid var(--faint);background:none;color:var(--ink);border-radius:999px;padding:6px 14px;font:600 14px var(--body);cursor:pointer}.ptabs button[aria-selected="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
</style></head><body><div class="wrap">
<header><div><div class="eyebrow">All sports</div><h1>Profit</h1></div></header>
<div class="ptabs" role="tablist" aria-label="Profit views"><button type="button" role="tab" data-ptab="main" aria-selected="true">Profit</button><button type="button" role="tab" data-ptab="breakdowns" aria-selected="false">Breakdowns</button><button type="button" role="tab" data-ptab="winners" aria-selected="false">What winners share</button></div>
<main id="main"></main><div id="btab" hidden></div><div id="wtab" hidden>__WINNERS__</div>
<footer>Everything the site recommends, graded at the price it showed, 1 unit per bet. Prediction-market picks follow the site's rules on the last pregame quote (Kalshi includes its fee); Value tags use the tagged book's price when the tag first appeared, and Beat close compares it with that book's last price before the game; for prediction-market picks Beat close is Pinnacle's fair (no-vig) closing chance minus the price paid, fee included, when Pinnacle priced the same bet (positive = better than the sharpest closing line, the quickest sign of a real edge); parlays are every card on the Plays / Parlays tabs, frozen before their first game. Verdicts: Proven = the 95% range of the return is above zero (30+ bets; the range counts bets on the same day as moving together) and the rule still stands after allowing for how many rules are being tested (Benjamini-Hochberg, 10% false-discovery rate); Not bettable = graded at a price no book pays (our own fair, or same-game legs multiplied); totals count each bet once; Losing = below zero; Promising = beats the closing line by a clear margin; Too early = fewer than 30 bets. Skill vs mkt = 1 − Brier score of our chance ÷ Brier score of the market’s chance on the same bets (the market’s fair with the vig out for tags, Kalshi’s price paid without the fee for prediction-market picks): above 0 means our chance forecast these bets better than the price did, with its 95% range.</footer>
</div><script>
const D = __DATA__;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const pc = (v, d = 1) => v == null ? '–' : `<span class="${v >= 0 ? 'rp' : 'rn'}">${v >= 0 ? '+' : ''}${(v * 100).toFixed(d)}%</span>`;
const un = v => v == null ? '–' : `<span class="${v >= 0 ? 'rp' : 'rn'}">${v >= 0 ? '+' : ''}${v.toFixed(1)}u</span>`;
const VL = {proven: 'Proven', promising: 'Promising', unproven: 'Unproven', 'too early': 'Too early', losing: 'Losing', 'not bettable': 'Not bettable'};
const vd = v => `<span class="vd ${v === 'too early' ? 'too' : v === 'not bettable' ? 'nb' : v}"${v === 'not bettable' ? ' title="Graded at our own fair price (NHL same-game combos) or at the legs multiplied (NFL same-game parlays). No book pays either, so its return is not one you could have made."' : ''}>${VL[v]}</span>`;
const skc = c => c.skill == null ? '<span class="muted">–</span>' : c.skill_same ? '<span class="muted" title="This rule’s chance is the market’s own fair">= market</span>'
  : `${pc(c.skill, 1)}<small>± ${c.skill_se != null ? (1.96 * c.skill_se * 100).toFixed(1) : '–'}% · ${c.skill_n}</small>`;
function spark(c){
  if (!c || c.length < 2) return '';
  const ys = c.map(p => p[1]), lo = Math.min(0, ...ys), hi = Math.max(0, ...ys), W = 600, H = 56, X = i => i / (c.length - 1) * W, Y = v => H - 4 - (v - lo) / ((hi - lo) || 1) * (H - 8);
  const last = ys[ys.length - 1];
  return `<svg class="spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Units over time"><line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="var(--faint)" stroke-dasharray="4 4"/><polyline fill="none" stroke="${last >= 0 ? 'var(--good)' : 'var(--bad)'}" stroke-width="2.5" points="${c.map((p, i) => X(i) + ',' + Y(p[1])).join(' ')}"/></svg>`;
}

// ---- what actually worked
const FE = D.feed || {items: [], types: [], legs: []};
let FF = {w: true, s: 'all'}; try { Object.assign(FF, JSON.parse(localStorage.getItem('simfeed-v1') || '{}')); } catch (e) {}
const usd = v => `<span class="${v >= 0 ? 'rp' : 'rn'}">${v >= 0 ? '+' : '−'}$${Math.abs(v).toFixed(2)}</span>`;
const dayL = d => new Date(d + 'T12:00:00').toLocaleDateString([], {weekday: 'short', month: 'short', day: 'numeric'});
function working(){
  const T = FE.types || []; if (!T.length) return '';
  const up = T.filter(t => t.net > 0).slice(0, 4), dn = T.filter(t => t.net < 0).slice(-4).reverse();
  const lab = t => t.cat.toUpperCase().startsWith(t.sport.toUpperCase()) ? esc(t.cat) : `${esc(t.sport.toUpperCase())} ${esc(t.cat)}`;
  const li = t => `<li><span><b>${lab(t)}</b><small> · won ${t.w} of ${t.n}</small></span><span class="n">${usd(t.net)}</span></li>`;
  return `<section class="panel"><div class="phead"><h2>What’s working</h2><span class="small muted">last 30 days · $${FE.stake.straight} a straight bet, $${FE.stake.parlay} a parlay</span></div>
    <div class="wk"><div class="tb"><h3>Making money</h3><ul>${up.map(li).join('') || '<li class="muted">Nothing in profit yet.</li>'}</ul></div>
    <div class="tb"><h3>Losing money</h3><ul>${dn.map(li).join('') || '<li class="muted">Nothing losing.</li>'}</ul></div></div></section>`;
}
function you(){
  const Y = FE.you; if (!Y || !Y.n) return '';
  return `<section class="panel"><div class="phead"><h2>If you bet every pick</h2><span class="small muted">last 30 days · every over, ladder and parlay the site tracked that you’d play, at $${FE.stake.straight} straight, $${FE.stake.parlay} parlay</span></div>
    <div class="rec"><div><b>${usd(Y.net)}</b><span>net</span></div><div><b>${Y.w}-${Y.n - Y.w}</b><span>won-lost</span></div><div><b>${pc(Y.net / Y.staked)}</b><span>return on $${Math.round(Y.staked).toLocaleString()} staked</span></div></div></section>`;
}
// each bet type's bets are built only when its group is opened (2026-12-30 site check: building every one made the page
// ~378,000 elements, ~340,000 of them inside closed groups)
let FGB = [], FROW = null;
document.addEventListener('toggle', e => { const d = e.target; if (!d.open || !d.dataset || d.dataset.fg == null || d.dataset.fgd) return;
  d.dataset.fgd = '1'; const L = FGB[+d.dataset.fg] || []; d.insertAdjacentHTML('beforeend', L.length ? L.map(FROW).join('') : '<p class="small muted" style="margin:4px 0">No winners.</p>'); }, true);
function feed(){
  FGB = [];
  const sports = [...new Set(FE.items.map(x => x.sport))];
  const A = FE.items.filter(x => FF.s === 'all' || x.sport === FF.s), I = A.filter(x => !FF.w || x.res === 'W');   // totals always count every bet
  const sw = `<div class="fsw"><button data-fw="1" aria-pressed="${FF.w}" title="Inside each bet type, list only the winners">Winners only</button>${['all', ...sports].map(k => `<button data-fs="${k}" aria-pressed="${FF.s === k}">${k === 'all' ? 'All sports' : k.toUpperCase()}</button>`).join('')}</div>`;
  const days = [...new Set(I.map(x => x.date))];
  const tip = x => esc(`${x.t === 'bet' ? x.cat + ' · ' + (x.book || '') : x.cat}${x.q ? ' · our chance ' + Math.round(x.q * 100) + '%' : ''}`);
  // every tag the bet had that day besides its bet type, his archetype / role, his other tagged lines (owner 2026-11-25)
  const TGL = FE.tagl || [], PTL = FE.pt || [], CS = FE.cs || {};
  const tgc = i => { const t = TGL[i]; return t ? `<span class="tgc" title="${esc(t[1])}">${esc(t[0])}</span>` : ''; };
  const legTg = L => { const P = L.pt && PTL[L.pt[0]]; return P && L.pt[1] >= 0 ? P[1][L.pt[1]][1].map(tgc).join('') : ''; };
  const tgRow = x => { const P = x.pt && PTL[x.pt[0]]; if (!P) return '';
    const own = new Set(CS[x.cat] || []), mine = x.pt[1] >= 0 ? P[1][x.pt[1]][1].filter(i => !own.has(i)) : [], oth = P[1].filter((_, j) => j !== x.pt[1]);
    const ch = mine.map(tgc).join('') + (P[0] ? `<span class="tgc ar" title="${x.sport === 'nfl' ? 'His role this season' : 'His playstyle archetype (latest)'}">${esc(P[0])}</span>` : '');
    const al = oth.length ? `<details class="also"><summary>${oth.length} other tagged line${oth.length > 1 ? 's' : ''} that day</summary>${oth.map(([p, ts]) => `<span class="ap"><b>${esc(p)}</b>${ts.map(tgc).join('')}</span>`).join('')}</details>` : '';
    return ch || al ? `<span class="tgs">${ch}${al}</span>` : ''; };
  // rungs above the 50/50 rung on his Kalshi ladder when the bet was graded (owner 2026-11-26; profit.py rung_heights)
  const rhc = h => h == null ? '' : ` <i class="rhc" title="${h === 0 ? 'The Kalshi rung priced nearest 50/50 on his ladder' : `${Math.abs(h)} rung${Math.abs(h) === 1 ? '' : 's'} ${h > 0 ? 'above' : 'below'} the Kalshi rung priced nearest 50/50 on his ladder`} (last pregame quote)">${h === 0 ? '<b>50/50</b>' : `50/50 <b>${h > 0 ? '+' : '−'}${Math.abs(h)}</b>`}</i>`;
  const row = x => `<div class="fi ${x.res}" title="${tip(x)}"><span class="m">${x.res === 'W' ? '✓' : '✗'}</span><span><b>${x.t === 'parlay' ? `${esc(x.cat)}${x.tier ? ` · ${esc(x.tier)}` : ''}` : esc(x.title)}</b>${rhc(x.h)}
      <span class="c"> · ${esc(x.sport.toUpperCase())}${x.pay ? ` · ${x.pay.toFixed(x.pay < 10 ? 2 : 0)}x` : ''}</span></span>
      <span class="net">${usd(x.net)}</span>${x.t === 'parlay' ? `<span class="lg">${x.legs.map(L => `<span class="${L.res || ''}">${L.res === 'W' ? '✓' : L.res === 'L' ? '✗' : '·'} ${esc(L.lab)}${L.sport ? ` <small>${esc(L.sport.toUpperCase())}</small>` : ''}${legTg(L)}</span>`).join('')}</span>` : tgRow(x)}</div>`;
  FROW = row;
  const tot = A.reduce((s, x) => s + x.net, 0), w = A.filter(x => x.res === 'W').length;
  return `<section class="panel fd"><div class="phead"><h2>Results</h2><span class="small muted">last ${FE.days} days · ${w} of ${A.length} won · net ${usd(tot)}</span></div>${sw}
    ${PTL.length ? '<p class="small muted" style="margin:-4px 0 8px">Under each bet: every other tag it had that day (the bet type it’s listed under is left out), his playstyle / role in grey, and his other tagged lines that day. Parlay legs show their tags too.</p>' : ''}
    ${days.map((d, i) => { const XA = A.filter(x => x.date === d), n = XA.reduce((s, x) => s + x.net, 0);
      // one line per bet type that day (record and net), its bets inside
      const G = {}; XA.forEach(x => { const k = x.sport + '|' + x.cat; (G[k] = G[k] || []).push(x); });
      const grp = Object.values(G).sort((a, b) => b.reduce((s, x) => s + x.net, 0) - a.reduce((s, x) => s + x.net, 0)).map(L => {
        const w = L.filter(x => x.res === 'W'), nn = L.reduce((s, x) => s + x.net, 0), show = FF.w ? w : L;
        const lab = L[0].cat.toUpperCase().startsWith(L[0].sport.toUpperCase()) ? L[0].cat : `${L[0].sport.toUpperCase()} ${L[0].cat}`;
        return `<details class="fgrp" data-fg="${FGB.push(show) - 1}"><summary><span class="gl"><b>${esc(lab)}</b> <span class="c">won ${w.length} of ${L.length}</span></span><span class="net">${usd(nn)}</span></summary></details>`; }).join('');
      const XU = XA.filter(x => !x.dup), nu = XU.reduce((s, x) => s + x.net, 0);   // the day's total counts each bet once
      return `<details class="fday"${i === 0 ? ' open' : ''}><summary><h3>${dayL(d)} · ${XU.filter(x => x.res === 'W').length}-${XU.filter(x => x.res === 'L').length} · net ${usd(nu)}</h3></summary>${grp}</details>`; }).join('') || '<p class="note">Nothing graded in this view yet.</p>'}</section>`;
}
function edgeTable(){
  const E = D.edges || []; if (!E.length) return '';
  const pc0 = v => (v >= 0 ? '+' : '−') + Math.abs(Math.round(v * 100)) + '%';
  const tb = c => `<div class="tb"><h3>${esc(c.cat)}</h3><p class="small muted" style="margin:0 0 4px">${c.n} bets · hit ${Math.round(c.hit * 100)}% · return ${pc0(c.roi)}</p><table><thead><tr><th>Claimed edge</th><th>Bets</th><th>Hit</th><th>Ours</th><th>Return</th></tr></thead><tbody>${c.bands.map(b => `<tr><td>${esc(b.lab)}</td><td>${b.n}</td><td>${(b.hit * 100).toFixed(1)}%</td><td class="muted">${(b.ours * 100).toFixed(1)}%</td><td class="${b.roi >= 0 ? 'rp' : 'rn'}">${pc0(b.roi)}${b.n < 30 ? ' <small class="muted">few</small>' : ''}</td></tr>`).join('')}</tbody></table></div>`;
  return `<section class="panel lt"><details><summary style="cursor:pointer"><h2 style="display:inline">Results by claimed edge</h2> <span class="small muted">ladder candidates · ladder edges · Pinnacle / consensus moves</span></summary>
    <p class="note" style="margin:8px 0">Each bet grouped by the edge we claimed when it was flagged (our chance against the price; Kalshi with its fee). Hit = how often it won; Ours = the chance we gave it on average. If the big claimed edges hit no more often than the small ones, the model is overconfident there. Fewer than 30 bets in a band is noise.</p>
    <div class="trk">${E.map(tb).join('')}</div></details></section>`;
}
function oddsTable(){
  const O = (FE.odds || []).filter(b => b.sport === FF.s); if (!O.length) return '';
  const sports = [...new Set((FE.odds || []).map(b => b.sport))].filter(k => k !== 'all');
  const sw = `<div class="fsw">${['all', ...sports].map(k => `<button data-fs="${k}" aria-pressed="${FF.s === k}">${k === 'all' ? 'All sports' : k.toUpperCase()}</button>`).join('')}</div>`;
  const tb = (t, lab) => { const R = O.filter(b => b.t === t); if (!R.length) return '';
    const n = R.reduce((s, b) => s + b.n, 0), w = R.reduce((s, b) => s + b.w, 0), e = R.reduce((s, b) => s + b.exp, 0), net = R.reduce((s, b) => s + b.net, 0);
    return `<div class="tb"><h3>${lab}</h3><p class="small muted" style="margin:0 0 4px">${n} bets · won ${w} vs ${e.toFixed(0)} priced · ${usd(net)}</p><table><thead><tr><th>Odds</th><th>Bets</th><th>Won</th><th>Priced</th><th>Net</th><th>Return</th></tr></thead><tbody>${R.map(b => `<tr><td>${esc(b.lab)}</td><td>${b.n}</td><td>${b.w}</td><td class="muted">${b.exp.toFixed(1)}</td><td>${usd(b.net)}</td><td class="${b.roi >= 0 ? 'rp' : 'rn'}">${b.roi >= 0 ? '+' : '−'}${Math.abs(Math.round(b.roi * 100))}%${b.n < 30 ? ' <small class="muted">few</small>' : ''}</td></tr>`).join('')}</tbody></table></div>`; };
  return `<section class="panel lt"><div class="phead"><h2>Results by odds</h2><span class="small muted">last 30 days · $${FE.stake.straight} straight, $${FE.stake.parlay} parlay</span></div>${sw}
    <div class="trk">${tb('straight', 'Straight bets')}${tb('parlay', 'Parlays')}</div>
    <p class="note" style="margin:8px 0 0">Every bet in ‘If you bet every pick’, grouped by the odds it was taken at. Won vs Priced = wins against what the odds imply (the price includes the book’s margin, so winning exactly what’s priced still loses a little). Fewer than 30 bets in a range is noise.</p></section>`;
}
const AOPEN = new Set();
document.addEventListener('toggle', e => { const d = e.target; if (!d.dataset || !d.dataset.ak) return;
  d.open ? AOPEN.add(d.dataset.ak) : AOPEN.delete(d.dataset.ak); }, true);
function archOdds(R0, nfl){
  // NBA straights: archetype -> bet type -> odds (owner 2026-11-06: 'sort nba straight bets by player archetype then odds',
  // 'further break down by bet type', 'archetypes then bet type then odds'); NFL: role -> bet type -> odds (owner 2026-11-08)
  const R = (nfl ? R0 : FE.odds_arch) || []; if (!R.length) return '';
  const ALL = nfl ? 'All roles' : 'All archetypes', PF = nfl ? 'nfl:' : '';
  const pc0 = v => (v >= 0 ? '+' : '−') + Math.abs(Math.round(v * 100)) + '%';
  const SO = ['Points', 'Rebounds', 'Assists', 'Threes', 'Double-double', 'Triple-double', 'First basket', 'Receiving yds', 'Catches', 'Rushing yds', 'Passing yds', 'Anytime TD', 'Game lines', 'Other'];
  // every prop posted (allprops.py, owner 2026-11-09: 'collect all the props that win per archetype per odds range'):
  // vs mates = won vs what every type's props at the same stat x odds range won per unit priced
  const mate = t => t.an && t.ax ? t.aw / t.ax - 1 : null;
  const mc = t => { const v = mate(t); return v == null ? '<span class="muted">–</span>' : `<span class="${v >= 0 ? 'rp' : 'rn'}">${pc0(v)}</span>${t.an < 100 ? ' <small class="muted">few</small>' : ''}`; };
  const rec = t => `<span class="c">${t.n ? `${t.n} bets · won ${t.w} vs ${t.exp.toFixed(0)} priced` : 'no bets of ours'}${t.an ? `<span class="apx"> · every prop ${t.an.toLocaleString()}: won ${t.aw.toLocaleString()} vs ${Math.round(t.ae).toLocaleString()} priced · vs mates ${mc(t)}</span>` : ''}</span>`;
  const net = t => t.n ? `<span class="net ${t.roi >= 0 ? 'rp' : 'rn'}">${usd(t.net)} · ${pc0(t.roi)}${t.n < 30 ? ' <small class="muted">few</small>' : ''}</span>` : '<span class="net muted">–</span>';
  const trow = b => `<tr><td>${esc(b.lab)}</td>${b.n ? `<td>${b.n}</td><td>${b.w}</td><td class="muted">${b.exp.toFixed(1)}</td><td>${usd(b.net)}</td><td class="${b.roi >= 0 ? 'rp' : 'rn'}">${pc0(b.roi)}${b.n < 30 ? ' <small class="muted">few</small>' : ''}</td>` : '<td class="muted">0</td><td></td><td></td><td></td><td></td>'}<td class="apc">${b.an ? `${b.aw}<small class="muted"> / ${b.ae.toFixed(1)} · ${b.an}</small>` : '<span class="muted">–</span>'}</td><td class="apc">${mc(b)}</td></tr>`;
  const table = B => `<div class="aqw"><table><thead><tr><th>Odds</th><th>Bets</th><th>Won</th><th>Priced</th><th>Net</th><th>Return</th><th class="apc" title="Every over posted at Hard Rock / Novig / Kalshi, last price before the start: won / priced · how many">Every prop</th><th class="apc" title="Won vs what every other type of player’s props at the same stat and odds range won per unit priced. Takes out the longshot / margin effect that makes long prices lose for everyone.">vs mates</th></tr></thead><tbody>${B.map(trow).join('')}</tbody></table></div>`;
  const stat = (a, t) => { const k = PF + a + '|' + t.st;
    return `<details class="fgrp ast" data-ak="${esc(k)}"${AOPEN.has(k) ? ' open' : ''}><summary><span class="gl"><b>${esc(t.st)}</b> ${rec(t)}</span>${net(t)}</summary>${table(R.filter(b => b.arch === a && b.st === t.st && b.lab !== 'all'))}</details>`; };
  const arch = t => { const S = R.filter(b => b.arch === t.arch && b.lab === 'all' && b.st !== 'all').sort((x, y) => SO.indexOf(x.st) - SO.indexOf(y.st));
    return `<details class="fgrp" data-ak="${esc(PF + t.arch)}"${AOPEN.has(PF + t.arch) ? ' open' : ''}><summary><span class="gl"><b>${esc(t.arch)}</b> ${rec(t)}</span>${net(t)}</summary><div class="aqin">${S.map(x => stat(t.arch, x)).join('')}</div></details>`; };
  const tot = R.filter(b => b.lab === 'all' && b.st === 'all').sort((a, b) => (b.arch === ALL) - (a.arch === ALL) || b.n - a.n || (b.an || 0) - (a.an || 0));
  const apn = `<p class="note" style="margin:0 0 8px"><b>Every prop</b> = every over posted at Hard Rock, Novig and Kalshi at its last price before the start, graded (not just ours). <b>vs mates</b> compares a group with every other type of player at the same stat and odds range, so the longshot margin that sinks everyone’s long prices is taken out: +10% = won 10% more than its price-mates. In the first study (Oct 20 – Nov 8 books, Kalshi since January) these mostly flipped from one half to the other; only a few leaned the same way twice (rim protector threes overs overpriced, pass-first guard assists a little underpriced). Under 100 props is noise.</p><p class="note" style="margin:0 0 8px"><a href="#b-win" data-bj="b-win">Every range that’s up, NBA and NFL in one list, with a PDF ↓</a></p>`;
  if (nfl) return `<section class="panel lt arq"><div class="phead"><h2>NFL straights by role</h2><span class="small muted">role → bet type → odds · last 30 days · $${FE.stake.straight} a bet</span></div>
    <p class="note" style="margin:0 0 8px">Every NFL straight in ‘If you bet every pick’, grouped by the player’s role this season (backs by how much of their work is catches, pass-catching vs blocking tight ends, dual-threat vs pocket QBs, slot vs outside receivers from the depth chart), then the stat, then the odds it was taken at (the book’s price, Kalshi with its fee). Game lines have their own row. Tap a row to open it. One prop can count under several tracked rules, and fewer than 30 bets is noise.</p>
    ${apn}${tot.map(arch).join('')}</section>`;
  return `<section class="panel lt arq"><div class="phead"><h2>NBA straights by archetype</h2><span class="small muted">archetype → bet type → odds · last 30 days · $${FE.stake.straight} a bet</span></div>
    <p class="note" style="margin:0 0 8px">Every NBA straight in ‘If you bet every pick’, grouped by the player’s playstyle (the same 8 types as the NBA page chip), then the stat, then the odds it was taken at (the book’s price, Kalshi with its fee). Tap a row to open it. One prop can count under several tracked rules, and fewer than 30 bets is noise.</p>
    ${apn}${tot.map(arch).join('')}</section>`;
}
// ---- Winning odds ranges (owner 2026-12-03, a Discord request passed on: 'put all positive odds ranges by archetype for NBA and by
// role for nfl into a downloadable pdf' + 'make it visible on the site too'): every archetype / role x stat x odds cell of the two
// sections above that won more than priced and made money, with N+ bets (20+ = the cut behind the ladder stars); PDF via jsPDF
const ST_ORD = ['Points', 'Rebounds', 'Assists', 'Threes', 'Double-double', 'Triple-double', 'First basket', 'Receiving yds', 'Catches', 'Rushing yds', 'Passing yds', 'Anytime TD', 'Game lines', 'Other'];
const WSK = {nba: ['All archetypes', 'unknown', 'no player'], nfl: ['All roles', 'unknown', 'Game lines']};
const WSPN = {nba: ['NBA by archetype', 'Archetype'], nfl: ['NFL by role', 'Role']};
let WF = {s: 'both', m: 20, o: 'type'};
try { Object.assign(WF, JSON.parse(localStorage.getItem('profit-win') || '{}')); } catch (e) {}
const wSel = () => WF.s === 'both' ? ['nba', 'nfl'] : [WF.s];
const wMate = b => b.an && b.ax ? b.aw / b.ax - 1 : null;
const wPc = v => (v >= 0 ? '+' : '−') + Math.abs(Math.round(v * 100)) + '%';
function winRows(sp){
  const R = (sp === 'nfl' ? FE.odds_role : FE.odds_arch) || [], OB = FE.bands || [];
  const X = R.filter(b => !WSK[sp].includes(b.arch) && b.st !== 'all' && b.lab !== 'all' && b.n >= WF.m && b.w > b.exp && b.roi > 0);
  return X.sort(WF.o === 'ret' ? (a, c) => c.roi - a.roi || c.n - a.n
    : (a, c) => a.arch.localeCompare(c.arch) || ST_ORD.indexOf(a.st) - ST_ORD.indexOf(c.st) || OB.indexOf(a.lab) - OB.indexOf(c.lab));
}
const wGroups = X => { const G = new Map(); X.forEach(b => { if (!G.has(b.arch)) G.set(b.arch, []); G.get(b.arch).push(b); }); return [...G]; };
function winTable(sp){
  const X = winRows(sp), [T, L] = WSPN[sp], ty = WF.o === 'type';
  if (!X.length) return `<h3>${T}</h3><p class="note">No range with ${WF.m}+ bets is up in the last 30 days.</p>`;
  const mc = b => { const v = wMate(b); return v == null ? '<span class="muted">–</span>' : `<span class="${v >= 0 ? 'rp' : 'rn'}">${wPc(v)}</span>${b.an < 100 ? ' <small class="muted">few</small>' : ''}`; };
  const row = b => `<tr><td class="l">${ty ? esc(b.st) : `<b>${esc(b.st)}</b><small>${esc(b.arch)}</small>`}</td><td>${esc(b.lab)}</td><td>${b.n}</td><td class="rp" title="won ${b.w} vs ${b.exp.toFixed(1)} priced"><b>${wPc(b.roi)}</b>${b.n < 30 ? ' <small class="muted">few</small>' : ''}</td><td class="wp">${b.w} <span class="muted">vs ${b.exp.toFixed(1)}</span></td><td class="wn">${usd(b.net)}</td><td class="apc">${mc(b)}</td></tr>`;
  const usd0 = v => `<span class="${v >= 0 ? 'rp' : 'rn'}">${v >= 0 ? '+' : '−'}$${Math.round(Math.abs(v)).toLocaleString()}</span>`;
  const body = ty ? wGroups(X).map(([a, B]) => { const net = B.reduce((s, b) => s + b.net, 0);
      return `<tr class="wg"><td colspan="7"><b>${esc(a)}</b> <span class="small muted">${B.length} range${B.length === 1 ? '' : 's'} · ${usd0(net)}</span></td></tr>${B.map(row).join('')}`; }).join('')
    : X.map(row).join('');
  return `<h3>${T} <small class="muted">${X.length} range${X.length === 1 ? '' : 's'}</small></h3><div class="aqw"><table class="wt"><thead><tr><th>${ty ? 'Stat' : `Stat · ${L.toLowerCase()}`}</th><th>Odds</th><th>Bets</th><th>Return</th><th class="wp">Won vs priced</th><th class="wn">Net</th><th class="apc" title="Every over posted at Hard Rock / Novig / Kalshi for this ${L.toLowerCase()}, at this stat and odds range, vs what every other type’s props there won per unit priced (+ = beat them). Under 100 props is noise.">vs mates</th></tr></thead><tbody>${body}</tbody></table></div>`;
}
function winSec(){
  if (!(FE.odds_arch || []).length && !(FE.odds_role || []).length) return '';
  const btn = (k, v, lab) => `<button type="button" data-wf="${k}" data-wv="${v}" aria-pressed="${String(WF[k]) === String(v)}">${lab}</button>`;
  const ctl = `<div class="fsw">${btn('s', 'both', 'NBA + NFL')}${btn('s', 'nba', 'NBA archetypes')}${btn('s', 'nfl', 'NFL roles')}</div>
    <div class="fsw wctl"><span class="small muted">At least</span>${[10, 20, 30].map(m => btn('m', m, m + '+ bets')).join('')}<span class="small muted">Sort</span>${btn('o', 'type', 'By type')}${btn('o', 'ret', 'Best return')}<button type="button" class="wpdf" data-wpdf>⤓ Download PDF</button></div>`;
  return `<section class="panel lt win" id="winsec"><div class="phead"><h2>Winning odds ranges</h2><span class="small muted">NBA archetype / NFL role → stat → odds · last 30 days · $${FE.stake.straight} a bet</span></div>
    <p class="note" style="margin:0 0 8px">Every player type, stat and odds range from the two sections above where our straight bets won more than the odds priced and made money, with at least the bets picked below (20+ is the cut behind the ★ on NBA and NFL ladder rungs). Won vs priced = wins against what the odds imply. Picked after the fact from a window that moves every day: in the Nov 8 forward test, starred NBA straights still lost (−15% vs −18% unstarred) while starred NFL ones were up (+12% on 501). Use it as a list of where to look, not a bet rule. Under 30 bets is thin.</p>
    ${ctl}${wSel().map(winTable).join('')}</section>`;
}
const wAsc = s => String(s ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[’‘]/g, "'").replace(/[−–—]/g, '-').replace(/[→]/g, '>').replace(/[^ -~]/g, '');
const wReady = () => !!(window.jspdf && window.jspdf.jsPDF && window.jspdf.jsPDF.API.autoTable);
let W_LOADING = null, WIO = null;
function winLoad(){
  if (wReady()) return Promise.resolve();
  if (W_LOADING) return W_LOADING;
  const add = src => new Promise((res, rej) => { const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = rej; document.head.appendChild(s); });
  W_LOADING = add('https://cdnjs.cloudflare.com/ajax/libs/jspdf/2.5.1/jspdf.umd.min.js').then(() => add('https://cdnjs.cloudflare.com/ajax/libs/jspdf-autotable/3.8.2/jspdf.plugin.autotable.min.js'))
    .catch(e => { W_LOADING = null; throw e; });
  return W_LOADING;
}
// the libraries load as the section comes near the screen, so a phone tap builds the PDF at once (a download started after an async
// load loses the tap); phones get the share sheet, else an 'Open the PDF' link (the NBA Matchups tab does the same)
function winWatch(){
  if (WIO) WIO.disconnect();
  const el = document.getElementById('winsec'); if (!el || wReady() || !('IntersectionObserver' in window)) return;
  WIO = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)){ WIO.disconnect(); winLoad().catch(() => {}); } }, {rootMargin: '800px'}); WIO.observe(el);
}
const wTouch = () => { try { return matchMedia('(pointer: coarse)').matches; } catch (e) { return false; } };
async function winOut(doc, name, btn){
  if (!wTouch()){ doc.save(name); return; }
  const blob = doc.output('blob');
  try { const f = new File([blob], name, {type: 'application/pdf'});
    if (navigator.canShare && navigator.canShare({files: [f]})){ await navigator.share({files: [f], title: name}); return; } }
  catch (e) { if (e && e.name === 'AbortError') return; }
  const url = URL.createObjectURL(blob), old = document.getElementById('winpdf-open'); if (old) old.remove();
  btn.insertAdjacentHTML('afterend', `<a id="winpdf-open" class="wpdf-open" href="${url}" target="_blank" rel="noopener" download="${name}">Open the PDF</a>`);
}
async function winPdf(btn){
  const t0 = btn.textContent; btn.disabled = true; btn.textContent = 'Building PDF…';
  try {
    if (!wReady()) await winLoad();
    const doc = new window.jspdf.jsPDF({unit: 'pt', format: 'letter'}), W = doc.internal.pageSize.getWidth(), H = doc.internal.pageSize.getHeight();
    const day = String(FE.built || new Date().toISOString()).slice(0, 10), ty = WF.o === 'type';
    doc.setFont('helvetica', 'bold'); doc.setFontSize(16); doc.text('Winning Odds Ranges - NBA by Archetype, NFL by Role', W / 2, 46, {align: 'center'});
    doc.setFont('helvetica', 'normal'); doc.setFontSize(8.5); doc.setTextColor(90);
    const sub = `Straight bets the Sim Sheet tracked over the last 30 days (since ${FE.since30 || '-'}), $${FE.stake.straight} each, grouped by the player's type (NBA playstyle archetype / NFL role this season), the stat and the odds taken (the book's price; Kalshi with its fee). Listed: every range with ${WF.m}+ bets that won more than the odds priced and made money. Won vs Priced = wins against what the odds imply. vs mates = every over posted at Hard Rock / Novig / Kalshi for that type, stat and odds vs what every other type's props there won per unit priced (+ = beat them; under 100 props is noise). Picked after the fact from a window that moves daily; one prop can count under several tracked rules; under 30 bets is thin. A list of where to look, not a bet rule. Built ${FE.built || day}.`;
    const SL = doc.splitTextToSize(wAsc(sub), W - 80); doc.text(SL, 40, 64); doc.setTextColor(0);
    let y = 64 + SL.length * 10 + 8;
    const sty = {theme: 'grid', styles: {fontSize: 8, cellPadding: 3, textColor: [20, 20, 20], lineColor: [200, 204, 210], lineWidth: .5, valign: 'middle'},
      headStyles: {fillColor: [31, 41, 55], textColor: 255, fontStyle: 'bold'}, margin: {left: 40, right: 40, top: 40}};
    const usd0 = v => (v >= 0 ? '+$' : '-$') + Math.round(Math.abs(v)).toLocaleString('en-US');
    const ret = b => ({content: (b.roi >= 0 ? '+' : '-') + Math.abs(Math.round(b.roi * 100)) + '%' + (b.n < 30 ? ' (few)' : ''), styles: {fillColor: b.roi >= .5 ? [143, 213, 166] : [214, 240, 221], fontStyle: 'bold'}});
    const mate = b => { const v = wMate(b); return v == null ? '-' : (v >= 0 ? '+' : '-') + Math.abs(Math.round(v * 100)) + '%' + (b.an < 100 ? ' (few)' : ''); };
    for (const sp of wSel()){
      const X = winRows(sp), [T, L] = WSPN[sp];
      if (y > H - 110){ doc.addPage(); y = 50; }
      doc.setFont('helvetica', 'bolditalic'); doc.setFontSize(12); doc.text(`${T} - ${X.length} range${X.length === 1 ? '' : 's'}`, 40, y + 8); y += 14;
      if (!X.length){ doc.setFont('helvetica', 'normal'); doc.setFontSize(10); doc.text(`No range with ${WF.m}+ bets is up in the last 30 days.`, 40, y + 10); y += 30; continue; }
      const line = b => [...(ty ? [] : [wAsc(b.arch)]), wAsc(b.st), wAsc(b.lab), b.n, b.w, b.exp.toFixed(1), usd0(b.net), ret(b), mate(b)];
      const body = ty ? wGroups(X).flatMap(([a, B]) => [[{content: `${wAsc(a)} - ${B.length} range${B.length === 1 ? '' : 's'}, ${usd0(B.reduce((s, b) => s + b.net, 0))}`, colSpan: 8, styles: {fillColor: [229, 231, 235], fontStyle: 'bold'}}], ...B.map(line)]) : X.map(line);
      doc.autoTable({...sty, startY: y, head: [[...(ty ? [] : [L]), 'Stat', 'Odds', 'Bets', 'Won', 'Priced', 'Net', 'Return', 'vs mates']], body});
      y = doc.lastAutoTable.finalY + 22;
    }
    const n = doc.internal.getNumberOfPages();
    for (let i = 1; i <= n; i++){ doc.setPage(i); doc.setFontSize(7.5); doc.setTextColor(130); doc.text(`Sim Sheet - winning odds ranges - ${day} - ${WF.m}+ bets - page ${i} of ${n} - picked after the fact, not a bet rule`, W / 2, H - 22, {align: 'center'}); }
    await winOut(doc, `winning_odds_ranges_${day}.pdf`, btn);
  } catch (e) { console.error(e); window.print(); }
  finally { btn.disabled = false; btn.textContent = t0; }
}
document.addEventListener('click', e => {
  const p = e.target.closest('[data-wpdf]'); if (p){ winPdf(p); return; }
  const b = e.target.closest('button[data-wf]'); if (!b) return;
  WF[b.dataset.wf] = b.dataset.wf === 'm' ? +b.dataset.wv : b.dataset.wv;
  try { localStorage.setItem('profit-win', JSON.stringify(WF)); } catch (x) {}
  const el = document.getElementById('winsec'); if (el){ el.outerHTML = winSec(); winWatch(); } });
function legTable(){
  const L = FE.legs || []; if (!L.length) return '';
  const KL = {rec_yds: 'receiving yds', rush_yds: 'rushing yds', pass_yds: 'passing yds', rec: 'catches', td: 'anytime TD', goal: 'anytime goal', sog: 'shots on goal', pts: 'points', reb: 'rebounds', ast: 'assists', fg3m: 'threes', ml: 'moneyline', spread: 'spread', total: 'total'};
  const tr = t => `<tr><td>${t.sport === 'path' ? `reason: <b>${esc(t.kind)}</b>` : `<b>${esc(t.sport.toUpperCase())}</b> ${esc(KL[t.kind] || t.kind)}`}</td><td>${t.n}</td><td>${t.hit} <small class="muted">(${Math.round(t.hit / t.n * 100)}%)</small></td><td>${t.exp}</td><td class="${t.hit - t.exp >= 0 ? 'rp' : 'rn'}">${t.hit - t.exp >= 0 ? '+' : '−'}${Math.abs(t.hit - t.exp).toFixed(1)}</td></tr>`;
  return `<section class="panel lt"><details><summary style="cursor:pointer"><h2 style="display:inline">Which parlay legs hit</h2> <span class="small muted">by leg type and reason</span></summary>
    <div class="tw" style="margin-top:8px"><table><thead><tr><th>Leg type</th><th>Legs</th><th>Hit</th><th>Expected</th><th>vs expected</th></tr></thead><tbody>${L.map(tr).join('')}</tbody></table></div>
    <p class="note" style="margin:6px 0 0">Expected = the sum of our chances for those legs. Hitting more than expected means that kind of leg has been underpriced; reasons are the path factors (usage, matchup, rotation, script / game, price) each leg had.</p></details></section>`;
}
document.addEventListener('click', e => { const b = e.target.closest('button[data-fw],button[data-fs]'); if (!b) return;
  if (b.dataset.fw) FF.w = !FF.w; else FF.s = b.dataset.fs;
  try { localStorage.setItem('simfeed-v1', JSON.stringify(FF)); } catch (x) {} render(); });
// ---- Breakdowns tab (owner 2026-11-11: 'add this to the profit page, move all data like this to a new tab and make things
// easily findable'): every slice-by-slice table in one tab, a sticky jump bar, each section saying what it answers.
const CR = D.crit || null;
let CS = 'books'; try { CS = localStorage.getItem('profit-crit') || 'books'; } catch (e) {}
// each mix since the study (owner 2026-12-29: 'Can you give me the option to filter out losing mixes'; research/fwd_mixes.py -> CR.fwd)
let CRF = 0; try { CRF = localStorage.getItem('profit-crf') === '1' ? 1 : 0; } catch (e) {}
// does it hold up (owner 2026-11-14: 'can we also split by time of day' -> 'do both'): by date halves and by the game's Eastern start
const HOLD_TIP = 'Top: return in the earlier / later half of its bet days. Below: return by the game’s Eastern start time -- day (before 6 PM), eve (6-8:59 PM), late (9 PM and later); a slot needs 20+ bets (fewer shows just the count). ✓ = up in both halves AND in every time slot with 20+ bets (at least two). Parlays use the first game’s start.';
const HOLD_TIP2 = 'Return by the game’s Eastern start time: day (before 6 PM), eve (6-8:59 PM), late (9 PM and later). A slot needs 20+ to show a return (fewer shows the count).';
const hpc = v => { if (v == null || v !== v) return '–'; const r = Math.round(v * 100); return `<span class="${v >= 0 ? 'rp' : 'rn'}">${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(r)}%</span>`; };
const TODL = [['day', 'day'], ['eve', 'eve'], ['late', 'late']];
function todCells(td){
  td = td || {};
  const xs = TODL.filter(([k]) => td[k] && td[k][0]);
  if (!xs.length) return '<span class="muted">–</span>';
  return xs.map(([k, l]) => td[k][0] >= 20 ? `<span class="tods">${l} ${hpc(td[k][1])}</span>` : `<span class="tods muted" title="${td[k][0]} bets: too few to read">${l} ${td[k][0]}</span>`).join('');
}
function hold(hv, td, inline){
  td = td || {};
  const big = TODL.filter(([k]) => td[k] && td[k][0] >= 20);
  const ok = hv && hv[0] > 0 && hv[1] > 0 && big.length >= 2 && big.every(([k]) => td[k][1] > 0);
  const top = hv ? `<span title="Split after ${esc(String(hv[2] || ''))}">${hpc(hv[0])} / ${hpc(hv[1])}</span>` : '<span class="muted">–</span>';
  if (inline) return hv || Object.keys(td).length ? `${ok ? '<b class="hok">✓ holds up</b> ' : ''}${hv ? `<span class="hl">halves ${top}</span>` : ''}${Object.keys(td).length ? `<span class="hl">${todCells(td)}</span>` : ''}` : '';
  return `${ok ? '<b class="hok" title="Up in both halves and in every time slot with 20+ bets">✓</b>' : ''}${top}<small>${todCells(td)}</small>`;
}
function critSec(){
  if (!CR || !(CR.books || CR.kalshi)) return '';
  const k = CR[CS] ? CS : CR.books ? 'books' : 'kalshi', J = CR[k], T = J.total, K = k === 'kalshi', U = K ? 'Rungs' : 'Bets', u = U.toLowerCase();
  const p1 = v => v == null || v !== v ? '–' : (v >= 0 ? '+' : '−') + Math.abs(v * 100).toFixed(1) + '%';
  const cl = v => v == null || v !== v ? 'muted' : v >= 0 ? 'rp' : 'rn';
  const both = r => r.h1 != null && r.h2 != null && r.h1 > 0 && r.h2 > 0;
  const hh = r => `<span class="${cl(r.h1)}">${p1(r.h1)}</span> <span class="muted">/</span> <span class="${cl(r.h2)}">${p1(r.h2)}</span>`;
  // since the study: the same mix on games after it was published (CR.fwd[k], research/fwd_mixes.py; Kalshi at the ask + fee)
  const F = (CR.fwd || {})[k] || null, FM = F ? (K ? CR.fwd.km : CR.fwd.bm) : null;
  const fdt = d => { const x = new Date(d + 'T12:00:00'); return x.toLocaleDateString('en-US', {month: 'short', day: 'numeric'}); };
  const span = FM ? fdt(FM.dates[0]) + ' – ' + fdt(FM.dates[1]) : '';
  const fr = r => F ? F[r.a ? r.a + '|' + r.b : r.crit] : null;
  const lose = r => { const f = fr(r); return !!(f && f.n >= 30 && f.roi < 0); };
  const ftd = r => { const f = fr(r); if (!f || !f.n) return '<td class="fw muted">–</td>';
    if (f.n < 30) return `<td class="fw muted" title="${f.n} ${u} since the study: too few to read">${f.n}</td>`;
    const tip = `${span}: ${f.n.toLocaleString()} ${u}, won ${f.won.toLocaleString()} vs ${Math.round(f.pri).toLocaleString()} priced, halves ${p1(f.h1)} / ${p1(f.h2)}${K ? '; Kalshi at the ask + the 7% fee' : ''}`;
    return `<td class="fw" title="${esc(tip)}"><span class="${cl(f.roi)}">${p1(f.roi)}</span><small class="muted"> ${f.n.toLocaleString()}</small></td>`; };
  const fth = `<th class="fw" title="The same ${K ? 'rungs' : 'bets'} on games after the study, ${esc(span)}${K ? ', at the ask + the 7% fee' : ''}; the small number counts them">Since</th>`;
  const tds = (r, f) => `<td>${r.n.toLocaleString()}</td><td>${r.won.toLocaleString()} <small class="muted">/ ${Math.round(r.priced).toLocaleString()}</small></td><td class="${r.wp >= 1 ? 'rp' : 'rn'}">${r.wp.toFixed(2)}</td><td class="${cl(r.roi)}">${p1(r.roi)}</td>${f ? ftd(r) : ''}<td>${hh(r)}</td><td class="hold">${todCells(r.tod)}</td>`;
  const th = (a, x, f) => `<thead><tr><th>${a}</th><th>${U}</th><th>Won / priced</th><th>Index</th><th>Return</th>${f ? fth : ''}<th>h1 / h2</th><th title="${HOLD_TIP2}" style="text-align:left">Time of day</th>${x || ''}</tr></thead>`;
  const tbl = (a, rows, lab, x, xr, fw) => { const f = !!(fw && F);
    return `<div class="aqw"><table>${th(a, x, f)}<tbody>${rows.map(r => `<tr><td class="l">${lab(r)}${both(r) ? '<span class="bh">both halves +</span>' : ''}</td>${tds(r, f)}${xr ? xr(r) : ''}</tr>`).join('')}</tbody></table></div>`; };
  const mixl = r => `${esc(r.a)} <span class="muted">+</span> ${esc(r.b)}`;
  // a winning list, with 'Hide losing mixes' on: drop the mixes below break-even since the study (30+ since)
  const fmix = (id, title, note, rows) => { rows = rows || [];
    const show = CRF && F ? rows.filter(r => !lose(r)) : rows, gone = rows.length - show.length;
    const hid = gone ? `<p class="note crhid">${gone} of ${rows.length} hidden: losing since the study (${esc(span)}).</p>` : '';
    const body = show.length ? tbl('Mix', show, mixl, '', null, 1) : '<p class="note">Every mix here has lost since the study.</p>';
    return blk(id, title, note, hid + body, show.length ? `best: ${tzr(show[0])}${gone ? ` · ${gone} hidden` : ''}` : `all ${rows.length} hidden`); };
  const blk = (id, title, note, body, tz) => { const key = 'crit:' + k + ':' + id;
    return `<details class="fgrp crb" data-ak="${esc(key)}"${AOPEN.has(key) ? ' open' : ''}><summary><span class="gl"><b>${title}</b>${tz ? `<span class="tz">${tz}</span>` : ''}</span></summary>${note ? `<p class="note" style="margin:4px 0 6px">${note}</p>` : ''}${body}</details>`; };
  const tzr = r => r ? `${esc(r.crit || (r.a + ' + ' + r.b))} <span class="${cl(r.roi)}">${p1(r.roi)}</span> on ${r.n.toLocaleString()}` : '';
  const sw = `<div class="fsw">${['books', 'kalshi'].filter(x => CR[x]).map(x => `<button data-cs="${x}" aria-pressed="${k === x}">${x === 'books' ? 'Hard Rock + Novig' : 'Kalshi'}</button>`).join('')}</div>`
    + (F ? `<div class="fsw crf"><span class="crfl">Since the study:</span><button data-crf="0" aria-pressed="${!CRF}">Every mix</button><button data-crf="1" aria-pressed="${!!CRF}">Hide losing mixes</button></div>` : '');
  const up = rows => (rows || []).filter(r => { const f = fr(r); return f && f.n >= 30 && f.roi >= 0; }).length, wl = [...(J.pairs || []), ...(K ? J.nomodel || [] : [])];
  const lede = K ? `Every Kalshi NBA points, rebounds, assists and threes rung ${esc(J.dates[0])} to ${esc(J.dates[1])} with a quote 5¢ wide or less, bought YES at the last ask before tip plus the 7% fee: ${T.n.toLocaleString()} rungs, won ${T.won.toLocaleString()} vs ${Math.round(T.priced).toLocaleString()} priced, ${p1(T.roi)}. h1 = the 2025-26 regular season, h2 = the playoffs and 2026-27.`
    : `Every over at Hard Rock and Novig ${esc(J.dates[0])} to ${esc(J.dates[1])}, main and alt lines, at its last price before tip: ${T.n.toLocaleString()} bets, won ${T.won.toLocaleString()} vs ${Math.round(T.priced).toLocaleString()} priced, ${p1(T.roi)}. Halves split after ${esc(J.split || '')}.`;
  const best = (J.pairs || [])[0], one = (J.one || []).find(r => r.crit === 'our edge 15-40%');
  const call = K ? `<b>Only one thing beats Kalshi’s price: our chance 15%+ over the cost.</b>${one ? ` One rung per player at 15–40%: ${p1(one.roi)} on ${one.n.toLocaleString()}, up in all four periods.` : ''} Matchups, starters, minutes, rest, game totals and recent hit rates are already in the price; alone, each loses. Tagged <b>★ K 15%+</b> on the screener.<small>“Our edge” here is the research model’s walk-forward chance (fit only on earlier games), not the number the pages show; the live 5%+ ladder-edge row has lost since launch.</small>`
    : `<b>No single criterion beats the price at Hard Rock / Novig.</b>${best ? ` The best mix: ${mixl(best)}, ${p1(best.roi)} on ${best.n} (${p1(best.h1)} / ${p1(best.h2)})${fr(best) && fr(best).n >= 30 ? `, and <span class="${cl(fr(best).roi)}">${p1(fr(best).roi)}</span> on ${fr(best).n.toLocaleString()} since the study` : ''}.` : ''} The consensus mixes are tagged <b>★ CONS ▲▼ + soft</b> / <b>★ CONS ▲▼ + PIN rung</b> on the screener.<small>${(J.npairs || 557).toLocaleString()} mixes were tested, so a few look good by luck: leads, not rules.</small>`;
  const since = F ? `<p class="small muted crsn"><b>Since</b> = the same ${u} on games after the study, ${esc(span)} (${FM.n.toLocaleString()} ${u}, every one ${p1(FM.roi)}${K ? '; Kalshi at the ask + the 7% fee' : ''}): ${up(wl)} of ${wl.length} mixes that beat the price are still up. <b>Hide losing mixes</b> drops the ones below break-even since then (30+ ${u}) from those lists; Mixes to avoid stays whole.</p>` : '';
  let h = `<p class="small muted" style="margin:0 0 6px">${lede}</p><div class="crcall">${call}</div>${since}`;
  const S = [...(J.singles || [])].sort((a, b) => b.wp - a.wp);
  h += blk('single', 'Each criterion alone', `Ranked by won vs priced.${K ? ' A rung is one Kalshi market; a player’s ladder has several, so these count a ladder several times.' : ''}`, tbl('Criterion', S, r => esc(r.crit), '', null, 1), `best: ${tzr(S[0])}`);
  if (K && (J.one || []).length){
    const PER = ['2025-26 to Jan 31', '2025-26 Feb-Apr', 'Playoffs', '2026-27 live'], PL = ['To Jan 31', 'Feb–Apr', 'Playoffs', '2026-27'];
    h += blk('one', 'Our edge, one rung per player', 'Each player-stat counted once, at his biggest edge. The two extra cuts (game total 222+, 24+ projected minutes) came from the Nov 4 drill-down on part of these dates.',
      tbl('Rule', J.one, r => esc(r.crit), PL.map(x => `<th>${x}</th>`).join(''), r => PER.map(x => { const v = (r.per || {})[x]; return `<td>${v ? `<span class="${cl(v[1])}">${p1(v[1])}</span> <small class="muted">${v[0]}</small>` : '–'}</td>`; }).join('')), one ? tzr(one) : '');
  }
  h += fmix('pairs', 'Mixes that beat the price in both halves', `Every pair with 150+ ${u}: ${(J.npairs || 557).toLocaleString()} tested.${K ? ' Nearly all the winners include our edge or gap.' : ''}`, J.pairs);
  if (K && (J.nomodel || []).length) h += fmix('nomodel', 'Mixes without our number', 'Positive in both halves without our edge or gap: all within a few points of break-even.', J.nomodel);
  h += blk('worst', 'Mixes to avoid', `Negative in both halves.${CRF && F ? ' Not filtered: these are the losing side.' : ''}`, tbl('Mix', J.worst || [], mixl, '', null, 1), `worst: ${tzr((J.worst || [])[0])}`);
  const band = r => `<tr><td class="l">${esc(r.name)}${r.best ? `<span class="best">best inside: ${esc(r.best.crit)} · ${r.best.n} · ${p1(r.best.roi)} (${p1(r.best.h1)} / ${p1(r.best.h2)})</span>` : ''}</td>${tds(r)}</tr>`;
  const rec = r => `<span class="c">${r.n.toLocaleString()} ${u} · won ${r.won.toLocaleString()} vs ${Math.round(r.priced).toLocaleString()} priced · h1 / h2 ${hh(r)}</span>`;
  const net = r => `<span class="net ${cl(r.roi)}">${p1(r.roi)}</span>`;
  const mk = (a, m) => { const key = 'crit:' + k + ':m:' + a + '|' + m.name;
    return `<details class="fgrp ast" data-ak="${esc(key)}"${AOPEN.has(key) ? ' open' : ''}><summary><span class="gl"><b>${esc(m.name.replace(' · Kalshi rungs', ''))}</b> ${rec(m)}</span>${net(m)}</summary>${(m.kids || []).length ? `<div class="aqw"><table>${th('Odds')}<tbody>${m.kids.map(band).join('')}</tbody></table></div>` : `<p class="note">No odds range with 25+ ${u}.</p>`}</details>`; };
  const ar = a => { const key = 'crit:' + k + ':a:' + a.name;
    return `<details class="fgrp" data-ak="${esc(key)}"${AOPEN.has(key) ? ' open' : ''}><summary><span class="gl"><b>${esc(a.name)}</b> ${rec(a)}</span>${net(a)}</summary><div class="aqin">${(a.kids || []).map(m => mk(a.name, m)).join('')}</div></details>`; };
  h += blk('tree', 'By archetype, then market, then odds', `Open a player type, then a market. Each odds range names the best single criterion inside it that was up in both halves (25+ ${u}). Small samples picked after the fact: a green cell is something to watch, not a rule.`,
    `<div class="aqin" style="padding-left:0">${[...(J.tree || [])].filter(a => a.name !== 'unknown').sort((a, b) => b.wp - a.wp).map(ar).join('')}</div>`, `${(J.tree || []).filter(a => a.name !== 'unknown').length} player types`);
  return `<section class="panel lt arq crit"><div class="phead"><h2>NBA over criteria</h2><span class="small muted">which criteria and mixes win · archetype → market → odds · a study, run ${esc(String(J.generated || '').slice(0, 10))}</span></div>${sw}${h}</section>`;
}
document.addEventListener('click', e => { const m = e.target.closest('button[data-thrmore]'); if (!m) return; const tb = m.previousElementSibling.querySelector('tbody.more'); if (!tb) return; tb.hidden = !tb.hidden; m.textContent = tb.hidden ? m.textContent.replace(/^Hide/, 'Show') : m.textContent.replace(/^Show/, 'Hide'); });
document.addEventListener('click', e => { const b = e.target.closest('button[data-cs]'); if (!b) return;
  CS = b.dataset.cs; try { localStorage.setItem('profit-crit', CS); } catch (x) {} render(); });
document.addEventListener('click', e => { const b = e.target.closest('button[data-crf]'); if (!b) return;
  CRF = b.dataset.crf === '1' ? 1 : 0; try { localStorage.setItem('profit-crf', String(CRF)); } catch (x) {} render(); });
// NHL first goal + 2+ goals at a glance (owner 2026-11-12: 'easier to identify between all the separate fgs bets and highlight the
// ones that are up right now. Same with highlighting 2+ goal scorers'): one column per version, one row per odds range, green = up
const FGV = [['base', 'Every FanDuel price', 'baseline', 'every FanDuel first-goal price, its last pregame price', /every FanDuel price/],
  ['kall', 'Every Kalshi ask', 'baseline', 'every listed skater at Kalshi’s ask + fee, its last pregame quote (from Nov 21)', /every Kalshi ask/],
  ['kfill', 'Kalshi + our edge 30%+ at the $10 fill', 'experimental', 'Kalshi, our first-goal chance 30%+ over the price a $10 order fills at (walking the order book), judged at the last pregame quote (from Dec 13)', /a [$]10 order fills at/],
  ['kedge', 'Kalshi + our edge 30%+ at the ask', 'retired Dec 13', 'Kalshi, our first-goal chance 30%+ over the best ask (Nov 21 - Dec 12). Retired: the best ask was often a dust order (under 1 contract), so most of this record could not be bought at that price', /30%[+] over the ask/],
  ['fdtop', 'FD + Bovada longer', 'retired Nov 21', 'FanDuel and Bovada at the same odds, longer than every other book (at +5000 and up a third book must match)', /FanDuel [+] Bovada same odds/],
  ['narrow', 'FD + Bovada + our edge', 'retired Nov 21', 'the FD + Bovada sighting where our first-goal chance is 15%+ over the other books’ fair (narrowed)', /narrowed/]];
const fgPct = v => { const r = Math.round(v * 100); return (r > 0 ? '+' : r < 0 ? '−' : '') + Math.abs(r) + '%'; };
function fgCell(r){
  if (!r) return '<td class="fgc na">–</td>';
  const few = r.n < 20;
  return `<td class="fgc ${few ? 'few' : r.roi > 0 ? 'up' : 'dn'}" title="${esc(r.cat)} · won ${r.won} of ${r.n} · ${r.units >= 0 ? '+' : '−'}${Math.abs(r.units).toFixed(1)} units at 1 a bet${few ? ' · under 20 bets: too few to read' : ''}"><b>${fgPct(r.roi)}</b><small>${r.won} of ${r.n}</small></td>`;
}
function fgSec(){
  const C = ((D.sports.find(s => s.sport === 'nhl') || {}).cats || []);
  const FG = C.filter(r => /^NHL First goal:/.test(r.cat)), G2 = C.filter(r => /^NHL 2[+] goals:/.test(r.cat));
  if (!FG.length && !G2.length) return '';
  const M = {}, key = b => b === 'All prices' ? -1 : /^under/.test(b) ? 0 : +((b.match(/[0-9]+/) || [0])[0]);
  for (const r of FG){
    const [base, band] = r.cat.split(' · '), v = FGV.find(x => x[4].test(base));
    if (v) (M[band || 'All prices'] = M[band || 'All prices'] || {})[v[0]] = r;
  }
  const rows = Object.keys(M).sort((a, b) => key(a) - key(b));
  const up = [], chip = (lab, r) => `<span class="upc"><b>${fgPct(r.roi)}</b> ${lab} <small>won ${r.won} of ${r.n}</small></span>`;
  let nb = 0;
  for (const b of rows) for (const v of FGV){ const r = M[b][v[0]]; if (!(r && r.n >= 20 && r.roi > 0)) continue; if (b === 'All prices') up.push(chip(`first goal · ${esc(v[1])}`, r)); else nb++; }
  for (const r of G2) if (r.n >= 20 && r.roi > 0) up.push(chip(`2+ goals · ${/edge/.test(r.cat) ? 'edge 5%+' : 'every price'}`, r));
  const fgt = FG.length ? `<h3>First goal scorer</h3><div class="tw"><table><thead><tr><th class="l">Odds range</th>${FGV.map(v => `<th title="${esc(v[3])}">${esc(v[1])}<small>${esc(v[2])}</small></th>`).join('')}</tr></thead><tbody>${rows.map(b =>
    `<tr class="${b === 'All prices' ? 'all' : ''}"><td class="l">${esc(b)}</td>${FGV.map(v => fgCell(M[b][v[0]])).join('')}</tr>`).join('')}</tbody></table></div>` : '';
  const g2t = G2.length ? `<h3>2+ goals</h3><div class="tw"><table><thead><tr><th class="l">Bet</th><th>Return</th></tr></thead><tbody>${G2.map(r =>
    `<tr><td class="l">${/edge/.test(r.cat) ? 'Edge 5%+ at your books <small class="muted">(our anchored chance, Poisson)</small>' : 'Every price at your books <small class="muted">(baseline)</small>'}</td>${fgCell(r)}</tr>`).join('')}</tbody></table></div>` : '';
  return `<section class="panel lt fgm"><div class="phead"><h2>NHL first goal &amp; 2+ goals</h2><span class="small muted">every tracked version · since tracking began (Nov 6) · 1 unit a bet</span></div>
    <div class="upnow"><span class="h">Up right now <small>(20+ bets)</small></span>${up.length ? up.join('') : '<span class="muted">no version overall</span>'}${nb ? `<span class="more">+ ${nb} odds range${nb === 1 ? '' : 's'} (green below)</span>` : ''}</div>
    <p class="note" style="margin:0 0 6px">Green = up, red = down, faded = under 20 bets (too few to read). Each cell is the return and won of bets. Long prices swing hard: one +5000 winner moves a column, so read these over weeks.</p>${fgt}${g2t}</section>`;
}
// NBA threes at a glance (owner 2026-11-14: 'can i get a section for threes profit as well'): profit.threes_data -> D.thr
const THR_SHORT = [['Kalshi threes rule', 'one rung per player, 5%+ edge'], ['Spot-up, every over', 'main lines at your books'], ['Spot-up, 3%+ over books', 'your book vs the other books’ fair']];
const thrName = r => { const t = r.cat.replace(/ [(]experimental[)]/, '').replace(/^NBA /, ''); return t.charAt(0).toUpperCase() + t.slice(1); };
function thrSec(){
  const T = D.thr; if (!T || !T.rules || !T.rules.length) return '';
  const short = r => THR_SHORT[T.own.indexOf(r.cat)] || [thrName(r), ''];
  const nm = r => r.own ? `<b>${esc(short(r)[0])}</b> <span class="t3r">threes rule</span><small>${esc(short(r)[1])}</small>` : esc(thrName(r));
  const up = T.rules.filter(r => r.n >= 20 && r.roi > 0).map(r => `<span class="upc"><b>${fgPct(r.roi)}</b> ${esc(r.own ? short(r)[0] : thrName(r))} <small>won ${r.won} of ${r.n}</small></span>`);
  const row = (lab, r, cls) => `<tr class="${cls || ''}"><td class="l">${lab}</td>${fgCell(r)}<td class="wp">${r.won} <span class="muted">vs ${r.priced.toFixed(1)}</span></td><td>${r.n30 ? hpc(r.roi30) + `<small>${r.n30} bets</small>` : '<span class="muted">–</span>'}</td><td class="hold">${hold(r.hv, r.tod)}</td></tr>`;
  const SHOW = 12, rest = T.rules.slice(SHOW);
  const t1 = `<h3>By rule <small class="muted">threes bets only · each rule’s own record</small></h3><div class="tw"><table class="thr1"><thead><tr><th class="l">Rule</th><th>Return</th><th class="wp" title="Bets won vs the wins the prices implied (sum of 1 / payout)">Won vs priced</th><th>Last 30 d</th><th title="${HOLD_TIP}" style="text-align:left">Holds up?</th></tr></thead><tbody>
    ${row('<b>Every threes bet</b><small>each bet once, every rule</small>', Object.assign({cat: 'Every threes bet'}, T.all), 'all')}${T.rules.slice(0, SHOW).map(r => row(nm(r), r, r.own ? 'own' : '')).join('')}</tbody>${rest.length ? `<tbody class="more" hidden>${rest.map(r => row(nm(r), r, '')).join('')}</tbody>` : ''}</table></div>${rest.length ? `<button class="thrmore" type="button" data-thrmore>Show ${rest.length} more rules (fewer threes bets)</button>` : ''}`;
  const cols = [['Every threes bet', 'each bet once', T.all], ...T.own.map((c, i) => [THR_SHORT[i][0], THR_SHORT[i][1], T.rules.find(r => r.cat === c)])].filter(c => c[2]);
  const bi = T.bands.map((b, i) => i).filter(i => cols.some(c => c[2].bands[String(i)]));
  const bc = (c, i) => { const x = c[2].bands[String(i)]; return x ? fgCell({cat: `${c[0]} · ${T.bands[i]}`, n: x[0], won: x[1], roi: x[2], units: x[2] * x[0]}) : '<td class="fgc na">–</td>'; };
  const t2 = `<h3>By odds range</h3><div class="tw"><table><thead><tr><th class="l">Odds</th>${cols.map(c => `<th>${esc(c[0])}<small>${esc(c[1])}</small></th>`).join('')}</tr></thead><tbody>
    <tr class="all"><td class="l">All prices</td>${cols.map(c => fgCell(Object.assign({}, c[2], {cat: c[0]}))).join('')}</tr>${bi.map(i => `<tr><td class="l">${esc(T.bands[i])}</td>${cols.map(c => bc(c, i)).join('')}</tr>`).join('')}</tbody></table></div>`;
  const L = T.legs || {};
  const lg = L.n ? `<p class="note" style="margin:8px 0 0">Threes legs inside parlays (frozen cross-game cards, each leg once): won ${L.won} of ${L.n} vs ${L.priced} priced${L.priced ? ` (${(L.won / L.priced).toFixed(2)} of priced)` : ''}.</p>` : '';
  return `<section class="panel lt fgm thr"><div class="phead"><h2>NBA threes</h2><span class="small muted">every threes over the site tracks · since ${esc(T.since)} · 1 unit a bet</span></div>
    <div class="upnow"><span class="h">Up right now <small>(20+ bets)</small></span>${up.length ? up.join('') : '<span class="muted">nothing yet</span>'}</div>
    <p class="note" style="margin:0 0 6px">Green = up, red = down, faded = under 20 bets. One prop can count under several rules; ‘Every threes bet’ counts it once. Kalshi prices include the fee.</p>${t1}${t2}${lg}</section>`;
}
// NBA defense rating, tracked (owner 2026-11-14: 'show all'): profit.drate_data -> D.drt (allprops.py counts by nba/defrate.py grade)
const DRL = {T: ['Tough', 'drt-tough', '−3 or less'], t: ['Slightly tough', 'drt-stough', '−3 to −1'], n: ['Neutral', 'drt-neutral', '−1 to +1'], s: ['Slightly soft', 'drt-ssoft', '+1 to +3'], S: ['Soft', 'drt-soft', '+3 or more']};
const DR_TEST = {T: ['−3.2', '−4.9'], t: ['−2.0', '−3.6'], n: ['−2.7', '−2.0'], s: ['+1.7', '−2.3'], S: ['–', '–']};
function drSec(){
  const T = D.drt; if (!T) return '';
  const cell = (c, lab) => c && c[0] ? fgCell({cat: lab, n: c[0], won: c[1], roi: c[4] / c[0] - 1, units: c[4] - c[0]}) : '<td class="fgc na">–</td>';
  const wp = c => c && c[0] ? `${c[1]} <span class="muted">vs ${c[2].toFixed(1)}</span>` : '<span class="muted">–</span>';
  const hf = c => c && c[0] ? hpc((c[1] - c[3]) / c[0]).replace('%', ' pts') : '<span class="muted">–</span>';
  const rows = ['T', 't', 'n', 's', 'S'].map(g => { const r = (T.rows || {})[g] || {}, L = DRL[g];
    return `<tr><td class="l"><span class="drt ${L[1]}">${L[0]}</span><small>rated ${L[2]} pts</small></td>${cell(r.main, L[0] + ' · main lines')}<td class="wp">${wp(r.main)}</td><td>${hf(r.main)}</td>${cell(r.alt, L[0] + ' · alt lines')}<td class="muted small">${DR_TEST[g][0]} / ${DR_TEST[g][1]}</td></tr>`; }).join('');
  const empty = !T.days;
  return `<section class="panel lt fgm drs"><div class="phead"><h2>NBA defense rating</h2><span class="small muted">every over at your books by tonight’s defense grade · ${empty ? 'tracking from Nov 14' : `last ${T.days} day${T.days === 1 ? '' : 's'} (since ${esc(T.since)})`} · 1 unit a bet</span></div>
    <p class="note" style="margin:0 0 6px">Each NBA over gets a grade from tonight’s defense: DvP, the defense’s rest, back-to-back and travel, and its usual rim protector or 3-and-D starter being out (the market over-adjusts for those). The grade is how far that moves the over away from the market price. Built on Kalshi Jan–Apr 2026 and tested on data it never saw: tough matchups ran 3–5 pts under the price; no grade beat the price after the vig. Chips on the NBA page, ladder cards and screener. ${empty ? '<b>First results after tonight’s games.</b>' : ''}</p>
    <div class="tw"><table class="dr1"><thead><tr><th class="l">Grade</th><th>Main lines</th><th class="wp">Won vs priced</th><th title="Over hit rate minus the sharp fair at the last price (points)">Hit vs fair</th><th>Alt lines</th><th title="The study’s unseen tests: hit minus the price on Kalshi (playoffs + 2026-27) / books’ main lines (Oct 24 - Nov 13), in points">Study test</th></tr></thead><tbody>${rows}</tbody></table></div></section>`;
}
// ---- Is our chance honest? (owner 2026-12-19: 'Yes do all three', after a stats guide: 'draw this diagram ... it shows overconfidence long
// before your profit does'): profit.calib_data -> D.cal {sport: {all, rules: [{c, n, q, w, g, gm, m, h, hm, same, b: [[lo, hi, n, said, hit, ±, market]]}]}}
const CAL = {s: '', r: '', all: 0};
try { Object.assign(CAL, JSON.parse(localStorage.getItem('profit-cal') || '{}')); } catch (e) {}
const CAL_SP = ['nfl', 'nhl', 'nba', 'mlb'], CAL_OURS = '#60A5FA', CAL_MKT = '#95A6B0';
const calP = v => v == null ? '–' : `${Math.round(v * 1000) / 10}%`;
const calPts = (v, m) => { if (v == null) return '–'; const r = Math.round(v * 1000) / 10, sig = m != null && Math.abs(v) > m;
  return `<span class="${sig ? (v < 0 ? 'rn' : 'rp') : 'muted'}" title="${m != null ? `95% range ±${(m * 100).toFixed(1)} pts${sig ? '' : ': within noise of honest'}` : ''}">${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(r).toFixed(1)} pts</span>`; };
function calChart(R){
  const B = R.b; if (!B.length) return '';
  const mx = Math.max(...B.map(b => Math.max(b[3], b[4] + (b[5] || 0), b[6] || 0)));
  const top = Math.min(1, Math.max(.3, Math.ceil(mx * 10 + .2) / 10)), step = top <= .4 ? .05 : .1;
  const L = 44, T = 10, S = 250, Bm = 40, W = L + S + 14, H = T + S + Bm;
  const X = v => L + Math.min(v, top) / top * S, Y = v => T + S - Math.min(Math.max(v, 0), top) / top * S;
  let g = '';
  const nT = Math.round(top / step) + 1, ev = nT > 6 ? 2 : 1;
  for (let i = 0; i < nT; i++){ const v = i * step, r = Math.round(v * 100), lab = i % ev === 0;
    g += `<line x1="${L}" x2="${L + S}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--faint)" stroke-width="1"/><line x1="${X(v)}" x2="${X(v)}" y1="${T}" y2="${T + S}" stroke="var(--faint)" stroke-width="1"/>`
       + (lab ? `<text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${r}%</text><text x="${X(v)}" y="${T + S + 15}" text-anchor="middle">${r}%</text>` : ''); }
  const diag = `<line x1="${X(0)}" y1="${Y(0)}" x2="${X(top)}" y2="${Y(top)}" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="5 4"/>`;
  const rng = B.filter(b => b[5] != null).map(b => `<line x1="${X(b[3])}" x2="${X(b[3])}" y1="${Y(b[4] - b[5])}" y2="${Y(b[4] + b[5])}" stroke="${CAL_OURS}" stroke-opacity=".5" stroke-width="2"/>`).join('');
  const mk = B.filter(b => b[6] != null).map(b => `<circle cx="${X(b[6])}" cy="${Y(b[4])}" r="4.5" fill="none" stroke="${CAL_MKT}" stroke-width="2"/>`).join('');
  const line = `<polyline fill="none" stroke="${CAL_OURS}" stroke-width="2" points="${B.map(b => X(b[3]) + ',' + Y(b[4])).join(' ')}"/>`;
  const dots = B.map(b => `<circle cx="${X(b[3])}" cy="${Y(b[4])}" r="5" fill="${CAL_OURS}" stroke="var(--bg)" stroke-width="2"/>`).join('');
  const hit = B.map(b => `<circle class="calh" cx="${X(b[3])}" cy="${Y(b[4])}" r="14" fill="transparent"><title>${b[2]} bets where we said ${calP(b[0])}–${calP(b[1])} (${calP(b[3])} on average): ${calP(b[4])} hit${b[5] != null ? ` (95% range ±${(b[5] * 100).toFixed(1)} pts)` : ''}${b[6] != null ? `; the market said ${calP(b[6])}` : ''}</title></circle>`).join('');
  return `<svg class="calsvg" viewBox="0 0 ${W} ${H}" role="img" aria-label="How often bets hit against the chance we gave them">${g}${diag}${rng}${mk}${line}${dots}${hit}
    <text x="${L + S / 2}" y="${H - 6}" text-anchor="middle" class="calax">What we said</text><text transform="translate(12 ${T + S / 2}) rotate(-90)" text-anchor="middle" class="calax">How often it hit</text></svg>`;
}
function calRead(R){
  const ran = (g, m) => g == null ? '' : m != null && Math.abs(g) <= m ? 'within noise of honest' : g < 0 ? `ran ${Math.abs(g * 100).toFixed(1)} pts high (claimed too much)` : `ran ${Math.abs(g * 100).toFixed(1)} pts low (claimed too little)`;
  return `On ${R.n.toLocaleString()} bets we said ${Math.round(R.q).toLocaleString()} would win and <b>${R.w.toLocaleString()}</b> did${R.m != null ? `; the market’s chance said ${Math.round(R.m).toLocaleString()}` : ''}. Our chance ${ran(R.g, R.gm)}${R.m != null && !R.same ? `; the market’s ${ran(R.h, R.hm)}` : ''}.${R.same ? ' This rule bets at the market’s own fair chance, so the two read the same.' : ''}`;
}
function calSec(){
  const C = D.cal; if (!C) return '';
  const sps = CAL_SP.filter(s => C[s]); if (!sps.length) return '';
  if (!C[CAL.s]) CAL.s = sps.includes('nba') ? 'nba' : sps[0];
  const X = C[CAL.s], rules = X.rules;
  let R = CAL.r ? rules.find(r => r.c === CAL.r) : null; if (CAL.r && !R) CAL.r = '';
  if (!R) R = X.all || rules[0];
  const title = CAL.r ? CAL.r : `Every ${CAL.s.toUpperCase()} bet with our own chance, each once`;
  const btn = (k, v, lab) => `<button type="button" data-calk="${k}" data-calv="${esc(v)}" aria-pressed="${String(CAL[k]) === String(v)}">${lab}</button>`;
  const bins = `<details class="calnum"><summary>The numbers</summary><div class="aqw"><table class="wt"><thead><tr><th>We said</th><th>Bets</th><th>Average said</th><th>Hit</th><th class="calx">95% range</th><th>Market said</th></tr></thead><tbody>${R.b.map(b => `<tr><td>${calP(b[0])}–${calP(b[1])}</td><td>${b[2].toLocaleString()}</td><td>${calP(b[3])}</td><td><b>${calP(b[4])}</b></td><td class="calx">${b[5] != null ? '±' + (b[5] * 100).toFixed(1) + ' pts' : '–'}</td><td>${calP(b[6])}</td></tr>`).join('')}</tbody></table></div></details>`;
  const L = CAL.all ? rules : rules.slice(0, 12);
  const rrow = (c, lab, r, sm) => `<tr class="${(CAL.r || '') === c ? 'calon' : ''}"><td class="l"><button type="button" class="calr" data-calr="${esc(c)}">${lab}</button>${sm ? `<small>${sm}</small>` : ''}<small class="calbm">${r.n.toLocaleString()} bets</small></td><td class="calb">${r.n.toLocaleString()}</td><td>${Math.round(r.q).toLocaleString()} <span class="muted">→</span> <b>${r.w.toLocaleString()}</b></td><td>${calPts(r.g, r.gm)}</td><td class="calx">${r.m != null ? (r.same ? '<span class="muted">same chance</span>' : calPts(r.h, r.hm)) : '<span class="muted">–</span>'}</td></tr>`;
  const list = `<div class="aqw"><table class="wt calt"><thead><tr><th class="l">Rule</th><th class="calb">Bets</th><th title="Wins our chance added up to → wins that came in">Said → won</th><th title="Hit rate minus our average chance, in points. Red = we claimed too much (the 95% range clears 0); grey = within noise">Ours off by</th><th class="calx" title="Hit rate minus the market’s average chance on the same bets">Market off by</th></tr></thead><tbody>
    ${X.all ? rrow('', `<b>Every bet with our own chance</b>`, X.all, 'each once; test twins and rules that bet at the market’s chance left out') : ''}${L.map(r => rrow(r.c, esc(r.c), r, r.same ? 'uses the market’s own chance' : '')).join('')}</tbody></table></div>
    ${rules.length > 12 ? `<button type="button" class="calmore" data-calk="all" data-calv="${CAL.all ? 0 : 1}">${CAL.all ? 'Show fewer rules' : `Show all ${rules.length} rules`}</button>` : ''}`;
  return `<section class="panel lt" id="calsec"><div class="phead"><h2>Is our chance honest?</h2><span class="small muted">every graded bet with our chance · 100+ bets a rule</span></div>
    <p class="note" style="margin:0 0 8px">Bets grouped by the chance we gave them, against how often they actually hit. Honest chances sit on the dashed line; points under it mean we claimed too much. The grey rings are the market’s chance on the same bets: when they sit nearer the line than our dots, the market knew more. Read it before the profit: overconfidence shows here long before it shows in the money. Our chance is the one each rule shows (most mix our model with the sharp price); the market’s is the vig-free sharp price (Kalshi: the price paid, fee taken out).</p>
    <div class="fsw">${sps.map(s => btn('s', s, s.toUpperCase())).join('')}</div>
    <div class="calw"><div class="calc"><div class="calkey"><span class="calk"><i class="o"></i>Our chance</span><span class="calk"><i class="m"></i>Market’s chance, same bets</span><span class="calk"><i class="d"></i>Honest</span></div>${calChart(R)}</div>
    <div class="cals"><h3 class="calh3">${esc(title)}</h3><p class="note" style="margin:0 0 8px">${calRead(R)}</p>${bins}</div></div>
    <h3 class="calh3" style="margin-top:14px">Each rule <small class="muted">tap one to chart it</small></h3>${list}</section>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-calk],[data-calr]'); if (!b) return;
  if (b.dataset.calr != null){ CAL.r = b.dataset.calr; }
  else { const k = b.dataset.calk; CAL[k] = k === 'all' ? +b.dataset.calv : b.dataset.calv; if (k === 's'){ CAL.r = ''; CAL.all = 0; } }
  try { localStorage.setItem('profit-cal', JSON.stringify(CAL)); } catch (x) {}
  const el = document.getElementById('calsec'); if (el) el.outerHTML = calSec(); });
// ---- Droughts to expect (owner 2026-12-19, same request: 'resample your past trades ... read the spread of results and drawdowns'):
// profit.drought_data -> D.dry [{s, c, n, d, roi, so: [run, drawdown, losing days], r: [usual, 1 in 20], rd: [...], dd: [...], dn, mo, bm}]
const DRY = {s: 'all', up: 1, o: 'n', all: 0};
try { Object.assign(DRY, JSON.parse(localStorage.getItem('profit-dry') || '{}')); } catch (e) {}
const dUsd = v => `$${Math.round(Math.abs(v)).toLocaleString()}`;
const dMon = v => `<span class="${v >= 0 ? 'rp' : 'rn'}">${v >= 0 ? '+' : '−'}${dUsd(v)}</span>`;
function drySec(){
  const A = D.dry || []; if (!A.length) return '';
  const sps = CAL_SP.filter(s => A.some(r => r.s === s));
  let R = A.filter(r => (DRY.s === 'all' || r.s === DRY.s) && (!DRY.up || r.roi > 0));
  R.sort(DRY.o === 'roi' ? (a, b) => b.roi - a.roi : DRY.o === 'run' ? (a, b) => b.dd[1] - a.dd[1] : (a, b) => b.n - a.n);
  const tot = R.length; if (!DRY.all) R = R.slice(0, 15);
  const btn = (k, v, lab) => `<button type="button" data-dryk="${k}" data-dryv="${v}" aria-pressed="${String(DRY[k]) === String(v)}">${lab}</button>`;
  const cold = (b, d) => `${b} bet${b === 1 ? '' : 's'} <span class="muted">·</span> ${d} day${d === 1 ? '' : 's'}`;
  const coldC = (b, d) => `${b} bet${b === 1 ? '' : 's'}<small>${d} day${d === 1 ? '' : 's'}</small>`;
  const row = r => `<tr><td class="l"><b>${esc(r.c)}</b><small>${r.n.toLocaleString()} bets over ${r.d} bet days · about ${r.bm.toLocaleString()} a month</small>
      <small class="drym">Cold spell in a month: usual ${cold(r.r[0], r.rd[0])}, 1 in 20 ${cold(r.r[1], r.rd[1])} · drawdown usual ${dUsd(r.dd[0])}, 1 in 20 ${dUsd(r.dd[1])} · a month ends down ${Math.round(r.dn * 100)}%</small></td>
    <td>${pc(r.roi, 0)}</td><td class="dryx">${coldC(r.so[0], r.so[2])}</td><td class="dryx">${coldC(r.r[0], r.rd[0])}</td><td class="dryx">${coldC(r.r[1], r.rd[1])}</td>
    <td class="dryx">${dUsd(r.so[1])}</td><td class="dryx">${dUsd(r.dd[0])}</td><td class="dryx"><b>${dUsd(r.dd[1])}</b></td><td class="dryx">${Math.round(r.dn * 100)}%</td><td class="dryx">${dMon(r.mo)}</td></tr>`;
  return `<section class="panel lt" id="drysec"><div class="phead"><h2>Droughts to expect</h2><span class="small muted">each rule’s own record replayed 2,000 times · $${FE.stake.straight} a straight, $${FE.stake.parlay} a parlay</span></div>
    <p class="note" style="margin:0 0 8px">How cold each rule can run before it is unusual. Each rule’s graded bets are replayed as 2,000 random months of 30 bet days, drawing whole days at random (bets on one day win and lose together, so a bad day stays one bad day). <b>Cold spell</b> = the most losing bets in a row and the most losing days in a row; <b>drawdown</b> = the biggest drop from a high; <b>usual</b> = the middle month, <b>1 in 20</b> = the worst month in 20. A cold spell inside its 1-in-20 range is normal for that rule, not a sign it broke. It assumes the next month looks like the record so far: a rule with no real edge, or one with a lucky record, will do worse than this. Rules with 30+ bets on 8+ days.</p>
    <div class="fsw">${btn('s', 'all', 'All sports')}${sps.map(s => btn('s', s, s.toUpperCase())).join('')}</div>
    <div class="fsw"><span class="small muted">Show</span>${btn('up', 1, 'Up so far')}${btn('up', 0, 'Every rule')}<span class="small muted">Sort</span>${btn('o', 'n', 'Most bets')}${btn('o', 'roi', 'Best return')}${btn('o', 'run', 'Deepest drawdown')}</div>
    ${tot ? `<div class="aqw"><table class="wt dryt"><thead><tr><th class="l" rowspan="2">Rule</th><th rowspan="2">Return</th><th class="dryx dryg" colspan="3">Cold spell (losing bets / days in a row)</th><th class="dryx dryg" colspan="3">Drawdown</th><th class="dryx" rowspan="2" title="Share of replayed months that end below where they started">A month ends down</th><th class="dryx" rowspan="2" title="The middle month’s result">Usual month</th></tr>
      <tr><th class="dryx">So far</th><th class="dryx">Usual month</th><th class="dryx">1 in 20</th><th class="dryx">So far</th><th class="dryx">Usual month</th><th class="dryx">1 in 20</th></tr></thead><tbody>${R.map(row).join('')}</tbody></table></div>
      ${tot > 15 ? `<button type="button" class="calmore" data-dryk="all" data-dryv="${DRY.all ? 0 : 1}">${DRY.all ? 'Show fewer' : `Show all ${tot} rules`}</button>` : ''}` : '<p class="note">No rule fits these filters.</p>'}
    <p class="note" style="margin:8px 0 0">So far = over the rule’s whole record (its bet days above), so it can run longer than one month.</p></section>`;
}
document.addEventListener('click', e => {
  const b = e.target.closest('[data-dryk]'); if (!b) return;
  const k = b.dataset.dryk; DRY[k] = k === 'up' || k === 'all' ? +b.dataset.dryv : b.dataset.dryv; if (k !== 'all') DRY.all = 0;
  try { localStorage.setItem('profit-dry', JSON.stringify(DRY)); } catch (x) {}
  const el = document.getElementById('drysec'); if (el) el.outerHTML = drySec(); });
const BSEC = [
  ['b-odds', 'Results by odds', 'Which odds ranges have made money?', () => oddsTable()],
  ['b-arch', 'NBA by archetype', 'Which NBA player types, stats and odds win?', () => archOdds()],
  ['b-role', 'NFL by role', 'Which NFL roles, stats and odds win?', () => archOdds(FE.odds_role, true)],
  ['b-win', 'Winning odds ranges', 'Which NBA archetype and NFL role odds ranges are up? (PDF download)', () => winSec()],
  ['b-crit', 'NBA over criteria', 'Which criteria or mixes beat the price, at the books and at Kalshi?', () => critSec()],
  ['b-edge', 'By claimed edge', 'Do bigger claimed edges hit more often?', () => edgeTable()],
  ['b-cal', 'Is our chance honest?', 'When we say 20%, does it hit 20% of the time?', () => calSec()],
  ['b-dry', 'Droughts to expect', 'How cold can each rule run before it is unusual?', () => drySec()],
  ['b-legs', 'Parlay legs', 'Which kinds of parlay legs hit more than expected?', () => legTable()],
  ['b-fg', 'NHL first goal & 2+', 'Which NHL first-goal and 2+ goal bets are up right now?', () => fgSec()],
  ['b-3pt', 'NBA threes', 'Which NBA threes bets are making money?', () => thrSec()],
  ['b-dr', 'NBA defense rating', 'Do overs against tough defenses lose more than the price?', () => drSec()],
];
function breakdowns(){
  const S = BSEC.map(([id, lab, q, f]) => [id, lab, q, f()]).filter(x => x[3]);
  if (!S.length) return '<section class="panel"><p class="note">Nothing graded yet.</p></section>';
  const nav = `<nav class="bnav" aria-label="Jump to a breakdown"><span class="small muted">Jump to</span>${S.map(([id, lab, q]) => `<a href="#${id}" data-bj="${id}" title="${esc(q)}">${lab}</a>`).join('')}<a class="ext" href="#winners" data-ptab-go="winners" title="Traits that winning bets share, scored against their price">What winners share ↗</a></nav>`;
  return nav + S.map(([id, lab, q, html]) => `<div class="bsec" id="${id}"><span class="bq">${esc(q)}</span>${html}</div>`).join('');
}
function bnote(){
  return `<section class="panel"><p class="note" style="margin:0">Results sliced by odds, NBA archetype, NFL role (and every archetype / role odds range that’s up, with a PDF), NBA criteria (books and Kalshi), claimed edge, parlay legs, every NHL first-goal / 2+ goal version side by side (which are up now), every NBA threes rule, how honest our chances are and the droughts each rule can have are on the <a href="#breakdowns" data-ptab-go="breakdowns">Breakdowns</a> tab.</p></section>`;
}
// the name the NBA page, the screener and the box chips give these rows (2026-12-30 site check: one rule, two names)
const AKA = [['NBA study pick (narrowed)', '15%+ K · 230+'], ['NBA study pick + neutral matchup', '15%+ K pick on a neutral matchup'],
  ['NBA study pick + best matchup', '15%+ K pick on a best matchup'], ['NBA study pick: Kalshi rung', '15%+ K pick']];
const aka = cat => { const m = AKA.find(([k]) => cat.startsWith(k)); return m ? `<small>called “${m[1]}” on the NBA page and screener</small>` : ''; };
function render(){
  const O = D.overall;
  if (!O){ document.getElementById('main').innerHTML = '<section class="panel"><p class="note">Nothing graded yet.</p></section>'; return; }
  const tiles = `<div class="rec"><div><b>${un(O.units)}</b><span>${O.n} bets · all sports</span></div><div><b>${pc(O.roi)}</b><span>return per bet ± ${O.moe != null ? (O.moe * 100).toFixed(1) : '–'}%</span></div><div><b>${pc(O.roi30)}</b><span>last 30 days (${O.n30} bets)</span></div><div><b>${D.sports.reduce((n, s) => n + s.cats.filter(c => c.verdict === 'proven').length, 0)}</b><span>proven profitable bet types</span></div></div>`;
  const sp = s => `<section class="panel"><div class="sph"><h2>${s.sport.toUpperCase()}</h2><span>${un(s.units)} · ${pc(s.roi)} per bet · ${s.n} bets</span></div>${spark(s.curve)}
    <div class="tw"><table class="t pf"><thead><tr><th class="l">Bet type</th><th>Verdict</th><th>Record</th><th>Return</th><th>Beat close</th><th title="Skill vs market: 1 − Brier(our chance) ÷ Brier(the market’s chance) on these bets. Above 0 = our chance called them better than the price; 0 = the rule uses the market’s own chance; below 0 = the market knew more. Like R-squared for yes / no bets, scored against the price. 30+ bets.">Skill vs mkt</th><th>Last 30 d</th><th title="${HOLD_TIP}" style="text-align:left">Holds up?</th></tr></thead><tbody>
    ${s.cats.map(c => `<tr><td class="l"><b>${esc(c.cat)}</b>${aka(c.cat)}<small>${c.n} bets · ${un(c.units)}</small><small class="holdm">${hold(c.hv, c.tod, true)}</small></td><td>${vd(c.verdict)}</td><td>${c.won}-${c.n - c.won}</td>
      <td>${pc(c.roi)}<small>± ${c.moe != null ? (c.moe * 100).toFixed(0) : '–'}%</small></td><td>${c.clv != null ? `${pc(c.clv, 1)}<small>${Math.round(c.clv_beat * 100)}% of ${c.clv_n}</small>` : '<span class="muted">–</span>'}</td>
      <td>${skc(c)}</td>
      <td>${c.n30 ? pc(c.roi30, 0) + `<small>${c.n30} bets</small>` : '<span class="muted">–</span>'}</td><td class="hold">${hold(c.hv, c.tod)}</td></tr>`).join('')}</tbody></table></div></section>`;
  const T = D.track || [], by = {}; T.forEach(t => (by[t.base] = by[t.base] || []).push(t));
  const tcell = t => !t.n ? '<span class="wait">waiting for results</span>'
    : t.n < 30 ? `<span class="wait" title="Fewer than 30 bets: too early to read">${pc(t.roi)} · too early</span>` : `${pc(t.roi)}<small> ± ${t.moe != null ? (t.moe * 100).toFixed(0) : '–'}%</small>`;
  const ccell = t => t.clv != null ? `${pc(t.clv, 1)}<small> on ${t.clv_n}</small>` : '<span class="wait">–</span>';
  const track = T.length ? `<section class="panel"><div class="phead"><h2>New rules being tested <span class="tag3">since ${esc(D.since || '')}</span></h2></div>
    <p class="note" style="margin:0 0 10px">Each current rule is graded next to two versions that use the sharp market as the main input: our number weighted 10-25% against Pinnacle’s no-vig line, or against the consensus of Pinnacle, Novig and ProphetX. Same Kalshi quotes, same edge bar. Beat close = the sharp closing chance minus the price paid (positive = real value); it settles in weeks, the return takes months.</p>
    <div class="trk">${Object.entries(by).map(([b, L]) => `<div class="tb"><h3>${esc(b)}</h3><table><tbody>${L.map(t => `<tr><td>${esc(t.rule)}<small style="display:block;color:var(--muted)">${t.n} bets</small></td><td class="r">${tcell(t)}</td><td class="r">${ccell(t)}</td></tr>`).join('')}</tbody></table></div>`).join('')}</div></section>` : '';
  const all = `<details class="panel"><summary style="cursor:pointer"><h2 style="display:inline">Every tracked rule</h2> <span class="small muted">all bets incl. unders and the test versions</span></summary>
    <section class="panel"><div class="phead"><h2>Overall</h2></div>${tiles}</section>${track}${D.sports.map(sp).join('')}</details>`;
  document.getElementById('main').innerHTML = you() + working() + bnote() + feed() + all;
  BT_OK = false; if (!document.getElementById('btab').hidden) btab();
}
// the Breakdowns tab is built when it is first shown (and again after a filter change while it is open), not with the
// Profit tab (2026-12-30 site check: ~26,000 elements nobody had opened)
let BT_OK = false;
function btab(){ if (BT_OK) return; BT_OK = true; document.getElementById('btab').innerHTML = breakdowns(); winWatch(); }
render();
// tabs (owner 2026-11-09: 'make this a tab under profits'; 2026-11-11: Breakdowns): Profit | Breakdowns | What winners share.
// #breakdowns and #winners open a tab; #b-odds, #b-arch, #b-role, #b-crit, #b-edge, #b-legs open Breakdowns at that section
const TABS = {main: 'main', breakdowns: 'btab', winners: 'wtab'};
function ptab(t){ if (!TABS[t] || (t === 'winners' && !document.getElementById('wtab').innerHTML.trim())) t = 'main';
  if (t === 'breakdowns') btab();
  for (const [k, id] of Object.entries(TABS)) document.getElementById(id).hidden = k !== t;
  document.querySelectorAll('[data-ptab]').forEach(b => b.setAttribute('aria-selected', String(b.dataset.ptab === t))); }
const tabHash = t => t === 'main' ? location.pathname + location.search : '#' + t;
function jump(id){ ptab('breakdowns'); const el = document.getElementById(id); if (!el) return;
  const f = el.querySelector('section'); if (f && f.firstElementChild && f.firstElementChild.tagName === 'DETAILS') f.firstElementChild.open = true;
  el.scrollIntoView({block: 'start'}); }
document.addEventListener('click', e => {
  const j = e.target.closest('[data-bj]'); if (j){ e.preventDefault(); history.replaceState(null, '', '#' + j.dataset.bj); jump(j.dataset.bj); return; }
  const b = e.target.closest('[data-ptab],[data-ptab-go]'); if (!b) return; e.preventDefault();
  const t = b.dataset.ptab || b.dataset.ptabGo; ptab(t); history.replaceState(null, '', tabHash(t)); window.scrollTo(0, 0); });
function fromHash(){ const h = location.hash;
  if (h.startsWith('#b-')) jump(h.slice(1)); else ptab(h === '#winners' ? 'winners' : h === '#breakdowns' ? 'breakdowns' : 'main'); }
window.addEventListener('hashchange', fromHash);
fromHash();
</script></body></html>"""


FG_VER = (("base", "every FanDuel price"), ("kall", "every Kalshi ask"), ("kfill", "a $10 order fills at"), ("kedge", "Kalshi, our chance 30%+ over the ask"), ("narrow", "narrowed"),
          ("fdtop", "FanDuel + Bovada same odds"))


def fg_records(d):
    """markets/fgrec_nhl.json for the NHL All players chips (hockey/page.js fgTag / g2Tag): every first-goal version x odds range
    (index into FG_BANDS, -1 = all prices) and the two 2+ goals rows -- bets, won, return, since tracking began."""
    C = next((s_.get("cats") or [] for s_ in d.get("sports") or [] if s_.get("sport") == "nhl"), [])
    out = {"fg": {}, "g2": {}, "t": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    labs = [b[2] for b in FG_BANDS]
    for r in C:
        cat = r.get("cat") or ""
        rec = {"n": r.get("n"), "won": r.get("won"), "roi": r.get("roi")}
        if cat.startswith("NHL First goal:"):
            base, _, band = cat.partition(" · ")
            v = next((k for k, w in FG_VER if w in base), None)
            if v:
                out["fg"].setdefault(v, {})[str(labs.index(band)) if band in labs else "-1"] = rec
        elif cat.startswith("NHL 2+ goals:"):
            out["g2"]["edge" if "edge" in cat else "all"] = rec
    site = os.environ.get("SIM_SITE") or os.path.join(HERE, "site")
    json.dump(out, open(os.path.join(site, "markets", "fgrec_nhl.json"), "w"), separators=(",", ":"))


def rung_records():
    """markets/rungh.json for the 'rungs above 50/50' label's tooltip (owner 2026-11-26; mkt.js rungTag, screener.js scRh): every
    Kalshi rung bet the Profit page grades (YES, each bet once by date + market), by rung height (-1 = one or more below the 50/50
    rung, 5 = 5+ above), since the Nov 11 model fixes, plus the NBA 15%+ K pick and NFL ladder candidates: [bets, won, priced
    (Kalshi mid), return with the fee]. No timestamp, so the file changes only when a result does."""
    since = "2026-11-11"
    out = {"since": "Nov 11"}
    for sp, extra in (("nba", ("k15", "NBA study pick: Kalshi rung")), ("nfl", ("cand", "NFL ladder candidates (experimental)"))):
        try:
            rows = json.load(open(os.path.join(OUT, f"profit_{sp}.json")))["rows"]
        except (OSError, ValueError, KeyError):
            continue
        rows = [r for r in rows if r.get("h") is not None and r.get("bet") == "YES" and r.get("date", "") >= since]
        seen, A = set(), []
        for r in rows:
            k = (r["date"], r.get("title"))
            if k not in seen:
                seen.add(k)
                A.append(r)
        def tab(rs):
            T = {}
            for r in rs:
                t = T.setdefault(str(max(-1, min(5, r["h"]))), [0, 0, 0.0, 0.0])
                t[0] += 1; t[1] += r["won"]; t[2] += r.get("q") or 0; t[3] += r["pnl"]
            return {b: [t[0], t[1], round(t[2], 1), round(t[3] / t[0], 3)] for b, t in T.items()}
        out[sp] = {"all": tab(A), extra[0]: tab([r for r in rows if r["cat"].startswith(extra[1])])}
    site = os.environ.get("SIM_SITE") or os.path.join(HERE, "site")
    p = os.path.join(site, "markets", "rungh.json")
    txt = json.dumps(out, separators=(",", ":"))
    try:
        if open(p, encoding="utf-8").read() == txt:
            return
    except OSError:
        pass
    open(p, "w", encoding="utf-8").write(txt)


# ---------------------------------------------------------------- best bets on the home page (owner 2026-11-30: 'Can i get an overall best bets list
# on the home page'). Data-driven, so it follows the record: a rule joins the list while its overs / YES bets at your books (Hard Rock, Novig,
# Kalshi) are 100+ graded, up 5%+ and up in both halves of its bet days (the Profit page's cut); its open picks are then listed at the
# current price -- Kalshi rules re-run on the latest quotes of games not started (_file_rows with _OpenGM: the exact rule code the Profit
# rows grade), tag rules only while this run still flags them (tags() records what it saw, _Seen). Display only: no rule, card or record
# changes, nothing new graded. markets/bestbets.json (publish.py LIVE_JSON), read by bestbets.js on the home page.
BB_OWN = ("Hard Rock", "Novig", "Kalshi")
BB_MIN_N, BB_MIN_ROI = 100, .05
BB_MIN_Z = 2.0      # owner 2026-12-14 ('Yes' to a tighter Best bets bar, the one 'bet this' list): the return must also sit 2+
                    # day-clustered standard errors above break-even (with ~100 tracked rules, z under 2 is luck-level)
BB_SKIP = ("baseline", "retired", "expected to lose", "look-ahead", "polymarket", "parlays", "today's card", "same-game")
BB_TWIN = (" · pinnacle-anchored", " · consensus-anchored", " · liquidity consensus", " · old 50/50", " · market-anchored")


class _OpenGM:
    """grade_markets stand-in for games not started: every such market 'settles' 0, so the rule code hands back its open picks."""
    def __init__(self, now):
        self.now = now

    def outcome(self, sport, r, R):
        t = _tparse(r.get("start"))
        return 0 if t is not None and t > self.now else None


class _Seen(dict):
    """profit_tags log that also remembers which tags this run flagged again and at what price (setdefault is called with the
    current sighting each run the source still shows it)."""
    now = None

    def setdefault(self, k, v=None):
        if self.now is not None and isinstance(v, dict) and v.get("o") is not None:
            self.now[k] = {x: v[x] for x in ("book", "o", "p", "m") if v.get(x) is not None}
        return super().setdefault(k, v)


def _bb_over(bet):
    b = str(bet or "").strip().lower()
    return bool(b) and not b.startswith(("under", "no ")) and b != "no"


def _bb_am(d):
    """decimal payout -> American odds (int)"""
    if not d or d <= 1:
        return None
    return int(round((d - 1) * 100)) if d >= 2 else int(round(-100 / (d - 1)))


def _bb_rec(rs):
    """rs: [(ET date, pnl, priced)] -> the rule's record: bets, won, priced, return, halves by bet day (the Profit page's cut),
    the day-clustered 95% range."""
    a = np.array([x[1] for x in rs], float)
    days = np.array([x[0] for x in rs])
    ds = sorted(set(days))
    h1 = h2 = None
    if len(ds) > 1:
        cut = ds[len(ds) // 2 - 1]
        m1, m2 = days <= cut, days > cut
        h1 = round(float(a[m1].mean()), 4) if m1.any() else None
        h2 = round(float(a[m2].mean()), 4) if m2.any() else None
    se = _cl_se(a, days) if len(a) > 1 else None
    return dict(n=int(len(a)), won=int((a > 0).sum()), priced=round(float(sum(x[2] for x in rs)), 1), roi=round(float(a.mean()), 4),
                h1=h1, h2=h2, moe=round(1.96 * se, 4) if se else None, days=len(ds), since=ds[0] if ds else None)


def _bb_short(cat):
    c = cat.lower()
    if "one rung per ladder" in c:
        return "Ladder candidate · 1 rung"
    if c.startswith(("nba player props (kalshi)", "nfl player props (kalshi)", "nhl player props (kalshi)")):
        return "Kalshi props rule"
    return (tag_short(cat) or [cat])[0]


def best_bets(log=None, now=None):
    """Write <site>/markets/bestbets.json (see the block comment above). `log` = this run's profit_tags (a _Seen with .now), so
    tag rules only list what the run still flags; without it (standalone) only the Kalshi rules list picks."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if log is None:
        try:
            log = json.load(open(os.path.join(OUT, "profit_tags.json")))
        except (OSError, ValueError):
            log = {}
    seen_now = getattr(log, "now", None) or {}
    # 1. each rule's record: overs / YES at your books, each bet once
    R = {}
    for sp in ("nfl", "nhl", "nba", "mlb"):
        try:
            rows = json.load(open(os.path.join(OUT, f"profit_{sp}.json"))).get("rows", [])
        except (OSError, ValueError):
            continue
        seen = set()
        for r in rows:
            if r.get("src") != "kalshi" or r.get("bet") != "YES" or not r.get("cost"):
                continue
            cat = f"{r['cat']} (Kalshi)"
            k = (cat, r["date"], r.get("title"))
            if k in seen:
                continue
            seen.add(k)
            R.setdefault((sp, cat), []).append((r["date"], r["pnl"], r["cost"]))
    for e in log.values():
        if e.get("res") not in ("W", "L") or e.get("book") not in BB_OWN or not _bb_over(e.get("bet")) or not e.get("o"):
            continue
        d_ = dec(e["o"])
        R.setdefault((e["sport"], f"{e['sport'].upper()} {tag_label(e)}"), []).append(
            (_et_day(e.get("start") or e["first"]), (d_ - 1) if e["res"] == "W" else -1.0, 1 / d_))
    rules = {}
    for (sp, cat), rs in R.items():
        lc = cat.lower()
        if len(rs) < BB_MIN_N or any(w in lc for w in BB_SKIP) or any(w in lc for w in BB_TWIN):
            continue
        rec = _bb_rec(rs)
        z_ = rec["roi"] / (rec["moe"] / 1.96) if rec.get("moe") else 0
        if rec["roi"] >= BB_MIN_ROI and (rec["h1"] or 0) > 0 and (rec["h2"] or 0) > 0 and z_ >= BB_MIN_Z:
            rules[cat] = dict(cat=cat, sport=sp, short=_bb_short(cat), z=round(z_, 2), **rec)
    # 2. names and games from the Kalshi daily files (tags store normalized names and bare game ids)
    NAMES, GAMES, picks = {}, {}, []
    for sp in ("nfl", "nhl", "nba", "mlb"):
        fs = [f for f in sorted(glob.glob(os.path.join(OUT, f"{sp}_20??-??-??.json")))[-10:]]
        last, data = {}, {}
        for f in fs:
            try:
                d = json.load(open(f))
            except (OSError, ValueError):
                continue
            if str(d.get("fetched", "")).startswith("backfill"):
                continue
            data[f] = d.get("markets", [])
            for r in data[f]:
                if r.get("ticker"):
                    last[r["ticker"]] = f
                nm = str(r.get("title") or "").split(":")[0].strip() if r.get("pid") is not None else ""
                if nm:
                    NAMES.setdefault((sp, _norm(nm)), nm)
                if r.get("game") is not None and r.get("away"):
                    GAMES[(sp, str(r["game"]))] = (f"{r['away']} @ {r['home']}", r.get("start"))
        want = {c for c, x in rules.items() if x["sport"] == sp and c.endswith("(Kalshi)")}
        if not want:
            continue
        try:
            import grade_markets as _gm                                    # noqa: F401  (rule code imports it lazily)
            PP, PL = pin_close(sp)
            CL = {str(e["gid"]): e for e in json.load(open(os.path.join(OUT, f"close_{sp}.json")))}
        except Exception:                                                  # noqa: BLE001
            PP, PL, CL = {}, {}, {}
        G = _OpenGM(now)
        for f, mk in data.items():
            op = [r for r in mk if (not r.get("ticker") or last.get(r["ticker"]) == f) and G.outcome(sp, r, None) == 0]
            if not op:
                continue
            date = os.path.basename(f)[len(sp) + 1:len(sp) + 11]
            by = {(r.get("title"), r.get("kind"), r.get("start")): r for r in op}
            for x in _file_rows(sp, date, op, None, G, PP, PL, CL):
                cat = f"{x['cat']} (Kalshi)"
                if x.get("src") != "kalshi" or x.get("bet") != "YES" or cat not in want:
                    continue
                r = by.get((x.get("title"), x.get("kind"), x.get("t0")))
                if r is None:
                    continue
                m = _re.match(r"^(.+?): (\d+)\+ ", str(x.get("title") or ""))
                name = m.group(1) if m else str(x.get("title") or "")
                lab = _prop_lab(x.get("kind"), int(m.group(2)) - .5) if m else str(x.get("title") or "")
                ch = x.get("p") if "p" in x else x.get("q")
                picks.append(dict(sport=sp, g=str(r["game"]), n=name, lab=lab, k=x.get("kind"), l=r.get("line"), bk="Kalshi",
                                  o=_bb_am(1 / x["cost"]), c=x["cost"], ya=r.get("yes_ask"), p=ch, e=None if ch is None else round(ch / x["cost"] - 1, 4),
                                  h=x.get("h"), start=r.get("start"), rule=cat))
    # 3. tag rules: open tags this run still flags, at the price it saw now
    for key, e in log.items():
        if e.get("res") in ("W", "L") or key not in seen_now:
            continue
        cat = f"{e['sport'].upper()} {tag_label(e)}"
        cur = seen_now[key]
        if cat not in rules or cur.get("book", e.get("book")) not in BB_OWN or not _bb_over(e.get("bet")):
            continue
        t = _tparse(e.get("start"))
        if t is None or t <= now:
            continue
        sp, gid = e["sport"], str(e.get("gid"))
        stat, line = _tag_prop(e.get("bet"))
        d_ = dec(cur["o"])
        p_ = cur.get("p", e.get("p"))
        picks.append(dict(sport=sp, g=gid, n=NAMES.get((sp, _norm(e.get("name") or ""))) or " ".join(w[:1].upper() + w[1:] for w in str(e.get("name") or "").split()),
                          lab=_prop_lab(stat, line), k=stat, l=line, bk=cur.get("book", e.get("book")), o=int(cur["o"]), p=p_,
                          e=None if p_ is None else round(p_ * d_ - 1, 4), start=e.get("start"), f=e.get("first"), rule=cat))
    # 4. a rule that picks several rungs of one ladder (NFL ladder candidates: every rung 2+ above the 50/50 one) keeps one: the rung
    # another rule also picked, else the lowest; then one row per player-prop with every rule that lists it, the best price shown
    pairs = collections.Counter((x["sport"], x["g"], _norm(x["n"]), x["lab"]) for x in picks)
    one = {}
    for x in picks:
        k = (x["rule"], x["sport"], x["g"], _norm(x["n"]), str(x.get("k")))
        y = one.get(k)
        rank = lambda v: (-pairs[(v["sport"], v["g"], _norm(v["n"]), v["lab"])], v.get("l") if v.get("l") is not None else 99)
        if y is None or rank(x) < rank(y):
            one[k] = x
    picks = list(one.values())
    out = {}
    for x in picks:
        k = (x["sport"], x["g"], _norm(x["n"]), x["lab"])
        y = out.get(k)
        if y is None:
            y = out[k] = dict(x, r=[], offers=[])
            y.pop("rule", None)
        if x["rule"] not in y["r"]:
            y["r"].append(x["rule"])
        y["offers"].append([x["bk"], x["o"]])
        if dec(x["o"]) > dec(y["o"]):
            for f_ in ("bk", "o", "c", "ya", "p", "e", "h"):
                y[f_] = x.get(f_)
    z = lambda c: (rules[c]["roi"] / (rules[c]["moe"] / 1.96)) if rules[c].get("moe") else 0
    rows = []
    for y in out.values():
        gl, gs = GAMES.get((y["sport"], y["g"]), (None, None))
        if not gl and y["sport"] == "nfl" and y["g"].count("_") >= 3:
            a_, h_ = y["g"].split("_")[2:4]
            gl = f"{a_} @ {h_}"
        y["gl"] = gl
        t_ = _tparse(y.get("start") or gs)
        y["start"] = t_.isoformat() if t_ else None                       # one format for the page ('2026-12-01 00:00:00+00:00' -> ISO)
        y["offers"] = sorted({tuple(o) for o in y["offers"]}, key=lambda o: -dec(o[1]))
        y["offers"] = [list(o) for o in y["offers"]] if len(y["offers"]) > 1 else None
        y["r"].sort(key=lambda c: -z(c))
        y["z"] = round(max(z(c) for c in y["r"]), 2)
        for f_ in [f_ for f_, v in y.items() if v is None]:
            y.pop(f_)
        rows.append(y)
    # each rule's best pick in turn (strongest record first), then each rule's second, ... -- so one busy rule can't fill the top
    nth = collections.Counter()
    for y in sorted(rows, key=lambda y: (-y["z"], -(y.get("e") or 0))):
        y["i"] = nth[y["r"][0]]
        nth[y["r"][0]] += 1
    rows.sort(key=lambda y: (y.pop("i"), -y["z"], -(y.get("e") or 0)))
    rl = sorted(rules.values(), key=lambda x: -z(x["cat"]))
    for x in rl:
        x["z"] = round(z(x["cat"]), 2)
    res = dict(t=now.isoformat(timespec="seconds"), bar=dict(n=BB_MIN_N, roi=BB_MIN_ROI, z=BB_MIN_Z), rules=rl, picks=rows)
    site = os.environ.get("SIM_SITE") or os.path.join(HERE, "site")
    json.dump(res, open(os.path.join(site, "markets", "bestbets.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
    print(f"best bets: {len(rl)} rules qualify ({', '.join(x['short'] for x in rl)}); {len(rows)} open picks")
    return res


def page():
    import importlib.util
    import report
    spec = importlib.util.spec_from_file_location("sim_site", os.path.join(HERE, "site.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    d = page_data()
    try:                                     # the 'rungs above 50/50' label's record (owner 2026-11-26)
        rung_records()
    except Exception as e:                   # noqa: BLE001
        print(f"rung records: skipped ({type(e).__name__}: {e})")
    try:                                     # NHL All players chips (owner 2026-11-12: 'make them easier to identify in the all players tab')
        fg_records(d)
    except Exception as e:                   # noqa: BLE001
        print(f"fg records: skipped ({type(e).__name__}: {e})")
    try:                                     # NBA over-criteria studies (research/nba_criteria*.py publish it; Breakdowns tab)
        d["crit"] = json.load(open(os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "criteria_nba.json"), encoding="utf-8"))
    except (OSError, ValueError):
        d["crit"] = None
    s = (PAGE.replace("__FONTS__", report.FONTS).replace("__CSS__", report.BASE_CSS).replace("__DATA__", json.dumps(d, separators=(",", ":"))))
    try:
        import traits
        wb = traits.body()
    except Exception as e:                                                      # noqa: BLE001
        print("profit page: winners tab failed:", e); wb = ""
    s = s.replace("__WINNERS__", wb or '<section class="panel"><p class="note">No results to compare yet.</p></section>')
    src = os.path.join(OUT, "profit_page.html")
    open(src, "w", encoding="utf-8").write(s)
    site = os.environ.get("SIM_SITE") or os.path.join(HERE, "site")
    S.inject(src, os.path.join(site, "profit.html"), 0, "profit")
    o = d.get("overall")
    print("profit page:", f"{o['units']:+.1f}u over {o['n']} bets" if o else "empty")


def role_map_nfl(db="nfl.db"):
    """markets/role_nfl.json {normalized name: role} -- each player's 2026 role from his per-game usage so far, the same
    cut-offs as the NFL page chips (nfl_page.js roleOf2, which uses projections): RB receiving back (targets 30%+ of touches),
    early-down back (17% or less), three-down back; backup RB under 6 touches a game; TE pass-catching (5+ targets a game)
    else blocking / low-target TE; QB dual-threat (25+ rush yds a game) / pocket passer; WR slot / outside from his latest
    depth-chart alignment (projections/weeks/*_matchups.json). Owner 2026-11-08: 'odds studies done on NFL like we did for NBA'.
    Merged with the old file so players from earlier weeks keep theirs."""
    import sqlite3, glob as _g
    import pandas as _pd
    con = sqlite3.connect(db)
    season = con.execute("select max(season) from player_week").fetchone()[0]
    pw = _pd.read_sql("select player_display_name n, position pos, targets, carries, attempts, rushing_yards ry from player_week "
                      "where season = ? and season_type = 'REG'", con, params=(season,)).fillna(0)
    al = {}
    for f in sorted(_g.glob(os.path.join(HERE, "projections", "weeks", f"{season}_wk*_matchups.json"))):
        try:
            for k, v in json.load(open(f, encoding="utf-8")).get("players", {}).items():
                a_ = v.get("align")
                if isinstance(a_, str) and a_:
                    al[_norm(k.split("|")[-1])] = a_
        except (OSError, ValueError):
            pass
    roles = {}
    for (n, pos), d in pw.groupby(["n", "pos"]):
        g = len(d); t, c, att, ry = d.targets.sum() / g, d.carries.sum() / g, d.attempts.sum() / g, d.ry.sum() / g
        nm = _norm(n)
        if pos == "RB":
            r = "Backup RB" if t + c < 6 else "Receiving back" if t / (t + c) >= .3 else "Early-down back" if t / (t + c) <= .17 else "Three-down back"
        elif pos == "TE":
            r = "Pass-catching TE" if t >= 5 else "Blocking / low-target TE"
        elif pos == "QB":
            if att < 15:
                continue
            r = "Dual-threat QB" if ry >= 25 else "Pocket passer"
        elif pos == "WR":
            x = al.get(nm)
            r = "Slot WR" if x == "Slot" else "Outside WR" if x in ("X", "Z") else "WR"
        else:
            continue
        roles[nm] = r
    fn = os.path.join(os.environ.get("SIM_SITE") or os.path.join(HERE, "site"), "markets", "role_nfl.json")
    try:
        old = json.load(open(fn, encoding="utf-8"))
    except (OSError, ValueError):
        old = {}
    old.update(roles)
    json.dump(old, open(fn, "w", encoding="utf-8"), separators=(",", ":"), sort_keys=True)
    print(f"role_nfl.json: {len(roles)} players this season ({len(old)} kept)")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "page"
    try:
        if cmd == "rows":
            market_rows(sys.argv[2])
        elif cmd == "roles":
            role_map_nfl()
        elif cmd == "tags":
            tags()
        elif cmd == "page":
            page()
    except Exception as e:                                                      # noqa: BLE001
        print(f"profit {cmd}: failed ({type(e).__name__}: {e})")
