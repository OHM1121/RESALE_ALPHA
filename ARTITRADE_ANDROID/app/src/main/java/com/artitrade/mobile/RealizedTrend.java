package com.artitrade.mobile;

import java.time.Instant;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;

/** Pure JVM history→dated cumulative realized P/L; never writes a trade ledger. */
final class RealizedTrend {
    static final ZoneId KST=ZoneId.of("Asia/Seoul");
    static final class Event {
        final long at;
        final double amount;
        Event(long at,double amount){this.at=at;this.amount=amount;}
    }
    static final class Series {
        final long[] timestamps;
        final double[] values;
        Series(long[] timestamps,double[] values){this.timestamps=timestamps;this.values=values;}
    }
    static long time(Object raw){
        if(raw==null)return 0;
        String s=String.valueOf(raw).trim();
        if(s.isEmpty()||"null".equalsIgnoreCase(s))return 0;
        try{
            if(s.matches("\\d{13}"))return Long.parseLong(s);
            if(s.matches("\\d{10}"))return Long.parseLong(s)*1000L;
            if(s.matches("\\d{8}"))
                return LocalDate.parse(s,DateTimeFormatter.BASIC_ISO_DATE).atStartOfDay(KST).toInstant().toEpochMilli();
            if(s.matches("\\d{14}"))
                return LocalDateTime.parse(s,DateTimeFormatter.ofPattern("yyyyMMddHHmmss")).atZone(KST).toInstant().toEpochMilli();
            if(s.matches("\\d{12}"))
                return LocalDateTime.parse(s,DateTimeFormatter.ofPattern("yyyyMMddHHmm")).atZone(KST).toInstant().toEpochMilli();
        }catch(Exception ignored){}
        try{return Instant.parse(s).toEpochMilli();}catch(Exception ignored){}
        try{return OffsetDateTime.parse(s).toInstant().toEpochMilli();}catch(Exception ignored){}
        String normalized=s.replace('T',' ');
        for(String pattern:new String[]{"yyyy-MM-dd HH:mm:ss.SSS","yyyy-MM-dd HH:mm:ss","yyyy-MM-dd HH:mm","yyyy/MM/dd HH:mm:ss","yyyy/MM/dd HH:mm"}){
            try{return LocalDateTime.parse(normalized,DateTimeFormatter.ofPattern(pattern,Locale.ROOT)).atZone(KST).toInstant().toEpochMilli();}
            catch(Exception ignored){}
        }
        try{return LocalDate.parse(s,DateTimeFormatter.ISO_LOCAL_DATE).atStartOfDay(KST).toInstant().toEpochMilli();}
        catch(Exception ignored){}
        return 0;
    }
    /** 0.9.8 (#221): the line ends at the CURRENT confirmed P&L shown on the card, as of the moment of the query.
     * The line is built from the SELL rows the screen has loaded (a preview), the card from the wallet's own realized figure, so the
     * two differed. The whole line is moved by the difference (its shape stays) and a last point at `nowMs` is added. An empty line
     * stays empty when the current figure is 0 (nothing to draw) and becomes one point otherwise. */
    static Series anchored(Series series,double current,long nowMs){
        Series base=series==null?new Series(new long[0],new double[0]):series;
        if(Double.isNaN(current)||Double.isInfinite(current))return base;
        int n=base.values.length;
        if(n==0){
            if(current==0d||nowMs<=0)return base;
            return new Series(new long[]{nowMs},new double[]{current});
        }
        double shift=current-base.values[n-1];
        boolean addPoint=base.timestamps.length==n&&base.timestamps[n-1]<nowMs;
        int size=n+(addPoint?1:0);
        long[] ts=new long[size];
        double[] values=new double[size];
        for(int i=0;i<n;i++){
            ts[i]=base.timestamps.length==n?base.timestamps[i]:0L;
            values[i]=base.values[i]+shift;
        }
        if(addPoint){ts[n]=nowMs;values[n]=current;}
        else values[n-1]=current;
        return new Series(ts,values);
    }
    static Series cumulative(List<Event> source,int maxPoints){
        if(source==null||source.isEmpty())return new Series(new long[0],new double[0]);
        ArrayList<Event> events=new ArrayList<>();
        for(Event e:source)if(e!=null&&e.at>0&&!Double.isNaN(e.amount)&&!Double.isInfinite(e.amount))events.add(e);
        events.sort(Comparator.comparingLong(e->e.at));
        final int max=Math.max(1,maxPoints),len=events.size(),start=Math.max(0,len-max);
        long[] ts=new long[len-start];
        double[] values=new double[len-start];
        double sum=0;
        for(int i=0;i<len;i++){
            sum+=events.get(i).amount;
            if(i>=start){ts[i-start]=events.get(i).at;values[i-start]=sum;}
        }
        return new Series(ts,values);
    }
}
