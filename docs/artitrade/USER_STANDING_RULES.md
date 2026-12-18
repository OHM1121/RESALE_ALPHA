# ARTITRADE — User standing rules (apply to EVERY change and EVERY APK build)

These are explicit, standing instructions from the project owner. They are
read together with `AGENTS.md` (engineering contract) and
`USER_ACTIVE_POLICY.md` (trading rules by date). **Any coding agent or human
must apply them automatically; they are not optional and need not be repeated
by the owner.** When the owner gives a new standing rule, append it here the
same day with its date, keep the older text, and make the next build obey it.
`tools/artitrade/validate_governance.py` fails the build if this file or its
rule headings disappear.

## R1 — Version identifiers are numeric only (since 2026-11-19, restated 2026-11-20)
- Android `versionName`, the delivered APK file name and the GitHub release tag
  are **only digits separated by dots**, e.g. `0.0.20`, `0.0.20.apk`, tag `0.0.20`.
- Nothing else: no `v` prefix, no date, no `FIX`, `TEST`, `SIGNED`, no
  description or any other word, in the version name, APK name or tag.
- The product name ARTITRADE is not part of a version identifier. Release
  notes and issue titles may be descriptive; version identifiers may not.
- `versionCode` stays an increasing integer; package `com.artitrade.unified.s21dex`
  and the existing signing certificate never change (the app must update in place).
- Enforced in the release workflow (`^[0-9]+(\.[0-9]+){2}$`).
- **Version sequence (owner instruction 2026-11-20):** `0.0.20` is the last
  `0.0.x` version. After it the versions go `0.1.0`, `0.1.1`, ... `0.1.9`, then
  `0.2.0`, ... `0.2.9`, then `0.3.0`, and so on: the last number counts 0 to 9
  and then the middle number increases by one and the last number restarts at 0.
  Never skip, never repeat, never add text. `tools/artitrade/next_version.py`
  computes the next version; the release workflow and CI use it.

- **Single-digit numbers (owner correction 2026-12-04, "버전 모든 숫자는 1의 자릿수로 구성하랬잖아"):** EVERY number of a version is one digit
  (0-9). After `x.9.9` comes `(x+1).0.0`, never `x.10.0`. The sequence above ("the middle number increases by one") was applied literally and gave
  `0.10.0` ... `0.10.4` by mistake; those names are read as `1.0.0` ... `1.0.4`. Older versions are not renamed. The build after `0.10.4` /
  this correction is `1.0.4` (versionCode 238; it contains the 0.10.4 spread black box), then `1.0.5` ... `1.0.9`, `1.1.0`.
  `tools/artitrade/next_version.py` folds a two-digit middle number into the major number (`0.10.3` -> `1.0.4`) and rolls `x.y.9` over to `x.(y+1).0`,
  `x.9.9` to `(x+1).0.0`.

## R2 — After every fix or improvement, build and hand over the APK (2026-11-20)
- When the owner asks for a fix or improvement, finish it, build a signed APK
  with the unchanged package and signer, and give it to the owner. A source-only
  result is not a delivery.
- State plainly what is verified: local tests, CI, device. Never describe a CI
  pass as a phone/broker verification (see AGENTS.md).
- If the signed build cannot be produced, say so and say why. Do not substitute
  an unsigned or differently signed APK.
- **Automatic delivery (owner confirmation 2026-11-20):** the APK is handed over as
  soon as the signed build finishes. The owner does not have to ask for it.
- **Hand-over path (owner instruction 2026-11-20, replaces the earlier Quick Share
  wording):** every APK that is produced is saved on the owner's computer in the
  Desktop folder named `artitrade apk` and is shared from that folder to the owner's
  phone with the Windows application "휴대폰과 연결" (Phone Link). Do not use Quick
  Share. This is done without being asked. If the computer, the folder or the share
  cannot be used, send the file in the chat as before and say which step could not be
  done and what the owner must enable. Never claim the phone received it unless the
  share was actually completed.
- **Release page:** the GitHub release upload needs the repository Actions token to have
  write access (Settings > Actions > General > Workflow permissions > Read and write
  permissions). Until it has, the APK comes from the workflow artifact.

## R3 — After the APK is delivered, update the GitHub feature-connection docs (2026-11-20)
- In the same piece of work, update how functions connect to each other:
  `docs/artitrade/DEPENDENCY_MAP.md` (diagram and contracts) and
  `docs/artitrade/dependency_graph.json` (nodes and edges), plus
  `docs/artitrade/version_issues.json` and the GitHub Issue for the change.
- Record the delivered version, the source commit and the verification level
  (`SOURCE_FIXED` / `CI_VERIFIED` / `DEVICE_VERIFIED`).

## R4 — The owner's rules are written down and then obeyed automatically (2026-11-20)
- Every rule the owner states for future work (naming, format, process,
  reporting) is added to this file and applied to all later builds without being
  asked again.
- Conflicts with the trading rules follow the procedure in AGENTS.md and
  `USER_ACTIVE_POLICY.md`: the earlier dated rule stays until the owner
  explicitly replaces it.

