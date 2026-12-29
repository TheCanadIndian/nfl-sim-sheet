#!/usr/bin/env python3
"""
Download NHL data from the free public NHL API into hockey/nhl.db.

    python hockey/fetch.py --seasons 20222023 20232024 20242025 20252026
    python hockey/fetch.py --seasons 20262027          # current season (new games only)

Per game: play-by-play (every shot attempt with location, type, shooter, goalie and
on-ice situation) and per-player ice time split into even strength / power play /
shorthanded. Raw responses are cached under hockey/raw/ so nothing is fetched twice.

Ice time (2026-12-29, owner 'Make the change'): the stats API's per-game timeonice report has refused every request since about
Dec 13 ('Unsupported request (GAME_OR_PLAYER_ID)'), and a game without ice time was never stored, so nhl.db froze and every full
NHL run spent ~1 hour retrying. Now: the report when it answers, else the game's shift chart (toi_from_shifts, checked against the
report), else -- games 3+ days old with no shift chart (the API serves none for Dec 13-17) -- the box score's total ice time split by
the player's season even-strength / power-play / shorthanded shares (toi_from_box). A refused request (400) is not retried.
"""

import argparse
import datetime as dt
import gzip
import json
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
DB = os.path.join(HERE, "nhl.db")
WEB = "https://api-web.nhle.com/v1"
STATS = "https://api.nhle.com/stats/rest/en"
SHIFTS = os.path.join(RAW, "shifts")              # shift charts, shared with linecheck.py (a list of rows a game)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (personal NHL projections)"


def get(url, tries=5, pause=0.25):
    for i in range(tries):
        try:
            r = S.get(url, timeout=40)
            if r.status_code in (400, 404):     # 400 = a request the API refuses (the stats reports since ~2026-12-13): retrying never helps
                return None
            r.raise_for_status()
            time.sleep(pause)
            return r.json()
        except Exception:
            time.sleep(2 + 3 * i)
    return None


def cached(path, url):
    if os.path.exists(path):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, EOFError, ValueError):
            os.remove(path)                  # partial file from an interrupted run
    data = get(url)
    if data is not None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, path)
    return data


def _game_files(season, gid):
    return [(os.path.join(RAW, str(season), f"{gid}_pbp.json.gz"), f"{WEB}/gamecenter/{gid}/play-by-play"),
            (os.path.join(RAW, str(season), f"{gid}_toi.json.gz"),
             f"{STATS}/skater/timeonice?isAggregate=false&isGame=true&limit=100&start=0&cayenneExp=gameId={gid}")]


# ------------------------------------------------------------------ schedule

def season_games(season):
    """All regular-season and playoff games for a season (e.g. 20242025)."""
    y = int(str(season)[:4])
    day, end = dt.date(y, 9, 20), dt.date(y + 1, 6, 30)
    rows, seen = [], set()
    while day <= end:
        s = get(f"{WEB}/schedule/{day.isoformat()}")
        if s is None:
            day += dt.timedelta(days=7)
            continue
        for d in s.get("gameWeek", []):
            for g in d["games"]:
                if g["id"] in seen or g.get("gameType") not in (2, 3) or g.get("season") != int(season):
                    continue
                seen.add(g["id"])
                rows.append(dict(
                    game_id=g["id"], season=int(season), game_type=g["gameType"], date=d["date"],
                    start_utc=g.get("startTimeUTC"), away=g["awayTeam"]["abbrev"], home=g["homeTeam"]["abbrev"],
                    away_score=g["awayTeam"].get("score"), home_score=g["homeTeam"].get("score"),
                    state=g.get("gameState"), venue=(g.get("venue") or {}).get("default"),
                    neutral=int(bool(g.get("neutralSite")))))
        nxt = s.get("nextStartDate")
        day = dt.date.fromisoformat(nxt) if nxt else day + dt.timedelta(days=7)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ parsing

def _secs(t):
    m, s = t.split(":")
    return int(m) * 60 + int(s)


