"""The screens stay the same; only the numbers are the real account's. Engine rows give the texts (reasons, targets, scores), live_orders.sqlite3 gives quantity, price and profit. An engine fill without a real one is not shown."""
from . import signals as S
from .trader import NORMAL

ID = {"trend": "id", "ma": "id", "close": "id", "news": "execution_id", "unified": "id"}


WAITS = (("바이비트 계좌에 쓸 수 있는 돈", "바이비트 잔액 부족"), ("업비트 계좌에 쓸 수 있는 돈", "업비트 잔액 부족"), ("시드를 이미 다 씀", "시드 다 씀"), ("반대 방향", "반대 방향 보유 중"), ("사지 않은 같은 종목", "직접 산 코인 있음"), ("최소 주문보다 작음", "최소 주문 미달"), ("API 키가 없음", "API 키 없음"))


def _places(rec):
    st, co = rec.get("stock") or {}, rec.get("coin") or {}
    at = (st.get("at") or {}).get("ledger") or {}
    return [(k, d) for k, d in (("trend", (st.get("trend") or {}).get("ledger")), ("ma", at.get("ma_subledger")), ("ma", at.get("ma")), ("close", (st.get("cw") or {}).get("ledger")), ("gmo", at.get("gmo")),
                                ("news", (st.get("news") or {}).get("ledger")), ("unified", (co.get("unified") or {}).get("ledger"))) if isinstance(d, dict)]


def _iso(t):
    return S.dt.datetime.fromtimestamp(t, S.KST).isoformat(timespec="seconds")


def _native(k, r):
    if k == "gmo":
        return S.gmo_row(r.get("ts") or r.get("at"), str(r.get("code")), str(r.get("side")), r.get("qty") or 0, r.get("price") or 0)
    return str(r.get("source_execution_id") or r.get(ID[k]))


def _pos_native(k, r):
    return str(r.get("code")) if k == "gmo" else str(next((r[x] for x in ("source_position_id", "position_id", "id") if r.get(x) not in (None, "")), ""))


def _one_strategy(k, led):
    """The wallet rows of MA and 마켓트렌드 are one wallet (owner 2027-01-02): one account, one line of numbers, and no row names a time frame."""
    acc = [a for a in led.get("accounts") or [] if isinstance(a, dict) and a.get("tf") in S.SIGNALS[k]]
    if acc:
        led["accounts"] = [{**acc[0], "tf": ""}]
    if isinstance(led.get("performance_by_frame"), dict):
        each, both = [led["performance_by_frame"][f] for f in S.SIGNALS[k] if isinstance(led["performance_by_frame"].get(f), dict)], {}
        for p in each:                                       # counts and money add up; a win rate does not (the screens make it from the sales)
            for x, v in p.items():
                if isinstance(v, (int, float)) and not x.startswith("win_rate"):
                    both[x] = both.get(x, 0) + v
        led["performance_by_frame"] = {k: both}
    for name in ("positions", "executions", "pending", "research"):
        if isinstance(led.get(name), list):
            led[name] = [{x: v for x, v in r.items() if x not in ("tf", "timeframe", "frame")} for r in led[name] if isinstance(r, dict) and (name != "pending" or str(r.get("tf") or "") in S.SIGNALS[k] + ("",))]


def _watch(rows):
    """One waiting line per stock: the signal that is nearest (armed first, then the lowest RSI)."""
    best = {}
    for r in rows:
        if isinstance(r, dict) and str(r.get("frame") or r.get("tf") or "") in S.SIGNALS["trend"] + ("",):
            key = (not r.get("armed"), r["rsi20_live"] if isinstance(r.get("rsi20_live"), (int, float)) else 1e9)
            c = str(r.get("code"))
            if c not in best or key < best[c][0]:
                best[c] = key, {x: v for x, v in r.items() if x not in ("tf", "timeframe", "frame")}
    return [r for _, r in best.values()]


