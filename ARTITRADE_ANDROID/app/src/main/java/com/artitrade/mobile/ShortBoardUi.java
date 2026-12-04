package com.artitrade.mobile;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PathMeasure;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.view.animation.OvershootInterpolator;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * 1.1.7 (#242): the compact board of the virtual-short strategies 기준봉(S) / MA(S): one row per rule (the six rules the owner compares), a
 * diverging result bar, sample / win rate / profit factor in one line, and under the tapped rule the four time frames, the result curve and
 * the latest trades. Presentation only: it reads the hub record built by short_hub_v115 and never writes anything.
 * Motion: rows rise in once, bars and numbers glide from their previous value to the new one (the screen is rebuilt on every refresh, the last
 * shown values are kept in `memory`), the curve draws itself, the detail of a rule opens and closes by height. All motion is skipped when the
 * system animation scale is 0.
 */
final class ShortBoardUi {
    interface Host {
        void remember(String rule, String frame);
        void togglePause();
    }

    static final int MIN_SAMPLE = 30;
    private static final String[] RULES = {"LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"};
    private static final String[] RULE_NAME = {"전매(롱)", "전매 기존(숏)", "전매 거울(숏)", "분할(롱)", "분할 기존(숏)", "분할 거울(숏)"};
    /** The two long rules are the reference line the shorts are compared with: shown, never added to the strategy's result. */
    private static final boolean[] REF = {true, false, false, true, false, false};
    private static final String[] FRAMES = {"5m", "30m", "60m", "day"};
    private static final String[] FRAME_NAME = {"5분", "30분", "1시간", "일봉"};

    private final Context c;
    private final JSONObject ledger;
    private final Host host;
    private final Map<String, Float> memory;
    private final boolean animate;
    private final boolean entrance;
    private final float density;
    private String selRule;
    private String selFrame;
    private final LinearLayout root;
    private final Map<String, LinearLayout> slots = new HashMap<>();
    private final Map<String, View> rowViews = new HashMap<>();
    private String openRule = "";

    ShortBoardUi(Context context, JSONObject ledger, String title, String selRule, String selFrame, boolean paused, String link,
                 Map<String, Float> memory, Host host) {
        this.c = context;
        this.ledger = ledger == null ? new JSONObject() : ledger;
        this.host = host;
        this.memory = memory;
        this.density = context.getResources().getDisplayMetrics().density;
        float scale = 1f;
        try {
            scale = Settings.Global.getFloat(context.getContentResolver(), Settings.Global.ANIMATOR_DURATION_SCALE, 1f);
        } catch (Exception ignored) { }
        this.animate = scale > 0f;
        this.entrance = !memory.containsKey("entered");                   // the rise-in plays once per visit, not at every refresh
        memory.put("entered", 1f);
        this.selRule = selRule == null ? "" : selRule;
        this.selFrame = selFrame == null || selFrame.isEmpty() ? "all" : selFrame;
        root = new LinearLayout(context);
        root.setOrientation(LinearLayout.VERTICAL);
        build(title, paused, link);
    }

    View view() { return root; }

    // ------------------------------------------------------------------ helpers
    private int dp(float v) { return (int) (v * density + .5f); }

    private TextView tv(String text, float sp, int color, boolean bold) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextSize(sp);
        t.setTextColor(color);
        t.setIncludeFontPadding(false);
        t.setGravity(Gravity.CENTER_VERTICAL);
        if (bold) t.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        return t;
    }

    private static double num(JSONObject o, String key, double dflt) {
        if (o == null || !o.has(key) || o.isNull(key)) return dflt;
        return o.optDouble(key, dflt);
    }

    static String signed(double v) {
        long r = Math.round(v);
        return (r > 0 ? "+" : "") + NumberFormat.getIntegerInstance(Locale.KOREA).format(r);
    }

    private static int tone(double v, boolean known) {
        return !known ? PremiumUi.MUTED : v > 0 ? PremiumUi.PROFIT : v < 0 ? PremiumUi.LOSS : PremiumUi.TEXT;
    }

    /** Glides a number from the last shown value (kept in memory) to the new one. */
    private void glide(final TextView t, final String key, final double to, final String suffix) {
        Float last = memory.get(key);
        final double from = last == null ? 0d : last;
        memory.put(key, (float) to);
        t.setText(signed(to) + suffix);
        if (!animate || Math.abs(from - to) < 0.5d) return;
        ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
        a.setDuration(650);
        a.setInterpolator(new DecelerateInterpolator(1.6f));
        a.addUpdateListener(v -> t.setText(signed(from + (to - from) * (float) v.getAnimatedValue()) + suffix));
        a.start();
    }

    private void rise(View v, int index) {
        if (!animate || !entrance) return;
        v.setAlpha(0f);
        v.setTranslationY(dp(12));
        v.animate().alpha(1f).translationY(0f).setStartDelay(index * 45L).setDuration(380)
            .setInterpolator(new DecelerateInterpolator(1.8f)).start();
    }

    private void expand(final View v) {
        v.measure(View.MeasureSpec.makeMeasureSpec(((View) v.getParent()).getWidth() > 0 ? ((View) v.getParent()).getWidth() : dp(320), View.MeasureSpec.AT_MOST),
            View.MeasureSpec.makeMeasureSpec(0, View.MeasureSpec.UNSPECIFIED));
        final int target = v.getMeasuredHeight();
        if (!animate || target <= 0) return;
        final ViewGroup.LayoutParams lp = v.getLayoutParams();
        lp.height = 1;
        v.setLayoutParams(lp);
        v.setAlpha(0f);
        ValueAnimator a = ValueAnimator.ofInt(1, target);
        a.setDuration(320);
        a.setInterpolator(new DecelerateInterpolator(1.5f));
        a.addUpdateListener(x -> {
            lp.height = (int) x.getAnimatedValue();
            v.setLayoutParams(lp);
            v.setAlpha(x.getAnimatedFraction());
        });
        a.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(android.animation.Animator animation) {
                lp.height = ViewGroup.LayoutParams.WRAP_CONTENT;
                v.setLayoutParams(lp);
                v.setAlpha(1f);
            }
        });
        a.start();
    }

    private void collapse(final LinearLayout slot) {
        if (slot.getChildCount() == 0) return;
        final View child = slot.getChildAt(0);
        if (!animate || child.getHeight() <= 0) {
            slot.removeAllViews();
            return;
        }
        ValueAnimator a = ValueAnimator.ofInt(child.getHeight(), 0);
        a.setDuration(240);
        a.setInterpolator(new DecelerateInterpolator(1.4f));
        final ViewGroup.LayoutParams lp = child.getLayoutParams();
        a.addUpdateListener(x -> {
            lp.height = (int) x.getAnimatedValue();
            child.setLayoutParams(lp);
            child.setAlpha(1f - x.getAnimatedFraction());
        });
        a.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override public void onAnimationEnd(android.animation.Animator animation) { slot.removeAllViews(); }
        });
        a.start();
    }

    // ------------------------------------------------------------------ build
    private void build(String title, boolean paused, String link) {
        JSONObject summary = ledger.optJSONObject("rule_summary");
        // header: title, link state, pause
        LinearLayout head = new LinearLayout(c);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = tv(title, 22, PremiumUi.TEXT, true);
        head.addView(name, new LinearLayout.LayoutParams(0, dp(34), 1f));
        String stateText = paused ? "일시정지" : "OK".equals(link) ? "Bybit 연결 정상" : "STALE".equals(link) ? "응답 없음" : "연결 대기";
        int stateColor = paused ? PremiumUi.WAIT : "OK".equals(link) ? PremiumUi.PROFIT : "STALE".equals(link) ? PremiumUi.LOSS : PremiumUi.MUTED;
        TextView dot = tv("● " + stateText, 11, stateColor, false);
        dot.setPadding(dp(9), 0, dp(9), 0);
        dot.setBackground(PremiumUi.rounded(c, (stateColor & 0x00FFFFFF) | 0x24000000, (stateColor & 0x00FFFFFF) | 0x55000000, 12));
        head.addView(dot, new LinearLayout.LayoutParams(-2, dp(24)));
        TextView pause = tv(paused ? "재개" : "일시정지", 11, PremiumUi.TEXT, true);
        pause.setGravity(Gravity.CENTER);
        pause.setPadding(dp(10), 0, dp(10), 0);
        pause.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE_HIGH, PremiumUi.LINE, 12));
        pause.setClickable(true);
        pause.setOnClickListener(v -> host.togglePause());
        PremiumUi.tapMotion(pause);
        LinearLayout.LayoutParams pl = new LinearLayout.LayoutParams(-2, dp(24));
        pl.setMargins(dp(6), 0, 0, 0);
        head.addView(pause, pl);
        root.addView(head, new LinearLayout.LayoutParams(-1, -2));

        // totals
        long closed = 0, wins = 0, open = 0;
        double net = 0;
        double maxAbs = 1d;
        for (int ri = 0; ri < RULES.length; ri++) {
            JSONObject s = summary == null ? null : summary.optJSONObject(RULES[ri]);
            if (s == null) continue;
            maxAbs = Math.max(maxAbs, Math.abs(s.optDouble("net_krw", 0d)));
            if (REF[ri]) continue;
            closed += s.optLong("closed", 0);
            wins += s.optLong("wins", 0);
            open += s.optLong("open", 0);
            net += s.optDouble("net_krw", 0d);
        }
        LinearLayout hero = new LinearLayout(c);
        hero.setOrientation(LinearLayout.VERTICAL);
        hero.setPadding(dp(2), dp(2), dp(2), dp(8));
        TextView total = tv("0", 30, tone(net, closed > 0), true);
        total.setSingleLine(true);
        glide(total, "total", net, "원");
        hero.addView(total, new LinearLayout.LayoutParams(-1, dp(38)));
        TextView sub = tv(closed == 0 ? "아직 끝난 거래가 없습니다" + (open > 0 ? " · 진행 " + open + "건" : "")
            : "숏 4가지 규칙 합계 · 청산 " + closed + "건 · 승률 " + Math.round(100.0 * wins / closed) + "%" + (open > 0 ? " · 진행 " + open + "건" : ""), 12, PremiumUi.MUTED, false);
        sub.setSingleLine(true);
        hero.addView(sub, new LinearLayout.LayoutParams(-1, dp(18)));
        root.addView(hero, new LinearLayout.LayoutParams(-1, -2));
        rise(hero, 0);

        // order: by result, rules without a closed trade last (their owner order kept)
        final ArrayList<Integer> order = new ArrayList<>();
        for (int i = 0; i < RULES.length; i++) order.add(i);
        final JSONObject sum = summary;
        java.util.Collections.sort(order, (a, b) -> {
            JSONObject x = sum == null ? null : sum.optJSONObject(RULES[a]), y = sum == null ? null : sum.optJSONObject(RULES[b]);
            if (REF[a] != REF[b]) return REF[a] ? 1 : -1;                                // the reference rows come last
            boolean ex = x != null && x.optLong("closed", 0) > 0, ey = y != null && y.optLong("closed", 0) > 0;
            if (ex != ey) return ex ? -1 : 1;
            if (!ex) return Integer.compare(a, b);
            return Double.compare(y.optDouble("net_krw", 0d), x.optDouble("net_krw", 0d));
        });
        if (selRule.isEmpty() && !order.isEmpty()) selRule = RULES[order.get(0)];        // the leading rule is open by default
        int index = 1;
        int rankNo = 0;
        for (int pos = 0; pos < order.size(); pos++) {
            int i = order.get(pos);
            if (!REF[i]) rankNo++;
            LinearLayout holder = new LinearLayout(c);
            holder.setOrientation(LinearLayout.VERTICAL);
            View row = ruleRow(i, REF[i] ? 0 : rankNo, sum == null ? null : sum.optJSONObject(RULES[i]), maxAbs);
            holder.addView(row, new LinearLayout.LayoutParams(-1, -2));
            LinearLayout slot = new LinearLayout(c);
            slot.setOrientation(LinearLayout.VERTICAL);
            holder.addView(slot, new LinearLayout.LayoutParams(-1, -2));
            slots.put(RULES[i], slot);
            rowViews.put(RULES[i], row);
            LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(-1, -2);
            hp.setMargins(0, dp(6), 0, 0);
            root.addView(holder, hp);
            rise(holder, index++);
        }
        if (!"none".equals(selRule)) {
            openRule = selRule;
            fillDetail(selRule, false);
        }
    }

    private View ruleRow(final int i, int rank, JSONObject s, double maxAbs) {
        final String rule = RULES[i];
        long closed = s == null ? 0 : s.optLong("closed", 0);
        long open = s == null ? 0 : s.optLong("open", 0);
        double net = s == null ? 0d : s.optDouble("net_krw", 0d);
        boolean selected = rule.equals(selRule);
        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(12), dp(9), dp(12), dp(9));
        row.setBackground(PremiumUi.rounded(c, selected ? Color.rgb(17, 24, 33) : PremiumUi.SURFACE, selected ? Color.rgb(74, 120, 178) : PremiumUi.LINE, 13));
        row.setClickable(true);
        row.setOnClickListener(v -> select(rule));
        PremiumUi.tapMotion(row);

        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        final boolean ref = REF[i];
        TextView rk = tv(ref ? "참" : String.valueOf(rank), 10, PremiumUi.MUTED, true);
        rk.setGravity(Gravity.CENTER);
        rk.setBackground(PremiumUi.rounded(c, PremiumUi.SURFACE_HIGH, PremiumUi.LINE, 9));
        top.addView(rk, new LinearLayout.LayoutParams(dp(18), dp(18)));
        TextView nm = tv(RULE_NAME[i] + (ref ? "  · 참고" : ""), 14, ref ? PremiumUi.MUTED : PremiumUi.TEXT, true);
        nm.setSingleLine(true);
        LinearLayout.LayoutParams nl = new LinearLayout.LayoutParams(0, dp(22), 1f);
        nl.setMargins(dp(8), 0, dp(6), 0);
        top.addView(nm, nl);
        TextView amount = tv("0", 15, ref ? PremiumUi.MUTED : tone(net, closed > 0), true);
        amount.setSingleLine(true);
        amount.setGravity(Gravity.CENTER_VERTICAL | Gravity.END);
        if (closed == 0) amount.setText("—");
        else glide(amount, "rule|" + rule, net, "원");
        top.addView(amount, new LinearLayout.LayoutParams(-2, dp(22)));
        row.addView(top, new LinearLayout.LayoutParams(-1, dp(22)));

        BarView bar = new BarView(c);
        bar.muted = ref;
        double target = closed == 0 ? 0d : Math.max(-1d, Math.min(1d, net / maxAbs));
        Float last = memory.get("bar|" + rule);
        bar.set(last == null ? 0f : last, (float) target, animate);
        memory.put("bar|" + rule, (float) target);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-1, dp(8));
        bp.setMargins(0, dp(7), 0, dp(6));
        row.addView(bar, bp);

        String line;
        int lineColor = PremiumUi.MUTED;
        if (closed == 0) {
            line = open > 0 ? "진행 " + open + "건 · 아직 끝난 거래 없음" : "거래 없음";
        } else {
            double win = num(s, "win_rate", Double.NaN), avg = num(s, "avg_pct", Double.NaN), pf = num(s, "profit_factor", Double.NaN);
            StringBuilder b = new StringBuilder();
            b.append(closed).append("건 · 승률 ").append(Double.isNaN(win) ? "—" : Math.round(win) + "%");
            if (!Double.isNaN(avg)) b.append(" · 평균 ").append(String.format(Locale.KOREA, "%+.2f%%", avg));
            if (!Double.isNaN(pf)) b.append(" · 손익비 ").append(pf >= 99d ? "∞" : String.format(Locale.KOREA, "%.2f", pf));
            if (open > 0) b.append(" · 진행 ").append(open);
            line = b.toString();
        }
        LinearLayout meta = new LinearLayout(c);
        meta.setGravity(Gravity.CENTER_VERTICAL);
        TextView info = tv(line, 11, lineColor, false);
        info.setSingleLine(true);
        meta.addView(info, new LinearLayout.LayoutParams(0, dp(16), 1f));
        if (closed > 0 && closed < MIN_SAMPLE) {
            TextView few = tv("표본 부족", 10, PremiumUi.WAIT, true);
            few.setPadding(dp(7), 0, dp(7), 0);
            few.setGravity(Gravity.CENTER);
            few.setBackground(PremiumUi.rounded(c, 0x24F5C36C, 0x55F5C36C, 8));
            meta.addView(few, new LinearLayout.LayoutParams(-2, dp(16)));
        }
        row.addView(meta, new LinearLayout.LayoutParams(-1, dp(16)));
        return row;
    }

    // --------------------------------------------------------------- selection
    private void select(String rule) {
        String previous = openRule;
        if (rule.equals(openRule)) {                       // second tap on the open rule closes it
            LinearLayout slot = slots.get(rule);
            if (slot != null) collapse(slot);
            openRule = "";
            selRule = "none";
            styleRow(rule, false);
            host.remember("none", selFrame);
            return;
        }
        if (!previous.isEmpty()) {
            LinearLayout old = slots.get(previous);
            if (old != null) collapse(old);
            styleRow(previous, false);
        }
        openRule = rule;
        selRule = rule;
        selFrame = "all";
        styleRow(rule, true);
        fillDetail(rule, true);
        host.remember(rule, selFrame);
    }

    private void styleRow(String rule, boolean selected) {
        View row = rowViews.get(rule);
        if (row != null) row.setBackground(PremiumUi.rounded(c, selected ? Color.rgb(17, 24, 33) : PremiumUi.SURFACE, selected ? Color.rgb(74, 120, 178) : PremiumUi.LINE, 13));
    }

    private void selectFrame(String rule, String frame) {
        selFrame = frame;
        host.remember(rule, frame);
        LinearLayout slot = slots.get(rule);
        if (slot == null) return;
        slot.removeAllViews();
        fillDetail(rule, false);
        if (animate && slot.getChildCount() > 0) {
            View child = slot.getChildAt(0);
            child.setAlpha(0f);
            child.animate().alpha(1f).setDuration(260).start();
        }
    }

    // ------------------------------------------------------------------ detail
    private void fillDetail(final String rule, boolean animateOpen) {
        LinearLayout slot = slots.get(rule);
        if (slot == null) return;
        slot.removeAllViews();
        JSONObject table = ledger.optJSONObject("rule_table");
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(4), dp(8), dp(4), dp(2));

        // frame chips: all + 4 frames
        LinearLayout chips = new LinearLayout(c);
        chips.setOrientation(LinearLayout.HORIZONTAL);
        for (int k = -1; k < FRAMES.length; k++) {
            final String key = k < 0 ? "all" : FRAMES[k];
            JSONObject cell = k < 0 ? null : (table == null || table.optJSONObject(key) == null ? null : table.optJSONObject(key).optJSONObject(rule));
            double cnet;
            long cclosed;
            if (k < 0) {
                JSONObject s = ledger.optJSONObject("rule_summary") == null ? null : ledger.optJSONObject("rule_summary").optJSONObject(rule);
                cnet = s == null ? 0d : s.optDouble("net_krw", 0d);
                cclosed = s == null ? 0 : s.optLong("closed", 0);
            } else {
                cnet = cell == null ? 0d : cell.optDouble("net_krw", 0d);
                cclosed = cell == null ? 0 : cell.optLong("closed", 0);
            }
            boolean on = key.equals(selFrame);
            LinearLayout chip = new LinearLayout(c);
            chip.setOrientation(LinearLayout.VERTICAL);
            chip.setGravity(Gravity.CENTER);
            chip.setPadding(dp(2), dp(6), dp(2), dp(6));
            chip.setBackground(PremiumUi.rounded(c, on ? Color.rgb(25, 38, 54) : Color.rgb(16, 22, 31), on ? Color.rgb(112, 166, 255) : Color.rgb(36, 48, 64), 10));
            TextView l1 = tv(k < 0 ? "전체" : FRAME_NAME[k], 11, on ? PremiumUi.TEXT : PremiumUi.MUTED, true);
            l1.setGravity(Gravity.CENTER);
            chip.addView(l1, new LinearLayout.LayoutParams(-1, dp(15)));
            TextView l2 = tv(cclosed == 0 ? "—" : signed(cnet), 11, tone(cnet, cclosed > 0), true);
            l2.setGravity(Gravity.CENTER);
            l2.setSingleLine(true);
            chip.addView(l2, new LinearLayout.LayoutParams(-1, dp(15)));
            TextView l3 = tv(cclosed + "건", 9, PremiumUi.MUTED, false);
            l3.setGravity(Gravity.CENTER);
            chip.addView(l3, new LinearLayout.LayoutParams(-1, dp(12)));
            chip.setClickable(true);
            chip.setOnClickListener(v -> selectFrame(rule, key));
            PremiumUi.tapMotion(chip);
            LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(0, -2, 1f);
            cp.setMargins(k < 0 ? 0 : dp(4), 0, 0, 0);
            chips.addView(chip, cp);
        }
        box.addView(chips, new LinearLayout.LayoutParams(-1, -2));

        // curve
        JSONObject seriesRoot = "all".equals(selFrame) ? ledger.optJSONObject("rule_series") : ledger.optJSONObject("cell_series");
        JSONArray series = seriesRoot == null ? null : seriesRoot.optJSONArray("all".equals(selFrame) ? rule : selFrame + "|" + rule);
        if (series != null && series.length() >= 2) {
            double[] values = new double[series.length()];
            for (int i = 0; i < values.length; i++) values[i] = series.optDouble(i, 0d);
            SparkView spark = new SparkView(c);
            String memKey = "spark|" + rule + "|" + selFrame + "|" + values.length;
            boolean fresh = !memory.containsKey(memKey);
            memory.put(memKey, 1f);
            spark.set(values, animate && fresh);
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-1, dp(70));
            sp.setMargins(0, dp(8), 0, 0);
            box.addView(spark, sp);
        } else {
            TextView none = tv("결과 곡선은 청산이 2건 쌓이면 그려집니다", 11, PremiumUi.MUTED, false);
            none.setPadding(dp(2), dp(8), 0, dp(2));
            box.addView(none, new LinearLayout.LayoutParams(-1, dp(28)));
        }

        // trades
        JSONArray trades;
        if ("all".equals(selFrame)) {
            trades = new JSONArray();
            JSONArray all = ledger.optJSONArray("rule_trades");
            for (int i = 0; all != null && i < all.length() && trades.length() < 12; i++) {
                JSONObject t = all.optJSONObject(i);
                if (t != null && rule.equals(t.optString("rule"))) trades.put(t);
            }
        } else {
            JSONObject byCell = ledger.optJSONObject("cell_trades");
            trades = byCell == null ? null : byCell.optJSONArray(selFrame + "|" + rule);
        }
        int shown = 0;
        long now = System.currentTimeMillis();
        for (int i = 0; trades != null && i < trades.length() && shown < 12; i++) {
            JSONObject t = trades.optJSONObject(i);
            if (t == null) continue;
            box.addView(tradeRow(t, now), tradeParams());
            shown++;
        }
        if (shown == 0) {
            TextView none = tv("이 칸에는 아직 거래가 없습니다", 11, PremiumUi.MUTED, false);
            none.setPadding(dp(2), dp(8), 0, dp(4));
            box.addView(none, new LinearLayout.LayoutParams(-1, dp(28)));
        }
        slot.addView(box, new LinearLayout.LayoutParams(-1, -2));
        if (animateOpen) expand(box);
    }

    private LinearLayout.LayoutParams tradeParams() {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.setMargins(0, dp(5), 0, 0);
        return p;
    }

    private View tradeRow(JSONObject t, long now) {
        boolean open = "OPEN".equals(t.optString("status"));
        double krw = open ? num(t, "unrealized", Double.NaN) : num(t, "net_krw", Double.NaN);
        double pct = num(t, "net_pct", Double.NaN);
        LinearLayout row = new LinearLayout(c);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(10), dp(6), dp(10), dp(7));
        row.setBackground(PremiumUi.rounded(c, Color.rgb(14, 19, 27), Color.rgb(31, 41, 55), 10));
        LinearLayout top = new LinearLayout(c);
        top.setGravity(Gravity.CENTER_VERTICAL);
        String who = t.optString("name") + " · " + frameName(t.optString("tf")) + " #" + t.optInt("id");
        TextView nm = tv(who, 12, PremiumUi.TEXT, true);
        nm.setSingleLine(true);
        top.addView(nm, new LinearLayout.LayoutParams(0, dp(20), 1f));
        String result = Double.isNaN(krw) ? "—" : (open ? "보유 " : "") + signed(krw) + "원" + (!open && !Double.isNaN(pct) ? String.format(Locale.KOREA, " (%+.2f%%)", pct) : "");
        TextView rs = tv(result, 12, tone(krw, !Double.isNaN(krw)), true);
        rs.setSingleLine(true);
        top.addView(rs, new LinearLayout.LayoutParams(-2, dp(20)));
        row.addView(top, new LinearLayout.LayoutParams(-1, dp(20)));
        double bs = num(t, "buy_score", Double.NaN), ss = num(t, "sell_score", Double.NaN);
        long buyMs = HoldSessions.parseMillis(t.optString("buy_at", ""));
        TextView buy = tv("진입 " + price(num(t, "buy_price", Double.NaN)) + " · " + clock(buyMs) + " · 시장점수 " + score(bs), 11, PremiumUi.MUTED, false);
        buy.setSingleLine(true);
        row.addView(buy, new LinearLayout.LayoutParams(-1, dp(16)));
        String second;
        if (open) {
            second = "현재가 " + price(num(t, "mark", Double.NaN)) + " · 보유 " + HoldSessions.elapsed(buyMs, now);
        } else {
            long sellMs = HoldSessions.parseMillis(t.optString("sell_at", ""));
            String reason = t.optString("sell_reason", "");
            second = "청산 " + price(num(t, "sell_price", Double.NaN)) + " · " + clock(sellMs) + " · 시장점수 " + score(ss) + (reason.isEmpty() ? "" : " · " + reason);
        }
        TextView sell = tv(second, 11, PremiumUi.MUTED, false);
        sell.setSingleLine(true);
        row.addView(sell, new LinearLayout.LayoutParams(-1, dp(16)));
        return row;
    }

    private static String frameName(String tf) {
        for (int i = 0; i < FRAMES.length; i++) if (FRAMES[i].equals(tf)) return FRAME_NAME[i];
        return tf;
    }

    private static String score(double v) {
        return Double.isNaN(v) ? "기록 없음" : String.format(Locale.KOREA, "%+.1f", v);
    }

    private static String price(double v) {
        if (Double.isNaN(v) || v <= 0) return "—";
        return String.format(Locale.US, v >= 1000 ? "%,.2f" : v >= 1 ? "%,.4f" : "%.6f", v);
    }

    private static String clock(long ms) {
        if (ms <= 0) return "—";
        java.time.ZonedDateTime z = java.time.Instant.ofEpochMilli(ms).atZone(HoldSessions.KST);
        return String.format(Locale.KOREA, "%02d-%02d %02d:%02d", z.getMonthValue(), z.getDayOfMonth(), z.getHour(), z.getMinute());
    }

    // ------------------------------------------------------------------ views
    /** Diverging result bar: losses to the left of the centre line, profits to the right; glides to its value. */
    static final class BarView extends View {
        private float shown;
        boolean muted;
        private final Paint track = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint mid = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF r = new RectF();

        BarView(Context context) {
            super(context);
            track.setColor(Color.rgb(22, 28, 38));
            mid.setColor(Color.rgb(70, 82, 100));
            mid.setStrokeWidth(2f);
        }

        void set(float from, final float to, boolean animate) {
            shown = animate ? from : to;
            invalidate();
            if (!animate || Math.abs(from - to) < 0.002f) {
                shown = to;
                return;
            }
            ValueAnimator a = ValueAnimator.ofFloat(from, to);
            a.setDuration(720);
            a.setInterpolator(new DecelerateInterpolator(1.7f));
            a.addUpdateListener(v -> {
                shown = (float) v.getAnimatedValue();
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float w = getWidth(), h = getHeight(), rad = h / 2f;
            r.set(0, 0, w, h);
            canvas.drawRoundRect(r, rad, rad, track);
            float cx = w / 2f;
            float len = Math.abs(shown) * (w / 2f);
            if (len > 0.5f) {
                int color = muted ? Color.rgb(110, 122, 140) : shown >= 0 ? PremiumUi.PROFIT : PremiumUi.LOSS;
                fill.setShader(new LinearGradient(shown >= 0 ? cx : cx - len, 0, shown >= 0 ? cx + len : cx, 0,
                    shown >= 0 ? new int[]{(color & 0x00FFFFFF) | 0x66000000, color} : new int[]{color, (color & 0x00FFFFFF) | 0x66000000},
                    null, Shader.TileMode.CLAMP));
                if (shown >= 0) r.set(cx, 0, cx + len, h);
                else r.set(cx - len, 0, cx, h);
                canvas.drawRoundRect(r, rad, rad, fill);
            }
            canvas.drawLine(cx, 1, cx, h - 1, mid);
        }
    }

    /** Cumulative result curve that draws itself from left to right. */
    static final class SparkView extends View {
        private double[] values = new double[0];
        private float progress = 1f;
        private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint area = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint base = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final Path part = new Path();
        private final Path fillPath = new Path();

        SparkView(Context context) {
            super(context);
            float d = context.getResources().getDisplayMetrics().density;
            line.setStyle(Paint.Style.STROKE);
            line.setStrokeWidth(2f * d);
            line.setStrokeCap(Paint.Cap.ROUND);
            line.setStrokeJoin(Paint.Join.ROUND);
            base.setColor(Color.rgb(48, 58, 74));
            base.setStrokeWidth(1f * d);
            base.setPathEffect(new android.graphics.DashPathEffect(new float[]{6f * d, 5f * d}, 0f));
        }

        void set(double[] v, boolean animate) {
            values = v;
            progress = animate ? 0f : 1f;
            invalidate();
            if (!animate) return;
            ValueAnimator a = ValueAnimator.ofFloat(0f, 1f);
            a.setDuration(900);
            a.setInterpolator(new DecelerateInterpolator(1.4f));
            a.addUpdateListener(x -> {
                progress = (float) x.getAnimatedValue();
                invalidate();
            });
            a.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            int n = values.length;
            if (n < 2) return;
            float w = getWidth(), h = getHeight(), pad = 6f * getResources().getDisplayMetrics().density;
            double lo = Math.min(0d, values[0]), hi = Math.max(0d, values[0]);
            for (double x : values) {
                lo = Math.min(lo, x);
                hi = Math.max(hi, x);
            }
            if (hi - lo < 1e-9) hi = lo + 1d;
            final double fl = lo, fh = hi;
            float y0 = (float) (pad + (fh - 0d) / (fh - fl) * (h - 2 * pad));
            canvas.drawLine(0, y0, w, y0, base);
            if (progress <= 0.001f) return;
            path.reset();
            for (int i = 0; i < n; i++) {
                float x = pad + (w - 2 * pad) * i / (n - 1f);
                float y = (float) (pad + (fh - values[i]) / (fh - fl) * (h - 2 * pad));
                if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
            }
            int color = values[n - 1] >= 0 ? PremiumUi.PROFIT : PremiumUi.LOSS;
            line.setColor(color);
            PathMeasure pm = new PathMeasure(path, false);
            part.reset();
            pm.getSegment(0, pm.getLength() * progress, part, true);
            fillPath.set(part);
            float[] pos = new float[2];
            pm.getPosTan(pm.getLength() * progress, pos, null);
            fillPath.lineTo(pos[0], y0);
            fillPath.lineTo(pad, y0);
            fillPath.close();
            area.setShader(new LinearGradient(0, 0, 0, h, (color & 0x00FFFFFF) | 0x44000000, (color & 0x00FFFFFF) | 0x00000000, Shader.TileMode.CLAMP));
            canvas.drawPath(fillPath, area);
            canvas.drawPath(part, line);
            dot.setColor(color);
            canvas.drawCircle(pos[0], pos[1], 3.5f * getResources().getDisplayMetrics().density, dot);
        }
    }
}
