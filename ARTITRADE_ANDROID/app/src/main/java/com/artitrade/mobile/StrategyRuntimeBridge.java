package com.artitrade.mobile;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;
import org.json.JSONArray;
import org.json.JSONObject;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.GZIPInputStream;

/** Runs the exact latest uploaded EXE Python strategy state machines inside Android. */
final class StrategyRuntimeBridge {
    private static final int PARTS=22;
    private static final int LIVE_BRIDGE_PARTS=8; // v0.7.1 Android-only overlay; EXE strategy core remains unchanged.
    private static final String CORE_SHA256="b014a00fd2cc29984650cb7ea24e7ea9672d6480fd68e91a6a1ebbe72754dfbb";
    private static final String LIVE_BRIDGE_SHA256="e9b35b0fa97ad8ee4a3150d89055e001a04f5dfb048beb13f3e50bec722bb88e";
    private final Context context;
    private final RuntimeCrashStore crashes;
    private volatile PyObject module;
    private PyObject operationModule;
    private volatile boolean started=false;

    StrategyRuntimeBridge(Context c){
        context=c.getApplicationContext();
        crashes=new RuntimeCrashStore(context);
    }
    private SharedPreferences prefs(){
        return context.getSharedPreferences("unified_live_orders",Context.MODE_PRIVATE);
    }
    boolean liveEnabled(String market){return prefs().getBoolean("live_"+market,false);}

    synchronized JSONObject start(){
        try{
            if(!Python.isStarted())Python.start(new AndroidPlatform(context));
            // A saved LIVE flag is not a valid MSERVER execution lease.
            // Every bootstrap/restart begins disarmed; re-arm explicitly.
            if(!prefs().edit().putBoolean("live_stock",false)
                    .putBoolean("live_coin",false).commit())
                throw new IllegalStateException("Cannot persist safe paper startup");
            File source=prepareCore();
            Python py=Python.getInstance();
            PyObject sys=py.getModule("sys");
            sys.get("path").callAttr("insert",0,source.getAbsolutePath());
            module=py.getModule("android_runtime_v078");
            operationModule=py.getModule("android_operation_bridge");
            File root=new File(context.getFilesDir(),"ARTITRADE_PHONE_MAIN_V070");
            if(!root.exists()&&!root.mkdirs())throw new IllegalStateException("strategy runtime directory unavailable");
            BrokerSecretStore s=new BrokerSecretStore(context);
            PyObject result=module.callAttr("start",root.getAbsolutePath(),
                s.kiwoomKey(),s.kiwoomSecret(),s.upbitAccess(),s.upbitSecret(),
                liveEnabled("stock"),liveEnabled("coin"));
            JSONObject reply=parse(result);
            if(!reply.optBoolean("ok",false)||!reply.optBoolean("started",false))
                throw new IllegalStateException("Python runtime refused startup: "+reply);
            JSONObject liveAtStart=reply.optJSONObject("live_enabled");
            if(liveAtStart==null||liveAtStart.optBoolean("stock",true)
                    ||liveAtStart.optBoolean("coin",true))
                throw new IllegalStateException("Python did not confirm disarmed startup");
            started=true;
            try{
                JSONObject applied=parse(operationModule.callAttr("apply_saved"));
                if(!applied.optBoolean("ok",true))crashes.add("operation_apply_saved",new IllegalStateException(applied.toString()));
            }catch(Throwable op){crashes.add("operation_apply_saved",op);}
            return reply;
        }catch(Throwable e){
            crashes.add("python_strategy_start",e);started=false;
            return error("PYTHON_STRATEGY_START",e);
        }
    }

