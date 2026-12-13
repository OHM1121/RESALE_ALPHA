# ANSWER_CHECKLIST (R37, owner 2026-12-13) - read this one page before an answer that says "cannot / needs approval / next time"

Each line is a mistake already made once. Check it BEFORE writing, not after the owner finds it.

1. "Not possible / needs approval" -> first look for a way inside the standing rules: R16 (work that needs no real time runs in the quiet hours: after the market close, nights, weekends), R15 (paper follows the real process), R36 (decide, do not ask).
   Example: the stock indicator numbers of a buy are written by a night job after the close, not at the buy and not through a core patch.
2. A strategy the owner replaced or retired does not exist: no 마켓트렌드 (replaced by 마켓패닉), no 기준봉, no 판단점수, no 시장점수 gates. Never list it, record it or build for it (a new recorder must not read its ledger).
3. 마켓패닉 is ONE strategy. Never write "조각", "sleeve", "세 번째 조각" in an answer, a screen text or a reason.
4. Names beside a coin: 스와핑(롱) / 스와핑(숏) / 스와핑(채움), 마켓패닉(롱) / 마켓패닉(채움). No candidate numbers.
5. A time on a screen is a REAL instant (buy / sell). A hold is real buy -> real sell, in hours. Never a day label dressed as a time.
6. "Why was nothing bought" -> read the NEWEST export and the code path end to end (gate reasons, feed freshness, screen path) and answer with numbers; a code defect is fixed, not explained away. "No condition met" must be shown on the screen too (R30).
7. When the owner reports a symptom, find the CLASS of the defect (which other strategy / screen has the same path) and fix them all in the same delivery.
8. Every number carries a unit (R24). Correct a wrong earlier statement in one line at the top ("정정: ...").

## Token saving (same quality)
* Read only the range you need (grep -n first, then sed -n a,bp); never cat a whole module.
* One test file per delivery area; run only the files the change can touch; the CI runs the rest.
* Bookkeeping through tools/artitrade/add_release_entry.py; copy the last workflow with sed; do not re-derive the release steps.
* No recap of earlier work in an answer; the answer = result, what changed, what is NOT done.
