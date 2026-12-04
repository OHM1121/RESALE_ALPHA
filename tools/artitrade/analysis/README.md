# ARTITRADE ledger-analysis toolkit (study of 2026-11-30, owner rule R21)

Scripts that produced `docs/artitrade/research/STRATEGY_TUNING_20261130.md`. Reuse them on a NEW export instead of rewriting the analysis; compare with `docs/artitrade/research/FINDINGS_INDEX.md`; read `ANALYSIS_PLAYBOOK.md` first.

## Setup (any session)
```
export ARTITRADE_LEDGER_ROOT=<folder where the export ZIP parts were unzipped>   # contains coin/ stock/ ... (default /tmp/artitrade_ledger/)
export ARTITRADE_ANALYSIS_WORK=<scratch folder outside the repository>           # candles / caches are written here (never commit them)
mkdir -p $ARTITRADE_ANALYSIS_WORK/{candles,days,d200,pre,post,basket}
python3 -I tools/artitrade/analysis/<script>.py        # run from anywhere; scripts chdir to the work folder
```
* The export is opened read-only (`mode=ro&immutable=1`). A damaged `POST_EXIT_HIGH_V053.sqlite3` header: `post_exit_store_v092.repair_header` (app source) first.
* Candles come from the **public Upbit API** (needs outbound HTTPS; read `/root/.ccr/README.md` if the proxy refuses). Fetch scripts skip files already present, so rerunning is cheap. Stock candles are inside the export (`bars`, `venue_minute_bars`).
* `load.py` is the shared loader (not run directly): `coin_ledger()`, `trend_positions()`, stock readers, `q(db, sql)`, `ts()`. Constants: fee 0.05 % coin, 0.215 % stock sell cost.

## Order and what each script reproduces
| Step | Script | Needs | Reproduces (STRATEGY_TUNING section / FINDINGS_INDEX id) |
|---|---|---|---|
| 1 fetch | `fetch.py` | export | 1-minute candles of every coin position window → `candles/` (used by sim, sim2, xstop, msexit) |
| 1 fetch | `fetchday.py`, `fetchd200.py` | export | daily candles (ATR10, 30-day swing, MA20/60/120) → `days/`, `d200/` |
| 1 fetch | `fetchpre.py` | export | 1m / 1h candles before each entry + BTC 1h → `pre/` (pattern before the buy: coinpat, coinstat) |
| 1 fetch | `fetchpost.py` | export | candles after every score-minus-10 exit → `post/` (C8) |
| 1 fetch | `fetchbasket.py` | score history | 60-minute candles of a coin basket for the strategy-agnostic ±30 rule → `basket/` (C12) |
| 2 stock | `stk.py` | export | stock AT losses / winners / return-to-entry exits (S1, S2) |
| 2 stock | `entryq.py` | export | entry quality: minutes to return to entry, bounce in ticks (S1, S9) |
| 2 stock | `sim3.py` | export + stock minute bars | 1-minute replay of the stock AT exit policy; options: grace, arm level, delete rule, no-bounce −1 % stop (S3, S4) — reproduces 29/34 positions within 0.3 %p |
| 2 stock | `ddset.py`, `posfeat.py` | export | ATR10 ≥ 10 % vs −10 % drawdown, entry features (S5, S6) |
| 3 coin | `sim.py`, `sim2.py` | `candles/` | coin MA 5m target / stop / hold-time overlay grid with bootstrap interval (C1, C2) |
| 3 coin | `coinatr.py`, `coinpat.py`, `coinstat.py` | `days/`, `pre/` | ATR10 effect, pre-entry pattern of target-hit vs stop-out trades, filter tests with chronological halves (C3, C4, C15) |
| 3 coin | `xstop.py` | `candles/` | extra-stop overlays for reference 5m / MA 30·60 / MarketTrend (C5–C7) |
| 4 score | `mscore2.py` | export | score at entry vs outcome by strategy (C9, C10) |
| 4 score | `msexit.py` | export, `candles/`, `post/` | market-score exit, score-relative exits (±10..40 from entry), time-exit control (C2, C4, C8, C11) |
| 4 score | `regime.py` | export, `d200/` | market long-term trend × score sign × outcome; sizing rule effect (C9, C10, C13) |
| 5 other | `rr.py` | export | planned reward / risk vs realised result (C13) |
| 5 other | `fib.py`, `fibsim.py` | `days/`, `d200/` | Fibonacci depth vs result; next-level target simulation (C14) |
| 5 other | `fibint.py`, `fibint2.py`, `fibstock.py` | `fib.pkl`, `candles/` | Fibonacci buy / sell points combined with the strategies vs plain limit / fixed-target controls (C17) |
| 6 patterns | `lossmine.py` | `coinpat.pkl`, `posfeat.pkl` | pre-entry patterns with a high loss rate per strategy, with chronological halves and a multiple-testing warning (C18) |
| 7 limits | `limitplan.py` | `ms4.pkl`, `coinpat.pkl`, `posfeat.pkl` | cut of the buy limit by situation with exposure effect vs selection effect (C19) |
| 8 periods | `mtperiod.py` | `coinpat.pkl` | coin MarketTrend win rate by period and by ATR10 group, mix-expected win rate (C20) |
| 9 timing | `coinhour.py` | `coinpat.pkl`, `pre/btc_h1.json` | buy hour (KST, 4 h buckets) and BTC context (24 h / 4 h change, RSI14 <= 30 then re-rise, RSI14 >= 70) per coin strategy with permutation p and chronological halves (C21) |

## Known limits (do not "fix" by trusting them)
* `sim*.py` / `xstop.py` use 1-minute bars: ties inside a minute are resolved stop-first, and the staged trailing exit of the live engine is NOT reproducible from bars (failed attempt: +0.5k..20k simulated vs +38k actual). Use them for relative comparisons of a stop / target / time rule only.
* Scripts are research code written for the 2026-11-30 window (coin 11-10..11-30, stock 11-23..11-30). Dates and a few symbol lists are hard-coded in places; read the top of the script, adapt, and record the adaptation in your dated research section.
* Never write ledgers, tokens or raw device logs into this repository; put only aggregated numbers into the research markdown.
