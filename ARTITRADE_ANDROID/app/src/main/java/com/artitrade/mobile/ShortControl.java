package com.artitrade.mobile;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Map;

/**
 * 1.2.5 (#250): the operation settings of the virtual-short strategies 기준봉(S) (kind "reference") and MA(S) (kind "ma"): pause of the whole strategy or of one time
 * frame, and the wallet seed per time frame. One small JSON file `coin/short_control_v125.json` written here (temp file + rename) and read by the Python short loop
 * (`short_control_v125`) at every cycle. Pause = no NEW signal / pending order (pending ones are cancelled), held positions keep their exits - the same meaning as
 * for the Upbit strategies. Nothing here touches any other strategy or any ledger.
 */
final class ShortControl {
    static final String[] KINDS = {"reference", "ma"};
    static final String[] FRAMES = {"5m", "30m", "60m", "day"};
    static final long SEED_MIN = 10000L, SEED_MAX = 2000000000L;
    private static final long[][] DEFAULT_SEED = {{2000000L, 1000000L, 1000000L, 2000000L}, {1000000L, 2000000L, 2000000L, 2000000L}};

    private ShortControl() { }

    static String kindOf(String strategy) {
        return "sref".equals(strategy) ? "reference" : "sma".equals(strategy) ? "ma" : "";
    }

    static String label(String kind) {
        return "reference".equals(kind) ? "기준봉(S)" : "MA(S)";
    }

    static File file(Context c) {
        return new File(new File(new File(c.getFilesDir(), "ARTITRADE_PHONE_MAIN_V070"), "coin"), "short_control_v125.json");
    }

    static synchronized JSONObject read(Context c) {
        try {
            File f = file(c);
            if (!f.isFile()) return new JSONObject();
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
                byte[] buf = new byte[4096];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            }
            return new JSONObject(new String(out.toByteArray(), StandardCharsets.UTF_8));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    static synchronized void write(Context c, JSONObject all) throws IOException {
        File f = file(c);
        File dir = f.getParentFile();
        if (dir != null) dir.mkdirs();
        File tmp = new File(dir, f.getName() + ".tmp");
        try (FileOutputStream out = new FileOutputStream(tmp)) {
            out.write(all.toString().getBytes(StandardCharsets.UTF_8));
            out.getFD().sync();
        }
        if (!tmp.renameTo(f)) {
            f.delete();
            if (!tmp.renameTo(f)) throw new IOException("short control not saved");
        }
    }

    static boolean paused(JSONObject all, String kind) {
        JSONObject k = all.optJSONObject(kind);
        return k != null && k.optBoolean("paused", false);
    }

    static boolean framePaused(JSONObject all, String kind, String frame) {
        JSONObject k = all.optJSONObject(kind);
        JSONArray a = k == null ? null : k.optJSONArray("paused_frames");
        for (int i = 0; a != null && i < a.length(); i++) if (frame.equals(a.optString(i))) return true;
        return false;
    }

    /** frame == null: the whole strategy. */
    static void setPaused(Context c, String kind, String frame, boolean pause) throws Exception {
        JSONObject all = read(c);
        JSONObject k = all.optJSONObject(kind);
        if (k == null) {
            k = new JSONObject();
            all.put(kind, k);
        }
        if (frame == null) {
            k.put("paused", pause);
        } else {
            JSONArray old = k.optJSONArray("paused_frames");
            JSONArray now = new JSONArray();
            for (int i = 0; old != null && i < old.length(); i++) if (!frame.equals(old.optString(i))) now.put(old.optString(i));
            if (pause) now.put(frame);
            k.put("paused_frames", now);
        }
        write(c, all);
    }

    static long seed(JSONObject all, String kind, String frame) {
        JSONObject k = all.optJSONObject(kind);
        JSONObject s = k == null ? null : k.optJSONObject("seed");
        if (s != null && s.has(frame)) return s.optLong(frame, defaultSeed(kind, frame));
        return defaultSeed(kind, frame);
    }

    static long defaultSeed(String kind, String frame) {
        int ki = "ma".equals(kind) ? 1 : 0;
        for (int i = 0; i < FRAMES.length; i++) if (FRAMES[i].equals(frame)) return DEFAULT_SEED[ki][i];
        return DEFAULT_SEED[ki][0];
    }

    static void setSeeds(Context c, String kind, Map<String, Long> seeds) throws Exception {
        JSONObject all = read(c);
        JSONObject k = all.optJSONObject(kind);
        if (k == null) {
            k = new JSONObject();
            all.put(kind, k);
        }
        JSONObject s = new JSONObject();
        for (Map.Entry<String, Long> e : seeds.entrySet()) {
            long v = e.getValue();
            if (v < SEED_MIN || v > SEED_MAX) throw new IllegalArgumentException("시드는 1만원~20억원 범위");
            s.put(e.getKey(), v);
        }
        k.put("seed", s);
        write(c, all);
    }
}
