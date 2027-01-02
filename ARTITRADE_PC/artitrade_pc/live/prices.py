"""실전: prices for what is held when the real-time feed says nothing (owner 2027-01-02).

Fixed targets and stops wait at the exchange and need no price here. What moves with the price (trailing sales), the holding limits, and a stop the price jumped over are decided by the program:
without a price it decides nothing. So a held stock without a trade for a few seconds is asked for at Kiwoom (ka10095: many stocks in one question) and the strategies judge that price by their own rules."""
import queue
import threading
import time

from . import signals as S
from .brokers import Refused

QUIET_S = 5.0       # this long without a trade of the stock: ask
EVERY_S = 5.0
SIZE = 30           # stocks in one question


class Prices:
    def __init__(self, broker, ledger, quiet, give, where, clock=time.time, late=lambda code: False):
        """`where()`: "KRX", "NXT" (after the close) or "". `late(code)`: traded at NXT too."""
        self.b, self.ledger, self.quiet, self.give, self.where, self.now, self.late, self.sold = broker, ledger, quiet, give, where, clock, late, queue.SimpleQueue()
        self.last, self.failed, self.why = {}, 0.0, ""       # {code: (price, asked at)}; since when nothing could be read

    def met(self, code, price):
        """The exchange sold at a waiting target: that price was there, whether the feed told it or not."""
        self.sold.put((code, price))

    def look(self):
        while not self.sold.empty():
            code, price = self.sold.get()
            self.give({code: (price, price, price)})
        where = self.where()
        if not self.b.ready() or not where:
            self.failed = 0.0
            return 0
        held = {v[2] for v in S.still_open(self.ledger).values() if v[4] == "stock" and (where == "KRX" or self.late(v[2]))}
        silent = sorted(self.quiet(held, QUIET_S)) if held else []
        if not silent:
            self.failed = 0.0
            return 0
        got, at = {}, self.now()
        try:
            for i in range(0, len(silent), SIZE):
                part = silent[i:i + SIZE]
                try:
                    got.update(self.b.prices(part, where))
                except Refused:                              # one stock it does not know must not cost the others theirs
                    if len(part) == 1:
                        raise
                    bad = None
                    for c in part:
                        try:
                            got.update(self.b.prices([c], where))
                        except Refused as e:
                            bad = e
                    if bad and not got:
                        raise bad
        except Exception as e:
            self.failed, self.why = self.failed or self.now(), str(e)[:80] or type(e).__name__
            if not got:
                return 0
        else:
            self.failed = 0.0
        self.last.update({c: (v[0], at) for c, v in got.items()})
        self.give(got)
        return len(got)

    def price(self, code):
        """(price, when it was asked for); (0, 0) when that is too long ago."""
        p, at = self.last.get(code, (0, 0))
        return (p, at) if self.now() - at < 20 else (0, 0)

    def trouble(self):
        """Neither the feed nor the question brings prices for a minute."""
        return self.why if self.failed and self.now() - self.failed > 60 else ""

    def start(self, halt):
        def work():
            while not halt.wait(EVERY_S):
                try:
                    self.look()
                except Exception as e:
                    self.failed, self.why = self.failed or self.now(), type(e).__name__
        threading.Thread(target=work, name="live-prices", daemon=True).start()
