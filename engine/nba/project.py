#!/usr/bin/env python3
"""
NBA slate projections: both the Vegas-anchored and the market-blind model.

    python nba/project.py                  # next slate with games not yet started
    python nba/project.py --date 2026-10-20

Who plays: each team's current ESPN roster (follows trades and signings) and the injury
report. Out / Doubtful are removed and their minutes go to teammates in proportion to role;
Questionable / Day-To-Day stay in, flagged. Lines (spread, total) come from the game's
pregame odds; without them the Vegas model uses the blind team forecast and says so.

Writes nba/projections/<date>.csv/.json/.html (+ index.html). Games that already started keep
their frozen pregame rows.
"""

import argparse
import datetime as dt
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.dirname(HERE))
import fetch as F  # noqa: E402
import model as M  # noqa: E402
import learned  # noqa: E402
learned.apply("nba")

OUT = os.path.join(HERE, "projections")
ROTATION = 10           # always project the top-10 by expected minutes, plus anyone else at 10+ min
MARGIN_SD = 12.5        # NBA final-margin spread around the expected margin (points)
STATUS_OUT = {"Out", "Doubtful", "Suspension", "Suspended"}


NBA_TEAMS = {"ATL", "BKN", "BOS", "CHA", "CHI", "CLE", "DAL", "DEN", "DET", "GS", "HOU", "IND", "LAC", "LAL", "MEM", "MIA",
             "MIL", "MIN", "NO", "NY", "OKC", "ORL", "PHI", "PHX", "POR", "SA", "SAC", "TOR", "UTAH", "WSH"}

