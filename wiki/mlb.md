# MLB

The home-run blend and the HR Value rule.

Part of the Sim Sheet wiki ([index](index.md)). Entries are dated records moved word for word from CLAUDE.md on 2026-12-31, oldest first; later changes are added inside an entry or as a new one, with a line in [log.md](log.md). A tested rule here still holds: don't loosen it without a new test.

- **MLB HR blend** (`mlb/blend.py`):
  - **How to test:** compare feature sets with 5-seed averaged fits. A single fit swings ±0.01 top-3 HR hitters per game.
  - **Bar:** top-3 capture up in every half of two test windows, and log-loss not worse.
  - **Current model:** the swing plane passed. Bullpen, pitch-type miss rates and pull-direction × park failed. The live blend averages 5 seeds (`blend.Avg`).
- **MLB HR Value rule re-test (2026-10-21, research/mlb_hr_anchor.py, Kalshi 1+ HR Aug-Oct 2026, 13,487 markets, walk-forward blend):** log-loss blend .3455 ~ Kalshi mid .3452, 50/50 mix .3447 (best); VALUE (blend 6+ pts over the ask) +21% on 98 bets (Aug +15%, Sep-Oct +34%, not significant); 25/75-anchored 5%+ edge +16% on 45; buying every YES -9.1%, every NO -1.7%. Rule kept; Profit tracks "MLB home runs (VALUE) · market-anchored" beside it. The per-PA model alone (no blend) lost (-16%). `blend.py evaluate` now attaches the swing-plane inputs like the live run.
