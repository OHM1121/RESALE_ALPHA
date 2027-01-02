"""The real accounts. Two kinds of failure are kept apart: Refused = the exchange said no, nothing is in the market; Unclear = nobody knows, so it is never sent again until it is looked up."""
import datetime as dt, hashlib, hmac, base64, json, re, threading, time, uuid
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal as D
from urllib.parse import urlencode


class Refused(Exception):
    pass


class Unclear(Exception):
    pass


# KRX price units (2023-01-25) and Upbit KRW units (2025-07-31, https://docs.upbit.com/kr/docs/krw-market-info)
STOCK = [(D(a), D(b)) for a, b in ((500000, 1000), (200000, 500), (50000, 100), (20000, 50), (5000, 10), (2000, 5), (0, 1))]
COIN = [(D(a), D(b)) for a, b in (("1000000", "1000"), ("500000", "500"), ("100000", "100"), ("50000", "50"), ("10000", "10"), ("5000", "5"), ("100", "1"), ("10", "0.1"), ("1", "0.01"), ("0.1", "0.001"),
                                  ("0.01", "0.0001"), ("0.001", "0.00001"), ("0.0001", "0.000001"), ("0.00001", "0.0000001"), ("0", "0.00000001"))]


def tick(price, table, up=False):
    p = D(str(price))
    unit = next(u for low, u in table if p >= low)
    return (p / unit).to_integral_value(ROUND_CEILING if up else ROUND_FLOOR) * unit