def parse_pbp(pbp):
    """Shot attempts + goals, with the shooter's strength situation and attacking net."""
    gid = pbp["id"]
    home_id, away_id = pbp["homeTeam"]["id"], pbp["awayTeam"]["id"]
    abbr = {home_id: pbp["homeTeam"]["abbrev"], away_id: pbp["awayTeam"]["abbrev"]}
    rows, prev = [], None
    for p in pbp.get("plays", []):
        per = p["periodDescriptor"]["number"]
        ptype = p["periodDescriptor"].get("periodType")
        t = _secs(p["timeInPeriod"]) + (per - 1) * 1200
        kind = p["typeDescKey"]
        d = p.get("details", {}) or {}
        if kind in ("shot-on-goal", "goal", "missed-shot", "blocked-shot") and ptype != "SO":
            team = d.get("eventOwnerTeamId")   # the shooting team, blocked shots included (checked 2026-10-21: the
                                               # API credits a blocked shot to the shooter's team; the old flip here was wrong)
            is_home = team == home_id
            sc = p.get("situationCode") or "1551"
            a_g, a_s, h_s, h_g = int(sc[0]), int(sc[1]), int(sc[2]), int(sc[3])
            own_sk, opp_sk = (h_s, a_s) if is_home else (a_s, h_s)
            opp_goalie_in = (a_g if is_home else h_g) == 1
            side = p.get("homeTeamDefendingSide")
            x, y = d.get("xCoord"), d.get("yCoord")
            if x is not None and side:
                net_x = 89 if (is_home and side == "left") or (not is_home and side == "right") else -89
                dist = ((net_x - x) ** 2 + (y or 0) ** 2) ** 0.5
                angle = abs(__import__("math").degrees(__import__("math").atan2(abs(y or 0), abs(net_x - x) or 0.1)))
            else:
                dist = angle = None
            rebound = prev is not None and prev["team"] == team and prev["kind"] in (
                "shot-on-goal", "missed-shot", "blocked-shot") and 0 <= t - prev["t"] <= 3
            rush = prev is not None and prev["kind"] in ("takeaway", "giveaway", "faceoff", "hit") \
                and prev.get("zone") in ("N", "D") and 0 <= t - prev["t"] <= 4
            rows.append(dict(
                game_id=gid, event_id=p["eventId"], period=per, t=t, team=abbr.get(team), is_home=int(is_home),
                kind=kind, goal=int(kind == "goal"),
                shooter=d.get("scoringPlayerId") if kind == "goal" else d.get("shootingPlayerId"),
                assist1=d.get("assist1PlayerId"), assist2=d.get("assist2PlayerId"), goalie=d.get("goalieInNetId"),
                shot_type=d.get("shotType"), x=x, y=y, dist=dist, angle=angle,
                own_sk=own_sk, opp_sk=opp_sk, empty_net=int(not opp_goalie_in),
                pp=int(own_sk > opp_sk), sh=int(own_sk < opp_sk), rebound=int(rebound), rush=int(rush)))
        prev = dict(t=t, kind=kind, team=d.get("eventOwnerTeamId") if kind != "blocked-shot" else None,
                    zone=d.get("zoneCode"))
        if kind in ("shot-on-goal", "missed-shot") and d.get("eventOwnerTeamId"):
            prev["team"] = d["eventOwnerTeamId"]
    roster = [dict(game_id=gid, player_id=r["playerId"], team=abbr.get(r["teamId"]), pos=r["positionCode"],
                   name=f"{r['firstName']['default']} {r['lastName']['default']}") for r in pbp.get("rosterSpots", [])]
    return rows, roster


def shift_chart(gid):
    """The game's shift chart rows, cached in raw/shifts (as linecheck.py); [] while not posted (not cached, so asked again)."""
    path = os.path.join(SHIFTS, f"{gid}.json.gz")
    if os.path.exists(path):
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, EOFError, ValueError):
            os.remove(path)
    rows = (get(f"{STATS}/shiftcharts?cayenneExp=gameId={gid}") or {}).get("data") or []
    if rows:
        os.makedirs(SHIFTS, exist_ok=True)
        with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
            json.dump(rows, f)
        os.replace(path + ".tmp", path)
    return rows


def _mmss(t):
    m, s = str(t).split(":")
    return int(m) * 60 + int(s)


def _spots(pbp):
    return {r["playerId"]: r for r in pbp.get("rosterSpots", [])}


def _full(sp):
    return f"{(sp.get('firstName') or {}).get('default', '')} {(sp.get('lastName') or {}).get('default', '')}".strip()