## R5 — How to report to the owner (2026-11-20)
- The owner is not a programmer. Report in plain language, short and to the
  point: what became better in this patch, what is still not fixed, and what
  decision (if any) is needed.
- Do not narrate intermediate steps or tool output. Report results.
- Always say what is unverified instead of implying success.

## R6 — Trading rules come from the owner's workbook (2026-11-18, 2026-11-20)
- `NEW LEGACY(11.18)` workbook sheets are the strategy source. When a newer sheet
  is supplied, red-marked cells are the changes versus the previous sheet; apply
  those, and record the change in `USER_ACTIVE_POLICY.md` with its date.
- Differences that are not red-marked are reported but not applied unless the
  owner confirms.

## R7 — Never touch the owner's chat input (2026-11-19)
- Handoff text is delivered in the assistant's answer and committed to GitHub
  as described in AGENTS.md. Nothing is ever typed, filled or submitted into the
  owner's chat input box.

## R8 — Privacy of the public repository (2026-11-19)
- No private ledgers, SQLite/ZIP exports, account identifiers, credentials or
  personal trade details are committed. Only sanitized counts, signatures and
  root-cause summaries.

## R9 — Standing permission to start the signed build on the trusted branch (2026-11-20)
- The signing key cache is visible only on branch `artitrade-phone-main-v070-live-orders-20261112`.
  The owner **permanently allows** pushing to that branch, for every build, **without asking again**.
- Scope (unchanged from earlier builds): add only the single workflow file
  `.github/workflows/artitrade-<digits>-trusted-branch-signer.yml` for the new version, pinned to the
  exact source commit. No other file, no other branch, no force-push, no history rewrite there.
- The package, signer and numeric-version rules (R1, R2) are unchanged. CI is not device verification.


## R10 — Report format to the owner (2026-11-20, replaces the longer wording of R5)
- Every report to the owner has exactly two parts and nothing else:
  1. **문제였던 것과 그에 따른 효과** (what was wrong, and what it caused);
  2. **수정 후 개선된 내용** (what is better after the fix).
- No introductions, no step-by-step narration, no filler. Unverified items are stated inside these two parts
  (never implied as success). Needed decisions are added as one short line at the end of part 2.
- Still never describe a CI pass as phone/broker verification (AGENTS.md).


## R11 — Every APK goes to the owner's phone automatically, in EVERY session (2026-11-20, strengthens R2)
- After every signed build, in this order and without being asked:
  1. Try to attach the owner's computer (`list_computer_folders`, then `request_computer_folder` for the shared
     folder). If attached: download the verified APK into the Desktop folder `artitrade apk` and share it from there to the
     phone with the Windows app "휴대폰과 연결" (Phone Link). Verify the SHA-256 after saving.
  2. In every case also send a phone push notification with the GitHub release download link
     (`https://github.com/OHM1121/RESALE_ALPHA/releases/download/<version>/<version>.apk`) and the APK in the chat.
  3. Report plainly which step worked and which did not. Never say the phone received the file unless the Phone Link
     share was actually completed (a push with a link is only a link).
- If no computer folder is shared, say so in one line and what the owner must enable (Claude desktop app > Settings >
  Claude Code > Remote Control > share the `artitrade apk` folder); do not stop the delivery.
- Report format stays R10 (two parts only).

- **PC fallback (2026-11-20):** a cloud session cannot see the owner's PC even when Remote Control is set up
  (`list_computer_folders` is empty unless a computer actively serves a folder to that session). The owner then runs
  `tools/artitrade/fetch_latest_apk.bat` (or `.ps1`) on the PC: it downloads the newest release APK into
  Desktop `artitrade apk`, verifies SHA-256 and opens the folder for the "휴대폰과 연결" share. Every delivery report names this
  script when step 1 could not be done.

## R12 — Everything the owner can read is in Korean, in EVERY session and for EVERY job (2026-11-22)
- Owner instruction: "영어로 진행상태 적지말고 앞으로 모든세션 어떤직업을 하든 한국어로 진행해".
- This covers ALL text shown to the owner, not only the final report: the short notes written between tool calls
  (what is being checked, what was found, what is being fixed), plan and progress lines, questions, error
  explanations and the final R10 report. No English progress narration.
- Allowed in English: code, file and function names, commands, identifiers, quoted log lines, GitHub issue/commit
  text that other tools read, and tool arguments. Explain anything the owner reads in plain Korean; never leave a bare
  English sentence or an untranslated error message as the explanation.
- Applies to every kind of session: coding, analysis, build and delivery, scheduled or automatically resumed sessions
  and sessions in other repositories started for this owner (for example the claude-auto repository).



## R13 — Error-export folder cleanup, unattended resume, all parts used (2026-11-26)
- **Error exports (owner):** when a new error-history export is downloaded, in the folder the owner downloaded it to, delete the older exports (everything extracted before the newest one that was just downloaded). If the owner already deleted them by hand, do nothing. A cloud session cannot see the owner's PC; this is done only when a computer folder is attached or by the PC script, and the report says which. Never delete anything but earlier ARTITRADE error-history files.
- **Unattended resume (owner):** when the token / usage limit resets, start or continue the unfinished work without being told.
- **Complete data (owner):** every part of an export is used when reviewing the existing buy strategies, including the part that holds the post-exit-high database (PART_007), even when an error analysis does not need it.


