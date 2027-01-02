"""0.4.2 (owner 2027-01-01): the ledger of 유니파이드 전략 as the hub record the coin screens read (same contract as swap_hub_v133), plus `unified`: the two accounts, the market state, the next transfer, the savings and the two large-seed switches.

Read-only connection, no lock of the writer. A problem gives an empty record with `load_diagnostic`, never an exception into the hub. BUY = the opening trade (also of a short), SELL = the closing one; the real side stays in `side_real`.
"""
from __future__ import annotations

import datetime as dt
import json

import unified_book_v042 as B
import unified_ledger_v042 as LG
import unified_strategy_config_v040 as C

VERSION = "UNIFIED_HUB_V042"
TF = "day"
NAME = "유니파이드 전략"
KST = dt.timezone(dt.timedelta(hours=9))
# sleeve -> (name, entry condition, order, exit rule)
RULES = {
    "BULL": ("상승장 주도주", "BTC가 50·200일선 위, 50일선 위 코인 절반 이상이면 21일 상승 상위 최대 4종목, 아니면 BTC", "다음 시가 시장가", "종가가 20일선(수익이 커지면 8일선까지 짧아짐) 아래면 다음 시가"),
    "LONG": ("눌림목", "RSI(2) 10 미만, BTC 50·200일선 위, 종가 150일선 위, 같은 날 5% 이상 내린 코인 6개 이상", "지정가 신호 종가 4% 아래", "최대 10일, 5일선 회복이나 종가 -15%면 다음 시가"),
    "FLUSH": ("급락 반등", "RSI(2) 10 미만, 5일 수익률 -30% 이상, 같은 날 5% 이상 내린 코인 6개 이상", "지정가 신호 종가 8% 아래", "최대 3일, 5일선 회복이면 다음 시가"),
    "REL": ("상대 저평가", "BTC 대비 60일 z값 -2 이하, BTC 200일선 위", "다음 시가 시장가", "최대 30일, 종가 -20%나 BTC 50일선 이탈이면 다음 시가"),
    "FILL": ("1시간 급락 반등", "BTC 1시간 -2% 이하(직전 1시간봉 RSI 65 이하)일 때 BTC보다 더 내린 코인 3개까지", "시장가", "+3% 지정가, 24시간 뒤 시장가"),
    "VALUE_DCA": ("저평가 적립", "총자산 2억원 이상, BTC가 200일선의 85% 아래일 때 달마다 BTC·ETH", "다음 시가 시장가", "과열 뒤 추세 이탈이면 다음 시가"),
    "LOW20": ("20일 신저가 숏", "BTC가 20·50·200일선 모두 아래, 종가가 앞 20일 저가 아래, 5일 수익률 -15% 이상", "다음 시가 시장가(숏)", "최대 5일, 장중 +60% 비상 정리, 종가 +12% 손절, 6% 수익, 20일선 회복, RSI(2) 10 미만이면 다음 시가"),
    "BLEED": ("추세 이탈 숏", "BTC가 20·50·200일선 모두 아래, 50일선 아래 코인이 20일선을 새로 이탈, 5일 수익률 -12%~0%", "다음 시가 시장가(숏)", "최대 7일, 장중 +60% 비상 정리, 종가 +12% 손절, 6% 수익, 20일선 회복, RSI(2) 10 미만이면 다음 시가"),
    "REJ": ("반등 실패 숏", "BTC 50일선 아래, 전날 RSI(2) 75 이상으로 반등한 코인이 음봉으로 꺾임", "다음 시가 시장가(숏)", "최대 7일, 장중 +60% 비상 정리, 종가 +12% 손절, 6% 수익, 20일선 회복, RSI(2) 10 미만이면 다음 시가"),
    "PERP_FLUSH": ("선물 급락 반등", "RSI(2) 15 미만, 5일 수익률 -20% 이상", "지정가 선물 종가 8% 아래(1배 롱)", "최대 2일, 5일선 회복이나 종가 -12%면 다음 시가"),
    "BEAR_CORE_TOP4": ("대형 코인 하락장 숏", "총자산 2억원 이상, BTC가 50·200일선 아래인 완전 하락장에서 BTC·ETH·XRP·SOL", "다음 시가 시장가(1.5배 숏)", "종가 손절이나 추세 회복이면 다음 시가"),
}
EXIT = {"MANUAL": "강제매도(사용자 확인, 가상계좌)", "NO_DATA": "시세 중단으로 마지막 종가 정리", "TP": "+3% 지정가 매도 체결", "TIME_24H": "24시간 지나 시장가 정리", "YIELD": "우선순위가 높은 진입에 자리를 내줌",
        "BULL_TRIM": "목표 비중의 1.25배를 넘어 초과분 매도", "BULL_REBALANCE_OUT": "14일 재조정에서 주도주 탈락", "BULL_REGIME_EXIT": "상승장 조건 해제", "TIME": "보유기간 종가"}
