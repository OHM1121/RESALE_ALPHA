package com.artitrade.mobile;

import android.content.Context;

/**
 * 0.7.7: Python publishes the MA waiting list (coin and stock symbols whose MA120 slopes down while at least 3 of the 4 short MA lines slope up) and the
 * strategy stop state here; the MA waiting-list tab and the other waiting lists read them. Display only, never an order.
 */
public final class MaWaitBridgeV0770 {
    static final String PREFS = "artitrade_ma_wait_v0770";
    static final String PAUSE_PREFS = "artitrade_strategy_pause_v0730";

    private MaWaitBridgeV0770() {}

    public static void publish(Context context, String json) {
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString("state", json == null ? "{}" : json).putLong("at", System.currentTimeMillis()).apply();
        } catch (Throwable ignored) {
        }
    }

    /** Same keys the stop/run dialog writes ({"ok":true,"state":{...}}), so the lists know which strategies are stopped without opening the dialog. */
    public static void publishPause(Context context, String json) {
        try {
            context.getSharedPreferences(PAUSE_PREFS, Context.MODE_PRIVATE).edit()
                .putString("result", json == null ? "{}" : json).putLong("at", System.currentTimeMillis()).apply();
        } catch (Throwable ignored) {
        }
    }
}
