# Sim Sheet wiki: index

One line per entry: first date, name, and the code names it mentions first (search keys). Open the page, then search it for the name. Pages are listed in CLAUDE.md too. Search everything: `grep -rn "<name>" wiki/`.

- [Forward tests](forward-tests.md): every open forward test, its pass mark and verdict date.
- [Change log](log.md): one line per change, newest last.

## [Pipeline and operations](pipeline.md)

Branches and publish.py, the workflows and their schedules, the Odds API budget and pull schedule, outages and the PC failover, deploys, silent failures, data fixes.

- 2026-10-21 · **NHL data fixes** · `fetch.parse_pbp` `eventOwnerTeamId` `fetch.fix_blocked` `fixes` `usage.py`
- 2026-10-23 · **Silent page-build failures** · `run.py` `sh(check=False)` `project.shot_maps` `Traceback` `CRITICAL`
- 2026-10-23 · **NBA schedule = NHL's** · `nba/should_run.py`
- 2026-11-11 · **GitHub Actions outage safeguards**
- 2026-12-29 · **NHL ice time after the stats-API change** · `toi_from_shifts`
- 2026-12-31 · **Live never carries main paths** · `publish.start` `publish_live` `is_main`
- 2026-12-31 · **Per-book update times from The Odds API** · `sharp._upd` `upd` `last_update`

## [Pricing, fairs and tags](pricing.md)

How a chance is priced: WPIN and the sharp consensus, no raw-model edges, Kalshi liquidity, off-market prices, LC and Value tags, line-move signals, ladder knees, opening lines, the Sportsbooks view.

