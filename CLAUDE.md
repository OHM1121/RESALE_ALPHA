# Claude project instructions — ARTITRADE

**Read `AGENTS.md` completely before touching ARTITRADE Android or build code.** It is the same mandatory cross-AI root-cause contract for Claude and all other coding agents.

**Token saving (owner 2026-12-11, same quality, least usage): follow `docs/artitrade/TOKEN_SAVING.md` (cut long lines, read only needed ranges, bookkeeping via `tools/artitrade/add_release_entry.py`, no subagents unless asked).**

**R37 (every answer, owner 2026-12-13): before saying 'cannot / needs approval / next time' read `docs/artitrade/ANSWER_CHECKLIST.md` (R16 quiet-hour jobs after the close / weekends solve most 'cannot'; a replaced strategy - 마켓트렌드, 기준봉, 판단점수 - is never listed or built for; 마켓패닉 is ONE strategy, never 'pieces / sleeves'; names 스와핑(롱/숏/채움), 마켓패닉(롱/채움); times are real instants) (USER_STANDING_RULES R37).**

**R36 (every answer): do not ask the owner a question the standing rules already settle (a variant that lowers net profit is not applied, a replaced strategy is not used): decide, apply, state it in one line (USER_STANDING_RULES R36).**

**R35 (every coin strategy / paper engine): a resting limit order fills at its limit price with NO slippage (fee and the trade-through rule only); slippage only on market-type fills (USER_STANDING_RULES R35).**

**R34 (every research answer): report ONLY a result that beats the previous best value already given to the owner (show old vs new); otherwise answer one line `개선 사항 없음` and nothing else (USER_STANDING_RULES R34).**

**R33 (every research answer): report ONLY improved results (net won up, walk-forward guarded); if nothing improved say so in one line; worse variants stay in the research file, not in the chat (USER_STANDING_RULES R33).**

**R30 (every "why was it not bought" question / every waiting row): a plan that does nothing writes WHY into the plan and the row (no silent return); supply-demand buy-wait rows have 즉시매수 (one book inquiry, best ask vs condition, recorded ladder, paper only) - USER_STANDING_RULES R30.**

**R29 (every dashboard / card UI change, unasked): neighbouring blocks with different content must differ in shape, the more important content (result in won) is the larger, counts are a slim strip; dashboard lists come from `dashboardList()` only (no scrapped strategy, no coin short, stopped time frames hidden) (USER_STANDING_RULES R29).**

**R28 (every request to trade 스와핑 / 후보1·4·6 with REAL money, or to make its orders real): FIRST read `docs/artitrade/LIVE_TRADING_PRECONDITIONS.md` and answer with its checklist (resting orders for every signal cannot be held by a real account, up to 5 same-day entries since the 1.3.9 daily-limit lift, tick-size rounding, fill realism, API rate limits / market-order-disruption rules to confirm from the OFFICIAL docs, the Bybit short leg); real orders stay disabled until the owner decides every open item (USER_STANDING_RULES R28).**

**R27 (every 'find / bring a strategy' request): it means find one that performs BETTER THAN 스와핑 (baseline: plain pair of candidates 1 + 4, +100.3 % / 7 losing months / max fall 7.3 % on 2024-01 .. 2026-11); always show the 스와핑 baseline on the same window, seed, sizing, withdrawal and costs; a weaker result is 'nothing better found', not a found strategy; check a better-than-baseline result for bugs / look-ahead first (USER_STANDING_RULES R27).**

**R26 (every filter / risk-rule result): a filter is 'effective' ONLY if the loss it removes is larger than the profit it removes (net profit up); always show profit given up, loss avoided and the net change in won; a trade-off is not an effect (USER_STANDING_RULES R26).**

**R24 (every answer to the owner, unasked): every number carries its unit (원, %, 건, 일 ...), prices are written in full (62,886,000원, never 62.9M or a bare 61.9), simulation seeds are converted to won in the same answer (USER_STANDING_RULES R24).**

**R23 (every new strategy research / design, unasked): first read `docs/artitrade/research/CANDIDATES.md` and tell the owner at the start of that research which kept candidates (후보1 = short S1, 후보2 = short S2, dormant long config A) exist, their record and limits (USER_STANDING_RULES R23).**

**R21 (every effectiveness / ledger analysis, unasked, in every session): when the owner uploads a ledger / export and asks to analyse effectiveness, FIRST read `docs/artitrade/research/ANALYSIS_PLAYBOOK.md` and `docs/artitrade/research/FINDINGS_INDEX.md` (and skim `docs/artitrade/research/STRATEGY_TUNING_20261130.md`), reuse `tools/artitrade/analysis/`, say which earlier finding the new data confirms / contradicts / cannot test, and append the new result as a dated research section + update the index in the same commit (USER_STANDING_RULES R21).**

**R20 (every change, unasked): run `python3 tools/artitrade/impact_check.py --files <changed files>` before AND after; review every consumer it prints (curated dependents, SQL-table writers/readers, whole-folder walkers, importers); record a verdict per group in the version-issue entry (`files`, `data_touch`, `creates_files`, `impact_reviewed`); regenerate `docs/artitrade/DEPENDENCY_MAP_GENERATED.md`; the validator fails the build otherwise (USER_STANDING_RULES R20).**

**R19 (every task, unasked): first run `python3 tools/artitrade/recurrence_check.py <words>` (or `--node <NODE>`); answer with what went wrong before, how it was fixed, why it came back and the root fix for the whole family (never as if it were new); update `docs/artitrade/recurrence_families.json` with every delivery.** Always consult `docs/artitrade/DEPENDENCY_MAP.md`, `docs/artitrade/dependency_graph.json`, `docs/artitrade/version_issues.json`, and GitHub Issues (search `ARTITRADE`). Find the true upstream defect and propagate fixes through all impacted interfaces. Do not patch around user-visible symptoms. Version-specific Issue + dependency impact + regression evidence are required per change. Never claim physical-device or broker verification from CI, and never upload unsanitized device logs to this public repo.

Before changing a module read `docs/artitrade/VERSION_BEHAVIOR_HISTORY.md` (per-version errors, what is normal, recurring defect patterns; rule R17) and update it after every export analysis and delivery. Also read `docs/artitrade/USER_STANDING_RULES.md` (owner's standing rules, e.g. numeric-only version names, build and hand over the signed APK after each fix, update the feature-connection docs after each delivery, R14: before every update write your plan, its downsides and another plan, compare them and apply the more reasonable one, recorded in the Issue, R15: paper trading follows the real-trading process - no paper-only conservatism without a real reason, never code a real order could not use, R16: what does not need real time is done in the quiet hours between the NXT close and the next open). They apply to every APK build automatically.