def _patch(k, led, view):
    held = {p["id"].split(":", 1)[1].split("@")[0]: p for p in view["positions"] if p["strat"] == k}
    fills = {}
    for o in view["orders"]:
        if o["strat"] == k:
            fills.setdefault((o["pos"], o["side"], o["row"]), []).append(o)
    was = {_native(k, r): r for r in led.get("executions") or [] if isinstance(r, dict)}
    coin = S.MARKET[k] == "coin"
    num = (lambda v: "%.8g" % v) if coin else (lambda v: int(v) if float(v).is_integer() else v)
    rows, frames, ids = [], {}, {}
    rule_of = {o["pos"].split(":", 1)[1].split("@")[0]: str(o["reason"] or "").split(" ")[0] for o in reversed(view["orders"]) if k == "unified" and o["strat"] == k and o["side"] == "BUY"}
    for (pos, side, row), os_ in fills.items():
        base = row.rsplit(":", 1)[0] if k == "gmo" else row
        r, n = dict(was.get(base) or {}), sum(o["filled"] for o in os_)
        avg, gain, cost, pid = sum(o["filled"] * o["avg"] for o in os_) / n, sum(o["gain"] for o in os_), sum(o["cost"] for o in os_), pos.split(":", 1)[1]
        r.setdefault("position_id", pid); r.setdefault("code", os_[0]["symbol"]); r.setdefault("name", os_[0]["name"]); r.setdefault("strategy", k); r.setdefault("reason", os_[0]["reason"]); r.setdefault("id", os_[0]["id"])
        if k == "unified":                                   # one trade is one position, and it keeps the name of what it bought with
            r.setdefault("position_uid", "UNIFIED:" + pid); r.setdefault("rule", rule_of.get(pid.split("@")[0], "")); r.setdefault("leg_side", "SHORT" if os_[0]["short"] else "LONG")
        r.update(side=side, at=_iso(os_[-1]["sent"]), ts=_iso(os_[-1]["sent"]), qty=num(n), price=num(avg), buy_amount=round(cost, 2), execution_mode="LIVE", broker_order_id=",".join(o["no"] for o in os_), engine_price=os_[0]["engine_price"])
        if k == "news":
            r["filled_at"] = r["at"]
        perp, rate, lev = os_[0]["market"] == "perp", os_[0]["rate"], os_[0]["lev"]
        fee = round(n * avg * (0.00055 * rate if perp else 0.0005 if coin else 0.00015))
        if perp:
            r.update(perp=True, currency="USDT", leverage=lev, short=bool(os_[0]["short"]))
            if side == "SELL":                               # the exchange books the funding on its own; the engine measured it for the same contract
                gain += (r.get("funding_pct") or 0.0) * cost / 100
        r.update(fees=fee, fee=fee, tax=round(n * avg * 0.002) if side == "SELL" and not coin else 0)
        if side == "SELL":
            pct = gain / cost * 100 if cost else None
            r.update(sell_qty=num(n), net_profit=round(gain), net_pnl=round(gain), net_realized=round(gain), realized_pct=pct, buy_price=cost * lev / rate / n if perp else cost / n)
        else:
            r.update(buy_qty=num(n), buy_price=avg)
        rows.append(r)
        frames.setdefault(str(r.get("tf") or ""), []).append((side, pos, gain)); ids[pos] = str(r.get("tf") or "")
    for r in led.get("pending") or [] if k == "unified" else []:      # a waiting line says whether the order really stands at the exchange
        why = (view.get("waiting") or {}).get(str(r.get("id")))
        if why is not None:
            r["status_label"] = "거래소에 걸림" if not why else next((t for x, t in WAITS if x in why), "주문 못 검")
            r["reason"] = str(r.get("reason") or "") + (" · " + why if why else "")
    led["executions"] = sorted(rows, key=lambda r: r["at"], reverse=True)
    out, unreal, used = [], {}, {}
    for r in led.get("positions") or []:
        p = held.pop(_pos_native(k, r), None) if isinstance(r, dict) else None
        if p:
            out.append(_position(k, dict(r), p, num, coin, view["rate"]))
    for pid, p in held.items():                              # the engine is done with it, the real sale is still on its way
        out.append(_position(k, {"id": pid, "position_id": pid, "code": p["symbol"], "symbol": p["symbol"], "name": p["name"], "strategy": k, **({"rule": rule_of.get(pid, ""), "position_uid": "UNIFIED:" + pid} if k == "unified" else {}), "perp": p["market"] == "perp", "short": bool(p["short"]), "leg_side": "SHORT" if p["short"] else "LONG", "account": "SHORT" if p["market"] == "perp" else "LONG", "currency": "USDT" if p["market"] == "perp" else "KRW", "tf": ids.get(p["id"], ""), "status": "TREND_OPEN" if k == "trend" else "OPEN", "entry_at": _iso(p["opened"])}, p, num, coin, view["rate"]))
    for r in out:
        tf = str(r.get("tf") or "")
        unreal[tf] = unreal.get(tf, 0) + r["unrealized_pnl"]; used[tf] = used.get(tf, 0) + r["buy_amount"]
    led["positions"] = out
    gain = {tf: sum(x[2] for x in v) for tf, v in frames.items()}
    total, hold, done, good = round(sum(gain.values())), round(sum(unreal.values())), {}, 0
    for v in frames.values():
        for side, pos, g in v:
            if side == "SELL":
                done[pos] = done.get(pos, 0) + g
    good = sum(1 for g in done.values() if g > 0)
    win = round(100.0 * good / len(done), 2) if done else None
    led.update(realized_pnl=total, unrealized_pnl=hold, total_pnl=total + hold, win_rate=win, positions_count=len(out))
    one = len(led.get("performance_by_frame") or {}) == 1
    for tf, p in (led.get("performance_by_frame") or {}).items():
        v = [x for f in frames.values() for x in f] if one else frames.get(tf, [])
        sold = {}
        for side, pos, g in v:
            if side == "SELL":
                sold[pos] = sold.get(pos, 0) + g
        bought = len({pos for side, pos, _ in v if side == "BUY"})
        for x in [x for x in p if x.startswith("actual_target") or x.endswith("avg_pct")]:
            p.pop(x)
        p.update(realized_won=round(sum(x[2] for x in v)), holding_won=hold if one else round(unreal.get(tf, 0)), total_trades=bought, bought_count=bought, open_count=len(out) if one else sum(1 for r in out if str(r.get("tf")) == tf), closed_count=len(sold),
                 win_rate=round(100.0 * sum(1 for g in sold.values() if g > 0) / len(sold), 2) if sold else None)
    led.pop("actual_target", None)
    acc = [a for a in led.get("accounts") or [] if isinstance(a, dict)]
    every = (view.get("all_cash") or {}).get(k) or {}
    free = every.get("free")
    for a in acc:
        tf = str(a.get("tf") or "")
        g, u, c = (total, hold, sum(used.values())) if len(acc) == 1 else (round(gain.get(tf, 0)), round(unreal.get(tf, 0)), used.get(tf, 0))
        if free is not None:                                 # 계좌 내 모든 시드 활용: the seed is what really lies there
            a["seed"] = round(free + c - g)
        a.update(cash=round((a.get("seed") or 0) + g - c), realized_pnl=g, realized=g, unrealized_pnl=u)
    if k == "unified" and isinstance(led.get("unified"), dict) and led["unified"].get("ready"):      # the strategy's own money: its seed and what it really earned, not everything that lies in the two accounts
        u = led["unified"]
        seed, put = float(u.get("seed") or 0), {m: sum(r["buy_amount"] for r in out if bool(r.get("perp")) == (m == "perp")) for m in ("coin", "perp")}
        if free is not None:
            seed = u["seed"] = round(free + sum(put.values()) - total)
        idle, part = seed + total - sum(put.values()), {str(a.get("id")): max(0.0, float(a.get("cash") or 0)) for a in u.get("accounts") or []}
        whole, accounts = sum(part.values()), []
        for a in u.get("accounts") or []:
            m = "perp" if a.get("id") == "SHORT" else "coin"
            mine = [r for r in out if bool(r.get("perp")) == (m == "perp")]
            cash = view["cash"].get(m, 0.0) * (view["rate"] if m == "perp" else 1) if free is not None else idle * (part[str(a.get("id"))] / whole if whole else 1 / len(part))
            accounts.append({**a, "cash": round(cash), "invested": round(put[m]), "active": round(cash + put[m] + sum(r["unrealized_pnl"] for r in mine)), "vault": 0,
                             "month_pnl": round(sum(x["net_profit"] for x in rows if x["side"] == "SELL" and bool(x.get("perp")) == (m == "perp") and x["at"][:7] == _iso(view["at"])[:7]))})
        both = sum(a["active"] for a in accounts)
        u.update(total=both, active=both, vault=0, in_transit=0, transfer_fees=0, months=[], accounts=[{**a, "weight": a["active"] / both if both else None} for a in accounts], long_weight=accounts[0]["active"] / both if both and accounts else None,
                 real_cash={m: round(view["cash"][m] * (view["rate"] if m == "perp" else 1)) if m in view["cash"] else None for m in ("coin", "perp")})