def toi_from_shifts(pbp, rows, gid):
    """Per-skater ice time from the shift chart, in parse_toi's fields. Manpower each second = skaters on the ice, minus one when
    the goalie is off, capped at 5 (line changes overlap for a second or two); even strength when the teams match, power play /
    shorthanded otherwise; the regular-season shootout left out. Checked on 77 games with both (2,772 skater-games, Dec 2026):
    total, EV, PP and SH within 10 s of the report for 98-100%, average gaps 1 s or less."""
    spots = _spots(pbp)
    reg = pbp.get("gameType", 2) == 2
    sh = [r for r in rows if r.get("typeCode") == 517 and r.get("startTime") and r.get("endTime")]
    teams = sorted({r["teamAbbrev"] for r in sh if r.get("teamAbbrev")})
    if len(teams) != 2:
        return []
    out = {}
    for per in sorted({r["period"] for r in sh}):
        if reg and per >= 5:
            continue
        P = [r for r in sh if r["period"] == per]
        L = max(_mmss(r["endTime"]) for r in P)
        sk = {t: np.zeros(L, int) for t in teams}
        gk = {t: np.zeros(L, int) for t in teams}
        iv = []
        for r in P:
            a, b, t = _mmss(r["startTime"]), _mmss(r["endTime"]), r["teamAbbrev"]
            if b <= a or t not in sk:
                continue
            g = (spots.get(r["playerId"]) or {}).get("positionCode") == "G"
            (gk if g else sk)[t][a:b] += 1
            if not g:
                iv.append((r["playerId"], t, a, b))
        eff = {t: np.minimum(sk[t] - (gk[t] == 0), 5) for t in teams}
        for pid, t, a, b in iv:
            me, op = eff[t][a:b], eff[teams[1] if t == teams[0] else teams[0]][a:b]
            e = out.setdefault(pid, [t, 0, 0, 0, 0])
            e[1] += b - a; e[2] += int((me == op).sum()); e[3] += int((me > op).sum()); e[4] += int((me < op).sum())
    return [dict(game_id=gid, player_id=pid, team=t, pos=(spots.get(pid) or {}).get("positionCode"), toi=a, ev_toi=b, pp_toi=c, sh_toi=d,
                 name=_full(spots.get(pid) or {})) for pid, (t, a, b, c, d) in out.items() if a > 0]


def toi_from_box(pbp, gid, shares):
    """No shift chart: the box score's total ice time per skater, split by his season shares {pid: (ev, pp, sh)} (all even strength
    without a record)."""
    b = get(f"{WEB}/gamecenter/{gid}/boxscore")
    if not b or not b.get("playerByGameStats"):
        return []
    spots, out = _spots(pbp), []
    for side in ("homeTeam", "awayTeam"):
        team = (b.get(side) or {}).get("abbrev")
        for grp in ("forwards", "defense"):
            for p in (b["playerByGameStats"].get(side) or {}).get(grp) or []:
                t = _mmss(p.get("toi") or "0:00")
                if t <= 0:
                    continue
                e, pp, s = shares.get(p["playerId"], (1.0, 0.0, 0.0))
                pp_t, sh_t = int(round(t * pp)), int(round(t * s))
                out.append(dict(game_id=gid, player_id=p["playerId"], team=team, pos=p.get("position"), toi=t, ev_toi=t - pp_t - sh_t,
                                pp_toi=pp_t, sh_toi=sh_t, name=_full(spots.get(p["playerId"]) or {}) or (p.get("name") or {}).get("default")))
    return out


def parse_toi(toi, gid):
    return [dict(game_id=gid, player_id=r["playerId"], team=r["teamAbbrev"], pos=r["positionCode"],
                 toi=r["timeOnIce"], ev_toi=r["evTimeOnIce"], pp_toi=r["ppTimeOnIce"], sh_toi=r["shTimeOnIce"],
                 name=r["skaterFullName"]) for r in toi.get("data", [])]


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", nargs="+", required=True)
    a = ap.parse_args()
    con = sqlite3.connect(DB)
    fix_blocked(con)
    for season in a.seasons:
        games = season_games(season)
        print(f"{season}: {len(games)} games on the schedule", flush=True)
        if games.empty:
            continue
        con.execute("DELETE FROM games WHERE season=?", (int(season),)) if _has(con, "games") else None
        games.to_sql("games", con, if_exists="append", index=False)
        done = games[games.state.isin(["OFF", "FINAL"])]
        have = set()
        if _has(con, "shots"):
            have = set(pd.read_sql(f"SELECT DISTINCT game_id FROM toi WHERE game_id IN ({','.join(map(str, done.game_id)) or 0})", con).game_id)
        todo = done[~done.game_id.isin(have)]
        # Download in parallel (4 at a time) into the cache, then parse from disk.
        from concurrent.futures import ThreadPoolExecutor
        jobs = [f for gid in todo.game_id for f in _game_files(season, gid) if not os.path.exists(f[0])]
        with ThreadPoolExecutor(max_workers=4) as ex:
            for i, _ in enumerate(ex.map(lambda f: cached(*f), jobs), 1):
                if i % 400 == 0:
                    print(f"  {season}: downloaded {i}/{len(jobs)} files", flush=True)
        shots, rosters, tois = [], [], []
        shares, n_sc, n_bx = {}, 0, 0
        if _has(con, "toi") and len(todo):
            for pid, a, e, p_, s_ in con.execute("SELECT t.player_id, SUM(t.toi), SUM(t.ev_toi), SUM(t.pp_toi), SUM(t.sh_toi) FROM toi t "
                                                 "JOIN games g ON g.game_id = t.game_id WHERE g.season = ? GROUP BY t.player_id", (int(season),)):
                if a:
                    shares[pid] = (e / a, p_ / a, s_ / a)
        old = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=3)
        start = {g: pd.Timestamp(t) for g, t in zip(games.game_id, games.start_utc) if t}
        for i, gid in enumerate(todo.game_id, 1):
            (pp, pu), (tp, tu) = _game_files(season, gid)
            pbp, toi = cached(pp, pu), cached(tp, tu)
            if pbp is None:
                continue
            if toi is not None and toi.get("data"):
                trows = parse_toi(toi, gid)
            else:
                if toi is not None:
                    os.remove(tp)              # an empty report: don't keep it
                # no report (the API refuses per-game requests since ~2026-12-13): the shift chart, else (3+ days old) the box score;
                # neither -> skip the game this run (shots are only loaded with ice time, or they were re-added every run)
                trows = toi_from_shifts(pbp, shift_chart(gid), gid)
                if trows:
                    n_sc += 1
                elif gid in start and start[gid] < old:
                    trows = toi_from_box(pbp, gid, shares)
                    n_bx += 1 if trows else 0
                if not trows:
                    continue
            s, r = parse_pbp(pbp)
            shots += s
            rosters += r
            tois += trows
            if i % 100 == 0 or i == len(todo):
                _flush(con, shots, rosters, tois)
                shots, rosters, tois = [], [], []
                print(f"  {season}: {i}/{len(todo)} games", flush=True)
        _flush(con, shots, rosters, tois)         # the last batch, when the final games were skipped
        shots, rosters, tois = [], [], []
        if n_sc or n_bx:
            print(f"  {season}: ice time from shift charts for {n_sc} games, from box-score totals (split by each player's season shares) for {n_bx}", flush=True)
    con.close()


