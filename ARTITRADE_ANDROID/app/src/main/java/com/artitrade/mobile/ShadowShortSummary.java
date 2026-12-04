package com.artitrade.mobile;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * 1.0.8 (#232): read-only model of `coin/short_shadow_v108_summary.json` (written by the Python virtual-short shadow; aggregated numbers only).
 * Pure JVM; never writes, never touches a ledger. A missing / unreadable file is "no data yet", not an error.
 */
final class ShadowShortSummary {
    /** Order = the order on the screen. 0..2: 전매 (sell everything at one line); 3..5: 분할 (the real staged exit of the long).
     *  기존(숏) = the long's widths with the direction turned round; 거울(숏) = the long's roles swapped (its profit-sell process cuts the short's loss, its stop is the short's profit). */
    static final String[] LEGS = {"LONG", "SHORT_SAME", "SHORT_MIRROR", "LONG_FULL", "SHORT_FULL", "SHORT_FULL_MIRROR"};
    static final String[] TITLES = {"전매(롱)", "전매 기존(숏)", "전매 거울(숏)", "분할(롱)", "분할 기존(숏)", "분할 거울(숏)"};
    static final String[] SHORT_TITLES = {"전매롱", "전매기존", "전매거울", "분할롱", "분할기존", "분할거울"};
    static final int MIN_SAMPLE = 30;

    static final class Leg {
        int n; double winRate=Double.NaN, avg=Double.NaN, sum=Double.NaN, profitFactor=Double.NaN, holdMin=Double.NaN; int ambiguous;
    }
    static final class Recent {
        String symbol="", kind="", frame="", at="";
        double[] net={Double.NaN,Double.NaN,Double.NaN,Double.NaN,Double.NaN,Double.NaN};
    }

    final JSONObject root;
    String lastOkAt="", lastError="", updatedAt="";
    int errors, universe, signals, fills, exits, expired, pending, open;
    final List<Recent> recent=new ArrayList<>();

    private ShadowShortSummary(JSONObject root){this.root=root;}

    static ShadowShortSummary read(File file){
        try{
            if(file==null||!file.isFile())return null;
            return parse(new String(Files.readAllBytes(file.toPath()),StandardCharsets.UTF_8));
        }catch(Exception e){return null;}
    }

    static ShadowShortSummary parse(String json){
        try{
            JSONObject o=new JSONObject(json);
            ShadowShortSummary s=new ShadowShortSummary(o);
            JSONObject link=o.optJSONObject("link");
            if(link!=null){s.lastOkAt=link.optString("last_ok_at","");s.lastError=link.optString("last_error","");s.errors=link.optInt("errors",0);s.universe=link.optInt("universe",0);}
            s.updatedAt=o.optString("updated_at","");
            JSONObject c=o.optJSONObject("counts");
            if(c!=null){s.signals=c.optInt("signals");s.fills=c.optInt("fills");s.exits=c.optInt("exits");s.expired=c.optInt("expired");s.pending=c.optInt("pending");s.open=c.optInt("open");}
            JSONArray r=o.optJSONArray("recent");
            for(int i=0;r!=null&&i<r.length();i++){
                JSONObject x=r.optJSONObject(i);if(x==null)continue;
                Recent t=new Recent();
                t.symbol=x.optString("symbol","");t.kind=x.optString("kind","");t.frame=x.optString("frame","");t.at=x.optString("at","");
                JSONObject net=x.optJSONObject("net");
                for(int k=0;k<LEGS.length;k++)t.net[k]=net==null||net.isNull(LEGS[k])?Double.NaN:net.optDouble(LEGS[k],Double.NaN);
                s.recent.add(t);
            }
            return s;
        }catch(Exception e){return null;}
    }

    private static Leg leg(JSONObject group,String leg){
        Leg l=new Leg();
        JSONObject x=group==null?null:group.optJSONObject(leg);
        if(x==null)return l;
        l.n=x.optInt("n",0);
        if(l.n>0){
            l.winRate=x.optDouble("win_rate",Double.NaN);l.avg=x.optDouble("avg",Double.NaN);l.sum=x.optDouble("sum",Double.NaN);
            l.profitFactor=x.isNull("profit_factor")?Double.NaN:x.optDouble("profit_factor",Double.NaN);l.holdMin=x.optDouble("hold_min",Double.NaN);l.ambiguous=x.optInt("ambiguous",0);
        }
        return l;
    }
    Leg all(String leg){return leg(root.optJSONObject("all"),leg);}
    Leg kind(String kind,String leg){JSONObject g=root.optJSONObject("by_kind");return leg(g==null?null:g.optJSONObject(kind),leg);}
    Leg frame(String frame,String leg){JSONObject g=root.optJSONObject("by_frame");return leg(g==null?null:g.optJSONObject(frame),leg);}

    /** Number of closed leg results that were decided inside ONE 1-minute candle (stop counted first). */
    int ambiguousTotal(){int a=0;for(String l:LEGS)a+=all(l).ambiguous;return a;}

    /** OK = the shadow read Bybit within 3 minutes; STALE = older; NONE = never. */
    String linkState(long nowMillis){
        if(lastOkAt.isEmpty())return "NONE";
        try{
            long t=java.time.OffsetDateTime.parse(lastOkAt).toInstant().toEpochMilli();
            return nowMillis-t<=180000L?"OK":"STALE";
        }catch(Exception e){return "NONE";}
    }

    /** Index of the leg with the best average among legs that have results; -1 when none. */
    int bestLeg(){return bestLeg(0,LEGS.length);}

    /** Same, only among legs from..to-1 (the two groups are compared inside themselves). */
    int bestLeg(int from,int to){
        int best=-1;double v=-1e18;
        for(int i=from;i<to&&i<LEGS.length;i++){Leg l=all(LEGS[i]);if(l.n>0&&!Double.isNaN(l.avg)&&l.avg>v){v=l.avg;best=i;}}
        return best;
    }
}
