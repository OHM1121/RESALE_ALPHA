"""1.6.6 (owner 2026-12-13: "the app must never crash because of the program"; issue #296).

Evidence (error export of 12-11 / 12-12, `engine_hang_dump_v0310`): the engine heartbeat went stale for 104-108 s four times on 12-11
(11:20, 11:23, 15:03, 18:15) and twice (15:05, 18:17) for 258-259 s, where the hang watchdog ended the process; the Activity of an ended
process is gone, so the owner found the app closed ("튕김"). In 4 of the 5 dumps the vendor thread ARTITRADE_STOCK_MA_SHARED_FEED_SCAN stood in
`stock_ma_engine.scan_completed` line 182 (the per-code `SELECT ... FROM bars`) - the 15:03:27 and 15:05:57 dumps even show the SAME line.

Why that stalls everything: `StockMAService.scan_completed` holds `self.lock` for the WHOLE scan (every code of every due time frame: one bars query, one
`ma_reference_decision`, then a NEW sqlite connection + commit per code) and `on_tick` / `watched_codes` / `pinned_stocks` take the same lock for every KRX
print. While the scan runs, the realtime thread blocks behind it, the frame backlog grows (the known FEED_PIPELINE_SATURATION family) and ~50 of the ~100
Python threads wait on locks.

This module replaces the method by one with the SAME writes in the SAME order but a short lock:
  phase 1 (no MA lock): read the bars and run `ma_reference_decision` for every code;
  phase 2 (`self.lock`, ONE connection, ONE transaction): insert the research rows and the candidates, then `_refresh_watched()`.
The vendor core stays untouched (hash-locked); `install()` rebinds the class attribute before the MarketTrend gate wraps it.
"""
from __future__ import annotations

import time

VERSION = "STOCK_MA_SCAN_FAST_V166"
YIELD_EVERY = 25          # codes between two cooperative pauses of the scanning thread
YIELD_SECONDS = 0.002


def fast_scan_completed(self, due, market_map):
    import json
    from datetime import datetime
    import stock_ma_engine as eng
    if not due:
        return
    names = {str(k): v for k, v in market_map.items()}
    work = []
    for tf, when in due.items():
        rows = []
        with self.market_store.connect() as source:
            refs = source.execute('SELECT DISTINCT code FROM bars WHERE frame=? AND ts=? ORDER BY code', (tf, when)).fetchall()
            n = 0
            for row in refs:
                code = row['code']
                if code not in names:
                    continue
                candles = source.execute('SELECT code,market,ts,open,high,low,close,volume FROM bars WHERE frame=? AND code=? AND ts<=? ORDER BY ts DESC LIMIT 150', (tf, code, when)).fetchall()
                if not candles:
                    continue
                records = list(reversed(candles))
                audit, candidate = eng.ma_reference_decision(records, tf, when)
                rows.append((code, audit, candidate))
                n += 1
                if n % YIELD_EVERY == 0:
                    time.sleep(YIELD_SECONDS)       # let the realtime thread and the heartbeat run
        work.append((tf, when, rows))
    with self.lock:
        with eng._connect(self.db) as c:
            for tf, when, rows in work:
                for code, audit, candidate in rows:
                    c.execute('INSERT INTO research(ts,tf,code,ref_ts,verdict,detail) VALUES(?,?,?,?,?,?)',
                              (datetime.now(eng.KST).isoformat(), tf, code, when, audit.get('decision'), json.dumps(audit, ensure_ascii=False)))
                    if candidate and candidate['ref_ts'] == when:
                        account = c.execute('SELECT * FROM accounts WHERE tf=?', (tf,)).fetchone()
                        held = c.execute("SELECT COUNT(*) FROM positions WHERE tf=? AND status='OPEN'", (tf,)).fetchone()[0]
                        if held >= int(account['max_positions']):
                            continue
                        candidate['name'] = str(names[code][1] if isinstance(names[code], (tuple, list)) and len(names[code]) > 1 else code)
                        c.execute('''INSERT OR IGNORE INTO candidates(tf,code,name,market,ref_ts,created_at,
                                  limit_price,target,score,special,low,close_price,high,bodytop,recovery1,first_fraction,features)
                                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                                  (tf, code, candidate['name'], candidate['market'], when, datetime.now(eng.KST).isoformat(),
                                   candidate['limit'], candidate['target'], candidate['score'], int(candidate['special']),
                                   candidate['low'], candidate['close'], candidate['high'], candidate['bodytop'],
                                   candidate['recovery1'], candidate['first_fraction'], json.dumps(candidate['audit'], ensure_ascii=False)))
        self._refresh_watched()


def install(module=None):
    """Rebind StockMAService.scan_completed once (idempotent); keeps the vendor original as `_v166_original`."""
    if module is None:
        import stock_ma_engine as module
    cls = module.StockMAService
    if getattr(cls.scan_completed, "_v166", False):
        return False
    cls._v166_original = cls.scan_completed
    fast_scan_completed._v166 = True
    cls.scan_completed = fast_scan_completed
    return True