## R14 — Before every fix or update: compare options, then choose the more reasonable one (2026-11-27)
Owner instruction, applies to EVERY job in EVERY session (not only APK fixes):
1. Write down the fix or improvement you first thought of.
2. Write down its problems and downsides when it is applied (what it can break, what it costs, what stays unfixed).
3. Look for at least one other way (a different root-cause fix, a smaller change, a different place in the chain).
4. Compare the two: your first plan vs the other plan vs the weight (severity x probability x blast radius on other
   strategies and the whole program) of each side's problems.
5. Update with the one judged more reasonable. If neither is clearly better, choose the lower-risk one and say so.
- The comparison is recorded in the GitHub Issue of the change (and in `ISSUE_HISTORY.md`): first plan, its downsides,
  the other plan, the comparison, the decision and why. A change without this record is not finished.
- It does not replace the other rules: root cause first (AGENTS.md), version-specific issue + dependency impact +
  regression evidence, R10 report format (the owner-facing report states the chosen plan, the rejected plan and why in
  plain Korean, briefly).
- The owner's explicit decision always wins over this comparison; when it conflicts, state the conflict first (policy
  conflict statement) and then follow the owner.


## R15 — Paper trading follows the real-trading process (2026-11-27)
Owner instruction, applies to EVERY job in EVERY session: the paper program will become the real trading program, so it must have the real-trading process.
- Code that exists only to make the simulation conservative, without a real-trading reason, is changed so that it behaves like a real order would.
- Never write code that could not be used in a real trading environment.
- A real outcome that is a non-fill stays a non-fill. Owner's example: an order for 10 shares that finds no quantity left at its price because the price jumped fills nothing - that is correct.
- Data-validity gates that also protect a real order (fresh quote, order limit, wallet and budget limits, fees, tax) stay.
- Every paper-only assumption that remains (resting-order queue proxy, print proxy, missing order latency) is listed in `docs/artitrade/REAL_PARITY_AUDIT.md` with its reason; new ones are added there. Each change is decided with the R14 comparison and recorded in its Issue.


## R16 — What does not need real time is done in the quiet hours (2026-11-27)
Owner instruction, applies to EVERY job in EVERY session: the market open is overloaded because every quote, repair and record arrives at once. After the NXT session ends and before the next trading day opens the app does nothing - that time is used.
- Work that only needs already-finished information is done between the NXT close (20:00) and the next trading day's preparation (07:50), on trading days only: filling the data the live feed missed, next-day setup (supply-demand plans and split-buy prices once the EWY value is known), records that can be written afterwards.
- The market score and everything that decides or sends an order stays real time.
- Before adding intraday work, check whether it can be done in the quiet hours instead; every task moved is listed in `docs/artitrade/OFFHOURS_PREWORK_PLAN.md` with what is still open.


## R17 - Version behaviour history: what broke, what is normal (2026-11-28)
Owner instruction, applies to EVERY job in EVERY session: keep, on GitHub, a history per version of which errors happened and which behaviour is normal, and use it when updating (the owner does not need it sent).
- The file is `docs/artitrade/VERSION_BEHAVIOR_HISTORY.md`. Read it BEFORE changing a module (section 4 per-module memory, section 3 NORMAL, section 5 recurring defect patterns).
- After every device export analysis add what was measured with the version that was running (section 2) and update the baseline (section 6); after every delivery fill the device result when the next export shows it.
- A reason code is a defect only if it contradicts the owner's workbook / `USER_ACTIVE_POLICY.md` or blocks a qualified signal; otherwise list it as NORMAL with the reason.
- When "market or code?" is asked, replay the owner's rule offline on public candles before answering.
- Never put ledgers, balances, account data or raw device logs in it (public repository); aggregated counts and market symbols only.


## R18 - Signed APK workflow may be committed to the trusted branch (2026-11-29)
- Owner wording: "APK 빌드가 필요할 때마다 artitrade-phone-main-v070-live-orders-20261112 브랜치에 해당 버전의 서명 워크플로 파일 한 개를 커밋하는 것을 허용한다".
- Standing permission for every APK build: commit exactly ONE file, `.github/workflows/artitrade-<version without dots>-trusted-branch-signer.yml`, to `artitrade-phone-main-v070-live-orders-20261112` (the signing cache is only visible there). The workflow checks out a pinned source commit from the working branch; nothing else is written to the trusted branch.
- Not allowed by this rule: any other file, force push, history rewrite, change of signer, package name or version rules (R1). Report the release, APK sha256 and what CI does not prove.

