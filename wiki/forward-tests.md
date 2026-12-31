# Forward tests

Every rule now being judged on games it never saw, with the pass mark set before the games and the date it is due.
Part of the Sim Sheet wiki ([index](index.md)). Ledger rows: research/team/ledger.csv (PC). When a verdict lands, record it here,
in the topic page's entry and in the ledger row, and add a line to [log.md](log.md). New page, written 2026-12-31 from the
entries and the ledger; returns are at the ask with no fee unless it says fee-in (the site itself prices Kalshi with the fee).

## Open

| Due | Test | Pass mark (set in advance) | Result lands in | Ledger |
|---|---|---|---|---|
| 2027-01-12 | NFL Kalshi-only rungs at screener edge 20-60% (games Dec 18 - Jan 11; the NFL Odds buckets '★ Kalshi-only rungs' preset) | 300+ bets, day-clustered 95% range above 0, both date halves up | research/nfl_edge20_forward.txt (Windows task 'SimSheet NFL edge20 recheck') | 144 |
| 2027-01-15 | NBA screener edge 5-20%, players projected 24+ min (games Dec 18 - Jan 14; the NBA Odds buckets 'Forward test' preset) | 300+ bets, range above 0, both halves up | research/nba_edge_band_forward.txt (task 'SimSheet NBA edge band recheck') | 143 |
| ~2027-01-15 | NHL 2+ goals edge 5%+ at your books, re-judged on Dec 11+ games after the skeptic's 'doubtful' | 600+ bets: up, above price-matched Kalshi / Novig non-picks, and up without its top 5 wins | Profit row; research/team/reviews/nhl_2plus_goals_edge.md | 128 |
| ~2027-01-15 | NBA rebounds rule, one rung per player, 5%+ edge (tracked from 2026-11-30) | the threes rule's mark: 300+ bets over 15+ nights, both halves up, won more than priced at the ask + fee | Profit row 'NBA rebounds: one rung per player' | 118 |
| 2027-01-15 | NHL: shot-location style in the goal model (live since 2026-12-13); the four-book fair vs Pinnacle; Pinnacle's no-vig running high; goal luck 'due' | watch items from the 2026-12-13 recheck: the goal records / log-loss stay better, see each row | research/nhl_goal_recheck.txt, nhl_four_vs_pin.txt, nhl_goal_prob.txt | 15, 31, 129, 132, 33 |
| ~2027-02-01 | NBA in-game 'already reached' rule on the LIVE feed (research/nba_live_logger.py, from 2026-12-31): YES on a Kalshi pts / reb / ast / 3PM rung at the first logger read where ESPN's live box has shown the player at or past the rung for 60+ s straight and YES asks under 97c with $10 fillable at or under 97c (books.csv); one bet per rung, at that $10 fill; graded on Kalshi's settlement | 300+ bets over 20+ nights; return at the price and fee-in both above 0 with the day-clustered 95% range above 0; both date halves up | a judge script still to write (research/live_nba/) | 157 |
| ~2027-02-05 | NHL shots rule, one line per player, 5%+ edge (tracked from 2026-12-09) | 150+ bets, both halves up, won more than priced, AND ahead of its price-only twin; else drop it | Profit rows 'NHL Shots on goal ...' | 126 |
| 2027-10-31 | NBA preseason-minutes fixes A / F / I | the next season's opening weeks are their first real test | research/edge_audit_* | 57 |

## Judged, waiting on the owner

- **NFL carried fair, shrunk halfway (s .5)**, judged 2026-12-29 on games Dec 11-30: **fail**. Log-loss shrunk 4292.5 vs the carry 4312.0 vs Kalshi's mid 4291.2 (the bar needed no worse than the mid); its list's claims were inside the range of its wins. No change; ledger 127 closed 2026-12-31. research/nfl_carry_shrink.txt.
- **NFL Gap 8+** (ledger 62), **Study-pick parlays and their legs: narrowed 15%+ K, the two consensus study picks** (65, 38, 61), **15%+ K + neutral matchup** (121): pass marks Dec 10 - Dec 13. Retiring them (and demoting the 15%+ K displays) was proposed and awaits the owner's yes.
- **NFL ladder candidates, one rung per ladder** (ledger 96): its candidate list had look-ahead (profit._soft read a later projection file); fixed 2026-12-31 (pre-game ranks, nfl-pages-and-bets.md): one rung per ladder 713 bets -1.6% (was +14.6%), so it leaves the home Best bets list. Retiring the rule awaits the owner.

## Pass marks still to read (not recorded here yet)

- NFL SIZE_RECAL with next man up (ledger 72, due ~Dec 10): read /shadow.html 'NFL · targets and catches with next man up', switch to whichever version leads in both halves.
- NBA threes rule (300+ bets over 15+ nights, both halves up, won more than priced; 18 bets short on Nov 30).
- NBA 15%+ K study pick missed its ~Nov 26 mark (later half -5%) and is off the home Best bets list.
