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
    static final String AS_OF = "이력 기준 2026-12-06";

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

    private static Item btc(String line) { return new Item(WATCH, BTC, line); }

    private static Item pattern(String line) { return new Item(GOOD, PATTERN, line); }

    private static Item improve(String line) { return new Item(INFO, IMPROVE, line); }

    /**
     * Exactly three items per dashboard strategy, each ONE short line (owner 2026-12-07): 1 the BTC trend (long term down, short term up, as the owner reads
     * it on 2026-12-07) and what it means for the strategy, 2 the pattern of the days / trades that made money together, 3 the condition recommended to
     * improve the strategy. A strategy with almost no history says so in one line instead of inventing a pattern. The test counts the items.
     */
    static List<Item> of(String market, String strategy) {
        ArrayList<Item> out = new ArrayList<>();
        String key = market + "/" + strategy;
        switch (key) {
            case "coin/swap":
                out.add(btc("50일선 아래라 숏 + 급락 매수가 작동"));
                out.add(pattern("코인 6개 이상이 같은 날 5%↑ 급등락"));
                out.add(improve("시드 5,000,000~50,000,000원: 3종목 분할"));
                break;
            case "coin/ma":
                out.add(btc("보유 중 BTC 1%↑ 땐 승률 85%, 1%↓ 땐 15%"));
                out.add(pattern("약세장에서 MA 신호 4개 이상 동시 발생"));
                out.add(improve("신호 4개 이상 동시일 때만 매수"));
                break;
            case "coin/trend":
                out.add(btc("보유 중 BTC 1%↑ 땐 승률 85%, 1%↓ 땐 15%"));
                out.add(pattern("변동성 ATR10 9% 미만 코인 (15건 전승)"));
                out.add(improve("ATR10 9% 이상 제외 + -4% 추가 손절"));
                break;
            case "stock/ma":
                out.add(new Item(INFO, BTC_STOCK, "연동 규칙 없음, 관계는 미검증"));
                out.add(new Item(INFO, PATTERN, "이력 1건뿐이라 도출 불가"));
                out.add(new Item(INFO, IMPROVE, "30건 쌓이면 재분석"));
                break;
            case "stock/close":
                out.add(new Item(INFO, BTC_STOCK, "연동 규칙 없음, 관계는 미검증"));
                out.add(new Item(INFO, PATTERN, "이력 2건뿐이라 도출 불가"));
                out.add(new Item(INFO, IMPROVE, "30건 쌓이면 재분석"));
                break;
            case "stock/gmo":
                out.add(new Item(INFO, BTC_STOCK, "연동 규칙 없음, 관계는 미검증"));
                out.add(new Item(INFO, PATTERN, "이력 1건(피제이전자)뿐이라 도출 불가"));
                out.add(new Item(INFO, IMPROVE, "30건 쌓이면 재분석"));
                break;
            case "stock/trend":
                out.add(new Item(INFO, BTC_STOCK, "연동 규칙 없음, 관계는 미검증"));
                out.add(new Item(INFO, PATTERN, "이력 0건이라 도출 불가"));
                out.add(new Item(INFO, IMPROVE, "30건 쌓이면 재분석"));
                break;
            default:
                break;
        }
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
