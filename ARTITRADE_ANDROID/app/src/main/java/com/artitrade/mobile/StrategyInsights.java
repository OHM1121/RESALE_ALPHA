package com.artitrade.mobile;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/**
 * 1.4.3 / 1.4.4 (#271 / #272, owner 2026-12-07): the three things the owner must know about a strategy, one line each (BTC trend vs strategy, pattern of the
 * profitable days, recommended improvement), summarised from the history that has piled up (research sections C37 / C20 / C68 / C71 - C77 / C90 of
 * docs/artitrade/research/FINDINGS_INDEX.md, ledger exports of 2026-11-30 and 2026-12-06).
 * Shown at the bottom of each strategy dashboard, one shape per item (good / risk / watch / info) instead of a paragraph. Presentation only: static
 * text, no ledger is read, nothing is written. A statement with a number carries its unit (R24) and the date or window it comes from.
 * When a new export changes a finding, edit the text here in the same commit as the research section (R21).
 */
final class StrategyInsights {
    static final int GOOD = 0, RISK = 1, WATCH = 2, INFO = 3;
    static final String AS_OF = "체결 이력으로 자동 갱신";

    static final class Item {
        final int kind;
        final String head, detail;

        Item(int kind, String head, String detail) {
            this.kind = kind;
            this.head = head;
            this.detail = detail;
        }
    }

    private StrategyInsights() { }

    private static final String BTC = "BTC 장기 ▼ · 단기 ▲ 와의 관계 (12-07)";
    private static final String PATTERN = "수익 나는 날의 공통 패턴";
    private static final String IMPROVE = "개선 조건 추천";
    private static final String BTC_STOCK = "BTC 와의 관계";

    /** Line 1: the BTC trend as the owner reads it on 2026-12-07 (the app has no BTC trend value to read at run time) and what it means for the strategy; null = not a dashboard strategy. */
    private static String btcLine(String key) {
        switch (key) {
            case "coin/swap": return "50일선 아래라 숏 + 급락 매수가 작동";
            case "coin/panic": return "BTC 급락 뒤 반등을 노려 패닉 지정가 + 상대 저평가로 삼";
            case "coin/ma":
            case "coin/trend": return "보유 중 BTC 1%↑ 땐 승률 85%, 1%↓ 땐 15%";
            case "stock/ma":
            case "stock/close":
            case "stock/gmo":
            case "stock/trend": return "연동 규칙 없음, 관계는 미검증";
            default: return null;
        }
    }

    /**
     * Exactly three items per dashboard strategy, each ONE short line (owner 2026-12-07): 1 the BTC trend and what it means for the strategy (static,
     * dated), 2 the pattern of the days on which the strategy's trades profit together and 3 the recommended condition to improve it: lines 2 and 3 are
     * COMPUTED from the strategy's own fills on every drawing (StrategyPattern), so they follow the fill history as it grows.
     */
    static List<Item> of(String market, String strategy, List<AnalysisV0990.Trade> trades) {
        ArrayList<Item> out = new ArrayList<>();
        String first = btcLine(market + "/" + strategy);
        if (first == null) return out;
        out.add(new Item("stock".equals(market) ? INFO : WATCH, "stock".equals(market) ? BTC_STOCK : BTC, first));
        StrategyPattern.Line pattern = StrategyPattern.pattern(trades), improve = StrategyPattern.improvement(trades);
        out.add(new Item(pattern.found ? GOOD : INFO, PATTERN, pattern.text));
        out.add(new Item(INFO, IMPROVE, improve.text));
        return out;
    }

    /** One small shape per kind: good = filled circle with a check, risk = triangle with a bar, watch = diamond with a dot, info = ring with a dot. */
    static final class Glyph extends View {
        private final int kind;
        private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final RectF r = new RectF();

        Glyph(Context context, int kind) {
            super(context);
            this.kind = kind;
            float d = context.getResources().getDisplayMetrics().density;
            line.setStyle(Paint.Style.STROKE);
            line.setStrokeCap(Paint.Cap.ROUND);
            line.setStrokeJoin(Paint.Join.ROUND);
            line.setStrokeWidth(2f * d);
        }

        static int color(int kind) {
            return kind == GOOD ? PremiumUi.PROFIT : kind == RISK ? PremiumUi.LOSS : kind == WATCH ? Color.rgb(112, 166, 255) : PremiumUi.MUTED;
        }

        @Override protected void onDraw(Canvas c) {
            float w = getWidth(), h = getHeight(), cx = w / 2f, cy = h / 2f, rad = Math.min(w, h) / 2f - 1f;
            int col = color(kind);
            fill.setColor((col & 0x00FFFFFF) | 0x33000000);
            line.setColor(col);
            fill.setStyle(Paint.Style.FILL);
            switch (kind) {
                case GOOD:
                    c.drawCircle(cx, cy, rad, fill);
                    r.set(cx - rad, cy - rad, cx + rad, cy + rad);
                    line.setStyle(Paint.Style.STROKE);
                    c.drawOval(r, line);
                    c.drawLine(cx - rad * 0.42f, cy + rad * 0.02f, cx - rad * 0.08f, cy + rad * 0.38f, line);
                    c.drawLine(cx - rad * 0.08f, cy + rad * 0.38f, cx + rad * 0.46f, cy - rad * 0.32f, line);
                    break;
                case RISK:
                    path.reset();
                    path.moveTo(cx, cy - rad);
                    path.lineTo(cx + rad, cy + rad * 0.82f);
                    path.lineTo(cx - rad, cy + rad * 0.82f);
                    path.close();
                    c.drawPath(path, fill);
                    c.drawPath(path, line);
                    c.drawLine(cx, cy - rad * 0.28f, cx, cy + rad * 0.20f, line);
                    c.drawPoint(cx, cy + rad * 0.52f, line);
                    break;
                case WATCH:
                    path.reset();
                    path.moveTo(cx, cy - rad);
                    path.lineTo(cx + rad, cy);
                    path.lineTo(cx, cy + rad);
                    path.lineTo(cx - rad, cy);
                    path.close();
                    c.drawPath(path, fill);
                    c.drawPath(path, line);
                    fill.setColor(col);
                    c.drawCircle(cx, cy, rad * 0.2f, fill);
                    break;
                default:
                    c.drawCircle(cx, cy, rad, fill);
                    r.set(cx - rad, cy - rad, cx + rad, cy + rad);
                    c.drawOval(r, line);
                    c.drawLine(cx, cy - rad * 0.05f, cx, cy + rad * 0.45f, line);
                    c.drawPoint(cx, cy - rad * 0.42f, line);
                    break;
            }
        }
    }
}
