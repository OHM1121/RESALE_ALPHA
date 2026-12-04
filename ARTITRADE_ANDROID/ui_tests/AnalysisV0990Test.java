package com.artitrade.mobile;

import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

public final class AnalysisV0990Test {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static void trade(JSONArray rows, int id, String entry, String exit, double pnl, double cost, String tf, int sellRows) throws Exception {
        for (int i = 0; i < sellRows; i++)
            rows.put(new JSONObject().put("side", "SELL").put("position_id", id).put("entry_at", entry).put("ts", exit)
                .put("net_pnl", pnl / sellRows).put("buy_amount", cost / sellRows).put("tf", tf));
    }

    public static void main(String[] args) throws Exception {
        JSONArray rows = new JSONArray();
        int id = 1;
        // 14 trades bought 00~04 KST: 3 win, 11 lose (4 of them -4 %); 14 trades bought 08~12: 11 win, 3 lose
        for (int i = 0; i < 14; i++, id++) trade(rows, id, "2026-12-01 02:10:00", "2026-12-01 03:00:00", i < 3 ? 100 : (i < 7 ? -400 : -50), 10000, "5m", i == 0 ? 7 : 1);
        for (int i = 0; i < 14; i++, id++) trade(rows, id, "2026-12-01 09:10:00", "2026-12-01 10:00:00", i < 11 ? 100 : -50, 10000, "30m", 1);
        // a trade without an entry time counts in the totals but not in the by-hour table
        trade(rows, id++, "", "2026-12-01 10:00:00", 10, 1000, "30m", 1);
        rows.put(new JSONObject().put("side", "BUY").put("position_id", 99).put("net_pnl", 5));
        List<AnalysisV0990.Trade> trades = AnalysisV0990.trades(rows);
        check(trades.size() == 29, "29 positions (the 7-row position is ONE trade), BUY ignored, got " + trades.size());
        AnalysisV0990.Result r = AnalysisV0990.analyse(trades);
        check(r.trades == 29 && r.withEntryTime == 28, "28 trades with an entry time");
        AnalysisV0990.Bucket night = r.byHour.get("00~04시"), morning = r.byHour.get("08~12시");
        check(night.n == 14 && night.wins == 3 && morning.n == 14 && morning.wins == 11, "hour buckets");
        check(night.bigLosses == 4, "four losses of -4 % in the night bucket, got " + night.bigLosses);
        check(r.bigLosses == 4 && Math.abs(r.avgBigLossPct - (-4.0)) < 1e-9, "big losses overall");
        check(r.avgHoldMinWin == 50.0 && r.avgHoldMinLoss == 50.0, "hold minutes " + r.avgHoldMinWin);
        // 0.10.2: suggestions say WHAT to change and what the same trades would have earned
        List<AnalysisV0990.Suggestion> sug = AnalysisV0990.suggestions(trades);
        AnalysisV0990.Suggestion five = null;
        for (AnalysisV0990.Suggestion g : sug) if ("FRAME".equals(g.kind) && "5m".equals(g.bucket)) five = g;
        check(five != null && five.n == 14 && five.gain == 1650 && five.pnlOfThose == -1650, "stopping 5m would have added 1,650: " + sug.size());
        check(!five.consistent, "all exits fall in one half here: not consistent");
        // interleaved history: a frame that loses in both halves is recommended first, a winning frame never
        JSONArray two = new JSONArray();
        for (int i = 0; i < 30; i++) {
            String day = "2026-12-" + String.format("%02d", 1 + i % 10);
            trade(two, 100 + i, day + " 02:10:00", day + " 05:00:00", -300, 10000, "30m", 1);
            trade(two, 200 + i, day + " 09:10:00", day + " 11:00:00", 200, 10000, "5m", 1);
        }
        List<AnalysisV0990.Suggestion> best = AnalysisV0990.suggestions(AnalysisV0990.trades(two));
        check(!best.isEmpty() && "FRAME".equals(best.get(0).kind) && "30m".equals(best.get(0).bucket), "30m first: " + best.size());
        check(best.get(0).gain == 9000 && best.get(0).consistent && best.get(0).n == 30, "gain 30 x 300, consistent");
        for (AnalysisV0990.Suggestion g : best) check(!"5m".equals(g.bucket) || !"FRAME".equals(g.kind), "a winning frame is never suggested");
        // a bucket that IS the whole strategy is not suggested (that would be switching the strategy off)
        JSONArray only = new JSONArray();
        for (int i = 0; i < 30; i++) trade(only, 300 + i, "2026-12-01 02:10:00", "2026-12-0" + (1 + i % 5) + " 05:00:00", -100, 10000, "30m", 1);
        for (AnalysisV0990.Suggestion g : AnalysisV0990.suggestions(AnalysisV0990.trades(only))) check(!"FRAME".equals(g.kind), "single-frame strategy: no frame suggestion");
        // -3 % stop: five trades of -6 % -> cut at -3 % would have added 3 % of cost each (upper bound)
        JSONArray stop = new JSONArray();
        for (int i = 0; i < 6; i++) trade(stop, 400 + i, "2026-12-01 02:10:00", "2026-12-01 05:00:00", -600, 10000, "30m", 1);
        for (int i = 0; i < 20; i++) trade(stop, 500 + i, "2026-12-0" + (1 + i % 9) + " 09:10:00", "2026-12-0" + (1 + i % 9) + " 11:00:00", 50, 10000, "30m", 1);
        AnalysisV0990.Suggestion st = null;
        for (AnalysisV0990.Suggestion g : AnalysisV0990.suggestions(AnalysisV0990.trades(stop))) if ("STOP".equals(g.kind)) st = g;
        check(st != null && st.n == 6 && st.gain == 6 * 300, "stop gain 6 x 300: " + (st == null ? "none" : st.gain));
        // too little evidence: nothing is claimed
        JSONArray few = new JSONArray();
        for (int i = 1; i <= 8; i++) trade(few, i, "2026-12-01 02:10:00", "2026-12-01 03:00:00", -10, 1000, "5m", 1);
        check(AnalysisV0990.analyse(AnalysisV0990.trades(few)).remarks.isEmpty(), "n < 12: no remark");
        check(AnalysisV0990.analyse(AnalysisV0990.trades(null)).trades == 0, "null input");
        // 1.0.4: the market score AT THE BUY decides the band, not how the market moved while the trade was held
        check("-100~-81".equals(AnalysisV0990.scoreBand(-100)) && "-100~-81".equals(AnalysisV0990.scoreBand(-80.1)) && "-80~-61".equals(AnalysisV0990.scoreBand(-80))
              && "0~19".equals(AnalysisV0990.scoreBand(0)) && "80~100".equals(AnalysisV0990.scoreBand(100)), "band edges");
        check(AnalysisV0990.scoreBand(Double.NaN).isEmpty() && AnalysisV0990.scoreBand(101).isEmpty(), "no band without a valid score");
        check("BTC무관".equals(AnalysisV0990.btcWord("BTC무관 9/9")) && AnalysisV0990.btcWord("").isEmpty() && AnalysisV0990.btcWord(null).isEmpty(), "btc word");
        JSONArray sc = new JSONArray();
        // bought at -100 -> +3 %, bought at -95 -> +1 %: both count for -100~-81 (avg +2 %); bought at 85 -> -2 %
        sc.put(new JSONObject().put("side", "SELL").put("position_id", 1).put("net_pnl", 300).put("buy_amount", 10000).put("ts", "2026-12-01 10:00:00").put("entry_at", "2026-12-01 09:00:00").put("buy_score", -100).put("sell_score", -50).put("tf", "5m"));
        sc.put(new JSONObject().put("side", "SELL").put("position_id", 2).put("net_pnl", 100).put("buy_amount", 10000).put("ts", "2026-12-01 10:00:00").put("entry_at", "2026-12-01 09:00:00").put("buy_score", -95).put("sell_score", -80).put("tf", "5m"));
        sc.put(new JSONObject().put("side", "SELL").put("position_id", 3).put("net_pnl", -200).put("buy_amount", 10000).put("ts", "2026-12-01 10:00:00").put("entry_at", "2026-12-01 09:00:00").put("buy_score", 85).put("sell_score", 90).put("tf", "5m").put("btc_follow", "BTC반대 4/9"));
        sc.put(new JSONObject().put("side", "SELL").put("position_id", 4).put("net_pnl", 50).put("buy_amount", 10000).put("ts", "2026-12-01 10:00:00").put("entry_at", "2026-12-01 09:00:00").put("tf", "5m"));   // no score recorded: not in the score table
        AnalysisV0990.Result sr = AnalysisV0990.analyse(AnalysisV0990.trades(sc));
        AnalysisV0990.Bucket low = sr.byBuyScore.get("-100~-81"), high = sr.byBuyScore.get("80~100");
        check(low.n == 2 && Math.abs(low.avgPct() - 2.0) < 1e-9, "-100~-81 averages the finished trades +3 % and +1 %: " + low.avgPct());
        check(high.n == 1 && Math.abs(high.avgPct() + 2.0) < 1e-9, "80~100: -2 %");
        check(sr.withBuyScore == 3 && sr.withSellScore == 3 && sr.trades == 4, "coverage counts");
        check(Math.abs(sr.avgSellScoreMinusBuy - ((50 + 15 + 5) / 3.0)) < 1e-9, "average score change buy->sell: " + sr.avgSellScoreMinusBuy);
        check(sr.byBtc.get("BTC반대").n == 1, "btc bucket");
        // a score band that loses in both halves with enough trades is suggested
        JSONArray bad = new JSONArray();
        for (int i = 0; i < 30; i++) {
            String day = "2026-12-" + String.format("%02d", 1 + i % 10);
            bad.put(new JSONObject().put("side", "SELL").put("position_id", 700 + i).put("net_pnl", -300).put("buy_amount", 10000).put("ts", day + " 11:00:00").put("entry_at", day + " 09:00:00").put("buy_score", 85).put("tf", "30m"));
            bad.put(new JSONObject().put("side", "SELL").put("position_id", 800 + i).put("net_pnl", 200).put("buy_amount", 10000).put("ts", day + " 12:00:00").put("entry_at", day + " 10:00:00").put("buy_score", -30).put("tf", "5m"));
        }
        AnalysisV0990.Suggestion hot = null;
        for (AnalysisV0990.Suggestion g : AnalysisV0990.suggestions(AnalysisV0990.trades(bad))) if ("SCORE".equals(g.kind)) hot = g;
        check(hot != null && "80~100".equals(hot.bucket) && hot.n == 30 && hot.gain == 9000 && hot.consistent, "score band suggestion");
        System.out.println("ANALYSIS_V0990_TEST_PASS");
    }
}
