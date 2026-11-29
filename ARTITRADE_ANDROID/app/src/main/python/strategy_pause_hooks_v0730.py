"""0.7.3: the native NEW-ENTRY functions consult `strategy_pause_v0730`. Exits and holdings are never touched.

Every wrapper is a thin gate in front of the unchanged native function and fails open (an unexpected error inside the gate lets the native function run).
Entry points covered (all new-entry paths of the 8 strategies; see docs/artitrade/DEPENDENCY_MAP.md 0.7.3):
  coin   reference : CoinLedger.record_candidate (no waiting order is created), CoinLedger._buy (an old waiting order is cancelled instead of filling)
  coin   ma        : the same two methods on MACoinLedger, plus the candidate scan in ma_v067_coin_runtime (frame filter) and its `buy`
  coin/stock trend : TrendWalletV054.buy and the frame loop of market_trend_1118_runtime (a stopped frame is filtered out BEFORE the best frame is chosen)
  stock  at        : D19PaperEngine._enqueue_signals (waiting rows of a stopped frame are cancelled), _choose_orders (filtered), _buy_limit_depth, PaperEngine._buy_if_touch
  stock  ma        : the frame loop of ma_v067_stock_runtime
  stock  close     : at_close_engine.PaperEngine.open
  stock  gmo       : Preplanner._entry_authorized (no new plan, ladder rung or order step)
"""
from __future__ import annotations

import strategy_pause_v0730 as pause

REASON = "STRATEGY_PAUSED_V0730"
_INSTALLED = False


# ------------------------------------------------------------------ coin ledgers
def _coin_strategy(ledger):
    try:
        from coin_ma_engine import MACoinLedger
        return "ma" if isinstance(ledger, MACoinLedger) else "reference"
    except Exception:
        return "reference"


def cancel_waiting_order(ledger, c, order, at, text="전략 운영 중단: 매수대기 취소"):
    """Cancel ONE unfilled waiting order inside an open transaction; the candidate evidence stays."""
    changed = c.execute("UPDATE orders SET status='CANCELLED' WHERE id=? AND status='PENDING'", (order["id"],))
    if changed.rowcount:
        row = c.execute("SELECT id FROM candidates WHERE tf=? AND market=? AND ref_at=?",
                        (order["tf"], order["market"], order["ref_at"])).fetchone()
        if row:
            try:
                ledger._decision(c, row["id"], order["tf"], order["market"], at, REASON, text)
            except Exception:
                pass
    return bool(changed.rowcount)


def cancel_coin_waiting(strategy, frames):
    """Cancel every waiting coin order of the stopped frames now (the book path would only do it on the next book of that coin)."""
    try:
        import android_live_bridge as core
        from datetime import datetime, timedelta, timezone
        rt = getattr(core, "_RUNTIME", None)
        runner = getattr(rt, "coin_runner", None)
        ledger = getattr(runner, "ma_ledger" if strategy == "ma" else "ledger", None)
        if ledger is None:
            return 0
        now = datetime.now(timezone(timedelta(hours=9)))
        n = 0
        with ledger.lock, ledger.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            for tf in frames:
                for order in c.execute("SELECT * FROM orders WHERE status='PENDING' AND tf=?", (tf,)).fetchall():
                    n += 1 if cancel_waiting_order(ledger, c, order, now) else 0
        return n
    except Exception:
        return 0


def _on_stop(market, strategy, frame):
    if market != "coin" or strategy not in ("reference", "ma"):
        return
    frames = pause.CATALOG["coin"][strategy][1] if frame == pause.ALL else (frame,)
    cancel_coin_waiting(strategy, frames)


# ------------------------------------------------------------------ install
def install():
    """Wrap the native entry functions once. Safe to call repeatedly."""
    global _INSTALLED
    if _INSTALLED:
        return
    pause.add_pause_listener(_on_stop)
    failed = []
    for step in (_install_coin, _install_trend_wallet, _install_stock_at, _install_stock_close, _install_gmo):
        try:
            step()
        except Exception as exc:  # one missing module must not leave the others ungated
            failed.append(step.__name__ + ":" + type(exc).__name__)
    pause._STATE["install_failed"] = failed
    _INSTALLED = True


def _install_coin():
    import d_upbit
    ledger = d_upbit.CoinLedger
    native_record = ledger.record_candidate
    native_buy = ledger._buy

    def record_candidate(self, record, name, now=None):
        try:
            frame = record.get("frame")
            strategy = _coin_strategy(self)
            if pause.is_paused("coin", strategy, frame):
                pause.note_block("coin", strategy, frame, "candidate")
                return False
        except Exception:
            pass
        return native_record(self, record, name, now)

    def _buy(self, c, order, book, seen, amount_available):
        try:
            strategy = _coin_strategy(self)
            if pause.is_paused("coin", strategy, order["tf"]):
                from datetime import datetime, timedelta, timezone
                cancel_waiting_order(self, c, order, datetime.now(timezone(timedelta(hours=9))))
                pause.note_block("coin", strategy, order["tf"], "fill")
                return 0
        except Exception:
            pass
        return native_buy(self, c, order, book, seen, amount_available)

    ledger.record_candidate = record_candidate
    ledger._buy = _buy


