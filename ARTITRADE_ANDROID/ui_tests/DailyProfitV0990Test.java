package com.artitrade.mobile;

import java.time.LocalDate;
import java.time.YearMonth;
import java.util.Map;
import java.util.TreeMap;
import org.json.JSONArray;
import org.json.JSONObject;

public final class DailyProfitV0990Test {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static JSONObject sell(String at, double pnl) throws Exception {
        return new JSONObject().put("side", "SELL").put("ts", at).put("net_profit", pnl);
    }

    public static void main(String[] args) throws Exception {
        JSONArray rows = new JSONArray();
        rows.put(sell("2026-12-01 00:00:05", 1000));                       // first second of the KST day
        rows.put(sell("2026-12-01 23:59:59", -300));                       // last second of the same day
        rows.put(sell("2026-11-30T15:00:01Z", 50));                        // = 2026-12-01 00:00:01 KST, UTC input
        rows.put(sell("2026-12-02 09:00:00", -700));
        rows.put(new JSONObject().put("side", "BUY").put("ts", "2026-12-02 09:00:00").put("net_profit", 999)); // BUY ignored
        rows.put(new JSONObject().put("side", "SELL").put("ts", "2026-12-02 10:00:00"));                      // no result: not guessed
        rows.put(new JSONObject().put("side", "SELL").put("net_profit", 5));                                  // no time: not guessed
        rows.put(sell("2026-11-30 12:00:00", 2000));
        Map<LocalDate, DailyProfitV0990.Day> days = new TreeMap<>();
        check(DailyProfitV0990.add(days, rows) == 5, "five SELL rows have both a time and a result");
        DailyProfitV0990.Day d1 = days.get(LocalDate.of(2026, 12, 1));
        check(d1.sum == 750 && d1.sells == 3 && d1.wins == 2 && d1.losses == 1, "KST day boundaries, sum 1000-300+50");
        check(days.get(LocalDate.of(2026, 12, 2)).sum == -700, "second day");
        check(days.get(LocalDate.of(2026, 11, 30)).sum == 2000, "the UTC-evening row belongs to the next KST day, not this one");
        Map<YearMonth, DailyProfitV0990.Day> months = DailyProfitV0990.monthly(days);
        check(months.get(YearMonth.of(2026, 12)).sum == 50 && months.get(YearMonth.of(2026, 11)).sum == 2000, "monthly sums");
        check(months.get(YearMonth.of(2026, 12)).sells == 4, "monthly counts");
        // several ledgers add into the same day
        DailyProfitV0990.add(days, new JSONArray().put(sell("2026-12-01 12:00:00", 250)));
        check(days.get(LocalDate.of(2026, 12, 1)).sum == 1000 && days.get(LocalDate.of(2026, 12, 1)).sells == 4, "second source adds");
        check(DailyProfitV0990.compact(0).equals("0") && DailyProfitV0990.compact(950).equals("+950")
            && DailyProfitV0990.compact(12000).equals("+1.2만") && DailyProfitV0990.compact(-350000).equals("-35만")
            && DailyProfitV0990.compact(120000000).equals("+1.2억") && DailyProfitV0990.compact(-1250000).equals("-125만"), "compact money");
        System.out.println("DAILY_PROFIT_V0990_TEST_PASS");
    }
}
