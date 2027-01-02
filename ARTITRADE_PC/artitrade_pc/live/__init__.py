"""The real-account half of the 실전 edition. Runs inside the engine worker; `start(ledger, home, keys)` is called once after the engine is up."""
import queue
import threading
import time

_T = _N = None


def prepare():
    """Before the engine starts: our order and balance notices join its real-time connection."""
    global _N
    from .notices import Notices, share
    import d_live
    if _N is None:
        _N = Notices()
        share(d_live.LivePaperRunner, _N)


def start(ledger, home, keys):
    global _T
    from .brokers import Bybit, Kiwoom, Upbit
    from .trader import Trader
    if _T is None:
        k = lambda n: keys.get(n, "")
        shared = _one_token()
        _T = Trader(home, ledger, {"stock": Kiwoom(k("kiwoom_key"), k("kiwoom_secret"), shared=shared), "coin": Upbit(k("upbit_access"), k("upbit_secret")), "perp": Bybit(k("bybit_key"), k("bybit_secret"))}, drop=_dropper(), tell=_follow_cash, notices=_N)
        _T.prices = _backup(Kiwoom(k("kiwoom_key"), k("kiwoom_secret"), shared=shared), ledger, _T); _T.start()
    return _T


def new_keys(keys):
    """Keys saved while the program runs are used at once (owner 2027-01-02: saving a key closed and reopened the program). The next reading of the account checks that it is the one our holdings are in."""
    from .brokers import Bybit, Upbit
    if _T is None: return None
    k = lambda n: keys.get(n, "")
    return _T.rekey({"coin": Upbit(k("upbit_access"), k("upbit_secret")), "perp": Bybit(k("bybit_key"), k("bybit_secret"))})


def _follow_cash(wons):
    import android_operation_bridge as ops
    return ops.follow_cash(wons)


def _backup(broker, ledger, trader):
    """Prices by question for held stocks the feed is silent about; a client and a thread of its own, so orders never wait for it."""
    import real_fill_v0440 as R
    from .prices import Prices
    def where():
        v = trader.venue("stock", "SELL")
        return v if v == "KRX" or v == "NXT" and time.gmtime(trader.now() + 32400).tm_hour >= 16 else ""      # the strategies do not sell before 09:00

    def late(code):
        return bool((trader.facts.get((trader.day(trader.now()), code)) or {}).get("nxt"))
    return Prices(broker, ledger, R.quiet, R.give, where, trader.now, late)


def _dropper():
    """Ending a holding of the engine may take seconds (it asks for a quote), so it has a thread of its own: orders never wait for it."""
    todo = queue.Queue()

    def work():
        import real_fill_v0440 as R
        while True:
            item = todo.get()
            try:
                R.release(*item)
            except Exception:                                # asked again a minute later
                time.sleep(1)
    threading.Thread(target=work, name="live-tidy", daemon=True).start()
    return lambda *item: todo.put(item) if todo.qsize() < 50 else None


def force(request):
    return _T is not None and _T.force(request.get("strategy"), request.get("position_id"), str(request.get("code") or ""), float(request.get("percent") or 0))


def _one_token():
    """Kiwoom may end a token when another one is issued for the same key, so quotes, the real-time feed and orders all use the engine's shared one."""
    from at_close_bridge import invalidate_shared_token, shared_access_token
    import android_live_bridge as old
    from .brokers import Kiwoom

    def access_token(self):                                  # the engine's own account reader used to fetch a token for itself
        return shared_access_token(self.key, self.secret, Kiwoom(self.key, self.secret)._issue, reason="ACCOUNT_READ")
    old.KiwoomBroker.access_token = access_token
    return shared_access_token, invalidate_shared_token


def stop():
    global _T
    if _T is not None:
        _T.halt.set(); _T.withdraw_waiting(); _T = None


def show(records):
    """The records every screen reads, with the engine's own fills replaced by the real ones."""
    from .overlay import apply
    return apply(records, _T)
