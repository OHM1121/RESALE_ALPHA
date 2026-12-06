"""2026-12-06 (owner: 'analyse the executed history: which time frame was the best for each strategy, stock and coin; if the best frame ends in a loss write: 폐기 고려'). Rule R21: reuses load.py. Closed positions only (realised). Exports: E1 = 12-04 export (history 2026-11-21 .. 12-04), E2 = 12-05 15:18 export (new epoch after the 1.1.4 wallet reset, entries from 12-04 23:59). Env ARTITRADE_E1 / ARTITRADE_E2 = the restored folders. Best frame = largest total net profit in won; n < 5 is marked 'sample too small'. Virtual shorts (E2 short ledgers) are listed separately and are not part of any profit total (owner rule 1.2.3)."""
import os, sys, sqlite3, json, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
E1 = os.environ.get("ARTITRADE_E1", "/tmp/claude-0/err1204/restored"); E2 = os.environ.get("ARTITRADE_E2", "/tmp/exp1205/restored2")


def con(path):
    return sqlite3.connect("file:%s?mode=ro&immutable=1" % path, uri=True)


def rows(path, sql, a=()):
    c = con(path); c.row_factory = sqlite3.Row
    return [dict(r) for r in c.execute(sql, a)]


def coin_positions(root, db):
    out = []
    path = os.path.join(root, db)
    if not os.path.exists(path):
        return out
    for p in rows(path, "select * from positions where status='CLOSED'"):
        ex = rows(path, "select side,net_pnl from executions where position_id=? order by at,id", (p["id"],))
        sells = [e for e in ex if e["side"] == "SELL"]
        if not sells:
            continue
        net = sum(float(e["net_pnl"] or 0) for e in sells)
        inv = float(p["entry"]) * float(p["qty0"]) + float(p.get("entry_fee") or 0)
        out.append((p["tf"], net, inv))
    return out


def stock_at(root):
    path = os.path.join(root, "stock/ARTITRADE_D.sqlite3"); out = []
    if not os.path.exists(path):
        return out
    for p in rows(path, "select * from positions where status='CLOSED'"):
        ex = rows(path, "select side,qty,price,fees,tax,gross from executions where position_id=?", (p["id"],))
        buy = sum(float(e["qty"]) * float(e["price"]) + float(e["fees"] or 0) for e in ex if e["side"] == "BUY")
        sell = sum(float(e["qty"]) * float(e["price"]) - float(e["fees"] or 0) - float(e["tax"] or 0) for e in ex if e["side"] == "SELL")
        if buy <= 0:
            buy = float(p["entry_price"]) * float(p["entry_qty"]) + float(p["entry_fee"] or 0)
        if sell:
            out.append((p["tf"], sell - buy, buy))
    return out


def stock_ma(root):
    path = os.path.join(root, "stock/MA_EPOCH_V067/STOCK_MA_ENGINE_V1/ma_paper.sqlite3"); out = []
    if not os.path.exists(path):
        return out
    for p in rows(path, "select * from positions where status='CLOSED'"):
        ex = rows(path, "select side,net_profit from executions where position_id=?", (p["id"],))
        net = sum(float(e["net_profit"] or 0) for e in ex if e["side"] == "SELL")
        out.append((p["tf"], net, float(p["entry"]) * float(p["qty0"])))
    return out


def stock_close(root):
    path = os.path.join(root, "stock/close/AT_CLOSE_PAPER.sqlite3"); out = []
    if not os.path.exists(path):
        return out
    for p in rows(path, "select * from positions where status='CLOSED'"):
        ex = rows(path, "select side,net_realized from executions where position_id=?", (p["id"],))
        net = sum(float(e["net_realized"] or 0) for e in ex if e["side"] == "SELL")
        out.append(("close", net, float(p["entry_price"]) * float(p["entry_qty"])))
    return out


def short_positions(root, db):
    path = os.path.join(root, db); out = []
    if not os.path.exists(path):
        return out
    for p in rows(path, "select tf,rule,net_krw,notional from positions where status='CLOSED'"):
        out.append((p["tf"], p["rule"], float(p["net_krw"] or 0), float(p["notional"] or 0)))
    return out


