package com.artitrade.mobile;

import java.time.LocalDate;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * 1.5.9 (owner 2026-12-12): the "일별수익" tab shows, per weekday, how many trades and what return the BUYS of that weekday made.
 *
 * A trade is counted on the weekday (KST) of its FIRST BUY, whatever day it is sold: bought on Monday and sold on Wednesday counts as Monday.
 * Rule: one position of one ledger (key = tf + position uid / id) with at least one SELL row that has a result and a matching BUY row with a time.
 * profit = the SELL rows' own net result (after fees and tax, never recomputed); rate = profit / the cost of the SOLD quantity (average buy price x sold quantity;
 * the whole buy cost when a SELL row has no quantity). A position whose BUY rows are not loaded (old rows cut from the preview) is not guessed: it is skipped.
 * Pure JVM, no Android class; rows are plain maps so the adapter in the screen stays tiny.
 */
final class WeekdayProfitV1590 {
    private WeekdayProfitV1590() {}

    static final String[] NAMES = {"월", "화", "수", "목", "금", "토", "일"};

    static final class Bucket {
        int trades;
        long profit;
        double cost;

        /** percent, or NaN when there is no cost basis */
        double rate() {
            return cost > 0 ? 100.0 * profit / cost : Double.NaN;
        }
    }

    private static final class Pos {
        long firstBuy = Long.MAX_VALUE;
        double buyQty, buyCost, sellQty, profit;
        boolean sold;
    }

    private static final String[] ID_KEYS = {"position_uid", "position_id", "source_position_id", "pos_id"};
    private static final String[] PRICE_KEYS = {"price", "fill_price", "avg_price"};
    private static final String[] QTY_KEYS = {"qty", "filled_qty", "quantity"};
    private static final String[] AMOUNT_KEYS = {"buy_amount", "gross", "amount"};
    private static final String[] TIME_KEYS = {"filled_at", "executed_at", "fill_time", "trade_time", "ts", "time", "at", "timestamp", "created_at"};
    private static final String[] PNL_KEYS = {"net_profit", "net_realized", "net_pnl", "pnl", "profit"};

    static Bucket[] empty() {
        Bucket[] b = new Bucket[7];
        for (int i = 0; i < 7; i++) b[i] = new Bucket();
        return b;
    }

    private static double number(Map<String, Object> row, String[] keys) {
        for (String key : keys) {
            Object v = row.get(key);
            if (v == null) continue;
            if (v instanceof Number) {
                double d = ((Number) v).doubleValue();
                if (!Double.isNaN(d) && !Double.isInfinite(d)) return d;
                continue;
            }
            try {
                double d = Double.parseDouble(String.valueOf(v).replace(",", "").trim());
                if (!Double.isNaN(d) && !Double.isInfinite(d)) return d;
            } catch (Exception ignored) {
            }
        }
        return Double.NaN;
    }

    private static long time(Map<String, Object> row) {
        for (String key : TIME_KEYS) {
            Object v = row.get(key);
            if (v == null) continue;
            long t = RealizedTrend.time(v);
            if (t > 0) return t;
        }
        return 0L;
    }

    private static String side(Map<String, Object> row) {
        Object v = row.get("side");
        if (v == null) v = row.get("type");
        return v == null ? "" : String.valueOf(v).toUpperCase(java.util.Locale.ROOT);
    }

    private static String key(Map<String, Object> row) {
        String id = null;
        for (String k : ID_KEYS) {
            Object v = row.get(k);
            if (v != null && !String.valueOf(v).isEmpty() && !"null".equals(String.valueOf(v))) {
                id = String.valueOf(v);
                break;
            }
        }
        if (id == null) return null;
        Object tf = row.get("tf");
        if (tf == null) tf = row.get("frame");
        return (tf == null ? "" : String.valueOf(tf)) + "|" + id;
    }

    /** Adds the positions of ONE ledger to the seven buckets (Monday = 0). Returns the number of positions counted. */
    static int add(Bucket[] out, List<Map<String, Object>> rows) {
        if (out == null || out.length != 7 || rows == null) return 0;
        Map<String, Pos> positions = new HashMap<>();
        for (Map<String, Object> row : rows) {
            if (row == null) continue;
            String k = key(row);
            if (k == null) continue;
            String side = side(row);
            boolean sell = side.contains("SELL") || side.contains("매도");
            boolean buy = !sell && (side.contains("BUY") || side.contains("매수"));
            if (!sell && !buy) continue;
            Pos p = positions.computeIfAbsent(k, x -> new Pos());
            if (buy) {
                long at = time(row);
                double qty = number(row, QTY_KEYS), price = number(row, PRICE_KEYS), amount = number(row, AMOUNT_KEYS);
                double cost = !Double.isNaN(qty) && !Double.isNaN(price) ? qty * price : amount;
                if (at > 0 && at < p.firstBuy) p.firstBuy = at;
                if (!Double.isNaN(cost) && cost > 0) {
                    p.buyCost += cost;
                    if (!Double.isNaN(qty) && qty > 0) p.buyQty += qty;
                }
            } else {
                double pnl = number(row, PNL_KEYS);
                if (Double.isNaN(pnl)) continue;
                p.profit += pnl;
                p.sold = true;
                double qty = number(row, QTY_KEYS);
                if (!Double.isNaN(qty) && qty > 0) p.sellQty += qty;
            }
        }
        int counted = 0;
        for (Pos p : positions.values()) {
            if (!p.sold || p.firstBuy == Long.MAX_VALUE || p.buyCost <= 0) continue;
            double basis = p.buyCost;
            if (p.sellQty > 0 && p.buyQty > 0) basis = Math.min(p.buyCost, p.buyCost / p.buyQty * p.sellQty);
            LocalDate day = java.time.Instant.ofEpochMilli(p.firstBuy).atZone(RealizedTrend.KST).toLocalDate();
            Bucket b = out[day.getDayOfWeek().getValue() - 1];
            b.trades++;
            b.profit += Math.round(p.profit);
            b.cost += basis;
            counted++;
        }
        return counted;
    }

    /** Sum of the seven buckets. */
    static Bucket total(Bucket[] b) {
        Bucket t = new Bucket();
        for (Bucket x : b) {
            t.trades += x.trades;
            t.profit += x.profit;
            t.cost += x.cost;
        }
        return t;
    }
}
