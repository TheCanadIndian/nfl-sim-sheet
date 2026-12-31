# Sim Sheet — working on this repo

Sports projection site: https://thecanadindian.github.io/nfl-sim-sheet/ (NFL, NHL, NBA, MLB).
This repo is **public** and GitHub Pages serves its root, so anything committed here (this file and wiki/ included) is world-readable.

## Where things are written down (2026-12-31)

This file holds only what every session needs. Everything else -- each tested rule and its numbers, every study,
page feature and what failed -- is in **wiki/**, moved there word for word from this file on 2026-12-31 (378 KB -> ~20 KB).
- **Before changing a topic, open its page** (list at the end). Before editing a function, file, constant or rule, search
  for its name: `grep -rn "name" wiki/` -- most code names appear in an entry that says why they are the way they are.
- **After a change, record it in the wiki, not here:** extend the topic's entry, or add a dated bullet at the end of its
  page in the same style (bold title with the date and the owner's words, files / functions, numbers, what shipped); add
  `## [YYYY-MM-DD] page | what changed` to wiki/log.md and the entry's line to wiki/index.md; run `python wiki/lint.py`.
  A new rule that every session must follow also gets a line here.
- **wiki/forward-tests.md** lists every open forward test with its pass mark and due date; update it when one starts or ends.

## Two places to work

| | Main PC (`D:\football`) | Any other device (this repo, e.g. claude.ai/code or a clone) |
|---|---|---|
| Code | `D:\football\*.py` is the source of truth | `engine/` holds the same code |
| Databases | `nfl.db`, `mlb/mlb.db`, `nba/nba.db`, hockey data | **not in the repo**; the cloud runs keep them in the Actions cache (seed: release `data-seed`) |
| Keys | `D:\football\private\*.txt` | none; the cloud uses GitHub secrets |
| Private tools | `private/` (trackers, Windows scheduled task) | not available |
| Publishing | `python sync_engine.py push`, then run workflows | commit + push `engine/`, then run workflows |
| Branches (2026-11-11) | `main` = code + workflows + docs + the research tape (markets/*.json except hist_*, engine/parlays/**, paper/), with history; `live` = pages + engine state, ONE commit replaced on every publish | the same; never commit pages / state to `main` |

The cloud (GitHub Actions) does all scheduled work. From another device you can still change code and rebuild the site.

### From another device
1. Edit code in `engine/` (same layout as `D:\football`). Don't hand-edit the generated pages (`*/index.html`, `nhl/2026-*.html`, etc.); `engine/site.py` rebuilds them.
2. Test what you can without the databases (syntax, small pure functions). Heavy runs (projections, backtests) belong in the cloud or on the PC.
3. `git pull --rebase` first, since the cloud commits every few minutes. Then commit and push.
4. Run the affected workflow: `gh workflow run nfl.yml` (or `nhl.yml`, `nba.yml`, `mlb.yml`, `markets.yml`). Watch it: `gh run list -L 3`, `gh run watch <id>`.
5. Check the live page (cache-bust: `?x=123`). Pages deploy via `deploy.yml` about a minute after a push.

### Back on the PC afterwards
Run `python sync_engine.py code` to copy code edited in the repo down to `D:\football` before editing there. `push` also refuses to overwrite a repo file committed more recently than the PC copy was last edited, and copies that file down instead.

### On the PC
- `python sync_engine.py pull` gets the cloud's state: frozen projections, grades, learned settings, `markets/*.json`.
- `python sync_engine.py push` sends code + state and commits ("Engine: sync code from PC"). If git is behind: `cd site && git pull --rebase && git push`.
- Python venv: `D:\football\football\Scripts\python.exe`. Shell is Windows (PowerShell + Git Bash).
- Edge team (2026-11-16, PC only, not in this repo): `/team` cycle = a zero-token digest (research/team/digest.py: rechecks due, Profit rules that pass or hold up, shadow tests ahead, traits holding up, unread results) -> one `researcher` (sonnet) study -> `skeptic` (opus) only if it passes -> a proposal for the owner; Fable only for a really promising result and with the owner's yes (owner: 'i do not want to pay for fable usage unless it is really promising'). The agents are set to skip CLAUDE.md (`omitClaudeMd`) and read research/team/PLAYBOOK.md, with a guard hook -- verified 2026-11-16 by the skill's first-run probe (no CLAUDE.md in context, git and a CLAUDE.md read blocked, ~9.8k tokens); every hypothesis goes in research/team/ledger.csv.

## Branches and publishing (the rules; full text in wiki/pipeline.md)
- `main` = code, workflows, docs, this file, wiki/ and the research tape (markets/*.json except hist_* and `LIVE_JSON`,
  engine/parlays/**, paper/), with history. `live` = pages + engine state, ONE parentless commit replaced on every
  publish. Never commit pages or state to `main`.
- Every publisher (the workflows, the PC sync, the failover) goes through `engine/publish.py`: `start` lays `live` over a
  `main` checkout, `commit` splits the run's files between the two, `classify` checks the split. A new top-level folder
  or a new kind of state file must be classified in `is_main` / `LIVE_JSON` before it is first published.
- One writer per state file: a file changed by two concurrent publishers is last-writer-wins (the Nov 12 profit-log race).
- A main path never comes from `live`: `start` skips any that `live` still holds and `commit` drops them from `live`
  (2026-12-31: stale wiki/ copies on `live` were undoing main's wiki edits on every run).
- `LIVE_BRANCH` is `live` on main and `live-test` on other refs; deploys fire only from main.

## Pipeline in brief (full text in wiki/pipeline.md)
- A Cloudflare Worker (`sim-sheet-cron`, Eastern time) starts the workflows; all also run by hand (`workflow_dispatch`).
  `nightly.yml` settles yesterday at 2 AM New York. The sport workflows (`nfl.yml`, `nhl.yml`, `nba.yml`, `mlb.yml`) share
  `.github/actions/run-sport`; `markets.yml` runs about every 15 min; `deploy.yml` publishes Pages.
- A green run can hide a crashed step: read the log for `Traceback` / `CRITICAL` (run.py records crashed page and
  results steps and turns the run red at the end).
- Builders: NFL `report.py` (also the shared CSS), NHL `hockey/project.py`, MLB `mlb/page.py`, NBA `nba/`. Market data
  reaches the current-slate pages through `mkt.js`; `site.py` copies `mkt.js` and `slip.js` to the root.
- Every Kalshi Profit rule is priced at what a $10 order really fills at (`fill10` / `kfill`); the pages, screener and
  cards still show the ask.
- The paper account (Claude's $250 parlay bankroll, a cloud routine twice a day): engine/paper.py and paper/README.md;
  `paper.py record` enforces its rules (overs on player props only). Details: the 'Paper account' bullet in wiki/pipeline.md.

## Hard rules
- **Keys:** never in code, commits or pages. Secrets: `SHARPAPI_KEY`, `ODDS_API_KEY`, `UNABATED_API_KEY`. PC copies live in `private/` (never commit `private/`).
- **Unabated (free tier):** every published Gambly link must end `?utm_campaign=thecanadindian`. `books.py` and `sharp.py` refuse to publish otherwise.
- **SharpAPI:** publish only our own inference (Value tags), never its odds or book names.
- **Never automate clicks** on affiliate or bet links.
- **The Odds API:** paid plan, 100,000 credits a month (`books.PLAN`), reset on the 1st at 00:00 UTC; `books.budget_ok` paces each day to its share of what's left and `books.tight` falls back to the slower pace once 75% of a day's allowance is spent, so the pulls nearest each game are never the ones cut. A new pull or a faster pace needs a credit estimate and the owner's OK first. Schedules, per-market pace and the budget history: wiki/pipeline.md.
- **UX first:** every site change is checked on phone (~500 px) and desktop before shipping. Prefer clean chips over text clutter.
- **Page scripts live in .js files (2026-10-23):** NFL `nfl_page.js`, NHL `hockey/page.js`, NBA `nba/page.js` (plus `mkt.js`, `slip.js`, `screener.js`); each builder pastes its script into the page at build (`__JS__` in the template), so dated / weekly pages stay self-contained. Edit the .js file, not the Python template. The run-sport action `node --check`s every page script before each run (a syntax error turns the run red). Scripts still inside Python strings (parlays.py hub / Parlays pages, site.py, profit.py, mlb/page.py): a straight apostrophe inside a JS string there breaks the page; use ’ in display text.

## Owner's context
- Bets at **Novig, Kalshi, Hard Rock**: the default "my books" on every page (`mkt.js OWNER`) until a device saves its own choice (`localStorage simbooks-v1`). Mostly overs, small edges, parlays. Wants fewer long droughts.
- **Prices:** Unabated is primary, with partner links. The Odds API fills in books Unabated lacks (Hard Rock, Pinnacle, …). Pinnacle is a reference only: never shown as a "best price".
- **Pinnacle de-vig:** multiplicative for two-way lines, power for one-way. Alt and mismatched lines are carried over with our distribution's shape (shown with ≈). Comparisons span **all** books, with the owner's books highlighted.

## The bar for changes
- **Tested rules:** don't loosen a rule that was tested without a new test; its test is in its wiki entry.
- **Model-fix protocol (owner 2026-11-11):** propose the change, get the owner's OK, test it on data its fit never saw,
  then ship it and record it.
- **Unproven means labelled:** new rules, tags and cards are 'experimental' / 'display only' until a forward record with
  a pass mark set in advance says otherwise (wiki/forward-tests.md). 'Proven' on the Profit page also needs
  Benjamini-Hochberg q < .10 over every rule with 30+ bets, with day-clustered errors.
- **No raw-model edges:** every edge is market-anchored -- chance = `WPIN` x ours + the rest the sharp consensus at that
  line (leave-one-out for the book bet), else 50/50 with the exchange mid; never our number alone.
- **Studies** headline Kalshi returns at the ask with no fee, fee-in as the second number; pass / fail is hit vs the mid
  (research/team/PLAYBOOK.md rule 5). The site prices Kalshi with the 7% fee.
- **A new NFL edge (2026-11-12) needs all six:** (1) found on one stretch of data and judged once on a later stretch it
  never touched; (2) stronger than the same search run on outcomes with no edge in them (shuffled results / outcomes
  drawn from the fair price); (3) checked as a whole theme, not just the slice; (4) Kalshi from 2026 data only; (5) every
  feature known before kickoff (no latest-file look-ahead); (6) then a forward record with a pass mark set in advance.
  Nothing NFL goes on a card or a bet rule without all six.

## Keep these in step
The same logic lives in more than one file in each case below; change one without the others and a page or a record
goes wrong without any error. Search the wiki for the name before editing.
- The screener's fair branches (screener.js `build`) and `MKT.scrChance` (mkt.js), which both Odds buckets tabs use.
- The Kalshi mix criteria: research/fwd_mixes.py `kcrit`, nba/page.js `kCrit`, screener.js `scKCrit`.
- The NBA bucket list cells: nba/page.js `BKT` and screener.js `SC_BKT`.
- The multi-book fair: mkt.js `MKT.multiFair` and profit.py `multi_fair`.
- The no-Pinnacle NHL goal edge: mkt.js `noPinGoal` and profit.py tags src f4 / fx; the four-book fair `f4O` and sharp.py
  `four_book`.
- The weights: `WPIN` in mkt.js, sharp.py and profit.py; `CONS_W` in sharp.py, mkt.js and screener.js.
- The leg rule: parlays.py `LEG_Q` / `LEG_BAN` / `leg_ok` and mkt.js `MKT.legOk`.
- The NBA threes rule's pick: profit.py `nba_ladder_rows`, screener.js `THR` / `thrAt` and the Threes board; the 15%+ K
  pick: nba/page.js `k15Picks` = the Profit row 'NBA study pick'.
- Kalshi rung heights: mkt.js `rungH`, screener.js `scRh`, profit.py `rung_heights`.
- The `HEAT` map-colour block, the same in hockey/page.js, nba/page.js and nfl_page.js.
- The projected box scores: boxgrade.py's Python ports of `boxTable` (nba/page.js) and `boxPanel` (nfl_page.js).
- NBA page class names must differ by more than case: the page renders in quirks mode, where class names ignore case.

## Wiki pages
- wiki/index.md -- one line per entry (first date, name, the code names it mentions): start here
- wiki/log.md -- one line per change, newest last
- wiki/forward-tests.md -- every open forward test: rule, pass mark, due date, where the result lands
- wiki/pipeline.md -- branches and publish.py, workflows and schedules, the Odds API pull schedule, outages, failover, deploys, data fixes
- wiki/pricing.md -- WPIN, the sharp consensus, no raw-model edges, Kalshi liquidity, off-market, LC and Value tags, line moves, knees, openers
- wiki/profit-page.md -- what the Profit page counts, verdicts, Breakdowns, calibration and droughts, tags under bets, home Best bets
- wiki/screener.md -- the screener, Quick filters, presets, study picks, the NBA shortlist, estimated fairs, watchlist and odds charts
- wiki/parlays-cards.md -- Today's card and locks, the leg rule and reuse cap, the hub, NFL longshot cards, each book pays, round robins, GamblyBot
- wiki/parlays-builders.md -- learning, confluence, sharp move, sweet-spot and study-pick parlays, the plus-money slate, parlay studies
- wiki/nba-projections.md -- minutes, lineups, p_play, steps / threes models, defense vs archetype, game-state draws, DD / TD, first basket
- wiki/nba-ladders.md -- ladder edges, 15%+ K picks, the threes and rebounds rules, ladders vs moves and books, rung heights
- wiki/nba-pages.md -- Odds buckets (both sports' presets), Matchups, D rating, shot maps, 4+ threes page, projections PDF, box scores
- wiki/nba-studies.md -- over criteria and the Kalshi mixes, DvP, defensive personnel, play-by-play factors, player trends
- wiki/nfl-projections.md -- rosters and the starting QB, the bias fix, RB targets, next man up, players out
- wiki/nfl-pages-and-bets.md -- props rule, ladder candidates, gap 8+, Odds buckets, field map, Matchups, Touchdowns tab, injury watch
- wiki/nhl.md -- goal model and rechecks, shots rule, first goal, 2+ goals, droughts / due / luck, All players filters
- wiki/mlb.md -- the home-run blend and the HR Value rule
- wiki/studies-markets.md -- books studies, line movement, high-odds trading ideas, bet timing
- wiki/studies-audits.md -- edge hunt, quant audit, edge audits 1-4, projection audits, correlation audit, time of day
- wiki/site-ux.md -- page checks, phone fixes, the design critique fixes, map colours
- wiki/rejected.md -- ideas tested and not used
