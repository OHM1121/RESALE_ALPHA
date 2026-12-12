package com.artitrade.mobile;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** 1.5.9: per weekday of the BUY - trades and return (owner 2026-12-12). */
public final class WeekdayProfitTest {
    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }

    private static Map<String, Object> row(Object... kv) {
        Map<String, Object> m = new HashMap<>();
        for (int i = 0; i < kv.length; i += 2) m.put((String) kv[i], kv[i + 1]);
        return m;
    }

    public static void main(String[] args) {
        List<Map<String, Object>> rows = new ArrayList<>();
        // 2026-12-07 is a Monday (KST): bought Monday 10:00, sold Wednesday 11:00 -> counted on Monday
        rows.add(row("position_id", 1, "tf", "day", "side", "BUY", "qty", "10", "price", "1000", "at", "2026-12-07T10:00:00+09:00"));
        rows.add(row("position_id", 1, "tf", "day", "side", "SELL", "qty", "10", "price", 1100, "net_pnl", 900, "at", "2026-12-09T11:00:00+09:00"));
        // bought Tuesday, half sold: profit 200 on the sold cost 5 x 2000 = 10000 -> 2 %
        rows.add(row("position_id", 2, "tf", "day", "side", "BUY", "qty", 10, "price", 2000, "at", "2026-12-08 09:30:00"));
        rows.add(row("position_id", 2, "tf", "day", "side", "SELL", "qty", 5, "price", 2040, "net_pnl", 200, "at", "2026-12-10 09:30:00"));
        // the same id on another frame is another position (still open: not counted); a SELL without its BUY is skipped
        rows.add(row("position_id", 1, "tf", "30m", "side", "BUY", "qty", 1, "price", 100, "at", "2026-12-11T09:00:00+09:00"));
        rows.add(row("position_id", 9, "tf", "day", "side", "SELL", "qty", 1, "price", 5, "net_pnl", 5, "at", "2026-12-11T09:00:00+09:00"));
        // a Saturday buy without quantity / price: the buy amount is its cost; a loss
        rows.add(row("position_uid", "PANIC:3", "side", "SELL", "net_pnl", -50, "at", "2026-12-11T09:00:00+09:00"));
        rows.add(row("position_uid", "PANIC:3", "side", "BUY", "buy_amount", 1000, "at", "2026-12-05T09:00:00+09:00"));
        WeekdayProfitV1590.Bucket[] b = WeekdayProfitV1590.empty();
        int n = WeekdayProfitV1590.add(b, rows);
        check(n == 3, "three positions counted, got " + n);
        check(b[0].trades == 1 && b[0].profit == 900 && Math.abs(b[0].rate() - 9.0) < 1e-9, "Monday: +900 on 10000 = 9 %");
        check(b[1].trades == 1 && b[1].profit == 200 && Math.abs(b[1].rate() - 2.0) < 1e-9, "Tuesday: half sold, +200 on 10000 = 2 %");
        check(b[2].trades == 0 && Double.isNaN(b[2].rate()), "Wednesday (the SELL day) holds nothing");
        check(b[5].trades == 1 && b[5].profit == -50 && Math.abs(b[5].rate() + 5.0) < 1e-9, "Saturday: -50 on 1000 = -5 %");
        WeekdayProfitV1590.Bucket t = WeekdayProfitV1590.total(b);
        check(t.trades == 3 && t.profit == 1050, "total");
        check(WeekdayProfitV1590.add(b, null) == 0 && WeekdayProfitV1590.add(null, rows) == 0, "null input");
        System.out.println("WeekdayProfitTest OK");
    }
}
