package com.artitrade.mobile;

import org.json.JSONArray;
import org.json.JSONObject;

public final class DashboardCountPolicyV0980Test {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static JSONObject sell(Object positionId, double pnl) throws Exception {
        JSONObject r = new JSONObject();
        r.put("side", "SELL");
        if (positionId != null) r.put("position_id", positionId);
        r.put("net_pnl", pnl);
        return r;
    }

    public static void main(String[] args) throws Exception {
        // coin MA 5m of the 11-30 ledger: 99 closed positions, position 50 has 1,566 winning SELL rows, 42 more positions win, 56 lose
        JSONArray rows = new JSONArray();
        for (int i = 0; i < 1566; i++) rows.put(sell(50, 95));
        for (int id = 1; id <= 99; id++) if (id != 50) rows.put(sell(id, id <= 42 ? 10 : -10));
        double rate = DashboardCountPolicyV0980.positionWinRate(rows);
        check(Math.abs(rate - 43 * 100.0 / 99) < 1e-9, "43 of 99 positions win, got " + rate);

        // SELL rows of one position add up: +100 then -150 is ONE losing position
        JSONArray two = new JSONArray();
        two.put(sell(7, 100));
        two.put(sell(7, -150));
        two.put(sell(8, 5));
        check(DashboardCountPolicyV0980.positionWinRate(two) == 50.0, "one loser, one winner");

        // supply-demand rows without a position id: the unique uid, else code + entry date, else the row itself
        JSONArray gmo = new JSONArray();
        gmo.put(new JSONObject().put("side", "SELL").put("position_uid", "u1").put("net_profit", 30));
        gmo.put(new JSONObject().put("side", "SELL").put("position_uid", "u1").put("net_profit", 30));
        gmo.put(new JSONObject().put("side", "SELL").put("code", "000680").put("entry_date", "2026-11-19").put("net_profit", -5));
        gmo.put(new JSONObject().put("side", "BUY").put("code", "000680").put("net_profit", 999));
        gmo.put(new JSONObject().put("side", "SELL").put("net_profit", 1));
        check(DashboardCountPolicyV0980.positionWinRate(gmo) == 2 * 100.0 / 3, "u1 wins, 000680 loses, the anonymous row wins; BUY rows are ignored");

        check(Double.isNaN(DashboardCountPolicyV0980.positionWinRate(new JSONArray())), "no SELL: no rate invented");
        check(Double.isNaN(DashboardCountPolicyV0980.positionWinRate(null)), "null");
        JSONArray unknown = new JSONArray();
        unknown.put(new JSONObject().put("side", "SELL").put("position_id", 3));
        check(Double.isNaN(DashboardCountPolicyV0980.positionWinRate(unknown)), "a SELL row without a known result is not a loss");

        // hub frame rates, weighted by the closed positions behind them
        JSONObject perf = new JSONObject();
        perf.put("30m", new JSONObject().put("win_rate", 50.0).put("win_rate_n", 2));
        perf.put("60m", new JSONObject().put("win_rate", JSONObject.NULL).put("win_rate_n", 0));
        perf.put("day", new JSONObject().put("win_rate", 100.0).put("win_rate_n", 2));
        perf.put("all", new JSONObject().put("win_rate", 0.0).put("win_rate_n", 100));
        check(DashboardCountPolicyV0980.frameWinRate(perf) == 75.0, "(50*2+100*2)/4 and the 'all' block is not counted twice");
        check(Double.isNaN(DashboardCountPolicyV0980.frameWinRate(new JSONObject())), "no frame data");
        System.out.println("DASHBOARD_COUNT_V0980_TEST_PASS");
    }
}