def american(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return round(-100 * p / (1 - p)) if p >= .5 else round(100 * (1 - p) / p)


def teams():
    d = F.get(f"{F.API}/teams") or {}
    return {t["team"]["abbreviation"]: t["team"]["id"] for t in d["sports"][0]["leagues"][0]["teams"]}


def rosters(abbrs):
    """Current roster per team with injury status. Returns DataFrame(team, player_id, name, pos, status, note)."""
    ids, rows = teams(), []
    inj = {}
    for blk in (F.get(f"{F.API}/injuries") or {}).get("injuries", []):
        for i in blk.get("injuries", []):
            href = ((i.get("athlete") or {}).get("links") or [{}])[0].get("href", "")
            try:
                pid = int(href.split("/id/")[1].split("/")[0])
            except (IndexError, ValueError):
                continue
            inj[pid] = (i.get("status", ""), i.get("shortComment", "") or "")
    for t in abbrs:
        r = F.get(f"{F.API}/teams/{ids[t]}/roster") or {}
        for a in r.get("athletes", []):
            pid = int(a["id"])
            st, note = inj.get(pid, ("", ""))
            if not st and a.get("injuries"):
                st = a["injuries"][0].get("status", "")
            rows.append(dict(team=t, player_id=pid, name=a["displayName"],
                             pos=(a.get("position") or {}).get("abbreviation", ""), status=st or "Active", note=note))
    return pd.DataFrame(rows)


def lines(game_ids):
    out = {}
    for gid in game_ids:
        sm = F.get(f"{F.API}/summary?event={gid}") or {}
        _, ln = F.parse_summary(int(gid), sm)
        if ln:
            out[int(gid)] = ln
    return out


def compress(x, stat):
    """Counts: exact probabilities (offset + pmf). Minutes: 1% quantiles."""
    if stat == "min":
        return {"q": [round(float(v), 1) for v in np.quantile(x, np.arange(.005, 1, .01))]}
    x = np.asarray(x).astype(int)
    lo = int(x.min())
    pmf = np.bincount(x - lo) / len(x)
    return {"o": lo, "p": [round(float(v), 4) for v in pmf]}


def summarize(out, sims, mode):
    rows, dists = [], {}
    for i, r in enumerate(out.itertuples()):
        k = f"{r.game_id}|{r.team}|{r.name}"
        d = {}
        for c in M.SHOW:
            s = sims[c][i]
            q = np.quantile(s, [.1, .25, .5, .75, .9])
            rows.append(dict(game_id=r.game_id, team=r.team, opp=r.opp, player_id=r.player_id, name=r.name, pos=r.pos,
                             model=mode, stat=c, mean=float(getattr(r, "mu_" + c)), p10=q[0], p25=q[1], median=q[2], p75=q[3], p90=q[4]))
            d[c] = compress(s, c)
        dists[k] = d
    return pd.DataFrame(rows), dists


def shooting(season, pids):
    """3P% and FT% per player for the projected box score: this season and last, shrunk toward the league (3PT: 60
    attempts at 36%; FT: 30 attempts at 78%)."""
    import sqlite3
    con = sqlite3.connect(M.DB)
    d = pd.read_sql(f"""SELECT p.player_id, SUM(p.fg3m) m3, SUM(p.fg3a) a3, SUM(p.ftm) mf, SUM(p.fta) af FROM players p JOIN games g USING (game_id)
                        WHERE g.season IN ({season}, {season - 1}) AND g.game_type IN (2, 3) AND p.min > 0 AND p.player_id IN ({','.join(map(str, pids)) or 0})
                        GROUP BY p.player_id""", con)
    d["sh_f3"] = (d.m3 + 60 * .36) / (d.a3 + 60)
    d["sh_ft"] = (d.mf + 30 * .78) / (d.af + 30)
    return d[["player_id", "sh_f3", "sh_ft"]]


def chance_stats(season, pids):
    """Per player, this season's games so far (last season's when he has fewer than 3): 3-point attempts a game (season,
    last 10), rebounds available while on the floor and his share, teammates' made baskets while on the floor (assist
    chances) and his share (nba.db `opps`, from the play-by-play; owner 2026-10-23)."""
    import sqlite3
    con = sqlite3.connect(M.DB)
    q = f"""SELECT p.game_id, p.player_id, g.season, g.date, p.fg3a, o.reb_ch, o.reb, o.ast_ch, o.ast FROM players p
             JOIN games g USING (game_id) LEFT JOIN opps_v2 o ON o.game_id = p.game_id AND o.player_id = p.player_id
             WHERE p.min > 0 AND g.season IN ({season}, {season - 1}) AND p.player_id IN ({','.join(map(str, pids)) or 0})"""
    d = pd.read_sql(q, con).sort_values("date")
    out = []
    for pid, x in d.groupby("player_id"):
        cur = x[x.season == season]
        use = cur if len(cur) >= 3 else x[x.season == season - 1]
        if use.empty:
            continue
        o = use.dropna(subset=["reb_ch"])
        out.append(dict(player_id=int(pid), x_gp=len(use), x_season=int(use.season.iloc[0]), x_fg3a=float(use.fg3a.mean()),
                        x_fg3a10=float(x.tail(10).fg3a.mean()),
                        x_rch=float(o.reb_ch.mean()) if len(o) else None, x_rr=float(o.reb.sum() / o.reb_ch.sum()) if len(o) and o.reb_ch.sum() else None,
                        x_ach=float(o.ast_ch.mean()) if len(o) else None, x_ar=float(o.ast.sum() / o.ast_ch.sum()) if len(o) and o.ast_ch.sum() else None,
                        x_reb=float(o.reb.mean()) if len(o) else None, x_ast=float(o.ast.mean()) if len(o) else None, x_on=len(o)))
    return pd.DataFrame(out, columns=["player_id", "x_gp", "x_season", "x_fg3a", "x_fg3a10", "x_rch", "x_rr", "x_ach", "x_ar", "x_reb", "x_ast", "x_on"])


AV_STATS = ("pts", "reb", "ast", "fg3m")


def stat_avgs(season, pids):
    """Per player, his average a game for the ladder stats (owner 2026-11-20: 'for the ladder candidates i want to see the avg
    for the player stat'): this season's games played (regular season + playoffs; last season's when he has fewer than 3)
    and his last 10 games played. Display only (Ladder edges rung chips)."""
    import sqlite3
    con = sqlite3.connect(M.DB)
    q = f"""SELECT p.player_id, g.season, g.date, {', '.join('p.' + c for c in AV_STATS)}, p.stl, p.blk FROM players p JOIN games g USING (game_id)
             WHERE p.min > 0 AND g.game_type != 1 AND g.season IN ({season}, {season - 1})
             AND p.player_id IN ({','.join(map(str, pids)) or 0})"""
    d = pd.read_sql(q, con).sort_values("date")
    ten = (d[["pts", "reb", "ast", "stl", "blk"]].fillna(0) >= 10).sum(axis=1)       # double / triple-doubles (owner 2026-11-30: DD / TD screener filter)
    d["dd"], d["td"] = (ten >= 2).astype(int), (ten >= 3).astype(int)
    cols = ["player_id", "av_gp", "av_season", "av_cur"] +[f"av_{c}" for c in AV_STATS] + [f"av_{c}10" for c in AV_STATS] + ["av_dd", "av_td", "av_dd10", "av_td10", "av_n10"]
    out = []
    for pid, x in d.groupby("player_id"):
        cur = x[x.season == season]
        use = cur if len(cur) >= 3 else x[x.season == season - 1]
        if use.empty:
            continue
        r = dict(player_id=int(pid), av_gp=len(use), av_season=int(use.season.iloc[0]), av_cur=int(len(cur) >= 3))
        for c in AV_STATS:
            r[f"av_{c}"] = float(use[c].mean())
            r[f"av_{c}10"] = float(x.tail(10)[c].mean())
        r.update(av_dd=int(use.dd.sum()), av_td=int(use.td.sum()), av_dd10=int(x.tail(10).dd.sum()), av_td10=int(x.tail(10).td.sum()), av_n10=int(len(x.tail(10))))
        out.append(r)
    return pd.DataFrame(out, columns=cols)


def three_trend(season, pids):
    """Per player, threes attempted a game over his last 5 games played vs this season (owner 2026-12-16: 'In player boards can you
    add a tab for increasing three volume over the past five games'): box scores, games with minutes, regular season + playoffs
    (the shot map's '3PA L5' numbers), plus threes made and minutes the same two ways and the five games' attempts oldest first.
    Display only (Player board, '3PA rising')."""
    import sqlite3
    con = sqlite3.connect(M.DB)
    q = f"""SELECT p.player_id, g.date, p.game_id, p.fg3a, p.fg3m, p.min FROM players p JOIN games g USING (game_id)
             WHERE g.season = {int(season)} AND g.game_type IN (2, 3) AND p.min > 0 AND p.fg3a IS NOT NULL
             AND p.player_id IN ({','.join(map(str, pids)) or 0})"""
    d = pd.read_sql(q, con).sort_values(["date", "game_id"], kind="stable")
    out = []
    for pid, x in d.groupby("player_id"):
        f = x.tail(5)
        out.append(dict(player_id=int(pid), t3_l5=float(f.fg3a.mean()), t3_szn=float(x.fg3a.mean()), t3_gp=int(len(x)),
                        t3_five=",".join(str(int(v)) for v in f.fg3a), t3_m5=float(f.fg3m.fillna(0).mean()), t3_mszn=float(x.fg3m.fillna(0).mean()),
                        t3_min5=float(f["min"].mean()), t3_minszn=float(x["min"].mean())))
    return pd.DataFrame(out, columns=["player_id", "t3_l5", "t3_szn", "t3_gp", "t3_five", "t3_m5", "t3_mszn", "t3_min5", "t3_minszn"])

def mix_ctx(fr, fut_ids):
    """Per tonight's player, the static half of the Kalshi mixes' criteria (Profit page Breakdowns 'NBA over criteria', Kalshi;
    research/fwd_mixes.py kcrit), computed the way the forward check computes them from model.Frames, so the Ladders tab can tell
    which published mixes a rung fits (owner 2026-12-29: 'I wanted to filter out losing mixes on the ladder pages'):
    em = Frames e_min (before tonight's lineup and team minutes), mt = min_trend, rs = days since his previous game row (cap 7),
    ln = his team's spread, tt = the total, hm = home; per stat [dva, DvP rank among tonight's rows of his position group (method min),
    his last 10 games played, oldest first]. The page adds the price half (our edge, ours vs the mid, rung height, quote width)."""
    STS = ("pts", "reb", "ast", "fg3m")
    p = fr.p.sort_values(["player_id", "date"]).reset_index(drop=True)
    rest = (pd.to_datetime(p.date) - pd.to_datetime(p.groupby("player_id").date.shift(1))).dt.days.clip(upper=7)
    fu = p.game_id.isin(fut_ids)
    F = p[fu].copy(); F["rs"] = rest[fu]
    for c in STS:
        if f"dvp_{c}" in F:
            F[f"rk_{c}"] = F.groupby(["date", "pg"])[f"dvp_{c}"].rank(ascending=False, method="min")
    pl = p[~fu & (p.played.fillna(0) == 1)]
    L10 = {int(pid): x[["date", *STS]].tail(40) for pid, x in pl.groupby("player_id")}
    num = lambda v, d=2: None if v is None or pd.isna(v) else round(float(v), d)
    out = {}
    for r in F.itertuples():
        h = L10.get(int(r.player_id)); s = {}
        if h is not None:
            h = h[h.date < r.date].tail(10)                   # games before this row's date only
        for c in STS:
            v = [int(round(float(z))) for z in h[c].tolist() if pd.notna(z)] if h is not None else []
            s[c] = [num(getattr(r, f"dva_{c}", None), 3), None if pd.isna(getattr(r, f"rk_{c}", float("nan"))) else int(getattr(r, f"rk_{c}")), v]
        out[(int(r.game_id), int(r.player_id))] = dict(em=num(r.e_min, 1), mt=num(r.min_trend, 2), rs=num(r.rs, 0), ln=num(r.spread, 1),
                                                       tt=num(r.total, 1), hm=None if pd.isna(r.is_home) else int(r.is_home), s=s)
    return out


def save_draws(out, sims, n=1000, hist=None):
    """First n simulations per player and stat, packed as small ints: <OUT>/draws/<game_id>.json. hist: per-row
    [dd20, td60, dd60] (steps.ddtd_hist), stored as "h" for the double / triple-double calibration (sharp._ddtd_ours)."""
    import base64
    def pack(x):
        v = np.rint(np.asarray(x, float)[:n]).astype(int)
        if v.min() >= 0 and v.max() <= 255:
            return {"t": "u8", "b": base64.b64encode(v.astype(np.uint8).tobytes()).decode()}
        return {"t": "i16", "b": base64.b64encode(np.clip(v, -32768, 32767).astype("<i2").tobytes()).decode()}
    by = {}
    for i, r in enumerate(out.itertuples()):
        by.setdefault(int(r.game_id), {"n": n, "p": {}})["p"][f"{r.game_id}|{r.team}|{r.name}"] = {c: pack(sims[c][i]) for c in sims if c != "min"}
        if hist is not None:
            by[int(r.game_id)].setdefault("h", {})[f"{r.game_id}|{r.team}|{r.name}"] = [round(float(v), 4) for v in hist[i]]
    d = os.path.join(OUT, "draws")
    os.makedirs(d, exist_ok=True)
    for gid, dd in by.items():
        json.dump(dd, open(os.path.join(d, f"{gid}.json"), "w"), separators=(",", ":"))


def write_arch_map(fr):
    """markets/arch_nba.json {normalized name: archetype} -- each player's latest playstyle archetype (model.Frames, as of
    his last game in the past 400 days), merged into the old file so players who left the rotation keep theirs. The Profit
    page groups NBA straight bets by it (owner 2026-11-06: 'sort nba straight bets by player archetype then odds')."""
    import parlays as PL
    if fr.arch is None or "arch" not in fr.p:
        return
    p = fr.p[(fr.p["min"].fillna(0) > 0) & (fr.p.date >= fr.p.date.max() - pd.Timedelta(days=400))].sort_values("date")
    last = p.groupby("player_id").tail(1)
    fn = os.path.join(PL.SITE, "markets", "arch_nba.json")
    try:
        old = json.load(open(fn))
    except (OSError, ValueError):
        old = {}
    names = fr.arch["names"]
    old.update({PL.jsnorm(n): names[int(a)] for n, a in zip(last.name, last.arch) if isinstance(n, str) and pd.notna(a)})
    json.dump(dict(sorted(old.items())), open(fn, "w"), separators=(",", ":"))
    print(f"archetype map: {len(old)} players")


def write_pos_map(payload):
    """markets/pos_nba.json {normalized name: G | F | C} -- each listed player's ESPN position, merged into the old file like the
    archetype map (seeded from every NBA page built since Oct 2026). The Profit page groups NBA straight bets by position x stat x
    odds range with it (profit.py -> markets/pos_odds_nba.json), and the Odds buckets tab reads that (owner 2026-12-10)."""
    import parlays as PL
    fn = os.path.join(PL.SITE, "markets", "pos_nba.json")
    try:
        old = json.load(open(fn))
    except (OSError, ValueError):
        old = {}
    old.update({PL.jsnorm(p["n"]): p["pos"] for p in payload.get("players", []) if p.get("n") and p.get("pos") in ("G", "F", "C")})
    json.dump(dict(sorted(old.items())), open(fn, "w"), separators=(",", ":"))
    print(f"position map: {len(old)} players")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    a = ap.parse_args()
    g, _ = M.load()
    now = pd.Timestamp.now(tz="UTC")
    start = pd.to_datetime(g.start_utc, utc=True)
    up = g[(g.state != "FINAL") & g.game_type.isin([2, 3]) & (start > now)]
    if a.date:
        up = up[up.date == pd.Timestamp(a.date)]
    else:
        up = up[up.date == up.date.min()]
    if up.empty:
        sys.exit("No upcoming NBA games.")
    date = up.date.iloc[0].date().isoformat()
    abbrs = sorted(set(up.home) | set(up.away))
    print(f"{date}: {len(up)} games; rosters for {len(abbrs)} teams")
    ro = rosters(abbrs)
    ln = lines(up.game_id)
    fut = up[["game_id", "season", "date", "start_utc", "home", "away"]].copy()
    fut["spread"] = fut.game_id.map(lambda x: ln.get(int(x), {}).get("spread"))
    fut["total"] = fut.game_id.map(lambda x: ln.get(int(x), {}).get("total"))
    fut["home_score"] = fut["away_score"] = 0
    fp = []
    for gm in fut.itertuples():
        for t in (gm.home, gm.away):
            x = ro[(ro.team == t) & ~ro.status.isin(STATUS_OUT)].assign(game_id=gm.game_id)
            fp.append(x[["game_id", "team", "player_id", "name", "pos"]])
    fp = pd.concat(fp, ignore_index=True)
    fr = M.Frames(future=fut, future_players=fp)
    rows = fr.p[fr.p.game_id.isin(fut.game_id)].copy()
    # rotation: the top players by expected minutes, plus anyone else who usually plays 10+
    rows["rk"] = rows.groupby(["game_id", "team"]).e_min.rank(ascending=False, method="first")
    rows = rows[(rows.rk <= ROTATION + 3) | (rows.e_min >= 10)].copy()
    st = ro.set_index(["team", "player_id"])
    rows["status"] = [st.status.get((t, p), "Active") for t, p in zip(rows.team, rows.player_id)]
    rows["note"] = [st.note.get((t, p), "") for t, p in zip(rows.team, rows.player_id)]
    # tonight's starting five (lineups.py: ESPN's official starters once posted, else our projection from ESPN's depth
    # charts minus anyone out): moving into the lineup vs his last game x1.20 minutes, out x0.87 (projected: 70% of that)
    rows["lineup"] = None
    rows["last_start"] = None                                  # started his own last game played (ladder tags, owner 2026-11-04)
    rows["e_min_usual"] = rows.e_min.copy()                    # before tonight's lineup and the team's minutes (next man up chip)
    try:
        import lineups as LU
        out_ids = {int(p) for p in ro[ro.status.isin(STATUS_OUT)].player_id}
        names_ = {t: {int(p_): n_ for p_, n_ in zip(x.player_id, x.name)} for t, x in ro.groupby("team")}
        unsure_ = {LU._norm(n_) for n_, st_ in zip(ro.name, ro.status) if st_ in ("Questionable", "Day-To-Day", "Doubtful")}
        LN = LU.tonight([(int(g.game_id), g.home, g.away) for g in fut.itertuples()], out_ids,
                        day=pd.Timestamp(fut.start_utc.min()).tz_convert("America/New_York").date(), names=names_, unsure_names=unsure_)
        # 'started last game' = started HIS OWN most recent regular-season / playoff game played (2026-11-16, owner 'yes';
        # research/nba_lineup_live.py). It was his TEAM's last game, so a starter back from injury (he sat it out) got the x1.197
        # promotion bump: those starters played 0.78-0.88 of their projected minutes; vs his own last game, unseen 2025-26 / 2026-27
        # minutes, points, rebounds and threes better in all 4 halves (assists 3 of 4), starters back after 1-2 games 0.878 -> 0.999.
        import sqlite3
        con_ = sqlite3.connect(M.DB)
        ids_ = ",".join(str(int(p_)) for p_ in set(rows.player_id)) or "0"
        own_ = pd.read_sql(f"""SELECT p.player_id, p.starter FROM players p JOIN games g ON g.game_id = p.game_id
                               WHERE g.state = 'FINAL' AND g.game_type IN (2, 3) AND p.dnp = 0 AND p.min > 0 AND p.player_id IN ({ids_})
                               ORDER BY g.date, g.game_id""", con_)
        own_start = own_.groupby("player_id").starter.last()
        last_start = {int(p_): int(own_start[int(p_)]) for p_ in rows.player_id if int(p_) in own_start.index}
        rows["last_start"] = [last_start.get(int(p_)) for p_ in rows.player_id]
        mult, tags = LU.multipliers(rows, last_start, LN)
        rows["e_min"] = rows.e_min * mult
        rows["lineup"] = tags
        src = {f"{v[1]} via {v[2]}" for v in LN.values()}
        print(f"lineups: {len(LN)} teams ({', '.join(sorted(src))}); {sum(1 for t in tags if t and t.startswith('in'))} moving into the starting five, {sum(1 for t in tags if t and t.startswith('out'))} out")
    except Exception as e:                                     # noqa: BLE001 -- never block the projection
        print("lineups skipped:", type(e).__name__, e)
    tabs, dists, BX = [], {}, {}
    for mode in ("vegas", "blind"):
        out, sims = M.project(fr, rows, mode=mode, live=True)
        # the projected box score (owner 2026-10-24): each player's simulated averages, incl. shot attempts
        for r_ in out.itertuples():
            BX.setdefault((r_.game_id, r_.team, r_.player_id), {})[mode] = {c: round(float(getattr(r_, "mu_" + c)), 2)
                                                                           for c in ("min", "pts", "reb", "ast", "fg3m", "stl", "blk", "tov", "fga", "fta")}
        tab, d = summarize(out, sims, mode)
        tabs.append(tab)
        dists[mode] = d
        if mode == "vegas":                       # saved simulations for the page's build-your-own parlay slip
            # with each game's shared state (gamestate.py: pace / team factors, blowout minutes); means unchanged
            sv = {c: np.asarray(v)[:, :1000].copy() for c, v in sims.items()}
            try:
                import gamestate as GSt
                o_, r_ = out.reset_index(drop=True), rows.reset_index(drop=True)
                for k_, (gid, idx) in enumerate(o_.groupby("game_id").groups.items()):
                    idx = np.asarray(idx)
                    for c, v in GSt.draws(o_.iloc[idx].reset_index(drop=True), r_.iloc[idx].reset_index(drop=True), n=1000, seed=k_).items():
                        sv[c][idx] = v
            except Exception as e:
                print("game-state draws skipped:", type(e).__name__, e)
            try:
                import steps as STP
                hist = STP.ddtd_hist(fr, rows)
            except Exception as e:                             # noqa: BLE001
                hist = None
                print("dd / td history skipped:", type(e).__name__, e)
            save_draws(out, sv, hist=hist)
    tab = pd.concat(tabs, ignore_index=True)
    meta = rows[["game_id", "team", "player_id", "status", "note", "starter", "min_trend", "games_prior", "pg", "p_play", "lineup", "last_start", "e_min_usual"]
                + [c for c in ["arch"] + [f"dva_{s}" for s in M.DVA_STATS] if c in rows]].copy()
    if fr.arch is not None and "arch" in meta:                         # archetype name for the page
        meta["arch_name"] = meta.arch.map(lambda a: fr.arch["names"][int(a)] if pd.notna(a) else None)
    meta["e_min"] = M.team_minutes(rows, live=True)
    # next man up (owner 2026-11-16): minutes tonight vs his usual role (before tonight's lineup move and the team's minutes); the
    # page shows it when a regular teammate (20+ usual min) is out
    meta["nm_gain"] = meta.e_min - meta.e_min_usual
    meta["bx"] = [BX.get((g_, t_, p_)) for g_, t_, p_ in zip(meta.game_id, meta.team, meta.player_id)]
    try:                                                           # 3P% / FT% for the box score's made-attempted columns
        meta = meta.merge(shooting(int(fut.season.iloc[0]), set(meta.player_id.astype(int))), on="player_id", how="left")
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("shooting rates skipped:", type(e).__name__, e)
    try:                                                           # 3PA, rebound / assist chances (opps.py) for the page
        meta = meta.merge(chance_stats(int(fut.season.iloc[0]), set(meta.player_id.astype(int))), on="player_id", how="left")
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("rebound / assist chances skipped:", type(e).__name__, e)
    try:                                                           # his average a game per ladder stat (Ladder edges chips)
        meta = meta.merge(stat_avgs(int(fut.season.iloc[0]), set(meta.player_id.astype(int))), on="player_id", how="left")
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("stat averages skipped:", type(e).__name__, e)
    try:                                                           # threes attempted, last 5 vs season (Player board '3PA rising')
        meta = meta.merge(three_trend(int(fut.season.iloc[0]), set(meta.player_id.astype(int))), on="player_id", how="left")
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("three-point volume trend skipped:", type(e).__name__, e)
    try:                                                           # the Kalshi mixes' per-player criteria (Ladders tab 'Hide losing mixes')
        KC = mix_ctx(fr, set(fut.game_id))
        meta["kc"] = [KC.get((int(g_), int(p_))) for g_, p_ in zip(meta.game_id, meta.player_id)]
        print(f"mix criteria: {sum(1 for v in meta.kc if v)} of {len(meta)} players")
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("mix criteria skipped:", type(e).__name__, e)
    # per-game team view
    games = []
    # each out player's usual minutes (his latest expected minutes before this game): a teammate out matters when he plays
    lastmin = {pid: round(float(m), 1) for pid, m in fr.p[fr.p.played == 1].sort_values("date").groupby("player_id").e_min.last().items()}
    for gm in fut.sort_values("start_utc").itertuples():
        tv = fr.team[fr.team.game_id == gm.game_id].set_index("team")
        side = {}
        for mode in ("vegas", "blind"):
            h = float(tv.loc[gm.home, "vegas_pts" if mode == "vegas" else "blind_pts"]) if pd.notna(tv.loc[gm.home, "vegas_pts"]) or mode == "blind" else float(tv.loc[gm.home, "blind_pts"])
            aw = float(tv.loc[gm.away, "vegas_pts" if mode == "vegas" else "blind_pts"]) if pd.notna(tv.loc[gm.away, "vegas_pts"]) or mode == "blind" else float(tv.loc[gm.away, "blind_pts"])
            from math import erf, sqrt
            ph = 0.5 * (1 + erf((h - aw) / (MARGIN_SD * sqrt(2))))
            side[mode] = dict(home_pts=round(h, 1), away_pts=round(aw, 1), home_win=round(ph, 3))
        games.append(dict(id=int(gm.game_id), home=gm.home, away=gm.away, start_utc=gm.start_utc,
                          start=pd.Timestamp(gm.start_utc).tz_convert("America/New_York").strftime("%a %b %d · %I:%M %p ET").replace(" 0", " "),
                          spread=None if pd.isna(gm.spread) else float(gm.spread), total=None if pd.isna(gm.total) else float(gm.total),
                          has_line=bool(pd.notna(gm.spread)), models=side,
                          out={t: [dict(n=r.name, st=r.status, note=r.note, m=lastmin.get(r.player_id)) for r in ro[(ro.team == t) & ro.status.isin(STATUS_OUT)].itertuples()]
                               for t in (gm.home, gm.away)}))
    # defense vs position: latest per defense
    dv = fr.dvp_hist.sort_values("date").groupby(["opp", "pg"]).tail(1)
    dv = dv[dv.opp.isin(NBA_TEAMS)]                        # drop All-Star / exhibition teams (STRIPES, WORLD, ...)
    dvp = [dict(team=r.opp, pg=r.pg, **{c: round(float(getattr(r, "dvp_" + c)), 3) for c in M.MATCH_STATS}) for r in dv.itertuples()]
    # defense vs archetype: latest per defense (points and threes; Defense tab "By archetype")
    dva, arch_names = [], None
    if fr.arch is not None and hasattr(fr, "dva_hist"):
        arch_names = fr.arch["names"]
        da = fr.dva_hist.sort_values("date").groupby(["opp", "arch"]).tail(1)
        da = da[da.opp.isin(NBA_TEAMS)]
        dva = [dict(team=r.opp, a=int(r.arch), **{c: round(float(getattr(r, "dva_" + c)), 3) for c in M.DVA_ALL}) for r in da.itertuples()]
    os.makedirs(OUT, exist_ok=True)
    # freeze games that already started: keep their earlier rows
    csv = os.path.join(OUT, f"{date}.csv")
    keep_ids = set(fut.game_id)
    if os.path.exists(csv):
        old = pd.read_csv(csv)
        tab = pd.concat([old[~old.game_id.isin(keep_ids)], tab], ignore_index=True)
    tab.round(3).to_csv(csv, index=False)
    import page
    payload = dict(date=date, generated=dt.datetime.now().strftime("%b %d, %Y %I:%M %p").replace(" 0", " "),
                   games=games, players=page.player_payload(tab, meta, dists), dvp=dvp, dva=dva, arch=arch_names, dva_used=list(M.DVA_STATS))
    jp = os.path.join(OUT, f"{date}.json")
    if os.path.exists(jp):
        old = json.load(open(jp))
        payload["games"] = sorted([x for x in old["games"] if x["id"] not in keep_ids] + payload["games"], key=lambda x: x["start_utc"])
        # started games keep their earlier players (frozen); this run adds only the upcoming games' players. The new
        # payload is built from `tab`, which also carries the started games' old rows, so those are dropped here (they
        # stacked one copy per run before 2026-10-21); each player key appears once
        keep = {int(g) for g in keep_ids}
        new = [x for x in payload["players"] if int(x["g"]) in keep]
        seen, merged = set(), []
        for x in [x for x in old["players"] if int(x["g"]) not in keep] + new:
            if x["k"] not in seen:
                seen.add(x["k"]); merged.append(x)
        payload["players"] = merged
    try:                                                           # teammate links (teamlink.py): chips + markets/teamlink_nba.json
        import teamlink as TL
        TL.write(payload, F.DB, int(fut.season.iloc[0]))
    except Exception as e:                                         # noqa: BLE001 -- display / tracking only
        print("teammate links skipped:", type(e).__name__, e)
    try:                                                           # first basket model (firstbasket.py, owner 2026-11-07)
        import firstbasket as FBM
        FBM.write(payload, F.DB)
    except Exception as e:                                         # noqa: BLE001 -- display / tracking only
        print("first basket model skipped:", type(e).__name__, e)
    try:                                                           # defense rating for overs (defrate.py, owner 2026-11-14: 'show all')
        import defrate as DR
        DR.write(payload, F.DB)
    except Exception as e:                                         # noqa: BLE001 -- display / tracking only
        print("defense rating skipped:", type(e).__name__, e)
    try:                                                           # matchup charts (matchups.py, owner 2026-11-21): Matchups tab, ladders, screener
        import matchups as MU
        payload["mu"] = MU.board(payload)
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("matchup charts skipped:", type(e).__name__, e)
    try:                                                           # shot maps (shotmap.py, owner 2026-11-23) -> markets/shotmap_nba.json
        import shotmap as NSMAP
        NSMAP.write(payload, F.DB, int(fut.season.iloc[0]))
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("shot maps skipped:", type(e).__name__, e)
    try:                                                           # 4+ threes nights page (threes4.py, owner 2026-12-14) -> markets/threes4_nba.json + nba/threes.html
        import threes4 as T4
        T4.write(F.DB, int(fut.season.iloc[0]))
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("4+ threes skipped:", type(e).__name__, e)
    try:                                                           # archetype map for the Profit page (owner 2026-11-06)
        write_arch_map(fr)
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("archetype map skipped:", type(e).__name__, e)
    try:                                                           # position map for the Odds buckets tab (owner 2026-12-10)
        write_pos_map(payload)
    except Exception as e:                                         # noqa: BLE001 -- display only
        print("position map skipped:", type(e).__name__, e)
    json.dump(payload, open(jp, "w"), separators=(",", ":"))
    html = page.render(payload)
    for f in (f"{date}.html", "index.html"):
        open(os.path.join(OUT, f), "w", encoding="utf-8").write(html)
    v = tab[(tab.model == "vegas") & (tab.stat == "pts")].sort_values("median", ascending=False).head(10)
    print(v[["team", "opp", "name", "median", "p10", "p90"]].to_string(index=False))
    print(f"Wrote {os.path.join(OUT, date + '.html')}")


if __name__ == "__main__":
    main()
