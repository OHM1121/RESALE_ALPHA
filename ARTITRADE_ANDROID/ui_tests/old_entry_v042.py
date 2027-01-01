"""Test helper (0.4.2). The old coin strategies take no new entry any more, but what they hold must still be sold. `lift(test)` lets a fixture open its starting position; call the returned function right after
the buy, so that every exit in the test runs with the real stop in force. A test OF the old entry rules keeps the stop lifted until it ends."""
import strategy_pause_v0730 as SP


def lift(test):
    keep = (SP.RETIRED, SP.RETIRED_FRAMES, SP._STATE["paused"])
    coin = [x[:2] for x in SP.WIND_DOWN] + [("coin", "trend")]
    SP.RETIRED = tuple(x for x in SP.RETIRED if x not in coin)
    SP.RETIRED_FRAMES = tuple(x for x in SP.RETIRED_FRAMES if x[:2] not in coin)
    SP._STATE["paused"] = {k: v for k, v in keep[2].items() if not any(k.startswith("%s/%s" % x) for x in coin)}

    def restore():
        SP.RETIRED, SP.RETIRED_FRAMES, SP._STATE["paused"] = keep
    test.addCleanup(restore)
    return restore