def fix_blocked(con):
    """One-time fix (2026-10-21): blocked shots fetched before then carry the blocking team (team, is_home, own / opp
    skaters swapped) because of a wrong flip in parse_pbp. Swap them back once; a marker table records it."""
    con.execute("CREATE TABLE IF NOT EXISTS fixes (name PRIMARY KEY, at)")
    if con.execute("SELECT 1 FROM fixes WHERE name = 'blocked_team'").fetchone() or not _has(con, "shots"):
        return
    con.execute("""UPDATE shots SET team = (SELECT CASE WHEN g.home = shots.team THEN g.away ELSE g.home END FROM games g WHERE g.game_id = shots.game_id),
                   is_home = 1 - is_home, own_sk = opp_sk, opp_sk = own_sk WHERE kind = 'blocked-shot'""")
    con.execute("INSERT INTO fixes VALUES ('blocked_team', datetime('now'))")
    con.commit()
    print("fetch: blocked shots moved to the shooting team (one-time fix)")


def _has(con, t):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone() is not None


def _flush(con, shots, rosters, tois):
    if not tois:
        return
    if _has(con, "shots") and "assist2" not in [r[1] for r in con.execute("PRAGMA table_info(shots)")]:
        con.execute("ALTER TABLE shots ADD COLUMN assist2 INTEGER")   # older databases; see backfill_assists()
    ids = sorted({t["game_id"] for t in tois} | {x["game_id"] for x in shots})
    for t in ("shots", "rosters", "toi"):
        if _has(con, t):
            con.execute(f"DELETE FROM {t} WHERE game_id IN ({','.join(map(str, ids))})")
    pd.DataFrame(shots).to_sql("shots", con, if_exists="append", index=False)
    pd.DataFrame(rosters).to_sql("rosters", con, if_exists="append", index=False)
    pd.DataFrame(tois).to_sql("toi", con, if_exists="append", index=False)
    con.commit()


def backfill_assists():
    """Fill shots.assist2 from the cached play-by-play files (added after the first download)."""
    import glob
    import gzip
    con = sqlite3.connect(DB)
    if "assist2" not in [r[1] for r in con.execute("PRAGMA table_info(shots)")]:
        con.execute("ALTER TABLE shots ADD COLUMN assist2 INTEGER")
    con.execute("CREATE INDEX IF NOT EXISTS shots_game_event ON shots(game_id, event_id)")
    rows = []
    for f in glob.glob(os.path.join(RAW, "*", "*_pbp.json.gz")):
        pbp = json.load(gzip.open(f))
        rows += [(p["details"].get("assist2PlayerId"), pbp["id"], p["eventId"]) for p in pbp.get("plays", [])
                 if p["typeDescKey"] == "goal" and (p.get("details") or {}).get("assist2PlayerId")]
    con.executemany("UPDATE shots SET assist2=? WHERE game_id=? AND event_id=?", rows)
    con.commit()
    print(f"assist2 filled on {len(rows)} goals")


if __name__ == "__main__":
    if sys.argv[1:] == ["--backfill-assists"]:
        backfill_assists()
    else:
        main()