def summarise(name, items, order=("5m", "30m", "60m", "day", "close")):
    by = collections.defaultdict(list)
    for tf, net, inv in items:
        by[tf].append((net, inv))
    res = []
    for tf in sorted(by, key=lambda t: order.index(t) if t in order else 9):
        xs = by[tf]; net = sum(n for n, i in xs); wins = sum(1 for n, i in xs if n > 0)
        ret = [100.0 * n / i for n, i in xs if i]
        res.append(dict(tf=tf, n=len(xs), wins=wins, net=net, mean=sum(ret) / len(ret) if ret else 0.0))
    return res


def show(market, name, res):
    if not res:
        print("| %s | %s | (체결 이력 없음) | - | - | - | - | 자료 없음 |" % (market, name)); return
    best = max(res, key=lambda r: r["net"])
    for r in res:
        mark = ""
        if r is best:
            mark = "가장 우수" + (" · **폐기 고려**(손실)" if r["net"] <= 0 else "") + (" · 표본 부족" if r["n"] < 5 else "")
        print("| %s | %s | %s | %d건 | %d건 (%.0f%%) | %s원 | %+.2f%% | %s |" % (market, name, r["tf"], r["n"], r["wins"], 100.0 * r["wins"] / r["n"], format(round(r["net"]), "+,"), r["mean"], mark))


def main():
    print("| 시장 | 전략 | 시간봉 | 청산 완료 | 이긴 거래 | 순손익 합 | 평균 수익률 | 판정 |\n|---|---|---|---|---|---|---|---|")
    coin_ref = coin_positions(E1, "coin/base/upbit_paper.sqlite3") + coin_positions(E2, "coin/base/upbit_paper.sqlite3")
    coin_ma = coin_positions(E1, "coin/ma_epoch_v067/upbit_paper.sqlite3") + coin_positions(E2, "coin/ma_epoch_v067/upbit_paper.sqlite3")
    coin_tr = coin_positions(E1, "coin/trend/market_trend_wallet_v054.sqlite3") + coin_positions(E2, "coin/trend/market_trend_wallet_v054.sqlite3")
    show("코인", "기준봉", summarise("ref", coin_ref)); show("코인", "MA", summarise("ma", coin_ma)); show("코인", "마켓트렌드", summarise("trend", coin_tr))
    show("주식", "기준봉(AT)", summarise("at", stock_at(E1) + stock_at(E2))); show("주식", "MA", summarise("sma", stock_ma(E1) + stock_ma(E2)))
    show("주식", "종가베팅", summarise("close", stock_close(E1) + stock_close(E2)))
    tr_s = coin_positions(E1, "stock/trend/market_trend_wallet_v054.sqlite3")
    show("주식", "마켓트렌드", summarise("strend", tr_s)); print("| 주식 | 수급매매(GMO) | (이 기간 체결 이력 없음) | - | - | - | - | 자료 없음 |")
    print("\n참고 — 가상 숏(12-05 내보내기, 합계에 넣지 않음), 규칙 4가지(롱 참고 규칙 제외) 합산:")
    sp = [x for x in short_positions(E2, "coin/short_ref/short_paper.sqlite3") if x[1] in ("SHORT_SAME", "SHORT_MIRROR", "SHORT_FULL", "SHORT_FULL_MIRROR")]
    print("| 시장 | 전략 | 시간봉 | 청산 완료 | 이긴 거래 | 순손익 합 | 평균 수익률 | 판정 |\n|---|---|---|---|---|---|---|---|")
    show("코인(가상 숏)", "기준봉(S)", summarise("sref", [(tf, n, i) for tf, rule, n, i in sp])); show("코인(가상 숏)", "MA(S)", summarise("sma", [(tf, n, i) for tf, rule, n, i in short_positions(E2, "coin/short_ma/short_paper.sqlite3")]))
    # open counts
    for lab, root, db in (("코인 기준봉 열린", E1, "coin/base/upbit_paper.sqlite3"), ("코인 MA 열린", E1, "coin/ma_epoch_v067/upbit_paper.sqlite3")):
        path = os.path.join(root, db)
        print(lab, rows(path, "select tf,count(*) n from positions where status!='CLOSED' group by tf"))


if __name__ == "__main__":
    main()