def _position(k, r, p, num, coin, rate):
    avg, mark = p["entry"], p["now"] or p["entry"]
    if p["market"] == "perp":
        net = p["qty"] * ((mark - avg) * (-1 if p["short"] else 1) - (mark + avg) * 0.00055) * rate + (r.get("funding_pct") or 0.0) * p["cost"] / 100
    else:
        net = p["qty"] * mark * (1 - (0.0005 if coin else 0.00215)) - p["cost"]
    for x in ("ledger_last_price", "ledger_paper_pnl", "ledger_unrealized_pnl", "gmo_cost_basis", "paper_pnl", "paper_return"):
        r.pop(x, None)
    r.update(engine_qty=r.get("qty"), qty=num(p["qty"]), entry_price=avg, buy_price=avg, entry="%.8g" % avg, buy_amount=round(p["cost"], 2), last_price=mark, mark="%.8g" % mark, unrealized_pnl=round(net), net_pnl=round(net), unrealized_pct=net / p["cost"] * 100 if p["cost"] else None,
             return_pct=net / p["cost"] * 100 if p["cost"] else None, execution_mode="LIVE")
    if "entry_qty" in r:
        r["entry_qty"] = num(p["qty"])
    return r


def apply(rec, trader):
    if trader is None or not isinstance(rec, dict):
        return rec
    for k, led in _places(rec):
        if k in S.SIGNALS:
            _one_strategy(k, led)
    if isinstance((rec.get("market_trend_watch") or {}).get("stock"), list):
        rec["market_trend_watch"]["stock"] = _watch(rec["market_trend_watch"]["stock"])
    view = trader.view
    if not view:
        return rec
    for k, led in _places(rec):
        _patch(k, led, view)
    for m in ("stock", "coin"):
        e = rec.setdefault(m, {}).setdefault("shared", {}).setdefault("errors", {})
        e["items"] = [{"at": _iso(x["at"]), "code": "실주문", "message": x["text"], "severity": "WARN"} for x in view["log"] if ("coin" if x["market"] == "perp" else x["market"]) == m and not (("걸지 못함: " in x["text"] or "실매수 안 함: " in x["text"]) and any(n in x["text"] for n in NORMAL))] + list(e.get("items") or [])
    rec["live_links"] = {name: {"key": view["keys"].get(m, False), "at": view["links"].get(m, (0,))[0], "ok": view["links"].get(m, (0, False))[1], "why": view["links"].get(m, (0, False, ""))[2], "cash": view["cash"].get(m), "unit": "USDT" if m == "perp" else "원"}
                         for m, name in (("stock", "키움"), ("coin", "업비트"), ("perp", "바이비트"))}
    return rec