    private File prepareCore() throws Exception{
        File dir=new File(context.getFilesDir(),"strategy_v070_core");
        File marker=new File(dir,".core_sha256");
        File main=new File(dir,"android_live_bridge.py");
        if(marker.isFile()&&main.isFile()){
            try(InputStream in=new java.io.FileInputStream(marker)){
                byte[] b=new byte[(int)marker.length()];
                int n=in.read(b);
                if(n>0&&CORE_SHA256.equals(new String(b,0,n,StandardCharsets.US_ASCII).trim())){
                    applyLiveBridgeOverlay(dir);
                    return dir;
                }
            }catch(Exception ignored){}
        }
        deleteTree(dir);
        if(!dir.mkdirs()&&!dir.isDirectory())throw new IllegalStateException("strategy core directory unavailable");

        ByteArrayOutputStream encoded=new ByteArrayOutputStream(640000);
        byte[] buf=new byte[8192];
        for(int i=0;i<PARTS;i++){
            String name=String.format(java.util.Locale.ROOT,"strategy_v070/part_%02d.txt",i);
            try(InputStream in=context.getAssets().open(name)){
                int n;while((n=in.read(buf))!=-1)encoded.write(buf,0,n);
            }
        }
        byte[] zip=Base64.decode(encoded.toByteArray(),Base64.DEFAULT);
        String digest=sha256(zip);
        if(!CORE_SHA256.equals(digest))throw new SecurityException("strategy core digest mismatch");

        try(ZipInputStream zin=new ZipInputStream(new java.io.ByteArrayInputStream(zip))){
            ZipEntry e;
            String root=dir.getCanonicalPath()+File.separator;
            while((e=zin.getNextEntry())!=null){
                File out=new File(dir,e.getName());
                String canonical=out.getCanonicalPath();
                if(!canonical.startsWith(root))throw new SecurityException("invalid strategy zip path");
                if(e.isDirectory()){
                    if(!out.mkdirs()&&!out.isDirectory())throw new IllegalStateException("cannot create strategy dir");
                }else{
                    File parent=out.getParentFile();
                    if(parent!=null&&!parent.exists()&&!parent.mkdirs())throw new IllegalStateException("cannot create strategy parent");
                    try(FileOutputStream fos=new FileOutputStream(out)){
                        int n;while((n=zin.read(buf))!=-1)fos.write(buf,0,n);
                    }
                }
                zin.closeEntry();
            }
        }
        applyLiveBridgeOverlay(dir);
        try(FileOutputStream out=new FileOutputStream(marker)){
            out.write(CORE_SHA256.getBytes(StandardCharsets.US_ASCII));
        }
        if(!main.isFile())throw new IllegalStateException("strategy bridge missing after extraction");
        return dir;
    }

    private void applyLiveBridgeOverlay(File dir) throws Exception{
        File target=new File(dir,"android_live_bridge.py");
        byte[] buf=new byte[8192];
        ByteArrayOutputStream encoded=new ByteArrayOutputStream(70000);
        for(int i=0;i<LIVE_BRIDGE_PARTS;i++){
            String name=String.format(java.util.Locale.ROOT,"live_bridge_v071/part_%02d.txt",i);
            try(InputStream in=context.getAssets().open(name)){
                int n;while((n=in.read(buf))!=-1)encoded.write(buf,0,n);
            }
        }
        byte[] compressed=Base64.decode(encoded.toByteArray(),Base64.DEFAULT);
        ByteArrayOutputStream plain=new ByteArrayOutputStream(50000);
        try(GZIPInputStream gz=new GZIPInputStream(new ByteArrayInputStream(compressed))){
            int n;while((n=gz.read(buf))!=-1)plain.write(buf,0,n);
        }
        byte[] decoded=plain.toByteArray();
        if(!LIVE_BRIDGE_SHA256.equals(sha256(decoded)))throw new SecurityException("v0.7.1 live bridge digest mismatch");
        try(FileOutputStream out=new FileOutputStream(target,false)){
            out.write(decoded);
            out.flush();
        }
        if(!target.isFile()||target.length()<40000)throw new IllegalStateException("v0.7.1 live bridge overlay unavailable");
    }