## R19 - Recurrence protocol: every important process starts from the problem's history, without being told (2026-11-29)
- Owner wording (summary): the same problem was "fixed" several times in earlier versions and each time it was reported as if it were new. For EVERY important process (a bug, a missed trade, a feed problem, a ledger difference, a rule change - not only the one at hand) the agent must, on its own initiative and before answering or editing, state: (1) what went wrong before in this family and in which versions, (2) how it was fixed then, (3) why it happens again now, (4) the root cause and how it will be fixed this time - for ALL strategies / markets of the family, not only the one reported. Never answer as if a problem were new when the record says otherwise; say "new" only after the check found nothing.
- Token-minimal method (mandatory): run `python3 tools/artitrade/recurrence_check.py <symptom / module / reason-code words>` FIRST (or `--node <DEPENDENCY_NODE>` before touching a module). It prints one family card (history, why it came back, root fix, coverage table) and the best matching issues in about 15-40 lines, which REPLACES opening the large history files. Open `version_issues.json` / `VERSION_BEHAVIOR_HISTORY.md` only for a row the output points to. Answer to the owner with the four points above in 4-8 lines.
- After every delivery update the family card in `docs/artitrade/recurrence_families.json` in the same commit (history line, why it came back, coverage: which strategies/markets are covered and which are NOT), and give every new `version_issues.json` entry a `family` value when one exists. A fix is not finished while a strategy of the family is listed as NOT covered unless the owner is told so in the same message.
- Scope rule: when the owner reports one case, fix the whole family and the already-recorded data of that family (R19 includes the ledger: a recovery fix ships with a repair pass over existing positions, see family LEDGER_ABNORMAL).

## R20 - Impact protocol: before and after every change, review everyone who depends on what you touch (2026-11-30)
- Owner wording (summary): the relationship map of all functions must be kept up to date and USED: a change to the ledger means checking every function that relates to the ledger; a change to one strategy means handling the functions tied to that strategy too.
- Why it failed before (measured 2026-11-30): the map was last updated for 0.0.20; it had module edges only while the incidents of 0.8.4 / 0.8.8 / 0.8.9 travelled through DATA (files, SQL tables); 85 of 209 code files had no owning node (the exporter that broke was one of them); the validator never required a review of dependents.
- Method (mandatory, token-minimal): `python3 tools/artitrade/impact_check.py --files <changed files>` (or `--node N`, `--since <rev>`) prints the curated dependents, every other writer / reader of the SQL tables the change writes, every module that walks a whole data folder and the importers. `--since <rev>` also suggests `files`, `data_touch`, `creates_files` for the entry.
- Every version-issue entry with fix_version >= 0.8.9 carries `files`, `data_touch` (tables written, `[]` allowed), `creates_files` and `impact_reviewed`: a verdict `OK:` / `N/A:` / `FIXED:` with the reason for EVERY group that `impact_check.py --entry <id>` requires. `validate_dependency_contracts.py` fails the build otherwise, when a code file has no owning node, or when `docs/artitrade/DEPENDENCY_MAP_GENERATED.md` is stale (`python3 tools/artitrade/render_dependency_map.py`).
- A verdict is a reading of the consumer's code or a test, never a guess; `FIXED:` means the review found a defect and the same delivery repaired it. New modules are added to a node in the same commit.

## R21 - Effectiveness analyses reuse the stored research (2026-11-30)
- Owner wording (summary): from now on, when the owner uploads a ledger / export and asks to analyse effectiveness (strategies, stops, targets, market score, trend, ATR, Fibonacci, filters, sizing, losses), the agent must on its own initiative use the study of 2026-11-30 - in ANY session, without being told.
- Mandatory steps: (1) read `docs/artitrade/research/ANALYSIS_PLAYBOOK.md` (owner answer format, standard definitions, pitfalls, order of work), (2) read `docs/artitrade/research/FINDINGS_INDEX.md` (every earlier finding with id, numbers, strength, status, retest condition) and skim the section list of `docs/artitrade/research/STRATEGY_TUNING_20261130.md`, (3) reuse `tools/artitrade/analysis/` (README has the order) instead of rewriting the analysis, (4) in the answer say which earlier finding the new data CONFIRMS, CONTRADICTS or CANNOT TEST, (5) append the new result as a dated research section and update `FINDINGS_INDEX.md` in the same commit (never only in chat).
- Answer format for the owner: plain Korean, one table per strategy, n (count) always shown, hindsight marked (see the playbook). Never claim device or broker verification from a ledger or from CI.
- New exports from app >= 0.9.2 carry `fill_quote_v092` (bid / ask / spread / score age at every BUY) and a compact `POST_EXIT_HIGH`; use them to answer the questions marked UNTESTED in the index.