def text(d):
    s = format(D(str(d)) if not isinstance(d, D) else d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def _n(v):
    try:
        return float(str(v or "0").replace(",", "").strip().lstrip("+-") or 0)      # Kiwoom pads with zeros and may write "--123"
    except ValueError:
        return 0.0


def _signed(v):
    """A won amount with its sign ("-00000005000"); missing = 0."""
    return -_n(v) if str(v or "").strip().startswith("-") else _n(v)


KST = dt.timezone(dt.timedelta(hours=9))


def _code(v):
    """"A005930" / "005930_NX" -> "005930"."""
    return re.sub(r"^[AJQ](?=[0-9A-Z]{6}$)", "", str(v or "").strip().split("_")[0])


class Kiwoom:
    """Orders and balances only; prices come from the engine's own feed. venue: KRX in the regular session, NXT before and after it (there market orders are refused).
    Fields, paging and error codes: the official specification github.com/Kiwoom-Securities/Kiwoom-REST-API (read 2027-01-02)."""
    TOKEN_BAD, TOO_MANY = ("8003", "8005", "8031", "8103"), ("1687", "1700", "1701", "1702")      # both are answers of the gateway: an order that got one never reached the market
    HOST, FEE, TAX, TABLE, MIN = "https://api.kiwoom.com", 0.00015, 0.0020, STOCK, 1
    GAP = {"kt00001": 1.15, "kt00018": 1.15, "kt00009": 1.15, "ka10075": 1.15}

    def __init__(self, key, secret, session=None, shared=None):
        """`shared`: (shared_access_token, invalidate_shared_token) of the engine."""
        self.key, self.secret, self.token, self.until, self.last, self.lock, self.shared = key, secret, "", 0, {}, threading.RLock(), shared
        if session is None:
            import requests
            session = requests.Session()
        self.s = session

    def ready(self):
        return bool(self.key and self.secret)

    def _token(self):
        if not self.token or time.time() > self.until:
            if self.shared:                                  # one token for the whole program: a second one may end the first (engine quotes, real-time feed)
                self.token, self.until = self.shared[0](self.key, self.secret, self._issue, reason="LIVE_ORDERS"), time.time() + 20
            else:
                self.token, self.until = self._issue()
                self.until -= 600
        return self.token

    def _issue(self):
        d = self.s.post(self.HOST + "/oauth2/token", json={"grant_type": "client_credentials", "appkey": self.key, "secretkey": self.secret}, timeout=6).json()      # an HTML page during maintenance: ValueError
        if not d.get("token") or str(d.get("return_code", 0)) != "0":
            raise Refused("키움 접속 실패: " + str(d.get("return_msg") or "")[:120])
        try:
            until = dt.datetime.strptime(str(d.get("expires_dt")), "%Y%m%d%H%M%S").replace(tzinfo=KST).timestamp()
        except ValueError:
            until = time.time() + 6 * 3600
        return str(d["token"]), until

    def _call(self, tr, path, body, page=None):
        """One question or order. Sent again only when the gateway itself turned it away (token, too many requests)."""
        for last in (False, False, True):
            d, code = self._once(tr, path, body, page)
            if code in self.TOKEN_BAD and not last:
                if self.shared:
                    self.shared[1](self.token, "LIVE_" + code)
                self.token = ""
            elif code in self.TOO_MANY and not last:
                time.sleep(0.6)
            elif code:
                raise Refused(str(d.get("return_msg") or "HTTP " + code)[:200])
            else:
                return d

    def _once(self, tr, path, body, page):
        """(answer, error code or ""). A failure BEFORE sending is Refused; after that, without a clear answer, Unclear."""
        with self.lock:
            try:
                token = self._token()
            except Refused:
                raise
            except Exception as e:
                raise Refused("키움 접속 안 됨: " + type(e).__name__)
            time.sleep(max(0.0, self.last.get(tr, 0) + self.GAP.get(tr, 0.25) - time.time()))
            self.last[tr] = time.time()
            try:
                r = self.s.post(self.HOST + path, json=body, timeout=6, headers={"authorization": "Bearer " + token, "api-id": tr, "Content-Type": "application/json;charset=UTF-8", **({"cont-yn": "Y", "next-key": page} if page else {})})
            except Exception as e:
                raise Unclear(type(e).__name__)
            if r.status_code in (401, 429):
                return {}, {401: "8005", 429: "1700"}[r.status_code]
            try:
                d = r.json()
                code = str(d.get("return_code", 0)).lstrip("0")
            except (ValueError, AttributeError):
                raise Unclear("HTTP %d" % r.status_code)
            inside = re.search(r"\[(\d{3,5})|CODE=(\d{3,5})", str(d.get("return_msg") or ""))      # the real code is often only in the text
            if r.status_code >= 500 and not (code and inside):
                raise Unclear("HTTP %d" % r.status_code)
            d["_next"] = r.headers.get("next-key", "") if str(r.headers.get("cont-yn", "")).upper() == "Y" else ""
            return d, ((inside.group(1) or inside.group(2)) if inside else code) if code else ("" if r.status_code < 400 else str(r.status_code))

    def _list(self, tr, body, name):
        """Every page of an account list. A list that does not end is no list: half a list must never pass for the whole."""
        out, page = [], None
        for _ in range(30):
            d = self._call(tr, "/api/dostk/acnt", body, page)
            out += d.get(name) or []
            page = d["_next"]
            if not page:
                return out
        raise Unclear(tr + " 목록이 끝나지 않음")

    def _order(self, tr, code, qty, kind, price, venue, cond=""):
        d = self._call(tr, "/api/dostk/ordr", {"dmst_stex_tp": venue, "stk_cd": code, "ord_qty": str(int(qty)), "ord_uv": price, "trde_tp": kind, "cond_uv": cond})
        no = str(d.get("ord_no") or "").lstrip("0")
        if not no:
            raise Unclear("주문번호 없음")
        return no

    def amount(self, code, qty):
        return D(int(D(str(qty)) + D("0.000001")))

    def price(self, code, p, up=False):
        return tick(p, self.TABLE, up)

    def buy(self, code, qty, limit, ident, venue="KRX", **_):
        return self._order("kt10000", code, qty, "0" if venue == "NXT" else "10", text(limit), venue)      # 보통(IOC): what cannot be bought at once is dropped

    def sell(self, code, qty, ident, limit=0, venue="KRX", rest=False, cond=0, **_):
        if rest and cond:
            return self._order("kt10001", code, qty, "28", text(limit), venue, text(cond))      # 스톱지정가: becomes a sale at `limit` when the last price falls to `cond`
        return self._order("kt10001", code, qty, "0", text(limit), venue) if rest or venue == "NXT" else self._order("kt10001", code, qty, "3", "", venue)      # 시장가: an exit must not miss

    def cancel(self, code, no, venue="KRX"):
        """How many shares were taken back; None = not told."""
        return _n(self._call("kt10003", "/api/dostk/ordr", {"dmst_stex_tp": venue, "orig_ord_no": no.zfill(7), "stk_cd": code, "cncl_qty": "0"}).get("cncl_qty")) or None

    def resting(self):
        """{order number: shares not sold or bought yet} of everything that waits at the exchanges now."""
        out = {}
        for r in self._list("ka10075", {"all_stk_tp": "0", "trde_tp": "0", "stk_cd": "", "stex_tp": "0"}, "oso"):
            for no in {str(r.get(k) or "").lstrip("0") for k in ("ord_no", "orig_ord_no")} - {""}:
                out[no] = out.get(no, 0) + _n(r.get("oso_qty"))
        return out

    def who(self):
        return str(self._call("ka00001", "/api/dostk/acnt", {}).get("acctNo") or "")

    def info(self, code):
        """What the exchange says about the stock today. warn: why it must not be bought, or ""."""
        d = self._call("ka10100", "/api/dostk/stkinfo", {"stk_cd": code})
        state = str(d.get("state") or "") + "|" + str(d.get("auditInfo") or "")
        warn = {"2": "정리매매", "3": "단기과열", "4": "투자위험", "5": "투자경고"}.get(str(d.get("orderWarning") or "0").strip()) or next((w for w in ("거래정지", "관리종목", "정리매매") if w in state), "")
        return {"warn": warn, "nxt": str(d.get("nxtEnable") or "").upper() == "Y", "base": _n(d.get("lastPrice"))}

    def prices(self, codes, venue="KRX"):
        """{code: (last trade, best ask, best bid)} of today; a stock that has not traded today is left out."""
        today, out = time.strftime("%Y%m%d", time.gmtime(time.time() + 32400)), {}
        for r in self._call("ka10095", "/api/dostk/stkinfo", {"stk_cd": "|".join(c + ("_NX" if venue == "NXT" else "") for c in codes)}).get("atn_stk_infr") or []:
            p, ask, bid = (_n(r.get(k)) for k in ("cur_prc", "sel_bid", "buy_bid"))
            if p > 0 and _n(r.get("trde_qty")) > 0 and str(r.get("dt") or today).strip() in ("", today):
                out[_code(r.get("stk_cd"))] = (p, ask, bid)
        return out

    def diary(self, day):
        """Kiwoom's own account of one day: {code: (bought, won, sold, won, fees and tax, profit)}."""
        return {_code(r.get("stk_cd")): tuple(_signed(r.get(k)) for k in ("buy_qty", "buy_amt", "sell_qty", "sell_amt", "cmsn_alm_tax", "pl_amt"))
                for r in self._list("ka10170", {"base_dt": day, "ottks_tp": "2", "ch_crd_tp": "0"}, "tdy_trde_diary")}

    def _orders(self, code, at):
        return self._list("kt00009", {"ord_dt": dt.datetime.fromtimestamp(at or time.time(), KST).strftime("%Y%m%d"), "stk_bond_tp": "1", "mrkt_tp": "0", "sell_tp": "0", "qry_tp": "0", "stk_cd": code,
                                      "fr_ord_no": "", "dmst_stex_tp": "%"}, "acnt_ord_cntr_prst_array")

    def filled(self, code, no, ident, at=0):
        """(quantity, average price, finished) of an order sent at `at`. An IOC or market order that shows less is decided by the caller's clock."""
        rows, seen, qty, won = self._orders(code, at), set(), 0.0, 0.0
        for r in rows:
            if no not in (str(r.get("ord_no") or "").lstrip("0"), str(r.get("orig_ord_no") or "").lstrip("0")):      # an order sent to both exchanges may be listed in parts
                continue
            k = (r.get("dmst_stex_tp"), r.get("cntr_no"), r.get("cntr_qty"), r.get("cntr_uv"), r.get("cntr_tm"))
            if k not in seen:
                seen.add(k); qty += _n(r.get("cntr_qty")); won += _n(r.get("cntr_qty")) * _n(r.get("cntr_uv"))
        return qty, (won / qty if qty else 0.0), False

    def find(self, code, side, qty, ident, known, at=0, price=0, cond=0):
        """The number of an order whose answer got lost: exactly one unknown order of that day with this side, size and price; "" = none there; None = cannot tell."""
        if price or cond:
            rows = [r for r in self._orders(code, at) if int(_n(r.get("ord_qty"))) == int(qty) and ("매수" if side == "BUY" else "매도") in str(r.get("io_tp_nm") or "") and str(r.get("ord_no") or "").lstrip("0") not in {"", *known}]
            same = {str(r["ord_no"]).lstrip("0") for r in rows if all(not _n(r.get(k)) or abs(_n(r.get(k)) - v) < 0.5 for k, v in (("ord_uv", price), ("cond_uv", cond)))}
            return same.pop() if len(same) == 1 else None if rows else ""
        want = {str(r.get("ord_no") or "").lstrip("0") for r in self._orders(code, at) if int(_n(r.get("ord_qty"))) == int(qty) and ("매수" if side == "BUY" else "매도") in str(r.get("io_tp_nm") or "")} - set(known) - {""}
        return "" if not want else (want.pop() if len(want) == 1 else None)

    def account(self):
        """(cash to order with, {code: (held, sellable, price now)})"""
        c = self._call("kt00001", "/api/dostk/acnt", {"qry_tp": "3"})
        held, paid = {}, {}
        for r in self._list("kt00018", {"qry_tp": "1", "dmst_stex_tp": "KRX"}, "acnt_evlt_remn_indv_tot"):
            k, n, f = _code(r.get("stk_cd")), _n(r.get("rmnd_qty")), _n(r.get("trde_able_qty"))
            if n:
                old = held.get(k, (0, 0))
                held[k] = (old[0] + n, old[1] + f, _n(r.get("cur_prc")))
                paid[k] = paid.get(k, 0.0) + _n(r.get("pur_amt"))
        self.paid = paid                                     # won paid for what is held: a split changes the shares, not this
        return max(0.0, min(_signed(c.get(k)) for k in ("100stk_ord_alow_amt", "d2_entra"))), held      # cash only: not what Kiwoom would lend on the shares already held (an unpaid balance would make it sell them), and nothing that is already owed at settlement


def _ends(name, at):
    """A key near its last day: from then on nothing could be sold either."""
    left = int((at - time.time()) // 86400)
    return "" if left > 14 else "%s API 키가 끝났음" % name if left < 0 else "%s API 키가 %d일 뒤 끝남. 그 전에 새 키로 바꿔야 함" % (name, left)


class Upbit:
    HOST, FEE, TAX, TABLE, MIN = "https://api.upbit.com", 0.0005, 0.0, COIN, 5000      # min_total of bid and ask, in won (https://docs.upbit.com/kr/reference/available-order-information)

    def __init__(self, access, secret, session=None):
        self.key, self.secret = access, secret
        if session is None:
            import requests
            session = requests.Session()
        self.s = session

    def ready(self):
        return bool(self.key and self.secret)

    def _auth(self, params):
        b = lambda raw: base64.urlsafe_b64encode(raw).decode().rstrip("=")
        p = {"access_key": self.key, "nonce": str(uuid.uuid4())}
        if params:
            p.update(query_hash=hashlib.sha512(urlencode(params).encode()).hexdigest(), query_hash_alg="SHA512")
        m = b(b'{"alg":"HS256","typ":"JWT"}') + "." + b(json.dumps(p).encode())
        return {"Authorization": "Bearer " + m + "." + b(hmac.new(self.secret.encode(), m.encode(), hashlib.sha256).digest())}

    def _call(self, how, path, params):
        try:
            r = self.s.request(how, self.HOST + path, timeout=5, headers=self._auth(params), **({"json": params} if how == "POST" else {"params": params}))
        except Exception as e:
            raise Unclear(type(e).__name__)
        try:
            d = r.json()
        except ValueError:
            raise Unclear("HTTP %d" % r.status_code)
        if r.status_code >= 500:
            raise Unclear("HTTP %d" % r.status_code)
        if r.status_code >= 400:
            e = d.get("error") or {}
            raise Refused(("%s %s" % (e.get("name") or r.status_code, e.get("message") or "")).strip()[:200])
        return d

    def amount(self, market, qty):
        return D(str(qty)).quantize(D("0.00000001"), ROUND_FLOOR)

    def price(self, market, p, up=False):
        return tick(p, self.TABLE, up)

    def buy(self, market, qty, limit, ident, venue="", rest=False, **_):
        return str(self._call("POST", "/v1/orders", {"market": market, "side": "bid", "volume": text(qty), "price": text(limit), "ord_type": "limit", **({} if rest else {"time_in_force": "ioc"}), "identifier": ident})["uuid"])

    def sell(self, market, qty, ident, limit=0, venue="", rest=False, **_):
        return str(self._call("POST", "/v1/orders", {"market": market, "side": "ask", "volume": text(qty), **({"price": text(limit), "ord_type": "limit"} if rest else {"ord_type": "market"}), "identifier": ident})["uuid"])

    def cancel(self, market, no, venue=""):
        self._call("DELETE", "/v1/order", {"uuid": no})

    def filled(self, market, no, ident, at=0):
        d = self._call("GET", "/v1/order", {"uuid": no})
        qty, trades = _n(d.get("executed_volume")), d.get("trades") or []
        won = sum(_n(t.get("funds")) for t in trades)
        return qty, (won / qty if qty and won else _n(d.get("price"))), str(d.get("state")) in ("done", "cancel")

    def find(self, market, side, qty, ident, known, at=0):
        try:
            return str(self._call("GET", "/v1/order", {"identifier": ident})["uuid"])
        except Refused as e:
            return "" if "not_found" in str(e) else None

    def rights(self):
        """(why nothing can be traded with this key, or ""; what the owner should know, or ""). /v1/orders/test only checks the form of an order, nothing is ordered (docs.upbit.com/kr/reference/order-test)."""
        stop = tell = ""
        try:
            self._call("POST", "/v1/orders/test", {"market": "KRW-BTC", "side": "bid", "price": "10000", "ord_type": "price"})
        except Refused as e:                                 # no money, closed market ...: the key itself was accepted
            if "out_of_scope" in str(e):
                stop = "업비트 API 키에 주문 권한이 없음"
        mine = next((k for k in self._call("GET", "/v1/api_keys", {}) if k.get("access_key") == self.key), {})
        if mine.get("expire_at"):
            tell = _ends("업비트", dt.datetime.fromisoformat(mine["expire_at"]).timestamp())
        return stop, tell

    def account(self):
        rows = self._call("GET", "/v1/accounts", {})
        cash = next((_n(r.get("balance")) for r in rows if r.get("currency") == "KRW"), 0.0)
        return cash, {"KRW-" + r["currency"]: (_n(r.get("balance")) + _n(r.get("locked")), _n(r.get("balance")), 0.0) for r in rows if r.get("currency") != "KRW"}

    def prices(self, markets):
        r = self.s.request("GET", self.HOST + "/v1/ticker", timeout=5, params={"markets": ",".join(markets)})
        return {d["market"]: _n(d.get("trade_price")) for d in r.json() if isinstance(d, dict) and d.get("market")}


class Bybit:
    """USDT perpetuals, one-way mode, isolated margin (docs v5, read 2027-01-02). "buy" opens a position (short = sells first), "sell" closes it and can only reduce. Prices in USDT, `account` cash in USDT."""
    HOST, FEE, TAX, MIN = "https://api.bybit.com", 0.00055, 0.0, 5
    DONE = ("Filled", "Cancelled", "Rejected", "Deactivated", "PartiallyFilledCanceled")
    STOP = D("1.62")                                         # a short rests a stop at the exchange, just behind the engine's own emergency exit (+60 %), for the time this program is off
    UNSURE = (10000, 10016)                                  # server timeout / server error: the order may exist

    def __init__(self, key, secret, session=None):
        self.key, self.secret, self.offset, self.rules, self.lev, self.isolated = key, secret, None, {}, {}, False
        if session is None:
            import requests
            session = requests.Session()
        self.s = session

    def ready(self):
        return bool(self.key and self.secret)

    def _public(self, path, params):
        return self.s.request("GET", self.HOST + path, timeout=5, params=params).json()

    def _call(self, how, path, params, same=()):
        """`same`: answers that mean "already so"."""
        try:
            if self.offset is None:
                self.offset = int(self._public("/v5/market/time", {})["time"]) - int(time.time() * 1000)
        except Exception as e:
            raise Refused("바이비트 접속 안 됨: " + type(e).__name__)
        now, body = str(int(time.time() * 1000) + self.offset), urlencode(params) if how == "GET" else json.dumps(params)
        head = {"X-BAPI-API-KEY": self.key, "X-BAPI-TIMESTAMP": now, "X-BAPI-RECV-WINDOW": "5000", "X-BAPI-SIGN": hmac.new(self.secret.encode(), (now + self.key + "5000" + body).encode(), hashlib.sha256).hexdigest()}
        try:
            r = self.s.request("GET", self.HOST + path + "?" + body, timeout=6, headers=head) if how == "GET" else self.s.request("POST", self.HOST + path, timeout=6, data=body, headers=dict(head, **{"Content-Type": "application/json"}))
        except Exception as e:
            raise Unclear(type(e).__name__)
        try:
            d = r.json(); code = int(d["retCode"])
        except (ValueError, KeyError, TypeError):
            raise Refused("HTTP %d" % r.status_code) if r.status_code in (401, 403, 429) else Unclear("HTTP %d" % r.status_code)
        if code in self.UNSURE or r.status_code >= 500:
            raise Unclear("%s %s" % (code, d.get("retMsg")))
        if code and code not in same:
            if code == 10002:
                self.offset = None
            raise Refused(("%s %s" % (code, d.get("retMsg") or ""))[:200])
        return d.get("result") or {}

    def _rule(self, symbol):
        if symbol not in self.rules:
            try:
                r = self._public("/v5/market/instruments-info", {"category": "linear", "symbol": symbol})["result"]["list"][0]
                self.rules[symbol] = (D(r["lotSizeFilter"]["qtyStep"]), D(r["lotSizeFilter"]["minOrderQty"]), D(r["priceFilter"]["tickSize"]))
            except Exception as e:
                raise Refused("%s 주문 단위를 못 읽음: %s" % (symbol, type(e).__name__))
        return self.rules[symbol]

    def amount(self, symbol, qty):
        step, least, _ = self._rule(symbol)
        q = (D(str(qty)) / step + D("0.000000001")).to_integral_value(ROUND_FLOOR) * step
        return q if q >= least else D(0)

    def price(self, symbol, p, up=False):
        unit = self._rule(symbol)[2]
        return (D(str(p)) / unit).to_integral_value(ROUND_CEILING if up else ROUND_FLOOR) * unit

    def _order(self, symbol, side, qty, ident, **more):
        ask = {"category": "linear", "symbol": symbol, "side": side, "qty": text(qty), "positionIdx": 0, "orderLinkId": ident, **more}
        try:
            r = self._call("POST", "/v5/order/create", ask)
        except Refused as e:
            if "position idx" not in str(e).lower() and "position mode" not in str(e).lower():
                raise
            try:                                             # the account is in hedge mode: this coin goes to one-way mode (Bybit refuses that under an open position or order) and the refused order is sent once more
                self._call("POST", "/v5/position/switch-mode", {"category": "linear", "symbol": symbol, "mode": 0}, same=(110025,))
            except Unclear as x:
                raise Refused("양방향 모드를 단방향으로 바꾸지 못함: " + str(x))
            r = self._call("POST", "/v5/order/create", ask)
        return str(r.get("orderId") or ident)

    def _prepare(self, symbol, lev):
        """Nothing is ordered yet here, so every failure is a refusal. The margin mode belongs to the whole account: it is never changed under a position the owner holds."""
        try:
            if not self.isolated:
                if self._call("GET", "/v5/account/info", {}).get("marginMode") != "ISOLATED_MARGIN":
                    if self.account()[1]:
                        raise Refused("선물 계좌가 교차 증거금이고 이미 가진 포지션이 있어 바꾸지 않음. 격리로 바꾸거나 포지션을 정리해야 함")
                    self._call("POST", "/v5/account/set-margin-mode", {"setMarginMode": "ISOLATED_MARGIN"}, same=(110026,))
                self.isolated = True
            if self.lev.get(symbol) != lev:
                self._call("POST", "/v5/position/set-leverage", {"category": "linear", "symbol": symbol, "buyLeverage": text(lev), "sellLeverage": text(lev)}, same=(110043,))
                self.lev[symbol] = lev
        except Unclear as e:
            raise Refused("격리·배율 설정 실패: " + str(e))

    def buy(self, symbol, qty, limit, ident, venue="", rest=False, short=False, lev=1.0):
        self._prepare(symbol, lev)
        return self._order(symbol, "Sell" if short else "Buy", qty, ident, orderType="Limit", price=text(limit), timeInForce="GTC" if rest else "IOC", reduceOnly=False, **({"stopLoss": text(self.price(symbol, limit * self.STOP)), "slTriggerBy": "MarkPrice", "tpslMode": "Full", "slOrderType": "Market"} if short else {}))

    def sell(self, symbol, qty, ident, limit=0, venue="", short=False, **_):
        return self._order(symbol, "Buy" if short else "Sell", qty, ident, orderType="Market", reduceOnly=True)

    def cancel(self, symbol, no, venue=""):
        self._call("POST", "/v5/order/cancel", {"category": "linear", "symbol": symbol, "orderId": no}, same=(110001, 110008, 110010))

    def _look(self, symbol, **key):
        for path in ("/v5/order/realtime", "/v5/order/history"):
            rows = self._call("GET", path, {"category": "linear", "symbol": symbol, **key}).get("list") or []
            if rows:
                return rows[0]
        return None

    def filled(self, symbol, no, ident, at=0):
        r = self._look(symbol, orderLinkId=ident)
        if r is None:
            raise Unclear("주문이 아직 조회되지 않음")
        return _n(r.get("cumExecQty")), _n(r.get("avgPrice")), r.get("orderStatus") in self.DONE

    def find(self, symbol, side, qty, ident, known, at=0):
        r = self._look(symbol, orderLinkId=ident)
        return "" if r is None else str(r["orderId"])

    def closed(self, symbol, since, known):
        """USDT won or lost by closings this program did not order (the resting stop, a liquidation, the owner's hand) since that moment."""
        rows = self._call("GET", "/v5/position/closed-pnl", {"category": "linear", "symbol": symbol, "startTime": int(since * 1000), "limit": 100}).get("list") or []
        return sum(float(r.get("closedPnl") or 0) for r in rows if r.get("orderId") not in known)

    def who(self):
        return str(self._call("GET", "/v5/user/query-api", {}).get("userID") or "")

    def rights(self):
        """See Upbit.rights (bybit-exchange.github.io/docs/v5/user/apikey-info)."""
        d = self._call("GET", "/v5/user/query-api", {}); may, tell = d.get("permissions") or {}, []
        if int(d.get("readOnly") or 0) == 1:
            return "바이비트 API 키가 읽기 전용이라 주문할 수 없음", ""
        if not {"Order", "Position"} <= set(may.get("ContractTrade") or []) and not may.get("Derivatives"):
            tell.append("바이비트 API 키에 선물 주문(Orders)·포지션(Positions) 권한이 보이지 않음")
        if "Withdraw" in (may.get("Wallet") or []):
            tell.append("바이비트 API 키에 출금 권한이 켜져 있음. 이 프로그램은 쓰지 않으니 끄는 것이 안전함")
        if not [x for x in d.get("ips") or [] if x not in ("", "*")] and str(d.get("expiredAt") or "")[:4] > "2000":
            tell.append(_ends("바이비트", dt.datetime.fromisoformat(d["expiredAt"].replace("Z", "+00:00")).timestamp()))
        return "", " · ".join(x for x in tell if x)

    def account(self):
        w = (self._call("GET", "/v5/account/wallet-balance", {"accountType": "UNIFIED", "coin": "USDT"}).get("list") or [{}])[0]
        c = next((c for c in w.get("coin") or [] if c.get("coin") == "USDT"), {})
        free = float(c.get("walletBalance") or 0) - sum(_n(c.get(k)) for k in ("totalPositionIM", "totalOrderIM", "locked", "bonus"))
        rows = self._call("GET", "/v5/position/list", {"category": "linear", "settleCoin": "USDT", "limit": 200}).get("list") or []
        return max(0.0, free), {r["symbol"]: (_n(r.get("size")), _n(r.get("size")), _n(r.get("markPrice"))) for r in rows if _n(r.get("size"))}

    def prices(self, symbols):
        out = {}
        for s in symbols:
            r = self._public("/v5/market/tickers", {"category": "linear", "symbol": s})["result"]["list"][0]
            out[s] = _n(r.get("lastPrice"))
        return out
