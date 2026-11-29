package com.artitrade.mobile;

import android.content.Context;

/**
 * 0.7.6 (#195): Python publishes the connection state (internet / Upbit / Kiwoom) here. The state goes to a private SharedPreferences file that the
 * dashboard and the holdings screen read, and a state CHANGE is also written to the runtime fault store, so the error history says which link stopped the feed.
 * Read-only status; it never touches an order, a ledger or a price.
 */
public final class LinkStatusBridgeV0760 {
    static final String PREFS = "artitrade_link_status_v0760";

    private LinkStatusBridgeV0760() {}

    public static void publish(Context context, String json, String event) {
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString("state", json == null ? "{}" : json)
                .putLong("at", System.currentTimeMillis()).apply();
        } catch (Throwable ignored) {
        }
        if (event != null && !event.isEmpty()) {
            try {
                new RuntimeCrashStore(context.getApplicationContext()).add("link_state_v0760", new IllegalStateException(event));
            } catch (Throwable ignored) {
            }
        }
    }
}