## R22 - Never tell the owner what a screen shows (or that a feature works) without having run the real path (2026-12-05)
- Owner wording (summary): the agent said the evaluated profit of the virtual short "stayed 0" although the screen showed -110 won; the owner asked for the cause of the mistaken statement and for it never to happen again.
- What went wrong (measured): (1) the statement was a conclusion from reading code, not an observed value - run on the real functions the number was the entry fee (-110 on a 200,000 position), not 0; (2) the underlying defect (the price of an open virtual position was never written, `update_mark` had no caller) was introduced in 1.1.3 because the writer was only tested alone and the entry text claimed "mark each poll" without a test that goes through the caller.
- Rules: (a) before saying what a screen / number shows, reproduce it with the real code path (shadow -> ledger -> hub record -> card fields) and quote the value; if it cannot be run, say "not verified" and why; (b) every ledger / hub writer must have a test through its real caller, and `test_v1200_short_ledger.WriterAndScreenChain` fails when a writer method has no caller; (c) an entry text states only what a test proves; (d) when a claim to the owner turns out wrong, correct the claim, the entry text and the documents in the same delivery.

## R23 - Kept strategy candidates are announced first in every new research session (2026-12-05)
- Owner wording (summary): "S1 = 후보1, S2 = 후보2: keep them; the next time you research, tell me FIRST that these strategies exist, because their record is good."
- Rules: (a) before any new strategy research or strategy design, the agent opens `docs/artitrade/research/CANDIDATES.md` and, in the first answer of that research, tells the owner in plain Korean which kept candidates exist (name, one-line rule, record, regime in which it is active, what is still unverified); (b) new candidates are added there with an owner-given name and the same fields; (c) a candidate is never built into the app or described as proven without the owner's go-ahead and the evidence limits listed in the file.

## R24 - Every number shown to the owner carries its unit (2026-12-06)
- Owner wording (summary): "do not write 61.9 and the like with no unit, on your own - is it 61,900 or 619,000? how am I supposed to know" (the same for 'a seed of 200' in the candidate results: 200 of what?).
- Rules: (a) in every answer, table and document the owner reads, each number states its unit next to it: won (원, 만원 only if written as such), %, %p, 배, 건, 일, 개월, 시간, 개, or the currency of a price (원 / USDT); (b) a price is written in full with separators (62,886,000원), never shortened to 62.9M or 61.9 without the unit; (c) a test seed or position size that is only a unit-less number in a simulation is said to be so and is ALSO converted to won in the same answer; (d) before sending, scan the answer for bare numbers.


## R25 - Compact screens everywhere: little empty space, no core content removed (2026-12-06)
- Owner wording (summary): after a hand sketch of the integrated home ("주식 +1,500원 [펼치기]" header, one compact row per strategy: name with a bar under it on the left, two bars 확정 / 보유 on the right with their amounts) - "not only the dashboard: the whole program UI must use the space like I drew it: minimise empty space, be compact, but do not cut the core content".
- Rules: (a) every screen is built compact: a strategy with no data is one line, not a full card; values that belong together share a row; no decoration that carries no information (empty rings, bars with no scale); (b) NO core content is removed: every figure, label, state and action that is on a screen today stays reachable on it (folded groups open with 펼치기); (c) every shown number carries its unit (원, %, 건, 일) - R24 applies to the screens too; (d) parent and child lists are styled differently (OPEN_REQUESTS 32); (e) delivered with the NEXT apk only; work may be done in advance, no apk is handed over before the owner asks.
- Sketch reading (2026-12-06, to be confirmed by the owner): group header = group name + the group's total in won + a 펼치기 / 접기 button, a rule under it; inside, one row per strategy: left the strategy name with a thin bar under it (win rate, marked by an arrow; handwriting not fully legible), right two zero-centred bars - top 확정 (confirmed result, drawn to the profit side), bottom 보유 (holding result, drawn to the loss side) - with their amounts at the right end (second right-hand word not legible).
- SCOPE (owner correction 2026-12-06): ONLY the integrated dashboard (IntegratedBoardUi) and the per-strategy dashboards (StrategyBoardUi). The holdings page, lists, analysis tab, daily profit, settings, short board and history screens are NOT to be changed for R25 unless the owner asks. Do not ask 'shall I continue'.

## R26 - What "a filter has an effect" means (2026-12-06)
- Owner wording (summary): "from now on, a filter has an effect only when the loss it removes is LARGER than the profit it removes; remember it".
- Rules: (a) for every filter (entry condition, exit rule, risk rule) report in won, on the same account and trade list as the baseline: the profit given up (sum of the profit trades removed or shortened), the loss avoided (sum of the losing trades removed or shortened), and the change of the net profit; (b) the filter is called effective only if loss avoided > profit given up, i.e. the net profit rises; a filter that only reduces the number of losing months or the drawdown while the net profit falls is reported as 'a trade-off', never as effective; (c) first reproduce the baseline against the earlier report before comparing (a mismatch is explained before anything else); (d) selection-corrected evidence (train / test split, shuffled-outcome null) is stated next to the claim (R21 / R23 apply).