    private static void deleteTree(File f){
        if(f==null||!f.exists())return;
        if(f.isDirectory()){
            File[] children=f.listFiles();
            if(children!=null)for(File c:children)deleteTree(c);
        }
        if(!f.delete()&&f.exists())throw new IllegalStateException("cannot replace strategy core");
    }
    private static String sha256(byte[] data)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");
        byte[] d=md.digest(data);
        StringBuilder s=new StringBuilder(64);
        for(byte b:d)s.append(String.format(java.util.Locale.ROOT,"%02x",b&255));
        return s.toString();
    }

    synchronized JSONObject restart(){
        try{stop();}catch(Throwable ignored){}
        return start();
    }
    synchronized JSONObject snapshot(){
        if(module==null)return new JSONObject();
        try{return parse(module.callAttr("snapshot"));}
        catch(Throwable e){crashes.add("python_strategy_snapshot",e);return error("PYTHON_SNAPSHOT",e);}
    }
    /** Independent UI cache read. Never takes the Python bridge order lock:
      * a 6s SQLite aggregation cannot delay this timestamp-only snapshot.
      * The original strategy's own GIL and broker locks remain authoritative.
      */
    JSONObject quoteSnapshotV089(){
        PyObject current=module;
        if(current==null||!started)return new JSONObject();
        try{return parse(current.callAttr("price_snapshot_v089"));}
        catch(Throwable ignored){
            // Read-only price-plane failure is not a trading failure.
            return new JSONObject();
        }
    }

    /**
     * 0.3.1 (issue #146): read-only stack dump of every Python thread, for a FROZEN engine.
     * Deliberately NOT synchronized: while snapshot()/start() hold the bridge monitor this call must
     * still work. It reads only sys._current_frames() in Python (no engine lock, no I/O).
     */
    String dumpThreadsV0310(){
        PyObject current=module;
        if(current==null)return "py-module-not-loaded";
        try{return String.valueOf(current.callAttr("dump_threads_v0310"));}
        catch(Throwable e){return "py-dump-failed "+e.getClass().getSimpleName();}
    }

    /** UI-only market-score lane. Does not take the full SQLite snapshot lock
     * or provide event scores to trading decisions or fill-history evidence. */
    JSONObject scoreSnapshotV005(){
        PyObject current=module;
        if(current==null||!started)return new JSONObject();
        try{return parse(current.callAttr("score_snapshot_v005"));}
        catch(Throwable e){
            crashes.add("market_score_view_v005",e);
            return new JSONObject();
        }
    }

    /** Android connectivity hint. Original market subscriptions and prices
     * continue to require their own authenticated exchange evidence. */
    void reportNetworkV092(boolean validated){
        PyObject current=module;
        if(current==null||!started)return;
        try{current.callAttr("set_network_v092",validated);}
        catch(Throwable e){crashes.add("v092_network_status",e);}
    }

    /**
     * 0.3.3 (issue #148): the read-only ledger VIEW builders are NOT synchronized on the bridge
     * monitor any more. On 2026-11-23 every one of the 14 engine-hang dumps showed the monitor loop
     * (heartbeat) parked on this monitor behind a 100-500 s hub_records_ui build, so the 0.3.1
     * supervisor restarted the process six times. They take their own lock instead: two view builds
     * never overlap, but snapshot()/restart()/manual sell never wait for a view build.
     */
    private final Object hubRecordsLock=new Object();

    /** Compact read-only Android display, generated in Python before JSON crosses the bridge. */
    JSONObject hubRecordsUi(){
        PyObject current=module;
        if(current==null)return new JSONObject();
        synchronized(hubRecordsLock){
            try{return parse(current.callAttr("hub_records_ui"));}
            catch(Throwable e){crashes.add("python_hub_records_ui_v104",e);return new JSONObject();}
        }
    }

    JSONObject hubRecords(){
        PyObject current=module;
        if(current==null)return new JSONObject();
        synchronized(hubRecordsLock){
            try{return parse(current.callAttr("hub_records"));}
            catch(Throwable e){crashes.add("python_hub_records",e);return new JSONObject();}
        }
    }
    synchronized JSONObject ledgerAudit(JSONObject manifest){
        if(module==null)return error("PYTHON_LEDGER_AUDIT_NOT_READY",null);
        try{return parse(module.callAttr("ledger_audit",
            manifest==null?"{}":manifest.toString()));}
        catch(Throwable e){crashes.add("python_ledger_audit",e);return error("PYTHON_LEDGER_AUDIT",e);}
    }
    synchronized JSONObject operationSnapshot(){
        if(operationModule==null)return new JSONObject();
        try{return parse(operationModule.callAttr("snapshot"));}
        catch(Throwable e){crashes.add("operation_snapshot",e);return error("OPERATION_SNAPSHOT",e);}
    }
    synchronized JSONObject applyOperation(JSONObject settings){
        if(operationModule==null)return error("OPERATION_RUNTIME_NOT_READY",null);
        try{return parse(operationModule.callAttr("apply",settings==null?"{}":settings.toString()));}
        catch(Throwable e){crashes.add("operation_apply",e);return error("OPERATION_APPLY",e);}
    }

    /** Explicit user request only: account's Kiwoom outstanding sells, NEVER an order. */
    synchronized JSONObject brokerSellsV008(){
        if(module==null||!started)return error("BROKER_RECEIPT_ENGINE_NOT_READY",null);
        try{return parse(module.callAttr("broker_sells_v008"));}
        catch(Throwable e){
            crashes.add("broker_sell_receipt_v008",e);
            return error("BROKER_RECEIPT_QUERY_FAILED",e);
        }
    }

    /** Paper-wallet-only explicit manual exit; no broker-order adapter is called. */
    synchronized JSONObject manualPaperSell(JSONObject request){
        if(module==null||!started)return error("PAPER_SELL_RUNTIME_NOT_READY",null);
        try{return parse(module.callAttr("manual_paper_sell",
            request==null?"{}":request.toString()));}
        catch(Throwable e){crashes.add("python_manual_paper_sell",e);
            return error("MANUAL_PAPER_SELL_FAILED",e);}
    }

    synchronized JSONObject setTrendManual(String market,boolean enabled){
        if(!("stock".equals(market)||"coin".equals(market)))
            return error("INVALID_TREND_MARKET",null);
        if(module==null||!started)return error("TREND_RUNTIME_NOT_READY",null);
        try{return parse(module.callAttr("set_trend_manual",market,enabled));}
        catch(Throwable e){crashes.add("python_manual_trend_"+market,e);
            return error("TREND_MANUAL_UPDATE_FAILED",e);}
    }

    /** 0.7.3: stop / resume a strategy or one time frame (new entries only); request is {"op":"get"|"set",...}. Never an order. */
    synchronized JSONObject strategyPauseV0730(String request){
        if(module==null||!started)return error("STRATEGY_PAUSE_RUNTIME_NOT_READY",null);
        try{return parse(module.callAttr("strategy_pause_v0730",request==null?"{}":request));}
        catch(Throwable e){crashes.add("python_strategy_pause_v0730",e);
            return error("STRATEGY_PAUSE_FAILED",e);}
    }

    /** 1.4.5 (#275): the 즉시매수 button of a supply-demand buy-wait row; request {"code":"006140"}. PAPER only, never a broker order. Not synchronized: it must not wait behind a view build. */
    JSONObject gmoImmediateBuyV145(String request){
        if(module==null||!started)return error("GMO_IMMEDIATE_BUY_RUNTIME_NOT_READY",null);
        try{return parse(module.callAttr("gmo_immediate_buy_v145",request==null?"{}":request));}
        catch(Throwable e){crashes.add("python_gmo_immediate_buy_v145",e);
            return error("GMO_IMMEDIATE_BUY_FAILED",e);}
    }

    synchronized JSONObject setLive(String market,boolean enabled){
        if(!("stock".equals(market)||"coin".equals(market)))
            return error("INVALID_LIVE_MARKET",null);
        if(enabled)return error("SIMULATED_ACCOUNT_ONLY_NO_BROKER_ORDERS",null);
        if(enabled&&(!started||module==null))
            return error("LIVE_RUNTIME_NOT_READY",null);
        try{
            JSONObject reply=module==null?new JSONObject():
                parse(module.callAttr("set_live",market,enabled));
            JSONObject confirmed=reply.optJSONObject("live_enabled");
            if(!reply.optBoolean("ok",false)||confirmed==null
                    ||confirmed.optBoolean(market,!enabled)!=enabled)
                throw new IllegalStateException("Python did not confirm requested live mode: "+reply);
            if(!prefs().edit().putBoolean("live_"+market,enabled).commit())
                throw new IllegalStateException("Cannot persist confirmed live mode");
            return new JSONObject().put("ok",true).put("market",market).put("enabled",enabled);
        }catch(Throwable e){
            crashes.add("python_set_live_"+market,e);
            // Never save unconfirmed ON. Failed OFF remains an OFF request;
            // the service monitor retries until Python reports disabled.
            prefs().edit().putBoolean("live_"+market,false).commit();
            if(enabled&&module!=null){
                try{module.callAttr("set_live",market,false);}
                catch(Throwable reset){crashes.add("python_live_rollback_"+market,reset);}
            }
            return error("PYTHON_SET_LIVE_FAILED",e);
        }
    }
    synchronized void stop(){
        if(module!=null){
            try{module.callAttr("stop");}catch(Throwable e){crashes.add("python_strategy_stop",e);}
        }
        started=false;
    }
    boolean isStarted(){return started;}
    JSONArray diagnostics(){return crashes.read();}

    private static JSONObject parse(PyObject p){
        try{return new JSONObject(p==null?"{}":p.toString());}
        catch(Exception e){return new JSONObject();}
    }
    private static JSONObject error(String code,Throwable e){
        try{return new JSONObject().put("ok",false).put("error",code)
            .put("type",e==null?"":e.getClass().getSimpleName())
            .put("message",e==null?"":String.valueOf(e.getMessage()));}
        catch(Exception ignored){return new JSONObject();}
    }
}
