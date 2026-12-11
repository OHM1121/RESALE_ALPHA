"""1.5.1: per-wallet compounding (limit = (seed + realized net profit) / max positions); cash is never changed by it."""
import sys, types
from dataclasses import dataclass
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1] / "app/src/main/python"))
import wallet_compound_v151 as wc  # noqa: E402


def test_pure_rule_floor_and_loss_on_hold():
    assert wc.extra_won(250_000.9) == 250_000
    assert wc.extra_won(-80_000) == 0                       # decision 1 on hold: a loss does not lower the limit
    assert wc.extra_won(-80_000, negative_reduces=True) == -80_000
    assert wc.extra_won(float("nan")) == 0 and wc.extra_won(None) == 0
    assert wc.per_symbol_limit(2_000_000, 400_000, 4) == 600_000
    assert wc.per_symbol_limit(2_000_000, -1_900_000, 4, ) == 500_000   # held at the seed share
    assert wc.per_symbol_limit(40_000, 0, 4) == 10_000                   # minimum


def test_sidecar_roundtrip(tmp_path):
    assert wc.base_of(tmp_path, "w", 123456.0) == 123456
    wc.remember(tmp_path, "w", 2_000_000, 300_000)
    assert wc.base_of(tmp_path, "w", 2_300_000.0) == 2_000_000


def _bridge_available():
    try:
        import android_operation_bridge  # noqa: F401
        return True
    except Exception:
        return False


def test_gmo_wallet_follows_profit_and_cash_is_untouched(tmp_path):
    import pytest
    if not _bridge_available():
        pytest.skip("vendor core not in this environment")
    import android_operation_bridge as ob

    @dataclass(frozen=True)
    class Settings:
        seed: float = 2000000
        max_positions: int = 4
        fraction_per_position: float = 0.25

    class Engine:
        def __init__(self):
            self.cfg = Settings(); self.cash = 2_000_000.0; self.realized = 0.0

    persisted = []
    gmo = types.SimpleNamespace(engine=Engine(), _persist=lambda force=False: persisted.append(1))
    import threading
    gmo._lock = threading.RLock()
    rt = types.SimpleNamespace(root=tmp_path, stock_runner=types.SimpleNamespace(gmo=gmo))
    cfg = {"seed": 2_000_000, "max_positions": 4}
    ob._apply_gmo(rt, cfg)
    assert gmo.engine.cfg.seed == 2_000_000
    gmo.engine.realized = 300_000.0; gmo.engine.cash += 300_000.0          # a profitable sale: the profit is already in cash
    assert "stock.gmo" in ob.refresh_compounding(rt)
    assert gmo.engine.cfg.seed == 2_300_000 and gmo.engine.cash == 2_300_000.0
    assert ob.refresh_compounding(rt) == {}                                 # nothing changed
    ob._apply_gmo(rt, cfg)                                                  # a restart / re-apply of the same settings
    assert gmo.engine.cash == 2_300_000.0 and gmo.engine.cfg.seed == 2_300_000
    ob._apply_gmo(rt, {"seed": 3_000_000, "max_positions": 4})              # the owner raises the configured seed by 1,000,000
    assert gmo.engine.cash == 3_300_000.0 and gmo.engine.cfg.seed == 3_300_000
    gmo.engine.realized = -50_000.0
    ob.refresh_compounding(rt)
    assert gmo.engine.cfg.seed == 3_000_000                                  # loss on hold: back to the configured seed, not below


def test_close_betting_limit_follows_profit_seed_and_cash_stay(tmp_path):
    import pytest
    if not _bridge_available():
        pytest.skip("vendor core not in this environment")
    import android_operation_bridge as ob
    import at_close_store

    class Store:
        def __init__(self): self.s = {"CLOSE": {"seed": 2_000_000, "max_positions": 4, "max_symbol_won": 500_000, "enabled": 1}}; self.w = {"CLOSE": {"realized": 0}}
        def settings(self): return self.s
        def wallets(self): return self.w
        def update_setting(self, st, seed, mp, lim, en): self.s[st] = {"seed": seed, "max_positions": mp, "max_symbol_won": lim, "enabled": en}
    rt = types.SimpleNamespace(root=tmp_path, close_store=Store(), stock_runner=types.SimpleNamespace(gmo=None))
    ob.refresh_compounding(rt)
    assert rt.close_store.s["CLOSE"]["max_symbol_won"] == 500_000
    rt.close_store.w["CLOSE"]["realized"] = 200_000
    out = ob.refresh_compounding(rt)
    assert out.get("stock.close") == {"per_symbol_limit": 550_000}
    assert rt.close_store.s["CLOSE"]["seed"] == 2_000_000                  # the wallet seed (and so its cash) is untouched
    ob._apply_close(rt, {"seed": 2_000_000, "max_positions": 5})
    assert rt.close_store.s["CLOSE"]["max_symbol_won"] == 440_000