- 2026-10-18 · **No raw-model edges** · `pq` `tagParlays`
- 2026-10-18 · **Experimental (book-weighted fair) tab removed** · `profit.py wfair` `markets/profit_wfair.json`
- 2026-10-18 · **Weight on our number vs Pinnacle** · `WPIN` `sharp.apply_consensus` `e.pin.parts` `mkt.js sharpO`
- 2026-10-18 · **Sportsbooks view** · `OV.view='cards'` `OV.ref` `pin.pn` `pin_p` `research/alt_audit.py`
- 2026-10-21 · **Why chips (2026-10-21, report.py `whyNFL`, nba/page.py `whyNBA`; mkt.js `offFlag`, `tagStats`)** · `whyNFL` `whyNBA` `offFlag` `tagStats` `roleOf`
- 2026-10-21 · **Off-market prices** · `off_market` `#off` `offView` `offApply` `S.offm`
- 2026-10-21 · **LC tags (2026-10-21, sharp.py `lc_tags` -> flags_<sport>.json "lc"; mkt.js `lcFlag`, blue chip besid** · `lc_tags` `lcFlag`
- 2026-10-21 · **Liquidity consensus** · `by` `bn`
- 2026-10-21 · **Kalshi liquidity rule** · `pq` `by`
- 2026-10-23 · **Pinnacle / consensus line-move signals** · `sharp.pin_moves` `pin` `line` `price` `both`
- 2026-10-24 · **Ladder knees** · `sharp.ladder_knees` `pin_moves` `KNEE_RATIO` `KNEE_DROP` `KNEE_Q`
- 2026-10-26 · **Opening lines + early CLV** · `sharp.wanted(..., open_h)`
- 2026-12-31 · **Hard Rock's main NBA prices no longer overwritten by the alt ladder** · `sharp.oa_nba` `alt_new` `NBA_ALT_CACHE`

## [Profit page](profit-page.md)

What the Profit page counts and how: Eastern dates, verdicts, Breakdowns (odds, NBA archetypes, NFL roles, winning ranges, threes, calibration, droughts), tags under each bet, the home Best bets list, What winners share.

- 2026-10-21 · **Profit page = what the owner plays**
- 2026-10-21 · **Profit page "what actually worked"** · `feed_data`
- 2026-10-23 · **Profit page 'Results by claimed edge'** · `edge_bands` `edgeTable`
- 2026-10-24 · **Profit page days are Eastern dates** · `_et_day` `start[:10]`
- 2026-11-05 · **Profit page 'Results by odds'** · `ODDS_BANDS` `odds` `oddsTable` `odds_arch` `archOdds`
- 2026-11-06 · **Skill vs market column** · `_skill` `skc` `vs` `_kmid` `vs the mid`
- 2026-11-08 · **NFL straights by role** · `role_map_nfl` `profit.py roles` `odds_role` `archOdds(FE.odds_role, true)`
- 2026-11-09 · **What winners share** · `traits.py` `__WINNERS__` `traits.body()` `ptab`
- 2026-11-14 · **NBA threes section** · `threes_data` `thrSec` `hold`
- 2026-11-25 · **Every tag under each bet** · `feed_data` `tag_short` `TAG_SHORT` `_prop_lab` `tgRow`
- 2026-11-30 · **Home page Best bets** · `best_bets` `home` `BB_CSS` `BB_MIN_N` `BB_MIN_ROI`
- 2026-12-03 · **Winning odds ranges + PDF** · `winSec` `winRows` `winPdf`
- 2026-12-19 · **Calibration chart, drought replay, one per player** · `calib_data` `_cal_one` `calSec` `calChart` `calRead`

## [Screener and watchlist](screener.md)

The odds screener: coverage, context chips, Quick filters, saved presets, study picks, the NBA shortlist, path / ladder rows, estimated fairs; the watchlist and odds charts.

- 2026-10-22 · **Odds screener** · `screener.js` `write_screener` `pin`
- 2026-10-25 · **Screener coverage** · `S.v3` `sharp.nfl_alt_pull` `nfl_alt_merge`
- 2026-10-26 · **Watchlist + odds charts** · `watch.js` `inject` `write_page` `WATCH.btn(item)` `WATCH.chartBtn(item)`
- 2026-10-26 · **Path legs in the screener** · `pathLegs` `nbaPathLegs` `MKT.regPath` `pathWhy` `S.path`
- 2026-10-27 · **Saved screener filters** · `PRE`
- 2026-11-01 · **Screener ladders + parlay building** · `regL` `MKT.regLad` `S.lad` `S.ladc` `.sc-cmp`
- 2026-11-01 · **Estimated fairs on the screener** · `estFair`
- 2026-11-02 · **Screener sort by gap**
- 2026-11-02 · **Quick filters** · `QP`
- 2026-11-23 · **NBA shortlist + mobile PDF** · `S.sl` `slView` `slText` `scMuSl` `lsShort`

## [Parlay cards](parlays-cards.md)

Today's card and its locks, the one leg rule and the reuse cap, the Parlays hub, the NFL path / ladder / primetime longshots, each book's multiplier, round robins, GamblyBot links, leg studies.

- 2026-10-19 · **Today's card** · `parlays.pick_card` `card_final_at` `pick_lock`
- 2026-10-19 · **Ladder longshots** · `ladderLongshots` `rungOk`
- 2026-10-19 · **Primetime ladders** · `primetimeLadders`
- 2026-10-19 · **Path longshots** · `pathLongshots` `pathLegs` `scriptMarket` `roleOf` `sc`
- 2026-10-20 · **Parlays hub (2026-10-20, `/parlays.html`, parlays.py `write_hub` in the page step; nav link "Parlays** · `/parlays.html` `write_hub` `multi_parlays` `freeze_multi` `sport`
- 2026-10-26 · **GamblyBot button** · `.dcp` `.hp` `td.add` `&utm_campaign=thecanadindian` `gamblyLink`
- 2026-10-30 · **Each book's multiplier** · `leg_quotes` `book_mults`
- 2026-11-03 · **Today's card churn + hit rate replay**
- 2026-11-04 · **Leg-level walk-forward**
- 2026-11-11 · **Parlay builder audit + new methods**
- 2026-11-24 · **Round robins in My parlay** · `chanceOf`

## [Parlay builders](parlays-builders.md)

The builder cards (learning, confluence, sharp move, sweet-spot, study-pick parlays), the plus-money slate, and the parlay studies behind them.

- 2026-10-22 · **Learning parlay builder** · `builder.py` `MKT.cand` `regCand` `cands` `learnCandsNFL`
- 2026-10-25 · **Parlay record review + Confluence parlays**
- 2026-10-25 · **NBA sharp move parlays** · `moveknee_legs`
- 2026-10-27 · **Parlay reasoning study**
- 2026-10-27 · **Data methods on the same legs**
- 2026-11-07 · **Plus-money slate** · `slate.py` `ODDS`
- 2026-11-12 · **Study picks narrowed + Study-pick parlays** · `PROMO`

## [NBA projections](nba-projections.md)

The NBA model: minutes, lineups, p_play, role minutes, the steps / threes models, defense vs archetype, game-state draws, double / triple-doubles, first basket, teammate links, the possession sim.

- 2026-10-20 · **NBA defense vs archetype** · `nba/model.py USE_DVA` `nba/archetypes.json`
- 2026-10-21 · **NBA possession simulator, phase 1** · `nba/plays.py`
- 2026-10-21 · **NBA game state in the saved draws** · `nba/gamestate.py` `nba/corr_params.json` `nba/draws/<gid>.json`
- 2026-10-23 · **NBA starting lineups** · `nba/lineups.py` `lineups.nba_com`
- 2026-10-24 · **NBA p_play calibration** · `model.P_PLAY_CAL`
- 2026-10-27 · **NBA double-double / triple-double lines** · `sharp.oa_nba_ddtd`
- 2026-11-02 · **NBA threes rebuilt + Kalshi ladder test**
- 2026-11-03 · **NBA rebounds / assists step model + pts / reb / ast spread refit; NFL ladders vs Kalshi** · `python nba/steps.py fit` `model.USE_STEPS`
- 2026-11-04 · **NBA double-double / triple-double study** · `ddtd_hist` `ddtd_cal`
- 2026-11-06 · **NBA teammate links + first basket, tracked** · `assist_pairs` `pbp_first` `teamlink.write` `tl` `chips`
- 2026-11-17 · **NBA role minutes** · `USE_ROLE_MIN` `ROLE_MIN` `role_minutes` `team_minutes`
- 2026-11-30 · **Steals / blocks / turnovers step models**

## [NBA ladders](nba-ladders.md)

Ladder edges, 15%+ K picks, the threes and rebounds rules, ladders vs consensus moves and other books, rung heights and averages, the ladder studies.

- 2026-10-18 · **NBA (untested, tracked on /profit.html)** · `sharp.oa_nba`
- 2026-10-23 · **NBA ladder edges vs Hard Rock / Novig** · `booksAt` `bk` `sharp.oa_nba_alt`
- 2026-11-01 · **NBA ladder edge by gap**
- 2026-11-02 · **NBA ladders x consensus moves** · `nba_ladder_move_rows` `EDGE_CATS`
- 2026-11-03 · **NBA ladders with several books**
- 2026-11-04 · **NBA ladder factors, forward test**
- 2026-11-16 · **NBA ladder / threes tiers**
- 2026-11-16 · **NBA ladder audit + trade flow** · `vol`
- 2026-11-19 · **15%+ K picks on Ladder edges** · `k15Picks`
- 2026-11-20 · **Player averages on ladder rungs** · `ladAvg` `.lru .lavg b` `stat_avgs` `av` `_season_avgs`
- 2026-11-26 · **Rungs above 50/50 label** · `rungH` `rungTag` `MKT.rungH` `.rhc` `scRh`
- 2026-11-30 · **Threes check + the threes rule for the other stats**
- 2026-11-30 · **Matchups vs bet selection + 15%+ K on neutral cells** · `MUK` `TAG_SHORT`

## [NBA pages](nba-pages.md)

NBA page features: Odds buckets (and the presets on both sports' tabs), Matchups, the D rating, shot maps, the 4+ threes page, 3PA rising, the projections PDF, projected box scores (NBA and NFL), 3PA / REB% / AST%.

- 2026-10-23 · **NBA 3PA + REB% / AST%** · `nba/opps.py` `opps_v2` `chance_stats` `; page.js`
- 2026-10-24 · **Projected box scores** · `boxTable` `bx` `pp` `sh` `boxPanel`
- 2026-11-14 · **NBA defense rating**
- 2026-11-21 · **NBA Matchups tab** · `board` `mu`
- 2026-11-23 · **NBA shot maps** · `shots` `shots_done` `off` `dfn`
- 2026-12-10 · **NBA Odds buckets tab** · `bucketsView` `obkRows` `obkLines` `obkPlayer` `.obk*`
- 2026-12-14 · **NBA 4+ threes nights page** · `LIVE_JSON` `VERSION` `write`
- 2026-12-16 · **Projections PDF, every team** · `projPdf` `ppAsc` `ppTxt` `ppDv` `ppFill`
- 2026-12-16 · **3PA rising on the NBA Player board** · `three_trend` `t3` `t3Board` `T3` `.t3*`
- 2026-12-19 · **Best tested presets on both Odds buckets tabs** · `OBK_P` `obkPOn` `OBK_DEF` `NOB_P` `nobPOn`

## [NBA studies](nba-studies.md)

NBA studies and the Kalshi mixes: over criteria, DvP vs results, defensive personnel, play-by-play factors, player trends, low-scoring games, the double / triple-double filter.

- 2026-10-27 · **NBA player trends vs the market**
- 2026-11-06 · **NBA play-by-play factors** · `python nba/plays.py`
- 2026-11-06 · **NBA defensive personnel**
- 2026-11-06 · **Low-scoring NBA games and rebounds**
- 2026-11-11 · **NBA over criteria, books + Kalshi**
- 2026-11-14 · **NBA DvP vs over results** · `mx`
- 2026-11-30 · **NBA double / triple-doubles filter** · `S.ddt` `S.ddb` `S.ddh` `DDB` `DDR`

## [NFL projections](nfl-projections.md)

The NFL sim: rosters and the starting QB, the season bias fix, RB targets, next man up and players out, the drive-sim decision.

- 2026-10-18 · **NFL RB target split** · `project.rb_targets`
- 2026-10-18 · **NFL season-to-date bias fix** · `project.season_bias` `apply_bias` `_bias.json`
- 2026-10-21 · **NFL drive-level sim: not built**
- 2026-11-16 · **Players out: who gets the new opportunity**
- 2026-11-16 · **NFL rosters** · `project.espn_rosters`

## [NFL pages and bets](nfl-pages-and-bets.md)

NFL props and ladder candidates, the bar for new NFL edges, gap 8+, Odds buckets, the field map, Matchups, the Touchdowns tab, game script, the injury watch and news trigger, role chips.

- undated · **NFL props**
- 2026-10-18 · **NFL Game script tab** · `scriptPanel` `altLadder` `nfl/draws/<gid>.json`
- 2026-10-19 · **Game script check** · `scriptCheck` `scriptMarket`
- 2026-10-21 · **NFL role chips + matchup lines** · `roleOf2` `mxNFL`
- 2026-11-01 · **NFL Touchdowns tab = red-zone usage table** · `mktTags` `tdBoard` `redzone_teams`
- 2026-11-01 · **NFL ladder candidates = the NBA ladder edges layout** · `ladderCard` `ladByGame` `booksAt`
- 2026-11-02 · **NFL ladder candidates x Pinnacle moves**
- 2026-11-12 · **NFL from scratch + the bar for new NFL edges**
- 2026-11-16 · **Emmett Johnson / Kenneth Walker, the worked example**
- 2026-11-17 · **NFL ladder candidates**
- 2026-11-23 · **NFL Field map** · `LIVE_JSON` `nfmPanel` `nfBlock` `nfSvg` `nfRunSvg`
- 2026-11-23 · **NFL Matchups tab** · `renderMatchups` `nfhTeam` `nfhDefRow` `tab-mu` `.nfh-*`
- 2026-12-13 · **NFL Odds buckets tab** · `renderBuckets` `nobRows` `nobLines` `nobPlayer` `.obk*`
- 2026-12-31 · **NFL ladder candidates graded on pre-game ranks** · `profit._soft` `archive.py`

## [NHL](nhl.md)

The goal model and its rechecks, book weights, the shots rule, first goal, 2+ goals, droughts / due / goal luck, All players filters, likeliest-scorer parlays, the game-state sim.

- 2026-10-21 · **NHL game-state sim, phase 2** · `hockey/shiftsim.py` `shiftsim_params.json` `lam` `sog`
- 2026-10-27 · **NHL / NFL player trends vs the market**
- 2026-10-31 · **NHL anytime-goal book weights** · `four_book` `f4` `F4_SHIFT`
- 2026-10-31 · **NHL finished games hidden** · `OVER` `DONE` `fin`
- 2026-10-31 · **NHL Likeliest-scorer parlays** · `likelyCard`
- 2026-11-02 · **NHL goal luck**
- 2026-11-05 · **NHL tracked-criteria filter** · `CRIT` `bcrit` `sigN` `multiOk` `SIG_SAME`
- 2026-11-06 · **NHL first goal scorer: FanDuel + Bovada above the market**
- 2026-11-06 · **NHL 2+ goals** · `sharp.fg_nhl` `G2_BOOKS`
- 2026-11-08 · **First scorer review + NHL first-goal model test** · `mdl`
- 2026-11-12 · **NHL first goal & 2+ goals at a glance** · `fgSec` `FGV` `.fgm` `FG_BANDS`
- 2026-11-12 · **NHL All players: first-goal / 2+ goals chips by version** · `fgTag` `g2Tag` `g2Of` `fg_records`
- 2026-11-21 · **First scorer / players-out audit + fixes**
- 2026-12-09 · **NHL shots rule**
- 2026-12-13 · **NHL anytime goal** · `gamesim.REG_SCALE` `project.DEMOTE` `hockey/sog_params.json`
- 2026-12-13 · **NHL goal-model recheck + 2+ goals review** · `USE_STYLE` `Frames._style` `sty`

## [MLB](mlb.md)

The home-run blend and the HR Value rule.

- undated · **MLB HR blend** · `mlb/blend.py` `blend.Avg`
- 2026-10-21 · **MLB HR Value rule re-test** · `blend.py evaluate`

## [Market studies](studies-markets.md)

Books studies, line movement, high-odds trading ideas, bet timing.

- 2026-11-09 · **Bet timing (2026-11-09, owner: 'look per pull and see if a certain time produces better results'; re**
- 2026-11-11 · **Books study (2026-11-11, owner: 'a thorough study on the books we have available and similarities or**
- 2026-11-16 · **Books round 2 + line movement round 2**
- 2026-11-16 · **High-odds trading ideas**
- 2026-12-31 · **In-game Kalshi NBA rungs and the live logger** · `nba_live_logger.py` `live_nba` `nba_ingame_reached.py`

## [Audits and cross-sport studies](studies-audits.md)

The edge hunt, the quant audit, edge audits rounds 1-4, projection audits and shadow tests, the same-game correlation audit, time of day, hidden factors, winner traits.

- 2026-10-25 · **Projection review + shadow tests**
- 2026-11-02 · **What winners have in common**
- 2026-11-06 · **Off-market tags x projected box score**
- 2026-11-06 · **Edge hunt (2026-11-06, owner: 'hunt for any edge we haven't tested... be exhaustive'; research/edge_**
- 2026-11-06 · **Hidden factors, alone and combined**
- 2026-11-11 · **Quant audit (2026-11-11, owner: 'pretend like you are a quant and run a full audit of my model'; res**
- 2026-11-11 · **Edge audit, round 1**
- 2026-11-11 · **Edge audit, round 2**
- 2026-11-11 · **Edge audit, round 3** · `pts_tail`
- 2026-11-11 · **Edge audit, round 4 -- loop closed** · `ladAnchor`
- 2026-11-11 · **Projection audit + improvement study**
- 2026-11-14 · **Time-of-day split**
- 2026-11-17 · **Projection accuracy push, the rest**
- 2026-11-19 · **Same-game prop correlation audit**

## [Site UX](site-ux.md)

Page checks, phone fixes, the design critique fixes, map colours.

- 2026-11-07 · **NBA Parlays tab on phones** · `.pstack` `.pempty`
- 2026-11-16 · **Phone tabs + NBA Ladders crash** · `.tabs` `chips(p, g)` `D.games.find(String(x.id) === String(g))` `outs[0].n` `chips`
- 2026-12-09 · **Map colours by intensity** · `smFill` `nsFill` `nsSpFill` `nfRGBA` `nfSpFill`
- 2026-12-30 · **Whole-site page check** · `.htabs` `inject` `<div class="wrap">` `<div class="wrap t4">` `<div class="wrap"><div class="t4">`

## [Rejected ideas](rejected.md)

Ideas tested and not used (Elo, line movement, MLB strikeouts, NFL archetypes, NHL signals, ...).

- 2026-11-05 · **Rejected**
