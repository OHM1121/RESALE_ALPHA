"""Once a day: does Kiwoom's own account of the day agree with ours? Differences go to 오류 기록."""
import datetime as dt

from . import signals as S


class Audit:
    """Part of Trader."""

    def audit(self):
        b, t = self.brokers["stock"], dt.datetime.fromtimestamp(self.now(), S.KST)
        if not b.ready() or not hasattr(b, "diary") or self.now() < self.try_at.get("audit", 0):
            return
        last = t.date() if (t.hour, t.minute) >= (20, 10) else t.date() - dt.timedelta(days=1)      # after the last session; what was missed is done the next time the program runs
        done, days = self.get("audited", ""), {}
        for o in self.q("SELECT symbol,side,filled,avg,cost,gain,sent FROM orders WHERE market='stock' AND filled>0"):
            d = self.day(o["sent"])
            if done < d.isoformat() <= last.isoformat() and (last - d).days < 50:      # Kiwoom keeps two months
                days.setdefault(d, {}).setdefault(o["symbol"], []).append(o)
        for d in sorted(days):
            self.try_at["audit"] = self.now() + 600
            try:
                real = b.diary(d.strftime("%Y%m%d"))
            except Exception as e:
                return self.say("stock", "키움 매매일지를 읽지 못해 손익 대조를 미룸: " + (str(e)[:80] or type(e).__name__))
            for c, rows in sorted(days[d].items()):
                self.check_day(d, c, rows, real.get(c, (0,) * 6))
            self.put("audited", d.isoformat())
        if last.isoformat() > self.get("audited", ""):
            self.put("audited", last.isoformat())

    def check_day(self, d, code, rows, real):
        name = (self.q("SELECT name FROM positions WHERE symbol=? LIMIT 1", code) or [[code]])[0][0]
        bought, sold = (sum(o["filled"] for o in rows if o["side"] == s) for s in ("BUY", "SELL"))
        paid, got = (sum(o["filled"] * o["avg"] for o in rows if o["side"] == s) for s in ("BUY", "SELL"))
        if real[0] < bought - 1e-9 or real[2] < sold - 1e-9:
            return self.say("stock", "%s %s: 키움 매매일지(산 %g주, 판 %g주)가 기록(산 %g주, 판 %g주)보다 적음" % (d, name, real[0], real[2], bought, sold))
        if real[0] > bought + 1e-9 or real[2] > sold + 1e-9:
            return                                           # the owner traded the same stock by hand: the two cannot be told apart
        b = self.brokers["stock"]
        ours = (paid + got) * b.FEE + got * b.TAX
        for what, a, c, slack in (("산 금액", real[1], paid, max(10, paid * 1e-4)), ("판 금액", real[3], got, max(10, got * 1e-4)), ("수수료와 세금", real[4], ours, max(50, ours * 0.1))):
            if abs(abs(a) - c) > slack:
                self.say("stock", "%s %s: %s이 키움 %s원, 기록 %s원으로 다름" % (d, name, what, format(round(abs(a)), ","), format(round(c), ",")))