def _install_trend_wallet():
    from market_trend_wallet_v054 import TrendWalletV054
    native = TrendWalletV054.buy

    def buy(self, market, frame, symbol, name, ask, ask_size, at, bar_key, rsi20_live):
        try:
            if pause.is_paused(market, "trend", frame):
                pause.note_block(market, "trend", frame, "buy")
                return None, REASON
        except Exception:
            pass
        return native(self, market, frame, symbol, name, ask, ask_size, at, bar_key, rsi20_live)

    TrendWalletV054.buy = buy


def cancel_v19_waiting(engine, c, now):
    """Cancel the waiting stock-AT rows of every stopped frame inside the caller's transaction."""
    frames = pause.stopped_frames("stock", "at")
    if not frames:
        return 0
    if pause.ALL in frames:
        frames = pause.CATALOG["stock"]["at"][1]
    n = 0
    for tf in frames:
        for row in c.execute("SELECT signal_id,code FROM v19_orders WHERE tf=? AND status='PENDING'", (tf,)).fetchall():
            c.execute("UPDATE v19_orders SET status='CANCELLED_STRATEGY_PAUSED_V0730' WHERE signal_id=? AND status='PENDING'",
                      (row["signal_id"],))
            c.execute("UPDATE signals SET decision='EXCLUDED_STRATEGY_PAUSED_V0730' WHERE id=? AND decision IN ('NEW','SELECTED')",
                      (row["signal_id"],))
            try:
                engine._log(c, now, row["code"], "V0730_STRATEGY_PAUSED_CANCELLED",
                            {"tf": tf, "no_changes_to_holdings_cash_or_executions": True})
            except Exception:
                pass
            n += 1
    return n


def _install_stock_at():
    import d_engine
    import d_v19_portfolio
    d19 = d_v19_portfolio.D19PaperEngine
    native_enqueue = d19._enqueue_signals
    native_choose = d19._choose_orders
    native_depth = d19._buy_limit_depth
    native_legacy = d_engine.PaperEngine._buy_if_touch

    def enqueue(self, c, now):
        try:
            # 0.7.8: a NEW signal of a stopped frame never becomes a waiting order (before: created and cancelled again every cycle).
            frames = pause.stopped_frames("stock", "at")
            if frames:
                frames = pause.CATALOG["stock"]["at"][1] if pause.ALL in frames else frames
                for tf in frames:
                    c.execute("UPDATE signals SET decision='EXCLUDED_STRATEGY_PAUSED_V0730' WHERE tf=? AND decision='NEW'", (tf,))
        except Exception:
            pass
        result = native_enqueue(self, c, now)
        try:
            cancel_v19_waiting(self, c, now)
        except Exception:
            pass
        return result

    def choose(self, c, code, now, venue):
        rows = native_choose(self, c, code, now, venue)
        try:
            return [r for r in rows if not pause.is_paused("stock", "at", r["tf"])]
        except Exception:
            return rows

    def depth(self, c, row, when, venue, observed_trade_price, observed_trade_qty=0):
        try:
            if pause.is_paused("stock", "at", row["tf"]):
                pause.note_block("stock", "at", row["tf"], "fill")
                return False, REASON
        except Exception:
            pass
        return native_depth(self, c, row, when, venue, observed_trade_price, observed_trade_qty)

    def legacy(self, c, tf, minute, at):
        try:
            if pause.is_paused("stock", "at", tf):
                pause.note_block("stock", "at", tf, "fill")
                return None
        except Exception:
            pass
        return native_legacy(self, c, tf, minute, at)

    d19._enqueue_signals = enqueue
    d19._choose_orders = choose
    d19._buy_limit_depth = depth
    d_engine.PaperEngine._buy_if_touch = legacy


def _install_stock_close():
    import at_close_engine
    engine = getattr(at_close_engine, "PaperEngine", None)
    if engine is None or not hasattr(engine, "open"):
        return
    native = engine.open

    def open_(self, strategy, rank, signal_id, ask, ask_qty, feature):
        try:
            if pause.is_paused("stock", "close", None):
                pause.note_block("stock", "close", None, "buy")
                return False, REASON
        except Exception:
            pass
        return native(self, strategy, rank, signal_id, ask, ask_qty, feature)

    engine.open = open_


def _install_gmo():
    import gmo_d1_preplan_v097 as gmo
    planner = gmo.Preplanner
    native = planner._entry_authorized

    def entry_authorized(self):
        try:
            if pause.is_paused("stock", "gmo", None):
                pause.note_block("stock", "gmo", None, "entry")
                return False
        except Exception:
            pass
        return native(self)

    planner._entry_authorized = entry_authorized
