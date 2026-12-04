# ARTITRADE update plan 2026-12-03 (owner request: 14 improvements + 6 updates + the BERA price error, delivered as 4 APKs)

Baseline: 0.9.6 (owner phone still shows 0.9.5). Versions: 0.9.7, 0.9.8, 0.9.9, 0.10.0 (R1, `tools/artitrade/next_version.py`). Rule: every version has its own Issue, R14 plan, R19 / R20 records, signed APK, CI_VERIFIED, `device UNVERIFIED`.
Data limit: the newest export in the session is 2026-11-30 22:33 (error history) + the 11-30 13:18 ledger. Nothing from 12-01..12-03 (BERA 12-01, PJ전자 12-02/03). Items that need that data are fixed by code reading and marked INFERRED until the next export.

## How the work was split (by code area, so one version touches one layer)
| Version | Layer | Why together |
|---|---|---|
| 0.9.7 | engine / ledger / hub rows (Python), no screen redesign | Bugs that make a number WRONG before it reaches any screen: price valuation (BERA), crash cause, stock candidates that never become buys (MarketTrend, closing bet, supply-demand wait list + reasons). One regression run covers the strategy paths. |
| 0.9.8 | dashboard / aggregation / screen layout (Java + hub counts) | Every dashboard count (win rate, buy / sell numbers, line chart vs confirmed P&L) comes from the same hub performance blocks and the same Java views; fixing the numbers and compacting the layout in one pass avoids touching the views twice. |
| 0.9.9 | new integrated-tab features (calendar, analysis tab) | They need the corrected counts of 0.9.8 and share the realized-P&L-by-day query; the old AI-analysis tabs are removed in the same version (data kept). |
| 0.10.0 | coin reference-bar rule + BTC-follow record + research | A strategy change needs the analysis tab data fields; BTC follow / opposite / unrelated is a new ledger record that the analysis tab can then use; research items (5, 6, 7, 14) report on the data of all earlier versions. |

## Item -> version
| # | Item | Version |
|---|---|---|
| 0 | BERA valued at 138 while the live price is 117; slow price reflection | 0.9.7 |
| I1 | intermittent app exit | 0.9.7 (cause from the 11-30 error history) |
| I2 | stock MarketTrend fitting stock never bought (gap / overnight) | 0.9.7 |
| I3 | stock closing bet rarely buys: no match or defect | 0.9.7 |
| I12 | supply-demand wait list empty on D, bought on D+1; no buy / sell reason; other stock strategies | 0.9.7 |
| I8 | coin MA 5m win rate wrong on the dashboard | 0.9.8 |
| I9 | line chart "confirmed P&L" differs from the current confirmed P&L (all strategies, all frames) | 0.9.8 |
| I10 | coin MarketTrend frame dashboard shows 0 buys; buy / sell counts over- or under-counted (all strategies, all frames) | 0.9.8 |
| I11 | remove "P&L composition: confirmed vs held" (duplicate); one-screen duplicate audit, owner approves before deletion | 0.9.8 |
| I13 | compact, premium UI with motion; no duplicates; dashboards visible in one view | 0.9.8 (compaction + motion of the dashboard / strategy screens; holdings, wait and history excluded) |
| I4 | stock MarketTrend wait window in the card style, only real buy candidates | 0.9.8 |
| U1 | integrated tab: daily-profit calendar (day / month; integrated, stock, coin, strategy) | 0.9.9 |
| U2 | remove the AI-analysis tab / feature of stock and coin (keep the data) | 0.9.9 |
| U3 U4 | integrated "analysis" tab: per strategy hit probability by time, BTC trend, market-score band; losses >= 3 %; uses every ledger column, cheap | 0.9.9 |
| U5 | coin reference bar: drop the reference bar when BTC is overbought within +-1 bar | 0.10.0 |
| U6 | record BTC-follow / unrelated / opposite per coin, show next to the name | 0.10.0 |
| I5 I6 I7 | coin time-of-day, pre-buy common features, improvement points (research) | 0.10.0 (docs + tools, from the ledger available) |
| I14 | spread recording: load reasoning, in-app vs separate PC program, one API key on phone + PC | 0.10.0 (analysis + research tool under tools/) |

## Status (updated at every delivery)
| Version | Issue | State |
|---|---|---|
| 0.9.7 | #220 | delivered, CI_VERIFIED; items 0 (mark refresh), I1 / I2 / I3 evidence only, I12 diagnosed (scan coverage) not fixed |
| 0.9.8 | #221 | delivered, CI_VERIFIED; I8, I9, I10, I11 (named card), I4 done; I13 first pass only |
| 0.9.9 | #222 | delivered, CI_VERIFIED; U1, U2, U3/U4 (hour / weekday / frame; no market-score or BTC split yet) |
| 0.10.0 | #223 | delivered, CI_VERIFIED; U5 (assumed RSI(20) >= 70), U6, research I5-I7 (STRATEGY_TUNING 27, C21), I14 design (28) |

| 0.10.1 | #224 | owner decision 12-04: duplicate 1 (strategy page 확정/보유 bars) deleted, duplicate 2 (integrated ranking bars) kept |

See the Issue of each version. Items that could not be completed are listed in the owner message of that version, never silently dropped.
