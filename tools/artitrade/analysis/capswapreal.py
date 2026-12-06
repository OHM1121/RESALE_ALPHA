"""2026-12-06 (owner: 'did you check that buying and selling really work?'): the PROGRAM engine (swap_engine_v133.scan, day by day, as the daily scan thread calls it) is run on the REAL 2-year daily candles of the research
(Upbit KRW coins from hourly bars, Binance perpetuals as the short leg) and compared with the research trades (capcompound.raw('U')) and the research account (capwdtrade.sim mode D). Same candles, same universe (the research's 60 coins),
no filter. Env ARTITRADE_ANALYSIS_WORK = ana3y."""
import os, sys, collections, datetime as dt
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "ARTITRADE_ANDROID", "app", "src", "main", "python"))
os.environ.setdefault("ARTITRADE_ANALYSIS_WORK", "/tmp/claude-0/ana3y"); os.environ.setdefault("ARTITRADE_ANALYSIS_WORK2", os.environ["ARTITRADE_ANALYSIS_WORK"])
import capcompound as C, capwdtrade as W2, capmasters as M, capshort2 as S
import swap_engine_v133 as E


def main():
    ad = M.daily_all(); perp = S.load_perp()
    krw = {m: [(int(r.d), float(r.o), float(r.h), float(r.l), float(r.c)) for r in D.itertuples()] for m, (D, cost) in ad.items()}
    pp = {}
    for coin, (D, ft, fr) in perp.items():
        pp["KRW-" + coin] = [(int(r.d), float(r.o), float(r.h), float(r.l), float(r.c)) for r in D.itertuples()]
    order = {m: i for i, m in enumerate(ad)}
    spreads = {m: max(0.0, cost - 0.10) for m, (D, cost) in ad.items()}                   # research cost = fee 0.10 + spread
    first = min(r[0] for r in krw["KRW-BTC"]); last = max(r[0] for r in krw["KRW-BTC"])
    st = E.new_state(); events = []
    for day in range(first + 150, last + 1):
        k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}
        p = {m: [r for r in rows if r[0] <= day] for m, rows in pp.items()}
        opens = {}
        for m, rows in krw.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt: opens[("LONG", m)] = nxt[0][1]
        for m, rows in pp.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt: opens[("SHORT", m)] = nxt[0][1]
        events += E.scan(st, day, k, p, spreads=spreads, create_orders=True, caps=True, order=order, opens=opens)
    ent = {e["id"]: e for e in events if e["type"] == "ENTRY"}
    ex = [e for e in events if e["type"] == "EXIT"]
    mine = sorted([(ent[e["id"]]["day"], e["side"], e["market"][4:], e["day"], e["net_pct"], e["pnl"]) for e in ex])
    print("프로그램 엔진(실제 일봉 %d일 ~ %d일): 주문 %d건, 체결 %d건, 청산 %d건, 체결 못 한 주문 %d건, 한도로 건너뜀 %d건" % (first, last, sum(1 for e in events if e["type"] == "ORDER"), len(ent), len(ex), sum(1 for e in events if e["type"] == "EXPIRED"), sum(1 for e in events if e["type"] == "SKIPPED")))
    book = E.Book(state=st["book"])
    print("프로그램 엔진 월별 정산 %d개월, 계좌 %s원 + 빼낸 돈 %s원 + 보유 중 %d건" % (len(book.months), format(round(book.cash), ","), format(round(book.pool), ","), len(book.open)))
    # research on the same candles and window
    C.START = (first + 150) * 86400
    tr = sorted(C.raw("U"), key=lambda x: x["t0"])
    W2.SEED = 2000000
    taken, log, total, pool, cash, entc, cl = W2.sim(tr, "D", first=(2024, 1), last=(2026, 11))
    print("연구 엔진: 진입 %d건, 계좌 %s원 + 빼낸 돈 %s원 (총 %s원)" % (len(taken), format(round(cash), ","), format(round(pool), ","), format(round(total), ",")))
    # trade-level comparison (uncapped trades of the research vs the program's executed + skipped)
    res = {(x["t0"] // 86400, "LONG" if x["side"] == "롱" else "SHORT", x["m"][4:] if x["m"].startswith("KRW-") else x["m"]): x for x in tr}
    got = {(a, b, c): (d, e) for a, b, c, d, e, f in mine}
    cut = (last - 10)
    same = diff = 0; only_res = []; only_mine = []
    for key, x in res.items():
        if key[0] > cut: continue
        if key in got:
            if abs(got[key][1] - x["r"]) < 0.01 and got[key][0] == x["t1"] // 86400: same += 1
            else: diff += 1
        else:
            only_res.append(key)
    for key in got:
        if key not in res and key[0] <= cut: only_mine.append(key)
    skipped_ids = {e["id"] for e in events if e["type"] == "SKIPPED"}
    skipped = {(e["day"], e["side"], e["market"][4:]) for e in events if e["type"] == "SKIPPED"}
    print("거래 비교(체결일 기준, 끝 10일 제외): 연구 %d건 중 같음 %d건, 값 다름 %d건, 연구에만 있음 %d건 (그중 한도로 건너뜀 %d건), 프로그램에만 있음 %d건" % (sum(1 for k in res if k[0] <= cut), same, diff, len(only_res), sum(1 for k in only_res if k in skipped), len(only_mine)))
    print("연구에만 있고 건너뛴 것도 아닌 것(앞 8건):", [k for k in only_res if k not in skipped][:8])
    print("프로그램에만 있는 것(앞 8건):", only_mine[:8])


if __name__ == "__main__" and not (len(sys.argv) > 1 and sys.argv[1] == "taken"):
    main()


def compare_taken():
    """The trades the research account took against the trades the program took (same candles)."""
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        main_res = main_state()
    mine, taken, events = main_res
    got = {(a, b, c): (d, e) for a, b, c, d, e, f in mine}
    tk = {(o["t0"] // 86400, "LONG" if o["side"] == "롱" else "SHORT", o["m"][4:] if o["m"].startswith("KRW-") else o["m"]): o for o in taken}
    both = [k for k in tk if k in got]
    only_r = [k for k in tk if k not in got]; only_m = [k for k in got if k not in tk]
    longs = [k for k in both if k[1] == "LONG"]; shorts = [k for k in both if k[1] == "SHORT"]
    dl = [abs(got[k][1] - tk[k]["r"]) for k in longs]; ds = [abs(got[k][1] - tk[k]["r"]) for k in shorts]
    ex_day = sum(1 for k in both if got[k][0] != tk[k]["t1"] // 86400)
    print("연구 진입 %d건 / 프로그램 진입 %d건: 같은 거래 %d건 (롱 %d건, 숏 %d건), 연구에만 %d건, 프로그램에만 %d건" % (len(tk), len(got), len(both), len(longs), len(shorts), len(only_r), len(only_m)))
    print("같은 거래의 청산일이 다른 것 %d건; 롱 수익률 차이 최대 %.4f%%p (평균 %.4f%%p); 숏 수익률 차이 최대 %.2f%%p (평균 %.2f%%p, 프로그램은 펀딩비 0으로 계산하는 부분)" % (ex_day, max(dl or [0]), sum(dl) / max(1, len(dl)), max(ds or [0]), sum(ds) / max(1, len(ds))))
    print("연구에만 있는 거래(앞 6건):", only_r[:6]); print("프로그램에만 있는 거래(앞 6건):", only_m[:6])


def main_state():
    ad = M.daily_all(); perp = S.load_perp()
    krw = {m: [(int(r.d), float(r.o), float(r.h), float(r.l), float(r.c)) for r in D.itertuples()] for m, (D, cost) in ad.items()}
    pp = {"KRW-" + coin: [(int(r.d), float(r.o), float(r.h), float(r.l), float(r.c)) for r in D.itertuples()] for coin, (D, ft, fr) in perp.items()}
    order = {m: i for i, m in enumerate(ad)}; spreads = {m: max(0.0, cost - 0.10) for m, (D, cost) in ad.items()}
    first = min(r[0] for r in krw["KRW-BTC"]); last = max(r[0] for r in krw["KRW-BTC"])
    st = E.new_state(); events = []
    for day in range(first + 150, last + 1):
        k = {m: [r for r in rows if r[0] <= day] for m, rows in krw.items()}; p = {m: [r for r in rows if r[0] <= day] for m, rows in pp.items()}
        opens = {}
        for m, rows in krw.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt: opens[("LONG", m)] = nxt[0][1]
        for m, rows in pp.items():
            nxt = [r for r in rows if r[0] == day + 1]
            if nxt: opens[("SHORT", m)] = nxt[0][1]
        events += E.scan(st, day, k, p, spreads=spreads, create_orders=True, caps=True, order=order, opens=opens)
    ent = {e["id"]: e for e in events if e["type"] == "ENTRY"}
    mine = sorted([(ent[e["id"]]["day"], e["side"], e["market"][4:], e["day"], e["net_pct"], e["pnl"]) for e in events if e["type"] == "EXIT"])
    C.START = (first + 150) * 86400
    tr = sorted(C.raw("U"), key=lambda x: x["t0"]); W2.SEED = 2000000
    taken = W2.sim(tr, "D", first=(2024, 1), last=(2026, 11))[0]
    return mine, taken, events


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "taken":
    compare_taken()
