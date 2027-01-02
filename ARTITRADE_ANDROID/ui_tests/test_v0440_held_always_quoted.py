"""0.4.4: a held stock that left the ranking stays in the price feed (두산밥캣, 크라우드웍스: never sold)."""
import sqlite3, threading, types, unittest

import held_stock_pins_v0440 as H


class Store:
    def __init__(self, *rows):
        self.cx = sqlite3.connect(":memory:"); self.cx.execute("CREATE TABLE stocks(code,market,name)"); self.cx.executemany("INSERT INTO stocks VALUES(?,?,?)", rows)
    def connect(self): return self.cx


def pos(symbol, qty=5, market="stock", **more):
    p = types.SimpleNamespace(symbol=symbol, qty=qty, market=market); p.__dict__.update(more); return p


def runner(*stocks, gmo=(), watch=(), ranked=None):
    return types.SimpleNamespace(market_map=ranked or {}, store=Store(*stocks), gmo=types.SimpleNamespace(holding_codes=lambda: frozenset(gmo), watchlist=lambda: list(watch)))


def trend(*positions): return types.SimpleNamespace(lock=threading.RLock(), _positions={i: p for i, p in enumerate(positions)})


class Held(unittest.TestCase):
    def test_a_holding_outside_the_ranking_is_found_in_the_table(self):
        r = runner(("241560", "KOSPI", "두산밥캣"), ("355390", "KOSDAQ", "크라우드웍스"))
        self.assertEqual(H.held_stock_pins(r, {}, trend(pos("241560"), pos("355390"), pos("000001", 0), pos("KRW-BTC", 1, "coin"))), {"241560": ("KOSPI", "두산밥캣"), "355390": ("KOSDAQ", "크라우드웍스")})
    def test_a_holding_nobody_knows_is_still_taken(self):
        r = runner(); r.store = None
        self.assertEqual(list(H.held_stock_pins(r, {}, trend(pos("999999")))), ["999999"])
    def test_supply_demand_holdings_too_and_known_names_win(self):
        r = runner(("039030", "KOSDAQ", "이오테크닉스"), gmo=["039030"], ranked={"005930": ("KOSPI", "삼성전자")})
        self.assertEqual(H.held_stock_pins(r, {"1": ("KOSPI", "x")}, trend(pos("005930"))), {"1": ("KOSPI", "x"), "005930": ("KOSPI", "삼성전자"), "039030": ("KOSDAQ", "이오테크닉스")})
    def test_when_all_places_are_taken_a_candidate_gives_way_never_a_holding(self):
        full = {"%06d" % i: ("KOSPI", "x") for i in range(200)}; r = runner(("241560", "KOSPI", "두산밥캣"), watch=["000150"])
        out = H.held_stock_pins(r, dict(full), trend(pos("241560"))); self.assertEqual((len(out), "241560" in out, "000150" in out), (200, True, False))
    def test_the_feed_uses_it(self):
        import inspect, market_trend_runtime_v043 as R
        self.assertIn("return held_stock_pins(", inspect.getsource(R))


if __name__ == "__main__": unittest.main()
