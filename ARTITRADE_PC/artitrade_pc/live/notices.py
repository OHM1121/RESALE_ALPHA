"""What Kiwoom tells by itself: our orders (00), our holdings (04), the market's hours (0s) and halted stocks (1h).

They travel on the engine's one real-time connection (Kiwoom keeps one per key). Nothing here is needed to trade: when no notice comes, the order handler asks as before.
Fields and codes: official specification github.com/Kiwoom-Securities/Kiwoom-REST-API (read 2027-01-02)."""
import asyncio, datetime as dt, json, re, threading, time

KST = dt.timezone(dt.timedelta(hours=9))
GROUP, TYPES = "5", ["00", "04", "0s", "1h"]
OURS = re.compile(r'"type"\s*:\s*"(?:00|04|0s|1h)"')
REPLY = re.compile(r'"trnm"\s*:\s*"(?:REG|REMOVE)"')


def num(v):
    try:
        return float(str(v or "0").replace(",", "").strip().lstrip("+-") or 0)
    except ValueError:
        return 0.0


def code_of(v):
    return re.sub(r"^[AJQ](?=[0-9A-Z]{6}$)", "", str(v or "").strip().split("_")[0])


class Notices:
    def __init__(self, clock=time.time):
        self.now, self.lock, self.wake = clock, threading.Lock(), threading.Event()
        self.orders, self.stock, self.halts, self.hours, self.heard, self.alive_at = [], {}, {}, ("", ""), False, 0.0

    def frame(self, raw):
        """One message of the connection, as text."""
        self.alive_at = self.now()
        if not OURS.search(raw):
            return
        for d in json.loads(raw).get("data") or []:
            v = d.get("values") if isinstance(d, dict) else None
            if isinstance(v, dict):
                self.take(str(d.get("type")), v)

    def take(self, kind, v):
        today = dt.datetime.fromtimestamp(self.now(), KST)
        with self.lock:
            if kind == "00":
                self.orders.append({"no": str(v.get("9203") or "").lstrip("0"), "of": str(v.get("904") or "").lstrip("0"), "code": code_of(v.get("9001")), "state": str(v.get("913") or ""), "sell": str(v.get("907")) == "1",
                                    "qty": num(v.get("900")), "left": num(v.get("902")), "won": num(v.get("903")), "sor": str(v.get("2136") or "").upper() == "Y"})
            elif kind == "04":
                self.stock[code_of(v.get("9001"))] = (num(v.get("930")), num(v.get("933")), num(v.get("10")))
            elif kind == "0s":
                if str(v.get("215")) in ("0", "2", "3", "4", "8", "9"):      # the regular session; the other letters are NXT, futures and after-hours
                    self.hours = (today.date().isoformat(), str(v["215"]))
            elif kind == "1h":
                c, end = code_of(v.get("9001")), str(v.get("1224") or "").zfill(6)
                try:
                    until = today.replace(hour=int(end[:2]), minute=int(end[2:4]), second=int(end[4:6]), microsecond=0).timestamp()
                except ValueError:
                    until = 0
                if str(v.get("9068")) == "1" and until <= self.now():
                    until = self.now() + 130                 # no release time given: two minutes and the auction's random end
                self.halts[c] = min(until, self.now() + 600)
        if kind in ("00", "04"):
            self.wake.set()

    def drain(self):
        with self.lock:
            out, self.orders, held, self.stock = self.orders, [], self.stock, {}
        return out, held

    def halted(self, code):
        return self.halts.get(code, 0) > self.now()

    def session(self):
        """The regular session's last notice of today ("0" before the opening, "3" open, "2" closing soon, "4"/"8"/"9" closed) or "". """
        day, state = self.hours
        return state if day == dt.datetime.fromtimestamp(self.now(), KST).date().isoformat() else ""

    def alive(self):
        return self.heard and self.now() - self.alive_at < 90


def share(runner_class, notices):
    """Asks for the four notices on the engine's own connection. The replies to OUR request never reach the engine: to it a refused request means a broken price feed."""
    first = runner_class._register_subscriptions

    async def register(self, ws, *a, **k):
        if not getattr(ws, "_artitrade_notices", False):
            tap(ws, notices)
        await first(self, ws, *a, **k)
        if not ws._artitrade_asked:
            ws._artitrade_asked = True
            await ws.send(json.dumps({"trnm": "REG", "grp_no": GROUP, "refresh": "1", "data": [{"item": [""], "type": [t]} for t in TYPES]}))
    runner_class._register_subscriptions = register


def tap(ws, notices):
    receive, send, asked = ws.recv, ws.send, []              # asked: the groups of the requests not answered yet; an answer may come without its group, but they come in order
    notices.heard = False

    async def out(data, *a, **k):
        if isinstance(data, str) and REPLY.search(data):
            asked.append(str(json.loads(data).get("grp_no")))
        return await send(data, *a, **k)

    async def recv(*a, **k):
        while True:
            raw = await receive(*a, **k)
            try:
                s = raw if isinstance(raw, str) else raw.decode("utf-8")
                if REPLY.search(s):
                    d = json.loads(s); g = str(d.get("grp_no") or "")
                    if g in asked:
                        asked.remove(g)
                    elif not g and asked:
                        g = asked.pop(0)
                    if g == GROUP:
                        notices.heard = str(d.get("return_code", "0")) == "0"
                        continue
                notices.frame(s)
            except asyncio.CancelledError:
                raise
            except Exception as e:                           # a notice that cannot be read must not touch the price feed
                print("notice:", type(e).__name__, str(e)[:120])
            return raw
    ws.recv, ws.send, ws._artitrade_notices, ws._artitrade_asked = recv, out, True, False