## R27 - "Find a strategy" means: find one that performs BETTER THAN 스와핑 (2026-12-06)
- Owner wording (summary): "from now on, when I tell you to bring a strategy, it means find one with better results than the swapping strategy".
- Baseline (research basis, plain pair of candidates 1 + 4, Upbit KRW-BTC line, no lone-signal filter; ENTRY_EDGE sections 44 / 48 / 51 / 52, seed units scaled): 2024-01 .. 2026-11, 5,000,000 won, 1/5 per entry, <= 5 positions, <= 2 entries a day, 30 % of a positive month withdrawn: +5,013,344 won (+100.3 %), 7 losing months of 35, max fall of the month-end total 7.3 %; the same months as the 2-year tests (2024-12 .. 2026-11): +4,011,404 won (+80.2 %), 5 losing months of 24, max fall 7.6 %. With the rule built in the program (1.3.4, rule D, seed 2,000,000 won): +2,035,334 won (+101.8 %), 7 losing months, max fall 7.3 % (2024-01 .. 2026-11).
- Rules: (a) every strategy search reports the 스와핑 baseline on the SAME window, seed, sizing, withdrawal and costs next to the new result; (b) a strategy is "found" only if it beats the baseline on the owner's criterion (earns in as many months as possible AND net profit not below the baseline: R26 order of the owner's 2026-12-06 ranking); a weaker result is reported as 'nothing better found', never as a found strategy; (c) a result that beats the baseline is checked first for bugs and look-ahead (series alignment, information known at the order, survivorship) before it is reported (family RESEARCH_SERIES_MISALIGNED); (d) a complement to 스와핑 (a sleeve that earns when 스와핑 does not) may be reported separately and must say so; (e) R23 (tell the kept candidates first) and R24 / R26 still apply.

## R28 - Real trading of 스와핑 / candidates 1, 4, 6: read `docs/artitrade/LIVE_TRADING_PRECONDITIONS.md` FIRST (2026-12-06)
- Owner wording (summary): "remember this for real trading; save it to memory or GitHub" (after the question whether lifting the 2-entries-a-day limit causes API freezes or Upbit rule violations).
- Rule: whenever real-money trading of the swapping strategy (or any of its candidates) is requested, discussed or about to be built, FIRST read that file, answer with its checklist (resting orders for every signal cannot be held by a real account, up to 5 same-day entries after the 1.3.9 limit lift, tick-size rounding, fill realism, API rate limits and market-order-disruption rules to confirm from the official documentation, the Bybit short leg, tax / withdrawal) and give each item a verdict in the version issue. Real broker orders stay disabled until the owner has decided every open item.

- **R1 reminder (owner 2026-12-06, repeated: "how many times do I have to say one-digit version names"):** every new version is taken from `python3 tools/artitrade/next_version.py <last version>` (1.3.9 -> 1.4.0), never typed by hand; two-digit parts (x.y.10) are forbidden in build.gradle, issues, workflows, tags, APK and test file names (family VERSION_NUMBER_TWO_DIGITS).