REGIME = {C.REGIME_MACRO_BULL: "상승장", C.REGIME_TRANSITION: "전환기", C.REGIME_MACRO_BEAR: "하락장"}
ACCOUNT = {B.LONG: "계좌 A · 업비트 현물", B.SHORT: "계좌 B · USDT 선물"}


def iso(ts):
    return dt.datetime.fromtimestamp(int(ts), KST).isoformat(timespec="seconds")


def title(sleeve):
    return RULES[sleeve][0] if sleeve in RULES else sleeve


def exit_text(kind):
    """AG's reason code -> the words of the screen; an unknown code is shown as it is."""
    kind = str(kind or "")
    if kind in EXIT:
        return EXIT[kind]
    for part, text in (("EMERGENCY_STOP", "장중 +60% 급등으로 비상 정리"), ("LIQ_GUARD", "청산가 도달(모의 강제청산)"), ("ADAPTIVE_MA", "종가가 추세선 아래"), ("MA5_RECLAIM", "5일선 회복"), ("MA20_BREAK", "20일선 회복"), ("TIME_EXIT", "보유기간 종가"), ("STOP", "종가 손절"),
                       ("_TP_", "종가 기준 수익 확정"), ("RSI2_EXIT", "RSI(2) 과매도로 숏 정리"), ("REGIME", "시장 국면이 바뀜"), ("OVERHEAT", "과열 뒤 50일선 이탈")):
        if part in kind:
            return text
    return kind or "사유 미기록"


def coin(market):
    return market[4:] if market.startswith("KRW-") else market


def _book_pos(r):
    return {"perp": bool(r["perp"]), "side": r["side"], "entry": r["entry"], "size": r["size"], "lev": r["lev"], "funding": r["funding_pct"] or 0.0, "mark": r["mark"] or r["entry"]}


