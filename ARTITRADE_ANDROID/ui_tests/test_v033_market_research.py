"""ARTITRADE v033: score cohorts must be time-ordered, never retrospective fills."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parents[1]/'app/src/main/python'))
import market_research_v033 as m

class MarketRegimeTests(unittest.TestCase):
    def test_stock_original_score_scale(self):
        a=m.stock_score({'KOSPI':1.5,'KOSDAQ':2.0,'NASDAQ':1.8}, {})
        self.assertEqual(a['score'],100)
        b=m.stock_score({'KOSPI':-1.5,'KOSDAQ':-2.0,'NASDAQ':-1.8}, {})
        self.assertEqual(b['score'],-100)
        self.assertLess(a['coverage'],1.0)
        self.assertIsNone(m.stock_score({}, {})['score'])

    def test_crypto_breadth_missing_candles_cannot_make_score(self):
        self.assertIsNone(m.coin_score([], [], [])['score'])

    def test_stale_market_snapshot_is_not_claimed_current(self):
        old={'score':55,'asof':1000,'status':'정상','factors':[]}
        result=m.display_snapshot('stock',old,now=1000+3700)
        self.assertTrue(result['stale'])
        self.assertIsNone(result['score'])
        self.assertIn('거래 일정 확인 필요',result['status'])
        failure=m.display_snapshot('coin',old,now=1005,poll_error='업비트 오류')
        # v0.0.4: a failed external fetch must immediately invalidate the
        # cached positive score; history remains but no stale BUY permission.
        self.assertTrue(failure['stale'])
        self.assertIsNone(failure['score'])
        self.assertIn('업비트 오류',failure['status'])

    def test_score_band_clock_still_runs_but_the_holding_cohort_is_no_longer_recorded(self):
        # 1.0.4 (#228, owner 12-04): "how far HELD positions moved while a band was active" is discarded; the figure is now the result of finished trades by the
        # score at their BUY (trade_score_v104 / AnalysisV0990). The band segments and the observed-time clock stay.
        with tempfile.TemporaryDirectory() as d:
            db=m.ScoreLedger(Path(d)/'market.sqlite3')
            a={'stock/at/5m/1':-4.0,'stock/ma/30m/2':3.0}
            db.record_score('stock',55,100000,a,{"source":"TEST"})
            db.observe_positions('stock', {'stock/at/5m/1':2.0,'stock/ma/30m/2':5.0},100060)
            snap=db.snapshot('stock')
            self.assertEqual(snap['active_band'],'40~59')
            self.assertIsNone(snap['active_avg_change_pp'])
            self.assertEqual(snap['active_count'],0)
            db.record_score('stock',20,100120,{'stock/at/5m/1':2.0}, {"source":"TEST"})
            snap=db.snapshot('stock')
            self.assertEqual(snap['active_band'],'20~39')
            self.assertTrue(all(row['position_segments']==0 and row['avg_change_pp'] is None for row in snap['bands']))
            self.assertGreater(next(r['observed_seconds'] for r in snap['bands'] if r['band']=='40~59'),0)      # the clock of the band the score left
            db.close()

    def test_same_band_does_not_reset_the_segment(self):
        with tempfile.TemporaryDirectory() as d:
            db=m.ScoreLedger(Path(d)/'market.sqlite3')
            db.record_score('coin',55,100000,{'coin/general/5m/BTC':-4}, {})
            db.record_score('coin',59,100100,{'coin/general/5m/BTC':0}, {})
            db.observe_positions('coin', {'coin/general/5m/BTC':2,'coin/ma/5m/ETH':30},100120)
            s=db.snapshot('coin')
            self.assertEqual(s['active_band'],'40~59')
            self.assertEqual(s['active_since'],100000)
            db.close()

    def test_market_score_join_rejects_future_and_old(self):
        with tempfile.TemporaryDirectory() as d:
            db=m.ScoreLedger(Path(d)/'market.sqlite3')
            db.record_score('coin',55,200000,{}, {})
            self.assertIsNone(db.score_at('coin',199999))
            self.assertEqual(db.score_at('coin',200001,max_age_seconds=300),55)
            self.assertIsNone(db.score_at('coin',200800,max_age_seconds=300))
            db.close()

    def test_invalid_historical_observation_or_missing_entry_is_excluded(self):
        x={'stock/at/5m/7':{'entry_price':100,'last_price':96,'qty':3},
           'stock/ma/30m/8':{'entry_price':None,'last_price':100,'qty':2},
           'stock/at/5m/9':{'entry_price':100,'last_price':None,'qty':3}}
        self.assertEqual(m.holding_returns(x),{'stock/at/5m/7':-4.0})

if __name__=='__main__':unittest.main()
