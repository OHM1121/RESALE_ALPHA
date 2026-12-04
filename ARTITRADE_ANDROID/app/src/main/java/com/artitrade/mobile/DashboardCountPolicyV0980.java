package com.artitrade.mobile;

import java.util.HashMap;
import java.util.Iterator;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 0.9.8 (#221): dashboard win rate per POSITION, never per SELL row.
 *
 * One coin MA 5m position of the 11-30 ledger has 1,566 SELL rows, so counting rows showed 110 / 1,726 = 6 % while
 * 43 of the 99 closed positions (43 %) won. A position wins when the SELL rows of that one position add up to a profit.
 * Pure JVM, no Android class: tested by DashboardCountPolicyV0980Test.
 */
final class DashboardCountPolicyV0980 {
    private DashboardCountPolicyV0980() {}

    private static final String[] PNL_KEYS = {"net_profit", "net_realized", "net_pnl", "pnl", "profit"};

    static double number(JSONObject o, String... keys) {
        if (o == null) return Double.NaN;
        for (String k : keys) {
            if (o.has(k) && !o.isNull(k)) {
                Object v = o.opt(k);
                if (v instanceof Number) return ((Number) v).doubleValue();
                try {
                    return Double.parseDouble(String.valueOf(v).replace(",", ""));
                } catch (Exception ignored) {
                }
            }
        }
        return Double.NaN;
    }

    private static boolean finite(double v) {
        return !Double.isNaN(v) && !Double.isInfinite(v);
    }

    /** Percentage of positions whose SELL rows add up to a profit; NaN when no SELL row has a known result. */
    static double positionWinRate(JSONArray executions) {
        if (executions == null) return Double.NaN;
        HashMap<String, Double> byPosition = new HashMap<>();
        for (int i = 0; i < executions.length(); i++) {
            JSONObject r = executions.optJSONObject(i);
            if (r == null) continue;
            String side = r.optString("side", r.optString("type", "")).toUpperCase(Locale.ROOT);
            if (!(side.contains("SELL") || side.contains("매도"))) continue;
            double v = number(r, PNL_KEYS);
            if (!finite(v)) continue;
            String key = r.optString("position_uid", "").trim();
            if (key.isEmpty()) {
                long id = r.optLong("position_id", r.optLong("source_position_id", 0L));
                if (id > 0) key = "p" + id;
            }
            if (key.isEmpty()) {
                String code = r.optString("code", r.optString("symbol", ""));
                String entry = r.optString("entry_at", r.optString("entry_date", ""));
                key = (code.isEmpty() || entry.isEmpty()) ? "row" + i : "c" + code + "|" + entry;
            }
            Double old = byPosition.get(key);
            byPosition.put(key, (old == null ? 0d : old) + v);
        }
        if (byPosition.isEmpty()) return Double.NaN;
        int wins = 0;
        for (double total : byPosition.values()) if (total > 0) wins++;
        return wins * 100.0 / byPosition.size();
    }

    /** Strategy-level win rate from the hub's per-frame rates, weighted by the closed positions behind each rate. */
    static double frameWinRate(JSONObject perf) {
        if (perf == null) return Double.NaN;
        double weighted = 0, n = 0;
        Iterator<String> keys = perf.keys();
        while (keys.hasNext()) {
            String k = keys.next();
            if ("all".equals(k)) continue;
            JSONObject q = perf.optJSONObject(k);
            if (q == null) continue;
            double rate = number(q, "win_rate"), count = number(q, "win_rate_n");
            if (finite(rate) && finite(count) && count > 0) {
                weighted += rate * count;
                n += count;
            }
        }
        return n > 0 ? weighted / n : Double.NaN;
    }
}
