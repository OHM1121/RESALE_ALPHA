"""0.7.1 (#190): the Kiwoom feed supervisor kept its failure counter for the whole life of the process.

Evidence (stock export 2026-11-29, 11-23 .. 11-27): 116 `ANDROID_KIWOOM_FEED_FATAL` (66 ReadTimeout, 50 DNS on api.kiwoom.com), 72 of them on 11-26; 147 disconnect
episodes, median 99 s, 33 longer than 5 min. `_phone_guard_stock_run` waits `min(60, 2**min(attempt, 6))` s and `attempt` never went back to 0, so after the 6th failure of
the day EVERY later failure, even one after hours of healthy running, waited the full 60 s before the engine was started again.

Fix: a run that stayed up for HEALTHY_RUN_SECONDS before it failed starts the next series at attempt 1 (2 s). Repeated quick failures still back off to 60 s.
Nothing else changes: the original start-up (ledger re-verification, pending order reconciliation) still runs on every retry; no fill or order is created.
"""
HEALTHY_RUN_SECONDS = 120.0
MAX_DELAY_SECONDS = 60


def next_attempt(attempt, ran_seconds):
    """Failure counter after a run that lasted `ran_seconds`."""
    base = 0 if ran_seconds >= HEALTHY_RUN_SECONDS else int(attempt)
    return base + 1


def delay_seconds(attempt):
    return min(MAX_DELAY_SECONDS, 2 ** min(int(attempt), 6))
