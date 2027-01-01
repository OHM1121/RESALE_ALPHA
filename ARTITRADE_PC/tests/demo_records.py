"""SYNTHETIC records for screen tests and screenshots (never real trades). Shape follows hub_records_ui(): <market>.<strategy>.ledger.{positions,pending,executions,...}."""
import json, random, sys, datetime as dt
KST = dt.timezone(dt.timedelta(hours=9))
def build(seed=7):
    rnd = random.Random(seed); now = dt.datetime(2026, 12, 13, 22, 0, tzinfo=KST); rec = {"coin": {}, "stock": {}}
    def ts(h): return (now - dt.timedelta(hours=h)).isoformat()
    def led(pos, ex, pend, extra=None, tf="60m"):
        for p in pos: p.setdefault("tf", tf)
        real = sum(e["net_profit"] for e in ex if e["side"] == "SELL"); un = sum(p["unrealized_pnl"] for p in pos)
        d = {"schema": "demo", "accounts": [], "positions": pos, "pending": pend, "executions": ex, "performance_by_frame": {}, "realized_pnl": real, "unrealized_pnl": un, "total_pnl": real + un, "win_rate": None, "positions_count": len(pos), "pending_count": len(pend), "load_diagnostic": {"stage": "OK"}}
        d.update(extra or {}); return {"ledger": d, "research": {}}
    def coin_set(n_pos, n_ex, extra=None, tf="60m"):
        names = ["KRW-BTC", "KRW-ETH", "KRW-XRP", "KRW-SOL", "KRW-DOGE", "KRW-ADA", "KRW-AVAX", "KRW-LINK"]; pos = []; ex = []
        for i in range(n_pos):
            e = rnd.uniform(500, 90_000_000) if i == 0 else rnd.uniform(300, 60000); r = rnd.uniform(-.04, .06); q = 400000 / e
            pos.append({"code": names[i % 8], "entry_price": e, "last_price": e * (1 + r), "qty": q, "unrealized_pnl": (e * r) * q, "stop_loss_price": e * .95, "first_profit_target": e * 1.05, "buy_at": ts(rnd.uniform(1, 40)), "buy_amount": e * q})
        for i in range(n_ex):
            c = names[i % 8]; pr = rnd.uniform(500, 60000); side = "BUY" if i % 2 == 0 else "SELL"
            ex.append({"code": c, "side": side, "price": pr, "net_profit": (rnd.uniform(-9000, 21000) if side == "SELL" else 0), "position_id": f"P{i//2}", "at": ts(2 + i * 5)})
        return led(pos, ex, [{"code": names[(n_pos + 1) % 8], "status": "지정가 대기", "at": ts(1.2), "reason": "BTC 대비 상대 저평가 대기"}], extra, tf)
    rec["coin"]["swap"] = coin_set(3, 36, {"swap": {"seed": 2000000, "equity": 2412300, "withdrawn": 61200, "months": [], "regime": None, "status": {}}})
    uni = coin_set(3, 24, tf="day"); ul = uni["ledger"]
    for p, (rule, acct) in zip(ul["positions"], (("BULL", "LONG"), ("FLUSH", "LONG"), ("LOW20", "SHORT"))):
        perp = acct == "SHORT"; p.update({"rule": rule, "rule_title": {"BULL": "상승장 주도주", "FLUSH": "급락 반등", "LOW20": "20일 신저가 숏"}[rule], "leg_side": acct, "account": acct, "perp": perp, "short": perp, "currency": "USDT" if perp else "KRW", "net_pnl": p["unrealized_pnl"], "strategy": "day"})
        if perp: p.update({"code": "KRW-SOL", "entry_price": 182.4, "last_price": 176.9, "qty": 400000 / 1400 / 182.4, "buy_amount": 400000, "funding_pct": 0.03, "unrealized_pnl": 11220, "net_pnl": 11220})
    ul["unrealized_pnl"] = sum(p["unrealized_pnl"] for p in ul["positions"]); ul["total_pnl"] = ul["realized_pnl"] + ul["unrealized_pnl"]
    active = 8000000 + ul["total_pnl"] - 90000; a_act = round(active * .68); b_act = round(active - a_act); inv_a = sum(p["buy_amount"] for p in ul["positions"][:2])
    ul["unified"] = {"ready": True, "seed": 8000000, "total": round(active + 90000), "active": round(active), "vault": 90000, "in_transit": 0, "transfer_fees": 0, "regime": "TRANSITION", "regime_title": "전환기", "target_long_weight": .6, "long_weight": .68,
                     "accounts": [{"id": "LONG", "title": "계좌 A · 업비트 현물", "active": a_act, "cash": round(a_act - inv_a), "invested": round(inv_a), "vault": 60000, "month_pnl": 1, "weight": .68},
                                  {"id": "SHORT", "title": "계좌 B · USDT 선물", "active": b_act, "cash": b_act - 411220, "invested": 400000, "vault": 30000, "month_pnl": 1, "weight": .32}],
                     "next_transfer_days": 12, "switches": [{"id": "VALUE_DCA", "title": "저평가 적립", "on": False}, {"id": "BEAR_CORE_TOP4", "title": "대형 코인 하락장 숏", "on": False}], "last_scan": {"skipped": [["LONG", "KRW-XRP", "자리 없음"]]}, "status": {}, "months": []}
    rec["coin"]["unified"] = uni
    rec["coin"]["panic"] = coin_set(2, 12); rec["coin"]["ma"] = coin_set(4, 18, tf="30m"); rec["coin"]["shared"] = {}
    for s in ("sref", "sma", "general", "trend"): rec["coin"][s] = coin_set(0, 0)
    def stock_set(n_pos, n_ex):
        out = coin_set(0, 0); led_ = out["ledger"]; names = [("A005930", "삼성전자", 71200), ("A000660", "SK하이닉스", 182000), ("A035720", "카카오", 41500)]
        pos = []
        for i in range(n_pos):
            c, nm, e = names[i]; r = rnd.uniform(-.03, .05); q = 8
            pos.append({"code": c, "name": nm, "entry_price": e, "stock_quote_checked_v066": True, "stock_quote_display_price": e * (1 + r), "qty": q, "unrealized_pnl": e * r * q, "stop_loss_price": e * .93, "first_profit_target": e * 1.06, "buy_at": ts(30), "buy_amount": e * q})
        led_["positions"] = pos; led_["unrealized_pnl"] = sum(p["unrealized_pnl"] for p in pos); led_["positions_count"] = n_pos
        ex = [{"code": "A005930", "name": "삼성전자", "side": "SELL", "price": 72000, "net_profit": 5200 * (1 if i % 3 else -1), "position_id": f"S{i}", "at": ts(20 + i * 24)} for i in range(5)]
        led_["executions"] = ex; led_["realized_pnl"] = sum(e["net_profit"] for e in ex); led_["total_pnl"] = led_["realized_pnl"] + led_["unrealized_pnl"]; return out
    rec["stock"]["at"] = {"ledger": {"schema": "demo", "positions": [], "executions": [], "realized_pnl": 0, "unrealized_pnl": 0, "gmo": stock_set(2, 5)["ledger"], "ma_subledger": stock_set(1, 3)["ledger"], "load_diagnostic": {"stage": "OK"}}, "research": {}}
    rec["stock"]["cw"] = stock_set(0, 4); rec["stock"]["trend"] = stock_set(0, 0); rec["stock"]["shared"] = {}
    rec["_snapshot"] = {"started": True, "errors": [{"at": "2026-12-13T21:10:00+09:00", "stage": "demo_stage", "type": "DemoError", "message": "데모용 오류 기록 (실제 아님)"}]}
    return rec
if __name__ == "__main__": json.dump(build(), open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False)
