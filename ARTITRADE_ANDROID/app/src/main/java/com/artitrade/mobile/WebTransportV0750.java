package com.artitrade.mobile;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 0.7.5 (#194): fallback transport for the PUBLIC Upbit market data that goes through Android's WebView (Chrome's network stack).
 *
 * Evidence (coin export 2026-11-29 17:22): TCP connects to every address of api.upbit.com but the TLS handshake of BOTH the Python and the Java
 * (HttpsURLConnection) client never answers, while the phone's Chrome browser gets the same API at once. The Python side switches to this transport
 * automatically while the feed is dead (see web_transport_v0750.py) and back as soon as the direct path works again.
 *
 * Read-only public data only: a GET of a public REST path and the public websocket. It never carries a key, a token, an order or an account call, and it is
 * pinned to the origin https://api.upbit.com (same-origin fetch, so no CORS and no foreign host can be requested).
 */
public final class WebTransportV0750 {
    private static final String ORIGIN = "https://api.upbit.com";
    private static final Handler UI = new Handler(Looper.getMainLooper());
    private static final AtomicInteger IDS = new AtomicInteger(1);
    private static final ConcurrentHashMap<Integer, CountDownLatch> LATCHES = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Integer, String> RESULTS = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Integer, LinkedBlockingQueue<String>> SOCKETS = new ConcurrentHashMap<>();
    private static final ConcurrentHashMap<Integer, CountDownLatch> OPENED = new ConcurrentHashMap<>();
    private static final String CLOSED = "\u0000CLOSED";
    private static volatile WebView view;
    private static volatile boolean loaded;

    private WebTransportV0750() {}

    /** Called from the page's JavaScript only. */
    public static final class Bridge {
        @JavascriptInterface
        public void done(int id, String json) {
            RESULTS.put(id, json == null ? "" : json);
            CountDownLatch l = LATCHES.get(id);
            if (l != null) l.countDown();
        }

        @JavascriptInterface
        public void ws(int id, String kind, String data) {
            LinkedBlockingQueue<String> q = SOCKETS.get(id);
            if (q == null) return;
            if ("open".equals(kind)) {
                CountDownLatch l = OPENED.get(id);
                if (l != null) l.countDown();
            } else if ("msg".equals(kind)) {
                if (q.size() < 5000) q.offer(data == null ? "" : data);
            } else {
                q.offer(CLOSED);
                CountDownLatch l = OPENED.get(id);
                if (l != null) l.countDown();
            }
        }
    }

    /** Creates the WebView once and loads the exchange origin. Returns "ok" or "ERR:...". */
    public static synchronized String ready(Context context, int timeoutMs) {
        try {
            if (view != null && loaded) return "ok";
            final Context app = context.getApplicationContext();
            final CountDownLatch pageDone = new CountDownLatch(1);
            final String[] error = {""};
            UI.post(() -> {
                try {
                    WebView v = new WebView(app);
                    v.getSettings().setJavaScriptEnabled(true);
                    v.addJavascriptInterface(new Bridge(), "AT");
                    v.setWebViewClient(new WebViewClient() {
                        @Override
                        public void onPageFinished(WebView w, String url) {
                            loaded = true;
                            pageDone.countDown();
                        }
                    });
                    view = v;
                    v.loadUrl(ORIGIN + "/");
                } catch (Throwable e) {
                    error[0] = e.getClass().getSimpleName();
                    pageDone.countDown();
                }
            });
            if (!pageDone.await(timeoutMs, TimeUnit.MILLISECONDS)) return "ERR:page_load_timeout";
            if (!error[0].isEmpty()) return "ERR:" + error[0];
            return loaded ? "ok" : "ERR:not_loaded";
        } catch (Throwable e) {
            return "ERR:" + e.getClass().getSimpleName();
        }
    }

    private static void run(final String js) {
        UI.post(() -> {
            try {
                WebView v = view;
                if (v != null) v.evaluateJavascript(js, null);
            } catch (Throwable ignored) {
            }
        });
    }

    /** GET of an exchange REST path ("/v1/..."), returns {"s":status,"b":body} or {"e":error} as JSON text. */
    public static String fetch(String path, int timeoutMs) {
        if (path == null || !path.startsWith("/v1/")) return "{\"e\":\"PATH_NOT_ALLOWED\"}";
        if (view == null || !loaded) return "{\"e\":\"NOT_READY\"}";
        final int id = IDS.getAndIncrement();
        CountDownLatch latch = new CountDownLatch(1);
        LATCHES.put(id, latch);
        try {
            run("(function(id,u){fetch(u,{cache:'no-store',credentials:'omit'}).then(function(r){return r.text().then(function(t){AT.done(id,JSON.stringify({s:r.status,b:t}));});}).catch(function(e){AT.done(id,JSON.stringify({e:String(e)}));});})("
                + id + "," + JSONObject.quote(path) + ")");
            if (!latch.await(timeoutMs, TimeUnit.MILLISECONDS)) return "{\"e\":\"TIMEOUT\"}";
            String r = RESULTS.get(id);
            return r == null ? "{\"e\":\"EMPTY\"}" : r;
        } catch (InterruptedException e) {
            return "{\"e\":\"INTERRUPTED\"}";
        } finally {
            LATCHES.remove(id);
            RESULTS.remove(id);
        }
    }

    /** Opens the public websocket (path "/websocket/v1"); returns the socket id or -1 when it did not open in time. */
    public static int wsOpen(String path, int timeoutMs) {
        if (path == null || !path.startsWith("/websocket/")) return -1;
        if (view == null || !loaded) return -1;
        final int id = IDS.getAndIncrement();
        SOCKETS.put(id, new LinkedBlockingQueue<String>());
        CountDownLatch opened = new CountDownLatch(1);
        OPENED.put(id, opened);
        run("(function(id,u){try{var w=new WebSocket(u);w.binaryType='arraybuffer';window['__ws'+id]=w;w.onopen=function(){AT.ws(id,'open','');};"
            + "w.onmessage=function(m){var d=m.data;if(typeof d!=='string'){d=new TextDecoder('utf-8').decode(d);}AT.ws(id,'msg',d);};"
            + "w.onclose=function(){AT.ws(id,'close','');};w.onerror=function(){AT.ws(id,'error','');};}catch(e){AT.ws(id,'error',String(e));}})("
            + id + "," + JSONObject.quote("wss://api.upbit.com" + path) + ")");
        try {
            boolean ok = opened.await(timeoutMs, TimeUnit.MILLISECONDS);
            LinkedBlockingQueue<String> q = SOCKETS.get(id);
            if (!ok || q == null || CLOSED.equals(q.peek())) {
                wsClose(id);
                return -1;
            }
            return id;
        } catch (InterruptedException e) {
            wsClose(id);
            return -1;
        } finally {
            OPENED.remove(id);
        }
    }

    public static void wsSend(int id, String text) {
        run("(function(){var w=window['__ws" + id + "'];if(w&&w.readyState===1){w.send(" + JSONObject.quote(text == null ? "" : text) + ");}})()");
    }

    /** Next text frame, "" when nothing arrived in time, "\u0000CLOSED" when the socket is gone. */
    public static String wsPoll(int id, int timeoutMs) {
        LinkedBlockingQueue<String> q = SOCKETS.get(id);
        if (q == null) return CLOSED;
        try {
            String s = q.poll(timeoutMs, TimeUnit.MILLISECONDS);
            return s == null ? "" : s;
        } catch (InterruptedException e) {
            return "";
        }
    }

    public static void wsClose(int id) {
        run("(function(){var w=window['__ws" + id + "'];if(w){try{w.close();}catch(e){}}})()");
        SOCKETS.remove(id);
    }
}
