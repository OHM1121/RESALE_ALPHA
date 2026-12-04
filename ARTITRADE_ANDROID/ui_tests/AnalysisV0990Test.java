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
        boolean nightRemark = false, morningRemark = false;
        for (String s : r.remarks) { if (s.contains("00~04시")) nightRemark = true; if (s.contains("08~12시")) morningRemark = true; }
        check(nightRemark && morningRemark, "both buckets have n >= 12 and a gap >= 12 points: " + r.remarks);
        check(r.avgHoldMinWin == 50.0 && r.avgHoldMinLoss == 50.0, "hold minutes " + r.avgHoldMinWin);
        // too little evidence: nothing is claimed
        JSONArray few = new JSONArray();
        for (int i = 1; i <= 8; i++) trade(few, i, "2026-12-01 02:10:00", "2026-12-01 03:00:00", -10, 1000, "5m", 1);
        check(AnalysisV0990.analyse(AnalysisV0990.trades(few)).remarks.isEmpty(), "n < 12: no remark");
        check(AnalysisV0990.analyse(AnalysisV0990.trades(null)).trades == 0, "null input");
        System.out.println("ANALYSIS_V0990_TEST_PASS");
    }
}