def _status(root):
    try:
        return json.loads(LG.path_for(root).with_name("unified_status.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _empty(why, root):
    return {"schema": "phone-v133", "origin": "phone", "accounts": [], "positions": [], "pending": [], "executions": [], "performance_by_frame": {}, "realized_pnl": 0, "unrealized_pnl": 0, "total_pnl": 0, "win_rate": None,
            "positions_count": 0, "pending_count": 0, "unified": {"seed": B.SEED, "ready": False, "status": _status(root)}, "load_diagnostic": {"stage": "UNIFIED_LEDGER_NOT_READY", "message": why}}


def ledger_record(root):
    cx = None
    try:
        cx = LG.read_only(root)
        if cx is None:
            return _empty("첫 일봉 점검(매일 09:03) 전입니다", root)
        row = cx.execute("SELECT value FROM u_state WHERE key='account'").fetchone()
        if row is None:
            return _empty("첫 일봉 점검(매일 09:03) 전입니다", root)
        return _build(cx, json.loads(row["value"]), root)
    except Exception as exc:
        return _empty(type(exc).__name__ + ": " + str(exc)[:120], root)
    finally:
        if cx is not None:
            cx.close()


def coins(r):
    """How many coins a position is. The size is in won; a perpetual is priced in USDT, so it needs the rate of its entry (older rows: the won close of the signal day)."""
    if r["perp"]:
        try:
            snap = json.loads(r["research"] or "{}")
        except ValueError:
            snap = {}
        won = r["entry"] * float(snap.get("usdkrw") or 0) or float(snap.get("close") or 0)
        return r["size"] * r["lev"] / won if won > 0 else 0.0
    return r["size"] * r["lev"] / r["entry"]


def _build(cx, state, root):
    rows = [dict(r) for r in cx.execute("SELECT * FROM u_positions ORDER BY id DESC LIMIT 5000")]
    orders = [dict(r) for r in cx.execute("SELECT * FROM u_orders WHERE status='PENDING' ORDER BY id")]
    months = [dict(r) for r in cx.execute("SELECT * FROM u_months ORDER BY key DESC LIMIT 48")]
    last = cx.execute("SELECT log FROM u_days ORDER BY day DESC LIMIT 1").fetchone()
    agg = cx.execute("SELECT COUNT(*) n, SUM(live=0) closed, SUM(live=0 AND won>0) wins, SUM(won) pnl FROM "
                     "(SELECT SUM(status='OPEN') live, COALESCE(SUM(net_krw), 0) won FROM u_positions GROUP BY COALESCE(part_of, id))").fetchone()
    log = json.loads(last["log"]) if last else {}
    opened, executions, unreal = [], [], 0.0
    whole = {}                                               # a part that was sold is a row of its own; the trade is the position it came from
    for r in rows:
        w = whole.setdefault(r["part_of"] or r["id"], [0.0, 0.0])
        w[0] += r["size"]
        w[1] += coins(r)
    worth = {B.LONG: 0.0, B.SHORT: 0.0}
    invested = {B.LONG: 0.0, B.SHORT: 0.0}
    for r in rows:
        short = r["side"] == B.SHORT
        qty = coins(r)
        base = {"position_id": r["id"], "position_uid": "UNIFIED:%d" % (r["part_of"] or r["id"]), "tf": TF, "strategy": TF, "rule": r["sleeve"], "rule_title": title(r["sleeve"]), "market": r["market"], "code": r["market"],
                "name": coin(r["market"]), "leg_side": r["side"], "account": r["acct"], "account_title": ACCOUNT[r["acct"]], "leverage": r["lev"], "buy_score": None,
                "currency": "USDT" if r["perp"] else "KRW", "perp": bool(r["perp"])}
        rule = RULES.get(r["sleeve"], ("", "", "", ""))
        if r["status"] == "OPEN":
            pct = B.net_pct(_book_pos(r), r["mark"] or r["entry"])
            u = r["size"] * pct / 100.0
            unreal += u
            worth[r["acct"]] += r["size"] + u
            invested[r["acct"]] += r["size"]
            mark = r["mark"] or r["entry"]
            opened.append(dict(base, id=r["id"], source_position_id=r["id"], status="OPEN", ref_at=iso(r["signal_day"] * 86400), entry_at=iso(r["entry_at"]), entry="%.8g" % r["entry"], entry_price=r["entry"], qty0="%.8g" % qty, qty="%.8g" % qty,
                               mark="%.8g" % mark, last_price=mark, mark_at=int(r["mark_at"] or 0) * 1000, buy_amount=r["size"], short=short, unrealized_pnl=round(u), net_pnl=round(u), unrealized_pct=round(pct, 4), return_pct=round(pct, 4),
                               funding_pct=round(r["funding_pct"] or 0.0, 4), tranche=r["tranche"], exit_rule=rule[3], entry_reason="%s · %s · %s" % (rule[0], rule[1], rule[2])))
        if not r["part_of"]:
            size0, qty0 = whole[r["id"]]
            executions.append(dict(base, id=2 * r["id"], event_key="OPEN:%d" % r["id"], at=iso(r["entry_at"]), side="BUY", side_real="SELL" if short else "BUY", qty="%.8g" % qty0, price="%.8g" % r["entry"], fees=0, tax=0, net_pnl=0,
                                   net_profit=0, buy_amount=size0, reason="%s · %s" % (rule[0], rule[2])))
        if r["status"] == "CLOSED":
            executions.append(dict(base, id=2 * r["id"] + 1, event_key="SALE:%d" % r["id"], at=iso(r["exit_at"]), side="SELL", side_real="BUY" if short else "SELL", qty="%.8g" % qty, price="%.8g" % r["exit_price"], fees=0, tax=0,
                                   net_pnl=round(r["net_krw"]), net_profit=round(r["net_krw"]), buy_amount=r["size"], realized_pct=r["net_pct"], funding_pct=r["funding_pct"], reason=exit_text(r["exit_kind"])))
    executions.sort(key=lambda e: (e["at"], e["id"]), reverse=True)
    pending = [{"id": o["id"], "order_id": o["id"], "market": o["market"], "code": o["market"], "name": coin(o["market"]), "tf": TF, "strategy": TF, "side": "BUY", "side_real": "BUY",
                "leg_side": "LONG", "rule": o["sleeve"], "rule_title": title(o["sleeve"]), "price": o["limit_price"], "limit_price": o["limit_price"], "status": "WAITING", "status_label": "지정가 대기", "submitted_at": iso(o["placed_at"]), "signal_at": iso(o["signal_day"] * 86400),
                "valid_until": iso((o["valid_day"] + 1) * 86400), "account": o["acct"], "currency": "USDT" if o["perp"] else "KRW", "perp": bool(o["perp"]),
                "reason": "%s · %s" % (RULES[o["sleeve"]][1], RULES[o["sleeve"]][2])} for o in orders]
    acc = state["accounts"]
    active = {a: acc[a]["cash"] + worth[a] for a in acc}
    transit = sum(t["net"] for t in state["in_transit"])
    both = sum(active.values())
    vault = {a: acc[a]["vault"] for a in acc}
    total = both + transit + sum(vault.values())
    reg = state.get("regime") or {}
    done = state.get("last_transfer_day")
    wait = 0 if done is None else max(0, done + C.ALLOC_COOLDOWN_DAYS - int(state["last_day"] or 0))
    unified = {
        "ready": True, "seed": int(state.get("seed", B.SEED)), "total": round(total), "active": round(both), "vault": round(sum(vault.values())), "in_transit": round(transit), "transfer_fees": round(state["transfer_fees"]),
        "regime": reg.get("regime"), "regime_title": REGIME.get(reg.get("regime"), "확인 중"), "target_long_weight": reg.get("target_long_weight"), "long_weight": active[B.LONG] / both if both > 0 else None,
        "btc_close": reg.get("btc_close"), "btc_ma50": reg.get("btc_ma50"), "btc_ma200": reg.get("btc_ma200"),
        "accounts": [{"id": a, "title": ACCOUNT[a], "active": round(active[a]), "cash": round(acc[a]["cash"]), "invested": round(invested[a]), "vault": round(vault[a]), "month_pnl": round(acc[a]["month_pnl"]),
                      "weight": active[a] / both if both > 0 else None} for a in (B.LONG, B.SHORT)],
        "last_transfer_day": done, "next_transfer_days": wait, "transfer_reason": log.get("transfer"), "switch_equity": C.VALUE_DCA_MIN_EQUITY_KRW,
        "switches": [{"id": s, "title": title(s), "on": total >= m} for s, m in (("VALUE_DCA", C.VALUE_DCA_MIN_EQUITY_KRW), ("BEAR_CORE_TOP4", C.BEAR_CORE_MIN_EQUITY_KRW))],
        "last_day": state["last_day"], "last_scan": log, "months": months, "status": _status(root)}
    closed, wins, realized = int(agg["closed"] or 0), int(agg["wins"] or 0), round(agg["pnl"] or 0.0)
    fees = round(state["transfer_fees"])
    win = 100.0 * wins / closed if closed else None
    account = {"tf": TF, "cash": round(sum(acc[a]["cash"] for a in acc) + transit), "seed": int(state.get("seed", B.SEED)), "realized_pnl": realized, "unrealized_pnl": round(unreal)}
    perf = {TF: {"realized_won": realized, "holding_won": round(unreal), "total_trades": agg["n"], "bought_count": agg["n"], "open_count": len(opened), "closed_count": closed, "pending_count": len(pending), "win_rate": win}}
    return {"schema": "phone-v133", "origin": "phone", "accounts": [account], "positions": opened, "pending": pending, "executions": executions, "performance_by_frame": perf, "realized_pnl": realized, "unrealized_pnl": round(unreal),
            "total_pnl": realized + round(unreal), "transfer_fees": fees, "win_rate": win, "positions_count": len(opened), "pending_count": len(pending), "unified": unified}


def add_to_hub(out, root):
    node = out.setdefault("coin", {}).setdefault("unified", {})
    node["ledger"] = ledger_record(root)
    node.setdefault("research", {"items": [], "signals": 0, "load_status": "OK", "source": "UNIFIED_V042"})
    return out


# ------------------------------------------------------------------ the basis of one trade (detail screen)
def basis(root, pid, side):
    """{'verified_trade_basis': text} with the numbers the ledger kept, or {}."""
    cx = LG.read_only(root)
    if cx is None:
        return {}
    try:
        r = cx.execute("SELECT * FROM u_positions WHERE id=?", (int(pid),)).fetchone()
    finally:
        cx.close()
    if r is None:
        return {}
    rule, unit = RULES.get(r["sleeve"], (r["sleeve"], "", "", "")), " USDT" if r["perp"] else "원"
    when = lambda ts: dt.datetime.fromtimestamp(int(ts), KST).strftime("%m-%d %H:%M")
    if str(side).upper() in ("SELL", "매도"):
        parts = ["청산 · %s(%s)" % (exit_text(r["exit_kind"]), rule[0]), "진입가 %.8g%s → 청산가 %.8g%s" % (r["entry"], unit, r["exit_price"] or 0, unit), "실현 %+.2f%% (비용 반영)" % (r["net_pct"] or 0)]
        if r["funding_pct"]:
            parts.append("펀딩 %+.3f%%" % r["funding_pct"])
        if r["exit_at"]:
            parts.append("보유 %.1f시간 (%s → %s)" % ((r["exit_at"] - r["entry_at"]) / 3600.0, when(r["entry_at"]), when(r["exit_at"])))
    else:
        parts = ["진입 · %s" % rule[0], rule[1], rule[2] + (" %.8g%s" % (r["limit_price"], unit) if r["limit_price"] else ""), "체결가 %.8g%s" % (r["entry"], unit), "체결 시각 " + when(r["entry_at"]), "청산 규칙: " + rule[3]]
        try:
            snap = json.loads(r["research"])
        except ValueError:
            snap = {}
        if snap.get("reason_ko"):
            parts.append("기록된 사유: " + str(snap["reason_ko"]))
    return {"verified_trade_basis": " · ".join(p for p in parts if p)}


def closed_rows(root):
    """The closed trades with their real exit instant (post-exit study)."""
    cx = LG.read_only(root)
    if cx is None:
        return []
    try:
        return [dict(r) for r in cx.execute("SELECT * FROM u_positions WHERE status='CLOSED' ORDER BY id")]
    finally:
        cx.close()
