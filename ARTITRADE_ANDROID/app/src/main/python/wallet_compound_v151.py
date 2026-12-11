"""1.5.1 (owner 2026-12-11): per-wallet compounding. The buy limit of a wallet = (seed + the wallet's accumulated realized NET profit) / max positions.
Decision 1 of the owner ("what if the net profit is negative") is ON HOLD: until it is decided a loss never lowers the limit below the configured seed (NEGATIVE_REDUCES = False).
This module only holds the pure rule and the sidecar file that remembers each wallet's CONFIGURED seed (the engine's own seed field carries seed + profit, so a restart or a
settings change must still know the configured part: the cash is never changed by compounding, the profit is already in the cash)."""
import json
import os
import threading
import time
from pathlib import Path

NEGATIVE_REDUCES = False
FILE = "wallet_compound_v151.json"
_LOCK = threading.Lock()


def extra_won(realized, negative_reduces=None):
    """Whole won added to the seed: floor of the realized net profit; a loss counts only when NEGATIVE_REDUCES."""
    neg = NEGATIVE_REDUCES if negative_reduces is None else negative_reduces
    try:
        value = float(realized)
    except (TypeError, ValueError):
        return 0
    if value != value:
        return 0
    if value < 0 and not neg:
        return 0
    return int(value // 1)


def effective_seed(base_seed, realized):
    return int(base_seed) + extra_won(realized)


def per_symbol_limit(base_seed, realized, max_positions, floor=10_000):
    return max(int(floor), effective_seed(base_seed, realized) // max(1, int(max_positions)))


def _path(root):
    return Path(root) / FILE


def load(root):
    try:
        data = json.loads(_path(root).read_text("utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(root, wallet, base_seed, extra):
    with _LOCK:
        data = load(root)
        data[wallet] = {"base_seed": int(base_seed), "extra": int(extra), "at": int(time.time())}
        tmp = _path(root).with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf8")
        os.replace(tmp, _path(root))


def base_of(root, wallet, engine_seed):
    """The configured seed of a wallet: the remembered one, else the engine's own seed (no compounding was applied before)."""
    row = load(root).get(wallet)
    try:
        return int(row["base_seed"])
    except (TypeError, KeyError, ValueError):
        return int(float(engine_seed))