## R29 - Neighbouring blocks with different content differ in shape; the more important content is the larger (2026-12-06)
- Owner wording (summary): "if cards stuck directly above and below each other hold different content, make them differ in shape or form - the top one counts of holdings / waiting, the bottom one the profit of each strategy, and you used the identical card; which matters more, how many are held or how much was made? The more important content must be bigger. Profit matters more." Also: "a time frame I stop in 운영설정 must be hidden from the dashboard and shown again when I run it; stock 기준봉 is scrapped, why is the tab still there; the coin shorts are not shown on the dashboard".
- Rules: (a) on every dashboard, two directly neighbouring blocks that carry different kinds of information must not share one card shape and size; (b) the result in won is the most important number of a dashboard: it gets the biggest block / font, counts (건) are a slim strip; (c) the line chart sits directly under the result card; (d) every list of the DASHBOARD is built by `dashboardList()` only: no discarded strategy (no open-position exception there), no coin short, and a time frame stopped in 전략 운영 is not drawn (it is drawn again when it runs; the page re-renders after the switch); (e) an open position of a discarded strategy stays visible only in the holdings lists (`strategyListHeld`); (f) a text that can be long (holding period) shrinks instead of being cut. Family UI_EMPTY_SPACE_CARDS; check `ui_tests/test_v1420_dashboard_layout.py`.
- R29 addendum (2026-12-07, issue #271): (g) on a strategy dashboard a number that can be a shape is a shape (a bar for 확정 / 보유, not a text line); the exact figures stay one tap away (the chosen time frame's curve card); (h) the dashboard does not end in empty space: it ends with the card "꼭 알아야 할 3가지" built from the accumulated history (`StrategyInsights`), exactly three items, each with a shape, numbers with units and a date.
- R29 addendum (2026-12-07, issue #272): (i) the three lines of "꼭 알아야 할 3가지" are FIXED questions, each answered in ONE short line (<= 32 characters): 1 BTC trend (long term / short term) and its link to the strategy, 2 the pattern of the strategy's profitable trades / days from the fill history, 3 a recommended condition to improve the strategy. No sentences with two clauses; when there is no history say so in one line.
- R29 addendum (2026-12-07, issue #273): (j) the card is named "패턴"; its lines 2 (pattern of the profitable days) and 3 (best improvement condition) are COMPUTED from the strategy's fills on every drawing (never fixed text), line 3 only names a change that loses in both halves of the history (R26 net effect in won); too little history is said in one line with the trade count. The owner asked for no APK until he asks for the next one: commit the source, do not dispatch a build.
- R29 addendum (2026-12-07, issue #274): (k) every data source a strategy depends on has its own mark in the header link row (internet / Upbit / Kiwoom / Bybit); a new data source is not finished until its mark exists.

## R30 - A waiting row says WHY it waits, and a supply-demand buy-wait row has a 즉시매수 button (2026-12-08)
- Owner wording (summary): "the stock met the price condition since 08:00 and after 09:00 and still was not bought, why? When I press 즉시매수 on a supply-demand buy-wait the program must treat it as the top priority job, compare the current price and the condition value and buy at once if it can."
- Rules: (a) a plan that does nothing on a tick writes the reason into the plan (never a plain `return` without a reason) and the buy-wait row shows it (family EVENT_ONLY_VISIBILITY); (b) the NXT / KRX parts of a supply-demand plan must not depend on the engine having been running at one exact minute (07:50-08:00, 08:00:03): a late start or a quiet stock still gets its plan; (c) 즉시매수 reads the book of THAT moment with one official inquiry, compares the best ask with the recorded ladder's condition price, buys now against the displayed size if it can, otherwise answers with the numbers; paper only (R15: the same ladder, limits and fill function as the normal path); (d) when the owner asks "why not bought" without device data, say which reasons the code can produce and what the row will show, never guess one as fact. Check `ui_tests/test_v1450_gmo_immediate_buy.py`.
- R30 addendum (2026-12-08, issue #276): (e) a waiting supply-demand plan does not depend on the stream alone: it reads the official order book itself every 5 s (ka10004) and goes through the same ladder rules as the 즉시매수 press; (f) a stock with no book at all (NXT 12-08) is bought from the real prints only up to the print volume at the rung's own limit; (g) a D+1 candidate without a plan writes the reason (GMO_D1_NO_PLAN_V145).

## R31 — Error export carries only what is new (owner 2026-12-11)
- Owner: "why so many parts (65)? what was already fixed in an earlier update must not be exported again."
- The ERROR-history export (`make_bundle(..., "errors")`) leaves out the bulk research databases (`stock/ANDROID_RESEARCH_OBSERVATIONS`, all-venue bars, POST_EXIT_HIGH, spread black box, market-trend; ~60 % of the raw bytes) and sends `stock/runtime_errors.jsonl` only from the previous export minus 6 h. The index lists every skipped file (`skipped_bulk_sources`, size, where it is still exported) and `incremental_since`; `all_original_rows_preserved` is false then.
- Research / full-ledger / AI exports are unchanged (strategy research still uses them; this supersedes R13's "use every part" only for error exports).
- The marker lives next to the ledger folder (`error_export_marker_v148.json`), never inside it. Missing marker = first export = everything. `full_history=True` sends everything and writes no marker. Not yet wired to a menu entry (open question to the owner).
- Still open: the large ledgers (coin `upbit_paper` 1.4 GB, `execution_decisions` 0.56 GB, `ARTITRADE_D` 0.8 GB) are exported whole; row-level "only after the last export" for SQLite is not built.

## R32 — The coin reference-bar (기준봉) strategy is not analysed or proposed (owner 2026-12-11)
- Owner: "기준봉 전략은 필요없어". The strategy is retired (1.3.3: always paused). Every research answer, simulation sample and rule proposal uses the strategies that are still active (coin MA, coin MarketTrend, stock strategies, 수급매매, 종가베팅, 스와핑); the reference-bar ledger / shadow rows are NOT used as a "larger sample" and no rule is justified by them.
- Consequence for the 2026-12-11 studies (C76-C83): results that rest only on the reference-bar shadow sample (e.g. the 79-case stop sweep (b), the 160-case time-to-target sample) are history, not evidence. The actual-fill samples (coin MA + MarketTrend 47 positions) are the only coin evidence.

## R33 — Research answers carry improvements only; "no improvement" is said in one line (owner 2026-12-12)
- Owner: "안좋아진건 나한테 보낼필요없다. 좋아진 결과만 가져와. 앞으로 연구할때 개선내용이 없으면 없다고 하고." Every research / simulation answer lists ONLY the results that improved on the baseline (net won up, R26 accounting). If nothing improved, the answer says so in one line plus the reason (e.g. sample too small); worse or neutral variants are NOT listed in the chat answer (they stay in the research file / json for the record).
- Improvement must still pass the guards: tuned on earlier data, judged on later data never used for choosing (walk-forward), net after costs, still positive after removing the best 1-2 trades, sample size and limits stated (R24 units, R26, R27 baseline).
- When the owner gives free hand ("조정권한 / 조건 추가 / 제외는 재량"): keep the agreed research frame, tune / add / drop conditions by own judgment, but report only the improved, guarded result and say how many variants were tried (overfitting disclosure).

## R34 — A research answer must beat the previous extracted value, else one line (owner 2026-12-12)
- Owner: "이전에 결과로 추출한 값보다 더 개선된걸 가져와. 더 개선된게 아니라면 '개선 사항 없음'으로 한줄로 답변하고, 토큰 소모 줄여." The comparison base is the best value already reported to the owner for the same question (same window, costs, guards; R26 net won). Only a result that beats it is reported (with the old value next to it, same unit). Anything else is answered with the single line "개선 사항 없음" - no tables, no list of tried variants (they stay in the research file).
- Keeps R33 (improvements only, walk-forward guarded) and TOKEN_SAVING.md: short answer, no recap, no repeated limits unless they changed.

## R35 (owner 2026-12-13): a resting limit order has NO slippage
Every coin strategy research / paper engine whose entry or exit can be a resting limit order fills at the limit price (no slippage); the only realism guard is the trade-through rule (price must trade through the limit) and the fee. Slippage is charged only on market-type fills (market buy, stop / trail / time-close sells). Existing replays that charged slippage on a limit fill are corrected when next used (panic limit buy fixed in research 2026-12-13; engine `PANIC_SLIP` on entry changes in the next build).

## R36 (owner 2026-12-13): do not ask the owner for a decision whose answer is already clear
If a choice is decided by the rules already given (a variant that lowers the net profit is not applied; the strategy that replaced another is the one in use; a plan A / plan B comparison has a clear winner), DECIDE it, apply it, and state it in one line. Ask only when the owner's own money / rules / strategy definition really has two reasonable answers that the standing rules do not settle. Never end a report with a question the previous answers already settled.


## R37 - answer quality contract (owner 2026-12-13)
* Before an answer says "not possible", "needs your approval" or "next time", read `docs/artitrade/ANSWER_CHECKLIST.md` and look for a way inside the standing rules (R16 quiet-hour jobs, R15, R36).
* A replaced or retired strategy (마켓트렌드, 기준봉, 판단점수) is never listed, recorded or built for. 마켓패닉 is one strategy: no "조각 / sleeve" wording in answers, screens or reasons.
* Names beside a coin: 스와핑(롱) / 스와핑(숏) / 스와핑(채움), 마켓패닉(롱) / 마켓패닉(채움). Every time shown is a real instant; a hold is real buy to real sell.
* A reported symptom is fixed for its whole class in one delivery. Token saving without losing quality: read ranges, run the touched tests, copy the last workflow, no recap.

## R38 — Visual-first UI, no Excel-style tables, no wasted empty space (owner 2026-12-17)
- Owner wording (summary): "나는 엑셀 표같은 형식으로 표현하는걸 매우 싫어해. 도형과 그래프로 표현해. 단순 텍스트 숫자로 표현하지마 (원칙으로 저장해). 도형 숫자 시각화로 구성해. 프로그램 내 모든 부분에 빈공간을 찾고 그 공간을 효율적으로 이용할 방법을 찾아서 적용해 (중복되는 정보는 필요없어)."
- Rules:
  1. Never render strategy pending lists or summary panels as raw Excel-style tables (`QTableWidget`) or plain-text number dumps; represent figures with shapes, diverging/ratio bars, charts, and structured visual cards.
  2. Never concatenate symbol name and strategy/side label into one string (e.g. `카이아 · 스와핑(숏)`): show the symbol name cleanly on its own and place strategy/timeframe/side in a separate visual pill/badge.
  3. Audit every screen for unused empty space (especially beside charts/donuts and hero blocks) and fill it with non-redundant, context-relevant visual KPI widgets.

## R39 — Do NOT build/release EXE automatically after each fix; prepare code only until the owner explicitly asks for the EXE (owner 2026-12-17)
- Owner wording (summary): "앞으로 내가 exe 달라고 따로 말하기 전에는 코드만 짜놓고 내가 달라고 말할 때 즉시 exe 줄 수 있도록 코드 준비만 해놔. 매번 exe 한 개 지시할 때마다 만들지 말고."
- Rules:
  1. For PC (`ARTITRADE_PC`) fixes and updates, implement the code, run local verification (`py_compile`, unit tests, `validate_governance.py`), and commit locally on `claude/exe-m0-spike` **without pushing or triggering the Windows EXE CI build** (`artitrade-pc-exe.yml`).
  2. Build, sign, and publish the EXE to `pc-exe-releases` **ONLY when the owner explicitly asks for the EXE** (e.g. "exe 줘", "빌드해").
  3. Supersedes R2's automatic per-fix build/handover specifically for PC EXE builds; R2 continues to govern APK builds only when explicitly requested (matching R25/R29 addendum).

## R40 — Always provide reports inside a copyable block with a one-click Copy button (owner 2026-12-17)
- Owner wording: "보고서 쓸때는 내가 바로 복사할수있는 버튼을 줘"
- Rules:
  1. Whenever delivering a report (정기 점검 회신 보고서, 작업지시서 완료 보고서, 오류 분석 보고서, GEM/타 에이전트 전달용 문서 등), wrap the entire copy-ready report text inside a fenced Markdown code block (` ```markdown ... ``` `) in the assistant reply so the UI displays a one-click **Copy** button.
  2. Never touch or auto-fill the user's chat composer/input box (R7).
