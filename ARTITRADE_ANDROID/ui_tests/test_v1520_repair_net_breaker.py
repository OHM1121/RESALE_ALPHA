"""1.5.2: the frame-repair worker stops asking Kiwoom while the network is down (error history: 23,061 ConnectionError rows)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "app/src/main/python"))
import stock_pending_recovery_v017 as rec  # noqa: E402


def setup_function(_):
    rec._NET.update(fails=[], pause_until=0.0)


def test_five_network_failures_in_a_minute_open_the_breaker():
    t = 1000.0
    opened = [rec._net_note_failure(t + i * 5) for i in range(5)]
    assert opened == [False, False, False, False, True]
    assert 85 < rec._net_wait(t + 20) <= 90
    assert rec._net_wait(t + 200) == 0


def test_slow_failures_do_not_open_it_and_success_resets():
    for i in range(10):
        assert rec._net_note_failure(i * 100.0) is False       # one failure per 100 s
    rec._net_note_failure(5000.0); rec._net_note_success()
    assert rec._NET["fails"] == []


def test_error_classification():
    assert rec._is_network_error(ConnectionError("x"))
    assert rec._is_network_error(RuntimeError("HTTPSConnectionPool Max retries exceeded"))
    assert not rec._is_network_error(KeyError("high"))
